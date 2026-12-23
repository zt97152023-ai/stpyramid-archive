"""Bounded resource dynamic program for ordered image levels. Costs are integers."""
from typing import NamedTuple
from itertools import product
class Plan(NamedTuple):
    cost:int
    size:int
    mask:str

def pareto(seq):
    # Fixed tie order: lower cost, then lower size, then bit string.
    best=None
    for x in sorted(seq,key=lambda s:(s.size,s.cost,s.mask)):
        if best is None or x.cost<best:
            yield x
            best=x.cost

def solve(weights,forced,cost,base,cap,depth,memory,mem_cap):
    """F(i,last) contains the exact size/cost frontier up through level i."""
    states={-1:[Plan(0,base,"")]}
    width=[]
    for i,w in enumerate(weights):
        nxt={}
        for last,group in states.items():
            for store in ((1,) if forced[i] or i==0 else (1,0)):
                k=i if store else last
                if i-k>depth or memory[i][i-k]>mem_cap:continue
                add=w if store else 0
                nxt.setdefault(k,[]).extend(Plan(u.cost+cost[i][i-k],u.size+add,u.mask+str(store)) for u in group if u.size+add<=cap)
        states={j:list(pareto(v)) for j,v in nxt.items() if v}
        width.append(sum(len(v) for v in states.values()))
    return sorted(pareto(u for group in states.values() for u in group)),width

def evaluate(mask,weights,forced,cost,base,cap,depth,memory,mem_cap):
    if not mask.startswith("1") or len(mask)!=len(weights) or set(mask)-{"0","1"}:return None
    size=base;val=0
    for i,b in enumerate(mask):
        if b=="1":anchor=i;size+=weights[i]
        elif forced[i]:return None
        d=i-anchor
        if d>depth or memory[i][d]>mem_cap or size>cap:return None
        val+=cost[i][d]
    return Plan(val,size,mask)

def exhaustive(weights,forced,cost,base,cap,depth,memory,mem_cap):
    # Independent objective oracle: inspect each feasible mask's nearest preceding bit.
    out=[]
    for tail in product("01",repeat=len(weights)-1):
        m="1"+"".join(tail)
        if any(f and m[i]=="0" for i,f in enumerate(forced)):continue
        size=base+sum(k for k,b in zip(weights,m) if b=="1")
        if size>cap:continue
        ds=[i-m.rfind("1",0,i+1) for i in range(len(m))]
        if max(ds)>depth or any(memory[j][d]>mem_cap for j,d in enumerate(ds)):continue
        out.append(Plan(sum(cost[j][d] for j,d in enumerate(ds)),size,m))
    return sorted(out)

def greedy(seed,*args):
    u=seed
    while True:
        candidates=[]
        for i,b in enumerate(u.mask):
            if b=="1":continue
            v=evaluate(u.mask[:i]+"1"+u.mask[i+1:],*args)
            if v and v.cost<u.cost:candidates.append((-(u.cost-v.cost)/(v.size-u.size),v))
        if not candidates:return u
        u=min(candidates)[1]

def test():
    import random
    g=random.Random(4617)
    for _ in range(320):
        n=g.randrange(1,11);w=[g.randrange(1,60) for i in range(n)]
        must=[True]+[g.random()<.22 for _ in range(n-1)]
        cost=[[g.randrange(8) for k in range(i+1)] for i in range(n)]
        mem=[[g.randrange(20) for k in range(i+1)] for i in range(n)]
        a=w,must,cost,19,g.randrange(18,20+sum(w)),g.randrange(5),mem,16
        r,_=solve(*a);e=exhaustive(*a)
        ref=[v for j,v in enumerate(e) if all(p.size>v.size for p in e[:j])]
        if r!=ref:raise ValueError((a,r,ref))
    print("320 exact comparisons PASS")
if __name__=="__main__":test()
