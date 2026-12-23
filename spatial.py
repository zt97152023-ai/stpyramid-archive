import json
ADDENDUM={'genes':['EPCAM','KRT7','ELF5','COL5A2','SFRP2','ACTA2']}
import numpy as np, hashlib, struct, imagecodecs as ic, zlib
from hashlib import sha256
def require(x,msg):
 if not x:raise ValueError(msg)
CONFIG={'genes': ['LUM', 'EPCAM'], 'negative_controls': {'shift_x_um': 20.0, 'scale_about_window_center': 1.05, 'expression_mismatch': 'Within each window, sort the positive-depth cell or spot IDs lexicographically and cyclically shift their entire expression rows by floor(n/2).', 'image_mismatch': 'Rotate RGB samples among the same lexicographically ordered positive-depth IDs by floor(n/2).', 'scope': 'Deterministic perturbations, not randomized significance tests. Use the same query row set. After translation or scale perturbation, off-image rows cannot supply a valid image patch.'}}
def window_indices(loc, box):
    import numpy as np
    x,y,u,v=box
    return np.flatnonzero((loc[:,0]>=x)&(loc[:,0]<u)&(loc[:,1]>=y)&(loc[:,1]<v))

def project(xy, affine):
    import numpy as np
    return (np.column_stack([xy,np.ones(len(xy))]) @ np.asarray(affine).T)[:,:2]
def region(p,l,box):
 x,y,r,b=box;w=l['shape'][1];idx=(p/'index.bin').read_bytes();im=np.empty((b-y,r-x,3),'u1')
 with (p/'rgb.bank').open('rb')as f:
  for i in range(y//256,(b-1)//256+1):
   for h in range(x//256,(r-1)//256+1):
    off,n,crc=struct.unpack_from('<QII',idx,16*(i*((w+255)//256)+h));f.seek(off);raw=f.read(n);assert zlib.crc32(raw)==crc
    a=ic.jpegxl_decode(raw,numthreads=1);u=h*256;v=i*256;x0=max(x,u);x1=min(r,u+256);y0=max(y,v);y1=min(b,v+256)
    im[y0-y:y1-y,x0-x:x1-x]=a[y0-v:y1-v,x0-u:x1-u]
 return im
def scientific_record(name, spec, region, rgb, ids, coords, matrix, names, panel, tissue, profile, anchor_box):
    import numpy as np
    from scipy.spatial import cKDTree

    gene_columns = [np.flatnonzero((names == gene) & panel).item() for gene in CONFIG["genes"]]
    total = matrix[:,panel].sum(axis=1, dtype=np.int64)
    positives = np.flatnonzero(total > 0)
    positives = positives[np.argsort(ids[positives], kind="stable")]
    require(len(positives) >= 7, f"{name}/{region}: need at least seven positive-depth observations")
    counts = np.column_stack((total[positives], matrix[np.ix_(positives, gene_columns)])).astype(np.int64)
    six_score = None
    if name == "NCBI600":
        six = [np.flatnonzero(names == gene).item() for gene in ADDENDUM["genes"]]
        six_total = matrix[np.ix_(positives, six)].sum(axis=1,dtype=np.int64)
        six_score = np.log1p(10000.0*six_total/total[positives])
    xy = coords[positives]
    unit_um = spec["mpp"]
    transform = np.asarray(spec["mapping"])
    mpp = unit_um if name == "NCBI600" else 1.
    left, top, right, bottom = anchor_box
    center = (np.linalg.inv(transform) @ np.array([(left+right)*.5, (top+bottom)*.5, 1]))[:2]
    original_pos = project(xy,transform)
    shift = CONFIG["negative_controls"]["shift_x_um"]
    scale = CONFIG["negative_controls"]["scale_about_window_center"]
    shifted_records = np.roll(counts,len(counts)//2,axis=0)
    require(np.array_equal(counts.sum(axis=0),shifted_records.sum(axis=0)), "Count reassignment changed totals")

    def nearest(positions):
        tree = cKDTree(positions)
        kth = tree.query(positions,k=7,workers=1)[0][:,-1]
        neighbours = np.empty((len(positions),6),np.int64)
        for j,(p,radius) in enumerate(zip(positions,kth,strict=True)):
            candidates = np.asarray(tree.query_ball_point(p, np.nextafter(radius, np.inf) + 1e-9))
            candidates = candidates[candidates != j]
            d2 = ((positions[candidates] - p)**2).sum(axis=1)
            neighbours[j] = candidates[np.lexsort((candidates,d2))[:6]]
        return neighbours

    # Translation and positive uniform scaling preserve Euclidean neighbour ranks.
    # Reuse the original neighbour indices to avoid floating-point tie artifacts.
    neighbours = nearest(xy.astype(float)*mpp)
    expected = profile.get(region, [])
    states = (("original",xy,counts),("x_plus_50um",xy+[50.,0],counts),("x_plus_20um",xy+[shift/mpp,0],counts),
              ("scale_1_05",center+(xy-center)*scale,counts),("expression_halfcycle",xy,shifted_records),
              ("image_halfcycle",xy,counts))
    output = []
    for variant,positions,values in states:
        z = np.log1p(10000.*values[:,1:]/values[:,0,None])
        centered = z - z.mean(axis=0)
        t = float(np.mean(centered[:,0]*centered[neighbours,1].mean(axis=1)))
        loc = project(positions,transform)
        rx, ry = np.floor(loc - [left,top]).astype(int).T
        pad=8
        valid = np.flatnonzero((rx >= pad) & (rx+pad < right-left) & (ry >= pad) & (ry+pad < bottom-top))
        require(len(valid) >= 2, f"{name}/{region}: no usable paired patch observations")
        dark = np.array([255.-float(rgb[ry[j]-pad:ry[j]+pad+1,rx[j]-pad:rx[j]+pad+1].mean()) for j in valid])
        if variant=="image_halfcycle":
            dark=np.roll(dark,len(dark)//2)
        gene = z[valid,1]
        denom = float(dark.std()*gene.std())
        cov = float(np.mean((dark-dark.mean())*(gene-gene.mean())))
        stat = {"sample":name, "window":region, "control":variant, "window_rows":len(ids),
                "positive_depth":len(positives), "complete_rgb_patches":len(valid), "joint_covariance":cov,
                "joint_pearson":cov/denom if denom else None, "knn_cross_covariance":t, "band_quadrats":None,
                "band_cell_memberships":None,"estimable_band_means":0,"band_means":{},
                "epcam_nonzero_rows":int(np.count_nonzero(values[:,2])),
                "posthoc_six_joint_covariance":None,"posthoc_six_knn_autocovariance":None}
        if six_score is not None:
            sv=np.roll(six_score,len(six_score)//2) if variant=="expression_halfcycle" else six_score
            stat["posthoc_six_joint_covariance"]=float(np.mean((dark-dark.mean())*(sv[valid]-sv[valid].mean())))
            ds=sv-sv.mean()
            stat["posthoc_six_knn_autocovariance"]=float(np.mean(ds*ds[neighbours].mean(axis=1)))
        if name != "NCBI600":
            mask,axis = tissue
            cols,rs = np.rint(positions.T/3).astype(int)
            ok = (cols>=0)&(cols<mask.shape[1])&(rs>=0)&(rs<mask.shape[0])
            sides = np.zeros(len(positions),np.int8)
            sides[ok]=mask[rs[ok],cols[ok]]
            idx=np.floor(positions/CONFIG.get("quadrat_size_um",40)).astype(int)
            candidates=[q for q in axis if q["region"]==region]
            lookup={(int(q["x_um"])//40,int(q["y_um"])//40,int(q["side"])):j for j,q in enumerate(candidates)}
            mapped=np.asarray([lookup.get((int(x),int(y),int(side)),-1) for (x,y),side in zip(idx,sides)])
            hit=mapped>=0
            sums=np.zeros((len(candidates),4),np.int64)
            np.add.at(sums,mapped[hit],np.column_stack([np.ones(int(hit.sum()),np.int64),values[hit]]))
            accepted=sums[:,0]>=3
            distance=np.array([float(q["distance_um"]) for q in candidates])
            used=accepted&(distance>=-200)&(distance<200)
            stat["band_quadrats"]=int(used.sum())
            stat["band_cell_memberships"]=int(sums[used,0].sum())
            for record in expected:
                lo=int(record["lo_um"])
                use=accepted&(distance>=lo)&(distance<lo+40)
                col=CONFIG["genes"].index(record["gene"])+2
                value=float(np.log1p(10000.*sums[use,col]/sums[use,1]).mean()) if use.any() else None
                key=record["gene"]+"_"+str(lo)
                stat["band_means"][key]=value
                if variant=="original" and "value" in record:
                    require(value is not None and abs(value-float(record["value"]))<=1e-12 and
                            int(record["anchors"])==int(use.sum()) and int(record["n_cells"])==int(sums[use,0].sum()),
                            f"{name}/{region}: frozen mean or denominator differs")
            stat["estimable_band_means"]=sum(z is not None for z in stat["band_means"].values())
        output.append(stat)
    return output

def make_tissue(spec,recipe):
    import numpy as np
    from PIL import Image,ImageDraw

    size=tuple(int(v//3)+2 for v in recipe["source_size_um"])
    plane=np.zeros(size[::-1],np.int16)
    coverage=np.zeros_like(plane)
    for feature in recipe["geometry"]["features"]:
        layer=Image.new("1",size)
        pen=ImageDraw.Draw(layer)
        for polygon in feature["geometry"]["coordinates"]:
            for j,ring in enumerate(polygon):
                points=np.rint(np.asarray(ring)*(2*spec["mpp"]/3)).astype(int)
                pen.polygon(list(map(tuple,points)),fill=int(j==0))
        pixels=np.asarray(layer)
        coverage[pixels]+=1
        label=feature["properties"]["classification"]["name"]
        plane[pixels]={"Invasive Tumor":-1,"Stroma":1}.get(label,0)
    plane[coverage!=1]=0
    return plane,recipe["frozen_candidates"]

def content_hash(array):
    import numpy as np
    if array.dtype.kind in "OUS":
        b=json.dumps(array.astype(str).tolist(),ensure_ascii=False,separators=(",",":")).encode()
    else:
        b=memoryview(np.ascontiguousarray(array))
    return sha256(b).hexdigest()