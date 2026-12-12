"""Audit A3 pilot coverage and samples without interpreting target FPR as a guarantee."""
import argparse,csv,hashlib,json,math,statistics
from pathlib import Path
from collect_a3 import pilot_design
from selftest_a3 import verify_metrics

P=Path(__file__).resolve().parents[1]
def require(condition,message):
    if not condition:raise RuntimeError(message)
def wilson(positive,n):
    z=1.959963984540054;p=positive/n;denom=1+z*z/n
    center=(p+z*z/(2*n))/denom;half=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/denom
    return max(0,center-half),min(1,center+half)
def validate(out,write=True):
    out=Path(out).resolve();manifest=json.loads((out/'file_hashes.json').read_text())
    require({str(p.relative_to(out)) for p in out.rglob('*') if p.is_file()}==set(manifest)|{'file_hashes.json'},'Raw file coverage mismatch')
    for name,expected in manifest.items():
        path=(out/name).resolve();require(path.is_relative_to(out),'Unsafe raw path')
        require(hashlib.sha256(path.read_bytes()).hexdigest()==expected,'Raw byte hash mismatch: '+name)
    design=json.loads((out/'design.json').read_text());complete=json.loads((out/'COMPLETE.json').read_text())
    require(complete['status']=='PASS' and complete['stage']==design['stage'],'Incomplete collection')
    cases=design['cases'];require(cases==pilot_design(design['stage']=='smoke'),'Condition design changed')
    require(design['repeats']==2,'Unexpected pilot repeats')
    expected_trials={f'trial_c{i:03d}_r{r}.json' for i in range(len(cases)) for r in [1,2]}
    require({p.name for p in out.glob('trial_*.json')}==expected_trials,'Trial coverage mismatch')
    require(complete['trials']==len(expected_trials),'Completion count mismatch')
    hashes=json.loads((out/'hashes.json').read_text())
    for name,expected in hashes.items():
        if name.startswith(('src/','scripts/')):
            require(hashlib.sha256((out/'source_snapshot'/name).read_bytes()).hexdigest()==expected,'Archived source mismatch: '+name)
            require(hashlib.sha256((P/name).read_bytes()).hexdigest()==expected,'Installed source mismatch: '+name)
    tests=json.loads((out/'selftest.json').read_text());require(tests['status']=='PASS','Self-tests did not pass')
    for name,h in tests['binaries_sha256'].items():require(hashes['bin/'+name]==h,'Self-test binary provenance mismatch')
    session=json.loads((out/'session.json').read_text());cpu=session['pinned_guest_cpu']
    repetitions=json.loads((out/'repetitions.json').read_text());summaries=[];all_rows=[]
    fingerprints={}
    for i,spec in enumerate(cases):
        trials=[]
        for repeat in [1,2]:
            record=json.loads((out/f'trial_c{i:03d}_r{repeat}.json').read_text());d=record['benchmark']
            require(record['exit_code']==0,'Benchmark failed')
            for field,param in [('filter','filter'),('mode','mode'),('n_spec','n'),('fingerprint_bits','bits'),('target_fpr','target'),('requested_load','load'),
                                ('negative_percent','negative_percent'),('query_pool_size','queries'),('seed','seed'),('accuracy_negative_queries','accuracy'),('latency_samples_count','samples')]:
                require(d[field]==spec[param],'Condition mismatch: '+field)
            require(d['query_repetitions']==repetitions[str(i)],'Repetition count changed')
            require(d['actual_affinity']==[cpu] and d['actual_cpu']==cpu,'CPU placement mismatch')
            verify_metrics(d)
            fingerprint=tuple(d[f] for f in ['initial_inserted','false_positives','filter_owned_bytes','initial_insert_failures','initial_relocations'])
            key=tuple(spec[f] for f in ['filter','mode','n','bits','target','load','seed'])
            if key in fingerprints:require(fingerprints[key]==fingerprint,'Fixed-input filter result changed across repeats/mixes')
            else:fingerprints[key]=fingerprint
            low,high=wilson(d['false_positives'],d['accuracy_negative_queries'])
            require(high>0,'A zero observed FP count was treated as proof of zero FPR')
            trials.append(d)
            all_rows.append(dict(condition=i,repeat=repeat,filter=d['filter'],mode=d['mode'],n_spec=d['n_spec'],initial_inserted=d['initial_inserted'],
                bits=d['fingerprint_bits'],target_fpr=d['target_fpr'],load=d['initial_load'],negative_percent=d['negative_percent'],
                allocated_bpe=d['allocated_bits_per_initial_key'],payload_bpe=d['payload_bits_per_initial_key'],
                false_positives=d['false_positives'],negative_queries=d['accuracy_negative_queries'],fpr=d['measured_fpr'],fpr_wilson_low=low,fpr_wilson_high=high,
                lookup_mops_s=d['lookup_mops_s'],lookup_ns=d['lookup_ns_per_query'],p95_ns=d['latency_p95_ns'],p99_ns=d['latency_p99_ns'],baseline_p99_ns=d['timer_baseline_p99_ns'],
                build_seconds=d['build_seconds'],initial_insert_failures=d['initial_insert_failures'],insert_attempts=d['dynamic_insert_attempts'],insert_failures=d['dynamic_insert_failures'],
                insert_seconds=d['dynamic_insert_seconds'],delete_seconds=d['dynamic_delete_seconds'],deletions=d['dynamic_deletions'],insert_start_load=d['dynamic_insert_start_load'],insert_end_load=d['dynamic_insert_end_load'],delete_end_load=d['dynamic_delete_end_load'],correctness='PASS'))
        summaries.append(dict(condition=i,**spec,inserted=trials[0]['initial_inserted'],achieved_load=trials[0]['initial_load'],bpe=trials[0]['allocated_bits_per_initial_key'],
            observed_fpr=trials[0]['measured_fpr'],median_mops_s=statistics.median(d['lookup_mops_s'] for d in trials),
            min_mops_s=min(d['lookup_mops_s'] for d in trials),max_mops_s=max(d['lookup_mops_s'] for d in trials),
            median_p95_ns=statistics.median(d['latency_p95_ns'] for d in trials),median_p99_ns=statistics.median(d['latency_p99_ns'] for d in trials),
            initial_insert_failures=trials[0]['initial_insert_failures'],pressure_insert_failures=trials[0]['dynamic_insert_failures'],correctness='PASS'))
    result=dict(status='PASS',stage=design['stage'],conditions=len(cases),trials=len(all_rows),raw_files_hashed=len(manifest),
        python_reference_cases=tests['python_reference_cases'],dynamic_cases=tests['dynamic_cases'],invalid_input_checks=tests['invalid_cases'],
        note='Accepted-set correctness passed. Rejected Cuckoo insertions are retained, not silently labeled successful builds. Latency samples are uncorrected.')
    if write:
        processed=P/'data/processed'/out.name;processed.mkdir(parents=True,exist_ok=False)
        for name,rows in [('summary.csv',summaries),('trials.csv',all_rows)]:
            with (processed/name).open('w',newline='') as handle:
                writer=csv.DictWriter(handle,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
        (processed/'validation.json').write_text(json.dumps(result,indent=2)+'\n')
        print('Processed results:',processed)
    return result
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('session');args=parser.parse_args()
    print(json.dumps(validate(args.session),indent=2))
