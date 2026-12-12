"""Full A3 collection with original filter code, declared goals and raw samples."""
import argparse,datetime,json,math,os,random,shutil,subprocess,sys,time,zipfile
from pathlib import Path
from collect_a3 import digest,capture,power,cgroups
from selftest_a3 import command,verify_metrics
from design_main_a3 import main_design,smoke_design,SEEDS

P=Path(__file__).resolve().parents[1]
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--smoke',action='store_true',help='Small software check; not main-study evidence')
    parser.add_argument('--cpu',type=int,help='Allowed Linux guest CPU, default first available')
    args=parser.parse_args();allowed=sorted(os.sched_getaffinity(0));cpu=allowed[0] if args.cpu is None else args.cpu
    if cpu not in allowed:raise SystemExit('Requested CPU is not allowed')
    try:
        tests=json.loads((P/'bin/selftest.json').read_text());extra=json.loads((P/'bin/main_selftest.json').read_text())
    except OSError:raise SystemExit('Run the main launcher or both build/self-test steps first')
    if tests.get('status')!='PASS' or extra.get('status')!='PASS':raise SystemExit('Correctness suite has not passed')
    for name,expected in tests['binaries_sha256'].items():
        if digest(P/'bin'/name)!=expected:raise SystemExit('Stale self-test binary evidence: '+name)
    if extra['original_selftest_sha256']!=digest(P/'bin/selftest.json') or extra['benchmark_sha256']!=digest(P/'bin/a3_bench'):
        raise SystemExit('Stale additional self-test evidence; rerun python3 scripts/selftest_main_a3.py')
    available=next((int(line.split()[1])*1024 for line in Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:')),0)
    if not args.smoke and available<2*1024**3:raise SystemExit('Less than 2 GiB guest RAM available. Close heavy applications and rerun; no collection was started.')
    stage='smoke' if args.smoke else 'main';cases=smoke_design() if args.smoke else main_design()
    seeds=SEEDS[:2] if args.smoke else SEEDS;target=.002 if args.smoke else .12
    session=datetime.datetime.now().astimezone().strftime('%Y%m%d-%H%M%S-%f')
    out=P/'data/raw'/('a3-'+stage+'-'+session);out.mkdir(parents=True)
    (out/'design.json').write_text(json.dumps(dict(stage=stage,cases=cases,repeats=len(seeds),repeat_seeds=seeds,
        calibration_seed=seeds[0],lookup_target_seconds=target,calibration_repetitions=1,repetition_cap=512),indent=2))
    (out/'session.json').write_text(json.dumps(dict(session=session,stage=stage,python=sys.version,threads=1,pinned_guest_cpu=cpu,allowed_guest_cpus=allowed,
        placement='One guest CPU, no verified physical P/E/SMT identity; host DVFS and temperature uncontrolled.',
        seed_policy='Five fixed predeclared pseudo-random input/hash seeds, same seed across cases in a repeat. These are separate filter populations, not five reuses of one unchanged filter.',
        comparison='Profile goal and Bloom constructor sizing target are separate fields. Fingerprint widths determine XOR/Cuckoo accuracy; their target argument is a label.',
        cgroups_before=cgroups(),guest_available_bytes=available,
        timing='Unchanged pilot driver: separate build, bulk lookup, raw instrumented query samples/baseline, dynamic insertion/deletion phases. Samples are never baseline-subtracted.',
        correctness='All accepted members verified before lookup and after update phases. Initial/pressure insertion failures retained; accepted-set PASS does not mean all attempts succeeded.'),indent=2))
    sources=[p for folder in ['src','scripts'] for p in sorted((P/folder).rglob('*')) if p.is_file() and p.suffix in ['.cpp','.hpp','.py','.sh']]
    for file in sources:
        dest=out/'source_snapshot'/file.relative_to(P);dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(file.read_bytes())
    (out/'hashes.json').write_text(json.dumps({str(p.relative_to(P)):digest(p) for p in sources+[P/'bin'/n for n in tests['binaries_sha256']]},indent=2))
    for name in ['compiler.txt','build_flags.txt','sanitizer_flags.txt','selftest.json','main_selftest.json']:shutil.copyfile(P/'bin'/name,out/name)
    for name,cmd in [('uname.txt',['uname','-a']),('lscpu.txt',['lscpu']),('memory.txt',['free','-h']),('compiler_version.txt',['g++','--version'])]:capture(out,name,cmd)
    (out/'os-release.txt').write_text(Path('/etc/os-release').read_text());power(out,'windows_power_before')
    (out/'predictions.txt').write_text('''AI-assisted main hypotheses, after laptop pilot review and before main collection:
1. XOR may save space at its achieved FPR, with higher one-time construction cost.
   Blocked Bloom locality and early exits may change lookup behavior with mix/size.
2. The pilot Bloom sizing input 0.001 produced ~0.00176 FPR, missing a 0.001
   accuracy goal. Retain that configuration as a diagnostic. Use the unchanged
   constructor with sizing input 0.00001 for the main 0.001-goal profile; also
   sample 0.0001. Larger allocation may lower FPR, but all measured results,
   including any remaining goal misses, must be retained.
3. Fingerprints are packed at 8/12/16 bits. Cuckoo power-of-two rounding can
   increase bits/key and lower achieved load; compare against measured accuracy.
4. High-load Cuckoo insertion can fail and rollback. Throughput must distinguish
   attempted from accepted inserts, and report the actual start/end load interval.
5. A 12-bit packed entry can cross machine words; 16-bit storage may trade more
   memory for cheaper accesses. Any speed advantage is tested rather than assumed.
6. Raw p95/p99 include clock/wrapper overhead and interruptions. Retain the
   baseline and never subtract percentiles as though they were matched samples.
7. Five seed repetitions vary both input/hash seeds. Each repeat uses one seed
   consistently across conditions; calibration is not a sixth result.
Single-thread API: conditional read-only thread scaling is not implemented.
''')
    print(f'{stage.upper()}: {len(cases)} conditions x {len(seeds)} repeats; one pinned guest CPU.',flush=True)
    def trial(spec,reps,seed,name):
        passed=dict(spec,seed=seed);cmd=['taskset','-c',str(cpu),*command(passed,reps=reps,dump=False)]
        started=datetime.datetime.now().astimezone().isoformat();t0=time.monotonic()
        r=subprocess.run(cmd,capture_output=True,text=True,timeout=1200)
        record=dict(command=cmd,started=started,process_wall_seconds=time.monotonic()-t0,exit_code=r.returncode,stderr=r.stderr)
        if r.returncode:
            record['stdout']=r.stdout;(out/(name+'_FAILED.json')).write_text(json.dumps(record,indent=2));raise RuntimeError(r.stderr or name)
        d=json.loads(r.stdout);record['benchmark']=d
        (out/(name+'.json')).write_text(json.dumps(record,indent=2))
        verify_metrics(d)
        if d['actual_affinity']!=[cpu] or d['actual_cpu']!=cpu:raise RuntimeError('CPU placement mismatch')
        return d,record['process_wall_seconds']
    try:
        settings={};estimate=0
        print('Calibrating, with progress every 10 conditions. Large builds/checks can take longer.',flush=True)
        for i,spec in enumerate(cases):
            d,total=trial(spec,1,seeds[0],f'calibration_c{i:03d}')
            reps=max(1,min(512,math.ceil(target/d['lookup_seconds'])))
            overhead=max(0,total-d['lookup_seconds']);estimate+=len(seeds)*(overhead+reps*d['lookup_seconds']+.03)
            settings[i]=dict(repetitions=reps,calibration_lookup_seconds=d['lookup_seconds'],observed_process_overhead_seconds=overhead)
            if (i+1)%10==0 or i+1==len(cases):print(f'Calibration {i+1}/{len(cases)}',flush=True)
        (out/'calibration_settings.json').write_text(json.dumps(settings,indent=2))
        (out/'runtime_estimate.json').write_text(json.dumps(dict(estimated_remaining_seconds=estimate,
            limitation='First-seed calibration estimate; failed-insert pressure, other seeds, frequency and host load can change duration.'),indent=2))
        print(f'Estimated remaining collection: {estimate/60:.1f} minutes; actual duration can vary.',flush=True)
        for repeat,seed in enumerate(seeds,1):
            order=list(range(len(cases)));random.Random(6320+repeat).shuffle(order)
            for position,i in enumerate(order,1):
                d,_=trial(cases[i],settings[i]['repetitions'],seed,f'trial_c{i:03d}_r{repeat}')
                if position%5==0 or position==len(order):
                    print(f"Repeat {repeat}/{len(seeds)} | {position}/{len(order)} | {d['filter']} {d['mode']} | "
                          f"accepted {d['initial_inserted']}/{d['requested_insertions']} | correctness PASS",flush=True)
                time.sleep(.03)
        (out/'COMPLETE.json').write_text(json.dumps(dict(status='PASS',stage=stage,trials=len(cases)*len(seeds)),indent=2))
    except Exception as exc:(out/'COLLECTION_FAILED.txt').write_text(str(exc)+'\n');raise
    finally:
        power(out,'windows_power_after');(out/'cgroups_after.json').write_text(json.dumps(cgroups(),indent=2))
        (out/'file_hashes.json').write_text(json.dumps({str(p.relative_to(out)):digest(p) for p in sorted(out.rglob('*')) if p.is_file()},indent=2))
        archive=out.with_suffix('.zip')
        with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
            for p in sorted(out.rglob('*')):
                if p.is_file():z.write(p,p.relative_to(out.parent))
        print('Results folder:',out,flush=True);print('Upload ZIP:',archive,flush=True)
if __name__=='__main__':main()
