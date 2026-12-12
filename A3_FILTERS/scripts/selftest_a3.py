"""Independent Python hash/bit-table oracles plus native and sanitizer stress tests."""
import datetime,hashlib,json,math,os,subprocess
from pathlib import Path

P=Path(__file__).resolve().parents[1]
MASK=(1<<64)-1
def mix(z):
    z=((z^(z>>30))*0xbf58476d1ce4e5b9)&MASK
    z=((z^(z>>27))*0x94d049bb133111eb)&MASK
    return z^(z>>31)
def key(ordinal,negative,seed):return mix(((seed<<1)+(ordinal<<1)+negative)&MASK)
def percentile(values,p):return sorted(values)[math.ceil(p*len(values))-1]
def command(spec,reps=3,dump=True):
    return [str(P/'bin/a3_bench'),spec['filter'],spec.get('mode','lookup'),str(spec['n']),str(spec['bits']),str(spec['target']),
            str(spec.get('load',.9)),str(spec.get('negative_percent',90)),str(spec.get('queries',113)),str(reps),str(spec.get('seed',4320)),
            str(spec.get('accuracy',257)),str(spec.get('samples',31))]+(['--dump'] if dump else [])

def verify_metrics(d):
    assert d['correctness']=='PASS' and d['initial_false_negatives']==0 and d['post_update_false_negatives']==0
    assert d['lookup_operations']==d['query_pool_size']*d['query_repetitions']
    assert d['lookup_hits']==d['warm_hits']*d['query_repetitions']
    assert d['query_pool_negatives']==d['query_pool_size']*d['negative_percent']//100
    assert d['query_pool_size']-d['query_pool_negatives']<=d['warm_hits']<=d['query_pool_size']
    assert math.isclose(d['lookup_mops_s'],d['lookup_operations']/d['lookup_seconds']/1e6)
    assert math.isclose(d['lookup_ns_per_query'],d['lookup_seconds']*1e9/d['lookup_operations'])
    assert math.isclose(d['measured_fpr'],d['false_positives']/d['accuracy_negative_queries'])
    assert 0<=d['false_positives']<=d['accuracy_negative_queries']
    for field,prefix in [('latency_samples_ns','latency'),('timer_baseline_samples_ns','timer_baseline')]:
        a=d[field];assert len(a)==d['latency_samples_count'] and all(isinstance(v,int) and v>=0 for v in a)
        for p,suffix in [(.5,'p50'),(.95,'p95'),(.99,'p99')]:assert d[f'{prefix}_{suffix}_ns']==percentile(a,p)
    assert d['filter_owned_bytes']>=d['payload_allocated_bytes']>0
    assert math.isclose(d['allocated_bits_per_initial_key'],8*d['filter_owned_bytes']/d['initial_inserted'])
    if d['filter']=='cuckoo':
        assert d['initial_inserted']+d['initial_insert_failures']==d['requested_insertions']
        assert sum(d['initial_relocation_hist'])==d['requested_insertions']
        assert math.isclose(d['initial_load'],d['initial_inserted']/d['capacity_slots_or_bloom_bits'])
        assert 0<=d['initial_max_relocations']<=500
    if d['mode']=='dynamic':
        cap=d['capacity_slots_or_bloom_bits']
        assert d['dynamic_insert_successes']+d['dynamic_insert_failures']==d['dynamic_insert_attempts']
        assert sum(d['dynamic_insert_relocation_hist'])==d['dynamic_insert_attempts']
        assert math.isclose(d['dynamic_insert_start_load'],d['initial_load'])
        assert math.isclose(d['dynamic_insert_end_load'],(d['initial_inserted']+d['dynamic_insert_successes'])/cap)
        assert math.isclose(d['dynamic_delete_end_load'],(d['initial_inserted']+d['dynamic_insert_successes']-d['dynamic_deletions'])/cap)
        assert d['dynamic_insert_seconds']>0 and d['dynamic_delete_seconds']>0
        assert 0<=d['deleted_keys_still_positive']<=d['dynamic_deletions']

def oracle(d):
    keys=d['accepted_keys'];negative=d['negative_keys'];seed=d['filter_seed'];bits=d['fingerprint_bits']
    inputs=[key(i,0,d['seed']) for i in range(d['requested_insertions'])]
    assert len(set(inputs))==len(inputs) and len(set(keys))==len(keys)
    assert set(keys)<=set(inputs) and len(keys)==d['initial_inserted']
    assert not set(inputs)&set(negative)
    assert negative==[key(1000000000+i,1,d['seed']) for i in range(d['accuracy_negative_queries'])]
    words=d['words'];mask=(1<<bits)-1
    def packed(slot):
        bit=slot*bits;w=bit//64;shift=bit%64
        value=words[w]>>shift
        if shift+bits>64:value|=words[w+1]<<(64-shift)
        return value&mask
    if d['filter']=='bloom':
        blocks=max(1,math.ceil(-len(inputs)*math.log(d['target_fpr'])/(math.log(2)**2)*1.3/512))
        hashes=min(16,max(1,math.floor(blocks*512/len(inputs)*math.log(2)+.5)))
        assert d['bloom_blocks']==blocks and d['bloom_hashes']==hashes
        expected=[0]*(blocks*8)
        def locations(k):
            h=mix(k^seed);b=mix(h^0x243f6a8885a308d3)%blocks
            pos=mix(h^0x13198a2e03707344)&511;step=(mix(h^0xa4093822299f31d0)&511)|1
            return [(b*8+((pos+j*step)&511)//64,((pos+j*step)&511)%64) for j in range(hashes)]
        for k in inputs:
            for w,bit in locations(k):expected[w]|=1<<bit
        assert words==expected,'Blocked Bloom bitset differs from Python reconstruction'
        def contains(k):return all(words[w]&(1<<bit) for w,bit in locations(k))
    elif d['filter']=='xor':
        segment=d['segment'];assert d['slots']==3*segment
        def contains(k):
            h=mix(k^seed)
            positions=[mix(h^0x243f6a8885a308d3)%segment,segment+mix(h^0x13198a2e03707344)%segment,2*segment+mix(h^0xa4093822299f31d0)%segment]
            return (packed(positions[0])^packed(positions[1])^packed(positions[2]))==(mix(h^0x082efa98ec4e6c89)&mask)
    else:
        buckets=d['buckets'];assert buckets*4==d['slots']
        assert sum(packed(i)!=0 for i in range(d['slots']))==len(keys)
        def contains(k):
            h=mix(k^seed);fp=1+mix(h^0x082efa98ec4e6c89)%mask
            first=mix(h^0x243f6a8885a308d3)&(buckets-1)
            delta=mix(fp^0xbe5466cf34e90c6c)&(buckets-1)
            if not delta and buckets>1:delta=1
            other=first^delta
            return any(packed(b*4+s)==fp for b in [first,other] for s in range(4))
    members=[int(contains(k)) for k in keys];nonmembers=[int(contains(k)) for k in negative]
    assert members==d['member_answers']==[1]*len(keys),'Independent oracle found member disagreement'
    assert nonmembers==d['negative_answers'],'Independent oracle found negative-query disagreement'
    assert sum(nonmembers)==d['false_positives']
    verify_metrics(d)

def main():
    cpus=sorted(os.sched_getaffinity(0));cpu=cpus[0]
    # Keep address/UB checks enabled. LeakSanitizer is a separate checker and
    # cannot run in some supervised/ptraced preparation environments.
    env=os.environ.copy();env['ASAN_OPTIONS']='detect_leaks=0:halt_on_error=1';env['UBSAN_OPTIONS']='halt_on_error=1:print_stacktrace=1'
    native={}
    for name in ['a3_unit','a3_unit_sanitized']:
        r=subprocess.run([str(P/'bin'/name)],env=env,text=True,capture_output=True,timeout=120)
        if r.returncode:raise RuntimeError(name+': '+r.stderr+r.stdout)
        if r.stderr.strip():raise RuntimeError(name+' emitted a diagnostic: '+r.stderr)
        native[name]=json.loads(r.stdout);assert native[name]['status']=='PASS'
    assert native['a3_unit']==native['a3_unit_sanitized']
    cases=[]
    for name,widths in [('bloom',[0]),('xor',[5,7,8,10,12,16]),('cuckoo',[8,10,12,13,16])]:
        for n in [1,17,257]:
            for width in widths:
                for target in ([.05,.01,.001] if name=='bloom' else [.01]):
                    spec=dict(filter=name,n=n,bits=width,target=target,negative_percent=[0,50,90][len(cases)%3],seed=4320)
                    r=subprocess.run(['taskset','-c',str(cpu),*command(spec)],text=True,capture_output=True,timeout=30)
                    if r.returncode:raise RuntimeError(r.stderr)
                    d=json.loads(r.stdout);oracle(d)
                    assert d['actual_affinity']==[cpu] and d['actual_cpu']==cpu
                    cases.append(spec)
    dynamic=[]
    for width in [8,12,16]:
        for load in [.5,.9,.98]:
            spec=dict(filter='cuckoo',mode='dynamic',n=1024,bits=width,target=.01,load=load)
            r=subprocess.run(['taskset','-c',str(cpu),*command(spec,dump=False)],text=True,capture_output=True,timeout=30)
            if r.returncode:raise RuntimeError(r.stderr)
            verify_metrics(json.loads(r.stdout));dynamic.append(spec)
    base=['cuckoo','lookup','257','12','.01','.9','90','113','3','4320','257','31']
    invalid=[]
    for index,value in [(0,'bad'),(1,'bad'),(2,'0'),(3,'0'),(3,'17'),(4,'nan'),(5,'1'),(6,'101'),(7,'0'),(8,'0'),(9,'-1'),(10,'0'),(11,'0')]:
        args=base.copy();args[index]=value
        assert subprocess.run([str(P/'bin/a3_bench'),*args],capture_output=True,timeout=10).returncode!=0
        invalid.append(dict(index=index,value=value))
    record=dict(status='PASS',time=datetime.datetime.now().astimezone().isoformat(),python_reference_cases=len(cases),dynamic_cases=len(dynamic),invalid_cases=len(invalid),
        cases=cases,dynamic=dynamic,invalid=invalid,native=native,
        binaries_sha256={name:hashlib.sha256((P/'bin'/name).read_bytes()).hexdigest() for name in ['a3_bench','a3_unit','a3_unit_sanitized']},
        sanitizer_options=dict(address=True,undefined_behavior=True,leak_checking=False),
        provenance='AI-written separate oracles and native/sanitizer checks. Running these does not imply independent human authorship.')
    (P/'bin/selftest.json').write_text(json.dumps(record,indent=2)+'\n')
    print(f'PASS: {len(cases)} Python table-oracle cases, {len(dynamic)} dynamic cases, {len(invalid)} invalid-input checks.')
    print(f"Native + ASan/UBSan: {native['a3_unit']['cuckoo_stress_steps']} update steps; {native['a3_unit']['failed_inserts_rolled_back']} failed insertions rolled back.")

if __name__=='__main__':main()
