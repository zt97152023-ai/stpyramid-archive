"""Secondary Windows launch protocol used in an isolated recovery batch.

It retains the codec, input and timer functions. The main thread initializes
libraries on CPU 24, then leaves 24 or eight logical CPUs available to workers.
The serial thread stays on CPU 24 during the codec calls.
"""
import ctypes
import os
from pathlib import Path
import sys
import json
import psutil
import concurrent.futures

def set_thread(cpus):
    lib=ctypes.WinDLL("kernel32",use_last_error=True)
    thread=lib.GetCurrentThread
    thread.restype=ctypes.c_void_p
    call=lib.SetThreadAffinityMask
    call.argtypes=[ctypes.c_void_p,ctypes.c_size_t]
    call.restype=ctypes.c_size_t
    old=call(thread(),sum(1<<i for i in cpus))
    if not old:raise ctypes.WinError(ctypes.get_last_error())
    return old


def run(task,cfg,code,sid,policy,out):
    if task not in ("encode","verify"):raise ValueError(task)
    for key in ("OMP_NUM_THREADS","NUMBA_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"):
        os.environ[key]="1"
    config=json.loads(Path(cfg).read_bytes())
    mask=config["affinity"] if task=="encode" else config["affinity"][-8:]
    root=Path(__file__).resolve().parent
    arm=policy
    policy,effort,kind=json.loads((root/"arms.json").read_bytes())[arm]
    case=Path(out)
    os.environ["NUMBA_CACHE_DIR"]=str(case.parent/"numba")
    if task=="verify":
        def audit(event,args):
            if event=="open" and isinstance(args[0],(str,bytes,os.PathLike)):
                name=os.fsdecode(args[0]).replace(chr(92),"/").lower()
                if name.endswith((".tif",".tiff")) or (name.endswith(".h5ad") and not name.endswith("/decoded.h5ad")) or "/hestdata/metadata/" in name:
                    raise RuntimeError("source access forbidden "+name)
        sys.addaudithook(audit)
    if task=="verify" and any("path" in f for f in config["samples"][sid]["inputs"].values()):raise ValueError("verify config")
    p=psutil.Process()
    if 24 not in mask or not set(mask)<=set(p.cpu_affinity()):raise RuntimeError("CPU set")
    p.cpu_affinity([24])
    sys.path[:0]=[code,str(Path(code)/"codec")]
    import numpy,h5py,tifffile,imagecodecs,scipy.io,scipy.sparse,zstandard
    from numba.core.registry import cpu_target
    cpu_target.target_context.refresh()
    import worker
    from stbaseline.integrity import h5_digest
    from stbaseline.native_wsi import _count_preflight
    from stbaseline.grouped_count import GroupedCountStore
    p.cpu_affinity(mask)
    set_thread([24])
    class ImagePool(concurrent.futures.ThreadPoolExecutor):
        def __init__(self,max_workers):
            super().__init__(max_workers=max_workers,initializer=set_thread,initargs=(mask,))
    worker.ThreadPoolExecutor=ImagePool
    if set(mask)!=set(p.cpu_affinity()):raise RuntimeError("affinity")
    f=worker.encode if task=="encode" else worker.check
    worker.ORACLE=root/"oracles"/(sid+".json")
    worker.KIND=kind
    worker.EFFORT=effort
    f(Path(out),config["samples"][sid],policy,len(mask))
    if set(mask)!=set(p.cpu_affinity()):raise RuntimeError("affinity")
    worker.write(Path(out)/(task+"_host.json"),dict(serial_cpu=24,workers=mask,process_mask=p.cpu_affinity(),pid=p.pid,created=p.create_time()))


if __name__=="__main__":run(*sys.argv[1:])


