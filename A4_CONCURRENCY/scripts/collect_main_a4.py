"""Full A4 laptop collection; freeze original pilot code and retain all results."""
import argparse,datetime,json,math,os,random,shutil,subprocess,sys,time,zipfile
from pathlib import Path
from collect_a4 import capture,power,cgroups,topology
from selftest_a4 import P,digest,command,metrics
from design_main_a4 import design,SEEDS

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--smoke',action='store_true',help='Small software check, not main performance evidence');args=parser.parse_args()
    allowed=sorted(os.sched_getaffinity(0))
    if len(allowed)<2:raise SystemExit('At least two allowed guest CPUs are required')
    tests=json.loads((P/'bin/selftest.json').read_text());extra=json.loads((P/'bin/main_selftest.json').read_text())
    if tests['status']!='PASS' or extra['status']!='PASS':raise SystemExit('Run the original and main correctness suites first')
    if extra['original_selftest_sha256']!=digest(P/'bin/selftest.json'):raise SystemExit('Stale base test evidence')
    for record in [tests,extra]:
        for name,h in record['binaries_sha256'].items():
            if digest(P/'bin'/name)!=h:raise SystemExit('Stale binary test evidence: '+name)
    available=next((int(s.split()[1])*1024 for s in Path('/proc/meminfo').read_text().splitlines() if s.startswith('MemAvailable:')),0)
    if not args.smoke and available<512*1024**2:raise SystemExit('Less than 512 MiB guest memory available; close heavy applications and retry')
    stage='smoke' if args.smoke else 'main';seeds=SEEDS[:2] if args.smoke else SEEDS;cases=design(allowed,args.smoke);target=.002 if args.smoke else .15
    session=datetime.datetime.now().astimezone().strftime('%Y%m%d-%H%M%S-%f');out=P/'data/raw'/f'a4-{stage}-{session}';out.mkdir(parents=True)
    (out/'design.json').write_text(json.dumps(dict(stage=stage,cases=cases,repeats=len(seeds),repeat_seeds=seeds,calibration_seed=seeds[0],target_timed_seconds=target,round_cap=256,counter_iteration_cap=50000000),indent=2))
    (out/'session.json').write_text(json.dumps(dict(session=session,stage=stage,allowed_guest_cpus=allowed,python=sys.version,cgroups_before=cgroups(),guest_available_bytes=available,
        coordinator_revision='v3_posix_semaphore_coordinator',
        placement='First T allowed guest CPUs, one pinned worker per CPU. Physical P/E/SMT mapping, host frequency and temperature remain unverified.',
        seed_policy='Five predeclared table input/trace seeds shared across conditions in each repeat; counters have no randomized input and use five timing repeats.',
        timing='Frozen pilot driver: summed fresh-table batch timers include release/operations/completion; exclude construction, prefill, ready wait, joins and validation. Separate sampled latency pass with raw uncorrected baseline.',
        workload='Fixed N total attempts per table round; N is key universe/fresh insert batch, not resident count for every workload. lookup N resident; insert empty to N; mixed/update start N/2.',
        fairness='Strategies share fixed bucket layout and seed/trace parameters. Operation amounts calibrate separately, and actual successful mixed returns can differ with schedule. Attempted throughput is primary.',
        limitations='Guest CPU pinning does not fix physical execution resources. OS statistics are not hardware cycles/misses. PMU probe is capability-only; no unavailable counter values are invented.'),indent=2))
    (out/'predictions.txt').write_text('''AI-assisted main predictions, after the 96-trial laptop pilot and before main collection:
1. The pilot showed stripe lookup gains flattening at high worker counts and
   global-mutex regressions relative to one worker. Test whether those patterns
   persist across 10k/100k/1M universes, up to 16 workers and five input seeds.
2. The pilot's eight-worker padded/packed atomic throughput ratio was ~14.5x.
   Retain all main layouts/repeats, including one-worker and true-shared controls.
   More workers or padding need not improve every result; do not infer HITM
   counts from elapsed time. The guest reports 64-byte lines but native P/E/SMT
   placement, host thermal state and clock frequency remain uncontrolled.
3. Insert-only must remain successful fresh insertion; repeated duplicate checks
   are a different workload. Resets/validation stay outside the batch timer.
4. Hot mixed access may limit stripe scaling; hot-key locality and success/hit
   rates can also change, so this is not a pure isolation of lock contention.
5. p95/p99 include timestamp/wrapper costs and lock wait. Retain raw samples and
   interleaved baselines, never subtract percentiles. Short update/insert traces
   and release/completion overhead can matter at small N.
6. Interpret strong scaling with Amdahl plus growing overhead. Effective fit
   fractions are not measured lock fractions; retain superlinear/sub-one speedup
   cases without clipping them into a misleading physical conclusion.
7. Keep original/full-worker race and reference tests. The pilot TSan passed;
   the pilot PMU capability probe failed with errno 2. Recheck both capabilities
   in this session. Do not convert unsupported events into measured zeros.
This design adds sizes/seeds/workers with the same pilot table/driver; coordinator revision 3 uses POSIX ready/start/done semaphores for Helgrind compatibility.
''')
    sources=[f for folder in ['src','scripts'] for f in sorted((P/folder).rglob('*')) if f.is_file() and f.suffix in ['.cpp','.hpp','.py','.sh']]
    for f in sources:
        dest=out/'source_snapshot'/f.relative_to(P);dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(f.read_bytes())
    (out/'hashes.json').write_text(json.dumps({str(f.relative_to(P)):digest(f) for f in sources+[P/'bin'/n for n in extra['binaries_sha256']]},indent=2))
    for f in sorted((P/'bin').glob('*')):
        if f.is_file() and f.suffix in ['.txt','.json']:shutil.copyfile(f,out/f.name)
    for name,cmd in [('uname.txt',['uname','-a']),('lscpu.txt',['lscpu']),('memory.txt',['free','-h'])]:capture(out,name,cmd)
    (out/'os-release.txt').write_text(Path('/etc/os-release').read_text());(out/'guest_cpu_topology.json').write_text(json.dumps(topology(allowed),indent=2))
    for name in ['perf_event_paranoid','kptr_restrict']:
        f=Path('/proc/sys/kernel')/name
        if f.is_file():(out/(name+'.txt')).write_text(f.read_text())
    power(out,'windows_power_before')
    print(f'{stage.upper()}: {len(cases)} conditions × {len(seeds)} repeats = {len(cases)*len(seeds)} trials. Up to {max(c["threads"] for c in cases)} pinned guest workers.',flush=True)
    def trial(spec,amount,seed,name):
        passed=dict(spec,seed=seed) if spec['kind']=='table' else spec
        cmd=command(passed,amount);started=datetime.datetime.now().astimezone().isoformat();t0=time.monotonic()
        r=subprocess.run(cmd,capture_output=True,text=True,timeout=1200)
        record=dict(command=cmd,started=started,process_wall_seconds=time.monotonic()-t0,exit_code=r.returncode,stderr=r.stderr)
        if r.returncode:
            record['stdout']=r.stdout;(out/(name+'_FAILED.json')).write_text(json.dumps(record,indent=2));raise RuntimeError(r.stderr or name)
        d=json.loads(r.stdout);record['benchmark']=d;(out/(name+'.json')).write_text(json.dumps(record,indent=2));metrics(d)
        return d,record['process_wall_seconds']
    try:
        r=subprocess.run([str(P/'bin/pmu_probe')],capture_output=True,text=True,timeout=30)
        (out/'pmu_probe.json').write_text(json.dumps(dict(exit_code=r.returncode,stdout=r.stdout,stderr=r.stderr,probe_only=True),indent=2))
        if r.returncode:raise RuntimeError('PMU probe failed: '+r.stderr)
        print('Hardware counters:',json.loads(r.stdout)['status'],'(capability only)',flush=True)
        settings={};estimate=0
        for i,spec in enumerate(cases):
            cal=1 if spec['kind']=='table' else (1000 if args.smoke else 100000)
            d,process=trial(spec,cal,seeds[0],f'calibration_c{i:03d}')
            if spec['kind']=='table':
                amount=max(1,min(256,math.ceil(target/d['total_seconds'])))
                estimate+=len(seeds)*(max(0,process-d['bulk_driver_wall_seconds'])+amount*d['bulk_driver_wall_seconds']+.02)
            else:
                amount=max(1000,min(50000000,math.ceil(cal*target/d['total_seconds'])))
                estimate+=len(seeds)*(max(0,process-d['total_seconds'])+d['total_seconds']*amount/cal+.02)
            settings[i]=dict(amount=amount,calibration_amount=cal)
            if (i+1)%10==0 or i+1==len(cases):print(f'Calibration {i+1}/{len(cases)}',flush=True)
        (out/'settings.json').write_text(json.dumps(settings,indent=2));(out/'runtime_estimate.json').write_text(json.dumps(dict(estimated_remaining_seconds=estimate,limitation='First-seed calibration estimate, including reset/verification. Host load, seeds and contention can change duration.'),indent=2))
        print(f'Estimated remaining collection: {estimate/60:.1f} minutes; actual time can vary.',flush=True)
        for repeat,seed in enumerate(seeds,1):
            order=list(range(len(cases)));random.Random(6320+repeat).shuffle(order)
            for position,i in enumerate(order,1):
                d,_=trial(cases[i],settings[i]['amount'],seed,f'trial_c{i:03d}_r{repeat}')
                if position%5==0 or position==len(cases):print(f'Repeat {repeat}/{len(seeds)} | {position}/{len(cases)} | {d["kind"]} | {d["threads"]} workers | PASS',flush=True)
                time.sleep(.02)
        (out/'COMPLETE.json').write_text(json.dumps(dict(status='PASS',stage=stage,trials=len(cases)*len(seeds)),indent=2))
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
