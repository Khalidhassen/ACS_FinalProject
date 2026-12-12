"""Separate Python oracle. No NumPy, plotting packages or sudo needed."""
import datetime
import hashlib
import itertools
import json
import math
import os
import subprocess
from pathlib import Path

P = Path(__file__).resolve().parents[1]
BINARY = P / 'bin/a2_bench'
MASK = (1 << 64) - 1

def random64(state):
    state = (state + 0x9e3779b97f4a7c15) & MASK
    z = ((state ^ (state >> 30)) * 0xbf58476d1ce4e5b9) & MASK
    z = ((z ^ (z >> 27)) * 0x94d049bb133111eb) & MASK
    return state, z ^ (z >> 31)

def nz(v):
    return (1 if v & 1 else -1) * (1 + ((v >> 1) % 16)) / 16

def environment(threads):
    cpus = sorted(os.sched_getaffinity(0))[:threads]
    if len(cpus) != threads:
        raise RuntimeError('Insufficient guest CPUs for requested correctness test')
    env = os.environ.copy()
    env.pop('GOMP_CPU_AFFINITY', None)
    env.update(OMP_NUM_THREADS=str(threads), OMP_DYNAMIC='FALSE',
               OMP_PROC_BIND='TRUE', OMP_PLACES=','.join('{%d}' % c for c in cpus),
               OMP_THREAD_LIMIT=str(threads), OMP_WAIT_POLICY='PASSIVE')
    return env, cpus

def verify(d, cpus):
    m, k, n = d['m'], d['k'], d['n']
    # Reconstruct every mathematical input independently from the seed. This
    # catches an all-zero or otherwise incorrect input generator passing itself.
    state, a, b = d['seed'], [], []
    width = min(k, math.floor(d['requested_density'] * k + 0.5))
    heavy = (m + 7) // 8
    fraction = heavy / m
    heavy_p = min(1, d['requested_density'] / fraction)
    light_p = max(0, (d['requested_density'] - fraction) / (1 - fraction)) if fraction < 1 else 0
    for i in range(m):
        for p in range(k):
            state, u = random64(state)
            state, value = random64(state)
            if d['structure'] == 'banded':
                present = (p - i*k//m + k) % k < width
            else:
                probability = d['requested_density'] if d['structure'] == 'uniform' else (heavy_p if i < heavy else light_p)
                present = (u >> 11) * 2**-53 < probability
            a.append(nz(value) if present else 0)
    for _ in range(k*n):
        state, value = random64(state)
        b.append(nz(value))
    assert a == d['a'], 'Input A differs from independent generator'
    b_at = lambda p, j: d['b'][p*n+j if d['layout']=='row' else j*k+p]
    c_at = lambda i, j: d['c'][i*n+j if d['layout']=='row' else j*m+i]
    assert all(b_at(p, j) == b[p*n+j] for p in range(k) for j in range(n))
    reconstructed = [0.0] * (m*k)
    row, col, val = d['csr_row'], d['csr_col'], d['csr_val']
    assert len(row) == m+1 and row[0] == 0 and row[-1] == len(col) == len(val) == d['nnz']
    for i in range(m):
        assert 0 <= row[i] <= row[i+1] <= len(col)
        columns = col[row[i]:row[i+1]]
        assert columns == sorted(set(columns))
        for q in range(row[i], row[i+1]):
            assert 0 <= col[q] < k and val[q] != 0
            reconstructed[i*k+col[q]] = val[q]
    assert reconstructed == a, 'CSR does not reconstruct A exactly'
    for i in range(m):
        for j in range(n):
            # Dyadic inputs make this independent double sum exact at test sizes.
            expected = sum(a[i*k+p]*b[p*n+j] for p in range(k))
            assert c_at(i, j) == expected, (i, j, c_at(i, j), expected)
    assert d['correctness'] == 'PASS' and d['max_abs_error'] == 0
    assert d['thread_affinities'] == [[c] for c in cpus]
    assert d['thread_cpus'] == cpus and d['actual_threads'] == len(cpus)
    assert d['algorithm_flops_per_multiply'] == 2*n*(m*k if d['algorithm']=='dense' else d['nnz'])
    assert math.isclose(d['seconds_per_multiply']*d['repetitions'], d['wall_seconds'])

def main():
    tests, rejected = [], []
    max_threads = min(4, len(os.sched_getaffinity(0)))
    cases = [(1,1,1,0,'uniform'), (3,5,7,1,'uniform'),
             (11,13,17,0.23,'uniform'), (17,19,9,0.1,'imbalanced'),
             (9,17,19,0.5,'banded'), (4,11,3,0.001,'uniform'), (9,19,23,1,'uniform')]
    for case, algorithm, mode, layout, threads, tile in itertools.product(
            cases, ['dense','csr'], ['scalar','simd'], ['row','column'], sorted({1,max_threads}), [5,16,64]):
        m,k,n,density,structure = case
        command = [str(BINARY), *map(str, [m,k,n,density]), algorithm, mode, str(threads),
                   layout, str(tile), '3', '3', '4320', structure, '1000000', '--dump']
        env, cpus = environment(threads)
        result = subprocess.run(command, env=env, text=True, capture_output=True, timeout=30)
        if result.returncode:
            raise RuntimeError(result.stderr)
        d = json.loads(result.stdout)
        verify(d, cpus)
        tests.append(dict(shape=[m,k,n], density=density, structure=structure,
                          algorithm=algorithm, mode=mode, layout=layout, threads=threads, tile=tile))
    base = ['3','5','7','0.5','csr','simd','1','row','5','3','1','4320','uniform','1000000']
    for pos, value in [(0,'0'), (1,'-1'), (2,'10junk'), (3,'nan'), (3,'1.01'),
                       (4,'unknown'), (5,'unknown'), (6,'0'), (7,'unknown'),
                       (8,'0'), (9,'0'), (10,'-1'), (11,'-1'), (12,'unknown'), (13,'0')]:
        args = base.copy()
        args[pos] = value
        result = subprocess.run([str(BINARY), *args], text=True, capture_output=True, timeout=10)
        assert result.returncode != 0, ('Invalid arguments accepted', args)
        rejected.append(dict(position=pos, value=value))
    record = dict(time=datetime.datetime.now().astimezone().isoformat(), correctness='PASS',
                  valid_cases=len(tests), invalid_cases=len(rejected), cases=tests,
                  binary_sha256=hashlib.sha256(BINARY.read_bytes()).hexdigest(),
                  rejected=rejected, note='AI-written Python tests, executed here; no performance conclusions from these tests.')
    destination = P/'bin/selftest.json'
    destination.write_text(json.dumps(record, indent=2)+'\n')
    print(f'PASS: {len(tests)} independent-reference tests and {len(rejected)} invalid-input checks.')
    print('Evidence:', destination)

if __name__ == '__main__':
    main()
