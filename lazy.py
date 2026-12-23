"""Rank masks by exact requested JXL payload. Learn layer costs only where needed for the certificate."""
from itertools import product
from collections import Counter
def require(cond,msg):
    if not cond:raise ValueError(msg)
def route(mask,i):
    return mask.rfind("1",0,i+1)
def feasible_masks(forced,depth):
    n=len(forced)
    require(0<n<=12 and forced[0] and 0<=depth<=3,"bounded graph")
    for bits in product("01",repeat=n-1):
        m="1"+"".join(bits)
        if all((not forced[i] or m[i]=="1") and i-route(m,i)<=depth for i in range(n)):yield m
def fit_grid(shapes):
    # Independent of tissue values, response labels, holdout positions or previous archives.
    req=[]
    for x,y in [(23,34),(51,61),(76,47)]:
        for i,w in [(0,1),(3,1),(4,3)]:
            h,b,c=shapes[i];side=min(h,b,128)
            l=min(b-side,max(0,b*x//100-side//2));t=min(h-side,max(0,h*y//100-side//2))
            req.append((i,l,t,l+side,t+side,w))
    return req
def requested(shapes,rules,trace,depth):
    need={}
    for i,x,y,x1,y1,w in trace:
        for d in range(min(i,depth)+1):
            a=i-d
            if any(m=="store" for m in rules[a+1:i+1]):continue
            h,width,_=shapes[a];stride=(width+255)//256
            factor=2**d
            require(x1*factor<=width and y1*factor<=h and x>=0 and y>=0 and x<x1 and y<y1,"parent rectangle")
            require(6*(x1-x)*(y1-y)*factor**2+2**20<=16*2**20,"array bound")
            taps=need.setdefault((i,a),Counter())
            for ty in range((y*factor)//256,((y1*factor-1)//256)+1):
                for tx in range((x*factor)//256,((x1*factor-1)//256)+1):
                    taps[ty*stride+tx]+=w
    return need
def decide(arm,shapes,rules,bank,depth=3):
    n=len(rules)
    forced=[v=="store" for v in rules]
    fixed="".join("1" if i%2==0 or forced[i] else "0" for i in range(n))
    stats=dict(fixed=fixed,depth_limit=depth,trace=fit_grid(shapes))
    if arm=="F":
        bank.finish(fixed,"fixed")
        return fixed,dict(stats,actual_fixed=bank.charge(fixed))
    if arm=="E":bank.finish("1"*n,"all")
    else:
        require(arm=="L","arm")
        bank.finish("".join("1" if v else "0" for v in forced),"mandatory")
    taps=requested(shapes,rules,stats["trace"],depth)
    query={(i,a):sum(bank.price(a,j,"probe")*k for j,k in visits.items()) for (i,a),visits in taps.items()}
    obj=lambda m:sum(query.get((i,route(m,i)),0) for i in range(n))
    if arm=="E":
        from optimizer import solve
        w=bank.lower.copy()
        c=[[query.get((i,i-d),0) for d in range(min(depth,i)+1)] for i in range(n)]
        cap=bank.charge(fixed)
        front,_=solve(w,forced,c,0,cap,depth,[[0]*len(row) for row in c],1)
        best=front[0]
        require(best.cost==obj(best.mask) and best.size==bank.charge(best.mask),"DP score")
        return best.mask,dict(stats,score=best.cost,bank_index_bytes=best.size,actual_fixed=cap,
                   n_frontier=len(front),all_weights=w,queries={f"{i}/{a}":v for (i,a),v in query.items()})
    # A layer not fully priced has a valid integer lower bound of 16 B index + 1 B code per unknown tile.
    cand=sorted(feasible_masks(forced,depth),key=lambda m:(obj(m),sum(k for k,b in zip(bank.raw,m) if b=="1"),m))
    best=None;checked=[];rejected=dominated=0
    for m in cand:
        score=obj(m)
        if best is not None and score>best[0]:break
        if best is not None and (score,bank.charge(m),m)>=best:
            dominated+=1;continue
        bank.finish(m,"candidate")
        charge=bank.charge(m)
        if best is not None and (score,charge,m)>=best:
            dominated+=1;continue
        # Common layers cancel. Buy only enough information on omitted fixed levels to prove M <= F.
        if charge>bank.charge(fixed):
            for i,b in enumerate(fixed):
                if b=="1" and m[i]=="0":
                    for j in range(bank.lengths[i]):
                        if charge<=bank.charge(fixed):break
                        bank.price(i,j,"budget")
                if charge<=bank.charge(fixed):break
        enough=charge<=bank.charge(fixed)
        if not enough:
            require(bank.complete(fixed),"unproved infeasibility")
            rejected+=1
        checked.append(dict(mask=m,price=charge,fixed_floor=bank.charge(fixed),ok=enough))
        if enough:best=(score,charge,m)
    require(best is not None and bank.complete(best[2]),"no valid layout")
    for m in cand:
        if (obj(m),bank.charge(m),m)<best:
            require(bank.complete(fixed) and bank.charge(m)>bank.charge(fixed),"unresolved competitor")
    return best[2],dict(stats,score=best[0],bank_index_bytes=best[1],fixed_floor=bank.charge(fixed),fixed_exact=bank.complete(fixed),
                      n_depth_feasible=len(cand),priced=checked,rejected=rejected,pruned_by_same_score=dominated,
                      lower=bank.lower,queries={f"{i}/{a}":v for (i,a),v in query.items()})
class Prices:
    def __init__(self,shapes):
        self.lengths=[((h+255)//256)*((w+255)//256) for h,w,_ in shapes]
        self.raw=[h*w*3 for h,w,_ in shapes]
        self.lower=[n*17 for n in self.lengths]
        self.known=[{} for _ in shapes]
        self.reasons=Counter()
    def price(self,i,j,why):
        v=self.known[i]
        if j not in v:
            q=self.encode(i,j)
            require(0<q<2**24,"length")
            v[j]=q;self.lower[i]+=q-1;self.reasons[why]+=1
        return v[j]
    def finish(self,m,why):
        for i,v in enumerate(m):
            if v=="1":
                for j in range(self.lengths[i]):self.price(i,j,why)
    def charge(self,m):return sum(v for v,k in zip(self.lower,m) if k=="1")
    def complete(self,m):return all(b=="0" or len(a)==n for b,a,n in zip(m,self.known,self.lengths))
def selftest():
    import random
    rnd=random.Random(91013)
    class Sim(Prices):
        def encode(self,i,j):return price[i][j]
    cases=0
    for n in range(5,11):
        for z in range(52):
            h=rnd.randint(520,4100);w=rnd.randint(620,3500)
            dims=[(h>>i,w>>i,3) for i in range(n)]
            rules=["store"]+["store" if rnd.random()<.27 else rnd.choice(["floor","half_up"]) for _ in range(n-1)]
            sizes=Sim(dims).lengths
            price=[[rnd.choice([1,1,1,1]) if z==0 else rnd.randint(1,200000) for i in range(k)] for k in sizes]
            e,ei=decide("E",dims,rules,Sim(dims));l,li=decide("L",dims,rules,Sim(dims))
            require(e==l and ei["bank_index_bytes"]==li["bank_index_bytes"] and ei["score"]==li["score"] and ei["actual_fixed"]>=li["fixed_floor"],"discrepancy")
            cases+=1
    print(cases,"lazy vs fully priced DP cases PASS")


# This function block is appended to the original core/lazy.py.
# Only L is accelerated. All code below operates on a fresh current-input bank.
_original_decide = decide

def _priority(shapes, bank, level, tile):
    """Bytes in the already priced L0 footprint, for ordering only."""
    w0 = shapes[0][1]
    stride0 = (w0 + 255)//256
    h, w, _ = shapes[level]
    y, x = divmod(tile, (w + 255)//256)
    scale = 1 << level
    if (h, w) != (shapes[0][0]//scale, w0//scale) or scale > 8:
        return min(256,h-256*y)*min(256,w-256*x)
    y0,x0 = y*scale, x*scale
    y1 = (min(h,(y+1)*256)*scale+255)//256
    x1 = (min(w,(x+1)*256)*scale+255)//256
    return sum(bank.known[0][r*stride0+c] for r in range(y0,y1) for c in range(x0,x1))

def _certified(shapes,rules,bank,depth):
    # Minimal set containing every forced level and every requested target.
    # A superset cannot improve any request and has strictly larger storage.
    grid=fit_grid(shapes)
    targets=sorted({q[0] for q in grid})
    fixed="".join("1" if r=="store" or i%2==0 else "0" for i,r in enumerate(rules))
    m="".join("1" if r=="store" or i in targets else "0" for i,r in enumerate(rules))
    if any(i-route(m,i)>depth for i in range(len(m))):
        return None,"depth"
    taps=requested(shapes,rules,grid,depth)
    bank.finish(m,"retained_candidate")
    price=bank.charge(m)
    priorities={}
    def order(a,j):
        if (a,j) not in priorities:
            priorities[a,j]=_priority(shapes,bank,a,j)
        return priorities[a,j]
    def floor(a,visits):
        return sum(bank.known[a].get(j,1)*k for j,k in visits.items())
    direct={i:floor(i,taps[i,i]) for i in targets}
    tests=[]
    # Prove strict dominance over each non-direct serving route.
    # Unknown payloads contribute one byte. Exact ties are deliberately not pruned.
    for i in targets:
        for a in range(i-1,max(-1,i-depth-1),-1):
            if (i,a) not in taps:continue
            visits=taps[i,a]
            lb=floor(a,visits)
            if lb<=direct[i]:
                pending=[j for j in visits if j not in bank.known[a]]
                # Select a high-value tile for *both* outstanding inequalities.
                # Only measured lengths can affect admission, never these priorities.
                while pending and lb<=direct[i]:
                    missing=direct[i]+1-lb
                    gap=price-bank.charge(fixed)
                    def benefit(j):
                        k=visits[j]
                        if gap>0 and fixed[a]=="1" and m[a]=="0":
                            k=min(missing,k*gap)
                        return order(a,j)*k
                    j=max(pending,key=lambda t:(benefit(t),-t))
                    pending.remove(j)
                    q=bank.price(a,j,"route_bound")
                    lb+=(q-1)*visits[j]
            if lb<=direct[i]:return None,"route"
            tests.append(dict(request=i,via=a,strict_lower=lb,direct=direct[i]))
    # Fixed is feasible. It suffices to prove that its actual cost is at least price.
    # Both the 16-byte record and one minimum payload byte are included in bank.lower.
    if bank.charge(fixed)<price:
        rest=[(i,j) for i,b in enumerate(fixed) if b=="1" and m[i]=="0"
              for j in range(bank.lengths[i]) if j not in bank.known[i]]
        rest.sort(key=lambda ij:(-order(*ij),ij))
        for i,j in rest:
            bank.price(i,j,"capacity_bound")
            if bank.charge(fixed)>=price:break
    if bank.charge(fixed)<price:return None,"capacity"
    require(bank.complete(m) and bank.charge(m)==price,"candidate")
    return (m,dict(fixed=fixed,depth_limit=depth,trace=grid,score=sum(direct.values()),
             bank_index_bytes=price,fixed_floor=bank.charge(fixed),fixed_exact=bank.complete(fixed),
             lower=list(bank.lower),proof=tests,certificate="strict_direct")),"ok"

def decide(arm,shapes,rules,bank,depth=3):
    if arm!="L":return _original_decide(arm,shapes,rules,bank,depth)
    require(5<=len(shapes)==len(rules)<=12 and rules[0]=="store" and 0<=depth<=3,"bounded graph")
    ans,reason=_certified(shapes,rules,bank,depth)
    if ans is None:
        ans=_original_decide(arm,shapes,rules,bank,depth)
        ans[1]["certificate"]="original_"+reason
    ans[1]["prices"]=[dict(row) for row in bank.known]
    return ans

if __name__=="__main__":selftest()
