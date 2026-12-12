"""Strict main-session audit: provenance, coverage, samples, populations and loads."""
import argparse,csv,hashlib,json,math,statistics
from pathlib import Path
from design_main_a3 import main_design,smoke_design,SEEDS
from selftest_a3 import verify_metrics
from validate_a3 import wilson

P=Path(__file__).resolve().parents[1]
def require(condition,message):
    if not condition:raise RuntimeError(message)
def close(a,b):return math.isclose(a,b,rel_tol=1e-10,abs_tol=1e-12)
def relocations(hist,total,maximum,failures,attempts):
    require(len(hist)==6 and all(isinstance(v,int) and v>=0 for v in hist),'Invalid relocation histogram')
    require(sum(hist)==attempts,'Relocation attempt count mismatch')
    require(sum(v*low for v,low in zip(hist,[0,1,2,8,32,128]))<=total<=sum(v*hi for v,hi in zip(hist,[0,1,7,31,127,500])),'Relocation total outside histogram bounds')
    require(total>=500*failures and maximum<=500,'Failure rollback/kick bound mismatch')
    if failures:require(maximum==500,'Rejected insertion did not reach recorded kick bound')
def geometry(d):
    n=d['requested_insertions'];bits=d['fingerprint_bits'];cap=d['capacity_slots_or_bloom_bits']
    require(n==(int(d['n_spec']*d['requested_load']) if d['mode']=='dynamic' else d['n_spec']),'Requested set size mismatch')
    require(d['initial_inserted']>0 and d['initial_inserted']<=n,'Invalid accepted set size')
    if d['filter']=='bloom':
        blocks=max(1,math.ceil(-n*math.log(d['target_fpr'])/(math.log(2)**2)*1.3/512))
        hashes=min(16,max(1,math.floor(blocks*512/n*math.log(2)+.5)))
        require(cap==512*blocks and d['bloom_hashes']==hashes,'Bloom sizing identity failed')
        require(d['payload_allocated_bytes']>=blocks*64,'Bloom allocation too small')
        require(d['initial_inserted']==n and d['initial_insert_failures']==0,'Bloom build not complete')
    elif d['filter']=='xor':
        slots=3*max(1,(math.ceil(1.3*n)+34)//3)
        require(cap==slots and d['initial_inserted']==n,'XOR shape or construction mismatch')
        require(1<=d['build_attempts']<=32,'XOR retry limit mismatch')
        require(d['payload_allocated_bytes']>=8*((slots*bits+63)//64+1),'XOR packed allocation too small')
        require(d['xor_construction_auxiliary_bytes']>=16*slots+16*n,'XOR construction storage missing')
    else:
        expected_cap=4
        if d['mode']=='dynamic':expected_cap=d['n_spec']
        else:
            while expected_cap<math.ceil(n/d['requested_load']):expected_cap*=2
        require(cap==expected_cap and cap&(cap-1)==0,'Cuckoo capacity rounding mismatch')
        require(d['payload_allocated_bytes']>=8*((cap*bits+63)//64+1),'Cuckoo packed allocation too small')
        relocations(d['initial_relocation_hist'],d['initial_relocations'],d['initial_max_relocations'],d['initial_insert_failures'],n)
        if d['mode']=='dynamic':
            relocations(d['dynamic_insert_relocation_hist'],d['dynamic_insert_relocations'],d['dynamic_insert_max_relocations'],d['dynamic_insert_failures'],d['dynamic_insert_attempts'])
            require(d['dynamic_insert_attempts']==max(1,min(20000,cap//100)),'Pressure batch count mismatch')
            require(d['dynamic_deletions']==min(d['dynamic_insert_attempts'],d['initial_inserted']+d['dynamic_insert_successes']),'Deletion batch count mismatch')

def validate(out,write=True):
    out=Path(out).resolve();manifest=json.loads((out/'file_hashes.json').read_text())
    require({str(f.relative_to(out)) for f in out.rglob('*') if f.is_file()}==set(manifest)|{'file_hashes.json'},'Raw file coverage mismatch')
    for name,expected in manifest.items():
        path=(out/name).resolve();require(path.is_relative_to(out),'Unsafe raw path')
        require(hashlib.sha256(path.read_bytes()).hexdigest()==expected,'Raw byte hash mismatch: '+name)
    design=json.loads((out/'design.json').read_text());complete=json.loads((out/'COMPLETE.json').read_text());stage=design['stage']
    require(stage in ['main','smoke'],'Unknown stage')
    seeds=SEEDS if stage=='main' else SEEDS[:2]
    require(design['repeat_seeds']==seeds and design['repeats']==len(seeds),'Main repeat/seed policy changed')
    require(design['calibration_seed']==seeds[0],'Calibration seed changed')
    cases=design['cases'];require(cases==(main_design() if stage=='main' else smoke_design()),'Main condition design changed')
    require(complete['status']=='PASS' and complete['stage']==stage,'Collection incomplete')
    expected={f'trial_c{i:03d}_r{r}.json' for i in range(len(cases)) for r in range(1,len(seeds)+1)}
    require({p.name for p in out.glob('trial_*.json')}==expected and complete['trials']==len(expected),'Main trial coverage mismatch')
    require({p.name for p in out.glob('calibration_c*.json')}=={f'calibration_c{i:03d}.json' for i in range(len(cases))},'Calibration coverage mismatch')
    hashes=json.loads((out/'hashes.json').read_text())
    for name,h in hashes.items():
        if name.startswith(('src/','scripts/')):
            require(hashlib.sha256((out/'source_snapshot'/name).read_bytes()).hexdigest()==h,'Archived source mismatch: '+name)
            require(hashlib.sha256((P/name).read_bytes()).hexdigest()==h,'Installed source mismatch: '+name)
    tests=json.loads((out/'selftest.json').read_text());extra=json.loads((out/'main_selftest.json').read_text())
    require(tests['status']==extra['status']=='PASS','Correctness suite failed')
    require(extra['original_selftest_sha256']==hashlib.sha256((out/'selftest.json').read_bytes()).hexdigest(),'Additional test provenance mismatch')
    require(extra['benchmark_sha256']==hashes['bin/a3_bench'],'Additional test binary mismatch')
    for name,h in tests['binaries_sha256'].items():require(hashes['bin/'+name]==h,'Base test binary mismatch')
    require(tests['native']['a3_unit']==tests['native']['a3_unit_sanitized'],'Native/sanitized checks differ')
    session=json.loads((out/'session.json').read_text());cpu=session['pinned_guest_cpu']
    settings=json.loads((out/'calibration_settings.json').read_text());rows=[];summaries=[];populations={}
    for i,spec in enumerate(cases):
        trial_rows=[]
        for repeat in range(0,len(seeds)+1):
            filename=f'calibration_c{i:03d}.json' if repeat==0 else f'trial_c{i:03d}_r{repeat}.json'
            record=json.loads((out/filename).read_text());d=record['benchmark']
            require(record['exit_code']==0,'Benchmark exited with an error')
            for field,key in [('filter','filter'),('mode','mode'),('n_spec','n'),('fingerprint_bits','bits'),('target_fpr','target'),('requested_load','load'),('negative_percent','negative_percent'),
                              ('query_pool_size','queries'),('accuracy_negative_queries','accuracy'),('latency_samples_count','samples')]:
                require(d[field]==spec[key],'Condition mismatch: '+field)
            require(d['seed']==(seeds[0] if repeat==0 else seeds[repeat-1]),'Seed mismatch')
            require(d['query_repetitions']==(1 if repeat==0 else settings[str(i)]['repetitions']),'Repetition count mismatch')
            require(d['actual_affinity']==[cpu] and d['actual_cpu']==cpu,'Placement mismatch')
            verify_metrics(d);geometry(d)
            for field in ['build_seconds','lookup_seconds','lookup_mops_s','allocated_bits_per_initial_key','measured_fpr']:
                require(math.isfinite(d[field]) and d[field]>=0,'Invalid metric: '+field)
            require(d['lookup_seconds']>0,'Invalid lookup timer')
            population=tuple(d[k] for k in ['filter','mode','n_spec','fingerprint_bits','target_fpr','requested_load','seed','accuracy_negative_queries'])
            fingerprint=tuple(d[k] for k in ['initial_inserted','false_positives','filter_owned_bytes','initial_insert_failures','initial_relocations'])
            if population in populations:require(populations[population]==fingerprint,'Filter state differs across query shares/calibration')
            else:populations[population]=fingerprint
            if repeat==0:continue
            low,high=wilson(d['false_positives'],d['accuracy_negative_queries'])
            require(high>0,'Zero false positives incorrectly treated as zero FPR')
            insert_attempts=d['dynamic_insert_attempts'];insert_seconds=d['dynamic_insert_seconds'];delete_seconds=d['dynamic_delete_seconds']
            row=dict(condition=i,repeat=repeat,families=';'.join(spec['families']),goal=spec['goal'],filter=d['filter'],mode=d['mode'],n_spec=d['n_spec'],seed=d['seed'],
                requested_insertions=d['requested_insertions'],initial_inserted=d['initial_inserted'],bits=d['fingerprint_bits'],sizing_target=d['target_fpr'],requested_load=d['requested_load'],achieved_load=d['initial_load'],
                filter_owned_bytes=d['filter_owned_bytes'],payload_bytes=d['payload_allocated_bytes'],bpe=d['allocated_bits_per_initial_key'],payload_bpe=d['payload_bits_per_initial_key'],
                build_seconds=d['build_seconds'],build_attempts=d['build_attempts'],xor_auxiliary_bytes=d['xor_construction_auxiliary_bytes'],
                false_positives=d['false_positives'],negative_queries=d['accuracy_negative_queries'],fpr=d['measured_fpr'],fpr_wilson_low=low,fpr_wilson_high=high,
                goal_met_point_estimate=d['measured_fpr']<=spec['goal'] if spec['goal'] is not None else '',negative_percent=d['negative_percent'],
                lookup_operations=d['lookup_operations'],lookup_seconds=d['lookup_seconds'],lookup_mops_s=d['lookup_mops_s'],lookup_ns=d['lookup_ns_per_query'],
                latency_p50_ns=d['latency_p50_ns'],latency_p95_ns=d['latency_p95_ns'],latency_p99_ns=d['latency_p99_ns'],baseline_p50_ns=d['timer_baseline_p50_ns'],baseline_p95_ns=d['timer_baseline_p95_ns'],baseline_p99_ns=d['timer_baseline_p99_ns'],
                initial_insert_failures=d['initial_insert_failures'],initial_relocations=d['initial_relocations'],initial_max_relocations=d['initial_max_relocations'],
                initial_relocation_hist=json.dumps(d['initial_relocation_hist']),insert_attempts=insert_attempts,insert_successes=d['dynamic_insert_successes'],insert_failures=d['dynamic_insert_failures'],
                insert_seconds=insert_seconds,insert_attempt_mops_s=insert_attempts/insert_seconds/1e6 if insert_seconds else '',insert_success_mops_s=d['dynamic_insert_successes']/insert_seconds/1e6 if insert_seconds else '',
                insert_failure_rate=d['dynamic_insert_failures']/insert_attempts if insert_attempts else '',insert_relocations=d['dynamic_insert_relocations'],mean_insert_relocations=d['dynamic_insert_relocations']/insert_attempts if insert_attempts else '',
                max_insert_relocations=d['dynamic_insert_max_relocations'],insert_relocation_hist=json.dumps(d['dynamic_insert_relocation_hist']),
                insert_start_load=d['dynamic_insert_start_load'],insert_end_load=d['dynamic_insert_end_load'],delete_end_load=d['dynamic_delete_end_load'],deletions=d['dynamic_deletions'],delete_seconds=delete_seconds,
                delete_mops_s=d['dynamic_deletions']/delete_seconds/1e6 if delete_seconds else '',deleted_still_positive=d['deleted_keys_still_positive'],correctness='PASS')
            rows.append(row);trial_rows.append(row)
        summary=dict(condition=i,**{k:v for k,v in spec.items() if k!='families'},families=';'.join(spec['families']))
        for field in ['initial_inserted','achieved_load','bpe','fpr','lookup_mops_s','lookup_ns','latency_p95_ns','latency_p99_ns','baseline_p99_ns','build_seconds','initial_insert_failures']:
            values=[r[field] for r in trial_rows];summary['median_'+field]=statistics.median(values);summary['min_'+field]=min(values);summary['max_'+field]=max(values)
        if spec['mode']=='dynamic':
            for field in ['insert_attempt_mops_s','insert_success_mops_s','delete_mops_s','insert_failure_rate','mean_insert_relocations','insert_start_load','insert_end_load','delete_end_load']:
                summary['median_'+field]=statistics.median(r[field] for r in trial_rows)
        summaries.append(summary)
    result=dict(status='PASS',stage=stage,conditions=len(cases),trials=len(rows),raw_files_hashed=len(manifest),
        base_python_reference_cases=tests['python_reference_cases'],additional_python_reference_cases=extra['additional_python_reference_cases'],
        dynamic_reference_cases=tests['dynamic_cases'],invalid_input_checks=tests['invalid_cases'],
        note='Five seed populations in main. Wilson intervals are per trial under a query-count binomial model. Accepted-set PASS does not mean all inserts succeeded; latency is instrumented and uncorrected.')
    if write:
        processed=P/'data/processed'/out.name;processed.mkdir(parents=True,exist_ok=False)
        for name,data in [('trials.csv',rows),('summary.csv',summaries)]:
            columns=list(dict.fromkeys(k for row in data for k in row))
            with (processed/name).open('w',newline='') as handle:
                w=csv.DictWriter(handle,fieldnames=columns);w.writeheader();w.writerows(data)
        (processed/'validation.json').write_text(json.dumps(result,indent=2)+'\n');print('Processed data:',processed)
    return result,rows,summaries
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('session');args=parser.parse_args()
    result,*_=validate(args.session);print(json.dumps(result,indent=2))
