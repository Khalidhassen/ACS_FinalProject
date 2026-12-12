"""Five-repeat matrix study plus matched bandwidth and non-FMA compute probes."""
import argparse,datetime,json,math,os,random,shutil,subprocess,sys,time,zipfile
from pathlib import Path
from collect_a2 import cgroups,capture,digest,power
from design_a2 import main_design
from selftest_a2 import environment

P=Path(__file__).resolve().parents[1]

def smoke_design(max_threads):
    cases=[]
    for algorithm in ['dense','csr']:
        for mode in ['scalar','simd']:
            for threads in sorted({1,min(4,max_threads)}):
                cases.append(dict(m=19,k=35,n=23,density=.23,algorithm=algorithm,mode=mode,
                    threads=threads,layout='row',tile=16,kblock=8,structure='uniform',seed=4320,families=['software_smoke']))
        for layout,structure in [('column','uniform'),('row','imbalanced'),('column','banded')]:
            cases.append(dict(m=19,k=35,n=23,density=.23,algorithm=algorithm,mode='simd',threads=1,
                layout=layout,tile=16,kblock=8,structure=structure,seed=4320,families=['software_smoke']))
    return cases

def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--smoke',action='store_true',help='Short software test; not the main experiment')
    a.add_argument('--max-threads',type=int,default=14)
    a.add_argument('--cpus',help='Optional comma-separated allowed guest CPU IDs')
    args=a.parse_args()
    if not 1<=args.max_threads<=14:raise SystemExit('--max-threads must be between 1 and 14 for this laptop study')
    allowed=sorted(os.sched_getaffinity(0))
    selected=list(map(int,args.cpus.split(','))) if args.cpus else allowed[:args.max_threads]
    if not selected or len(set(selected))!=len(selected) or not set(selected)<=set(allowed):raise SystemExit('Invalid CPU list')
    selected=sorted(selected)[:args.max_threads]
    maximum=len(selected)
    os.sched_setaffinity(0,selected)
    for binary,record_name,status in [('a2_bench','selftest.json','correctness'),('a2_roofline','roofline_selftest.json','status')]:
        try:record=json.loads((P/'bin'/record_name).read_text())
        except OSError:raise SystemExit('Build and run both self-test scripts first')
        if record.get(status)!='PASS' or record.get('binary_sha256')!=digest(P/'bin'/binary):
            raise SystemExit('Self-test missing/stale for '+binary)
    session=datetime.datetime.now().astimezone().strftime('%Y%m%d-%H%M%S-%f')
    stage='smoke' if args.smoke else 'main'
    out=P/'data/raw'/('a2-'+stage+'-'+session);out.mkdir(parents=True)
    cases=smoke_design(maximum) if args.smoke else main_design(maximum)
    repeats=2 if args.smoke else 5
    target=.01 if args.smoke else .20
    (out/'design.json').write_text(json.dumps(dict(stage=stage,conditions=cases,repeats=repeats,
        max_threads=maximum,timing_target_seconds=target,repetitions_cap=100000,calibration_repetitions=1),indent=2))
    (out/'session.json').write_text(json.dumps(dict(session=session,stage=stage,python=sys.version,
        originally_allowed_cpus=allowed,selected_guest_cpus=selected,
        physical_topology_caveat='Up to 14 workers matches the laptop physical-core count, but WSL guest IDs are not verified physical-core assignments or P/E/SMT placement.',
        input_seed_policy='Seed 4320 fixed across timing repeats; repetition variation measures timing noise, not variation among independent random matrices.',
        matrix_timing='Two warm-up multiplies; kernel includes zeroing output and OpenMP team/barrier overhead; conversion/reference/input generation excluded.',
        probe_timing='One warm-up pass; large temporal-store streaming add and independent-register AVX2 multiply/add, both non-FMA.',
        cgroups_before=cgroups()),indent=2))
    sources=[p for folder in ['src','scripts'] for p in sorted((P/folder).rglob('*')) if p.is_file() and p.suffix in ['.cpp','.hpp','.py','.sh']]
    binaries=[P/'bin/a2_bench',P/'bin/a2_roofline']
    for source in sources:
        dest=out/'source_snapshot'/source.relative_to(P);dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(source.read_bytes())
    (out/'hashes.json').write_text(json.dumps({str(p.relative_to(P)):digest(p) for p in sources+binaries},indent=2))
    for filename in ['selftest.json','roofline_selftest.json','build_flags.txt','roofline_build_flags.txt',
                     'compiler.txt','scalar_assembly.txt','simd_assembly.txt','roofline_assembly.txt']:
        shutil.copyfile(P/'bin'/filename,out/filename)
    for name,command in [('uname.txt',['uname','-a']),('lscpu.txt',['lscpu']),('memory.txt',['free','-h']),('compiler_version.txt',['g++','--version'])]:
        capture(out,name,command)
    (out/'os-release.txt').write_text(Path('/etc/os-release').read_text())
    topology=[]
    for cpu in selected:
        root=Path(f'/sys/devices/system/cpu/cpu{cpu}/topology')
        topology.append(dict(cpu=cpu,**{f:(root/f).read_text().strip() for f in ['core_id','physical_package_id','thread_siblings_list'] if (root/f).is_file()}))
    (out/'guest_topology.json').write_text(json.dumps(topology,indent=2))
    (out/'predictions.txt').write_text('''AI-assisted main-study hypotheses, after pilot review and before main collection:
1. CSR will likely win at low density; the pilot suggests a cross-over between
   50% and 100% for some shapes. Main data may move or fail to resolve this interval.
2. Contiguous AVX2 updates may help; threading alone may lose for short sparse
   calls because a complete team/barrier is included on each multiply.
3. Static row scheduling may lose on heavily imbalanced sparsity, even at similar
   actual nnz. Banded structure may change locality. These are tested, not assumed.
4. Column layout can favor dense contiguous reductions but hurt sparse gathers;
   no output-layout conversion cost is charged because layout is predefined.
5. Dense/CSR useful working sets crossing caches may change observed performance.
   Matrix data are reused across repetitions; small cases are not DRAM bandwidth tests.
6. Conversion can make sparse lose for a one-off multiply even when the kernel
   wins. Report conversion + R kernels and the measured amortization threshold.
7. The simple row-owned dense baseline is not BLAS-optimized. Its measured
   cross-over is specific to these kernels, layouts, seed, host and CPU placement.
Roofline policy: use algorithm FLOPs and useful logical input/output bytes for
both intensity and streaming bandwidth. No physical memory traffic is measured.
Treat the large-working-set memory envelope as an optimistic model, not a
strict DRAM bound for cached repeated small matrices. Non-FMA compute-probe
throughput is an empirical reference, not a measured architectural maximum.
An optional 150.4 GFLOP/s single-P-core FMA estimate assumes 32 FLOPs/cycle at
4.7 GHz. This is a documented optimistic hardware reference, not the achieved
clock, core type, or non-FMA throughput of an arbitrary WSL worker.
''')
    power(out,'windows_power_before')
    if shutil.which('powershell.exe'):
        capture(out,'windows_cpu.txt',[shutil.which('powershell.exe'),'-NoProfile','-Command',
            'Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors | Format-List'])
    print(f'{stage.upper()}: {len(cases)} matrix conditions x {repeats} repeats; {maximum} guest CPUs available to the study.',flush=True)
    def execute(command,threads,name):
        env,cpus=environment(threads)
        started=datetime.datetime.now().astimezone().isoformat();begin=time.monotonic()
        r=subprocess.run(command,env=env,text=True,capture_output=True,timeout=900)
        elapsed=time.monotonic()-begin
        record=dict(command=command,environment={k:v for k,v in env.items() if k.startswith('OMP_')},
                    started=started,process_wall_seconds=elapsed,exit_code=r.returncode,stderr=r.stderr)
        if r.returncode:
            record['stdout']=r.stdout;(out/(name+'_FAILED.json')).write_text(json.dumps(record,indent=2));raise RuntimeError(r.stderr or name)
        d=json.loads(r.stdout);record['benchmark']=d
        (out/(name+'.json')).write_text(json.dumps(record,indent=2))
        if d['correctness']!='PASS' or d['actual_threads']!=threads or d['thread_cpus']!=cpus or d['thread_affinities']!=[[c] for c in cpus]:
            raise RuntimeError('Correctness or placement mismatch: '+name)
        return d,elapsed
    def matrix(spec,reps,name):
        command=[str(P/'bin/a2_bench'),*map(str,[spec['m'],spec['k'],spec['n'],spec['density']]),
            spec['algorithm'],spec['mode'],str(spec['threads']),spec['layout'],str(spec['tile']),str(spec['kblock']),
            str(reps),str(spec['seed']),spec['structure'],'2000000']
        return execute(command,spec['threads'],name)
    try:
        settings={};estimated=0
        print('Calibrating matrix conditions (progress every 25)...',flush=True)
        for index,spec in enumerate(cases):
            d,process_time=matrix(spec,1,f'calibration_c{index:03d}')
            per=d['seconds_per_multiply'];reps=max(1,min(100000,math.ceil(target/per)))
            overhead=max(0,process_time-d['wall_seconds'])
            estimated+=repeats*(overhead+reps*per+.03)
            settings[index]=dict(repetitions=reps,calibration_seconds_per_multiply=per,observed_process_overhead=overhead)
            if (index+1)%25==0 or index+1==len(cases):print(f'Calibration {index+1}/{len(cases)}',flush=True)
        (out/'calibration_settings.json').write_text(json.dumps(settings,indent=2))
        (out/'runtime_estimate.json').write_text(json.dumps(dict(matrix_remaining_seconds=estimated,
            note='Rough estimate from calibrations; thermal/scheduling changes and probes can extend it.'),indent=2))
        print(f'Estimated remaining matrix runs: {estimated/60:.1f} minutes; actual duration can vary.',flush=True)
        for repeat in range(1,repeats+1):
            order=list(range(len(cases)));random.Random(6320+repeat).shuffle(order)
            for position,index in enumerate(order,1):
                d,_=matrix(cases[index],settings[index]['repetitions'],f'trial_c{index:03d}_r{repeat}')
                if position%10==0 or position==len(order):
                    print(f"Repeat {repeat}/{repeats} | {position}/{len(order)} | latest {d['algorithm']} {d['mode']} t={d['threads']} | PASS",flush=True)
                time.sleep(.03)
        probe_cases=[]
        for threads in sorted({1,maximum}):
            for kind in ['bandwidth','compute']:
                initial_n=(1031 if args.smoke else 16777216) if kind=='bandwidth' else (1000 if args.smoke else 1000000)
                command=[str(P/'bin/a2_roofline'),kind,str(initial_n),'1',str(threads)]
                d,_=execute(command,threads,f'probe_calibration_{kind}_t{threads}')
                if kind=='bandwidth':n=initial_n;reps=max(1,min(200,math.ceil(target/d['seconds_per_pass'])))
                else:n=max(1000,min(500000000,int(initial_n*target/d['seconds_per_pass'])));reps=1
                if args.smoke:reps=1;n=initial_n
                probe_cases.append(dict(kind=kind,n=n,repetitions=reps,threads=threads))
        (out/'probe_design.json').write_text(json.dumps(dict(repeats=repeats,cases=probe_cases),indent=2))
        for repeat in range(1,repeats+1):
            order=probe_cases.copy();random.Random(7340+repeat).shuffle(order)
            for case in order:
                command=[str(P/'bin/a2_roofline'),case['kind'],str(case['n']),str(case['repetitions']),str(case['threads'])]
                execute(command,case['threads'],f"probe_{case['kind']}_t{case['threads']}_r{repeat}")
            print(f'Roofline probes {repeat}/{repeats} | PASS',flush=True)
        (out/'COMPLETE.json').write_text(json.dumps(dict(status='PASS',matrix_trials=len(cases)*repeats,
            probe_trials=len(probe_cases)*repeats,stage=stage),indent=2))
    except Exception as exc:
        (out/'COLLECTION_FAILED.txt').write_text(str(exc)+'\n');raise
    finally:
        power(out,'windows_power_after');(out/'cgroups_after.json').write_text(json.dumps(cgroups(),indent=2))
        (out/'file_hashes.json').write_text(json.dumps({str(p.relative_to(out)):digest(p) for p in sorted(out.rglob('*')) if p.is_file()},indent=2))
        archive=out.with_suffix('.zip')
        with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
            for path in sorted(out.rglob('*')):
                if path.is_file():z.write(path,path.relative_to(out.parent))
        print('Results folder:',out,flush=True);print('Upload ZIP:',archive,flush=True)

if __name__=='__main__':main()
