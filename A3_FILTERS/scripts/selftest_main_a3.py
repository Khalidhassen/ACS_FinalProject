"""Retain the original suite and add tighter Bloom sizing / wide-seed checks."""
import hashlib,json,os,subprocess
from pathlib import Path
from selftest_a3 import main as original_tests,command,oracle
from design_main_a3 import SEEDS

P=Path(__file__).resolve().parents[1]
def main():
    original_tests()
    cpu=min(os.sched_getaffinity(0));cases=[]
    for seed in [0,(1<<64)-1,SEEDS[0]]:
        choices=[('bloom',0,.00001),('bloom',0,.0001)]
        choices += [(name,bits,(1 if name=='xor' else 8)/(2**bits-(name=='cuckoo'))) for name in ['xor','cuckoo'] for bits in [8,12,16]]
        for name,bits,target in choices:
            spec=dict(filter=name,n=257,bits=bits,target=target,seed=seed)
            r=subprocess.run(['taskset','-c',str(cpu),*command(spec)],capture_output=True,text=True,timeout=30)
            if r.returncode:raise RuntimeError(r.stderr)
            oracle(json.loads(r.stdout));cases.append(spec)
    result=dict(status='PASS',additional_python_reference_cases=len(cases),cases=cases,
        original_selftest_sha256=hashlib.sha256((P/'bin/selftest.json').read_bytes()).hexdigest(),
        benchmark_sha256=hashlib.sha256((P/'bin/a3_bench').read_bytes()).hexdigest())
    (P/'bin/main_selftest.json').write_text(json.dumps(result,indent=2)+'\n')
    print(f'PASS: {len(cases)} additional main-profile/wide-seed reference checks.')
if __name__=='__main__':main()
