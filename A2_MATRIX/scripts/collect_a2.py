"""Stage 1: correctness-gated pilot; full experiment schedule follows pilot review."""
import argparse
import datetime
import hashlib
import itertools
import json
import math
import os
import random
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from selftest_a2 import environment

P = Path(__file__).resolve().parents[1]
BINARY = P/'bin/a2_bench'

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def capture(out, name, command):
    try:
        r = subprocess.run(command, capture_output=True, timeout=30)
        (out/name).write_bytes(r.stdout + r.stderr)
    except Exception as exc:
        (out/name).write_text('Unavailable: '+str(exc)+'\n')

def power(out, label):
    executable = shutil.which('powershell.exe')
    if executable:
        capture(out, label+'.txt', [executable, '-NoProfile', '-Command',
                                   'Get-Date -Format o; powercfg /getactivescheme'])
    else:
        (out/(label+'.txt')).write_text('Windows power capture unavailable; document policy manually.\n')

def cgroups():
    text = Path('/proc/self/cgroup').read_text()
    path = next(line.split(':',2)[2] for line in text.splitlines() if line.startswith('0::'))
    group = Path('/sys/fs/cgroup')/path.lstrip('/')
    result = []
    for parent in [group, *group.parents]:
        if not parent.is_relative_to('/sys/fs/cgroup'):
            break
        record = {'path': str(parent)}
        for filename in ['cpu.max','cpu.stat','cpuset.cpus.effective']:
            if (parent/filename).is_file():
                record[filename] = (parent/filename).read_text().strip()
        result.append(record)
    return result

def pilot_design(parallel):
    conditions = []
    def add(shape, density, threads, layout='row', structure='uniform', modes=('scalar','simd')):
        for algorithm, mode in itertools.product(['dense','csr'], modes):
            conditions.append(dict(m=shape[0],k=shape[1],n=shape[2], density=density,
                                   algorithm=algorithm,mode=mode,threads=threads,
                                   layout=layout,structure=structure,tile=64,kblock=32,seed=4320))
    for density in [.001,.01,.1,.5,1]:
        add((256,256,256), density, 1)
    for density, threads in itertools.product([.01,.5],[1,parallel]):
        add((512,256,96), density, threads)
    add((256,256,256), .1, 1, layout='column')
    for structure in ['uniform','imbalanced']:
        add((512,256,96), .1, parallel, structure=structure, modes=('simd',))
    # Preserve a unique design even if a user intentionally tests one CPU only.
    return list({json.dumps(c,sort_keys=True): c for c in conditions}.values())

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pilot', action='store_true', required=True)
    parser.add_argument('--cpus', help='Optional comma-separated Linux guest CPU IDs; default first four allowed')
    args = parser.parse_args()
    allowed = sorted(os.sched_getaffinity(0))
    selected = list(map(int,args.cpus.split(','))) if args.cpus else allowed[:4]
    if not selected or len(set(selected)) != len(selected) or not set(selected).issubset(allowed):
        raise SystemExit('--cpus must name distinct CPUs in this process affinity set')
    parallel = min(4, len(selected))
    # Narrow the collector to this recorded set. OpenMP then binds each worker to
    # an individual listed place. No changes to other processes or CPU quotas.
    os.sched_setaffinity(0, selected)
    if not BINARY.is_file() or not (P/'bin/selftest.json').is_file():
        raise SystemExit('Run bash scripts/build_a2.sh and python3 scripts/selftest_a2.py first')
    test = json.loads((P/'bin/selftest.json').read_text())
    if test.get('correctness') != 'PASS' or test.get('binary_sha256') != digest(BINARY):
        raise SystemExit('Missing or stale self-test evidence; rerun python3 scripts/selftest_a2.py')
    session = datetime.datetime.now().astimezone().strftime('%Y%m%d-%H%M%S-%f')
    out = P/'data/raw'/('a2-pilot-'+session)
    out.mkdir(parents=True)
    print('Pilot folder:', out, flush=True)
    power(out, 'windows_power_before')
    sources = [p for folder in ['src','scripts'] for p in sorted((P/folder).rglob('*'))
               if p.is_file() and p.suffix in ['.cpp','.hpp','.py','.sh']]
    for source in sources:
        target = out/'source_snapshot'/source.relative_to(P)
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(source.read_bytes())
    for filename in ['compiler.txt','build_flags.txt','scalar_assembly.txt','simd_assembly.txt','selftest.json']:
        shutil.copyfile(P/'bin'/filename,out/filename)
    (out/'hashes.json').write_text(json.dumps({str(p.relative_to(P)):digest(p) for p in [*sources,BINARY]},indent=2))
    for label, command in [('uname.txt',['uname','-a']),('lscpu.txt',['lscpu']),
                           ('memory.txt',['free','-h']),('compiler_version.txt',['g++','--version'])]:
        capture(out,label,command)
    (out/'os-release.txt').write_text(Path('/etc/os-release').read_text())
    conditions = pilot_design(parallel)
    (out/'design.json').write_text(json.dumps(dict(stage='pilot',repeats=2,conditions=conditions,
        timing_target_seconds=.15, calibration_repetitions=3, repetitions_cap=100000),indent=2))
    (out/'session.json').write_text(json.dumps(dict(session=session,python=sys.version,
        originally_allowed_cpus=allowed,selected_guest_cpus=selected,
        binding='OpenMP singleton places, OMP_PROC_BIND=TRUE; guest CPU IDs do not establish physical cores or SMT pairing.',
        timing='Two warm-up multiplies, then repeated complete multiplies; includes per-multiply OpenMP region/barrier overhead.',
        data='Same seed and shape/density/structure give the same mathematical inputs across modes, layouts and kernels.',
        conversion='Count, allocation and fill timed once per process; outside multiplication timer.',
        reference='Exhaustive double reference up to 2M m*k*n; otherwise 2048 deterministic sampled cells and all-output finite check.',
        cgroups_before=cgroups()),indent=2))
    (out/'predictions.txt').write_text('''AI-assisted hypotheses recorded before this pilot, not findings:
1. CSR may win at low density because it skips zero A entries; near dense inputs,
   index traffic and repeated output updates can remove that benefit.
2. AVX2 may help contiguous output-column updates; column-major CSR requires
   gathers and reductions and may lose to the simpler row-major implementation.
3. Four workers may help sufficiently large independent rows, but short sparse
   calls may be dominated by team/barrier overhead, and imbalanced rows may hurt.
4. Dense-to-CSR conversion can outweigh saved multiply time for one-off calls.
5. Cache and bandwidth limits will require a larger size sweep after this pilot.
Controls: identical mathematical inputs; fixed tile=64 and dense kblock=32;
explicit scalar/AVX2 paths; no fast-math or FMA contraction; row-static threading.
Dense computation never skips zero A entries. Algorithm GFLOP/s uses dense 2MKN
or sparse 2*nnz*N separately; runtime is the primary cross-algorithm comparison.
This pilot is not the full required size/thread/tile/roofline study.
''')
    def run_trial(spec, reps, filename):
        env, cpus = environment(spec['threads'])
        command = [str(BINARY),*map(str,[spec['m'],spec['k'],spec['n'],spec['density']]),
            spec['algorithm'],spec['mode'],str(spec['threads']),spec['layout'],
            str(spec['tile']),str(spec['kblock']),str(reps),str(spec['seed']),spec['structure'],'2000000']
        started = datetime.datetime.now().astimezone().isoformat()
        r = subprocess.run(command,env=env,capture_output=True,text=True,timeout=180)
        record = dict(command=command,environment={k:v for k,v in env.items() if k.startswith('OMP_')},
                      started=started,exit_code=r.returncode,stderr=r.stderr)
        if r.returncode:
            record['stdout']=r.stdout
            (out/(filename+'_failed.json')).write_text(json.dumps(record,indent=2))
            raise RuntimeError(r.stderr or 'Benchmark failed')
        result = json.loads(r.stdout)
        record['benchmark']=result
        (out/(filename+'.json')).write_text(json.dumps(record,indent=2))
        assert result['correctness']=='PASS'
        assert result['thread_affinities']==[[c] for c in cpus], 'Worker affinity differs from requested places'
        assert result['thread_cpus']==cpus and result['actual_threads']==spec['threads']
        assert result['repetitions']==reps and result['wall_seconds']>0
        assert math.isclose(result['wall_seconds']/reps,result['seconds_per_multiply'])
        return result
    try:
        repetitions = {}
        print(f'Calibrating {len(conditions)} pilot conditions...',flush=True)
        for index,spec in enumerate(conditions):
            result=run_trial(spec,3,f'calibration_{index:03d}')
            repetitions[index]=max(2,min(100000,math.ceil(.15/result['seconds_per_multiply'])))
        (out/'repetitions.json').write_text(json.dumps(repetitions,indent=2))
        for repeat in [1,2]:
            order=list(range(len(conditions)))
            random.Random(4320+repeat).shuffle(order)
            for position,index in enumerate(order,1):
                spec=conditions[index]
                result=run_trial(spec,repetitions[index],f'trial_c{index:03d}_r{repeat}')
                print(f"Pilot {repeat}/2 | {position}/{len(order)} | {spec['algorithm']} {spec['mode']} "
                      f"t={spec['threads']} | {result['seconds_per_multiply']*1000:.4f} ms | PASS",flush=True)
                time.sleep(.05)
        (out/'COMPLETE.json').write_text(json.dumps(dict(status='PASS',trials=len(conditions)*2),indent=2))
    except Exception as exc:
        (out/'COLLECTION_FAILED.txt').write_text(str(exc)+'\n')
        raise
    finally:
        power(out,'windows_power_after')
        (out/'cgroups_after.json').write_text(json.dumps(cgroups(),indent=2))
        (out/'file_hashes.json').write_text(json.dumps({str(p.relative_to(out)):digest(p)
            for p in sorted(out.rglob('*')) if p.is_file()},indent=2))
        archive=out.with_suffix('.zip')
        with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
            for path in sorted(out.rglob('*')):
                if path.is_file():
                    z.write(path,path.relative_to(out.parent))
        print('Results folder:',out,flush=True)
        print('Upload ZIP:',archive,flush=True)

if __name__=='__main__':
    main()
