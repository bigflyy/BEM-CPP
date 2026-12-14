# Speedup review of BEM-CPP (branch `speedup/default-path`)

State of 2026-12-13. Scope: the Muller GPU T-matrix path, `./bem solve --method muller --task
analytic-average`, on the SciIce hexagonal column (m = 1.3116). Accuracy gates are unchanged: same strict
residual tolerance, same symmetry audit limits, same output order.

All GPU measurements here are from two small cases on an RTX 4070 Laptop that other jobs shared, so wall times
are noisy: ka = 5 (ref 3, L = 16, 18,432 unknowns) and ka = 10 (ref 4, L = 27, 71,424 unknowns), tolerance 1e-5,
`--symmetry auto`. One ka = 20 pair of runs was started on the RTX 3090 Ti and stopped unfinished (section 2a).

## 0. Result

| Case | Upstream v1.1.0 | This branch | Speedup |
|---|---:|---:|---:|
| ka = 5, ref 3, L = 16 | rejected after 190 s (no result) | 78 s | - |
| ka = 10, ref 4, L = 27 | 1649 s | 708 s | 2.33x |

With the symmetry given explicitly (`--symmetry d6h`, the example of AGENTS.md) the branch itself went from
341 s to 72 s at ka = 5 and from 1548 s to 701 s at ka = 10 once that path got the solver settings of the
auto path (section 3); results agree with the auto path to 2.7e-6 in T and 0.0003 % of M11.

End-to-end times of `speedup/bench_case.sh` (runs `k5_duffy6`, `k10_duffy6`, upstream `k10_base`). At ka = 10
the branch differs from upstream by 4.0e-5 in the T-matrix (relative) and by at most 0.0070 % of M11 in the 16
orientation-averaged Mueller elements; the difference comes from the more accurate singular quadrature
(section 2). With the quadrature unchanged the difference was 2.0e-6 and 0.00011 %.

At ka = 20 the front end is still unusable in practice, for upstream and for this branch alike: about 14 h
against the 1 h of the owner's production launcher (section 2a).

Where the ka = 10 gain comes from: symmetry packets no longer rejected (1454 s -> 708 s, section 2), incident
fields 187 s -> 10 s and far field 41 s -> 3.5 s (section 3).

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
  largest strict residual 5.0e-6. Upstream does complete at ka = 10, ref 4 (1649 s), so the stall is specific
  to the small case.

## 2. Fixed: symmetry packing was rejected because of the singular quadrature order

With the front end's settings the symmetry audits failed by a small margin, and the builder then did the work
the symmetry was meant to save:

- ka = 5: the C2 audit (1.46e-4 against its limit 1e-4) and one C6 audit packet failed, so all 576 columns were
  solved as 288 separate pairs (421-448 s).
- ka = 10: the audits passed, but 43 production packets failed the per-packet phase-code check (1.2e-4 to
  4.4e-4 against 1e-4) and were solved a second time as 82 rotation-only packets: about 600 s of 1454 s. Upstream
  behaves the same (184 packets in both).

What it was not: a solver tolerance effect. Solving the control columns 10 times tighter (the builder's
`--adaptive-tight-tol`, residual 4e-7) left the audit errors unchanged to three digits.

Cause: the worker's default singular (Duffy) quadrature order is 4 (`tools/muller_tmatrix_fmm_server.cpp`,
`BEM_TMATRIX_DUFFY_ORDER`); the production launcher sets 6, the front end set nothing. Rerunning only the ka = 5
control columns (`speedup/diag_duffy.sh`):

| Duffy order | C2 audit error | C6 audit, largest phase-code difference | Audits |
|---:|---:|---:|---|
| 4 | 1.46e-4 | 1.5e-4 | fail |
| 6 | 9.2e-5 | 7.2e-5 | pass |
| 8 | 9.1e-5 | 7.2e-5 | pass |
| 12 | 8.7e-5 | 7.3e-5 | pass |

Fix: the front end now sets `BEM_TMATRIX_DUFFY_ORDER=6` for Muller T-matrix tasks. Full runs: ka = 5 uses 53
packets instead of 291 (448 s -> 78 s), ka = 10 uses 100 instead of 184 with no rejected packet (1454 s ->
708 s). Operator setup time did not change measurably.

Still open, for the code's owner: the margin is thin (9.2e-5 against 1e-4) and does not improve with the order.
The audits measure each column's error relative to that column's own norm, and the worst columns are the
weakest ones: at ka = 5 the l = 16 columns have norm 3e-10 to 9e-10 against 2.5 for the largest column, so the
audited error is about 1e-14 of the largest column. A larger L or another shape can fail again for columns that
cannot influence any result. A gate of the form `error <= 1e-4 * max(norm of the column, nu * largest control
column norm)` with a small nu (1e-6) would keep strong columns at today's limit and stop negligible ones from
deciding. Not changed here: it alters an acceptance gate.

## 2a. ka = 20: the audits fail again, for upstream and for this branch

ka = 20, ref 5, L = 36, tolerance 1e-5, `--symmetry auto`, RTX 3090 Ti (2026-12-14, through the remote GPU queue;
`speedup/remote/queue_case.sh`). Both runs were cancelled unfinished after 2.6 h (upstream) and 5.2 h (branch):

- Both fail the symmetry audits and solve all 2736 columns as 1368 single pairs of about 37 s each, about 14 h
  per run: C2 audit 1.40e-4 (upstream, Duffy 4) and 1.395e-4 (branch, Duffy 6) against 1e-4; C6 audit packet,
  largest phase-code difference 8.6e-4 in both. Here the first, strong audit column is already at 4e-5, so the
  defect is not confined to negligible columns, and the Duffy order does not help.
- On the 393 pairs that both runs had solved, the branch is 1.066 times faster (10791 s -> 10122 s): incident
  stall 263 s -> 0.4 s, far field 274 s -> 47 s; iterations and strict checks are the same within noise.
- A tighter solve does not help here either: with the control columns at 1e-6 (`--tight-tol 1e-6`, run
  `k20_tight`, stopped after 8 minutes) the C2 audit was 1.86e-4, and the strong first audit column stayed at
  4e-5. The owner's own ka = 20 runs of October (`run_tmatrix_day.py`, tolerance 1e-6, L = 44) passed the same
  audit at 5.4e-5 with the default Duffy order and at 1.2e-5 with Duffy 6, so the difference lies in the
  operator settings of his launchers (FMM layout and accuracy, preconditioner), not in tolerance or Duffy
  order alone.
- The owner's saved ka = 20 run of the same size (3655 s, section 4) came from the production launcher. So the
  front end's solver settings do not give a symmetric enough discrete operator at this size, and the fix of
  section 2 is valid only for the small cases measured. Giving the front end the production settings per mesh
  level (section 5, item 7) is the first thing to do for ka >= 20; it was not done here.

## 3. Changes on this branch

| Change | Effect | Evidence |
|---|---|---|
| Front end sets the production singular quadrature order, Duffy 6 | ka = 5: 448 s -> 78 s; ka = 10: 1454 s -> 708 s | section 2 |
| Explicit `--symmetry` gets the auto path's solver settings: double-single strict near field, and for D6h the symmetry warm start and sector recycling rank 8 | `--symmetry d6h`: ka = 5 341 s -> 72 s, ka = 10 1548 s -> 701 s | runs `k5_d6h_old/new`, `k10_d6h_old/new`. Strict checks 700 s -> 232 s and iterations 759 s -> 384 s at ka = 10; without the warm start 9 (ka = 10) and 42 (ka = 5) packets also failed the phase-code check and were solved again |
| Strict FMM action fully FP64 (1efc3be) | the ka = 5 case converges instead of being rejected | section 1 |
| Front end uses the separable incident cache, native packet kernels and prefetch (d2b49d9, 218de64) | incident fields 3.87 s -> 0.375 s per 12-mode packet on 330k points | `speedup/bench_incident.py`, CPU, difference 6e-15. Inside the ka = 10 run: 187 s -> 22 s (stall 187 s -> 5 s) |
| Front end asks for a far-field grid sized to the field's bandwidth, `reduced_band` (d2b49d9) | 0.40-0.54x directions at ka 5-20, 0.30x at ka = 80 | `speedup/check_angular_band.py`, CPU, coefficient difference <= 7e-14; `tests/test_angular_band.py`. Inside the ka = 10 run, together with the tiled kernel: far field 41 s -> 6.5 s |
| Tiled far-field GPU kernel (f0c078a) | one packet sample: 0.019 s against 0.031 s average for the old FP32 kernel and 0.075 s for the FP64 kernel | 414 saved columns agree with the FP64 kernel to 7.3e-7 (old FP32 kernel: 6.1e-7). See the row above |

Plans saved by the old front end regenerate the same builder arguments, so their checkpoints still continue,
but both GPU changes alter the server binary, whose hash is part of the checkpoint signature: a run started on
an old binary needs that binary to continue.

An independent reviewer (fresh Claude Opus, reading only) found no correctness bug in the three code changes.
Two of its notes were taken: the accuracy claim in the tiled kernel's comment was corrected, and the prefetch
memory rule now counts both buffers.

The front end also has a new expert flag `--tight-tol` (off by default) that passes the builder's
`--adaptive-tight-tol`.

## 4. Where the time goes

This branch (RTX 4070 Laptop): ka = 5, 78 s end to end: strict checks 30 s (182 checks), working iterations
30 s (919 iterations), incident fields 1.2 s, far field 0.5 s. ka = 10, 708 s: iterations 389 s (2078), strict
checks 249 s (200 checks, one per polarization code per packet), incident fields 10 s, far field 3.5 s. The
solves are now 92 % of the run.

The owner's saved runs on the RTX 3090 Ti (`runs/*/summary.json` on the remote PC, November):

| Run | Total | Strict checks | Iterations | Incident fields | Far field |
|---|---:|---:|---:|---:|---:|
| ka=20 ref5 L36, FP64 strict | 3655 s | 2036 s (5.95 s each) | 1284 s (0.225 s each) | 336 s | 111 s |
| ka=20 ref5 L36 Plate, double-single strict | 1435 s | 281 s (0.82 s each) | 945 s (0.171 s each) | 278 s | 85 s |
| ka=40 ref6 L65, prepared FFT | 13256 s | 6092 s | 3513 s | 4672 s | 1964 s |

## 5. Not done, and ideas from three independent reviewers

Three fresh reviewers (Claude Opus, reading only) looked for further speedups in the upstream code and this
branch: GPU kernels, solver strategy, and the pipeline around the solves. Their claims marked "checked" were
verified against the code by the author of this report; the gains are their estimates, not measurements.

1. Done on 2026-12-13 (section 3): the explicit `--symmetry` path ran without the symmetry warm start, sector
   recycling and the double-single strict near field that the auto path sets.
2. **Audit measure for negligible columns** (section 2). Hours; needs the owner's decision.
3. **Choose L from the repository's own cutoff study instead of the sphere rule** (`scripts/bem_cli.py`, L =
   kr + 4 kr^(1/3) + 2; `benchmarks/cutoff_study_20261027/summary.json`; not checked). The reviewer derives
   L = 12 instead of 16-17 at ka = 5 (42 % fewer columns) and 34 instead of 44 at ka = 20. Needs a cutoff check
   on existing SciIce T-matrices first.
4. **Drop the second phase code of packed packets**: it is the first solution with one unit phase per sector,
   and costs one strict check and one far field per packet (100 of 200 strict checks at ka = 10). It removes
   the per-packet phase-code check, so it needs the owner's decision. 1-2 days.
5. **One near-field kernel pass for both currents, both media and both right-hand sides** in the strict
   double-single action (`src/p2p.cu`, "Pair fusion is a separate optimization"; item 4 of the earlier list).
   Reviewer's operation count: 30-50 % of the near-field part of a strict check. 1-2 days, same arithmetic.
6. **Step down gradually after a failed audit** (rotation-only packing, C6 packing of negative-m columns)
   instead of single solves; with explicit `--symmetry` a failed audit aborts the run. Half a day.
7. **Production solver settings per mesh level** (`solver_profile(ref)` fails at ref 3: "banded FMM currently
   supports at most two levels above the coarse split"), including recycling rank and restart; settings only,
   but each needs a measurement.
8. Before more work on incident fields at ka >= 40: sum `incident_wait_s`, not `incident_field_s`, in the
   owner's runs; with prefetch most of the 4672 s may already overlap the solves.

Not measured: a complete run at ka >= 20.

The upstream owner has 17 uncommitted modified source files in his own checkout
(`~/neuro/BEM-CPP-analytic-alpha`), so this branch may conflict with his current work.

## 6. How to reproduce

- Build: `speedup/build_wsl.sh` (WSL, CUDA 12.5, `ARCH=-arch=sm_86`).
- A case through the front end: `speedup/bench_case.sh NAME KA REF L TOL SYMMETRY`.
- A saved launch with other settings: `speedup/replay.py RUN NEW_OUT NAME=VALUE ...`;
  several variants: `speedup/exp_set.sh`; results: `speedup/compare_runs.py`, timings: `speedup/summarize_run.py`.
- Audit records of a run: `speedup/show_audits.sh RUN`; control columns at other Duffy orders:
  `speedup/diag_duffy.sh RUN PAIRS ORDER ...`.
- CPU tests: `python -m pytest -q tests/test_angular_band.py tests/test_unified_frontend.py` (3 Dirac tests of
  the second file need 14-133 GiB of free disk).
