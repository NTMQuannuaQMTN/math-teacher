# Equality checker: the conditional-witness exception

2026-12-01. This work ran in the isolated copy only, offline: zero provider calls, nothing committed, pushed, merged or deployed, and the running app untouched.

- **Records:** `iso-records/conditional-witness/`.
- **Task baseline:** `iso-records/conditional-witness-start/`.

## 1. Outcome and remaining limitations

**Outcome: the exception is closed.**

- A conditional fact-dependent refutation, one that used the solution's own unproved statements, now meets exactly the same witness standard as any other. **Unread conditions included.**
- This is one change in the shared gate, removing `check_opaque=not check.conditional`. There is no second witness or suppression path.
- When the standard can't be met:
  - the finding is `inconclusive` and non-reportable;
  - its internal contradiction stays in local diagnostics, labelled "NOT validated against every applicable problem condition";
  - any point the decision had found is moved out of `witness` into `search.unvalidated_point`;
  - nothing is presented to the examiner.
- **The reproduction:** "Cho số thực $x$ thỏa mãn $|x|=2$" with "Vì $x^2=1$ …" then "$x^2+1 = 5$" now gives no note on either public path. Before, the note claimed $x=-1$ satisfied every condition.

**Coverage cost, stated plainly.**

- Visible notes across the 122 saved solutions went from **27 to 16**. All 11 removed notes are the conditional Vi-ét findings in A1, W1 and four corpus copies of that lesson.
- There, $x_1, x_2$ are "the roots of $2x^2-7x+4=0$", a condition the checker doesn't read. So no witness can be validated against the problem, even though the internal contradiction (57/4 vs 65/4) is real and still recorded in diagnostics.
- These are the findings that helped the examiner in the 2026-11-30 run. They're gone because of the checker's narrow coverage, not because they were false.

**Remaining limitations**

- **Opacity has no provenance.** Any unread condition blocks a witness, whether it comes from the problem or from the solution's own lines. That is what costs the Vi-ét notes here and the d7977957 refutations earlier. Your spec put an opacity-provenance redesign out of scope for this task.
- **Pure arithmetic and constant differences without facts** remain unconditional and are unaffected.
- **The 4-note cap.** d7977957 has 7 reportable findings with 4 shown, unchanged by this task.
- **One unexplained intermittent failure.** Once during development, a 149-test focused run reported a single failure whose name wasn't captured. The four repeats of that set, the final focused set (178) and the final full suite (874) all passed, and I couldn't reproduce it.
- **A soundness argument, not a proof.** The tests and an unchanged-or-smaller corpus support it; they don't prove general soundness.

## 2. Isolated branch, commit and pre-existing working tree

- **Checkout:** `/Users/qnrj/Code/math-teacher-isolated`, branch `iso/math-checks`, HEAD `62d480f040dcfc3fc5614ce3791cc05eff635ab5`, no remotes. `./isolated.sh check` reports the isolated database (:54339), the dead-loopback provider, no key, and isolated storage.
- **Pre-existing working tree:** 62 uncommitted entries from earlier isolated tasks (checker modules, tests, records), all preserved.
- **Task baseline:** `start-tree.tgz` (SHA `04319086…`), the app fingerprint, the isolated ledger, and `equality_claims.py` SHA `50242ccb…`.

## 3. Reproduction through both public paths

Script: `reproduce.py`, which runs `analyse` and `analyse_bounded`; the two gave identical results before and after.

**Before** (`reproduction-before.txt`):

> NOTE: Bước 2: đẳng thức $x^2+1 = 5$ mâu thuẫn với các đẳng thức chính lời giải đã viết ($x^{2} = 1$ (bước 1); công cụ chưa tự kiểm tra các đẳng thức này) thì vế trái $= 2$, vế phải $= 5$. Nếu các đẳng thức đó đúng thì bước này sai. Ví dụ đã kiểm tra chính xác (mọi điều kiện đã nêu đều thỏa mãn): tại $x = -1$: vế trái $= 2$, vế phải $= 5$.

- **Decision path:** P3, a constant remainder given the facts. Premise: the assertion "$x^2=1$" (bước 1), untrusted. Gate: `check_opaque=False` because the finding was conditional. Search "found" at $x=-1$, verifying only "$x^2 = 1$ (bước 1): $1 = 1$".
- **Valid part:** the internal contradiction. If $x^2 = 1$ then $x^2+1 = 2 \ne 5$.
- **Invalid part:** "mọi điều kiện đã nêu đều thỏa mãn". The problem's $|x| = 2$, unread and so making $x$ opaque, fails at $x=-1$.

**After** (`reproduction-after.txt`):

- No note.
- The check: outcome `inconclusive`, `certified=False`, `reportable=False`, `conditional=True`, witness `{}`.
- why: "no verified witness (incomplete: constraints not fully read: x)".
- `search.outcome = "incomplete"`, and `search.observation` = "internal contradiction with the solution's own unproved statements (conditional): NOT validated against every applicable problem condition; not reported".

## 4. The exception and the shared safeguard

In the fact-dependent witness gate in `_Reader.chain` (`equality_claims.py` l. 1949–1990), the previous version called `_counterexample(..., check_opaque=not check.conditional)`. For a conditional refutation that skipped the unread-condition check, on the reasoning that its note was scoped "if the solution's statements hold".

That reasoning failed in two ways:

- The note also asserted that **every condition holds** at the example.
- The examiner receives it as a rejection of the step under the actual problem.

**The fix:**

- The argument is removed (l. 1966), so the gate's default `check_opaque=True` applies to every fact-dependent refutation.
- The only remaining exemption is the existing one for the "both readings" path: the unknowns of the very equation used as a premise (`root_opaque − represented`). That equation is then represented exactly.
- The failure branch (l. 1976–1986) moves any unvalidated point out of `witness` and labels conditional findings in `search.observation`.
- No other gate, wording or limit changed. Unconditional and conditional findings now share one standard.

## 5. Conditional diagnostics vs reportable, domain-verified findings

| | Reportable finding | Withheld conditional contradiction |
|---|---|---|
| `outcome` / `certified` / `reportable` | `refuted` / `True` / `True` | `inconclusive` / `False` / `False` |
| `search.outcome` | `found`, with `verified` listing every condition checked at the point | `incomplete` (or `none` / `limit`) |
| `witness`, `at_witness` | the verified point and its sides | empty; any decision point goes to `search.unvalidated_point` |
| `search.observation` | absent | "internal contradiction … NOT validated against every applicable problem condition; not reported" |
| `conditional` | `True` for conditional findings (worded "Nếu các đẳng thức đó đúng thì bước này sai", plus the verified example) | `True`, premises `source=assertion`, `trusted=False` |
| Examiner | receives the note | receives nothing |

An unproved assertion never becomes trusted. A conditional finding never becomes unconditional, whether it is reported or withheld.

## 6. Regression tests and exact validation results

`tests/test_equality_conditional_witness.py` has 7 tests, all passing. Exactly the two exception cases fail on the task-start checker; the 5 controls pass on both.

| # | Test | Checks |
|---|---|---|
| 1, 2, 8 | `test_the_reproduction_gives_no_note_and_no_false_witness_on_both_paths` | `analyse` and `analyse_bounded`: no note; the contradiction is found ("constant difference given the stated facts") but withheld, labelled, with no witness; premises untrusted. **Fails on the task-start checker.** |
| 3 | `test_a_conditional_finding_under_an_unresolved_qualifier_is_withheld` | "$x+y=4$, trong đó có một số là số nguyên" with "Vì $xy=3$" then "$x^2+y^2 = 11$": withheld. **Fails on the task-start checker.** |
| 4 | `test_a_conditional_finding_with_a_valid_witness_is_kept_and_stays_conditional` | the same without the qualifier, through `analyse_bounded`: reported, conditional wording, witness with $x+y=4$ and $xy=3$ verified, no observation |
| 5 | `test_an_unconditional_verified_error_is_still_reported` | integer $x$, $2x^2=8$: "$2x^2+1 = x^2+1$" reported "là SAI" with an example |
| 6 | `test_a_true_conditional_step_gives_no_note` | "$x^2+y^2 = 10$" under $xy=3$: `conditional`, never `confirmed`, no note |
| 7 | `test_an_unproved_solution_restriction_neither_strengthens_nor_becomes_trusted` | "Vì $x > 0$" can't exclude $x=-2$; assertion premises stay untrusted |
| 9 | `test_notes_cannot_change_verification_or_acceptance` | a note exists; `acceptance.assess` is unchanged; no `defects` |

**Existing tests updated, each with its reason in a comment:**

- `test_equality_claims.py`:
  - `test_vieta_contradictions_are_found_but_withheld_while_the_roots_are_unread` (l. 91) replaces the old Vi-ét refutation test. It asserts step 3's contradiction is found and withheld, and steps 4 and final are undecided ("contradictory facts").
  - `test_a_conditional_contradiction_with_a_valid_witness_keeps_its_conditional_note` (l. 112): the same lesson with $x_1, x_2$ as plain reals keeps all three conditional notes and their example.
  - `test_bounded_analysis_matches_the_in_process_one` (l. 263) and `test_the_examiner_reads_equality_notes_and_the_rubric_is_unchanged` (l. 296) now include a certain arithmetic error, so that a note exists to compare.
- `test_equality_notes_validation.py` (l. 229–232): the finished 2026-11-30 runner's mechanics test now expects A1's arms to be identical (no notes) and F2's to differ.

**Retained and passing:** the empty integer domain, the denominator and integer-domain reproductions, G8's four findings and corrected control, provenance and circularity, deadline, timeout, cancellation and work limit.

**Results:**

| Check | Result |
|---|---|
| Focused (8 checker and runner files) | 178 passed (`tests-focused.txt`) |
| Full isolated suite | **874 passed, 1 deselected** (live marker), 211 s (`tests-full.txt`) |
| ruff (app, scripts, tests); mypy (app) | clean |
| Saved-solution scan (89 solutions) | 7 notes (was 14: the Vi-ét copies in this subset); median 0.027 s, max 0.473 s; no timeouts |

## 7. Every changed corpus note and internal decision

Files: `dump-before.json`, `dump-after.json`, `notes-diff.txt`, `changed-decisions.txt`.

**Visible examiner notes: 27 → 16** (6 solutions).

| Solutions | Removed notes | Review |
|---|---|---|
| val:A1, val:W1, corpus 22d12138, a41531da, b887d560 | steps 4 and 5 (2 each) | **Justified by the rule, a real coverage loss.** The contradiction with the solution's step-2 values ($A = \tfrac{57}{4}$, not $\tfrac{65}{4}$) is genuine. The previous example $x_{1,2} = \tfrac{7\mp\sqrt{17}}{4}$ does satisfy the premises, and is in fact the true pair of roots. But "$x_1, x_2$ là nghiệm của $2x^2-7x+4=0$" is unread, so the checker can't validate the point against the problem. Step 4 is withheld with its observation. Step 5 is undecided ("contradictory facts") because the withheld step-4 equality is stored as an unverified premise (the established mechanism). |
| corpus 8aee5c0b | final answer "$A = 25$" | Same reason. |

**Internal decisions:** 16 links changed.

- 11 belong to the removed notes above.
- 5 are in corpus 9d5549cb b) step 1, a trial and case-analysis step, unreported before and after:
  - "$P = 8$" is now withheld with an observation;
  - "$a = 0$", "$b = 0$" and "$a^2+c^2 = 4$" are now "contradictory facts";
  - "$P = 4a+c$" is now `conditional`.

  These are cascades of the same rule inside a step that never produced notes.

**Hidden by the 4-note cap:** d7977957 has 7 reportable findings with 4 shown, both before and after. Nothing else is capped.

An unchanged count would not have meant unchanged coverage. Here, coverage fell visibly, and for the stated reason.

## 8. Acceptance, rubric A, solver settings and execution limits unchanged

Byte-identical to the task baseline:

- `acceptance.py`, the orchestrator and critic (rubric A), `solvers/prompts.py`;
- `config/models.json`, `app/config.py` (temperature, retries, token limits), the provider gateway;
- `sandbox.py` (the 4 s deadline, the child process, cancellation), `expr.py`, the modular checker.

The search limits (`MAX_WITNESS_*`, the grid) are untouched. The cache, hints, tutoring, billing and deployment weren't touched. Equality analysis still has no `defects` and changes no verification status or acceptance (test #9).

## 9. Zero provider calls; running app unchanged

- **Zero provider calls.** Only `./isolated.sh` (dead-loopback provider, no `SOCLAAS_API_KEY` in the isolated `.env`) and offline Python were run, with the tests' network guard active. The isolated ledger is identical at start and end: 109 rows, SGD 0.351296, last row 2026-11-30 17:03:09Z.
- **Running app unchanged.** The read-only fingerprint at 07:49:45Z and at 08:03:44Z is identical apart from its timestamp: checkout HEAD, diff and status hashes, `.env` and model configuration hashes, storage, and the app database's ledger and job checksums. Reloader PID 18152 and server PID 67124 are unchanged.
- **Historical records unchanged.** All 224 files under `iso-records/` from the baseline are byte-identical. No experiment was rerun.

## 10. Changed files and focused diff

`iso-records/conditional-witness/focused.diff` (286 lines, SHA `bb8211d8…`), against this task's baseline only:

| File | Change |
|---|---|
| `app/verification/equality_claims.py` (30 changed lines) | docstring (l. 46–58: conditional refutations no longer exempt); gate comment (l. 1955); `check_opaque=not check.conditional` removed (l. 1966); failure branch: unvalidated point moved out of `witness`, conditional `observation` (l. 1976–1986) |
| `tests/test_equality_conditional_witness.py` | new: 7 tests |
| `tests/test_equality_claims.py` | Vi-ét tests rewritten to the new standard (l. 91, 112); two plumbing tests given a certain note to compare (l. 263, 296) |
| `tests/test_equality_notes_validation.py` | historical mechanics test: A1 now without notes, F2 with (l. 229–232) |

## 11. Is this issue closed, and is a small OFF/ON comparison justified?

**Closed.** No conditional or other fact-dependent rejection can now reach the examiner unless its witness is validated against every applicable, readable problem condition. Unread conditions block it, and the withheld contradiction is labelled as unvalidated in diagnostics only.

**A small OFF/ON comparison is sound to run, but I wouldn't pay for it yet.**

- With this standard, the checker's realistic yield on real outputs is low. The fresh-algebra set gave 0 notes before any of these fixes. The one validated benefit, A1/W1, is now withheld, because Vi-ét problems name their roots in words the checker doesn't read.
- A paid run now would mostly produce identical-input controls.

**The specific blocker is coverage, not soundness.** Two offline changes would recover genuine findings without weakening the standard:

1. **Opacity provenance**, so the solution's own unread lines don't block witnesses for the problem's letters.
2. **Reading "$x_1, x_2$ là (hai) nghiệm của phương trình $p(x)=0$"** as the represented condition "$p(x_1) = p(x_2) = 0$, $x_1 \ne x_2$", for polynomial $p$, so Vi-ét lessons can be validated.

Your typed request for this task named the first, but the attached spec excluded it, so it wasn't done here.
