# Equality checker: verified witnesses for fact-dependent refutations

2026-12-01. This work ran in the isolated copy only, offline: zero provider calls, nothing committed, pushed, merged or deployed, and the running app untouched.

- **Records:** `iso-records/domain-witness/`.
- **Task baseline:** `iso-records/domain-witness-start/`.

## 1. Outcome and remaining limitations

**Outcome**

- **The reproduced defect is fixed on both public paths.** "Cho số nguyên $x$ thỏa mãn $2x^2=1$" with "$2x^2+1 = x^2+1$" now ends `inconclusive` with no note, in-process and in the killable child process alike.
- **Every fact-dependent route to a certain error now requires an exact witness.** That covers stated values, a constant remainder modulo the facts, the values the facts fix, and the problem equation's solutions. A note is issued only if the witness assigns every letter of every applicable condition, and all of these are verified exactly:
  - the trusted facts and restrictions in scope, including disconnected ones;
  - the premises the refutation used;
  - the original written denominator and radical guards;
  - integer domains;
  - the two sides are finite reals that differ.

  Seeds are the exact points the decision itself found, which may be algebraic (e.g. $x=\sqrt2$); the existing bounded grid fills in the other letters.
- **Corpus effect.** Visible notes stayed at 27 across the 122 saved solutions. Six conditional Vi-ét notes now carry a verified example, $x_{1,2} = \tfrac{7\mp\sqrt{17}}{4}$. Two genuine but capped refutations, plus several unreported internal decisions, became inconclusive (§8).

**Remaining limitations** (passing tests and an unchanged corpus are not a proof of soundness)

- **Constant differences without facts are unconditional and unchanged.** This covers "$(x+1)^2 = x^2+2x+2$" and pure arithmetic. They aren't witness-checked against the problem's conditions; a step that asserts a false identity is reported even if the problem's own conditions happen to be infeasible. This was a deliberate scope decision.
- **Conditional refutations ignore unread conditions on their letters.** A conditional refutation is one that rests on the solution's unproved statements. Its note is scoped "Nếu các đẳng thức đó đúng thì bước này sai", and the witness checks its premises plus every supported condition. Unread conditions on its letters (e.g. "$x_1, x_2$ are roots of …") are not claimed, so they don't block it. **This judgement call is open for your review** (§5).
- **Opacity doesn't record where it came from.** A letter marked unread by the *solution's* own lines blocks witnesses exactly as a problem-level unread condition does. This withheld two genuine refutations in one corpus lesson (§8). It's sound but costs coverage.
- **The witness search is bounded.** Rational grid; exact real roots of degree ≤ 4; 6 letters, 8 premises, 120 candidates, 400 verifications. A feasible problem whose only real points lie off these bounds (e.g. $a^2+b^2=3$) gives "no witness", and the refutation is suppressed. That says nothing about whether the claim is correct or the hypotheses inconsistent.
- **Checking every applicable condition can push problems with many letters over the 6-letter bound.** The result is inconclusive.
- **Not validated live.**

## 2. Isolated branch, commit and pre-existing working tree

- **Checkout:** `/Users/qnrj/Code/math-teacher-isolated`, branch `iso/math-checks`, HEAD `62d480f040dcfc3fc5614ce3791cc05eff635ab5`, no remotes. `./isolated.sh check` reports the isolated database (:54339), the dead-loopback provider, no key, and isolated storage.
- **Pre-existing working tree:** 60 uncommitted entries from earlier isolated tasks, all preserved, including the modified `critic.py`, `orchestrator.py`, `acceptance.py`, `expr.py`, `sandbox.py`, the provider files, the equality and modular checker modules, and `iso-records/`.
- **Task baseline:** `iso-records/domain-witness-start/start-tree.tgz` (SHA `4520e477…`), the app fingerprint, the isolated ledger, and the code hashes (`equality_claims.py` `cbb7da47…`, `expr.py` `cae16eea…`).
- **This task changed** only `equality_claims.py` and three test files (§11).

## 3. Reproduction through both public paths

Script: `reproduce.py`. Problem: "Cho số nguyên $x$ thỏa mãn $2x^2=1$. Rút gọn biểu thức." Step: "Ta có $2x^2+1 = x^2+1$."

**Before** (`reproduction-before.txt`), identical for `analyse` and `analyse_bounded`:

> NOTE: Bước 1: đẳng thức $2x^2+1 = x^2+1$ là SAI: với $2 x^{2} = 1$ (đề bài) thì vế trái $= 2$, vế phải $= \frac{3}{2}$.

- Decision path P3 (below): the difference $x^2$ reduces modulo $2x^2-1$ to the constant $\tfrac12$.
- Result: `refuted`, `certified=True`, detail "constant difference given the stated facts", no witness, no search.

**After** (`reproduction-after.txt`), identical for both paths:

- No note: `inconclusive`, `certified=False`, `reportable=False`.
- why: "no verified witness (none: no verified point on the search grid)".
- search: purpose "witness for a fact-dependent refutation". Seeds $\pm\tfrac{1}{\sqrt2}$ are rejected because $x$ must be an integer, and no grid point satisfies $2x^2=1$.
- The difference and the side values stay in the diagnostics.

## 4. Audit of every fact-dependent rejection path

| # | Path (`_Decider.decide`, `equality_claims.py`) | Uses facts | Before | After |
|---|---|---|---|---|
| P0 | numbers only (`detail="numbers"`) | no | unconditional arithmetic | unchanged |
| P1 | stated values substituted, then compared (`"stated values"`, ~l. 826) | yes | reported with no domain check: a hypothesis forcing $x=\tfrac12$ for an integer $x$ still gave "SAI" | **witness required**; seed = the stated values |
| P2 | constant difference with no facts (~l. 852) | no | unconditional identity reasoning | unchanged (limitation, §1) |
| P3 | Gröbner remainder a nonzero constant (`"constant difference given the stated facts"`, l. 888) | yes | **the reproduced bug**: no feasibility check at all | **witness required**; seeds = the facts' finitely many points (domain-filtered) when zero-dimensional, else the grid |
| P4 | false at every value the facts fix (`_at_points`, `"false at all … values"`) | yes | points filtered by trusted restrictions (previous task), but disconnected conditions and unfixed letters were not checked | **witness required**; seeds = the false valid points |
| P5 | "both readings": not an identity and false at every solution of the problem's equation | yes (equations) | the same filter as P4 | **witness required**; the equation is a premise, so its own unknowns aren't treated as unread |
| P6 | counterexample search for asserted transformations | yes | verified, but only over *connected* conditions | now also requires **all** trusted facts and restrictions, disconnected ones included |
| — | contradictory facts (Gröbner basis = 1) | yes | `inconclusive` | unchanged: an independently established inconsistency; produces no note |
| — | values of a letter, definitions, trial points, goals, retractions, conditions | — | never reported | unchanged; the gate applies only to links that would otherwise be reported |

Every refutation that passes the earlier reporting gates goes through one gate (`equality_claims.py` l. 1949 onward) before it can be reported. The gate applies when the outcome is `refuted`, the decision used facts, and the detail isn't "numbers".

## 5. Witness verification rules, provenance and bounded execution

**What the witness must satisfy** (`_counterexample` l. 1256, `_verify_point` l. 1199):

- **Every letter of every applicable condition is assigned.** "Applicable" means all trusted facts in scope (problem hypotheses, substitutions, the active case), whether or not they share a letter with the claim. It also includes the premises the refutation used, which may be unproved assertions, so that a conditional finding is non-vacuous, and the solution's other equalities that share letters with the claim. A partial assignment is never accepted (`set(point) == variables`).
- **Restrictions:**
  - all trusted ones (problem hypotheses and domains, case, the claim's guards, substitutions), connected or not;
  - untrusted ones (solution assertions, sentence pre-pass) only when connected. They may only *shrink* the search; they never exclude points from a certificate (previous task's `_in_domain`).
- **Guards:** the claim's original written guards, including those lost to simplification (domain-guard task), and every denominator and radicand appearing in the claim, the premises and the restrictions.
- **Integer domains:** all stated ones; a coordinate must be an integer.
- **Exactness:** coordinates are rational, or exact real algebraic numbers when they come from the decision's own fixed points (`_exact_real`: no floats, no $i$, real). Equalities need an exact zero; signs are decided at 50 digits after an exact zero test; both sides must be finite reals and differ.
- **Unread conditions** (opaque letters) give `incomplete`, with two exceptions:
  - **conditional** refutations, whose note claims only "if the solution's statements hold", don't count them;
  - for P5, the unknowns of the very equation used as a premise are represented exactly. This is `root_opaque`, l. 742; roots named elsewhere ($x_1, x_2$) stay opaque.

**Provenance.**

- Unproved assertions stay `source=assertion` and are never trusted. Solution-created restrictions never exclude points.
- Conditional findings keep their conditional wording and now also cite their example.
- Findings that fail the gate become `inconclusive`. As before, an undecided assertion is then stored only as an *unverified* premise, so whatever uses it later is conditional.

**Evidence and wording.**

- Each gated check stores `search` with: purpose, outcome, detail, the point, every condition verified there with its value, and the premises and restrictions with their provenance. The witness and its side values are also on the check.
- The note appends: "Ví dụ đã kiểm tra chính xác (mọi điều kiện đã nêu đều thỏa mãn): tại … : vế trái = …, vế phải = …". It is one example, never presented as checking every value.

**Bounded execution.** These are the existing limits, none raised: grid, roots of degree ≤ 4, 6 letters, 8 premises, 120 candidates, 400 verifications. The 4 s deadline in the killable child is unchanged (`sandbox.py` byte-identical), and timeout and cancellation behave as before (tests below).

## 6. Representative examples

| Problem / step | Result |
|---|---|
| "Cho số nguyên $x$ thỏa mãn $2x^2 = 8$." / "$2x^2+1 = x^2+1$" | **Reported**: "là SAI … vế trái = 9, vế phải = 5. Ví dụ đã kiểm tra chính xác …: tại $x = 2$ …" (integer, $2x^2=8$ verified) |
| "Cho số thực dương $x$ thỏa mãn $x^2 = 2$." / "$x^2 + x = 2$" | **Reported**, witness $x=\sqrt2$ (exact algebraic) |
| "Cho số thực dương $x$ thỏa mãn $x^2 = 4$." / "$x^2 + x = 2$" | **Reported**, witness $x=2$; $x=-2$, where the step holds, is excluded by the problem's positivity |
| same without "dương" | no note (true at $x=-2$) |
| same plus the solution's own "Vì $x > 0$" | no note: an unproved restriction never strengthens |
| "$x, y$ thỏa mãn $x^2 = 4$ và $x+y^2 = 7$" / "$x^2+1 = 4$" | **Reported**, witness $(x,y)=(-2,3)$, both conditions verified ($x=2$ would need $y=\sqrt5$, which the bounded search doesn't produce) |
| "… $x+y^2 = -10$" or a disconnected "$z^2 = -1$" | no note: no real point satisfies every condition |
| "Cho số nguyên dương $x$ thỏa mãn $2x = 6$." / "$x^2 + x = 10$" | **Reported**, witness $x=3$ (stated value, sides 12 and 10) |
| "Cho số nguyên dương $x$ thỏa mãn $2x = 1$." / same step | no note: the stated value $\tfrac12$ isn't a valid point |
| Vi-ét A1 step 4 (conditional) | **Reported** as before, plus the example $x_{1,2} = \tfrac{7\mp\sqrt{17}}{4}$ (sum $\tfrac72$, product 2 verified) |
| True steps ("$2x^2+1 = x^2+5$" under $2x^2=8$; "$x^2+x = 6$" with $x>0$, $x^2=4$; "$4x^2 = 2$" under the empty domain) | no note |

## 7. Exact checks run and their results

| Check | Result |
|---|---|
| `tests/test_equality_domain_witness.py` (new, 18 cases; representative cases through `analyse_bounded`) | 18 passed. On the task-start checker: **13 failed**, 5 passed (the true-step controls and the untrusted-restriction case, already fixed by the previous task). |
| Focused: witness, domain-guard, provenance, claims, problem-context, both validation-runner suites | 170 passed (`tests-focused.txt`) |
| Kept and passing | both domain-guard reproductions; G8's four findings and corrected control; provenance, circularity and conditional tests; deadline, timeout, cancellation and work-limit tests; "notes never change verification or acceptance" |
| Full isolated suite | **866 passed, 1 deselected** (live marker) in 192 s (`tests-full.txt`) |
| ruff (app, scripts, tests); mypy (app) | clean |
| Saved-solution scan (89 solutions) | 14 notes, unchanged; median 0.026 s, max 0.453 s per solution; no timeouts (`scan-after-detail.txt`) |

**Existing tests updated, each with its reason in a comment:**

- `test_equality_provenance.py`: the conditional "$ab=3$" example is now correctly suppressed, because $a+b=2$, $ab=3$ has no real solution. A consistent "$ab=-3$" example keeps the note and has a witness.
- `test_equality_claims.py`: the Vi-ét note now ends with its verified example.

## 8. Every changed corpus note and material decision

The corpus is the same 122 solutions: 89 saved, 8 validation, 7 fresh, 18 adversarial. Files: `dump-before.json`, `dump-after.json`, `notes-diff.txt`, `changed-decisions.txt`, `certificates.json` (20 reported with a verified witness, 9 suppressed).

**Notes: 27 before, 27 after.** Six solutions changed text only.

| Solutions | Before → after | Review |
|---|---|---|
| val:A1, val:W1, corpus 22d12138, a41531da, b887d560 (steps 4, 5), 8aee5c0b (final answer) | the same conditional note, plus "Ví dụ đã kiểm tra chính xác … tại $x_1 = \tfrac74 - \tfrac{\sqrt{17}}4$, $x_2 = \tfrac74 + \tfrac{\sqrt{17}}4$ …" | **Justified.** Sum $\tfrac72$ and product $\tfrac{49-17}{16} = 2$ were verified exactly, so the premises are satisfiable and the conditional claim isn't vacuous. |

**Material internal decisions** (29 changed links in total; full list in `changed-decisions.txt`):

| Solution / link | Before → after | Review |
|---|---|---|
| corpus d7977957 steps 15 and 19, "$xyz=-16$" | refuted, reportable (hidden by the 4-note cap) → `inconclusive` | **A genuine error withheld.** The hypothesis gives $xyz = 16$, and it's satisfiable, e.g. at $(0,2,4)$. The witness is blocked because $a,b,c$ are opaque from the *solution's* own unread lines. Conservative; no visible note changed. Fixing it needs opacity with provenance (§12). |
| d7977957 step 19, "$xy+yz+zx = …$" | confirmed → conditional | Follows from the above: the false "$xyz=-16$" is now stored as an unverified assertion. |
| adv right-answer-wrong-factorization step 1 (P5) | reported → reported, now with a witness | $x=2$, a root: sides 0 and 20. Justified. |
| 9d5549cb b) step 1 (a long trial and case-analysis step): 13 named values ("$P = 8$", "$P = 2$", "$P = 4a+4b$", …) | various → some gained witnesses, others `inconclusive` | Unreported before and after (trial step). The changes come from witnesses on its named values and from undecided values now stored as unverified premises. No effect on any note. |
| fresh G4 step 38, "$u = 9$" ×2 (trial values) | refuted → `inconclusive` | Unreported before and after (trial). Justified: no witness satisfies the step's own facts. |

No note was added. None was removed in the visible notes: the two withheld refutations had been displaced by the cap.

## 9. Acceptance and solver settings unchanged

Byte-identical to the task baseline:

- `acceptance.py`, the orchestrator and critic (rubric A), `solvers/prompts.py`;
- `config/models.json`, `app/config.py` (retries, token limits, budgets), the provider gateway;
- `sandbox.py` (deadline and child process), `expr.py`, the modular checker.

The cache, hints, tutoring, billing and infrastructure weren't touched. Equality analysis still has no `defects` and changes no verification status or acceptance, and its tests pass.

## 10. Zero provider calls; running app unchanged

- **Zero provider calls.** Only `./isolated.sh` (dead-loopback provider, no `SOCLAAS_API_KEY` in the isolated `.env`) and offline Python were run, and the tests' network guard is unchanged. The isolated ledger is identical at start and end: 109 rows, SGD 0.351296, last row 2026-11-30 17:03:09Z.
- **Running app unchanged.** The read-only fingerprint at start (02:37:08Z) and end (07:23:09Z) is identical apart from its timestamp: checkout HEAD, diff and status hashes, `.env` and model configuration hashes, storage, and the app database's ledger and job checksums. Reloader PID 18152 and server PID 67124 are unchanged.
- **Historical records unchanged.** All 207 files under `iso-records/` from the baseline are byte-identical. No historical experiment was rerun.

## 11. Changed files and focused diff

`iso-records/domain-witness/focused.diff` (634 lines, SHA `52df1d00…`), against this task's baseline only:

| File | Change (line references in the current file) |
|---|---|
| `app/verification/equality_claims.py` (262 changed lines) | Docstring "WITNESSES…" (l. 46). `_Scope.root_opaque` (l. 742). `_Decision.seeds` (l. 764). Seeds on P1, P3 (l. 888) and P4/P5. `_Decider._solutions` and `_seeds` (l. 983, 1002). `_exact_real` (l. 1193). `_verify_point` with exact algebraic coordinates (l. 1199). `_real_roots` (l. 1238). `_counterexample` with seeds, mandatory conditions and dynamic solving order (l. 1256). The fact-dependent witness gate in `chain()` (l. 1949). `_value_tex` (l. 2031). Witness example in notes (l. 2129). |
| `tests/test_equality_domain_witness.py` | new: 18 cases |
| `tests/test_equality_provenance.py` | conditional example made consistent (and the vacuous one asserted suppressed) |
| `tests/test_equality_claims.py` | the Vi-ét note asserts its verified example |

## 12. Ready for a small examiner comparison?

**Yes, for a small, guarded OFF/ON comparison.** Every reportable certain error now comes from one of three sources, each verified against the original domains, the trusted conditions and the premises:

- pure arithmetic or an unconditional identity;
- a verified counterexample;
- a fact-dependent certificate with an exact witness.

Conditional findings are worded as conditional and carry a witness of their premises.

**Remaining blockers, to know before spending:**

1. **Coverage.** Notes will remain rare on real outputs. The fresh set produced 0 notes before this work, and the stricter witness rules can only remove more. Size the set so the ON arm gets note-bearing lessons (≥ 12–16 problems).
2. **Opacity without provenance.** The solution's own unread lines block witnesses for problem letters (d7977957). This is a coverage cost, not a soundness one. Tracking whether opacity came from the problem or the solution would recover such genuine findings, and is the most useful offline change before a larger run.
3. **Your decision on conditional findings** (§1, §5): whether a finding scoped to "if the solution's statements hold" may ignore unread problem conditions on its letters. This is what keeps the A1/W1 notes, the validated case from 2026-11-30.
