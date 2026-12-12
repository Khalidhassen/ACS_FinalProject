"""Correctness checks only; these are never performance-study measurements."""
import json,subprocess
from pathlib import Path
P=Path(__file__).resolve().parents[1];exe=P/'bin/a1_bench'
mask=(1<<64)-1
for threads,total in [(1,1),(1,10003),(2,10003),(3,10003),(4,10003),(8,10003)]:
    d=json.loads(subprocess.check_output([str(exe),str(threads),str(total)],text=True))
    expected=0
    for t in range(threads):
        n=total//threads+(t<total%threads);x=0x123456789abcdef0+t
        for _ in range(n):x=(x*6364136223846793005+1442695040888963407)&mask
        expected^=x
    assert d['correctness']=='PASS' and int(d['checksum'])==expected,(threads,total,d)
    assert d['total_iterations']==total and d['threads']==threads
    assert d['wall_seconds']>0 and d['process_cpu_seconds']>=0
for args in [('0','10'),('65','100'),('4','3'),('1','-1'),('x','10')]:
    assert subprocess.run([str(exe),*args],capture_output=True).returncode!=0,args
print('PASS: six independently recomputed checksum cases and five invalid-input cases.')
