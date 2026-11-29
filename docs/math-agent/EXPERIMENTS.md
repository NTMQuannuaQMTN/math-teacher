# Math agent — experiments

Every experiment records its hypothesis, change, data, model and prompt versions, baseline and new metrics, cost and
decision. Data: the `benchmarks/splits/v1.json` dev set unless stated. The test set is never used to choose a change.

## E1 — baseline-v1 (reference point, no change)

- **Hypothesis:** none. This measures the pipeline as it is.
- **Pipeline:** `PIPELINE_VERSION` solve-2026.11.3, which includes E3, E4 and E5. Curriculum policy as in `curriculum/policy_v1.json`. Models: `config/models.json` (qwen3.8:27b reasoning, qwen3.6:35b fast). Accuracy-first settings: 40 min time budget, 840 s per call, 4 revisions, examiner on, editor on.
- **Data:** dev split, items with a reference answer, at most 10 per topic → 25 problems.
- **Run history:**
  - The first attempt (solve-2026.11.2) was stopped during a SoCLaaS outage.
  - Rows lost to the provider are kept in `eval-baseline-v1.provider-failures.jsonl`. They are not counted, because they say nothing about the pipeline.
  - Its two finished rows are in `eval-baseline-v1.superseded.jsonl`. Both were correct and PARTIALLY_VERIFIED, at SGD 0.017 and 0.346.
  - The run was restarted from zero on solve-2026.11.3.
- **Results:** pending (`benchmarks/results/eval-baseline-v1.metrics.json`).
- **Decision:** reference point.

## E2 — examiner on the adversarial set v1 (measurement, no change)

- **Hypothesis:** the examiner flags clear step-level errors that the tools can't see (a wrong step with the right answer, a reversed inequality, a bad inference, circular reasoning, a modular slip in text), and leaves clean solutions, including a valid alternative method, alone.
- **Data:** `benchmarks/synthetic/adversarial_solutions.jsonl`, 16 hand-written cases. The examiner was run twice on each of the 10 cases with an examiner expectation.
- **Deterministic layers** (`tests/test_adversarial.py`, no model): all 16 behave as labelled. Tools INCORRECT on a lost root (÷x), a missing |x| case, a kept extraneous root and an over-count; the residue-table check catches the wrong cell; the curriculum check catches the derivative. **The wrong-factorization case is VERIFIED by the tools:** only the examiner can stop it.
- **Examiner** (2026-11-18, `benchmarks/results/verifier-20261118T014539Z.jsonl`): planted errors caught **11/11**; false alarms on clean controls **0/8**; 1 run unavailable (provider). Cost SGD 0.16.
- **Limits:** the errors are deliberately clear-cut and the set is small. This is a floor check, not a false-acceptance rate on real solutions.
- **Decision:** keep the set as a regression test (deterministic part in CI; examiner part on demand).

## E3 — post-cleaning verification (change; live effect not yet measured)

- **Hypothesis:** an edit that removes reasoning shows up as new examiner errors or gaps; reverting such edits protects students at about SGD 0.01 per edited solution.
- **Change:** `Orchestrator.run_solve`, EDIT step. When the editor changed something, the examiner reads the edited solution again.
  - More blocking issues in any part than before → the whole edit is reverted.
  - Re-check unavailable and steps were deleted → reverted.
  - Otherwise the edit is kept with the fresh examiner report.
  - Trace field `recheck`: kept / reverted / reverted_unavailable / unavailable.
- **Tests:** 3 new in `tests/test_editor.py` (kept, reverted, reverted when unavailable).
- **Metrics:** E3 landed before E1 finished, so E1 includes it. The `edit_recheck` column (kept / reverted / …) shows how often it acted.

## E4 — retries respect the question cost cap (bug fix)

- **Observation (E1 run):** `hanoi-2025-chuyen/III.1b` cost SGD 0.587 against the SGD 0.30 cap and ended with no solution. The retry branches after a failed call didn't check the cap, and failed reasoning calls are charged at their reservation.
- **Change:** before any plain retry after a failure, spent + a worst-case plain call must fit the cap; otherwise the solve stops (FAILED if nothing usable yet).
- **Test:** `test_retries_after_failures_stop_at_the_question_cost_cap`.
- **Note:** the overspend happened in E1's first attempt (since set aside). The restarted E1 includes this fix.

## E5 — checks under several equalities (formalizer coverage, part 1)

- **Observation (2026-11-13):** in a Vi-ét parameter problem, every part ended UNVERIFIED. The sampler behind the inequality, extremum and value checks could eliminate only one equality, and Vi-ét gives two (x₁ + x₂ = S(m), x₁x₂ = P(m)).
- **Change:** `tools/checks.py` `_Sampler` solves all the equalities together for as many variables as there are equalities (up to 8 branches), draws the free variables, and keeps each real branch.
- **Tests:** in `tests/test_tools.py`:
  - x₁⁴ + x₂⁴ > 9/2 is confirmed; x₁⁴ + x₂⁴ > 7 is refuted with a counterexample that satisfies both relations.
  - A circle constraint is sampled on both branches.
  - Full suite: 451 passed.
- **Not done:** "khi và chỉ khi" statements, which need a two-direction check over a parameter.
- **Metrics:** included in E1 (no separate before/after run).

## E6 — parameter template: "tìm m" and "khi và chỉ khi" in both directions (formalizer coverage, part 2)

- **Observation:** questions about the roots of an equation with a parameter could not be formalized ("template null"), so they always ended UNVERIFIED. Seen in ptnk-2025-chuyen/1c (2026-11-13): prove a property of x₁, x₂ holds **khi và chỉ khi** m = −1.
- **Change:**
  - New template `parameter` (`app/solvers/schemas.py`): equation, unknown, root names, `distinct`, property relations written as stated (not via Vi-ét), conditions, real or integer domain, and the stated values for a proof.
  - Check `check_parameter` (`app/tools/checks.py`), in both directions:
    - Every claimed value is checked exactly: SymPy roots, exact zero tests, every assignment of roots to names.
    - Then m is scanned on [−1000, 1000] for any other value where the property holds: every integer, or for real m a fine grid with bisection on the first equality. An extra value is confirmed exactly when it simplifies to a closed form.
    - A confirmation is `bounded`, so answers can reach at most PARTIALLY_VERIFIED. A proof is treated like the other proof templates: confirmed → PARTIALLY_VERIFIED; refuted → UNVERIFIED as a formalization error.
  - Formalizer prompt: when to use the template, with an example. Solver prompt: "tìm m" answers as `[{"m": …}]`. A part whose task came back as "parameter" is read as "solve" (seen live).
  - Evaluator matcher: a value reference also accepts a one-element set. Without this, "tìm m" answers would score as wrong.
- **Tests:**
  - 12 check cases in `tests/test_tools.py`:
    - the ptnk 1c iff in both directions;
    - a lost value; an extraneous value;
    - a Δ < 0 trap where Vi-ét gives m = 3/2 but there are no real roots;
    - root-sign conditions; integer m;
    - a leading coefficient that vanishes;
    - a finite answer to an interval question.
  - Verdict tests in `tests/test_parameter_verdict.py`.
  - Two adversarial cases: `param-delta-ignored` and `param-lost-value` (tools → INCORRECT).
  - Full suite: 471 passed.
- **Live formalizer probe** (2026-11-18, 4 fast calls, about SGD 0.023):
  - The 3 dev parameter problems (ptnk 1c, thanhhoa-2025-thuong/11, quangbinh-2022-chuyen/2a) all got a correct `parameter` template. thanhhoa/11 needed a second call, because the first reply named the task "parameter"; that slip is now accepted.
  - With the reference answers, the check confirms all three.
  - Validation and test items were not used.
- **Limits:**
  - One equation in one unknown only.
  - The answer must be a finite set; interval answers (m > 1) still get no template.
  - The scan is a search, not a proof.
- **Pipeline:** solve-2026.11.4.
- **Metrics:** candidate-v2 against baseline-v1. Only thanhhoa-2025-thuong/11 in the 25-problem set is a parameter problem, so the run mainly checks for regressions.

## Earlier measurements (before this plan; kept for context, not comparable)

- **2026-10-29**, 72 items, older pipeline: 8/16 checkable answers correct, 0 false VERIFIED, mean SGD 0.12, 445 s.
- **2026-11-08**, figure benchmark: 22/24 per-subquestion figures correct after formalizer and engine fixes (was 17/24).
- **2026-11-13**, multi-path smoke test (3 dev items × 3 candidates): see `docs/experiments/multipath-phase1.md`.
- **2026-11-18**, copy editor on 5 real solutions: self-talk warnings cleared on 4/5. Deletions are now evidence-based after live cases showed proposals that cut real reasoning; see `app/agents/editor.py`.
