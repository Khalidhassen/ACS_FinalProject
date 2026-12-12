"""Revalidate the original main ZIP; regenerate derived tables and eight figures."""
import argparse,csv,datetime,hashlib,json,math,statistics,sys,tempfile,zipfile
from pathlib import Path
from validate_main_a2 import validate

P=Path(__file__).resolve().parents[1]
DEFAULT='a2-main-20261206-173651-313888.zip'
COLORS={'dense':'#087e8b','csr':'#7c4d9e','scalar':'#e59b43'}
SHAPES=[(256,256,256),(768,768,768),(1024,768,128)]

def write_csv(path,rows):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('w',newline='') as handle:
        writer=csv.DictWriter(handle,fieldnames=list(rows[0]));writer.writeheader()
        for row in rows:
            writer.writerow({k:json.dumps(v) if isinstance(v,(list,dict)) else v for k,v in row.items()})

def find(rows,**conditions):
    matches=[r for r in rows if all(r[k]==v for k,v in conditions.items())]
    if len(matches)!=1:raise RuntimeError(f'Expected one result, got {len(matches)}: {conditions}')
    return matches[0]

def standard(rows,shape,density,algorithm,**extra):
    cond=dict(m=shape[0],k=shape[1],n=shape[2],density=density,algorithm=algorithm,
              mode='simd',threads=1,layout='row',tile=64,kblock=32,structure='uniform')
    cond.update(extra)
    return find(rows,**cond)

def label(shape):
    return f'{shape[0]}³' if len(set(shape))==1 else f'{shape[0]}×{shape[1]}×{shape[2]}'

def derive(rows,probes):
    densities=[];amortization=[];speedups=[];roofline=[];crossovers=[]
    for shape in SHAPES:
        group=[]
        for density in [.001,.005,.01,.025,.05,.1,.25,.5,.75,1]:
            d=standard(rows,shape,density,'dense');s=standard(rows,shape,density,'csr')
            record=dict(m=shape[0],k=shape[1],n=shape[2],requested_density=density,actual_density=s['actual_density'],nnz=s['nnz'],
                dense_ms=1000*d['median_seconds'],csr_ms=1000*s['median_seconds'],dense_min_ms=1000*d['min_seconds'],dense_max_ms=1000*d['max_seconds'],
                csr_min_ms=1000*s['min_seconds'],csr_max_ms=1000*s['max_seconds'],dense_over_csr=d['median_seconds']/s['median_seconds'],
                conversion_ms=1000*s['median_conversion_seconds'],ranges_overlap=not(d['max_seconds']<s['min_seconds'] or s['max_seconds']<d['min_seconds']))
            densities.append(record);group.append(record)
        for a,b in zip(group,group[1:]):
            if a['dense_over_csr']>=1 and b['dense_over_csr']<1:
                crossovers.append(dict(m=shape[0],k=shape[1],n=shape[2],lower_actual_density=a['actual_density'],upper_actual_density=b['actual_density'],
                    lower_requested_density=a['requested_density'],upper_requested_density=b['requested_density'],
                    lower_ranges_overlap=a['ranges_overlap'],upper_ranges_overlap=b['ranges_overlap'],basis='Adjacent sampled median crossing; not an exact interpolated threshold or confidence interval.'))
    for s in rows:
        if s['algorithm']!='csr':continue
        cond={k:s[k] for k in ['m','k','n','density','mode','threads','layout','tile','kblock','structure']};cond['algorithm']='dense'
        matches=[r for r in rows if all(r[k]==v for k,v in cond.items())]
        if len(matches)!=1:continue
        d=matches[0];gap=d['median_seconds']-s['median_seconds'];conversion=s['median_conversion_seconds']
        amortization.append(dict(**{k:s[k] for k in ['m','k','n','density','actual_density','mode','threads','layout','tile','kblock','structure']},
            dense_ms=1000*d['median_seconds'],csr_ms=1000*s['median_seconds'],conversion_ms=conversion*1000,
            modeled_one_use_cost_over_dense=(conversion+s['median_seconds'])/d['median_seconds'],
            strict_amortization_reuses=math.floor(conversion/gap)+1 if gap>0 else 'never',
            model='Separate conversion plus warm kernels; not a measured cold end-to-end call.'))
    for r in rows:
        if 'scaling' not in r['families'].split(';'):continue
        shape=(r['m'],r['k'],r['n'])
        base=standard(rows,shape,r['density'],r['algorithm'],mode='scalar')
        simd=standard(rows,shape,r['density'],r['algorithm'])
        speedups.append(dict(**{k:r[k] for k in ['m','k','n','density','algorithm','mode','threads']},
            milliseconds=1000*r['median_seconds'],speedup_over_scalar_one=base['median_seconds']/r['median_seconds'],
            simd_only_speedup=base['median_seconds']/simd['median_seconds']))
    reference=[]
    for threads in sorted({p['threads'] for p in probes}):
        reference.append(dict(threads=threads,
            useful_bandwidth_gb_s=statistics.median(p['useful_gb_s'] for p in probes if p['kind']=='bandwidth' and p['threads']==threads),
            empirical_nonfma_gflops=statistics.median(p['gflops'] for p in probes if p['kind']=='compute' and p['threads']==threads)))
    for r in rows:
        if 'size' not in r['families'].split(';'):continue
        useful=r['dense_working_set_bytes'] if r['algorithm']=='dense' else r['csr_working_set_bytes']
        intensity=r['algorithm_flops_per_multiply']/useful
        ref=next(x for x in reference if x['threads']==r['threads'])
        ceiling=min(ref['empirical_nonfma_gflops'],ref['useful_bandwidth_gb_s']*intensity)
        roofline.append(dict(m=r['m'],k=r['k'],n=r['n'],threads=r['threads'],algorithm=r['algorithm'],nnz=r['nnz'],actual_density=r['actual_density'],
            useful_working_bytes=useful,model_flops_per_useful_byte=intensity,achieved_gflops=r['median_gflops'],
            model_reference_gflops=ceiling,fraction_of_model_reference=r['median_gflops']/ceiling if ceiling else '',
            interpretation='empty A: exclude from FLOP plots' if not intensity else ('large logical footprint; optimistic useful-byte model' if useful>24*1024**2 else 'potentially cached; model is not a strict DRAM bound')))
    return dict(density=densities,crossovers=crossovers,amortization=amortization,speedups=speedups,roofline=roofline,reference=reference)

def make_plots(rows,tables,directory):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.ticker import ScalarFormatter
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False,
        'axes.titleweight':'bold','axes.grid':True,'grid.alpha':.16,'figure.facecolor':'white','savefig.facecolor':'white'})
    directory.mkdir(parents=True,exist_ok=True)
    def save(fig,name):
        fig.savefig(directory/(name+'.png'),dpi=190,bbox_inches='tight')
        fig.savefig(directory/(name+'.svg'),bbox_inches='tight');plt.close(fig)
    def error(ax,x,rs,color,legend,scale=1000,style='-'):
        median=[r['median_seconds']*scale for r in rs]
        err=[[m-r['min_seconds']*scale for m,r in zip(median,rs)],
             [r['max_seconds']*scale-m for m,r in zip(median,rs)]]
        ax.errorbar(x,median,yerr=err,color=color,label=legend,marker='o',ms=4,capsize=2,lw=1.6,ls=style)
    fig,axes=plt.subplots(1,3,figsize=(14,4.2),constrained_layout=True)
    for ax,shape in zip(axes,SHAPES):
        for alg in ['dense','csr']:
            rs=[standard(rows,shape,d,alg) for d in [.001,.005,.01,.025,.05,.1,.25,.5,.75,1]]
            error(ax,[r['actual_density']*100 for r in rs],rs,COLORS[alg],alg.upper())
        crossing=next(c for c in tables['crossovers'] if (c['m'],c['k'],c['n'])==shape)
        ax.axvspan(crossing['lower_actual_density']*100,crossing['upper_actual_density']*100,color='#e59b43',alpha=.16)
        ax.set(xscale='log',yscale='log',title=label(shape),xlabel='Actual nonzero density (%)',ylabel='Time per multiply (ms)')
        ax.set_xticks([.1,1,10,100]);ax.xaxis.set_major_formatter(ScalarFormatter())
    axes[0].legend(frameon=False)
    fig.suptitle('Density cross-over: row-major AVX2, one worker; median and min–max of five runs',fontsize=12)
    save(fig,'density_break_even')
    fig,axes=plt.subplots(2,4,figsize=(15,7),constrained_layout=True)
    for ax,(shape,density,alg) in zip(axes.flat,[(s,d,a) for s in SHAPES[1:] for d in [.01,.5] for a in ['dense','csr']]):
        baseline=standard(rows,shape,density,alg,mode='scalar')['median_seconds']
        for mode,legend,color in [('scalar','Threads only','#e59b43'),('simd','SIMD + threads','#087e8b')]:
            rs=[standard(rows,shape,density,alg,mode=mode,threads=t) for t in [1,2,4,8,14]]
            values=[baseline/r['median_seconds'] for r in rs]
            errs=[[v-baseline/r['max_seconds'] for v,r in zip(values,rs)],
                  [baseline/r['min_seconds']-v for v,r in zip(values,rs)]]
            ax.errorbar([1,2,4,8,14],values,yerr=errs,label=legend,color=color,marker='o',capsize=2,ms=4)
        only=baseline/standard(rows,shape,density,alg)['median_seconds']
        ax.axhline(only,color='#7c4d9e',ls=':',label='SIMD only')
        ax.set(title=f'{label(shape)} · {density:.0%} · {alg.upper()}',xlabel='Guest workers',ylabel='Speedup / scalar, one worker',xticks=[1,2,4,8,14])
    axes[0,0].legend(frameon=False,fontsize=8)
    fig.suptitle('Separated SIMD and threading gains; error bars vary the numerator-fixed trial runtime',fontsize=12)
    save(fig,'simd_threading')
    fig,axes=plt.subplots(1,2,figsize=(12,4.7),constrained_layout=True)
    for ax,threads in zip(axes,[1,14]):
        for alg in ['dense','csr']:
            rs=sorted([r for r in rows if 'size' in r['families'].split(';') and r['threads']==threads and r['algorithm']==alg],key=lambda r:r['m'])
            rs=[r for r in rs if r['algorithm_flops_per_multiply']>0]
            bytekey='dense_working_set_bytes' if alg=='dense' else 'csr_working_set_bytes'
            xs=[r[bytekey]/1024**2 for r in rs]
            ys=[r['median_gflops'] for r in rs]
            ax.plot(xs,ys,'o-',color=COLORS[alg],label=alg.upper(),ms=4)
            for r,x,y in zip(rs,xs,ys):
                if r['m'] in [32,64,256,1024,2048]:ax.annotate(str(r['m']),(x,y),xytext=(4,4),textcoords='offset points',fontsize=8,color=COLORS[alg])
        for x,name in [(.046875,'48 KiB'),(1.25,'1.25 MiB'),(24,'24 MiB')]:
            ax.axvline(x,color='#777777',lw=.8,ls=':');ax.text(x,.02,name,transform=ax.get_xaxis_transform(),rotation=90,va='bottom',ha='right',fontsize=8)
        ax.set(xscale='log',yscale='log',title=f'{threads} guest worker'+('s' if threads>1 else ''),xlabel='Useful logical working set (MiB)',ylabel='Algorithm GFLOP/s')
        ax.legend(frameon=False)
    fig.suptitle('Size sweep at 1% requested density; labels are N, cache references are approximate',fontsize=12)
    fig.supxlabel('N=16 CSR has nnz=0 and is excluded from FLOP/s plots; its timing remains in the CSV.',fontsize=9)
    save(fig,'working_set')
    fig,axes=plt.subplots(1,2,figsize=(14,4.6),constrained_layout=True)
    for ax,alg in zip(axes,['dense','csr']):
        controls=sorted([r for r in rows if 'layout' in r['families'].split(';') and r['algorithm']==alg and r['layout']=='row'],key=lambda r:(r['m'],r['density'],r['threads']))
        values=[];labels=[]
        for r in controls:
            other=standard(rows,(r['m'],r['k'],r['n']),r['density'],alg,threads=r['threads'],layout='column')
            values.append(other['median_seconds']/r['median_seconds'])
            shape=(r['m'],r['k'],r['n'])
            shape_tick=label(shape) if len(set(shape))==1 else f'{shape[0]}×{shape[1]}\n×{shape[2]}'
            labels.append(f"{shape_tick}\n{r['density']:.0%}, T={r['threads']}")
        ax.bar(range(len(values)),values,color=COLORS[alg],width=.7)
        ax.axhline(1,color='black',lw=.9)
        ax.set(title=alg.upper(),ylabel='Column time / row time',xticks=range(len(values)),xticklabels=labels)
        ax.tick_params(axis='x',labelsize=7)
    fig.suptitle('Layout changes B and C together; ratios of five-run medians (below 1 favors column)',fontsize=12)
    save(fig,'layout')
    fig,axes=plt.subplots(2,2,figsize=(11,7),constrained_layout=True)
    for col,shape in enumerate(SHAPES[1:]):
        tiles=[16,64,128];blocks=[8,32,128]
        values=[[standard(rows,shape,.1,'dense',tile=t,kblock=k)['median_seconds']*1000 for t in tiles] for k in blocks]
        image=axes[0,col].imshow(values,origin='lower',cmap='YlGnBu',aspect='auto')
        for iy,line in enumerate(values):
            for ix,v in enumerate(line):axes[0,col].text(ix,iy,f'{v:.1f}',ha='center',va='center',fontsize=10,color='white' if v>min(map(min,values))+.6*(max(map(max,values))-min(map(min,values))) else 'black')
        axes[0,col].set(title='Dense '+label(shape),xticks=range(3),xticklabels=tiles,yticks=range(3),yticklabels=blocks,xlabel='Output tile width',ylabel='K block')
        axes[0,col].grid(False);fig.colorbar(image,ax=axes[0,col],label='Median ms')
        widths=[t for t in [8,32,64,128,256] if t<=shape[2]]
        rs=[standard(rows,shape,.1,'csr',tile=t) for t in widths]
        error(axes[1,col],widths,rs,COLORS['csr'],'CSR')
        axes[1,col].set(title='CSR '+label(shape),xlabel='Output tile width',ylabel='Time per multiply (ms)',xticks=widths)
    fig.suptitle('Tile tuning: 10% density, row-major AVX2, one worker; medians (CSR bars: min–max)',fontsize=12)
    save(fig,'tiling')
    fig,axes=plt.subplots(1,2,figsize=(12,4.7),constrained_layout=True)
    for ax,shape in zip(axes,SHAPES[1:]):
        combos=[(d,t) for d in [.01,.1] for t in [1,14]]
        for offset,structure,color in [(-.18,'banded','#087e8b'),(.18,'imbalanced','#e59b43')]:
            vals=[]
            for d,t in combos:
                base=standard(rows,shape,d,'csr',threads=t)
                other=standard(rows,shape,d,'csr',threads=t,structure=structure)
                vals.append(other['median_seconds']/base['median_seconds'])
            ax.bar([i+offset for i in range(4)],vals,width=.34,label=structure,color=color)
        ax.axhline(1,color='black',lw=.9)
        ax.set(title=label(shape),ylabel='CSR time / uniform CSR time',xticks=range(4),xticklabels=[f'{d:.0%}, T={t}' for d,t in combos])
        ax.legend(frameon=False)
    fig.suptitle('Sparsity structure: ratios of medians; actual nnz differs slightly and is retained in the data',fontsize=12)
    save(fig,'structure')
    fig,axes=plt.subplots(1,2,figsize=(13,4.8),constrained_layout=True)
    choices=[((64,64,64),.5),((64,64,64),.75),((256,256,256),.75),((768,768,768),.75),(SHAPES[-1],.5),(SHAPES[-1],.75)]
    kernel=[];conversion=[];labels=[]
    for shape,density in choices:
        d=standard(rows,shape,density,'dense');s=standard(rows,shape,density,'csr')
        kernel.append(s['median_seconds']/d['median_seconds']);conversion.append(s['median_conversion_seconds']/d['median_seconds'])
        labels.append(f'{label(shape)}\n{density:.0%}' if len(set(shape))==1 else f'{shape[0]}×{shape[1]}\n×{shape[2]} · {density:.0%}')
    axes[0].bar(range(6),kernel,color=COLORS['csr'],label='Warm CSR multiply')
    axes[0].bar(range(6),conversion,bottom=kernel,color='#e59b43',label='Conversion')
    axes[0].axhline(1,color='black',lw=.9,label='Warm dense multiply')
    axes[0].set(title='Modeled one-use cost / dense',xticks=range(6),xticklabels=labels,ylabel='Normalized time');axes[0].tick_params(axis='x',labelsize=8);axes[0].legend(frameon=False,fontsize=8)
    for shape,density,color in [((64,64,64),.75,'#7c4d9e'),(SHAPES[-1],.5,'#087e8b'),(SHAPES[-1],.75,'#e59b43')]:
        d=standard(rows,shape,density,'dense');s=standard(rows,shape,density,'csr');rs=[1,2,3,4,5,8,10,16,32]
        values=[(s['median_conversion_seconds']+r*s['median_seconds'])/(r*d['median_seconds']) for r in rs]
        axes[1].plot(rs,values,'o-',color=color,label=f'{label(shape)}, {density:.0%}',ms=4)
    axes[1].axhline(1,color='black',lw=.9);axes[1].set(xscale='log',xlabel='Reuse count R',ylabel='(Conversion + R × CSR) / (R × dense)',title='Modeled amortization, not cold end-to-end timing');axes[1].legend(frameon=False,fontsize=8)
    save(fig,'conversion_amortization')
    fig,axes=plt.subplots(1,2,figsize=(13,5),constrained_layout=True)
    for ax,threads in zip(axes,[1,14]):
        ref=next(r for r in tables['reference'] if r['threads']==threads)
        xs=[10**(-2+5*i/200) for i in range(201)]
        ax.plot(xs,[min(ref['useful_bandwidth_gb_s']*x,ref['empirical_nonfma_gflops']) for x in xs],ls='--',color='#333333',label='Useful-byte + empirical compute model')
        if threads==1:ax.axhline(150.4,color='#e59b43',ls=':',label='Optimistic P-core FMA estimate')
        for alg in ['dense','csr']:
            rs=sorted([r for r in tables['roofline'] if r['threads']==threads and r['algorithm']==alg and r['model_flops_per_useful_byte']>0],key=lambda r:r['m'])
            ax.plot([r['model_flops_per_useful_byte'] for r in rs],[r['achieved_gflops'] for r in rs],color=COLORS[alg],alpha=.5,lw=1)
            for r in rs:
                large=r['useful_working_bytes']>24*1024**2
                ax.scatter(r['model_flops_per_useful_byte'],r['achieved_gflops'],s=45 if large else 25,
                           facecolor=COLORS[alg] if large else 'white',edgecolor=COLORS[alg],marker='o' if alg=='dense' else 's',zorder=4)
                if r['m']==2048:ax.annotate(f'{alg.upper()} N=2048',(r['model_flops_per_useful_byte'],r['achieved_gflops']),xytext=(-5,-16),textcoords='offset points',ha='right',fontsize=8,color=COLORS[alg])
            ax.plot([],[],color=COLORS[alg],marker='o' if alg=='dense' else 's',label=alg.upper())
        ax.set(xscale='log',yscale='log',xlabel='Modeled FLOPs / useful byte',ylabel='Achieved algorithm GFLOP/s',title=f'{threads} guest worker'+('s' if threads>1 else ''))
        ax.legend(frameon=False,fontsize=8,loc='lower right' if threads==1 else 'upper left')
    fig.suptitle('Roofline interpretation: size sweep at 1% target density; filled points exceed 24 MiB',fontsize=12)
    fig.supxlabel('Cached points: the useful-byte memory model is not a strict DRAM bound. Empty-A CSR omitted.',fontsize=9)
    save(fig,'roofline')

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--archive',type=Path,default=P/'data/raw'/DEFAULT)
    parser.add_argument('--allow-new-session',action='store_true',help='Analyze an additional collection without replacing any preserved original archive hash')
    args=parser.parse_args()
    archive=args.archive.resolve()
    archive_hash=hashlib.sha256(archive.read_bytes()).hexdigest()
    known=json.loads((P/'data/raw/archive_sha256.json').read_text())
    if archive.name in known and known[archive.name]!=archive_hash:raise RuntimeError('Archive SHA-256 differs from the preserved original')
    if archive.name not in known and not args.allow_new_session:raise RuntimeError('Unknown archive: use --allow-new-session for a separately collected new study')
    with tempfile.TemporaryDirectory(prefix='a2-validated-') as temporary:
        root=Path(temporary)
        with zipfile.ZipFile(archive) as z:
            if len(z.namelist())!=len(set(z.namelist())):raise RuntimeError('Duplicate archive entries')
            for info in z.infolist():
                if not (root/info.filename).resolve().is_relative_to(root) or (info.external_attr>>16)&0o170000==0o120000:raise RuntimeError('Unsafe archive member')
            z.extractall(root)
        folders=list(root.iterdir())
        if len(folders)!=1 or not folders[0].is_dir():raise RuntimeError('Expected one raw-session folder')
        validation,rows,trials,probes=validate(folders[0],write=False)
        if validation['stage']!='main':raise RuntimeError('This analysis requires main results, not a smoke test')
        session=json.loads((folders[0]/'session.json').read_text())
        power_before=(folders[0]/'windows_power_before.txt').read_text();power_after=(folders[0]/'windows_power_after.txt').read_text()
        if 'Performance' not in power_before or 'Performance' not in power_after:raise RuntimeError('Unexpected recorded power policy')
    out=P/'data/processed'/archive.stem;out.mkdir(parents=True,exist_ok=True)
    tables=derive(rows,probes)
    for name,records in dict(summary=rows,trials=trials,probes=probes,**tables).items():
        write_csv(out/(name+'.csv'),records)
    (out/'validation.json').write_text(json.dumps(dict(validation,archive_sha256=archive_hash),indent=2)+'\n')
    (out/'findings.json').write_text(json.dumps(dict(crossovers=tables['crossovers'],reference=tables['reference'],
        zero_nnz_size_conditions=[r for r in tables['roofline'] if r['nnz']==0 and r['algorithm']=='csr'],
        session=session,figure_files=[name+'.png' for name in ['density_break_even','simd_threading','working_set','layout','tiling','structure','conversion_amortization','roofline']]),indent=2)+'\n')
    make_plots(rows,tables,P/'plots')
    import matplotlib
    (out/'analysis_provenance.json').write_text(json.dumps(dict(python=sys.version,matplotlib=matplotlib.__version__,
        code_sha256={str(p.relative_to(P)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [Path(__file__),P/'scripts/validate_main_a2.py',P/'scripts/design_a2.py']},
        source_archive_sha256=archive_hash,derived_files_policy='May be regenerated/overwritten; original ZIP bytes are never rewritten.'),indent=2)+'\n')
    print(f"PASS: {validation['matrix_trials']} matrix trials + {validation['probe_trials']} probe trials; original bytes and source hashes verified.")
    print('Derived tables:',out);print('Figures:',P/'plots')

if __name__=='__main__':main()
