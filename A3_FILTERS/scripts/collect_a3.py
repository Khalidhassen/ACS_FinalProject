"""Pilot only. Preserve source snapshots, raw samples and failed sessions."""
import argparse,datetime,hashlib,json,math,os,random,shutil,subprocess,sys,time,zipfile
from pathlib import Path
from selftest_a3 import command,verify_metrics

P=Path(__file__).resolve().parents[1]
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def profile(filter_name,target):
    return 0 if filter_name=='bloom' else (math.ceil(-math.log2(target)) if filter_name=='xor' else math.ceil(math.log2(8/target+1)))
def pilot_design(smoke=False):
    specs=[]
    for n in ([257,1024] if smoke else [100000,1000000]):
        for share in [0,50,90]:
            for name in ['bloom','xor','cuckoo']:
                specs.append(dict(filter=name,mode='lookup',n=n,bits=profile(name,.01),target=.01,load=.9,negative_percent=share))
    for target in [.05,.001]:
        for name in ['bloom','xor','cuckoo']:
            specs.append(dict(filter=name,mode='lookup',n=257 if smoke else 100000,bits=profile(name,target),target=target,load=.9,negative_percent=90))
    for bits in [8,12,16]:
        for load in [.5,.9,.97]:
            specs.append(dict(filter='cuckoo',mode='dynamic',n=1024 if smoke else 262144,bits=bits,target=8/(2**bits-1),load=load,negative_percent=90))
    for spec in specs:
        spec.update(seed=4320,queries=113 if smoke else 100000,accuracy=257 if smoke else 200000,samples=31 if smoke else 5000)
    return specs
def capture(out,name,cmd):
    try:
        r=subprocess.run(cmd,capture_output=True,timeout=30);(out/name).write_bytes(r.stdout+r.stderr)
    except Exception as exc:(out/name).write_text('Unavailable: '+str(exc)+'\n')
def power(out,label):
    exe=shutil.which('powershell.exe')
    if exe:capture(out,label+'.txt',[exe,'-NoProfile','-Command','Get-Date -Format o; powercfg /getactivescheme'])
    else:(out/(label+'.txt')).write_text('Windows interop power capture unavailable; record manually.\n')
def cgroups():
    try:
        relative=next(line.split(':',2)[2] for line in Path('/proc/self/cgroup').read_text().splitlines() if line.startswith('0::'))
        group=Path('/sys/fs/cgroup')/relative.lstrip('/');records=[]
        for parent in [group,*group.parents]:
            if not parent.is_relative_to('/sys/fs/cgroup'):break
            records.append(dict(path=str(parent),**{f:(parent/f).read_text().strip() for f in ['cpu.max','cpu.stat','cpuset.cpus.effective'] if (parent/f).is_file()}))
        return records
    except Exception as exc:return dict(unavailable=str(exc))
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pilot',action='store_true',required=True)
    parser.add_argument('--smoke',action='store_true',help='Small software check, not pilot performance evidence')
    parser.add_argument('--cpu',type=int,help='Single allowed Linux guest CPU, default first available')
    args=parser.parse_args();allowed=sorted(os.sched_getaffinity(0));cpu=allowed[0] if args.cpu is None else args.cpu
    if cpu not in allowed:raise SystemExit('Requested CPU is not allowed')
    if not shutil.which('taskset'):raise SystemExit('taskset was not found')
    try:tests=json.loads((P/'bin/selftest.json').read_text())
    except OSError:raise SystemExit('Build and run python3 scripts/selftest_a3.py first')
    if tests.get('status')!='PASS':raise SystemExit('Correctness checks have not passed')
    for binary,expected in tests['binaries_sha256'].items():
        if digest(P/'bin'/binary)!=expected:raise SystemExit('Stale self-test evidence; rerun the checks')
    session=datetime.datetime.now().astimezone().strftime('%Y%m%d-%H%M%S-%f');stage='smoke' if args.smoke else 'pilot'
    out=P/'data/raw'/('a3-'+stage+'-'+session);out.mkdir(parents=True)
    cases=pilot_design(args.smoke);target=.002 if args.smoke else .08
    (out/'design.json').write_text(json.dumps(dict(stage=stage,cases=cases,repeats=2,calibration_repetitions=1,lookup_target_seconds=target),indent=2))
    (out/'session.json').write_text(json.dumps(dict(session=session,stage=stage,python=sys.version,allowed_guest_cpus=allowed,pinned_guest_cpu=cpu,threads=1,
        placement_limit='Guest CPU pinning does not establish physical P/E/SMT placement.',cgroups_before=cgroups(),
        timing='Build includes allocation/initial fill and failed-index bookkeeping; lookup bulk timer includes query array traversal and hashing; latency uses per-query timestamps and a noinline wrapper, uncorrected.',
        accuracy='Negative keys use an odd preimage domain through a bijective permutation; build keys use the disjoint even domain. Accuracy and timing negatives use different ordinal ranges.',
        semantics='Cuckoo may reject inserts; accepted-set false negatives must remain zero. Delete only exact-ledger known-present keys; deleted keys may still be false positives.'),indent=2))
    sources=[p for folder in ['src','scripts'] for p in sorted((P/folder).rglob('*')) if p.is_file() and p.suffix in ['.cpp','.hpp','.py','.sh']]
    for file in sources:
        target_file=out/'source_snapshot'/file.relative_to(P);target_file.parent.mkdir(parents=True,exist_ok=True);target_file.write_bytes(file.read_bytes())
    (out/'hashes.json').write_text(json.dumps({str(p.relative_to(P)):digest(p) for p in sources+[P/'bin'/n for n in tests['binaries_sha256']]},indent=2))
    for file in ['compiler.txt','build_flags.txt','sanitizer_flags.txt','selftest.json']:shutil.copyfile(P/'bin'/file,out/file)
    for name,cmd in [('uname.txt',['uname','-a']),('lscpu.txt',['lscpu']),('memory.txt',['free','-h']),('compiler_version.txt',['g++','--version'])]:capture(out,name,cmd)
    (out/'os-release.txt').write_text(Path('/etc/os-release').read_text())
    (out/'predictions.txt').write_text('''AI-assisted hypotheses before this pilot:
1. Blocked Bloom may benefit from cache-line-local bit probes, at the cost of
   block load variance and more hashes. Its target formula is approximate.
2. XOR may use fewer allocated bits at its achieved FPR, with one-time peeling
   construction cost. Actual 8/12/16-bit packing is tested separately.
3. Cuckoo insertion near high achieved load may require more evictions and fail.
   Rollback must preserve all accepted keys; failures are retained as results.
4. Negative-query share may affect early exits and lookup/tail behavior.
5. Per-query timing can be comparable to clock/wrapper overhead. Retain raw
   samples and baseline; do not subtract percentile values or invent negatives.
6. A failed or partial build must not be presented as a complete set. Cuckoo
   accuracy/positive queries use only actually accepted insertions.
7. Never authorize deletion using only an approximate contains-positive; keep
   exact membership outside the measured filter and verify remaining keys.
This is a pilot, not the required full size/fingerprint/load study or report.
''')
    power(out,'windows_power_before')
    def trial(spec,reps,name):
        cmd=['taskset','-c',str(cpu),*command(spec,reps=reps,dump=False)]
        started=datetime.datetime.now().astimezone().isoformat();start=time.monotonic()
        r=subprocess.run(cmd,text=True,capture_output=True,timeout=600)
        record=dict(command=cmd,started=started,process_wall_seconds=time.monotonic()-start,exit_code=r.returncode,stderr=r.stderr)
        if r.returncode:
            record['stdout']=r.stdout;(out/(name+'_FAILED.json')).write_text(json.dumps(record,indent=2));raise RuntimeError(r.stderr or name)
        d=json.loads(r.stdout);record['benchmark']=d
        (out/(name+'.json')).write_text(json.dumps(record,indent=2))
        verify_metrics(d)
        if d['actual_affinity']!=[cpu] or d['actual_cpu']!=cpu:raise RuntimeError('Placement mismatch')
        return d
    print('Results folder:',out,flush=True)
    try:
        settings={}
        print(f'Calibrating {len(cases)} conditions...',flush=True)
        for i,spec in enumerate(cases):
            d=trial(spec,1,f'calibration_c{i:03d}')
            settings[i]=max(1,min(512,math.ceil(target/d['lookup_seconds'])))
            if (i+1)%10==0:print(f'Calibration {i+1}/{len(cases)}',flush=True)
        (out/'repetitions.json').write_text(json.dumps(settings,indent=2))
        for repeat in [1,2]:
            order=list(range(len(cases)));random.Random(4320+repeat).shuffle(order)
            for position,i in enumerate(order,1):
                d=trial(cases[i],settings[i],f'trial_c{i:03d}_r{repeat}')
                print(f"Pilot {repeat}/2 | {position}/{len(cases)} | {d['filter']} {d['mode']} | "
                      f"{d['lookup_mops_s']:.2f} Mqueries/s | accepted {d['initial_inserted']}/{d['requested_insertions']} | correctness PASS",flush=True)
                time.sleep(.03)
        (out/'COMPLETE.json').write_text(json.dumps(dict(status='PASS',stage=stage,trials=len(cases)*2),indent=2))
    except Exception as exc:(out/'COLLECTION_FAILED.txt').write_text(str(exc)+'\n');raise
    finally:
        power(out,'windows_power_after');(out/'cgroups_after.json').write_text(json.dumps(cgroups(),indent=2))
        (out/'file_hashes.json').write_text(json.dumps({str(p.relative_to(out)):digest(p) for p in sorted(out.rglob('*')) if p.is_file()},indent=2))
        archive=out.with_suffix('.zip')
        with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
            for path in sorted(out.rglob('*')):
                if path.is_file():z.write(path,path.relative_to(out.parent))
        print('Upload ZIP:',archive,flush=True)

if __name__=='__main__':main()
