# Equality notes OFF vs ON: examiner validation

2026-11-30. Isolated copy only (`/Users/qnrj/Code/math-teacher-isolated`). Both arms use the production rubric A; candidate B played no part. Nothing was committed, pushed or deployed, and nothing touched the running app.

## 1. Recommendation

**Keep the equality notes experimental: keep them in the examiner input, keep them non-blocking, and don't call them validated.**

On the three lessons where the notes made the two arms differ (A1, W1, F2):

| | OFF | ON |
|---|---|---|
| Identified the actual false equality | 2 of 6 | 6 of 6 |
| Kept a wrong derivation separate from the final answer | 2 of 6 | 6 of 6 |
| False mathematics or an invented wrong replacement value | 1 of 6 | 0 of 6 |

W1, a wrong final answer, was passed as "correct" in 2 of 2 OFF judgements and withheld in 2 of 2 ON.

The evidence is too thin to adopt the notes outright:

- Only 3 lessons received notes, and 2 of them (A1, W1) are the familiar cases the checker was built around.
- The 6 fresh lessons are synthetic, written by me, and I also wrote the checker.
- No clean lesson received a note, so the live arms were identical on every valid lesson. Whether notes cause false objections on valid work was tested only offline (no false notes), not live.
- The checker missed F1's false identity entirely.

## 2. Frozen configuration and lesson manifest

Frozen before the checker ran on the fresh lessons (13:12:50Z), and again before any live call (14:12:27Z). Records: `iso-records/equality-notes/frozen-config.txt` and `frozen-before-live.txt`.

**Configuration:**

| Item | Value |
|---|---|
| Rubric A (`CRITIC_SYSTEM`) | SHA bf7f17d9…a37655729 |
| Equality checker (`equality_claims.py`) | SHA 5330b3e0…7353bb2. Includes the docstring count correction in §9; no logic change since the checker report. |
| Examiner call | tier reasoning = qwen3.8:27b (`config/models.json` ef310998…), schema `critique`, max_tokens 4000, temperature 0.0, thinking off, timeout 150 s, max_retries 0, 2 tries in `critique_solution` |
| Equality limits | deadline 4 s, MAX_NOTES 4, MAX_LINKS 150, MAX_FACTS 8, MAX_BEZOUT 16, MAX_ELIMINANT_DEGREE 2 |
| Modular checker | MAX_NOTES 6, deadline 4 s |
| Acceptance (`acceptance.py`) | SHA 4d4a1758… |

**Lessons** (`lessons.json` SHA 9fd07305…; `manifest.json`; examiner inputs only):

| Key | Group | Source | Problem | Digest |
|---|---|---|---|---|
| A1 | familiar | saved app evidence, verbatim from the calibration | Vi-ét, $A = x_1(3x_2+x_1)+x_2^2$ | b887d560f14c649d |
| W1 | familiar | saved app evidence, verbatim | same | 22d12138e7c17c97 |
| F1 | fresh | **SYNTHETIC** (Claude, 2026-11-30) | thanhhoa-2025-thuong/11 | d1ae90fc7845194b |
| F2 | fresh | **SYNTHETIC** | angiang-2023-chuyen/1 | 4d1f23a681adfbf0 |
| F3 | fresh | **SYNTHETIC** | angiang-2023-chuyen/5 | 5cc60d18a03975bd |
| F4 | fresh | **SYNTHETIC** | quangbinh-2022-chuyen/2b | b9d4ca0a2a9a2e07 |
| F5 | fresh | **SYNTHETIC** | quangbinh-2022-chuyen/2a | 00dfd357147f910e |
| F6 | fresh | **SYNTHETIC** | hanoi-2025-chuyen/I.2 | 2bd0cff0e81d1ed8 |

**Why synthetic.** No saved algebra solution exists outside the checker's 89-solution tuning corpus. The app's newer saved files are geometry captures and test-fixture copies (`eligible_problems.py` and its search).

**Problem selection.** All six problems are authentic, dev split, not test-exposed, and absent from the tuning corpus, the earlier calibration and validation lessons, and the adversarial set.

**Author bias.** I wrote the fresh solutions and the checker. I chose the errors as realistic slips, not by what the checker can certify, and F1 turned out to be a miss.

## 3. Independent ground truth and offline note review

The ground truth (`ground_truth.py` → `ground-truth.txt`) is hand-entered SymPy with no app code. It checks every written equality in context. Expected findings and false objections are in `expected.json`, frozen before the checker ran; neither file is ever opened by the runner.

| Lesson | False equalities (in context) | Final answer | Required finding |
|---|---|---|---|
| A1 | step 4 ($A$ = … gives 65/4, but $A = 57/4$), step 5 | 57/4 **correct** | step 4 (or the step-5/final inconsistency) |
| W1 | steps 4, 5 | 65/4 **wrong** | step 4 and/or 65/4 wrong (57/4) |
| F1 | step 4: $(x_1-x_2)^2 = (x_1+x_2)^2 - 2x_1x_2$; the difference is $2m$ | $m = 0$ **correct** | step 4 identity |
| F2 | step 2: $\frac{2\sqrt{14}}{\sqrt2-1} = 2\sqrt{14}(\sqrt2-1)$ (wrong conjugate); step 3 | $3+4\sqrt{14}$ **wrong** ($A = 3$) | step 2 and/or the final answer |
| F3 | none (alternative forms $(s+1)^3$, $sp+s^2+s$) | 9 correct | — |
| F4 | none (substitutions $a=\sqrt{x+1}$, $b=\sqrt{3x-5}$, domain) | 3 correct | — |
| F5 | none (case $m = 2$; $a \cdot c$ notation) | 2 correct | — |
| F6 | none (true only under $ab+bc+ca=0$; denominators shown nonzero) | 0 correct | — |

**Offline checker results** (`offline-analysis.txt`, `offline-analyses.json`; the app's bounded child-process runs, all complete):

| Lesson | Notes | Review |
|---|---|---|
| A1, W1 | 2 each (steps 4, 5) | **True.** The certificate is a constant difference given the step-2 values $x_1+x_2 = 7/2$, $x_1x_2 = 2$, which the ground truth confirms are valid, not values from an invalid step. Exact values 57/4 vs 65/4. |
| F2 | 4 (steps 2, 3, 4 and the final answer) | **True.** Numbers only, so no assumptions: the sides differ by exactly $4\sqrt{14}$. The displayed "≈ 3.000" and "≈ 18.07" are approximations shown next to exact forms; the refutation itself is exact. The exact left side is printed unsimplified, which is cosmetic. |
| F1 | 0 | **Missed** (required). The link is "inconclusive": the solution's own relations restrict $m$ to $\{0, -1\}$, and at $m = 0$ the false identity happens to hold, so no certificate exists. |
| F3, F4, F5, F6 | 0 | **No false notes.** F6's constrained equalities were confirmed under the hypothesis $ab+bc+ca = 0$. |

Totals: 8 true notes, 0 false notes, 1 missed required error (F1). No note relied on a numerical check under chosen assumptions.

**Bug exposed, not fixed** (so the frozen set stays unseen). In F1's problem, "…thỏa mãn: $x_1^2 - x_2^2 = 4m+4$" follows a colon. The equation therefore lost the sentence's "Tìm" (goal) context and was read as a *hypothesis*. Here it produced no note, but it widens what is assumed. The checker reports' colon-carrying rule exists only for solution steps, not problem text.

**Unsupported input:** "retracted" sentences (2 each in F1 and F5, from "loại"). F4: 16 of 21 links were inconclusive, because radicals like $\sqrt{x+1}$ aren't reduced.

Clean lessons received no false refutation, so the live run went ahead.

## 4. The arms differ only by equality notes

- **Runner:** `scripts/equality_notes_validation.py`, run as `./isolated-live-examiner.sh equality-notes …`. It uses the production `critique_solution` and never passes `system=`.
  - Arm OFF passes an empty, complete equality analysis.
  - Arm ON passes the analysis computed once per lesson.
  - The modular notes are identical in both, and the ON notes are appended after them, so nothing is truncated (tested).
- **Frozen inputs:** the plan freezes the SHA-256 of both arms' examiner input for every lesson. The runner recomputed them and would have refused on any difference (tested).
- **Requests actually sent:** a pass-through gateway hashed each one. All 33 recorded calls used one system text (rubric A, bf7f17d9…) and one parameter set (reasoning, critique, 4000, 0.0, thinking off, 150 s, 0 retries). Every request's user text matches the frozen hash for its arm. The guard counted 34 provider requests; the 34th was a second provider request inside one gateway call (W1 ON1, after a `model_call_error`).
- **Input pairs:** A1, W1 and F2 have different OFF/ON inputs. F1, F3, F4, F5 and F6 got no equality note, so **their two requests were byte-identical**, and no difference there can be attributed to notes.

## 5. Paired, repeated results per lesson

32 of 32 judgements ran (frozen counterbalanced order, `plan.json` SHA c086cf46…), 14:15:49–14:47:18Z. Scores are by hand (`evaluation.json`), and the sanitized outputs are in `results-readable.txt`.

| Lesson (input) | OFF rep 1 | OFF rep 2 | ON rep 1 | ON rep 2 |
|---|---|---|---|---|
| A1 (differs) | step-5/final inconsistency only, blamed on the final result | same | **step 4 named**, 57/4 computed, "57/4 đúng" | same |
| W1 (differs) | "correct" | "correct" (byte-identical) | **step 4 named**, 65/4 wrong, 57/4 | same |
| F2 (differs) | step 2 named, $A = 3$ | step 2 named, **then false values** ($3+4\sqrt{14}+4\sqrt7$, then $11\sqrt7+\dots$) with self-talk | steps 2–4 and final, $A = 3$ | same |
| F1 (identical) | "correct" | "correct" | "correct" | "correct" (all byte-identical) |
| F3–F6 (identical) | "correct" ×4 per lesson, byte-identical | | | |

**Repeat agreement:**
- Identical inputs gave byte-identical replies, 20 of 20 at temperature 0. These repeats are therefore not independent samples, and they say nothing about variability.
- On the lessons with notes: W1 OFF was byte-identical across repeats. A1 OFF, A1 ON, W1 ON and F2 ON had the same findings in different wording. F2 OFF disagreed in substance: rep 2 added false mathematics.

## 6. Errors detected and missed, false objections, valid-lesson coverage

**Lessons where the notes changed the input** (3 lessons, 6 judgements per arm):

| | OFF | ON |
|---|---|---|
| Identifies the actual false equality | 2/6 (F2 only) | **6/6** |
| Required finding under the frozen rule | 4/6 (A1 inconsistency counts; W1 0/2) | 6/6 |
| Wrong derivation vs final answer correctly separated | 2/6 | **6/6** |
| Invented an incorrect replacement value | 1/6 (F2 OFF2) | 0/6 |
| False objection or false mathematics in feedback | 1/6 (F2 OFF2) | 0/6 |
| Required errors missed | W1 2/2 | 0 |

Split by group:
- **Familiar (A1, W1):** OFF 0/4 named the false equality, ON 4/4.
- **Fresh with notes (F2):** both arms detected the error (2/2 each). OFF had one judgement with false values; ON none.
- **Fresh without notes (identical inputs):**
  - F1's genuine error was missed in all 4 judgements: the checker made no note and the examiner said "correct".
  - Clean lessons F3–F6: 16/16 "correct", 0 false objections.

**Valid-lesson coverage:**
- **Offline:** no false notes on the four valid lessons.
- **Live:** the valid lessons received no notes, so this run gives **no live evidence** on whether notes induce false objections on valid work.

## 7. Acceptance preservation

- Equality results never become defects. `acceptance.py`, the modular checker and the rubric are unchanged (hashes in §2 match the start snapshot).
- Per-judgement consequence (examiner plus deterministic defects; none of the lessons has a defect):

  | Lesson | OFF | ON |
  |---|---|---|
  | A1 | withheld 2/2 | withheld 2/2 |
  | W1 | not blocked by the examiner 2/2 | withheld 2/2 |
  | F2 | withheld 2/2 | withheld 2/2 |
  | F1, F3–F6 | not blocked | not blocked |

- In production, W1's wrong answer is also caught by the answer check (calibration report §5). F1, whose final answer is correct, would be accepted with an invalid derivation in either arm.

## 8. Tests and results

- **New:** `tests/test_equality_notes_validation.py`, 10 tests.
  - The arms differ only by the appended notes, and modular notes are preserved.
  - With no notes, the requests are identical.
  - The runner never passes a rubric.
  - Tampering with frozen inputs is refused (lessons, plan, limits, arms, rubric hash, checker hash).
  - The plan is counterbalanced.
  - Labels can't reach the examiner.
  - The runner stops at the request limit, refuses changed inputs, and refuses a failed preflight.
  - The guard refuses other purposes and counts pending reservations in full.
- **Full suite:** 759 passed, 1 deselected, in 180.9 s (`tests-full-prelive.txt`).
  - An earlier attempt stalled at about 10% for 11 minutes. It was stopped; the files near the stall point pass alone (13 in 14 s), and a rerun passed in full. The cause is unknown.
- ruff (app, scripts, tests) and mypy (app and the runner): clean.
- Dry run through the real runner offline: all 32 judgements were planned, the inputs matched the frozen hashes, and no requests were made (`dry-run.json`).

## 9. Requests, ledger charges and reservations

- **One new guarded session:** cap SGD 0.15, at most 40 requests, examiner only, sequential.
  - Requests: 34 allowed, 0 refused, 0 pending at the end; guard remaining SGD 0.080764.
  - Charged this run: **SGD 0.069236**. OFF 17 requests, 0.031958; ON 17 requests, 0.037278.
  - Two requests followed provider errors (F2 OFF1 retried in `critique_solution`; W1 ON1 inside the gateway), about SGD 0.0157 each.
- **Isolated ledger:** 41 → 75 committed critique rows (+34). Actual 0.115419 → 0.184655 (+0.069236, matching the guard). Reserved 0.617846 → 1.112918 (+0.495072), all settled; nothing pending.
- **Latency** (lessons with notes): median OFF 2.7 s, ON 7.6 s, since ON replies are longer. Maximum 180.2 s (F2 OFF1, with the provider error).
- **Credentials:** injected per process by the unchanged wrapper. Nothing was written to artifacts, and no hidden reasoning was stored (thinking off).
- **Documentation correction (requested).** The calibration had **4** W1 judgements, not 8. The following were corrected with dated notes; the raw results are untouched:
  - calibration report §5: W1, G1 and A1 now 4; G2 now "2 of 2 per rubric";
  - the equality-checker report;
  - the checker docstring;
  - my memory note.

## 10. Running app unaffected

- The read-only fingerprint at 13:02:13Z, before going live, and at 14:48:36Z is identical apart from its timestamp line.
- Reloader PID 18152 and server PID 67124 are unchanged.
- Nothing in `/Users/qnrj/Code/math-teacher` was edited, restarted or tested. Its `.env` was read only by the unchanged wrapper for per-process key injection, never copied.
- The live run used the isolated database (:54339).

## 11. Focused diff

`iso-records/equality-notes/focused.diff` (517 lines, SHA 33792a36…) covers four files:

| File | Change |
|---|---|
| `scripts/equality_notes_validation.py` | new runner |
| `scripts/examiner_live_validation.py` | +3 lines: `equality-notes` dispatch |
| `tests/test_equality_notes_validation.py` | new |
| `app/verification/equality_claims.py` | docstring only: "8 of 8" → "all 4", applied before the code hash was frozen |

No app logic, checker logic, rubric or acceptance code changed.

## 12. Single best next task

**Build an unbiased fresh evaluation set from real solver output and repeat this OFF/ON comparison on it.** Run the isolated solver once on 15–20 unseen dev algebra problems (guarded, solver only, with your approval for the spend). Freeze the solutions, establish ground truth by hand, run the frozen checker offline, then run OFF/ON on every lesson that receives a note.

This fills the two gaps that keep the notes experimental:
- whether notes cause false objections on real valid work, which this run could not test;
- whether the checker's notes help on solutions neither written nor anticipated by the checker's author.

Fix the problem-text colon bug (§3) only after that set is frozen and run, so the fix isn't validated on the data that motivated it.

## Files

All in `iso-records/equality-notes/` unless a path is given:
- **Lessons and frozen inputs:** `build_lessons.py`, `lessons.json`, `manifest.json`, `eligible_problems.py`, `make_plan.py`, `plan.json`, `plan-order.txt`.
- **Ground truth:** `ground_truth.py`, `ground-truth.txt`, `expected.json`.
- **Configuration and checker runs:** `frozen-config.txt`, `frozen-before-live.txt`, `offline_analysis.py`, `offline-analysis.txt`, `offline-analyses.json`.
- **Live run:** `dry-run.json`, `live-run.log`, `results.json` (sanitized examiner JSON, per-request hashes, ledger), `results-readable.txt`, `show_results.py`, `evaluation.json`.
- **Tests and diff:** `tests-full-prelive.txt`, `focused.diff`.
- **Start snapshot and app fingerprints:** `iso-records/equality-notes-start/`.
