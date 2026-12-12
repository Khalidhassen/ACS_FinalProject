"""Audit original byte hashes, source provenance, coverage and numerical identities."""
import argparse,csv,hashlib,json,math,re,statistics
from pathlib import Path
from design_a2 import main_design
from collect_main_a2 import smoke_design

P=Path(__file__).resolve().parents[1]
def require(condition,message):
    if not condition:raise RuntimeError(message)
def close(a,b):return math.isclose(a,b,rel_tol=1e-9,abs_tol=1e-10)

def validate(out,write=True):
    out=Path(out).resolve()
    manifest=json.loads((out/'file_hashes.json').read_text())
    actual={str(p.relative_to(out)) for p in out.rglob('*') if p.is_file()}
    require(actual==set(manifest)|{'file_hashes.json'},'Raw file coverage differs from manifest')
    for name,expected in manifest.items():
        path=(out/name).resolve();require(path.is_relative_to(out),'Unsafe raw path')
        require(hashlib.sha256(path.read_bytes()).hexdigest()==expected,'Raw byte hash mismatch: '+name)
    design=json.loads((out/'design.json').read_text());complete=json.loads((out/'COMPLETE.json').read_text())
    require(complete['status']=='PASS' and complete['stage']==design['stage'],'Collection failed or incomplete')
    cases=design['conditions'];repeats=design['repeats'];maximum=design['max_threads']
    expected=smoke_design(maximum) if design['stage']=='smoke' else main_design(maximum)
    require(cases==expected,'Condition list differs from recorded study design')
    require(repeats==(2 if design['stage']=='smoke' else 5),'Unexpected repeat count')
    trial_files={f'trial_c{i:03d}_r{r}.json' for i in range(len(cases)) for r in range(1,repeats+1)}
    require({p.name for p in out.glob('trial_*.json')}==trial_files,'Matrix trial coverage mismatch')
    require(complete['matrix_trials']==len(trial_files),'Completed matrix count mismatch')
    require({p.name for p in out.glob('calibration_c*.json')}=={f'calibration_c{i:03d}.json' for i in range(len(cases))},'Calibration coverage mismatch')
    hashes=json.loads((out/'hashes.json').read_text())
    for name,expected_hash in hashes.items():
        if name.startswith(('src/','scripts/')):
            archived=(out/'source_snapshot'/name).resolve();installed=(P/name).resolve()
            require(archived.is_relative_to(out) and installed.is_relative_to(P),'Unsafe source path')
            require(hashlib.sha256(archived.read_bytes()).hexdigest()==expected_hash,'Archived source mismatch: '+name)
            require(hashlib.sha256(installed.read_bytes()).hexdigest()==expected_hash,'Installed source mismatch: '+name)
    for filename,binary,status in [('selftest.json','a2_bench','correctness'),('roofline_selftest.json','a2_roofline','status')]:
        test=json.loads((out/filename).read_text())
        require(test.get(status)=='PASS' and test['binary_sha256']==hashes['bin/'+binary],'Self-test provenance mismatch: '+binary)
    scalar=(out/'scalar_assembly.txt').read_text();simd=(out/'simd_assembly.txt').read_text()
    require(not re.search(r'\bv(?:mul|add)ps\b',scalar),'Packed arithmetic found in scalar kernel object')
    require(all(re.search(r'\b'+op+r'\b',simd) for op in ['vmulps','vaddps','vgatherdps']),'Missing expected SIMD/gather instructions')
    fingerprints={};all_trials=[];summaries=[]
    def read_record(path):
        record=json.loads(path.read_text());d=record['benchmark'];env=record['environment']
        require(record['exit_code']==0 and d['correctness']=='PASS','Failed benchmark: '+path.name)
        cpus=[int(p.strip('{}')) for p in env['OMP_PLACES'].split(',')]
        require(d['threads']==d['actual_threads']==len(cpus),'Team size mismatch: '+path.name)
        require(d['thread_cpus']==cpus and d['thread_affinities']==[[c] for c in cpus],'Placement mismatch: '+path.name)
        require(env['OMP_DYNAMIC']=='FALSE' and env['OMP_PROC_BIND']=='TRUE','Binding settings changed')
        require(d['wall_seconds']>0 and math.isfinite(d['wall_seconds']),'Invalid wall timer')
        require(d['repetitions']>=1,'Invalid repetition count')
        return record,d
    settings=json.loads((out/'calibration_settings.json').read_text())
    for index,spec in enumerate(cases):
        times=[];conversions=[]
        for repeat in range(0,repeats+1):
            path=out/(f'calibration_c{index:03d}.json' if repeat==0 else f'trial_c{index:03d}_r{repeat}.json')
            record,d=read_record(path)
            for field in ['m','k','n','algorithm','mode','threads','layout','tile','kblock','structure','seed']:
                require(d[field]==spec[field],'Matrix condition mismatch: '+field)
            require(d['requested_density']==spec['density'],'Requested density mismatch')
            require(d['repetitions']==(1 if repeat==0 else settings[str(index)]['repetitions']),'Repetitions changed within a condition')
            require(0<=d['nnz']<=d['m']*d['k'] and close(d['actual_density'],d['nnz']/(d['m']*d['k'])),'Invalid nnz/density')
            require(close(d['wall_seconds']/d['repetitions'],d['seconds_per_multiply']),'Invalid per-multiply timer')
            operations=2*d['n']*(d['m']*d['k'] if d['algorithm']=='dense' else d['nnz'])
            require(d['algorithm_flops_per_multiply']==operations and close(d['gflops'],operations/d['seconds_per_multiply']/1e9),'Invalid FLOP count or throughput')
            require(close(d['dense_equivalent_gflops'],2*d['m']*d['k']*d['n']/d['seconds_per_multiply']/1e9),'Invalid dense-equivalent throughput')
            dense_bytes=4*(d['m']*d['k']+d['k']*d['n']+d['m']*d['n'])
            sparse_bytes=8*d['nnz']+8*(d['m']+1)+4*(d['k']*d['n']+d['m']*d['n'])
            require(d['dense_working_set_bytes']==dense_bytes and d['csr_working_set_bytes']==sparse_bytes,'Invalid working set')
            require(0<=d['max_scaled_error']<=1 and math.isfinite(d['checksum']) and math.isfinite(d['sum_squares']),'Reference failure or invalid output fingerprint')
            full=d['m']*d['k']*d['n']<=2000000
            require(d['reference_check']==('exhaustive' if full else 'sampled'),'Reference scope mismatch')
            require(d['checked_cells']==(d['m']*d['n'] if full else min(2048,d['m']*d['n'])),'Reference count mismatch')
            require(math.isfinite(d['conversion_seconds']) and d['conversion_seconds']>=0,'Invalid conversion timer')
            key=tuple(d[f] for f in ['m','k','n','requested_density','structure','seed'])
            fingerprint=(d['nnz'],d['checksum'],d['sum_squares'])
            if key in fingerprints:
                old=fingerprints[key];require(old[0]==fingerprint[0] and close(old[1],fingerprint[1]) and close(old[2],fingerprint[2]),'Outputs disagree across implementations/layouts/threads')
            else:fingerprints[key]=fingerprint
            if repeat:
                all_trials.append(dict(condition=index,repeat=repeat,families=';'.join(spec['families']),**d))
                times.append(d['seconds_per_multiply']);conversions.append(d['conversion_seconds'])
        summaries.append(dict(condition=index,**{k:v for k,v in spec.items() if k!='families'},families=';'.join(spec['families']),
            nnz=d['nnz'],actual_density=d['actual_density'],median_seconds=statistics.median(times),
            min_seconds=min(times),max_seconds=max(times),median_conversion_seconds=statistics.median(conversions),
            algorithm_flops_per_multiply=d['algorithm_flops_per_multiply'],dense_working_set_bytes=dense_bytes,
            csr_working_set_bytes=sparse_bytes,median_gflops=d['algorithm_flops_per_multiply']/statistics.median(times)/1e9,
            reference_check=d['reference_check'],correctness='PASS'))
    probe_design=json.loads((out/'probe_design.json').read_text());probes=[]
    require(probe_design['repeats']==repeats,'Probe repeat count mismatch')
    expected_probes={f"probe_{c['kind']}_t{c['threads']}_r{r}.json" for c in probe_design['cases'] for r in range(1,repeats+1)}
    actual_probes={p.name for p in out.glob('probe_*.json') if not p.name.startswith('probe_calibration_') and p.name!='probe_design.json'}
    require(actual_probes==expected_probes and complete['probe_trials']==len(expected_probes),'Probe coverage mismatch')
    require({(c['kind'],c['threads']) for c in probe_design['cases']}=={(k,t) for k in ['compute','bandwidth'] for t in {1,maximum}},'Missing reference probe conditions')
    for case in probe_design['cases']:
        for repeat in range(1,repeats+1):
            name=f"probe_{case['kind']}_t{case['threads']}_r{repeat}.json"
            _,d=read_record(out/name)
            for f in ['kind','n','threads','repetitions']:require(d[f]==case[f],'Probe setting mismatch')
            require(close(d['wall_seconds']/d['repetitions'],d['seconds_per_pass']),'Probe timing identity failed')
            flops=d['n'] if d['kind']=='bandwidth' else 128*d['n']*d['threads']
            require(d['flops_per_pass']==flops and close(d['gflops'],flops/d['seconds_per_pass']/1e9),'Probe FLOP identity failed')
            useful=12*d['n'] if d['kind']=='bandwidth' else 0
            require(d['useful_bytes_per_pass']==useful and close(d['useful_gb_s'],useful/d['seconds_per_pass']/1e9),'Probe useful-byte identity failed')
            if design['stage']=='main' and d['kind']=='bandwidth':require(d['working_set_bytes']>=192*1024*1024,'Bandwidth working set too small')
            probes.append(dict(repeat=repeat,**d))
    validation=dict(status='PASS',stage=design['stage'],matrix_conditions=len(cases),matrix_trials=len(all_trials),
        probe_trials=len(probes),raw_files_hashed=len(manifest),independent_matrix_selftests=336,
        note='Descriptive timing repeats; sampled large-output reference is not exhaustive. Guest pinning is not physical-core pinning.')
    if write:
        processed=P/'data/processed'/out.name;processed.mkdir(parents=True,exist_ok=False)
        for filename,rows in [('summary.csv',summaries),('trials.csv',all_trials),('probes.csv',probes)]:
            # Preserve nested placement arrays as JSON in CSV cells.
            flattened=[{k:json.dumps(v) if isinstance(v,(list,dict)) else v for k,v in row.items()} for row in rows]
            with (processed/filename).open('w',newline='') as handle:
                writer=csv.DictWriter(handle,fieldnames=list(flattened[0]));writer.writeheader();writer.writerows(flattened)
        (processed/'validation.json').write_text(json.dumps(validation,indent=2)+'\n')
        print('Processed files:',processed)
    return validation,summaries,all_trials,probes

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('session');args=parser.parse_args()
    result,*_=validate(args.session);print(json.dumps(result,indent=2))
