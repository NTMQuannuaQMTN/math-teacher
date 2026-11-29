# Math agent — progress

Updated 2026-11-18. Machine-readable steps are in `state.json`; `uv run python scripts/math_agent.py status`
(from `services/api`) prints them, and `… next` runs the next approved evaluation step.

## Current phase

Phase 1: audit and baseline. The baseline run was restarted on 2026-11-18 after a SoCLaaS outage and is in progress.

## Done

- **Repository audit:** `baseline.md` maps the requested pipeline onto the existing code and lists the known bugs.
- **Test suites green** (2026-11-18): backend 472 passed, mypy clean, ruff clean; web unit 16 passed; TypeScript clean.
- **Frozen split:** `benchmarks/splits/v1.json`, made by `scripts/make_splits.py`. Dev 61 / validation 30 / test 27 items, split by whole question and stratified by topic. The test set is identical to the earlier held-out set.
- **Resumable evaluator:** `scripts/evaluate.py`. It has a frozen item list per run, appends each result as it finishes, guards the daily budget, refuses the test set without `--final-test`, and reports metrics (accuracy, status mix, false accept/reject, curriculum, latency, cost).
- **Resumable driver:** `scripts/math_agent.py` with `state.json`.
- **Already in place before this plan:**
  - Solver loop with an examiner (critic) and up to 4 revisions; streaming calls; quick retry on instant 5xx.
  - Deterministic checks: tools, residue tables, style notes.
  - Copy editor with evidence-based deletions.
  - Multi-path candidate generation (Phase 1 only).
- **post-clean-verify (Phase 5):** E3. The examiner re-reads an edited solution; an edit that adds blocking issues is reverted.
- **adversarial-verifier-set (Phase 6):** E2. 16 cases; the examiner caught 11/11 planted errors with 0/8 false alarms.
- **Cost-cap fix:** E4. Retries after failures respect the SGD 0.30 per-question cap.
- **Formalizer coverage, part 1:** E5. The sampler handles several equalities (Vi-ét).
- **Formalizer coverage, part 2:** E6. A new `parameter` template checks "tìm m" answers and "khi và chỉ khi m = …" in both directions. Unit tests pass, and 3/3 dev problems formalized correctly live.
- **Ledger expiry fix:** reservations expired after as little as 13 s, against a TTL of at least 600 s. The cutoff was computed from the API's clock, while `created_at` comes from the Postgres clock. The Docker Desktop VM clock lags after the Mac sleeps. The cutoff now uses the database's `now()`. Test: `test_expiry_age_is_measured_on_the_database_clock`, which fails on the old code.
- **Provider-outage guard in the evaluator:** a solve lost to provider errors is kept aside in `eval-<run>.provider-failures.jsonl` and solved again on resume. Two in a row stop the run. Tests: `tests/test_evaluate_script.py`.

## In progress

- **baseline-v1:** the current pipeline (`solve-2026.11.3`, which includes E3–E5) on 25 dev problems with reference answers. Log: `benchmarks/results/eval-baseline-v1.log`.
  - First attempt (2026-11-18, about 01:10–01:50 UTC): stopped during a SoCLaaS outage. Solve calls returned 31 server errors against 8 successes in the 90 minutes before the stop.
  - Two outage-lost rows were moved to `eval-baseline-v1.provider-failures.jsonl`.
  - Two finished rows from the older pipeline (`solve-2026.11.2`) were moved to `eval-baseline-v1.superseded.jsonl`, so one pipeline version is measured throughout.
  - Restarted at about 01:55 UTC after a health probe (4/4 calls succeeded). Provider errors since then are at the usual rate.
  - At the SGD 8.5/day guard it may stop part-way (SGD 2.33 spent before the restart). It then resumes the next day.

## Remaining (in order)

1. Record baseline-v1 in `baseline.md` §6 and `EXPERIMENTS.md` E1.
2. **candidate-v2:** the same 25 dev problems with E6 (parameter template). Keep only if nothing regresses against baseline-v1. Probably needs the next budget day.
3. **Retrieval of reviewed solutions:** not approved yet; needs reviewed data.
4. **Multi-path Phase 2:** waits for review of `docs/experiments/multipath-phase1.md`.

The separate candidate-eval-v1 step was dropped. E3–E5 landed before the baseline finished, so baseline-v1 measures them, and the next candidate run measures the next change against it.

## Known regressions

None measured.

## Open blockers

- No reviewed reference solutions for retrieval or for the 41 rating problems. Owner ratings: 0 so far.
- SoCLaaS throughput (about 13 tok/s) and the ~900 s stream limit bound how much reasoning one call can do.
- SoCLaaS reliability: outages make evaluation runs stop part-way. The evaluator now stops itself and resumes cleanly, but a run can take more than one day.

## Next exact step

When `eval-baseline-v1.jsonl` has 25 rows, run:

```bash
uv run python scripts/evaluate.py --run baseline-v1 --report
```

Copy the `all` and per-topic metrics into `baseline.md` §6 and `EXPERIMENTS.md` E1, and mark the step done in `state.json`.
