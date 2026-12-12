"""Audit A4 main bytes, provenance, coverage, seeds, raw samples and trace pairs."""
import argparse,csv,json,math,statistics
from pathlib import Path
from selftest_a4 import P,digest,require,metrics,linearizable,expected_trace,mix
from design_main_a4 import design,SEEDS

def validate(out,write=True):
    out=Path(out).resolve();hashes=json.loads((out/'file_hashes.json').read_text())
    require({str(f.relative_to(out)) for f in out.rglob('*') if f.is_file()}==set(hashes)|{'file_hashes.json'},'Raw file coverage mismatch')
    for name,h in hashes.items():
        f=(out/name).resolve();require(f.is_relative_to(out),'Unsafe path');require(digest(f)==h,'Original raw byte hash mismatch: '+name)
    plan=json.loads((out/'design.json').read_text());session=json.loads((out/'session.json').read_text());done=json.loads((out/'COMPLETE.json').read_text())
    require(plan['stage'] in ['main','smoke'],'Unknown main stage');seeds=SEEDS[:2] if plan['stage']=='smoke' else SEEDS
    require(plan['repeat_seeds']==seeds and plan['calibration_seed']==seeds[0] and plan['repeats']==len(seeds),'Seed/repeat policy changed')
    cases=plan['cases'];require(cases==design(session['allowed_guest_cpus'],plan['stage']=='smoke'),'Main design changed')
    require(done['status']=='PASS' and done['stage']==plan['stage'] and done['trials']==len(cases)*len(seeds),'Incomplete collection')
    require({f.name for f in out.glob('trial_*.json')}=={f'trial_c{i:03d}_r{r}.json' for i in range(len(cases)) for r in range(1,len(seeds)+1)},'Trial coverage mismatch')
    require({f.name for f in out.glob('calibration_*.json')}=={f'calibration_c{i:03d}.json' for i in range(len(cases))},'Calibration coverage mismatch')
    source=json.loads((out/'hashes.json').read_text())
    for name,h in source.items():
        if name.startswith(('src/','scripts/')):
            require(digest(out/'source_snapshot'/name)==h,'Archived source mismatch: '+name)
            require(digest(P/name)==h,'Installed source mismatch: '+name)
    tests=json.loads((out/'selftest.json').read_text());extra=json.loads((out/'main_selftest.json').read_text())
    require(tests['status']==extra['status']=='PASS','Self-test evidence failed')
    require(extra['original_selftest_sha256']==digest(out/'selftest.json'),'Main/base test provenance mismatch')
    for r in [tests,extra]:
        require(r['native']==r['sanitized'],'Native/sanitized test scope mismatch')
        for name,h in r['binaries_sha256'].items():require(source['bin/'+name]==h,'Binary/test provenance mismatch')
        for h in r['histories']:require(linearizable(h['history']),'Archived history not linearizable')
        race=r['race_detector'];require(race['status'] in ['PASS_TSAN','PASS_HELGRIND','UNAVAILABLE'],'Unknown race-tool outcome')
        prefix='ext_' if r is extra else ''
        if race['status']=='PASS_TSAN':require(race['tsan_exit_code']==0 and (out/(prefix+'tsan_stderr.txt')).read_text()=='','Invalid TSan pass record')
        if race['status']=='UNAVAILABLE':require(bool(race.get('fallback')),'Unavailable race detector lacks explanation')
    require(tests['sequential_oracle_cases']==56 and tests['linearizable_histories']==len(tests['histories']) and tests['impossible_history_rejected'],'Original reference/history checks missing')
    require(extra['main_seed_oracles']==70 and extra['main_histories']==len(extra['histories']),'Main-seed reference/history checks missing')
    require(extra['native']['workers']==min(16,len(session['allowed_guest_cpus'])),'Extended worker-stress coverage mismatch')
    settings=json.loads((out/'settings.json').read_text());rows=[];summaries=[];traces={};independent=0
    smallest=min(c['n'] for c in cases if c['kind']=='table')
    for i,spec in enumerate(cases):
        group=[]
        for repeat in range(len(seeds)+1):
            f=out/(f'calibration_c{i:03d}.json' if repeat==0 else f'trial_c{i:03d}_r{repeat}.json')
            record=json.loads(f.read_text());d=record['benchmark'];require(record['exit_code']==0 and not record['stderr'],'Benchmark failed/diagnostic');metrics(d)
            for key in spec:require(d['requested_cpus' if key=='cpus' else key]==spec[key],'Condition mismatch: '+key)
            amount=settings[str(i)]['calibration_amount' if repeat==0 else 'amount']
            require(d['rounds' if d['kind']=='table' else 'iterations_per_thread']==amount,'Calibrated amount mismatch')
            if d['kind']=='table':
                seed=seeds[0] if repeat==0 else seeds[repeat-1];require(d['seed']==seed,'Input seed changed')
                key=(d['n'],d['threads'],seed,d['workload'],d['distribution'])
                if key in traces:require(d['trace_checksum']==traces[key],'Trace differs across strategies/calibration')
                else:
                    # Full Python traces for every small-size seed/thread/mode,
                    # plus all larger first-seed single-worker modes. Other
                    # traces are paired across strategies, with frozen source
                    # and main-seed oracle evidence; they are not claimed as
                    # independently reconstructed full large traces.
                    if d['n']==smallest or (d['threads']==1 and seed==seeds[0]):
                        checksum=0
                        for worker in expected_trace(d['n'],d['threads'],d['workload'],d['distribution'],seed):
                            for kind,k,v in worker:checksum=mix(checksum^k^v^(kind<<62))
                        require(checksum==d['trace_checksum'],'Independent trace fingerprint mismatch');independent+=1
                    traces[key]=d['trace_checksum']
            if repeat==0:continue
            total=d['total_operations'];attempts=d.get('attempts_find_insert_erase',[0,0,0]);success=d.get('success_find_insert_erase',[0,0,0])
            row=dict(condition=i,repeat=repeat,kind=d['kind'],threads=d['threads'],strategy=d.get('strategy',''),workload=d.get('workload',''),distribution=d.get('distribution',''),n=d.get('n',''),layout=d.get('layout',''),seed=d.get('seed',''),
                amount=amount,operations=total,seconds=d['total_seconds'],process_cpu_seconds=d['process_cpu_seconds'],mops_s=d['mops_s'],ns_per_op=d['ns_per_operation'],cpu_to_wall_ratio=d['process_cpu_seconds']/d['total_seconds'],
                voluntary_context_switches=d['voluntary_context_switches'],involuntary_context_switches=d['involuntary_context_switches'],minor_faults=d['minor_faults'],
                voluntary_cs_per_million_ops=d['voluntary_context_switches']/total*1e6,involuntary_cs_per_million_ops=d['involuntary_context_switches']/total*1e6,
                p50_ns=d.get('latency_p50_ns',''),p95_ns=d.get('latency_p95_ns',''),p99_ns=d.get('latency_p99_ns',''),baseline_p95_ns=d.get('baseline_p95_ns',''),baseline_p99_ns=d.get('baseline_p99_ns',''),
                gate_only_seconds=d.get('gate_only_seconds',''),bulk_driver_wall_seconds=d.get('bulk_driver_wall_seconds',''),final_size=d.get('bulk_final_size',''),latency_final_size=d.get('latency_final_size',''),
                find_attempts=attempts[0],insert_attempts=attempts[1],erase_attempts=attempts[2],find_successes=success[0],insert_successes=success[1],erase_successes=success[2],
                successful_insert_mops_s=success[1]/d['total_seconds']/1e6 if d['kind']=='table' else '',successful_erase_mops_s=success[2]/d['total_seconds']/1e6 if d['kind']=='table' else '',
                lock_count=d.get('lock_count',''),lock_bytes=d.get('lock_bytes',''),trace_checksum=d.get('trace_checksum',''),correctness='PASS')
            rows.append(row);group.append(row)
        summary=dict(condition=i,**spec)
        fields=['mops_s','ns_per_op','cpu_to_wall_ratio','voluntary_cs_per_million_ops','involuntary_cs_per_million_ops']
        if spec['kind']=='table':fields+=['p95_ns','p99_ns','baseline_p99_ns','gate_only_seconds','final_size','successful_insert_mops_s','successful_erase_mops_s']
        for field in fields:
            values=[r[field] for r in group];summary['median_'+field]=statistics.median(values);summary['min_'+field]=min(values);summary['max_'+field]=max(values)
        summaries.append(summary)
    result=dict(status='PASS',stage=plan['stage'],conditions=len(cases),trials=len(rows),raw_files_hashed=len(hashes),base_race_detector=tests['race_detector'],extended_race_detector=extra['race_detector'],extended_stress_workers=extra['native']['workers'],
        base_sequential_oracles=56,main_seed_oracles=70,base_histories=len(tests['histories']),main_seed_histories=len(extra['histories']),
        distinct_trace_groups_paired=len(traces),independently_reconstructed_full_trace_groups=independent,
        note='Five table seeds; counters use timing repeats. Independent full traces: every small-size group and every larger first-seed single-worker mode. Other large traces paired across strategies. Batch coordination and timestamp overhead retained; PMU capability probe only.')
    if write:
        dest=P/'data/processed'/out.name;dest.mkdir(parents=True,exist_ok=False)
        for name,data in [('trials.csv',rows),('summary.csv',summaries)]:
            with (dest/name).open('w',newline='') as f:
                columns=list(dict.fromkeys(k for row in data for k in row));w=csv.DictWriter(f,fieldnames=columns);w.writeheader();w.writerows(data)
        (dest/'validation.json').write_text(json.dumps(result,indent=2)+'\n');print('Processed data:',dest)
    return result,rows,summaries
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('session');args=p.parse_args();result,*_=validate(args.session);print(json.dumps(result,indent=2))
