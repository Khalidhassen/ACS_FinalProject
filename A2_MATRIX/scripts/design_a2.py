"""Predefined main-study matrix. Deduplicate shared controls across study families."""
import json

def main_design(max_threads=14):
    counts=sorted({t for t in [1,2,4,8,14,max_threads] if t<=max_threads})
    by_key={}
    def add(family,shape,density,algorithm,mode='simd',threads=1,layout='row',tile=64,kblock=32,structure='uniform'):
        spec=dict(m=shape[0],k=shape[1],n=shape[2],density=density,algorithm=algorithm,
                  mode=mode,threads=threads,layout=layout,tile=tile,kblock=kblock,structure=structure,seed=4320)
        key=json.dumps(spec,sort_keys=True)
        if key not in by_key:
            by_key[key]=dict(spec,families=[])
        if family not in by_key[key]['families']:
            by_key[key]['families'].append(family)
    shapes=[(256,256,256),(768,768,768),(1024,768,128)]
    for shape in shapes:
        for density in [.001,.005,.01,.025,.05,.1,.25,.5,.75,1]:
            for algorithm in ['dense','csr']:
                add('density',shape,density,algorithm)
        for density in [.01,.5,1]:
            for algorithm in ['dense','csr']:
                for mode in ['scalar','simd']:
                    add('baseline',shape,density,algorithm,mode=mode)
    for shape in shapes[1:]:
        for density in [.01,.5]:
            for algorithm in ['dense','csr']:
                for mode in ['scalar','simd']:
                    for threads in counts:
                        add('scaling',shape,density,algorithm,mode=mode,threads=threads)
    for size in [16,32,64,128,256,512,1024,2048]:
        for threads in sorted({1,max_threads}):
            for algorithm in ['dense','csr']:
                add('size',(size,size,size),.01,algorithm,threads=threads)
    for shape in [shapes[0],shapes[-1]]:
        for density in [.01,.5]:
            for threads in sorted({1,min(4,max_threads)}):
                for algorithm in ['dense','csr']:
                    for layout in ['row','column']:
                        add('layout',shape,density,algorithm,threads=threads,layout=layout)
    for shape in shapes[1:]:
        for tile in [16,64,128]:
            for kblock in [8,32,128]:
                add('tiling',shape,.1,'dense',tile=tile,kblock=kblock)
        for tile in [8,32,64,128,256]:
            if tile<=shape[2]:
                add('tiling',shape,.1,'csr',tile=tile)
        for density in [.01,.1]:
            for threads in sorted({1,max_threads}):
                for algorithm in ['dense','csr']:
                    for structure in ['uniform','banded','imbalanced']:
                        add('structure',shape,density,algorithm,threads=threads,structure=structure)
    for density in [.5,.75,1]:
        for algorithm in ['dense','csr']:
            add('conversion',(64,64,64),density,algorithm)
    return list(by_key.values())

if __name__=='__main__':
    cases=main_design()
    print(json.dumps(dict(conditions=len(cases),trials=len(cases)*5,
          families={name:sum(name in c['families'] for c in cases)
                    for name in sorted({f for c in cases for f in c['families']})}),indent=2))
