# RUST-BUILD-01 — isolated native build gate

Branch isolated from PR9 and PR13, parent 0e0e5b539edb4f9d5d2ecd8678323c4f42f0037a. No production wiring or active workflow. User requested correction of missing isolated toolchain and actual parity validation; P0 Python remains independent.

Run from this directory on Linux or Windows with Python 3.12/3.13, Rust and Cargo on PATH, a supported native linker (MSVC C++ build tools on Windows) and access to PyPI/crates.io:

```
python validate_native.py --check-only
python validate_native.py
```

The build uses a temporary source copy, venv, Cargo home and target, wheel installation only inside venv, BLAS threads limited to one, and cleanup. It needs dependency downloads; it does not install Rust itself. Logs show stage and error; exit 2 means missing prerequisite, exit 1 failed stage, exit 0 success for the requested mode only. Check-only success is not native validation. Do not run in production's Python. Maturin and pytest resolved within bounded versions, NumPy pinned 2.3.5; record freeze and compiler versions. No Cargo.lock yet; repeatability of dependency resolution not demonstrated.

The native gate requires import API_VERSION 1 and executes 14 additional actual native parity cases across 3 seeds and 3 dimensions, cutoff fallback, empty eligibility, nonfinite and Fortran layout fallback through the adapter. It then benchmarks three densities and rejects pure fallback or unexpected fallback receipts. Mixed Rust/uncertain timings remain mixed, not pure Rust speed. Native test execution is mandatory after build; a missing native import cannot yield success. Coverage is finite and does not prove memory safety, universal BLAS parity or operational concurrency.

## Actual local evidence

Linux Python 3.13.5: py_compile both new Python files OK; four checks of benchmark receipt validation passed (native only, native+uncertain, all fallback rejected, unexpected fallback rejected). Actual invocation returned JSON status BLOCKED, stage prerequisites, missing rustc/cargo, exit 2. DNS probes for static.rust-lang.org, index.crates.io, pypi.org and github.com failed with temporary name resolution error. Native parity tests not executed, no wheel produced. Tested local blobs: validate_native.py 43b142ee1da1baa9855984d04d27e1026b8bca12; test_native_parity.py 12d7dbd9acaf22af8ec29a51642d411331778a75 (syntax checked only).

## Hosted validation

P63 may review and activate a dedicated workflow in a separate branch, with read-only contents permissions, hosted runners, no secrets, no deployment and verified immutable action pins. Existing CI proposal remains inactive. No workflow activated by this change. A Windows isolated runner or local worktree with toolchain can execute the same script without touching the operational root. Do not claim completion until native receipts and parity results are collected.
