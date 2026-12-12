"""Independent float32 recurrence and bandwidth checks for the new probes."""
import hashlib,json,math,struct,subprocess
from pathlib import Path
from selftest_a2 import environment

P=Path(__file__).resolve().parents[1]
B=P/'bin/a2_roofline'
def f32(v):return struct.unpack('f',struct.pack('f',v))[0]
def main():
    cases=[]
    for threads in [1,2,4]:
        env,cpus=environment(threads)
        for kind in ['bandwidth','compute']:
            for n in [1,19,1031]:
                r=subprocess.run([str(B),kind,str(n),'3',str(threads)],env=env,capture_output=True,text=True,timeout=30)
                if r.returncode:raise RuntimeError(r.stderr)
                d=json.loads(r.stdout)
                if kind=='bandwidth':expected=sum((i%17-8)*.25+(i%13-6)*.5 for i in range(n))
                else:
                    expected=0
                    for t in range(threads):
                        for acc in range(8):
                            v=1.125+acc*.125+t
                            for _ in range(n):v=f32(f32(v*f32(1-2**-24))+f32(2**-24))
                            expected+=v*8
                assert d['checksum']==expected,(kind,n,threads,d['checksum'],expected)
                assert d['thread_affinities']==[[cpu] for cpu in cpus] and d['thread_cpus']==cpus
                assert d['actual_threads']==threads and d['correctness']=='PASS'
                assert math.isclose(d['wall_seconds']/3,d['seconds_per_pass'])
                assert d['flops_per_pass']==(n if kind=='bandwidth' else 128*n*threads)
                cases.append(dict(kind=kind,n=n,threads=threads))
    for args in [['bad','1','1','1'],['compute','0','1','1'],['bandwidth','1','0','1'],['compute','1','1','0']]:
        assert subprocess.run([str(B),*args],capture_output=True).returncode!=0
    (P/'bin/roofline_selftest.json').write_text(json.dumps(dict(status='PASS',cases=cases,
        binary_sha256=hashlib.sha256(B.read_bytes()).hexdigest(),valid_cases=len(cases),invalid_cases=4),indent=2))
    print(f'PASS: {len(cases)} independent roofline-probe checks and 4 invalid-input checks.')
if __name__=='__main__':main()
