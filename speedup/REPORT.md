# Speedup review of BEM-CPP (branch `speedup/default-path`)

State of 2026-12-11. Scope: the Muller GPU T-matrix path, `./bem solve --method muller --task
analytic-average`, on the SciIce hexagonal column (m = 1.3116). Accuracy gates are unchanged: same strict
residual tolerance, same symmetry audits, same output order.

All GPU measurements here are from one small case (ka = 5, ref 3, L = 16, 18,432 unknowns, tolerance 1e-5) on
an RTX 4070 Laptop that other jobs shared, so wall times are noisy. Nothing was measured at ka >= 10 or on the
RTX 3090 Ti: its card was busy the whole time.

## 1. Bug fixed: the advertised front end did not converge

Upstream `./bem solve --method muller --task analytic-average --shape sciice-column --ka 5 --ref 3 --L 16`
fails on its first packet: the full-precision residual stays at 2.4e-5 for 1000 iterations while the projected
residual reaches 2e-6, and the builder stops with "modal solve rejected" after 190 s. Explicit `--symmetry d6h`
(the README example) stalls the same way.

- Cause, confirmed: the "strict FP64" action kept the FP32 local-to-point step (and the FP32 leaf-phase cache)
  in its FMM far field (`src/fmm.cu`, `evaluate_vector_actions_pair_batch3_device`). With `BEM_FMM_L2P_FP32=0`
  the same upstream binary converges: 19 iterations, 2 strict checks, residual 3.1e-6.
- Why upstream did not see it: the front end was validated only at ka = 0.7, ref 0 (648 unknowns,
  `benchmarks/unified_frontend_20261116/report.json`). All published timings come from another launcher,
  `scripts/run_large_tmatrix.py`, which sets `BEM_FMM_L2P_FP32=0`, `BEM_FMM_PHASE_CACHE=0` and about 35 more
  settings that `scripts/bem_cli.py` does not pass.
- Fix (commit 1efc3be): a strict action now uses FP64 phases and FP64 L2P; working iterations keep the FP32
  steps. `BEM_FMM_STRICT_FAR_FP64=0` restores the old behaviour. With it the case completes: 576 columns,
  largest strict residual 5.0e-6, 17 iterations and 2 strict checks per right-hand side.

## 2. Open problem found: symmetry packing is rejected, the run solves every column

In the completed ka = 5 runs the sampled symmetry audits fail by a small margin (C2 audit 1.36e-4 against its
tolerance 1e-4, `result/c2_audit.json`; "C6 numerical audit rejected packing" in the builder log). The builder
then solves all 576 columns as 288 separate packets. A packed packet of 12 columns costs about the same as one
pair (1.35 s against 1.3-2.7 s), so this fallback costs roughly 6 to 12 times the intended work.

The failing columns are the weak high-order ones; the audit measures the error relative to each column's own
norm, which a solver tolerance of 1e-5 does not control for a column that is itself tiny. Not fixed. Options:
measure the audit error against the T-matrix norm, or solve audit columns to a tighter tolerance. It needs a
decision by the code's owner because it changes an acceptance gate.

## 3. Changes on this branch

| Change | Effect | Evidence |
|---|---|---|
| Strict FMM action fully FP64 (1efc3be) | the ka = 5 case converges instead of being rejected | section 1 |
| Front end uses the separable incident cache, native packet kernels and prefetch (d2b49d9, 218de64) | incident fields 3.87 s -> 0.375 s per 12-mode packet on 330k points | `speedup/bench_incident.py`, CPU, difference 6e-15. Not timed inside a GPU run |
| Front end asks for a far-field grid sized to the field's bandwidth, `reduced_band` (d2b49d9) | 0.40-0.54x directions at ka 5-20, 0.30x at ka = 80 | `speedup/check_angular_band.py`, CPU, coefficient difference <= 7e-14; `tests/test_angular_band.py`. Not timed inside a GPU run |
| Tiled far-field GPU kernel (f0c078a) | one packet sample: 0.019 s against 0.031 s average for the old FP32 kernel and 0.075 s for the FP64 kernel | 414 saved columns agree with the FP64 kernel to 7.3e-7 (old FP32 kernel: 6.1e-7). No full timing |

Plans saved by the old front end regenerate the same builder arguments, so their checkpoints still continue,
but both GPU changes alter the server binary, whose hash is part of the checkpoint signature: a run started on
an old binary needs that binary to continue.

An independent reviewer (fresh Claude Opus, reading only) found no correctness bug in the three code changes.
Two of its notes were taken: the accuracy claim in the tiled kernel's comment was corrected, and the prefetch
memory rule now counts both buffers.

## 4. Where the time goes

This branch, ka = 5 (RTX 4070 Laptop, FP64 far field, 421 s end to end): working iterations 180 s (5025
iterations), strict checks 177 s (1160 checks, two per right-hand side), far field 22 s, incident fields 20 s.
One strict check costs about as much as 4 iterations.

The owner's saved runs on the RTX 3090 Ti (`runs/*/summary.json` on the remote PC, November):

| Run | Total | Strict checks | Iterations | Incident fields | Far field |
|---|---:|---:|---:|---:|---:|
| ka=20 ref5 L36, FP64 strict | 3655 s | 2036 s (5.95 s each) | 1284 s (0.225 s each) | 336 s | 111 s |
| ka=20 ref5 L36 Plate, double-single strict | 1435 s | 281 s (0.82 s each) | 945 s (0.171 s each) | 278 s | 85 s |
| ka=40 ref6 L65, prepared FFT | 13256 s | 6092 s | 3513 s | 4672 s | 1964 s |

## 5. Not done, in order of expected gain

1. The symmetry-audit fallback of section 2.
2. Give the front end the production launcher's solver settings. Applying `solver_profile(ref)` as it is fails
   at ref 3 ("banded FMM currently supports at most two levels above the coarse split"), so the settings must
   be chosen per mesh level and measured.
3. Before/after timing at ka = 10-20, including the incident and far-field changes inside a real run.
4. Fuse the two currents in the double-single strict near field (its kernel runs twice per medium; about 20 %
   of that pass by reading the code, not measured).
5. For ka = 80: incident fields and far field were 35 % and 15 % of the ka = 40 run, and both changes above
   target them; the strict checks remain the largest part.

The upstream owner has 17 uncommitted modified source files in his own checkout
(`~/neuro/BEM-CPP-analytic-alpha`), so this branch may conflict with his current work.

## 6. How to reproduce

- Build: `speedup/build_wsl.sh` (WSL, CUDA 12.5, `ARCH=-arch=sm_86`).
- A case through the front end: `speedup/bench_case.sh NAME KA REF L TOL SYMMETRY`.
- A saved launch with other settings: `speedup/replay.py RUN NEW_OUT NAME=VALUE ...`;
  several variants: `speedup/exp_set.sh`; results: `speedup/compare_runs.py`, timings: `speedup/summarize_run.py`.
- CPU tests: `python -m pytest -q tests/test_angular_band.py tests/test_unified_frontend.py` (48 pass).
