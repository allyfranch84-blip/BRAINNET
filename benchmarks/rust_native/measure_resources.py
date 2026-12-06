"""Process-isolated synthetic candidate benchmark; no BRAIN imports or deployment."""
import argparse
import collections
import json
import os
from pathlib import Path
import subprocess
import sys
import time


def worker(a):
    import numpy as np
    import psutil
    from adapter import candidates, compact_prepare, compact_search, dense
    rng = np.random.default_rng(a.seed)
    m = np.empty((a.nodes, a.dim), dtype=np.complex64)
    for start in range(0, a.nodes, 32):
        rows = m[start:start + 32]
        rows[:] = np.exp(1j * rng.uniform(-np.pi, np.pi, rows.shape).astype(np.float32))
    n = max(1, min(a.nodes, round(a.nodes * a.fraction)))
    order = np.arange(a.nodes) if a.layout == 'clustered' else rng.permutation(a.nodes)
    mask = np.zeros(a.nodes, dtype=bool)
    mask[order[:n]] = True
    qs = [m[i].copy() for i in order[:min(n, 4)]]
    proc = psutil.Process()
    def rss():
        return proc.memory_info().rss
    def peak():
        if os.name == 'nt':
            return getattr(proc.memory_info(), 'peak_wset', None)
        import resource
        v = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return int(v * (1 if sys.platform == 'darwin' else 1024))
    dense(m[:1], qs[0], mask[:1])
    if a.backend == 'native':
        import brainnet_native_experiment as native
        assert native.API_VERSION == 1
    before, peak_before = rss(), peak()
    sampled_peak = before
    build, query, total, cpu = [], [], [], []
    counts, route_times, outputs = collections.Counter(), collections.defaultdict(list), []
    prepared = None
    for i in range(a.samples):
        begin, cpu_begin = time.perf_counter_ns(), time.process_time_ns()
        changed = bool(i and a.refresh and i % a.refresh == 0)
        if changed and n < a.nodes:
            k = i // a.refresh - 1
            mask[order[k % a.nodes]] = False
            mask[order[(n + k) % a.nodes]] = True
        if a.backend == 'compact' and (prepared is None or changed):
            start = time.perf_counter_ns()
            prepared = compact_prepare(m, mask)
            build.append((time.perf_counter_ns() - start) / 1e6)
        start = time.perf_counter_ns()
        q = qs[i % len(qs)]
        if a.backend == 'dense':
            ids, scores = dense(m, q, mask); route = 'numpy'
        elif a.backend == 'compact':
            ids, scores = compact_search(prepared, q); route = 'numpy_compact'
        else:
            ids, scores, route = candidates(m, q, mask, mode='native')
            if route not in ('rust', 'numpy_uncertain'):
                raise RuntimeError('unexpected native receipt: ' + route)
        stop, cpu_stop = time.perf_counter_ns(), time.process_time_ns()
        query.append((stop - start) / 1e6)
        total.append((stop - begin) / 1e6)
        cpu.append((cpu_stop - cpu_begin) / 1e6)
        counts[route] += 1
        route_times[route].append(query[-1])
        outputs.append([ids.tolist(), scores.tolist()])
        sampled_peak = max(sampled_peak, rss())
    if a.backend == 'native' and not counts['rust']:
        raise RuntimeError('no real Rust receipts')
    def stats(v):
        return {'count': len(v), 'median_ms': float(np.median(v)), 'p95_ms': float(np.percentile(v, 95)), 'total_ms': float(sum(v))} if v else None
    return {'backend': a.backend, 'numpy': np.__version__, 'eligible_initial': n,
            'matrix_bytes': m.nbytes, 'snapshot_bytes_final': sum(x.nbytes for x in prepared) if prepared is not None else 0,
            'query': stats(query), 'build': stats(build), 'end_to_end': stats(total), 'cpu': stats(cpu),
            'rss_before_bytes': before, 'rss_end_bytes': rss(), 'rss_sampled_peak_bytes': sampled_peak,
            'process_peak_before_bytes': peak_before, 'process_peak_after_bytes': peak(),
            'receipts': dict(counts), 'query_by_receipt': {k: stats(v) for k, v in route_times.items()}, 'outputs': outputs}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--nodes', type=int, default=1000)
    p.add_argument('--dim', type=int, default=10000)
    p.add_argument('--samples', type=int, default=80)
    p.add_argument('--seed', type=int, default=42)
    p.add_argument('--include-native', action='store_true')
    p.add_argument('--backend', choices=('dense', 'compact', 'native'))
    p.add_argument('--fraction', type=float, default=.2)
    p.add_argument('--refresh', type=int, default=0)
    p.add_argument('--layout', choices=('clustered', 'dispersed'), default='dispersed')
    a = p.parse_args()
    if not (2 <= a.nodes <= 5000 and 1 <= a.dim <= 10000 and 1 <= a.samples <= 200 and 0 < a.fraction <= 1 and a.refresh >= 0):
        p.error('invalid bounds')
    if a.backend:
        print(json.dumps(worker(a), allow_nan=False)); return
    import numpy as np
    env = dict(os.environ, OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', MKL_NUM_THREADS='1', BLIS_NUM_THREADS='1')
    methods = ('dense', 'compact', 'native') if a.include_native else ('dense', 'compact')
    results = []
    for fraction in (.05, .2, .8):
        for refresh in (0, 8, 1):
            for layout in ('clustered', 'dispersed'):
                case = {'fraction': fraction, 'refresh': refresh, 'layout': layout, 'methods': {}}
                ref = None
                for backend in methods:
                    cmd = [sys.executable, str(Path(__file__).resolve()), '--backend', backend, '--fraction', str(fraction), '--refresh', str(refresh), '--layout', layout, '--nodes', str(a.nodes), '--dim', str(a.dim), '--samples', str(a.samples), '--seed', str(a.seed)]
                    data = json.loads(subprocess.check_output(cmd, env=env, text=True))
                    outputs = data.pop('outputs')
                    if ref is None:
                        ref = outputs
                    else:
                        assert len(ref) == len(outputs)
                        for expected, actual in zip(ref, outputs):
                            np.testing.assert_array_equal(expected[0], actual[0])
                            np.testing.assert_allclose(expected[1], actual[1], rtol=1e-5, atol=1e-6)
                    case['methods'][backend] = data
                results.append(case)
    print(json.dumps({'scope': 'synthetic immutable matrix and rotating masks; separate process per backend/case; process high-water includes initialization; sampled RSS may miss transient peaks; end_to_end includes snapshot preparation, excludes output verification', 'python': sys.version, 'platform': sys.platform, 'seed': a.seed, 'nodes': a.nodes, 'dim': a.dim, 'samples': a.samples, 'native_requested': a.include_native, 'cases': results}, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
