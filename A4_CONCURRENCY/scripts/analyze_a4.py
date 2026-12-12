"""Validate preserved laptop archives and regenerate A4 tables and figures.

Run from any directory: python3 scripts/analyze_a4.py
Only data/processed and plots are written. Original raw bytes are never edited.
"""
import argparse
import csv
import hashlib
import json
import math
import statistics as st
import subprocess
import sys
import tempfile
import zipfile
from collections import defaultdict
from pathlib import Path

from validate_main_a4 import validate

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = 'a4-main-20261211-204108-972541.zip'
THREADS = [1, 2, 4, 8, 16]
SIZES = [10000, 100000, 1000000]
WORK = ['lookup', 'insert', 'update', 'mixed']
COLORS = {'coarse': '#ba493b', 'striped': '#197b8b',
          'packed': '#ba493b', 'padded': '#197b8b', 'shared': '#7657a4'}


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stats(values):
    v = list(values)
    require(bool(v) and all(math.isfinite(x) for x in v), 'Missing/nonfinite data')
    return dict(median=st.median(v), minimum=min(v), maximum=max(v))


def write_csv(path, rows):
    require(bool(rows), 'Empty derived table')
    with path.open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
        w.writeheader()
        w.writerows(rows)


def unpack(archive, root):
    with zipfile.ZipFile(archive) as z:
        require(len(z.namelist()) == len(set(z.namelist())), 'Duplicate ZIP members')
        require(sum(i.file_size for i in z.infolist()) < 500_000_000, 'Unexpected archive size')
        for i in z.infolist():
            require((root / i.filename).resolve().is_relative_to(root), 'Unsafe ZIP path')
            require((i.external_attr >> 16) & 0o170000 != 0o120000, 'ZIP symlink')
        z.extractall(root)
    sessions = list(root.glob('*/COMPLETE.json'))
    require(len(sessions) == 1, 'Expected one completed session')
    return sessions[0].parent


def audit_extra(raw):
    detectors = []
    for prefix, test in [('', 'selftest.json'), ('ext_', 'main_selftest.json')]:
        d = json.loads((raw / test).read_text())
        race = d['race_detector']
        # These are checks of this recorded session, not assumptions about future runs.
        require(race['status'] == 'PASS_HELGRIND' and race['helgrind_exit_code'] == 0,
                'Expected recorded Helgrind pass')
        log = (raw / (prefix + 'helgrind_stderr.txt')).read_text()
        require('ERROR SUMMARY: 0 errors from 0 contexts' in log, 'Helgrind summary mismatch')
        stdout = json.loads((raw / (prefix + 'helgrind_stdout.txt')).read_text())
        require(stdout == d['native'], 'Helgrind test scope differs from native tests')
        require(race['tsan_exit_code'] == 66 and
                'ThreadSanitizer: unexpected memory mapping' in
                (raw / (prefix + 'tsan_stderr.txt')).read_text(), 'TSan limitation changed')
        detectors.append(dict(suite=test, helgrind='PASS; default suppressions retained',
                              tsan='UNAVAILABLE: runtime initialization, exit 66'))
    for n in ['windows_power_before.txt', 'windows_power_after.txt']:
        require('(Performance)' in (raw / n).read_text(), 'Power plan evidence mismatch')
    session = json.loads((raw / 'session.json').read_text())
    require(session['coordinator_revision'] == 'v3_posix_semaphore_coordinator', 'Coordinator changed')
    probe = json.loads((raw / 'pmu_probe.json').read_text())
    require(json.loads(probe['stdout'])['status'] == 'UNAVAILABLE', 'PMU status changed')
    return dict(race_logs_checked=detectors, pmu='UNAVAILABLE; probe only, not measured zeros',
                coordinator=session['coordinator_revision'], power='Performance before and after')


def derive(rows):
    tables = [r for r in rows if r['kind'] == 'table']
    index = {(r['n'], r['threads'], r['strategy'], r['workload'], r['distribution'], r['repeat']): r
             for r in tables}
    scaling, advantage, context, success = [], [], [], []
    for r in tables:
        n, t, s, w, d, repeat = (r[k] for k in ['n', 'threads', 'strategy', 'workload', 'distribution', 'repeat'])
        base = index[n, 1, s, w, d, repeat]
        scaling.append(dict(n=n, threads=t, strategy=s, workload=w, distribution=d,
                            repeat=repeat, speedup=r['mops_s'] / base['mops_s']))
        if s == 'striped':
            other = index[n, t, 'coarse', w, d, repeat]
            advantage.append(dict(n=n, threads=t, workload=w, distribution=d, repeat=repeat,
                                  striped_over_coarse=r['mops_s'] / other['mops_s']))
        batch = r['seconds'] / r['amount']
        context.append(dict(n=n, threads=t, strategy=s, workload=w, distribution=d, repeat=repeat,
                            mean_batch_us=batch * 1e6, separate_empty_gate_us=r['gate_only_seconds'] * 1e6,
                            empty_gate_to_mean_batch_reference=r['gate_only_seconds'] / batch,
                            cpu_to_wall_diagnostic_only=r['cpu_to_wall_ratio']))
        success.append(dict(n=n, threads=t, strategy=s, workload=w, distribution=d, repeat=repeat,
                            find_hit_fraction=r['find_successes'] / r['find_attempts'] if r['find_attempts'] else '',
                            insert_success_fraction=r['insert_successes'] / r['insert_attempts'] if r['insert_attempts'] else '',
                            erase_success_fraction=r['erase_successes'] / r['erase_attempts'] if r['erase_attempts'] else '',
                            final_size=r['final_size'], successful_insert_mops_s=r['successful_insert_mops_s'],
                            successful_erase_mops_s=r['successful_erase_mops_s']))
    counters = [r for r in rows if r['kind'] == 'counter']
    ci = {(r['layout'], r['threads'], r['repeat']): r for r in counters}
    counter_scaling, ratios = [], []
    for r in counters:
        t, repeat, layout = r['threads'], r['repeat'], r['layout']
        counter_scaling.append(dict(threads=t, repeat=repeat, layout=layout,
                                   speedup=r['mops_s'] / ci[layout, 1, repeat]['mops_s']))
        if layout == 'padded':
            ratios.append(dict(threads=t, repeat=repeat,
                               padded_over_packed=r['mops_s'] / ci['packed', t, repeat]['mops_s'],
                               padded_over_shared=r['mops_s'] / ci['shared', t, repeat]['mops_s']))
    amdahl = []
    for n in SIZES:
        for w in WORK:
            subset = [r['speedup'] for r in scaling if r['n'] == n and r['workload'] == w
                      and r['distribution'] == 'uniform' and r['strategy'] == 'striped' and r['threads'] == 16]
            endpoint = st.median(subset)
            f = (16 / endpoint - 1) / 15
            for t in THREADS:
                amdahl.append(dict(n=n, workload=w, threads=t, endpoint_speedup=endpoint,
                                   effective_endpoint_serial_fraction=f,
                                   model_compatible=0 <= f <= 1,
                                   reference_speedup=1 / (f + (1-f) / t) if 0 <= f <= 1 else '',
                                   interpretation='Endpoint-matched reference, not a measured serial fraction'))
    return dict(scaling=scaling, strategy_advantage=advantage, coordination_context=context,
                success_rates=success, counter_scaling=counter_scaling, counter_ratios=ratios,
                amdahl_reference=amdahl)


def figures(rows, derived, destination):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.size': 9, 'axes.titlesize': 10, 'axes.spines.top': False,
                         'axes.spines.right': False, 'savefig.dpi': 155})

    def select(data, **keys):
        return [r for r in data if all(r.get(k) == v for k, v in keys.items())]

    def series(ax, data, field, label, color, scale=1, style='-'):
        values = []
        for t in THREADS:
            v = [r[field] * scale for r in data if r['threads'] == t]
            values.append(stats(v))
        y = [v['median'] for v in values]
        ax.plot(THREADS, y, marker='o', ms=3, color=color, label=label, ls=style)
        ax.fill_between(THREADS, [v['minimum'] for v in values], [v['maximum'] for v in values],
                        color=color, alpha=.12)
        ax.set_xticks(THREADS)
        ax.grid(alpha=.20)

    def save(fig, name, title, note):
        fig.suptitle(title, fontsize=14, y=.995)
        fig.text(.02, .008, note, fontsize=8)
        fig.tight_layout(rect=(0, .035, 1, .97))
        fig.savefig(destination / (name + '.png'))
        plt.close(fig)

    fig, axs = plt.subplots(4, 3, figsize=(13, 12), squeeze=False)
    for i, w in enumerate(WORK):
        for j, n in enumerate(SIZES):
            ax = axs[i, j]
            for s in ['coarse', 'striped']:
                series(ax, select(rows, kind='table', n=n, workload=w, distribution='uniform', strategy=s),
                       'mops_s', s, COLORS[s])
            ax.set_title(f'{w} | N={n:,}')
            ax.set_ylabel('Million attempts/s')
            if i == 3: ax.set_xlabel('Pinned guest workers')
            if i == j == 0: ax.legend()
    save(fig, 'table_throughput', 'Uniform table throughput: global mutex versus 64 stripes',
         'Centers: median of five trials. Bands: observed min–max, not confidence intervals. N denotes key universe / attempts per round.')

    fig, axs = plt.subplots(2, 3, figsize=(13, 7.5), squeeze=False)
    workcolors = dict(zip(WORK, ['#197b8b', '#ba493b', '#7657a4', '#b78a1c']))
    for i, s in enumerate(['coarse', 'striped']):
        for j, n in enumerate(SIZES):
            ax = axs[i, j]
            for w in WORK:
                series(ax, select(derived['scaling'], n=n, strategy=s, workload=w, distribution='uniform'),
                       'speedup', w, workcolors[w])
            ax.axhline(1, color='black', lw=.7, ls=':')
            ax.set_title(f'{s} | N={n:,}')
            ax.set_ylabel('Speedup over own 1-worker trial')
            if i == 1: ax.set_xlabel('Pinned guest workers')
            if i == j == 0: ax.legend(fontsize=8)
    save(fig, 'table_scaling', 'Parallel speedup within each implementation',
         'Ratios pair the same repeat/seed; median and min–max of five ratios. This differs from the striped/coarse strategy ratio.')

    fig, axs = plt.subplots(2, 4, figsize=(14, 7), squeeze=False)
    for i, q in enumerate(['p95_ns', 'p99_ns']):
        for j, w in enumerate(WORK):
            ax = axs[i, j]
            for s in ['coarse', 'striped']:
                data = select(rows, kind='table', n=100000, workload=w, distribution='uniform', strategy=s)
                series(ax, data, q, s, COLORS[s], scale=.001)
            baseline = [r['baseline_' + q] * .001 for r in select(rows, kind='table', n=100000, workload=w, distribution='uniform')]
            ax.axhspan(min(baseline), max(baseline), color='gray', alpha=.12, label='baseline range')
            ax.set_yscale('log'); ax.set_title(f'{w}: {q[:3]} | N=100,000')
            ax.set_ylabel('Instrumented latency (µs)')
            if i == 1: ax.set_xlabel('Guest workers')
            if i == j == 0: ax.legend(fontsize=7)
    save(fig, 'table_tails', 'Sampled operation latency in a separate fresh-table pass',
         'Median of trial quantiles; bands: min–max. Gray: observed timestamp/wrapper baseline quantile range. No overhead subtraction.')

    fig, axs = plt.subplots(1, 3, figsize=(13, 4.7))
    for ax, n in zip(axs, SIZES):
        for s in ['coarse', 'striped']:
            for d, style in [('uniform', '-'), ('hot', '--')]:
                series(ax, select(rows, kind='table', n=n, strategy=s, workload='mixed', distribution=d),
                       'mops_s', s + ': ' + d, COLORS[s], style=style)
        ax.set_title(f'Mixed 70/15/15 | N={n:,}'); ax.set_ylabel('Million attempts/s'); ax.set_xlabel('Guest workers')
    axs[0].legend(fontsize=7)
    save(fig, 'hot_keys', 'Hot keys change locality and contention together',
         'Hot: 90% accesses to 64 logical keys. Hit and successful-update rates can also change; this is not isolated lock contention.')

    fig, axs = plt.subplots(1, 3, figsize=(13, 4.7))
    for layout in ['packed', 'padded', 'shared']:
        series(axs[0], select(rows, kind='counter', layout=layout), 'mops_s', layout, COLORS[layout])
        series(axs[1], select(derived['counter_scaling'], layout=layout), 'speedup', layout, COLORS[layout])
    series(axs[2], derived['counter_ratios'], 'padded_over_packed', 'padded / packed', COLORS['padded'])
    axs[0].set_ylabel('Million atomic increments/s'); axs[1].set_ylabel('Speedup over own 1 worker'); axs[2].set_ylabel('Paired throughput ratio')
    for ax, title in zip(axs, ['Aggregate throughput', 'Within-layout scaling', 'Padding advantage']):
        ax.set_title(title); ax.set_xlabel('Guest workers'); ax.legend(fontsize=8)
    save(fig, 'false_sharing', 'Independent packed/padded atomics and shared-address control',
         '64-byte alignment/spacing checked. Packed counters occupy 1 line through 8 workers, 2 lines at 16. No HITM/coherence counts available.')

    fig, axs = plt.subplots(1, 2, figsize=(12, 4.8))
    for ax, field in zip(axs, ['voluntary_cs_per_million_ops', 'involuntary_cs_per_million_ops']):
        for s in ['coarse', 'striped']:
            for w, style in [('lookup', '-'), ('mixed', '--')]:
                series(ax, select(rows, kind='table', n=100000, strategy=s, workload=w, distribution='uniform'),
                       field, s + ': ' + w, COLORS[s], style=style)
        ax.set_yscale('symlog', linthresh=1); ax.set_ylim(bottom=0)
        ax.set_ylabel('Switches / million attempts'); ax.set_xlabel('Guest workers')
        ax.set_title(field.split('_')[0].capitalize() + ' context switches | N=100,000'); ax.legend(fontsize=8)
    save(fig, 'os_context', 'Operating-system context-switch evidence',
         'getrusage deltas include release/completion coordination. These are not mutex-wait counts, cache misses, cycles or physical utilization.')

    fig, axs = plt.subplots(1, 2, figsize=(12, 5))
    for t, color in zip([1, 4, 16], ['#197b8b', '#b78a1c', '#7657a4']):
        data = select(derived['coordination_context'], strategy='striped', workload='lookup', distribution='uniform', threads=t)
        ratios = [stats(r['empty_gate_to_mean_batch_reference'] for r in data if r['n'] == n) for n in SIZES]
        axs[0].plot(SIZES, [v['median'] for v in ratios], 'o-', color=color, label=f'{t} workers')
        axs[0].fill_between(SIZES, [v['minimum'] for v in ratios], [v['maximum'] for v in ratios], color=color, alpha=.12)
        for field, style, label in [('mean_batch_us', '-', 'batch'), ('separate_empty_gate_us', ':', 'empty gate')]:
            axs[1].plot(SIZES, [st.median(r[field] for r in data if r['n'] == n) for n in SIZES],
                        marker='o', ls=style, color=color, label=f'{t}: {label}')
    for ax in axs:
        ax.set_xscale('log'); ax.set_xlabel('N (key universe)'); ax.grid(alpha=.2); ax.legend(fontsize=8)
    axs[0].set_ylabel('Separate empty-gate / mean batch time'); axs[1].set_ylabel('Microseconds (log scale)'); axs[1].set_yscale('log')
    axs[0].set_title('Reference ratio, not an additive overhead fraction'); axs[1].set_title('Striped uniform lookup: absolute times')
    save(fig, 'coordination_context', 'Small batches are sensitive to launch/completion coordination',
         'The empty-gate experiment runs separately. Ratios are contextual references; never subtract them or label them exact overhead percentages.')

    fig, axs = plt.subplots(2, 3, figsize=(13, 7.5), squeeze=False)
    for i, w in enumerate(['lookup', 'mixed']):
        for j, n in enumerate(SIZES):
            ax = axs[i, j]
            for s in ['coarse', 'striped']:
                series(ax, select(derived['scaling'], n=n, strategy=s, workload=w, distribution='uniform'),
                       'speedup', s + ': measured', COLORS[s])
            model = select(derived['amdahl_reference'], n=n, workload=w)
            if model[0]['model_compatible']:
                ax.plot(THREADS, [r['reference_speedup'] for r in model], ':', color='#333333', label='striped endpoint reference')
            ax.set_title(f'{w} | N={n:,} | effective f={model[0]["effective_endpoint_serial_fraction"]:.2f}')
            ax.set_ylabel('Paired speedup'); ax.set_xlabel('Guest workers'); ax.axhline(1, color='black', lw=.5)
            if i == j == 0: ax.legend(fontsize=7)
    save(fig, 'amdahl_context', 'Amdahl reference matched to the 16-worker striped endpoint',
         'S(p)=1/[f+(1−f)/p]. Effective f absorbs contention, coordination and guest placement; it is not a measured physical serial fraction.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, default=ROOT / 'data/raw' / DEFAULT)
    args = parser.parse_args()
    archive = args.archive.resolve()
    known = json.loads((ROOT / 'data/raw/archive_sha256.json').read_text())
    require(archive.name in known and sha(archive) == known[archive.name], 'Original main ZIP hash mismatch')
    # Pilot source differs; audit with its own original source snapshot, never current revision 3.
    pilot = subprocess.run([sys.executable, '-B', str(ROOT / 'scripts/validate_pilot_archive.py')],
                           capture_output=True, text=True, timeout=240)
    require(pilot.returncode == 0, 'Original pilot audit failed: ' + pilot.stderr)
    pilot_result = json.loads(pilot.stdout)
    require(pilot_result['status'] == 'PASS', 'Original pilot audit did not pass')
    with tempfile.TemporaryDirectory(prefix='a4-main-analysis-') as tmp:
        raw = unpack(archive, Path(tmp).resolve())
        result, rows, summaries = validate(raw, write=False)
        require(result['stage'] == 'main', 'Smoke runs cannot replace main results')
        result['supplemental_evidence'] = audit_extra(raw)
        result['main_archive_sha256'] = sha(archive)
        result['pilot_validation'] = pilot_result
        result['analysis_script_sha256'] = sha(Path(__file__))
        result['statistics'] = 'Median and observed min–max; five trials. Speedups/strategy ratios pair repeat/seed. No outlier removal.'
        result['cpu_accounting_limit'] = 'Short-batch process CPU/wall ratios retained only as diagnostics, not physical utilization.'
        derived = derive(rows)
        destination = ROOT / 'data/processed' / archive.stem
        destination.mkdir(parents=True, exist_ok=True)
        plots = ROOT / 'plots'; plots.mkdir(exist_ok=True)
        for name, data in dict(trials=rows, summary=summaries, **derived).items():
            write_csv(destination / (name + '.csv'), data)
        figures(rows, derived, plots)
        (destination / 'validation.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({k: result[k] for k in ['status', 'conditions', 'trials', 'raw_files_hashed']}, indent=2))
    print('Regenerated:', destination, 'and', plots)


if __name__ == '__main__':
    main()
