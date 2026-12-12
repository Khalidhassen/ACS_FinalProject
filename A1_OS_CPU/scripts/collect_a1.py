"""Native WSL/Linux collection. Requires the successful systemd quota capability pilot."""
import argparse, datetime, hashlib, itertools, json, os, random, shutil, subprocess, sys, time, zipfile
from pathlib import Path
P=Path(__file__).resolve().parents[1]
a=argparse.ArgumentParser();a.add_argument('--pilot',action='store_true');args=a.parse_args()
cpus=sorted(os.sched_getaffinity(0))
if len(cpus)<4:raise SystemExit('This design requires at least four available guest CPUs.')
if not (P/'bin/a1_bench').is_file():raise SystemExit('Build first: bash scripts/build_a1.sh')
subprocess.run(['sudo','-v'],check=True)
session=datetime.datetime.now().astimezone().strftime('%Y%m%d-%H%M%S-%f')
out=P/'data/raw'/('a1-'+('pilot-' if args.pilot else 'study-')+session);out.mkdir(parents=True)
def record_windows_power(label):
    exe=shutil.which('powershell.exe')
    if not exe:
        (out/(label+'.txt')).write_text('Unavailable: Windows interop command not found. Record power policy manually.')
        return
    try:
        p=subprocess.run([exe,'-NoProfile','-Command','Get-Date -Format o; powercfg /getactivescheme'],capture_output=True,timeout=20)
        (out/(label+'.txt')).write_bytes(p.stdout+p.stderr)
    except Exception as exc:
        (out/(label+'.txt')).write_text('Power capture unavailable: '+str(exc))
record_windows_power('windows_power_before')
mode='pilot' if args.pilot else 'main study' 
(out/'predictions.txt').write_text(f'''Recorded {datetime.datetime.now().astimezone().isoformat()}, before this {mode}.
AI-assisted hypotheses:
1. With four independent workers and no quota, widening the affinity set from one
   to two/four guest CPUs may improve aggregate throughput, subject to host placement.
2. A quota limits aggregate CPU time: 100% is one CPU-time equivalent, even with four CPUs allowed.
3. Under a 50% or 100% cap, allowing more CPUs may provide little throughput benefit;
   burst execution and throttling can change the measured effects.
4. One worker will not gain four-way compute parallelism just because four CPUs are allowed.
5. Requested affinity is a guest CPU set, not a physical-core or SMT placement guarantee.
Pitfall corrected: quotas are per-cgroup aggregate budgets, not per-thread percentages.
Results can differ from these predictions; retain all repeats and counter observations.
''')
for name,command in [('uname',['uname','-a']),('lscpu',['lscpu']),('compiler',['g++','--version']),('memory',['free','-h']),('systemd',['systemd','--version'])]:
    r=subprocess.run(command,text=True,capture_output=True);(out/(name+'.txt')).write_text(r.stdout+r.stderr)
for name in ['src/a1_bench.cpp','scripts/build_a1.sh','scripts/collect_a1.py','scripts/a1_trial_exec.py']:
    src=P/name;target=out/'source_snapshot'/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(src.read_bytes())
(out/'hashes.json').write_text(json.dumps({name:hashlib.sha256((P/name).read_bytes()).hexdigest() for name in ['src/a1_bench.cpp','bin/a1_bench','scripts/collect_a1.py','scripts/a1_trial_exec.py']},indent=2))
(out/'os-release.txt').write_text(Path('/etc/os-release').read_text())
(out/'session.json').write_text(json.dumps({'session':session,'mode':mode,'available_guest_cpus':cpus,'affinity_semantics':'Linux guest placement; physical core and SMT placement not established','python':sys.version,'main_cases':90 if not args.pilot else 4,'power_policy':'Windows power snapshots captured through interop where available; otherwise explicitly unavailable.','counter_window':'cpu.stat brackets the entire benchmark subprocess including startup/warmup/checking; benchmark wall and CPU timers bracket work release through joins only.'},indent=2))

def run_trial(name,threads,width,quota,total):
    mask=cpus[:width];unit='a1-'+session+'-'+name.replace('_','-')
    command=['sudo','-n','systemd-run','--quiet','--wait','--pipe','--collect','--unit='+unit,
        '--property=CPUAccounting=yes','--property=CPUAffinity='+' '.join(map(str,mask))]
    if quota is not None:command+=['--property=CPUQuota='+str(quota)+'%','--property=CPUQuotaPeriodSec=100ms']
    command+=['/usr/bin/python3',str(P/'scripts/a1_trial_exec.py'),str(P/'bin/a1_bench'),str(threads),str(total)]
    (out/(name+'_command.json')).write_text(json.dumps(command,indent=2))
    r=subprocess.run(command,text=True,capture_output=True)
    (out/(name+'_stderr.txt')).write_text(r.stderr)
    if r.returncode:
        (out/(name+'_failed_stdout.txt')).write_text(r.stdout);raise RuntimeError(name+': '+r.stderr+r.stdout)
    d=json.loads(r.stdout);d.update({'trial':name,'threads_requested':threads,'affinity_width_requested':width,'quota_percent_requested':quota,'total_iterations_requested':total})
    if d['actual_affinity']!=mask:raise RuntimeError('Affinity mismatch: '+str(d))
    expected='max' if quota is None else str(quota*1000)
    maxval,period=d['cpu_max'].split()
    if maxval!=expected or (quota is not None and period!='100000'):raise RuntimeError('Quota mismatch: '+str(d))
    if d['benchmark']['total_iterations']!=total:raise RuntimeError('Work count mismatch')
    (out/(name+'.json')).write_text(json.dumps(d,indent=2))
    print(name, 'seconds=',round(d['benchmark']['wall_seconds'],3),'CPU/wall=',round(d['benchmark']['cpu_seconds_per_wall_second'],3),'throttled_periods=',d['cpu_stat_delta'].get('nr_throttled'),flush=True)
    return d

try:
    # Fixed total work across thread counts; calibrate once on one guest CPU, without quota.
    cal=run_trial('calibration',4,1,None,40_000_000)
    elapsed=cal['benchmark']['wall_seconds']
    total=max(100_000_000,min(4_000_000_000,int(40_000_000*2.0/elapsed)))
    (out/'calibration_settings.json').write_text(json.dumps({'target_unrestricted_one_cpu_seconds':2,'total_iterations':total,'note':'Calibrated once; fixed work is then identical for every main condition.'},indent=2))
    if args.pilot:
        cases=[(4,1,None),(4,4,None),(4,4,50),(4,4,100)]
        for i,(t,w,q) in enumerate(cases):run_trial(f'pilot_{i+1}',t,w,q,total);time.sleep(1)
    else:
        cases=list(itertools.product([4],[1,2,4],[None,50,100,200]))
        cases+=list(itertools.product([1],[1,4],[None,100,200]))
        (out/'design.json').write_text(json.dumps({'repeats':5,'fixed_total_iterations':total,'cases':[{'threads':t,'affinity_width':w,'quota_percent':q} for t,w,q in cases]},indent=2))
        for repeat in range(1,6):
            order=cases.copy();random.Random(4320+repeat).shuffle(order)
            for t,w,q in order:
                name=f'r{repeat}_t{t}_a{w}_q{q if q is not None else "max"}'
                run_trial(name,t,w,q,total);time.sleep(1)
except Exception as exc:
    (out/'COLLECTION_FAILED.txt').write_text(str(exc));print('Stopped; preserve this failed session:',out,file=sys.stderr);raise
finally:
    record_windows_power('windows_power_after')
    archive=out.with_suffix('.zip')
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for p in sorted(out.rglob('*')):
            if p.is_file():z.write(p,p.relative_to(out.parent))
    print('Results folder:',out,flush=True);print('Upload ZIP:',archive,flush=True)
