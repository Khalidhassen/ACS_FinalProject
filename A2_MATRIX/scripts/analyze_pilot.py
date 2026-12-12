"""Audit a completed pilot and produce a small CSV; plotting follows full collection."""
import argparse
import csv
import hashlib
import json
import math
import statistics
from pathlib import Path

P = Path(__file__).resolve().parents[1]

def check(condition, message):
    if not condition:
        raise RuntimeError(message)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('session',help='Pilot results directory, not the ZIP')
    args=parser.parse_args()
    out=Path(args.session).resolve()
    design=json.loads((out/'design.json').read_text())
    complete=json.loads((out/'COMPLETE.json').read_text())
    check(complete['status']=='PASS','Collector did not complete successfully')
    manifest=json.loads((out/'file_hashes.json').read_text())
    for name,expected in manifest.items():
        path=(out/name).resolve()
        check(path.is_relative_to(out),'Unsafe manifest path')
        check(hashlib.sha256(path.read_bytes()).hexdigest()==expected,'Raw byte hash mismatch: '+name)
    source_hashes=json.loads((out/'hashes.json').read_text())
    for name,expected in source_hashes.items():
        if name.startswith(('src/','scripts/')):
            check(hashlib.sha256((out/'source_snapshot'/name).read_bytes()).hexdigest()==expected,'Archived source mismatch: '+name)
            check(hashlib.sha256((P/name).read_bytes()).hexdigest()==expected,'Installed source differs from pilot: '+name)
    test=json.loads((out/'selftest.json').read_text())
    check(test['correctness']=='PASS','Self-tests did not pass')
    check(test['binary_sha256']==source_hashes['bin/a2_bench'],'Self-test binary differs from collection binary')
    conditions=design['conditions']
    expected_files={f'trial_c{i:03d}_r{r}.json' for i in range(len(conditions)) for r in range(1,design['repeats']+1)}
    check({p.name for p in out.glob('trial_*.json')}==expected_files,'Trial coverage mismatch')
    check(complete['trials']==len(expected_files),'Completed-trial count mismatch')
    original_inputs={}
    summaries=[]
    for i,spec in enumerate(conditions):
        trials=[]
        for repeat in range(1,design['repeats']+1):
            record=json.loads((out/f'trial_c{i:03d}_r{repeat}.json').read_text())
            d=record['benchmark']
            check(record['exit_code']==0 and d['correctness']=='PASS','Trial failed')
            for field in ['m','k','n','algorithm','mode','threads','layout','structure','tile','kblock','seed']:
                check(d[field]==spec[field],'Condition mismatch: '+field)
            check(d['requested_density']==spec['density'],'Density mismatch')
            check(d['actual_threads']==spec['threads'],'Thread team mismatch')
            env=record['environment']
            places=[int(v.strip('{}')) for v in env['OMP_PLACES'].split(',')]
            check(d['thread_affinities']==[[cpu] for cpu in places],'Binding mismatch')
            check(d['thread_cpus']==places,'Worker CPU mismatch')
            check(d['max_scaled_error']<=1,'Reference tolerance exceeded')
            for field in ['wall_seconds','seconds_per_multiply','conversion_seconds','gflops']:
                check(math.isfinite(d[field]) and d[field]>=0,'Invalid metric: '+field)
            check(d['wall_seconds']>0,'Nonpositive timer')
            check(math.isclose(d['seconds_per_multiply']*d['repetitions'],d['wall_seconds'],rel_tol=1e-10),'Timing identity failed')
            ops=2*d['n']*(d['m']*d['k'] if d['algorithm']=='dense' else d['nnz'])
            check(d['algorithm_flops_per_multiply']==ops,'Incorrect operation count')
            check(math.isclose(d['gflops'],ops/d['seconds_per_multiply']/1e9,rel_tol=1e-10,abs_tol=1e-12),'Incorrect GFLOP/s')
            check(math.isclose(d['actual_density'],d['nnz']/(d['m']*d['k']),rel_tol=1e-12,abs_tol=1e-12),'Incorrect actual density')
            key=tuple(d[f] for f in ['m','k','n','requested_density','structure','seed'])
            fingerprint=(d['nnz'],d['checksum'],d['sum_squares'])
            if key in original_inputs:
                check(fingerprint==original_inputs[key],'Mathematical outputs disagree across implementations')
            else:
                original_inputs[key]=fingerprint
            trials.append(d)
        summaries.append(dict(condition=i,**spec,actual_density=trials[0]['actual_density'],nnz=trials[0]['nnz'],
            median_ms=statistics.median(t['seconds_per_multiply'] for t in trials)*1000,
            min_ms=min(t['seconds_per_multiply'] for t in trials)*1000,
            max_ms=max(t['seconds_per_multiply'] for t in trials)*1000,
            median_conversion_ms=statistics.median(t['conversion_seconds'] for t in trials)*1000,
            reference_check=trials[0]['reference_check'],correctness='PASS'))
    processed=P/'data/processed'/out.name
    processed.mkdir(parents=True,exist_ok=False)
    with (processed/'pilot_summary.csv').open('w',newline='') as handle:
        writer=csv.DictWriter(handle,fieldnames=list(summaries[0]))
        writer.writeheader();writer.writerows(summaries)
    (processed/'validation.json').write_text(json.dumps(dict(status='PASS',trials=len(expected_files),
        conditions=len(conditions),independent_selftest_cases=test['valid_cases'],
        raw_files_hashed=len(manifest),note='Pilot only: no full-study completion or grade claim.'),indent=2)+'\n')
    print(f'PASS: {len(expected_files)} trials, {len(conditions)} conditions, source and raw-byte hashes verified.')
    print('Pilot summary:',processed/'pilot_summary.csv')

if __name__=='__main__':
    main()
