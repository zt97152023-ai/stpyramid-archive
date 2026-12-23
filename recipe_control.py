"""Storage-only, post hoc recipe control. Requires the accepted independent JXL packages.

build SRC DST TABLE SAMPLE EFFORT reads the original directory and retains all
non-bank members, even the original (provenance-only) indexes. verify DST reads
only the experiment directory. This is not an STPyramid release format.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse
import csv
import hashlib
import json
import shutil
import struct
import zlib

import imagecodecs
import numpy as np

HEADER=struct.Struct('<8sII')
RECORD=struct.Struct('<QIB3xI')
BANK='image/images.bank'


def require(test,msg):
    if not test: raise ValueError(msg)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def read(p):
    return json.loads(p.read_bytes())


def size(d):
    return sum(p.stat().st_size for p in d.rglob("*") if p.is_file())


def records(original,m):
    b=(original/'image/images.index').read_bytes()
    magic,width,n=HEADER.unpack_from(b)
    require(magic==b'WSIHL101' and width==256 and len(b)==16+20*n,"index")
    pos=0
    ind=0
    batches=[]
    for item in m["image"]["levels"]:
        h,w,c=item["shape"]
        require(c==3 and h*w*3<2**32,"not a qualified input")
        batch=[]
        for y in range(0,h,width):
            for x in range(0,w,width):
                off,length,route,crc=RECORD.unpack_from(b,16+ind*20)
                require(off==pos and 0<length<2**25 and route==1,"expected independent JXL")
                batch.append((x,y,min(256,w-x),min(256,h-y),off,length,crc))
                pos+=length
                ind+=1
        batches.append(batch)
    require(ind==n and pos==m["files"][BANK]["bytes"],"bank span")
    return batches


def check_members(original,m,bank):
    for k,item in m["files"].items():
        require(not Path(k).is_absolute() and ".." not in Path(k).parts and k.startswith(("image/","count/")),"bad member")
        if not bank and k==BANK: continue
        p=original/k
        require(p.stat().st_size==item["bytes"] and sha(p)==item["sha256"],k)


def build(src,dst,table,sample,effort):
    require(effort in {3,7,9},"effort")
    m=read(src/"manifest.json")
    require(m["image"]["profile"]=="direct" and m["count"]["kind"]=="Shared_2","profile")
    check_members(src,m,True)
    with table.open(encoding="utf-8-sig") as f:
        data=[r for r in csv.DictReader(f) if r["sample"]==sample]
    levels=m["image"]["levels"]
    require(len(data)==len(levels)-1,"missing source test")
    rules=["store"]
    for i,row in enumerate(data):
        require(int(row['fine_level'])==i and int(row['parent_level'])==i+1,"level numbering")
        require(row["fine_sha256"]==levels[i]["pixel_sha256"] and row["parent_sha256"]==levels[i+1]["pixel_sha256"],"source mismatch")
        rules.append("floor" if int(row["floor_different_channels"])==0 else
                     "half_up" if int(row["half_up_different_channels"])==0 else "store")
    batches=records(src,m)
    dst.mkdir(parents=True)
    copied=dst/"provenance"
    for k in ["manifest.json",*m["files"]]:
        if k==BANK: continue
        (copied/k).parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(src/k,copied/k)
    with (src/BANK).open("rb") as bank,(dst/"payload.jxlbank").open("xb") as out:
        for batch,rule in zip(batches,rules,strict=True):
            if rule!="store":continue
            bank.seek(batch[0][4])
            for *_,length,crc in batch:
                bits=bank.read(length)
                require(len(bits)==length and zlib.crc32(bits)==crc,"source CRC")
                out.write(bits)
    rec=dict(format="verified-level-recipe-1",sample=sample,effort=effort,rules=rules,
             payload_sha256=sha(dst/"payload.jxlbank"),reference_manifest_sha256=sha(src/"manifest.json"),
             reference_bytes=size(src),reference_bank_bytes=m["files"][BANK]["bytes"],
             definition="For stored levels read consecutive JXL records of the lengths in the reference index. Otherwise decimate from the preceding raster with non-overlapping top-left aligned 2 by 2 channel sums, discarding incomplete borders. Divide by four after adding 0 (floor) or 2 (half_up), then take the integer floor. Original manifests and indexes are kept for provenance. Count members are unchanged.")
    (dst/"recipe.json").write_text(json.dumps(rec,indent=2),encoding="utf8")


def decode(item):
    d,record=item
    x,y,w,h,off,n,crc=d
    require(len(record)==n and zlib.crc32(record)==crc,"CRC")
    image=imagecodecs.jpegxl_decode(record,numthreads=1)
    require(image.shape==(h,w,3) and image.dtype==np.uint8,"decoded shape")
    return x,y,w,h,image


def reduce(fine,shape,rule):
    h,w,c=shape
    require(rule in {"floor","half_up"} and h==fine.shape[0]//2 and w==fine.shape[1]//2,"reduction geometry")
    result=np.empty(shape,dtype=np.uint8)
    for v in range(0,h,96):
        end=min(h,v+96)
        # Widen the complete strip before arithmetic, with no mixed-dtype
        # in-place accumulation. Keep each level's original hash as oracle.
        strip=fine[2*v:2*end,:2*w].astype(np.uint16,order="C")
        s=(strip[::2,::2]+strip[1::2,::2])+(strip[::2,1::2]+strip[1::2,1::2])
        bias=2 if rule=="half_up" else 0
        result[v:end]=(s+bias)//4
    return result


def verify(dst):
    rec=read(dst/"recipe.json")
    copied=dst/"provenance"
    payload=dst/"payload.jxlbank"
    require(rec["format"]=="verified-level-recipe-1" and sha(payload)==rec["payload_sha256"] and
            sha(copied/"manifest.json")==rec["reference_manifest_sha256"],"receipt mismatch")
    m=read(copied/"manifest.json")
    check_members(copied,m,False)
    batches=records(copied,m)
    recovered=[]
    with ThreadPoolExecutor(max_workers=8) as pool,payload.open("rb") as f:
        for descs,level,rule in zip(batches,m["image"]["levels"],rec["rules"],strict=True):
            if rule=="store":
                image=np.empty(level["shape"],np.uint8)
                for a in range(0,len(descs),128):
                    jobs=[(d,f.read(d[-2])) for d in descs[a:a+128]]
                    for x,y,w,h,tile in pool.map(decode,jobs):
                        image[y:y+h,x:x+w]=tile
            else:
                image=reduce(image,level["shape"],rule)
            h=hashlib.sha256(memoryview(image)).hexdigest()
            require(h==level["pixel_sha256"],f"level {len(recovered)}: received {h}, expected {level['pixel_sha256']}")
            recovered.append(h)
        require(not f.read(1),"unconsumed data")
    total=size(dst)
    require(total==rec["reference_bytes"]-rec["reference_bank_bytes"]+payload.stat().st_size+
                  (dst/"recipe.json").stat().st_size,"size mismatch")
    return dict(sample=rec["sample"],effort=rec["effort"],reference_bytes=rec["reference_bytes"],
                stored_levels=rec["rules"].count("store"),recovered_levels=len(recovered),
                payload_bytes=payload.stat().st_size,recipe_bytes=(dst/"recipe.json").stat().st_size,
                total_bytes=total,recipe_sha256=sha(dst/"recipe.json"),native_sha256=recovered,
                count_members={k:v for k,v in m["files"].items() if k.startswith("count/")},state="PASS")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    sub=cli.add_subparsers(dest="task",required=True)
    a=sub.add_parser("build")
    for key in ("src","dst","table"):
        a.add_argument(key,type=Path)
    a.add_argument("sample")
    a.add_argument("effort",type=int)
    sub.add_parser("verify").add_argument("dst",type=Path)
    args=cli.parse_args()
    if args.task=="build":
        build(args.src,args.dst,args.table,args.sample,args.effort)
    else:
        print(json.dumps(verify(args.dst)))
