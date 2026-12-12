"""Original checks plus main-seed oracles/histories and up-to-16-worker stress."""
import json,os,re,shutil,subprocess,time
from selftest_a4 import P,main as base,run,command,metrics,sequential_oracle,linearizable,require,digest
from design_main_a4 import SEEDS

def main():
    base();tests=json.loads((P/'bin/selftest.json').read_text());allowed=sorted(os.sched_getaffinity(0))
    env=dict(os.environ,ASAN_OPTIONS='detect_leaks=0:abort_on_error=1',UBSAN_OPTIONS='halt_on_error=1:print_stacktrace=1')
    native=run([P/'bin/a4_ext_unit']);sanitized=run([P/'bin/a4_ext_unit_sanitized'],env=env);require(native==sanitized,'Extended native/sanitized scopes differ')
    oracles=[];histories=[]
    for seed in SEEDS:
        for strategy in ['coarse','striped']:
            for workload in ['lookup','insert','update','mixed']:
                for distribution in (['uniform'] if workload=='insert' else ['uniform','hot']):
                    spec=dict(kind='table',strategy=strategy,workload=workload,distribution=distribution,n=20,threads=1,seed=seed,cpus=allowed[:1])
                    d=run(command(spec,dump=True));metrics(d);sequential_oracle(spec,d);oracles.append(spec)
            for t in sorted(set([2,min(4,len(allowed))])):
                h=run([P/'bin/a4_unit','--history',strategy,str(seed),str(t),','.join(map(str,allowed[:t]))]);require(linearizable(h),'Main-seed history not linearizable');histories.append(dict(seed=seed,strategy=strategy,threads=t,history=h))
    race=dict(tsan_build=(P/'bin/ext_tsan_build_status.txt').read_text().strip())
    if race['tsan_build']=='PASS':
        r=subprocess.run([str(P/'bin/a4_ext_unit_tsan')],capture_output=True,text=True,timeout=180,env=dict(os.environ,TSAN_OPTIONS='halt_on_error=1:exitcode=66'))
        (P/'bin/ext_tsan_stdout.txt').write_text(r.stdout);(P/'bin/ext_tsan_stderr.txt').write_text(r.stderr);race['tsan_exit_code']=r.returncode
        if r.returncode==0:
            require(not r.stderr and json.loads(r.stdout)==native,'Extended TSan diagnostics/scope mismatch');race['status']='PASS_TSAN'
        elif 'WARNING: ThreadSanitizer' in r.stderr:raise RuntimeError('Extended TSan reported a race:\n'+r.stderr)
        elif re.search(r'FATAL: ThreadSanitizer: (unexpected memory mapping|can not mmap)|CHECK failed:.*personality',r.stderr):race.update(status='UNAVAILABLE',reason='Extended TSan runtime initialization failed; diagnostic preserved')
        else:raise RuntimeError('Extended TSan failed; not treated as unavailable:\n'+r.stderr)
    else:race.update(status='UNAVAILABLE',reason='Extended TSan build unavailable; diagnostic retained')
    if race['status']=='UNAVAILABLE':
        if shutil.which('valgrind'):
            r=subprocess.run(['valgrind','--tool=helgrind','--error-exitcode=97',str(P/'bin/a4_ext_unit')],capture_output=True,text=True,timeout=240)
            (P/'bin/ext_helgrind_stdout.txt').write_text(r.stdout);(P/'bin/ext_helgrind_stderr.txt').write_text(r.stderr)
            require(r.returncode==0 and 'ERROR SUMMARY: 0 errors' in r.stderr,'Extended Helgrind failed:\n'+r.stderr);race.update(status='PASS_HELGRIND',helgrind_exit_code=0)
        else:race['fallback']='Helgrind absent. Native/sanitized full-worker reference stress and bounded histories passed; no race-detector pass claimed.'
    record=dict(status='PASS',original_selftest_sha256=digest(P/'bin/selftest.json'),native=native,sanitized=sanitized,main_seed_oracles=len(oracles),main_histories=len(histories),oracles=oracles,histories=histories,
        race_detector=race,binaries_sha256={f.name:digest(f) for f in sorted((P/'bin').glob('*')) if f.is_file() and os.access(f,os.X_OK)})
    (P/'bin/main_selftest.json').write_text(json.dumps(record,indent=2)+'\n')
    print(f'PASS: extended stress at {native["workers"]} guest workers; {len(oracles)} new seed oracles, {len(histories)} new histories; extra race tool: {race["status"]}.',flush=True)
if __name__=='__main__':main()
