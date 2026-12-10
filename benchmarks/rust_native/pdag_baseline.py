"""Isolated synthetic P-DAG similarity benchmark; no kernel or database imports."""
import argparse
import json
import os
import platform
import time

import numpy as np


def dense(matrix, query, eligible):
    scores = np.real(np.dot(matrix, np.conj(query))) / matrix.shape[1]
    scores[~eligible] = -1.0
    ids = np.flatnonzero(scores >= 0.70)
    return ids, scores[ids]


def prepare(matrix, eligible):
    ids = np.flatnonzero(eligible)
    return ids, np.ascontiguousarray(matrix[ids])


def compact(prepared, query):
    ids, rows = prepared
    scores = np.real(np.dot(rows, np.conj(query))) / rows.shape[1]
    keep = np.flatnonzero(scores >= 0.70)
    return ids[keep], scores[keep]


def verify(expected, observed):
    np.testing.assert_array_equal(expected[0], observed[0])
    np.testing.assert_allclose(expected[1], observed[1], rtol=1e-5, atol=1e-6)


def measure(fn, queries, repeats):
    fn(queries[0])  # warm-up
    durations = []
    for _ in range(repeats):
        for query in queries:
            started = time.perf_counter_ns()
            fn(query)
            durations.append((time.perf_counter_ns() - started) / 1e6)
    return {"samples": len(durations), "median_ms": float(np.median(durations)),
            "p95_ms": float(np.percentile(durations, 95))}


def run(nodes, dim, repeats, fraction, seed):
    rng = np.random.default_rng(seed)
    matrix = np.exp(1j * rng.uniform(-np.pi, np.pi, (nodes, dim)).astype(np.float32)).astype(np.complex64)
    eligible = rng.random(nodes) < fraction
    eligible[0] = True
    eligible[-1] = False
    queries = [matrix[0].copy(), matrix[-1].copy(),
               np.exp(1j * rng.uniform(-np.pi, np.pi, dim).astype(np.float32)).astype(np.complex64)]
    # Known high-similarity rows, including a masked duplicate.
    if nodes >= 3:
        matrix[1] = matrix[0]
        eligible[1] = True
        matrix[-1] = matrix[0]
    started = time.perf_counter_ns()
    prepared = prepare(matrix, eligible)
    build_ms = (time.perf_counter_ns() - started) / 1e6
    for mask in (eligible, np.zeros(nodes, dtype=bool), np.ones(nodes, dtype=bool)):
        cache = prepare(matrix, mask)
        for query in queries:
            verify(dense(matrix, query, mask), compact(cache, query))
    # Threshold probes on each side of the production cutoff.
    boundary = np.array([[0.6999+0j]*dim, [0.7001+0j]*dim], dtype=np.complex64)
    mask = np.ones(2, dtype=bool)
    q = np.ones(dim, dtype=np.complex64)
    expected = dense(boundary, q, mask)
    np.testing.assert_array_equal(expected[0], [1])
    verify(expected, compact(prepare(boundary, mask), q))
    return {"platform": platform.platform(), "numpy": np.__version__, "seed": seed,
            "thread_env": {k: os.environ.get(k) for k in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS")},
            "nodes": nodes, "dim": dim, "eligible": int(eligible.sum()), "parity": "PASS_SYNTHETIC",
            "dense_bytes": matrix.nbytes, "compact_extra_bytes": prepared[0].nbytes + prepared[1].nbytes,
            "build_ms": build_ms, "dense": measure(lambda q: dense(matrix, q, eligible), queries, repeats),
            "compact": measure(lambda q: compact(prepared, q), queries, repeats)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nodes", type=int, default=128)
    parser.add_argument("--dim", type=int, default=10000)
    parser.add_argument("--repeats", type=int, default=10)
    parser.add_argument("--fraction", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if not (3 <= args.nodes <= 5000 and 1 <= args.dim <= 10000 and 1 <= args.repeats <= 1000 and 0 <= args.fraction <= 1):
        parser.error("invalid benchmark bounds")
    print(json.dumps(run(**vars(args)), indent=2))


if __name__ == "__main__":
    main()
