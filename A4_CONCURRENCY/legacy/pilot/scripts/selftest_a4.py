"""Native/sanitized stress, sequential oracles and bounded linearizability checks."""
import functools,hashlib,json,math,os,re,shutil,subprocess,time
from pathlib import Path
P=Path(__file__).resolve().parents[1]
MASK=(1<<64)-1

def require(ok,message):
    if not ok:raise RuntimeError(message)
def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def mix(x):
    x=((x^(x>>30))*0xbf58476d1ce4e5b9)&MASK
    x=((x^(x>>27))*0x94d049bb133111eb)&MASK
    return x^(x>>31)
def value(k):return mix(k^0x243f6a8885a308d3)
def run(cmd,timeout=180,env=None):
    r=subprocess.run(list(map(str,cmd)),capture_output=True,text=True,timeout=timeout,env=env)
    require(r.returncode==0,'Failed command: '+str(cmd)+'\n'+r.stderr)
    require(not r.stderr,'Unexpected diagnostic: '+r.stderr)
    return json.loads(r.stdout)
def command(spec,amount=1,dump=False):
    if spec['kind']=='counter':return [str(P/'bin/a4_bench'),'counter',spec['layout'],str(spec['threads']),str(amount),','.join(map(str,spec['cpus']))]
    result=[str(P/'bin/a4_bench'),'table',spec['strategy'],spec['workload'],str(spec['n']),str(spec['threads']),str(amount),str(spec['seed']),spec['distribution'],','.join(map(str,spec['cpus']))]
    return result+(['--dump'] if dump else [])
def metrics(d):
    require(d['correctness']=='PASS','Correctness not PASS')
    require(d['actual_cpus']==d['requested_cpus'] and len(d['actual_cpus'])==d['threads'],'Placement mismatch')
    require(len(set(d['requested_cpus']))==d['threads'],'Repeated worker CPU')
    for k in ['total_seconds','process_cpu_seconds','mops_s','ns_per_operation']:
        require(math.isfinite(d[k]) and d[k]>0,'Invalid '+k)
    require(math.isclose(d['mops_s'],d['total_operations']/d['total_seconds']/1e6,rel_tol=1e-10),'Throughput identity')
    require(math.isclose(d['ns_per_operation'],d['total_seconds']*1e9/d['total_operations'],rel_tol=1e-10),'ns/op identity')
    for k in ['voluntary_context_switches','involuntary_context_switches','minor_faults']:require(isinstance(d[k],int) and d[k]>=0,'Invalid OS statistic')
    if d['kind']=='counter':
        t=d['threads'];it=d['iterations_per_thread'];layout=d['layout'];stride={'packed':8,'padded':64,'shared':0}[layout]
        require(d['total_operations']==t*it==d['checksum'],'Counter operation/checksum identity')
        require(d['counter_values']==([t*it] if layout=='shared' else [it]*t),'Counter final values')
        require(d['counter_stride_bytes']==stride and d['counter_base_mod64']==0,'Counter layout/alignment')
        require(d['counter_offsets_bytes']==[stride*i for i in range(t)],'Counter address spacing')
        return
    n=d['n'];rounds=d['rounds'];require(n%20==0 and d['total_operations']==n*rounds,'Table operation count')
    require(len(d['round_seconds'])==rounds and all(x>0 for x in d['round_seconds']),'Round times')
    require(math.isclose(sum(d['round_seconds']),d['total_seconds'],rel_tol=1e-10),'Round timer sum')
    require(d['bulk_driver_wall_seconds']>=d['total_seconds'],'Excluded setup/validation timer identity')
    b=4
    while b<(n+1)//2:b*=2
    require(d['bucket_count']==b and d['lock_count']==(1 if d['strategy']=='coarse' else min(64,b)),'Hash/locking geometry')
    attempts={'lookup':[n,0,0],'insert':[0,n,0],'update':[n//5,2*n//5,2*n//5],'mixed':[7*n//10,3*n//20,3*n//20]}[d['workload']]
    require(d['attempts_find_insert_erase']==[x*rounds for x in attempts],'Workload operation fractions')
    require(all(0<=v<=a for a,v in zip(d['attempts_find_insert_erase'],d['success_find_insert_erase'])),'Successful count out of bounds')
    if d['workload']=='insert':require(d['success_find_insert_erase'][1]==n*rounds,'Insert-only is not fresh successful insertion')
    for k in ['bulk_final_size','latency_final_size']:require(0<=d[k]<=n,'Final size outside key universe')
    if d['workload'] in ['lookup','insert']:require(d['bulk_final_size']==d['latency_final_size']==n,'Wrong immutable/insert final size')
    samples=d['latency_samples_ns'];base=d['baseline_samples_ns'];require(len(samples)==len(base)==d['latency_samples_count'] and 0<len(samples)<=256*d['threads'],'Latency sample counts')
    for k in ['latency','baseline']:
        a=sorted(samples if k=='latency' else base);require(all(isinstance(x,int) and x>=0 for x in a),'Invalid raw latency')
        for p in ([50,95,99] if k=='latency' else [95,99]):require(d[f'{k}_p{p}_ns']==a[math.ceil(p/100*len(a))-1],'Quantile identity')

def expected_trace(n,threads,workload,distribution,seed):
    state=seed
    def next_random():
        nonlocal state
        state=(state+0x9e3779b97f4a7c15)&MASK;return mix(state)
    ops=[]
    for i in range(n):
        kind=0
        if workload=='insert':kind=1;ordinal=i
        else:
            hot=distribution=='hot' and next_random()%10<9
            ordinal=next_random()%(min(64,n) if hot else n)
            if hot:ordinal=ordinal*n//min(64,n)
            if workload=='lookup':ordinal+=n if next_random()&1 else 0
            elif workload=='mixed':kind=0 if i%20<14 else 1 if i%20<17 else 2
            else:kind=0 if i%10<2 else 1 if i%10<6 else 2
        k=mix(ordinal^seed);ops.append([kind,k,value(k)])
    for i in range(n,1,-1):
        j=next_random()%i;ops[i-1],ops[j]=ops[j],ops[i-1]
    return [ops[t::threads] for t in range(threads)]

def sequential_oracle(spec,d):
    expected=expected_trace(spec['n'],1,spec['workload'],spec['distribution'],spec['seed'])[0]
    require([op[:3] for op in d['traces']]==expected,'Python trace generator differs')
    initial=spec['n'] if spec['workload']=='lookup' else 0 if spec['workload']=='insert' else spec['n']//2
    ref={mix(i^spec['seed']):value(mix(i^spec['seed'])) for i in range(initial)}
    for kind,k,v,ok in d['traces']:
        if kind==0:require(ok==int(k in ref),'Sequential query oracle')
        elif kind==1:
            require(ok==int(k not in ref),'Sequential insert oracle');ref.setdefault(k,v)
        else:
            require(ok==int(k in ref),'Sequential erase oracle');ref.pop(k,None)
    require(len(ref)==d['latency_final_size']==d['bulk_final_size'],'Sequential final size oracle')

def linearizable(history):
    ops=history['operations'];total=len(ops);initial=tuple(sorted(tuple(x) for x in history['initial']));final=tuple(sorted(tuple(x) for x in history['final']))
    require(total<=20,'Bounded history too large')
    predecessors=[sum(1<<j for j,b in enumerate(ops) if b[5]<a[4]) for a in ops]
    @functools.lru_cache(None)
    def search(mask,state):
        if mask==(1<<total)-1:return state==final
        for i,op in enumerate(ops):
            if mask>>i&1 or predecessors[i]&~mask:continue
            _,_,kind,key,begin,end,ok,out=op;ref=dict(state)
            if not begin<end:continue
            if kind==0:
                if bool(ok)!=(key in ref) or (ok and out!=ref[key]):continue
            elif kind==1:
                if bool(ok)!=(key not in ref):continue
                ref.setdefault(key,value(key))
            else:
                if bool(ok)!=(key in ref):continue
                ref.pop(key,None)
            if search(mask|(1<<i),tuple(sorted(ref.items()))):return True
        return False
    return search(0,initial)

def main():
    allowed=sorted(os.sched_getaffinity(0));require(len(allowed)>=2,'A4 needs at least two allowed guest CPUs')
    started=time.time();env=dict(os.environ,ASAN_OPTIONS='detect_leaks=0:abort_on_error=1',UBSAN_OPTIONS='halt_on_error=1:print_stacktrace=1')
    native=run([P/'bin/a4_unit']);sanitized=run([P/'bin/a4_unit_sanitized'],env=env)
    require(native==sanitized,'Native/sanitized test scopes differ')
    print('Native and ASan/UBSan stress/reference checks passed.',flush=True)
    sequential=[]
    for seed in [0,MASK]:
        for strategy in ['coarse','striped']:
            for workload in ['lookup','insert','update','mixed']:
                for distribution in (['uniform'] if workload=='insert' else ['uniform','hot']):
                    for n in [80,200]:
                        spec=dict(kind='table',strategy=strategy,workload=workload,n=n,threads=1,seed=seed,distribution=distribution,cpus=allowed[:1])
                        d=run(command(spec,dump=True));metrics(d);sequential_oracle(spec,d);sequential.append(spec)
    histories=[]
    for strategy in ['coarse','striped']:
        for t in sorted(set([2,min(4,len(allowed))])):
            for seed in range(8):
                cmd=[P/'bin/a4_unit','--history',strategy,str(4320+seed),str(t),','.join(map(str,allowed[:t]))]
                h=run(cmd);require(linearizable(h),'No legal sequential history: '+str(cmd));histories.append(dict(strategy=strategy,seed=4320+seed,threads=t,history=h))
    impossible=dict(initial=[],operations=[[0,0,1,7,0,2,1,0],[1,0,1,7,1,3,1,0]],final=[[7,value(7)]])
    require(not linearizable(impossible),'Linearizability checker accepted two successful inserts of one absent key')
    counter_cases=[]
    for t in sorted(set([1,2,min(4,len(allowed))])):
        for layout in ['packed','padded','shared']:
            spec=dict(kind='counter',layout=layout,threads=t,cpus=allowed[:t]);metrics(run(command(spec,1000)));counter_cases.append(spec)
    good=[str(P/'bin/a4_bench'),'table','coarse','lookup','100','1','1','4320','uniform',str(allowed[0])]
    invalid=[good[:i]+[v]+good[i+1:] for i,v in [(2,'bad'),(3,'bad'),(4,'21'),(4,'0'),(4,'1000001'),(5,'0'),(6,'0'),(6,'257'),(7,'-1'),(8,'bad'),(9,'999999')]]
    invalid+=[good+['--bad'],[str(P/'bin/a4_bench'),'counter','bad','1','10',str(allowed[0])]]
    for cmd in invalid:
        r=subprocess.run(cmd,capture_output=True,text=True,timeout=10);require(r.returncode!=0,'Invalid arguments accepted')
    tsan_build=(P/'bin/tsan_build_status.txt').read_text().strip();race=dict(tsan_build=tsan_build)
    if tsan_build=='PASS':
        r=subprocess.run([str(P/'bin/a4_unit_tsan')],capture_output=True,text=True,timeout=180,env=dict(os.environ,TSAN_OPTIONS='halt_on_error=1:exitcode=66'))
        (P/'bin/tsan_stdout.txt').write_text(r.stdout);(P/'bin/tsan_stderr.txt').write_text(r.stderr)
        race.update(tsan_exit_code=r.returncode)
        if r.returncode==0:
            require(not r.stderr,'TSan emitted a diagnostic');require(json.loads(r.stdout)==native,'TSan test scope differs');race['status']='PASS_TSAN'
        elif re.search(r'FATAL: ThreadSanitizer: (unexpected memory mapping|can not mmap)|CHECK failed:.*personality',r.stderr):race.update(status='UNAVAILABLE',reason='TSan runtime could not initialize; original diagnostic preserved')
        else:raise RuntimeError('ThreadSanitizer failed; do not treat as unavailable:\n'+r.stderr)
    else:race.update(status='UNAVAILABLE',reason='TSan build unavailable; compiler diagnostic preserved')
    if race['status']=='UNAVAILABLE':
        if shutil.which('valgrind'):
            r=subprocess.run(['valgrind','--tool=helgrind','--error-exitcode=97',str(P/'bin/a4_unit')],capture_output=True,text=True,timeout=240)
            (P/'bin/helgrind_stdout.txt').write_text(r.stdout);(P/'bin/helgrind_stderr.txt').write_text(r.stderr)
            require(r.returncode==0 and 'ERROR SUMMARY: 0 errors' in r.stderr,'Helgrind reported an error or failed:\n'+r.stderr)
            race.update(status='PASS_HELGRIND',helgrind_exit_code=0)
        else:race['fallback']='Helgrind not installed; stronger reference, shared/private stress, duplicate-operation and bounded-history checks retained. No race-detector pass claimed.'
    record=dict(status='PASS',native=native,sanitized=sanitized,sequential_oracle_cases=len(sequential),linearizable_histories=len(histories),counter_layout_cases=len(counter_cases),invalid_input_cases=len(invalid),impossible_history_rejected=True,
                race_detector=race,elapsed_seconds=time.time()-started,leak_check='disabled explicitly; not claimed',sequential_cases=sequential,histories=histories,
                binaries_sha256={f.name:digest(f) for f in sorted((P/'bin').glob('*')) if f.is_file() and os.access(f,os.X_OK)})
    (P/'bin/selftest.json').write_text(json.dumps(record,indent=2)+'\n')
    print(f'PASS: {len(sequential)} Python sequential oracles, {len(histories)} legal concurrent histories, {len(counter_cases)} counter layouts; race detector: {race["status"]}.',flush=True)
    if race['status']=='UNAVAILABLE':print('Race detector unavailable: diagnostic and stronger-check evidence saved; no race-detector pass claimed.',flush=True)
if __name__=='__main__':main()
