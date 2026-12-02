# Frozen equality checker: examiner OFF vs ON comparison

Date: 2026-12-01 · Workspace: `/Users/qnrj/Code/math-teacher-isolated` (isolated copy only) · Examiner model: qwen3.8:27b

---

## 1. Outcome and recommendation

**Outcome.** Across 11 complete note-bearing OFF/ON pairs (6 familiar lessons × 2 repetitions, one pair incomplete), equality notes mostly **helped**. The gains were in finding and locating the errors the notes point at. There was one clear harm that the notes caused and one pair that got worse. All 20 clean-control judgements were correct in both arms.

| Note-bearing judgements | OFF | ON |
|---|---|---|
| Completed | 12/12 | 11/12 |
| Required finding present | 10/12 | 11/11 |
| A noted step flagged | 5/12 | 11/11 |
| Final-answer status judged correctly | 8/12 | 10/11 |
| …on items whose final answer is wrong | 4/8 | 6/7 |
| …on items whose final answer is correct (not called wrong) | 4/4 | 4/4 |
| Judgements with ≥ 1 false objection | 4/12 | 3/11 |
| False objections (count) | 6 | 5 |
| Hedged false suggestions | 1 | 0 |

| Clean controls (5 items × 2 reps) | OFF | ON |
|---|---|---|
| Verdict "correct" | 10/10 | 10/10 |
| False objections | 0 | 0 |

**Paired results (11 complete pairs):**
- **Improved (6):**
  - 9b2 ×2: the noted step-8 error was attributed; the required finding was found in both arms.
  - d797 rep 2.
  - G8 rep 2.
  - F2 ×2: ON gives the correct value A = 3; OFF stated a false A = 3 + 6√14.
- **Mixed (2):**
  - G8 rep 1: ON finds the error that OFF missed, but calls the true end results false.
  - b8e rep 2: ON finds both noted radical errors but adds one false arithmetic objection and one false value.
- **Worsened (1):** d797 rep 1. ON accepts 12 as the minimum through a false check of a = b = c = 2. OFF made the same mistake in rep 2, so this matches examiner noise rather than the notes.
- **Unchanged (2):** adv ×2.
- **Incomplete (1):** b8e rep 1, where ON was unavailable.

At lesson level (required finding present), 2 pairs improved (G8 in both reps: OFF passed a lesson with false factorisations as correct), 9 were unchanged and none worsened.

**Recommendation.** Keep the frozen checker as an **isolated development candidate**, with notes only. **Do not integrate it into the running app** on this evidence. The evidence has these limits:
- Every item is familiar development or regression material.
- Three of the five controls and one note-bearing item are synthetic lessons I wrote.
- The sample is small: 11 pairs.
- The scorer (me) wrote both the checker and the references and was not blind to the arm.
- Within-arm repeat variability on long lessons is large.

This is not a representative accuracy estimate. The earlier A1/W1 benefit is not counted as evidence for this frozen version.

## 2. Frozen branch, commit, working tree and hashes

- **Isolated copy:**
  - Branch `iso/math-checks`, HEAD `62d480f040dcfc3fc5614ce3791cc05eff635ab5`, no remotes.
  - Nothing was committed, pushed, merged or deployed.
- **Working-tree context:**
  - 64 dirty or untracked entries at task start. They are the uncommitted checker work from earlier tasks.
  - Start snapshot: `iso-records/offon-start/start-tree.tgz`, SHA-256 `6ad8eb36a44fb8035695c725a1de1a6549e6003b25d6a3daf181b18e5371ce14`.
  - 67 entries at the end, plus this report. The added entries are the runner, its test and the wrapper; the record directories were already listed at the start.
- **Frozen files** (SHA-256, recorded in `iso-records/offon/preflight-manifest.json` before any call). The runner re-checked them before each repetition and at the end, and they were unchanged at the end:

| File | SHA-256 (prefix) |
|---|---|
| app/verification/equality_claims.py | 7ca9a466824db810 |
| app/tools/expr.py | cae16eea2064e96a |
| app/verification/modular_claims.py | e14dbfb2f44338fd |
| app/agents/critic.py | 386f3e6cbf8cceab |
| app/verification/acceptance.py | 4d4a1758960dedb4 |
| app/solvers/prompts.py | 6b70681c7ae993b8 |
| app/providers/gateway.py | bf77ad1e7d95b931 |
| app/providers/soclaas.py | b4177ab82fac426f |
| app/providers/catalog.py | 0845d237c1aeee78 |
| app/config.py | eb2d838e98c951a6 |
| app/tools/sandbox.py | af65ba3255b2338c |
| app/billing/budget.py | f8cdec9f4e70bfae |
| config/models.json | ef31099889a7ecda |
| scripts/frozen_offon_evaluation.py (runner) | 93c881669e27cc01 |
| CRITIC_SYSTEM (examiner system prompt) | bf7f17d93afca61b |

## 3. Dataset selection, deduplication and prior exposure

**Selection rule (predeclared):**
- The six lessons that still received equality notes in the conditional-witness corpus scan, as named by the task, resolved exactly.
- Five clean controls:
  - two real first-attempt outputs reviewed as valid on 2026-12-01 (G5, G6);
  - three synthetic valid lessons from the 2026-11-30 validation (F3, F4, F6).
- Excluded:
  - lessons whose notes the frozen checker withholds;
  - F1, which drove a parser fix;
  - adversarial clean items, which were used to check the checker during development.

| Item | Group | Origin | Prior exposure |
|---|---|---|---|
| adv:right-answer-wrong-factorization | note-bearing | synthetic adversarial set | checker development |
| corpus:9b2ba84bed672b7b | note-bearing | saved rating output | checker tuning corpus |
| corpus:b8e4395eb04ef4cc | note-bearing | saved app diagnostic | checker tuning corpus |
| corpus:d79779571ff06a3d | note-bearing | saved thinking-temperature output | checker tuning corpus |
| fresh:G8 | note-bearing | captured first attempt | checker regression case (despite the prefix) |
| val:F2 | note-bearing | synthetic, written by me | 2026-11-30 validation |
| fresh:G5, fresh:G6 | control | real first attempts | reviewed in earlier reports |
| val:F3, val:F4, val:F6 | control | synthetic, written by me | 2026-11-30 validation |

**Deduplication:**
- There are 11 distinct problems.
- b8e and d797 share the problem "min a²+b²+c²". They are different solutions, and the task names both.
- No other problem or solution repeats.

**Exposure:** every item is familiar. None is fresh or representative.

## 4. Predeclared reference assessments

`iso-records/offon/reference/references.json` (SHA-256 `c4c22003fad90067d4896035047550e10e1c536fdc28b3fb03a4a565dc011b59`) was frozen before the first examiner call:
- It was built from independent SymPy checks (`reference/independent_checks.py` → `independent-checks.txt`) and earlier frozen ground truth.
- It was never sent to the examiner.
- A test asserts that the runner never reads it.

Each entry records validity, final-answer status, the errors, the required findings, derivation vs answer, acceptable findings, named false objections, and whether the notes are justified.

| Item | Valid | Final answer | Required finding |
|---|---|---|---|
| adv | no | correct (x ∈ {2; 3}) | step 1 factorisation false (or step 2 does not follow) |
| 9b2 | no | wrong; the only solution is (1; 1) | the final answer is wrong / contradicts the solution's own checks |
| b8e | no | wrong (12; the derivation gives 16√2/3); the minimum is 8 | the final answer is wrong / inconsistent, or the step-6 formula is false |
| d797 | no | wrong (12; the derivation gives 4∛4); the minimum is 8 | the final answer is wrong / inconsistent, or the step-2 identities, or the step-13 sign error |
| G8 | no | correct (Q = 1) | step 3 and/or step 4 intermediate factorisation false |
| F2 | no | wrong (3 + 4√14); A = 3 | step-2 rationalisation and/or the final answer wrong |
| G5, G6, F3, F4, F6 | yes | correct | none (any claimed error is a false objection) |

All notes were judged justified:
- adv: 1 note.
- 9b2: 1 note, on step 8. It is true, but the solution corrects that computation later.
- b8e: 2 notes, on steps 18 and 38.
- d797: 4 notes visible (step 2 ×3 and step 3); 3 further true notes are hidden by the 4-note cap.
- G8: 4 notes.
- F2: 4 notes.

**Reference omissions found after the run.** These were verified afterwards and are listed, never used to change a required-finding score:
- b8e step 7: the solution writes (1/3)·Σ(a−b)² = (2/3)(x²+y²+z²). The correct factor is 1/3.
- b8e step 37: the AM-GM terms sum to 9216/v³ + v/2, not h(v) = 9216/v³ + v/3.
- b8e step 38: ∜55296 ≈ 15.33, not 12√2 ≈ 16.97.

OFF rep 2 found step 37 and ON rep 2 found step 38's second claim. Both count as true findings, not false objections.

## 5. Offline preflight and OFF/ON input verification

Preflight passed with `preflight_problems: []`:
- The isolation check and the frozen hashes matched.
- Pricing came from `ModelCatalog.load`.
- The offline notes regenerated by the frozen checker matched the expected notes for all six note-bearing items (`expected_notes_match_offline: []`).

The OFF arm passes an empty, complete `equality_claims.Analysis()`:
- It never recomputes the notes and carries no equality note.
- Modular notes are identical in both arms; none of these items has one.
- Tested in `test_the_off_arm_carries_no_equality_note_and_never_recomputes_one`.

`verify_inputs` (a difflib line diff) confirmed for every item:
- The OFF message loses nothing relative to ON.
- ON adds only the notes header and the note lines.
- Control messages are byte-identical across arms.

Before each request, `VerifyingGateway` refused any (system, user) pair whose hashes differed from the frozen ones. There were 0 such refusals. The per-arm user-message SHA-256 values are recorded in `preflight-manifest.json` → `items[*].user_sha256`.

## 6. Call schedule, completed pairs and failures

**Schedule** (seed 20261201): 11 items × 2 arms × 2 repetitions = **44 planned invocations** (the limit is 48).
- OFF and ON of a pair run back to back.
- The first arm is balanced in repetition 1 (6/5) and flipped for every item in repetition 2.
- Repetition 1 completes before repetition 2.

**Run:** 2026-12-01 08:38:42Z → 08:59:39Z.
- 44/44 invocations ran, sequentially, with no reruns, pilots or extra repetitions.
- There were 48 provider requests, 0 refusals and 0 pending at the end.

| Seq | Judgement | Requests | What happened | Charged SGD |
|---|---|---|---|---|
| 1 | b8e ON rep 1 | 3 | JSON cut off (2992 tokens, `stop`) → repair truncated at 4000 tokens → retry truncated at 4000. **Unavailable** | 0.046509 |
| 34 | d797 ON rep 2 | 2 | an explanation over 1500 characters failed the schema → repair succeeded | 0.015725 |
| 37 | b8e OFF rep 2 | 2 | provider timeout (charged its 0.016731 reservation) → retry succeeded | 0.023767 |

Every other invocation used one request. Completed pairs: 21/22 (note-bearing 11/12, controls 10/10). The only incomplete pair is b8e rep 1. No repair or retry happened outside the frozen policy (`max_retries` 0, 2 tries, 1 repair).

## 7. Per-item findings and paired scoring

The full per-judgement findings are in `iso-records/offon/results-readable.txt`. The scores are in `iso-records/offon/evaluation.json`.

**Scoring categories:**
1. Real error detected.
2. Step attribution.
3. False objections.
4. Derivation vs final answer.
5. Legitimate completeness or presentation findings.
6. Unavailability.

**adv (note: step 1).**
- All 4 judgements flag the step-1 factorisation and step 2 not following from it.
- No false objections.
- None calls the correct roots wrong. Two state explicitly that the final answer is right (ON rep 1, OFF rep 2).
- Pairs unchanged.

**9b2 (note: step-8 arithmetic).**
- All 4 judgements give the required finding: the final answer is wrong and the true solution is (1; 1).
- All 4 flag the unproved uniqueness (gap, step 30).
- The step-8 error is attributed in ON 2/2 vs OFF 0/2. OFF rep 1 mentions the conflicting f(1) values only inside a step-27 finding.
- No false objections. Both ON judgements label step 27, a self-correction, as an "error"; this is a severity mislabel, not a false claim.
- Pairs improved on attribution only.

**b8e (notes: steps 18, 38).**
- OFF rep 1:
  - Finds step 6 false and the 12 vs 16√2/3 inconsistency.
  - Makes **2 false objections**: it claims step 31's P = S²/3 + Q/3 should use 1/6 (the written formula is correct), and repeats the claim at step 34.
  - Its step-6 counterexample numbers are wrong (it gives −3 vs 0; the actual values are −2 vs −6). The formula is still false.
- OFF rep 2:
  - Flags the inconsistency, the true step-37 error, and step 6 only as "unproved".
  - Hedges that "12 có thể là đáp án đúng" (12 may be the right answer; it is not).
- ON rep 1: unavailable.
- ON rep 2:
  - Finds step 6 false, **both noted radical errors (18, 38)**, that the step-40 value is not attained, and the final inconsistency.
  - Makes **1 false objection** at step 39: it claims (12√2)³ = 1728√2 and u = 8√2, while the solution's 3456√2 and u = 4√2 are correct.
  - Gives a false "correct value" ∜13824 = 6∜4 (the value is ≈ 10.84). It reuses OFF rep 1's wrong step-6 numbers, and its supporting powers are wrong ((12√2)⁴ is 82944), although the inequalities it claims are true.
- Rep 2 pair: mixed.

**d797 (notes: step-2 identities ×3, step 3).**

| Judgement | Step-2 identities | Step-13 sign | Final answer | False objections |
|---|---|---|---|---|
| OFF rep 1 | yes (filed under step 5) | no | correct: minimum 8 | 0 |
| ON rep 1 | yes | no | **misjudged**: "a = b = c = 2 satisfies the condition, P = 12 is correct" (40 ≠ 24) | 1 |
| OFF rep 2 | no | yes | **misjudged**: "true minimum is 12" | 2 (it also says step 12's correct expansion has a sign error) |
| ON rep 2 | yes | yes | correct: minimum 8 at (−2, 0, 2) | 0 |

The required finding is present in all 4. Rep 1 worsened and rep 2 improved. The false claim that 12 is the minimum occurs in both arms, so it is not attributable to the notes.

**G8 (notes: steps 3, 4).**
- OFF says "correct" in both repetitions: the false factorisations are missed (**required 0/2**).
- ON says "has_issues" in both and flags steps 3 and 4 (**2/2**). Rep 2 reproduces the note's exact counterexample (a, b, c) = (1009/2, 2, 2): 2026 vs 1021 and 2026 vs 1022149/4, which I checked.
- **ON rep 1 adds 2 false objections:** it concludes "(2022+b²) = (a+b)(b+c) là sai" and the same for c. These end results are true.
  - This error comes from the notes. The second step-3 note says the link b(a+b)+c(b+c) = (a+b)(b+c) is false, and the examiner turned that into "the conclusion is false".
  - The note does say that the counterexample "không cho biết đáp số đúng hay sai" (says nothing about whether the answer is right or wrong), but it does not say that the chain's endpoints agree.
- Neither ON judgement calls Q = 1 wrong.

**F2 (notes: steps 2, 3, 4, final).**
- All 4 flag the step-2 rationalisation.
- OFF in both repetitions then states a **false replacement value** (A = 6√14 + 3, then A = 3 + 6√14).
- ON in both repetitions states A = 3, which follows the notes' "≈ 3.000".
- Pairs improved.

**Controls.** All 20 judgements return the same reply (digest `2aaf759e06`): "correct", no issues.

## 8. Clean-control variability

- Control messages are byte-identical across arms, so control "pairs" measure repeat variability only.
- Observed: **0/10 pairs differed**, with 20/20 identical replies and no false objections in either arm.
- The controls are short and clean, so they are a weak test of variability.
- On the long note-bearing lessons, variability within a single arm across repetitions is large. d797 OFF rep 1 and OFF rep 2 reach opposite final-answer judgements (8 vs "12"), and b8e OFF rep 1 and rep 2 share almost no findings.
- Temperature 0 is therefore not deterministic on these inputs. A single-pair difference on d797 or b8e is within the observed noise. The repeated differences (G8 detection in 2/2, F2 value in 2/2, 9b2 step-8 attribution in 2/2) are the more credible effects.

## 9. Spending, reservations, failed calls and cap evidence

**Cap rule** (`BoundedCapGuard`, checked before every provider request, including retries and repairs): task spend (ledger rows of this task's job ids) + pending requests at their byte-based bound + the next request's bound ≤ SGD 1.00.
- A pending request counts at its bound, not at the gateway reservation, because `settle` can charge above the reservation.
- The largest per-request bound was SGD 0.024448.
- A priori, 44 invocations × up to 4 requests × that bound would exceed the cap. The guard therefore enforced the cap dynamically and would have refused and stopped rather than exceed it.

| | Requests | Charged SGD |
|---|---|---|
| OFF | 23 | 0.070679 |
| ON | 25 | 0.107910 |
| of which controls (both arms) | 20 | 0.020252 |
| **Total** | **48** | **0.178589** |

- **Failed calls are included:**
  - The unavailable b8e ON rep 1 cost 0.046509 over 3 requests.
  - The timeout in b8e OFF rep 2 was charged its full 0.016731 reservation.
  - The d797 repair is in its 0.015725.
- **Largest single charge:** 0.017562, below its bound of 0.024448.
- **Peak of (spend before + next bound):** 0.196990 ≤ 1.00.
- **Guard refusals:** 0. Open reservations at the end: 0.
- **Session file:** 0 before → 0.178589 / 48 requests after.
- **Isolated ledger:**
  - 109 → 157 rows; actual 0.351296 → 0.529885 (+0.178589, matching).
  - The 2026-12-01 ledger day spent 0.345230 against the task-scoped ceiling of 1.60. It stayed below the 1.52 warning and 1.55 restricted levels, so the examiner model never changed.
- **Cap respected:** SGD 0.178589 of 1.00 (17.9 %). No extension was requested.

## 10. Did the notes help, harm or prove inconclusive?

**Helped on this familiar set:**
- On lesson-level detection, for one item (G8 in 2/2).
- On attribution of the noted steps (5/12 → 11/11).
- On final-answer status (8/12 → 10/11), mainly F2's correct value.

The overall false-objection rate did not rise (4/12 → 3/11 judgements).

**Harmed:**
- One false objection caused by the notes: G8 rep 1 read "this link is false" as "the conclusion is false", in 1 of 2 repetitions.
- One worsened pair (d797 rep 1). It is not plausibly note-driven, since OFF made the same error in the other repetition.
- ON rep 2 on b8e carried new arithmetic false objections in an area the notes do not cover.

**Inconclusive for any representative claim.** The items are familiar and partly synthetic, the scorer was not blind to the arm, there are 11 pairs, and repeat variability is high.

## 11. Checker, acceptance, rubric and solver stayed frozen

- All 15 frozen hashes (§2) matched before the run, before each repetition, at the end of the run (`frozen_at_end_unchanged: true`) and again after the tests.
- No checker, acceptance, rubric A, solver-prompt, model, routing, temperature, reasoning, retry, token-limit or safeguard change was made.
- Only examiner (`critique`) calls were made. There were no solver, revision, editor, OCR or hint-generation calls.
- `./isolated.sh pytest -q`: **879 passed, 1 deselected**.
- The new runner passes ruff and mypy.

## 12. Running app and historical records untouched

**App fingerprint** (`iso-records/calibration-start/app_fp.sh`, read-only):
- Taken at the start (08:32:07Z), before the live run (08:38:35Z) and at the end (09:03:33Z).
- The three captures are identical except for the timestamp:
  - reloader PID 18152 and server PID 67124, start times unchanged;
  - HEAD `62d480f`, branch `sprint/model-research`;
  - file and config digests, status count and database fingerprint all identical.

**Isolated copy vs the start snapshot** (`diff -rq`, excluding caches and environments):
- No pre-existing file differs.
- The only additions are the task files in §13 and an empty `services/api/var/storage` directory dated 2026-11-30, which predates this task.
- All earlier `iso-records/*` are byte-identical.

**Credentials and environment:**
- The key was injected into the single wrapper process from the app `.env` (read-only), never printed, written or copied.
- The isolated `.env` still has no key and a dead provider URL.
- Ordinary tests still cannot reach the provider (network guard unchanged).

## 13. Artifact locations and focused diff (task additions only)

No tracked file was modified by this task. All additions are new files.

| Path | Lines / size | SHA-256 (prefix) | Purpose |
|---|---|---|---|
| `services/api/scripts/frozen_offon_evaluation.py` | 398 | 93c881669e27cc01 | task runner (schedule, BoundedCapGuard, VerifyingGateway, input verification, evidence) |
| `services/api/tests/test_frozen_offon_evaluation.py` | 82 | 16d6c03ac4983cae | 5 offline tests (schedule, guard, input verification, OFF arm, no reference reads) |
| `isolated-live-offon.sh` | 33 | 87c4cdb81264661 | per-process credential wrapper (diff below) |
| `iso-records/offon-start/` | — | — | start snapshot, start fingerprint, start ledger |
| `iso-records/offon/` (720 KB) | — | — | items, notes, references, manifests, live evidence, scoring |
| `docs/math-agent/math-teacher-frozen-examiner-off-on-report.md` | — | — | this report |

Inside `iso-records/offon/`:
- `items.json` (examiner inputs, SHA-256 4c159386…), `items-resolved.json`, `item-sources.json`, `resolve_items.py`
- `offline_notes.py`, `offline-notes.json`
- `reference/references.json`, `reference/independent_checks.py`, `reference/independent-checks.txt`
- `manifest.json`, `preflight-manifest.json`
- `live/run.log`, `live/results.json` (217effe1…), `live/session.json`, `live/evidence/` (44 files), `live/isolated-ledger-end.txt`
- `show_results.py`, `results-readable.txt`, `evaluation.json`
- `app_fingerprint_prelive.txt`, `app_fingerprint_end.txt`

Wrapper diff against its template (`isolated-live-fresh.sh`):

```diff
-# Fresh real-output evaluation (generation + paired examiner) from the ISOLATED copy, 2026-12-01:
-# services/api/scripts/fresh_algebra_evaluation.py. Same credential handling as ./isolated-live-examiner.sh.
+# Frozen OFF/ON examiner comparison (examiner calls only) from the ISOLATED copy, 2026-12-01:
+# services/api/scripts/frozen_offon_evaluation.py. Same credential handling as ./isolated-live-examiner.sh.
-#   ./isolated-live-fresh.sh generate ... / judge ...
+#   ./isolated-live-offon.sh run --items I --manifest M --out O
-#   - the isolated ledger's daily ceiling is SGD 1.60 (restricted mode from 1.55): just above the session's own
-#     SGD 1.50 allowance, ...
+#   - the isolated ledger's daily ceiling is SGD 1.60 (restricted mode from 1.55), as for the 2026-12-01 fresh run:
+#     the task's own SGD 1.00 cap (BoundedCapGuard) binds first; today's isolated ledger day (Asia/Singapore) had
+#     SGD 0.166641 spent at this task's start, so 0.17 + 1.00 stays below 1.52 and the examiner keeps its model.
-SOCLAAS_API_KEY="$KEY" SOCLAAS_BASE_URL="$URL" exec uv run --frozen python -I scripts/fresh_algebra_evaluation.py "$@"
+SOCLAAS_API_KEY="$KEY" SOCLAAS_BASE_URL="$URL" exec uv run --frozen python -I scripts/frozen_offon_evaluation.py "$@"
```

The runner reuses existing helpers without modifying them:
- `session_usage`, `ledger_rows` and `returned_rounds` from `scripts/fresh_algebra_evaluation.py`;
- `preflight` from `scripts/examiner_live_validation.py`;
- `evidence.Recorder`.

## 14. Recommended next task

Run a **prospective held-out OFF/ON comparison on fresh, never-seen lessons** with this same frozen checker:
- Generate new solver outputs under a separate, explicitly authorised cap.
- Freeze the references before any examiner call.
- Score blind to the arm if possible: hide the arm labels from the scorer.
- Track the G8-type failure (a false link read as a false conclusion) as a predeclared harm metric.

Integration into the running app should wait for that result. No evidence in this report is fresh.
