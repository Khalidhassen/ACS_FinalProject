"""Collect a first A4 pilot; keep raw bytes, setup evidence and unsupported probes."""
import argparse,datetime,hashlib,json,math,os,random,shutil,subprocess,sys,time,zipfile
from pathlib import Path
from selftest_a4 import digest,command,metrics
P=Path(__file__).resolve().parents[1]

def design(allowed,smoke=False):
    counts=[t for t in ([1,2] if smoke else [1,2,4,8]) if t<=len(allowed)]
    cases=[]
    for t in counts:
        for strategy in ['coarse','striped']:
            for workload in ['lookup','insert','update','mixed']:
                cases.append(dict(kind='table',strategy=strategy,workload=workload,distribution='uniform',n=200 if smoke else 100000,threads=t,seed=4320,cpus=allowed[:t]))
    for t in sorted(set([1,counts[-1]])):
        for strategy in ['coarse','striped']:
            cases.append(dict(kind='table',strategy=strategy,workload='mixed',distribution='hot',n=200 if smoke else 100000,threads=t,seed=4320,cpus=allowed[:t]))
    for t in counts:
        for layout in ['packed','padded','shared']:
            cases.append(dict(kind='counter',layout=layout,threads=t,cpus=allowed[:t]))
    return cases

def capture(out,name,cmd):
    try:
        r=subprocess.run(cmd,capture_output=True,timeout=30);(out/name).write_bytes(r.stdout+r.stderr)
    except Exception as exc:(out/name).write_text('Unavailable: '+str(exc)+'\n')
def power(out,label):
    exe=shutil.which('powershell.exe')
    if exe:capture(out,label+'.txt',[exe,'-NoProfile','-Command','Get-Date -Format o; powercfg /getactivescheme'])
    else:(out/(label+'.txt')).write_text('Windows power capture unavailable; record manually.\n')
def cgroups():
    try:
        relative=next(x.split(':',2)[2] for x in Path('/proc/self/cgroup').read_text().splitlines() if x.startswith('0::'))
        group=Path('/sys/fs/cgroup')/relative.lstrip('/');rows=[]
        for parent in [group,*group.parents]:
            if not parent.is_relative_to('/sys/fs/cgroup'):break
            rows.append(dict(path=str(parent),**{f:(parent/f).read_text().strip() for f in ['cpu.max','cpu.stat','cpuset.cpus.effective'] if (parent/f).is_file()}))
        return rows
    except Exception as exc:return dict(unavailable=str(exc))
def topology(allowed):
    rows=[]
    for cpu in allowed:
        root=Path('/sys/devices/system/cpu')/f'cpu{cpu}';row=dict(cpu=cpu)
        for rel in ['topology/core_id','topology/physical_package_id','topology/thread_siblings_list','cpufreq/scaling_governor','cpufreq/scaling_cur_freq']:
            f=root/rel
            if f.is_file():row[rel]=f.read_text().strip()
        for cache in sorted((root/'cache').glob('index*')):
            row[str(cache.relative_to(root))]={f.name:f.read_text().strip() for f in cache.iterdir() if f.name in ['level','type','size','coherency_line_size','shared_cpu_list']}
        rows.append(row)
    return rows

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--pilot',action='store_true',required=True)
    parser.add_argument('--smoke',action='store_true',help='Small software check; not laptop pilot evidence')
    args=parser.parse_args();allowed=sorted(os.sched_getaffinity(0))
    if len(allowed)<2:raise SystemExit('At least two allowed guest CPUs are needed for A4')
    tests=json.loads((P/'bin/selftest.json').read_text())
    if tests['status']!='PASS':raise SystemExit('Self-tests did not pass')
    for name,h in tests['binaries_sha256'].items():
        if digest(P/'bin'/name)!=h:raise SystemExit('Stale self-test binary evidence: '+name)
    stage='smoke' if args.smoke else 'pilot';cases=design(allowed,args.smoke)
    session=datetime.datetime.now().astimezone().strftime('%Y%m%d-%H%M%S-%f');out=P/'data/raw'/f'a4-{stage}-{session}';out.mkdir(parents=True)
    lookup_target=.002 if args.smoke else .12
    (out/'design.json').write_text(json.dumps(dict(stage=stage,cases=cases,repeats=2,calibration_table_rounds=1,calibration_counter_iterations=1000 if args.smoke else 100000,target_timed_seconds=lookup_target),indent=2))
    (out/'session.json').write_text(json.dumps(dict(session=session,stage=stage,allowed_guest_cpus=allowed,python=sys.version,cgroups_before=cgroups(),
        placement='First T allowed Linux guest CPUs, one pinned worker per distinct guest CPU. Physical P/E/SMT identity and host frequency/temperature are unverified.',
        timing='Batch timer excludes thread creation, affinity, ready wait, table reset/prefill and final-state validation. It includes wakeup and completion notification. One excluded warmup, repeated fresh table rounds, one separate sampled latency pass.',
        operations='lookup: N resident keys, half intended hits; insert: fresh distinct N keys into empty table; update: 20% find/40% insert/40% erase; mixed: 70% find/15% insert/15% erase, initially N/2 resident keys.',
        correctness='Full final per-key accepted-update balance and exact snapshot after every table round; found values checked; read-only queries checked exactly. Mixed concurrent returns additionally covered by bounded linearizable histories, not a global proof.',
        counter_scope='Separate atomic RMW microbenchmark: packed 8B / padded 64B per-thread slots plus shared true-contention control. Counter geometry assumes 64-byte lines; guest cache metadata retained.',
        limitations='Fixed pilot seed and two timing repeats, no main-study size sweep yet. PMU probe tests capability only; it is not a table counter measurement.'),indent=2))
    (out/'predictions.txt').write_text('''AI-assisted predictions recorded before A4 pilot collection:
1. With the same bucket layout/traces, lock striping may help uniform concurrent
   access, but lock/allocator costs and hot keys can limit or reverse its benefit.
2. A one-worker or small-batch case may not benefit from more locks. Retain
   regressions rather than claiming all striped configurations must win.
3. Packed independent atomic counters may share 64-byte cache lines and scale
   worse than padded slots. One-worker results and a truly shared counter are
   controls; padding does not remove true contention. Guest CPUs may be SMT
   siblings or otherwise affected by the WSL host, so do not claim physical
   core placement or measured coherence events from timings alone.
4. Sampled p95/p99 include mutex wait, timestamps and a wrapper. Keep raw
   baseline samples; do not subtract percentiles or produce negative timings.
5. Insert-only must mean fresh successful insertion, not repeated duplicate
   checks after a table fills. Reset each table outside the batch timer.
6. A final-size check alone can miss wrong per-key state or invalid return
   values. Add full per-key update balances, private-key sequential references,
   competing duplicate operations and bounded history linearizability checks.
7. No lock-free reads of resizable buckets and no unsynchronized shared size
   counter. Use one owner lock per bucket and quiescent snapshots after join.
This is a pilot. Full size/thread/seed coverage, final plots/report and Amdahl
analysis follow review. Probe counter/race-tool failures are retained explicitly.
''')
    sources=[f for folder in ['src','scripts'] for f in sorted((P/folder).rglob('*')) if f.is_file() and f.suffix in ['.cpp','.hpp','.py','.sh']]
    for f in sources:
        to=out/'source_snapshot'/f.relative_to(P);to.parent.mkdir(parents=True,exist_ok=True);to.write_bytes(f.read_bytes())
    (out/'hashes.json').write_text(json.dumps({str(f.relative_to(P)):digest(f) for f in sources+[P/'bin'/n for n in tests['binaries_sha256']]},indent=2))
    for name in ['compiler.txt','build_flags.txt','sanitizer_flags.txt','tsan_flags.txt','tsan_build.txt','tsan_build_status.txt','selftest.json','tsan_stdout.txt','tsan_stderr.txt','helgrind_stdout.txt','helgrind_stderr.txt']:
        if (P/'bin'/name).is_file():shutil.copyfile(P/'bin'/name,out/name)
    for name,cmd in [('uname.txt',['uname','-a']),('lscpu.txt',['lscpu']),('memory.txt',['free','-h'])]:capture(out,name,cmd)
    (out/'os-release.txt').write_text(Path('/etc/os-release').read_text());(out/'guest_cpu_topology.json').write_text(json.dumps(topology(allowed),indent=2))
    for name in ['perf_event_paranoid','kptr_restrict']:
        f=Path('/proc/sys/kernel')/name
        if f.is_file():(out/(name+'.txt')).write_text(f.read_text())
    power(out,'windows_power_before')
    print(f'{stage.upper()}: {len(cases)} conditions × 2 repeats. First T guest CPUs pinned; no physical-core mapping claim.',flush=True)
    def trial(spec,amount,name):
        cmd=command(spec,amount);started=datetime.datetime.now().astimezone().isoformat();t0=time.monotonic()
        r=subprocess.run(cmd,capture_output=True,text=True,timeout=600)
        record=dict(command=cmd,started=started,process_wall_seconds=time.monotonic()-t0,exit_code=r.returncode,stderr=r.stderr)
        if r.returncode:
            record['stdout']=r.stdout;(out/(name+'_FAILED.json')).write_text(json.dumps(record,indent=2));raise RuntimeError(r.stderr or name)
        d=json.loads(r.stdout);record['benchmark']=d;(out/(name+'.json')).write_text(json.dumps(record,indent=2));metrics(d)
        return d,record['process_wall_seconds']
    try:
        r=subprocess.run([str(P/'bin/pmu_probe')],capture_output=True,text=True,timeout=30)
        (out/'pmu_probe.json').write_text(json.dumps(dict(exit_code=r.returncode,stdout=r.stdout,stderr=r.stderr,probe_only=True),indent=2))
        if r.returncode:raise RuntimeError('PMU probe failed unexpectedly: '+r.stderr)
        probe=json.loads(r.stdout);print('Hardware counters:',probe['status'],'(capability probe only)',flush=True)
        settings={};estimate=0
        for i,spec in enumerate(cases):
            cal_amount=1 if spec['kind']=='table' else (1000 if args.smoke else 100000)
            d,process=trial(spec,cal_amount,f'calibration_c{i:03d}')
            if spec['kind']=='table':
                amount=max(1,min(256,math.ceil(lookup_target/d['total_seconds'])))
                estimate+=2*(max(0,process-d['bulk_driver_wall_seconds'])+amount*d['bulk_driver_wall_seconds']+.02)
            else:
                amount=max(1000,min(50000000,math.ceil(cal_amount*lookup_target/d['total_seconds'])))
                estimate+=2*(max(0,process-d['total_seconds'])+d['total_seconds']*amount/cal_amount+.02)
            settings[i]=dict(amount=amount,calibration_amount=cal_amount)
            if (i+1)%8==0 or i+1==len(cases):print(f'Calibration {i+1}/{len(cases)}',flush=True)
        (out/'settings.json').write_text(json.dumps(settings,indent=2));(out/'runtime_estimate.json').write_text(json.dumps(dict(estimated_remaining_seconds=estimate,limitation='Calibration estimate includes reset/verification overhead; contention and host activity can change runtime.'),indent=2))
        print(f'Estimated remaining collection: {estimate/60:.1f} minutes. Race tool: {tests["race_detector"]["status"]}.',flush=True)
        for repeat in [1,2]:
            order=list(range(len(cases)));random.Random(4320+repeat).shuffle(order)
            for position,i in enumerate(order,1):
                d,_=trial(cases[i],settings[i]['amount'],f'trial_c{i:03d}_r{repeat}')
                if position%4==0 or position==len(cases):print(f'Repeat {repeat}/2 | {position}/{len(cases)} | {d["kind"]} | {d["threads"]} workers | PASS',flush=True)
                time.sleep(.02)
        (out/'COMPLETE.json').write_text(json.dumps(dict(status='PASS',stage=stage,trials=2*len(cases)),indent=2))
    except Exception as exc:(out/'COLLECTION_FAILED.txt').write_text(str(exc)+'\n');raise
    finally:
        power(out,'windows_power_after');(out/'cgroups_after.json').write_text(json.dumps(cgroups(),indent=2))
        (out/'file_hashes.json').write_text(json.dumps({str(f.relative_to(out)):digest(f) for f in sorted(out.rglob('*')) if f.is_file()},indent=2))
        archive=out.with_suffix('.zip')
        with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
            for f in sorted(out.rglob('*')):
                if f.is_file():z.write(f,f.relative_to(out.parent))
        print('Results folder:',out,flush=True);print('Upload ZIP:',archive,flush=True)
if __name__=='__main__':main()
