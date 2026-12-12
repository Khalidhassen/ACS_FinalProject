"""Main design: five predefined seed repetitions; no filter implementation changes."""
import json
from collect_a3 import profile
from selftest_a3 import mix

SEEDS=[mix((4320+(i+1)*0x9e3779b97f4a7c15)&((1<<64)-1)) for i in range(5)]

def main_design(sizes=(1000000,5000000,10000000),capacities=(1048576,8388608),small=False):
    cases={}
    def add(family,name,mode,n,bits,target,load=.9,negative=90,goal=None):
        spec=dict(filter=name,mode=mode,n=n,bits=bits,target=target,load=load,negative_percent=negative,
                  queries=113 if small else 200000,accuracy=257 if small else (5000000 if bits>=12 else 2000000),samples=31 if small else 10000)
        # Target changes Bloom allocation; XOR/Cuckoo use explicit width instead.
        # Share identical controls rather than repeat the same computational case.
        key=json.dumps({k:v for k,v in spec.items() if k!='target' or name=='bloom'},sort_keys=True)
        if key not in cases:cases[key]=dict(spec,goal=goal,families=[])
        if family not in cases[key]['families']:cases[key]['families'].append(family)
        if goal is not None:cases[key]['goal']=goal
    for n in sizes:
        for goal in [.05,.01,.001]:
            for negative in [0,50,90]:
                for name in ['bloom','xor','cuckoo']:
                    # Pilot's 0.001 Bloom sizing missed the 0.001 FPR goal.
                    # Keep the original as a diagnostic; test a larger allocation
                    # via the EXISTING constructor's tighter sizing input.
                    target=.00001 if name=='bloom' and goal==.001 else goal
                    add('profiles',name,'lookup',n,profile(name,goal),target,negative=negative,goal=goal)
        for name in ['xor','cuckoo']:
            for bits in [8,12,16]:
                add('fingerprints',name,'lookup',n,bits,(1 if name=='xor' else 8)/(2**bits-(name=='cuckoo')))
    for capacity in capacities:
        for bits in [8,12,16]:
            for load in [.5,.75,.9,.95,.97,.985]:
                add('dynamic','cuckoo','dynamic',capacity,bits,8/(2**bits-1),load=load)
    for target in [.001,.0001]:
        add('bloom_sizing','bloom','lookup',sizes[0],0,target,goal=.001)
    return list(cases.values())

def smoke_design():
    all_cases=main_design(sizes=(257,1024,4096),capacities=(1024,4096),small=True)
    result=[]
    for spec in all_cases:
        keep=('profiles' in spec['families'] and spec['n']==257 and spec['goal']==.001 and spec['negative_percent']==90)
        keep|=('fingerprints' in spec['families'] and spec['n']==1024 and spec['bits']==16)
        keep|=('dynamic' in spec['families'] and spec['n']==1024 and spec['load'] in [.5,.985])
        keep|=('bloom_sizing' in spec['families'])
        if keep:result.append(spec)
    return result

if __name__=='__main__':
    cases=main_design()
    print(json.dumps(dict(conditions=len(cases),trials=len(cases)*5,
        families={name:sum(name in c['families'] for c in cases) for name in ['profiles','fingerprints','dynamic','bloom_sizing']},
        seed_policy='Five predetermined pseudo-random hash/input seeds, shared across conditions within each repeat.'),indent=2))
