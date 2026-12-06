# RUST-002 — Failure isolation before native integration

Separate follow-up branch, based on frozen RUST-001 SHA 4f1d2d0bcb016b26c659cf2d09bb668228c00661. No change to the cut, PR9, or BRAIN/. This patch is not a native enablement.

## Change
Ordinary Python-visible exceptions from the optional import or native call now fall back to NumPy with explicit reason codes. Validate returned IDs, ordering, mask eligibility, score shape/finiteness and threshold, and boolean uncertainty flag before accepting a receipt. Shadow still returns the reference and identifies mismatches. Reference failures, MemoryError, KeyboardInterrupt and SystemExit are not suppressed. Rust panic/segfault/process crash, memory corruption, untrusted extension, incomplete yet structurally valid candidates in native mode, numerical equivalence, concurrent writer exclusion, hard resource limits and cancellation remain outside this protection. No claim of native crash isolation or operational safety.

## Evidence
Actually executed isolated Linux Python 3.13.5, NumPy 2.3.5:
`OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python -m pytest -q test_failure_isolation.py`
21 passed in 0.06s. Native extension simulated by Python doubles: import and RuntimeError, 12 invalid receipts, abort propagation, mismatch, uncertainty, and reference failure. Source base blob e8c100e852168ea4c42382ee543d9ea2d26d5a54 verified locally. Tested adapter blob 1cf9151864fbbf7035cf5408aa6042602a7f0625; test blob 619297e54d1127423e402c0db0bf0424d9ee8767. No Rust compiler, real native call, Windows or integrated regression.

## Gate
P63/Analista review this separate change after cut decision, without altering frozen PR9. Before any wiring: establish owner lock including all aliases/writers, build native extension in isolated Linux/Windows environments, differential tests including thresholds and malformed inputs, validate costs, keep reference authoritative and do not modify authorization, revocation or procedural sampling. Rust not required by P0.
