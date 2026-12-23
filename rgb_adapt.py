"""Common full-source RGB8 writer for the matched benchmark.

lazy.py and l0_ms.dll are unchanged 2026-12-15 artifacts. The caller sets
the process and pool affinities, supplies the original per-level digests, and
checks independent recovery. No plans or compressed records cross arm boundaries.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter as clock
import ctypes as c
import hashlib
import struct
import sys
import threading
import zlib

import imagecodecs as ic
import numpy as np
if __package__:
    from . import lazy
else:
    import lazy

TILE = 256
ENTRY = struct.Struct("<QII")
DLL_HASH = "65bd891b819605ce7a408d04bc322e5a363e0af1d95aba66eadcba0cb62f39e8"
require = lazy.require


def certify(prev, cur):
    if tuple(n // 2 for n in prev.shape[:2]) != cur.shape[:2]:
        return "store"
    h, w = cur.shape[:2]
    floor = rounded = True
    for y in range(0, h, 48):
        stop = min(h, y + 48)
        v = prev[2*y:2*stop, :2*w]
        s = np.add(v[::2, ::2], v[1::2, ::2], dtype=np.uint16)
        s += v[::2, 1::2]
        s += v[1::2, 1::2]
        if floor:
            floor = np.array_equal(s >> 2, cur[y:stop])
        if rounded:
            s += 2
            rounded = np.array_equal(s >> 2, cur[y:stop])
        if not (floor or rounded):
            return "store"
    return "floor" if floor else "half_up"


def _native():
    path = Path(__file__).resolve().with_name("l0_ms.dll")
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    require(actual == __import__("os").environ.get("STP_JXL_DLL_SHA256",DLL_HASH), "L0 DLL pin")
    lib = c.CDLL(str(path))
    lib.l0_version.argtypes = []
    lib.l0_version.restype = c.c_uint32
    lib.l0_open.argtypes = [c.c_int]
    lib.l0_open.restype = c.c_void_p
    lib.l0_frame.argtypes = [c.c_void_p, c.c_void_p, c.c_int, c.c_int, c.c_void_p, c.c_size_t]
    lib.l0_frame.restype = c.c_int
    lib.l0_close.argtypes = [c.c_void_p]
    lib.l0_close.restype = None
    require(lib.l0_version() == 12000, "unexpected libjxl")
    return lib


class _Session:
    """One serial native encoder and its private buffers per L0 pool thread."""
    def __init__(self, lib):
        self.lib = lib
        self.out = (c.c_ubyte * (1 << 20))()
        self.scratch = np.empty(TILE*TILE*3, dtype=np.uint8)
        self.enc = lib.l0_open(1)
        require(self.enc, "native encoder creation")

    def encode(self, tile):
        h, w, _ = tile.shape
        n = self.lib.l0_frame(self.enc, tile.ctypes.data, w, h, self.out, len(self.out))
        require(0 < n <= len(self.out), ("native e7", n))
        return bytes(memoryview(self.out)[:n])

    def close(self):
        if self.enc:
            self.lib.l0_close(self.enc)
            self.enc = None


class _Bank(lazy.Prices):
    def __init__(self, rasters, effort, pool):
        super().__init__([a.shape for a in rasters])
        self.rasters = rasters
        self.effort = effort
        self.pool = pool
        self.bits = [{} for _ in rasters]
        self.lib = _native() if effort == 7 else None
        self.local = threading.local()
        self.sessions = []
        self.prep_s = [0.0] * len(rasters)
        self.codec_s = [0.0] * len(rasters)
        self.check_s = [0.0] * len(rasters)

    def tile_job(self, pair):
        i, j = pair
        src = self.rasters[i]
        y, x = divmod(j, (src.shape[1]+255)//256)
        t = clock()
        a = np.ascontiguousarray(src[y*256:y*256+256, x*256:x*256+256])
        native = i == 0 and self.lib is not None
        if native and not hasattr(self.local, "encoder"):
            self.local.encoder = _Session(self.lib)
            self.sessions.append(self.local.encoder)
        start = clock()
        if native:
            b = self.local.encoder.encode(a)
        elif self.effort:
            b = ic.jpegxl_encode(a, lossless=True, distance=0, effort=self.effort, numthreads=1)
        else:
            b = ic.zstd_encode(ic.delta_encode(a, axis=1), level=3, numthreads=1)
        coded = clock()
        require(0 < len(b) < 2**24, "tile length")
        if native:
            out = self.local.encoder.scratch[:a.size].reshape(a.shape)
            decoded = ic.jpegxl_decode(b, numthreads=1, out=out)
        elif self.effort:
            decoded = ic.jpegxl_decode(b, numthreads=1)
        else:
            decoded = ic.delta_decode(np.frombuffer(ic.zstd_decode(b), dtype=np.uint8).reshape(a.shape), axis=1)
        require(decoded.dtype == np.uint8 and np.array_equal(decoded, a), ("immediate pixel mismatch", i, j))
        return i, j, b, start-t, coded-start, clock()-coded

    def record(self, data):
        i, j, bits, prep, codec, check = data
        require(j not in self.bits[i], "duplicate encode")
        self.bits[i][j] = bits
        self.prep_s[i] += prep
        self.codec_s[i] += codec
        self.check_s[i] += check
        return len(bits)

    def encode(self, i, j):
        # Single decision-dependent probe. The parent Prices.price owns its accounting.
        return self.record(self.tile_job((i, j)))

    def finish(self, mask, why):
        # The same jobs as Prices.finish, with at most 128 outstanding per batch.
        # Each result is committed on the caller in raster order, including lengths.
        for i, flag in enumerate(mask):
            if flag != "1":
                continue
            missing = [(i, j) for j in range(self.lengths[i]) if j not in self.known[i]]
            for pos in range(0, len(missing), 128):
                for result in self.pool.map(self.tile_job, missing[pos:pos+128]):
                    j = result[1]
                    n = self.record(result)
                    self.known[i][j] = n
                    self.lower[i] += n-1
                    self.reasons[why] += 1


def emit(rasters, policy, effort, cores, bank, index, phases):
    """Return levels and JSON-safe diagnostics. Caller fills pixel_sha256 from input scan."""
    require(policy in ("all", "every3", "every2", "L0", "adaptive"), "policy")
    require(effort in (0, 3, 7, 9) and cores > 0, "encoding profile")
    require(rasters and bank.tell() == index.tell() == 0, "fresh RGB output")
    t = clock()
    rules = []
    for i, a in enumerate(rasters):
        require(a.dtype == np.uint8 and a.ndim == 3 and a.shape[2] == 3 and 0 < a.nbytes < 2**32, "RGB8")
        forced = i == 0 or policy == "all" or (policy == "every3" and i % 3 == 0) or (policy == "every2" and i % 2 == 0)
        rules.append("store" if forced else certify(rasters[i-1], a))
    phases["rule"] += clock() - t
    t = clock()
    shapes = [a.shape for a in rasters]
    # The frozen runner injects a pool that sets per-worker CPU affinity.
    executor = getattr(sys.modules.get("worker"), "ThreadPoolExecutor", ThreadPoolExecutor)
    prices = None
    try:
        with executor(max_workers=cores) as pool:
            prices = _Bank(rasters, effort, pool)
            if policy == "adaptive":
                require(5 <= len(shapes) <= 12, "adaptive grid requires 5-12 levels")
                mask, decision = lazy.decide("L", shapes, rules, prices, 3)
                require(max(i-lazy.route(mask, i) for i in range(len(mask))) <= 3, "depth")
            else:
                mask = "".join("1" if r == "store" else "0" for r in rules)
                prices.finish(mask, "fixed")
                decision = {"certificate": "fixed_" + policy}
    finally:
        if prices is not None:
            for session in prices.sessions:
                session.close()
    selected = clock()
    require(len(mask) == len(shapes) and mask[0] == "1" and prices.complete(mask), "mask")
    levels = []
    for i, bit in enumerate(mask):
        start = index.tell() // ENTRY.size
        if bit == "1":
            for j in range(prices.lengths[i]):
                b = prices.bits[i][j]
                require(len(b) == prices.known[i][j], "tile price")
                index.write(ENTRY.pack(bank.tell(), len(b), zlib.crc32(b)))
                bank.write(b)
        else:
            require(bit == "0" and rules[i] in ("floor", "half_up"), "uncertified derivation")
        levels.append(dict(level=i, shape=list(shapes[i]), pixel_sha256=None,
                           rule="store" if bit == "1" else rules[i], start=start,
                           records=index.tell() // ENTRY.size - start))
    charge = prices.charge(mask)
    require(bank.tell() + index.tell() == charge, "bank/index ledger")
    coded = [len(row) for row in prices.known]
    stored = [r["records"] for r in levels]
    require(sum(coded) == sum(prices.reasons.values()), "trial ledger")
    extra = dict(mask=mask, candidate_rules=rules, decision=decision, charge=charge,
                 coded=coded, stored=stored, reasons=dict(prices.reasons),
                 trials=sum(coded)-sum(stored), selection_with_codec_s=selected-t,
                 l0_backend="native_ms_e7" if effort == 7 else ("imagecodecs" if effort else "delta_zstd"),
                 dll_sha256=hashlib.sha256(Path(__file__).with_name("l0_ms.dll").read_bytes()).hexdigest() if effort == 7 else None, l0_sessions=len(prices.sessions),
                 native_calls=coded[0] if effort == 7 else 0, native_fallbacks=0,
                 sum_thread_prep_s=prices.prep_s, sum_thread_codec_s=prices.codec_s,
                 sum_thread_check_s=prices.check_s)
    extra["assemble_image_s"] = clock() - selected
    phases["image"] += clock() - t
    return levels, extra
