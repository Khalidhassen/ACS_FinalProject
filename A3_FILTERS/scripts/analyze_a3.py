"""Audit original ZIP bytes and regenerate A3 tables and eight PNG/SVG figures."""
import argparse,csv,hashlib,json,math,statistics,sys,tempfile,zipfile
from pathlib import Path
from validate_main_a3 import validate
from validate_a3 import validate as validate_pilot

P=Path(__file__).resolve().parents[1]
DEFAULT='a3-main-20261207-181836-204634.zip'
PILOT='a3-pilot-20261207-165814-597076.zip'
NAMES={'bloom':'Blocked Bloom','xor':'XOR','cuckoo':'Cuckoo'}
COLORS={'bloom':'#087f8c','xor':'#8557a4','cuckoo':'#c77a19'}
SIZES=[1000000,5000000,10000000]

def require(ok,message):
    if not ok:raise RuntimeError(message)

def write_csv(path,rows):
    columns=list(dict.fromkeys(k for row in rows for k in row))
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=columns);w.writeheader()
        for r in rows:w.writerow({k:json.dumps(v) if isinstance(v,(dict,list)) else v for k,v in r.items()})

def unpack(archive,root):
    with zipfile.ZipFile(archive) as z:
        require(len(z.namelist())==len(set(z.namelist())),'Duplicate ZIP entries')
        require(sum(i.file_size for i in z.infolist())<1024**3,'Unexpectedly large archive')
        for i in z.infolist():
            require((root/i.filename).resolve().is_relative_to(root.resolve()) and
                    (i.external_attr>>16)&0o170000!=0o120000,'Unsafe ZIP member')
        z.extractall(root)
    folders=list(root.iterdir())
    require(len(folders)==1 and folders[0].is_dir(),'Expected one raw-session folder')
    return folders[0]

def select(rows,**criteria):
    matches=[r for r in rows if all(r[k]==v for k,v in criteria.items())]
    require(len(matches)==1,f'Expected one condition: {criteria}; got {len(matches)}')
    return matches[0]

def derive(rows,summaries):
    profiles=[s for s in summaries if 'profiles' in s['families']]
    misses=[r for r in rows if r['goal_met_point_estimate'] is False and 'profiles' in r['families']]
    # The same filter population is queried at three shares; those are not
    # three independent false-positive experiments.
    distinct_misses=list({(r['filter'],r['n_spec'],r['bits'],r['seed']):r for r in misses}.values())
    dynamic=[]
    for s in summaries:
        if s['mode']!='dynamic':continue
        group=[r for r in rows if r['condition']==s['condition']]
        row={k:s[k] for k in ['condition','n','bits','load','median_achieved_load','median_insert_attempt_mops_s','median_insert_success_mops_s','median_insert_failure_rate','median_mean_insert_relocations','median_delete_mops_s','median_insert_start_load','median_insert_end_load','median_delete_end_load']}
        row['median_initial_rejection_fraction']=statistics.median(r['initial_insert_failures']/r['requested_insertions'] for r in group)
        row['median_initial_relocations_per_attempt']=statistics.median(r['initial_relocations']/r['requested_insertions'] for r in group)
        for field in ['insert_attempt_mops_s','insert_success_mops_s','delete_mops_s','insert_failure_rate','mean_insert_relocations','insert_start_load','insert_end_load']:
            row['min_'+field]=min(r[field] for r in group);row['max_'+field]=max(r[field] for r in group)
        dynamic.append(row)
    models=[]
    for n in SIZES:
        a=select(profiles,filter='bloom',n=n,goal=.01,negative_percent=90)
        b=select(profiles,filter='xor',n=n,goal=.01,negative_percent=90)
        difference=(1/a['median_lookup_mops_s']-1/b['median_lookup_mops_s'])*1e-6
        extra=b['median_build_seconds']-a['median_build_seconds']
        models.append(dict(n=n,goal=.01,negative_percent=90,bloom_build_seconds=a['median_build_seconds'],xor_build_seconds=b['median_build_seconds'],
            bloom_lookup_ns=1e3/a['median_lookup_mops_s'],xor_lookup_ns=1e3/b['median_lookup_mops_s'],
            modeled_queries_to_amortize_extra_xor_build=extra/difference if difference>0 and extra>0 else None,
            caveat='Additive model using medians and warm reused queries; different achieved FPRs. Not an end-to-end measured break-even.'))
    findings=dict(profile_goal_miss_trial_rows=len(misses),distinct_missed_populations=len(distinct_misses),
        missed_populations=[{k:r[k] for k in ['filter','n_spec','bits','repeat','seed','false_positives','negative_queries','fpr','goal','fpr_wilson_low','fpr_wilson_high']} for r in distinct_misses],
        lookup_initial_insert_failures=sum(r['initial_insert_failures'] for r in rows if r['mode']=='lookup'),
        max_xor_build_attempts=max(r['build_attempts'] for r in rows if r['filter']=='xor'),
        timer_baseline_p99_range_ns=[min(r['baseline_p99_ns'] for r in rows),max(r['baseline_p99_ns'] for r in rows)],
        lookup_p99_range_ns=[min(r['latency_p99_ns'] for r in rows),max(r['latency_p99_ns'] for r in rows)],
        bloom_main_goal_misses=sum(r['goal_met_point_estimate'] is False for r in rows if r['filter']=='bloom' and 'profiles' in r['families']),
        full_coverage_main_trials=len(rows))
    return dynamic,models,findings

def plots(rows,summaries,dynamic,out):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    plt.rcParams.update({'font.size':9,'axes.spines.top':False,'axes.spines.right':False,'axes.grid':True,'grid.alpha':.2,'svg.fonttype':'none'})
    out.mkdir(parents=True,exist_ok=True)
    def save(fig,name,note):
        fig.text(.5,.008,note,ha='center',fontsize=8)
        fig.tight_layout(rect=[0,.045,1,.955])
        fig.savefig(out/(name+'.png'),dpi=170)
        fig.savefig(out/(name+'.svg'))
        plt.close(fig)
    def series(ax,group,x,metric,color,label,scale=1,marker='o'):
        group=sorted(group,key=lambda s:s[x]);xs=[s[x] for s in group]
        med=[s['median_'+metric]*scale for s in group]
        low=[s.get('min_'+metric,s['median_'+metric])*scale for s in group]
        high=[s.get('max_'+metric,s['median_'+metric])*scale for s in group]
        ax.plot(xs,med,color=color,marker=marker,label=label)
        ax.fill_between(xs,low,high,color=color,alpha=.12)

    # Computational controls are shown once at 90% negatives.
    fig,axes=plt.subplots(1,3,figsize=(13,4.5))
    for ax,n in zip(axes,SIZES):
        group=[s for s in summaries if s['mode']=='lookup' and s['n']==n and s['negative_percent']==90]
        for s in group:
            x=s['median_fpr']*100;y=s['median_bpe'];name=s['filter']
            ax.errorbar(x,y,xerr=[[x-s['min_fpr']*100],[s['max_fpr']*100-x]],color=COLORS[name],marker={'bloom':'o','xor':'s','cuckoo':'^'}[name],capsize=2,ms=5,lw=1)
            if name!='bloom':ax.annotate(str(s['bits']),(x,y),xytext=(4,4),textcoords='offset points',fontsize=7,color=COLORS[name])
        for goal in [.1,1,5]:ax.axvline(goal,color='#999999',ls=':',lw=.7)
        ax.set(xscale='log',xlabel='Measured false positives (%)',ylabel='Allocated bits / accepted key',title=f'{n//1000000}M attempted keys')
    axes[0].legend(handles=[Line2D([],[],marker=m,color=COLORS[n],ls='',label=NAMES[n]) for n,m in [('bloom','o'),('xor','s'),('cuckoo','^')]],frameon=False,loc='upper right')
    fig.suptitle('Space versus achieved accuracy; fingerprint points labeled by bit width')
    save(fig,'space_accuracy','Five seed-population medians; horizontal bars = min–max FPR. Dotted accuracy goals: 0.1%, 1%, 5%.')

    fig,axes=plt.subplots(3,3,figsize=(12.5,10))
    for row,goal in enumerate([.05,.01,.001]):
        for col,n in enumerate(SIZES):
            ax=axes[row,col]
            for name in NAMES:
                group=[s for s in summaries if 'profiles' in s['families'] and s['n']==n and s['goal']==goal and s['filter']==name]
                series(ax,group,'negative_percent','lookup_mops_s',COLORS[name],NAMES[name])
            ax.set(title=f'{n//1000000}M keys | {goal*100:g}% goal',xlabel='Negative query share (%)',ylabel='Million queries / second',xticks=[0,50,90])
    axes[0,0].legend(frameon=False,fontsize=8)
    fig.suptitle('Bulk lookup throughput across query mixes and accuracy goals')
    save(fig,'lookup_mix','Median and min–max across five seeds. Same accuracy ceiling, different achieved FPRs; warm repeated query pool.')

    fig,axes=plt.subplots(2,3,figsize=(12.5,7))
    for row,metric in enumerate(['latency_p95_ns','latency_p99_ns']):
        for col,n in enumerate(SIZES):
            ax=axes[row,col]
            for name in NAMES:
                group=[s for s in summaries if 'profiles' in s['families'] and s['goal']==.01 and s['n']==n and s['filter']==name]
                series(ax,group,'negative_percent',metric,COLORS[name],NAMES[name])
            baseline=[r['baseline_p95_ns' if row==0 else 'baseline_p99_ns'] for r in rows if 'profiles' in r['families'] and r['goal']==.01 and r['n_spec']==n]
            ax.axhspan(min(baseline),max(baseline),color='#666666',alpha=.16,label='Timer/wrapper baseline range')
            ax.set(title=f'{n//1000000}M keys | '+('p95' if row==0 else 'p99'),xlabel='Negative query share (%)',ylabel='Instrumented latency (ns)',xticks=[0,50,90],ylim=(0,None))
    axes[0,0].legend(frameon=False,fontsize=7)
    fig.suptitle('Lookup tails at the 1% goal; timestamps and wrapper remain included')
    save(fig,'lookup_tails','Median of five per-trial quantiles, shaded min–max. Gray = baseline quantile range; no baseline subtraction.')

    fig,axes=plt.subplots(2,2,figsize=(11,8))
    profiles=[s for s in summaries if 'profiles' in s['families'] and s['goal']==.01 and s['negative_percent']==90]
    for name in NAMES:
        group=[s for s in profiles if s['filter']==name]
        for ax,metric,ylabel in [(axes[0,0],'lookup_mops_s','Million queries / second'),(axes[0,1],'build_seconds','Construction seconds')]:
            series(ax,group,'n',metric,COLORS[name],NAMES[name]);ax.set(xscale='log',xlabel='Attempted keys',ylabel=ylabel)
        memory=[statistics.median(r['filter_owned_bytes'] for r in rows if r['condition']==s['condition'])/2**20 for s in sorted(group,key=lambda s:s['n'])]
        axes[1,0].plot(SIZES,memory,'o-',color=COLORS[name],label=NAMES[name])
    scratch=[statistics.median(r['xor_auxiliary_bytes'] for r in rows if r['condition']==s['condition'])/2**20 for s in sorted([s for s in profiles if s['filter']=='xor'],key=lambda s:s['n'])]
    axes[1,1].plot(SIZES,scratch,'s-',color=COLORS['xor'],label='XOR auxiliary construction buffers')
    axes[0,1].set_yscale('log')
    axes[1,0].axhline(24,color='#666666',ls='--',label='24 MiB guest-reported LLC')
    axes[1,0].set(xscale='log',xlabel='Attempted keys',ylabel='Filter-owned MiB')
    axes[1,1].set(xscale='log',xlabel='Attempted keys',ylabel='XOR auxiliary construction MiB')
    axes[0,0].legend(frameon=False);axes[1,0].legend(frameon=False,fontsize=8)
    fig.suptitle('Size and construction costs at the 1% goal, 90% negative queries')
    save(fig,'size_build','Guest cache size is context, not a measured miss boundary. Construction scratch excludes final filter and external key buffers.')

    fig,axes=plt.subplots(2,3,figsize=(12.5,7))
    for col,n in enumerate(SIZES):
        for name in ['xor','cuckoo']:
            group=[s for s in summaries if 'fingerprints' in s['families'] and s['n']==n and s['filter']==name]
            series(axes[0,col],group,'bits','lookup_mops_s',COLORS[name],NAMES[name])
            series(axes[1,col],group,'bits','fpr',COLORS[name],NAMES[name],scale=100)
        axes[0,col].set(title=f'{n//1000000}M keys',xlabel='Packed fingerprint bits',ylabel='Million queries / second',xticks=[8,12,16])
        axes[1,col].set(yscale='log',xlabel='Packed fingerprint bits',ylabel='False positives (%)',xticks=[8,12,16])
    axes[0,0].legend(frameon=False)
    fig.suptitle('Fingerprint width: accuracy gains and lookup costs at 90% negatives')
    save(fig,'fingerprints','Five seed medians with min–max ranges. Twelve-bit entries can cross 64-bit boundaries; sixteen-bit entries use more space.')

    fig,axes=plt.subplots(2,3,figsize=(12.5,8))
    for row,cap in enumerate([1048576,8388608]):
        for col,bits in enumerate([8,12,16]):
            ax=axes[row,col];g=[s for s in dynamic if s['n']==cap and s['bits']==bits]
            for metric,color,label in [('insert_attempt_mops_s','#bf6b19','Insert attempts'),('insert_success_mops_s','#8557a4','Successful inserts'),('delete_mops_s','#087f8c','Known-present deletions')]:
                series(ax,g,'load',metric,color,label)
            ax.set(yscale='log',xlabel='Requested initial load',ylabel='Million operations / second',title=f'{cap:,} slots | {bits} bits',xticks=[.5,.75,.9,.985])
    axes[0,0].legend(frameon=False,fontsize=7)
    fig.suptitle('Dynamic Cuckoo updates: accepted work diverges from attempted work')
    save(fig,'dynamic_updates','Five seed medians/ranges. Update batches change occupancy; start/end loads and exact counts are retained in dynamic.csv.')

    fig,axes=plt.subplots(2,3,figsize=(12.5,8))
    width_colors={8:'#087f8c',12:'#8557a4',16:'#bf6b19'}
    for row,cap in enumerate([1048576,8388608]):
        for bits,color in width_colors.items():
            g=sorted([s for s in dynamic if s['n']==cap and s['bits']==bits],key=lambda s:s['load']);x=[s['load'] for s in g]
            axes[row,0].plot(x,[s['median_insert_failure_rate']*100 for s in g],'o-',color=color,label=f'{bits}-bit pressure')
            axes[row,0].plot(x,[s['median_initial_rejection_fraction']*100 for s in g],':',color=color)
            axes[row,1].plot(x,[s['median_mean_insert_relocations'] for s in g],'o-',color=color,label=f'{bits} bits')
            axes[row,2].errorbar(x,[s['median_insert_start_load'] for s in g],yerr=[[0]*len(g),[s['median_insert_end_load']-s['median_insert_start_load'] for s in g]],fmt='o-',color=color,capsize=3,label=f'{bits} bits')
        axes[row,2].plot([.94,.99],[.94,.99],ls='--',color='#666666',label='Requested = achieved')
        for ax in axes[row,:]:ax.set(xlabel='Requested initial load',xticks=[.5,.75,.9,.985])
        axes[row,0].set(ylabel='Rejected insertions (%)',title=f'{cap:,} slots | failures')
        axes[row,1].set(ylabel='Mean relocations / pressure attempt',title='Eviction pressure',yscale='log')
        axes[row,2].set(ylabel='Accepted occupancy fraction',title='High-load actual start → insertion end',xlim=(.945,.99),ylim=(.945,.993),xticks=[.95,.97,.985])
    axes[0,0].legend(frameon=False,fontsize=7);axes[0,1].legend(frameon=False,fontsize=7);axes[0,2].legend(frameon=False,fontsize=7)
    fig.suptitle('Why high requested occupancy is not a successful full build')
    save(fig,'dynamic_failures','Failure panel: solid = pressure batch, dotted = initial fill. Occupancy markers = start; upward bars = median insertion end.')

    fig,axes=plt.subplots(1,2,figsize=(11,4.8))
    group=sorted([s for s in summaries if s['filter']=='bloom' and s['n']==1000000 and s['negative_percent']==90 and s['goal']==.001],key=lambda s:s['median_bpe'])
    for ax,metric,scale,ylabel in [(axes[0],'fpr',100,'Measured false positives (%)'),(axes[1],'lookup_mops_s',1,'Million queries / second')]:
        x=[s['median_bpe'] for s in group];med=[s['median_'+metric]*scale for s in group]
        ax.errorbar(x,med,yerr=[[s['median_'+metric]*scale-s['min_'+metric]*scale for s in group],[s['max_'+metric]*scale-s['median_'+metric]*scale for s in group]],fmt='o-',color=COLORS['bloom'],capsize=4)
        for s,y in zip(group,med):ax.annotate(f"input {s['target']:g}",(s['median_bpe'],y),xytext=(0,9),textcoords='offset points',ha='center',fontsize=8)
        ax.set(xlabel='Allocated bits / key',ylabel=ylabel);ax.margins(x=.2)
    axes[0].axhline(.1,color='#aa3333',ls='--',label='0.1% measured-accuracy goal');axes[0].legend(frameon=False)
    axes[0].set_ylim(0,.2)
    fig.suptitle('Retained Bloom sizing failure and larger allocations: 1M keys, 90% negatives')
    save(fig,'bloom_sizing','Sizing input controls allocation and is not an achieved-FPR claim. Five main seeds; original pilot is separate.')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive',type=Path,default=P/'data/raw'/DEFAULT)
    parser.add_argument('--allow-new-session',action='store_true',help='Analyze a separately collected main study without replacing preserved archive hashes')
    args=parser.parse_args();archive=args.archive.resolve()
    known=json.loads((P/'data/raw/archive_sha256.json').read_text());h=hashlib.sha256(archive.read_bytes()).hexdigest()
    require(archive.name in known or args.allow_new_session,'Unknown archive; use --allow-new-session for an additional collection')
    if archive.name in known:require(h==known[archive.name],'Original archive SHA-256 mismatch')
    pilot=P/'data/raw'/PILOT
    require(hashlib.sha256(pilot.read_bytes()).hexdigest()==known[PILOT],'Original pilot ZIP hash mismatch')
    with tempfile.TemporaryDirectory(prefix='a3-audit-') as temp:
        root=Path(temp);raw=unpack(archive,root/'main')
        audit,rows,summaries=validate(raw,write=False)
        require(audit['stage']=='main','A full main study is required')
        session=json.loads((raw/'session.json').read_text())
        power={k:(raw/f'windows_power_{k}.txt').read_text() for k in ['before','after']}
        require(all('Performance' in p for p in power.values()),'Unexpected recorded power policy')
        environment={n:(raw/n).read_text() for n in ['uname.txt','lscpu.txt','os-release.txt','build_flags.txt','compiler.txt']}
        pilot_audit=validate_pilot(unpack(pilot,root/'pilot'),write=False)
    out=P/'data/processed'/archive.stem;out.mkdir(parents=True,exist_ok=True)
    dynamic,models,findings=derive(rows,summaries)
    for name,records in [('trials',rows),('summary',summaries),('dynamic',dynamic),('build_amortization_model',models)]:write_csv(out/(name+'.csv'),records)
    figures=['space_accuracy','lookup_mix','lookup_tails','size_build','fingerprints','dynamic_updates','dynamic_failures','bloom_sizing']
    (out/'validation.json').write_text(json.dumps(dict(audit,archive_sha256=h,pilot_validation=pilot_audit),indent=2)+'\n')
    (out/'findings.json').write_text(json.dumps(dict(findings,session=session,environment=environment,power=power,figures=figures),indent=2)+'\n')
    plots(rows,summaries,dynamic,P/'plots')
    import matplotlib
    provenance=dict(python=sys.version,matplotlib=matplotlib.__version__,source_archive_sha256=h,
        code_sha256={str(f.relative_to(P)):hashlib.sha256(f.read_bytes()).hexdigest() for f in [Path(__file__),P/'scripts/validate_main_a3.py',P/'scripts/validate_a3.py',P/'scripts/design_main_a3.py']},
        derived_policy='Derived tables/plots may be regenerated. Original raw archives and archived manifests are never changed.')
    (out/'analysis_provenance.json').write_text(json.dumps(provenance,indent=2)+'\n')
    print(f"PASS: {audit['trials']} main trials, {audit['raw_files_hashed']} byte-hashed raw files; {pilot_audit['trials']} separate pilot trials.")
    print('Derived tables:',out);print('Eight PNG/SVG figures:',P/'plots')

if __name__=='__main__':main()
