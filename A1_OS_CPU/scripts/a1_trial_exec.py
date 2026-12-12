"""Runs inside the transient systemd service; captures actual controls and counters."""
import json, os, subprocess, sys
from pathlib import Path

def parse_stat(path):
    return {k:int(v) for k,v in (line.split() for line in path.read_text().splitlines())}
relative=next(x.split(':',2)[2].strip() for x in Path('/proc/self/cgroup').read_text().splitlines() if x.startswith('0::'))
root=Path('/sys/fs/cgroup');group=root/relative.lstrip('/')
if not (group/'cpu.max').is_file():raise SystemExit('Cannot locate service cpu.max: '+str(group))
ancestors=[];p=group
while True:
    if (p/'cpu.max').exists():ancestors.append({'path':str(p.relative_to(root)),'cpu_max':(p/'cpu.max').read_text().strip()})
    if p==root:break
    p=p.parent
before=parse_stat(group/'cpu.stat')
result=subprocess.run(sys.argv[1:],text=True,capture_output=True)
after=parse_stat(group/'cpu.stat')
if result.returncode:raise SystemExit(result.stderr or result.stdout or 'Benchmark failed')
bench=json.loads(result.stdout)
if bench['correctness']!='PASS':raise SystemExit('Correctness failed')
print(json.dumps({'cgroup':relative,'actual_affinity':sorted(os.sched_getaffinity(0)),
    'ancestor_cpu_limits':ancestors,'cpu_max':(group/'cpu.max').read_text().strip(),
    'cpu_stat_delta':{k:after[k]-before.get(k,0) for k in after},'benchmark':bench},indent=2))
