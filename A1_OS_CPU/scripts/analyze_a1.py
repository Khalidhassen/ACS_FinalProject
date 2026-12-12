"""Reproduce A1 validation, trial tables, medians, and plots from untouched session ZIPs."""
from pathlib import Path
import csv,hashlib,itertools,json,math,re,statistics,zipfile
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
P=Path(__file__).resolve().parents[1];raw=P/'data/raw';out=P/'data/processed';plots=P/'plots'
out.mkdir(parents=True,exist_ok=True);plots.mkdir(exist_ok=True)
archives=sorted(raw.glob('a1-study-*.zip'))
if len(archives)!=1:raise ValueError('Select exactly one original study; do not pool later sessions.')
rows=[];seen=set();sums={};errors=[]
with zipfile.ZipFile(archives[0]) as z:
 assert z.testzip() is None
 prefix=z.namelist()[0].split('/')[0]+'/'
 def read(n):return json.loads(z.read(prefix+n))
 session=read('session.json');total=read('calibration_settings.json')['total_iterations'];hashes=read('hashes.json')
 for path in ['src/a1_bench.cpp','scripts/collect_a1.py','scripts/a1_trial_exec.py']:
  assert hashlib.sha256(z.read(prefix+'source_snapshot/'+path)).hexdigest()==hashes[path],path
  assert hashlib.sha256((P/path).read_bytes()).hexdigest()==hashes[path],'Packaged source changed: '+path
 for name in ['windows_power_before.txt','windows_power_after.txt']:
  assert b'(Performance)' in z.read(prefix+name),name
 for name in z.namelist():
  match=re.fullmatch(r'r(\d+)_t(\d+)_a(\d+)_q(max|\d+)\.json',name[len(prefix):])
  if not match:continue
  d=read(name[len(prefix):]);b=d['benchmark'];r,t,w=map(int,match.groups()[:3]);q=None if match[4]=='max' else int(match[4]);key=(r,t,w,q)
  assert key not in seen;seen.add(key)
  assert d['threads_requested']==b['threads']==t
  assert d['affinity_width_requested']==w and d['quota_percent_requested']==q
  assert d['actual_affinity']==session['available_guest_cpus'][:w]
  assert d['cpu_max']==('max 100000' if q is None else f'{q*1000} 100000')
  assert all(a['cpu_max'].startswith('max ') for a in d['ancestor_cpu_limits'][1:])
  assert b['correctness']=='PASS' and b['total_iterations']==d['total_iterations_requested']==total
  assert all(cpu in d['actual_affinity'] for pair in b['worker_cpu_endpoints'] for cpu in pair)
  assert math.isclose(b['iterations_per_second'],total/b['wall_seconds'],rel_tol=1e-9)
  assert math.isclose(b['cpu_seconds_per_wall_second'],b['process_cpu_seconds']/b['wall_seconds'],rel_tol=1e-9)
  assert b['wall_seconds']>0 and b['process_cpu_seconds']>0
  assert all(v>=0 for v in d['cpu_stat_delta'].values())
  sums.setdefault(t,set()).add(b['checksum']);s=d['cpu_stat_delta'];periods=s['nr_periods']
  rows.append({'trial':d['trial'],'repeat':r,'threads':t,'affinity_width':w,'quota_percent':'unlimited' if q is None else q,'total_iterations':total,'wall_seconds':b['wall_seconds'],'process_cpu_seconds':b['process_cpu_seconds'],'Giterations_s':b['iterations_per_second']/1e9,'cpu_time_per_wall_time':b['cpu_seconds_per_wall_second'],'nr_periods':periods,'nr_throttled':s['nr_throttled'],'fraction_periods_throttled':s['nr_throttled']/periods if periods else None,'throttled_usec':s['throttled_usec'],'voluntary_switches':b['voluntary_context_switches'],'involuntary_switches':b['involuntary_context_switches'],'checksum':b['checksum'],'correctness':b['correctness']})
expected_cases=list(itertools.product([4],[1,2,4],[None,50,100,200]))+list(itertools.product([1],[1,4],[None,100,200]))
assert seen=={(r,t,w,q) for r in range(1,6) for t,w,q in expected_cases}
assert all(len(x)==1 for x in sums.values())

def write(name,data):
 with (out/name).open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(data[0]));w.writeheader();w.writerows(data)
write('trials.csv',rows)
metrics=['wall_seconds','Giterations_s','cpu_time_per_wall_time','nr_throttled','throttled_usec','voluntary_switches','involuntary_switches']
summary=[]
for t,w,q in expected_cases:
 label='unlimited' if q is None else q;rs=[r for r in rows if (r['threads'],r['affinity_width'],r['quota_percent'])==(t,w,label)]
 s={'threads':t,'affinity_width':w,'quota_percent':label,'repeats':len(rs)}
 for metric in metrics:
  vals=[r[metric] for r in rs]
  for suffix,value in [('median',statistics.median(vals)),('min',min(vals)),('max',max(vals))]:s[metric+'_'+suffix]=value
 summary.append(s)
write('summary.csv',summary)
plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'figure.dpi':140})
colors=['#1768AC','#D45C27','#238773','#8864AF'];quotas=['unlimited',50,100,200]
def subset(t,w,q):return [r for r in rows if (r['threads'],r['affinity_width'],r['quota_percent'])==(t,w,q)]
def point(ax,x,rs,metric,color):
 vals=[r[metric] for r in rs];y=statistics.median(vals);ax.errorbar(x,y,yerr=[[y-min(vals)],[max(vals)-y]],fmt='o',capsize=3,color=color);return y
def save(fig,name,caption):
 fig.text(.5,.01,caption,ha='center',fontsize=8);fig.tight_layout(rect=(0,.05,1,1))
 for ext in ['png','svg']:fig.savefig(plots/(name+'.'+ext))
 plt.close(fig)
fig,axs=plt.subplots(1,2,figsize=(11,4.7))
for q,c in zip(quotas,colors):
 for ax,metric in zip(axs,['Giterations_s','wall_seconds']):
  yy=[point(ax,w,subset(4,w,q),metric,c) for w in [1,2,4]];ax.plot([1,2,4],yy,color=c,label='No quota' if q=='unlimited' else f'{q}%')
for ax in axs:ax.set_xticks([1,2,4]);ax.set_xlabel('Allowed guest CPUs');ax.grid(alpha=.2)
axs[0].set_ylabel('Throughput (billion iterations/s)');axs[1].set_ylabel('Elapsed time (s)');axs[0].set_title('Affinity × aggregate CPU quota');axs[1].set_title('Same fixed work in every trial');axs[0].legend(title='Quota, one CPU = 100%')
save(fig,'affinity_quota','Four workers; five repeats per condition. Medians with observed minimum–maximum bars, not confidence intervals.')
fig,axs=plt.subplots(1,2,figsize=(11,4.7))
for q,c in zip(quotas,colors):
 for ax,metric in zip(axs,['cpu_time_per_wall_time','nr_throttled']):
  yy=[point(ax,w,subset(4,w,q),metric,c) for w in [1,2,4]];ax.plot([1,2,4],yy,color=c,label='No quota' if q=='unlimited' else f'{q}%')
for ax in axs:ax.set_xticks([1,2,4]);ax.set_xlabel('Allowed guest CPUs');ax.grid(alpha=.2)
axs[0].set_ylabel('Process CPU seconds / elapsed second');axs[1].set_ylabel('Periods with throttling (count)');axs[0].set_title('Effective CPU-time consumption');axs[1].set_title('Observed quota enforcement');axs[0].legend()
save(fig,'accounting','CPU timer covers work release through joins. cpu.stat brackets the entire benchmark subprocess; its window is wider.')
fig,ax=plt.subplots(figsize=(7.8,4.7))
for q,c in zip(['unlimited',100,200],colors):
 yy=[point(ax,w,subset(1,w,q),'Giterations_s',c) for w in [1,4]];ax.plot([1,4],yy,label='No quota' if q=='unlimited' else f'{q}%',color=c)
ax.set_xticks([1,4]);ax.set_xlabel('Allowed guest CPUs');ax.set_ylabel('Throughput (billion iterations/s)');ax.set_title('Negative control: one worker cannot use four CPUs concurrently');ax.grid(alpha=.2);ax.legend()
save(fig,'negative_control','One worker; same total work; five repeats per condition. Wider permission is not additional application parallelism.')
validation={'status':'PASS','main_trials':len(rows),'conditions':len(expected_cases),'repeats':5,'fixed_iterations':total,'source_hashes_verified':3,'notes':['Trials are from one WSL session; no physical-core/SMT placement guarantee.','Benchmark and cgroup accounting windows differ.','No hardware cycles or CPU frequency inferred from CPU-time ratios.','Small end-period quota overshoots are retained, not flagged as quota failure.']}
(out/'validation.json').write_text(json.dumps(validation,indent=2)+'\n')
print('PASS: 90 trials, 18 conditions, five repeats, three source hashes. Wrote CSV tables and three PNG/SVG figure pairs.')
