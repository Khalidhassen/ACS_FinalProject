"""A4 main conditions and seeds declared after the 96-trial laptop pilot."""
from selftest_a4 import mix
SEEDS=[mix((6320+(i+1)*0x9e3779b97f4a7c15)&((1<<64)-1)) for i in range(5)]
def design(allowed,smoke=False):
    counts=[t for t in ([1,2] if smoke else [1,2,4,8,16]) if t<=len(allowed)]
    sizes=[200,1000] if smoke else [10000,100000,1000000]
    cases=[]
    for n in sizes:
        for t in counts:
            for strategy in ['coarse','striped']:
                for workload in ['lookup','insert','update','mixed']:
                    cases.append(dict(kind='table',strategy=strategy,workload=workload,distribution='uniform',n=n,threads=t,cpus=allowed[:t]))
                cases.append(dict(kind='table',strategy=strategy,workload='mixed',distribution='hot',n=n,threads=t,cpus=allowed[:t]))
    for t in counts:
        for layout in ['packed','padded','shared']:cases.append(dict(kind='counter',layout=layout,threads=t,cpus=allowed[:t]))
    return cases
