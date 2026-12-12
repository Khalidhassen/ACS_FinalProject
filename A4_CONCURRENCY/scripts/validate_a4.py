"""Strict A4 pilot byte/provenance/coverage/count/latency audit."""
import argparse,csv,hashlib,json,math,statistics
from pathlib import Path
from collect_a4 import design
from selftest_a4 import require,metrics,linearizable,expected_trace,mix
P=Path(__file__).resolve().parents[1]
def digest(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def validate(out,write=True):
    out=Path(out).resolve();hashes=json.loads((out/'file_hashes.json').read_text())
    require({str(f.relative_to(out)) for f in out.rglob('*') if f.is_file()}==set(hashes)|{'file_hashes.json'},'Raw file coverage mismatch')
    for name,h in hashes.items():
        f=(out/name).resolve();require(f.is_relative_to(out),'Unsafe path');require(digest(f)==h,'Original raw byte hash mismatch: '+name)
    plan=json.loads((out/'design.json').read_text());session=json.loads((out/'session.json').read_text());done=json.loads((out/'COMPLETE.json').read_text())
    require(plan['stage'] in ['pilot','smoke'] and plan['repeats']==2,'Unknown stage/repeats')
    cases=plan['cases'];require(cases==design(session['allowed_guest_cpus'],plan['stage']=='smoke'),'Pilot design changed')
    require(done['status']=='PASS' and done['stage']==plan['stage'] and done['trials']==2*len(cases),'Incomplete collection')
    expected={f'trial_c{i:03d}_r{r}.json' for i in range(len(cases)) for r in [1,2]}
    require({f.name for f in out.glob('trial_*.json')}==expected,'Trial coverage mismatch')
    require({f.name for f in out.glob('calibration_*.json')}=={f'calibration_c{i:03d}.json' for i in range(len(cases))},'Calibration coverage mismatch')
    source=json.loads((out/'hashes.json').read_text())
    for name,h in source.items():
        if name.startswith(('src/','scripts/')):
            require(digest(out/'source_snapshot'/name)==h,'Archived source mismatch: '+name)
            require(digest(P/name)==h,'Installed source mismatch: '+name)
    tests=json.loads((out/'selftest.json').read_text());require(tests['status']=='PASS','Self-test record failed')
    require(tests['native']==tests['sanitized'],'Native/sanitized scopes differ')
    for name,h in tests['binaries_sha256'].items():require(source['bin/'+name]==h,'Binary/test provenance mismatch')
    require(tests['sequential_oracle_cases']==56 and tests['linearizable_histories']==len(tests['histories']) and tests['impossible_history_rejected'],'Missing reference/history evidence')
    for h in tests['histories']:require(linearizable(h['history']),'Archived concurrent history is not linearizable')
    require(tests['race_detector']['status'] in ['PASS_TSAN','PASS_HELGRIND','UNAVAILABLE'],'Unknown race-tool status')
    if tests['race_detector']['status']=='PASS_TSAN':require(tests['race_detector']['tsan_exit_code']==0 and (out/'tsan_stderr.txt').read_text()=='','Invalid TSan pass record')
    if tests['race_detector']['status']=='UNAVAILABLE':require(bool(tests['race_detector'].get('fallback')),'Unavailable race tool lacks fallback explanation')
    settings=json.loads((out/'settings.json').read_text());rows=[];summaries=[];traces={}
    for i,spec in enumerate(cases):
        group=[]
        for repeat in [0,1,2]:
            f=out/(f'calibration_c{i:03d}.json' if repeat==0 else f'trial_c{i:03d}_r{repeat}.json')
            record=json.loads(f.read_text());d=record['benchmark'];require(record['exit_code']==0,'Failed benchmark process');metrics(d)
            for key in spec:
                require(d['requested_cpus' if key=='cpus' else key]==spec[key],'Condition mismatch: '+key)
            amount=settings[str(i)]['calibration_amount' if repeat==0 else 'amount']
            require(d['rounds' if d['kind']=='table' else 'iterations_per_thread']==amount,'Calibrated operation amount changed')
            if d['kind']=='table':
                key=tuple(spec[k] for k in ['n','threads','seed','workload','distribution'])
                if key in traces:require(d['trace_checksum']==traces[key],'Different traces across locking strategies/repeats')
                else:
                    checksum=0
                    for worker in expected_trace(spec['n'],spec['threads'],spec['workload'],spec['distribution'],spec['seed']):
                        for kind,k,v in worker:checksum=mix(checksum^k^v^(kind<<62))
                    require(checksum==d['trace_checksum'],'Independent trace fingerprint mismatch');traces[key]=checksum
            if repeat==0:continue
            row=dict(condition=i,repeat=repeat,kind=d['kind'],threads=d['threads'],strategy=d.get('strategy',''),workload=d.get('workload',''),distribution=d.get('distribution',''),n=d.get('n',''),layout=d.get('layout',''),seed=d.get('seed',''),
                amount=amount,operations=d['total_operations'],seconds=d['total_seconds'],process_cpu_seconds=d['process_cpu_seconds'],mops_s=d['mops_s'],ns_per_op=d['ns_per_operation'],
                cpu_to_wall_ratio=d['process_cpu_seconds']/d['total_seconds'],voluntary_context_switches=d['voluntary_context_switches'],involuntary_context_switches=d['involuntary_context_switches'],minor_faults=d['minor_faults'],
                p95_ns=d.get('latency_p95_ns',''),p99_ns=d.get('latency_p99_ns',''),baseline_p99_ns=d.get('baseline_p99_ns',''),gate_only_seconds=d.get('gate_only_seconds',''),final_size=d.get('bulk_final_size',''),
                insert_successes=d.get('success_find_insert_erase',[None,None,None])[1],erase_successes=d.get('success_find_insert_erase',[None,None,None])[2],correctness='PASS')
            rows.append(row);group.append(row)
        summary=dict(condition=i,**spec)
        for field in ['mops_s','ns_per_op','cpu_to_wall_ratio','voluntary_context_switches','involuntary_context_switches']+(['p95_ns','p99_ns','baseline_p99_ns'] if spec['kind']=='table' else []):
            values=[r[field] for r in group];summary['median_'+field]=statistics.median(values);summary['min_'+field]=min(values);summary['max_'+field]=max(values)
        summaries.append(summary)
    result=dict(status='PASS',stage=plan['stage'],conditions=len(cases),trials=len(rows),raw_files_hashed=len(hashes),race_detector=tests['race_detector'],
        sequential_oracles=tests['sequential_oracle_cases'],linearizable_histories=tests['linearizable_histories'],counter_layout_checks=tests['counter_layout_cases'],
        note='Pilot fixed seed, two timing repeats. Batch timers include release/completion coordination; tails instrumented and uncorrected. PMU probe is capability evidence only.')
    if write:
        dest=P/'data/processed'/out.name;dest.mkdir(parents=True,exist_ok=False)
        for name,data in [('trials.csv',rows),('summary.csv',summaries)]:
            with (dest/name).open('w',newline='') as f:
                columns=list(dict.fromkeys(k for row in data for k in row))
                w=csv.DictWriter(f,fieldnames=columns);w.writeheader();w.writerows(data)
        (dest/'validation.json').write_text(json.dumps(result,indent=2)+'\n');print('Processed data:',dest)
    return result,rows,summaries
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('session');args=p.parse_args();result,*_=validate(args.session);print(json.dumps(result,indent=2))
