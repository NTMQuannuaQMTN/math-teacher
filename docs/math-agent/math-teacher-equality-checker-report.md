# Deterministic equality checker: report

2026-11-30. Isolated copy (`/Users/qnrj/Code/math-teacher-isolated`). Nothing was committed or applied to the running app, and no provider was called.

## 1. Summary

The new module `app/verification/equality_claims.py` checks every equality written in a solution's steps exactly with SymPy. It sends certain refutations to the examiner as tool notes, through the same channel and the same kind of bounded child process as the modular checker. **Acceptance is unchanged**: equality results never become defects.

- **Dev lessons.** It catches the false algebraic equality that the examiner missed in the calibration: W1 was called "correct" in all 4 of its judgements, and none of A1's 4 judgements named the step-4 equality. The note gives the exact values: $A = 57/4$, not $65/4$.
- **Development corpus.** Across 89 saved solutions and 1,848 equality links, it reports **13 links in 7 solutions. I checked every one by hand, and all 13 are genuine errors.** The corpus is a development set: most of the reading rules were added after looking at its false positives (first version: 176 reports, mostly wrong), so this precision is optimistic.
- **Adversarial set.** On the 18 synthetic adversarial solutions it gives no false note. It catches the wrong factorization, but only after I added the rule for that case.
- **Latency.** A median of 92 ms and a maximum of 210 ms per attempt (deadline 4 s). Tests: 749 passed, ruff and mypy clean.

Not yet measured: whether the notes change the examiner's verdicts. That needs a small live run (§8).

## 2. What it reads and decides

The module docstring has the full rules. In short:

- **Chains.** Every `M0 = M1 = …` in the steps and the final answer. Rows of `cases`/`aligned` are split; congruence, divisibility and set rows are left to the modular checker. Members go through a small LaTeX lexer into the existing whitelisted parser (`app/tools/expr.py`), so model text is never evaluated as code. Anything ambiguous makes the member unreadable rather than guessed:
  - decimal or grouped numbers ("2,25", "1.000", "2.3");
  - absolute values, factorials, sums;
  - angles and degrees;
  - two capitals in a row (geometry);
  - functions the text does not define.
- **Names.** `A = …` in the problem, a new letter after "Đặt/Gọi", and `P(x) = …` are substituted, so a later `A = e` is checked against what A is. A letter already in use is never redefined.
- **Facts.** What the solution asserts (for example the Vi-ét values) and the problem's hypotheses ("Cho $a+b+c=0$"). Some facts hold only inside their own step:
  - case conditions;
  - premises before ⇒;
  - the value of a letter;
  - claimed values of a quantity that depends on free variables, such as "$P = 8$" at a minimum.
- **How a link is decided.** It is certain in five situations:

  | Situation | Example |
  |---|---|
  | numbers only | $8 - 12 + 6 + 1 - 3 + 1 - 1 = 2$ |
  | the sides always differ by the same nonzero number | $(x+1)^2 = x^2 + 2x + 2$ |
  | the stated facts reduce the difference to a nonzero constant (Gröbner basis) | W1 step 4 |
  | the link is false at every value the facts allow (exact roots of degree ≤ 2) | — |
  | the link is false both as an identity and at every root of the problem's own equation | $x^2 - 5x + 6 = (x+2)(x+3)$ |

  $\sqrt{v}$ of a variable is handled as $t$ with $v = t^2$, $t > 0$.
- **Not reported** (each recorded with its reason):
  - the value of a letter (trials, cases, conclusions);
  - links that introduce a new letter or sit in a definition sentence;
  - "=" used for "≡" in a modular solution;
  - proofs by contradiction;
  - goals, conditions and equations under discussion;
  - steps whose own trial values contradict the stated facts.

  A non-identity without a certificate is reported only in narrow conditions: a transformation chain, asserted, with unconstrained variables and only linear facts. It didn't occur in the corpus.

## 3. Wiring (examiner input only)

| File | Change |
|---|---|
| `app/tools/sandbox.py` | Registers stream `equality_analysis` and preloads the module. The deadline machinery is unchanged. |
| `app/agents/orchestrator.py` | When the examiner will run, computes the equality analysis once per attempt, records it in diagnostics (`equality_claims`) and passes it to the examiner. The defects list is unchanged. |
| `app/agents/critic.py` | `critique_solution(..., equalities=None)` computes the analysis if not given and appends its notes after the modular notes. With no equality notes, the request is byte-identical to before (tested). |

Unchanged (byte-compared with this task's start snapshot):
- `modular_claims.py`, `acceptance.py`, `tools/modular.py`, `tools/expr.py`, `critic_candidates.py`;
- `CRITIC_SYSTEM` (SHA bf7f17d9…).

A timeout keeps the completed checks and adds a "not checked" note, as the modular checker does. A failure on one link skips only that link.

## 4. Results

**Dev lessons** (the 8 frozen calibration lessons; `iso-records/equality-checker/dev-lessons.txt`): A1 and W1 each get two notes, and the other six get none. The W1 note for step 4:

> Bước 4: đẳng thức $A = 3x_1x_2 + (x_1^2 + 2x_1x_2 + x_2^2) - x_1x_2$ là SAI: theo định nghĩa $A = x_1(3x_2+x_1)+x_2^2$ (đề bài) và với $x_1 + x_2 = \frac{7}{2}$ (bước 2), $x_1 x_2 = 2$ (bước 2) thì vế trái $= \frac{57}{4}$, vế phải $= \frac{65}{4}$.

**Development corpus**: the running app's saved evidence (read only) plus the isolated copy's benchmark results; 89 unique solutions with problem text (`scan-final.txt`). All 13 reports are genuine:

| Solution | Step | Reported equality | Verified |
|---|---|---|---|
| 22d12138, b887d560, a41531da (Vi-ét, 3 copies) | 4 | $A = 3x_1x_2 + (\dots) - x_1x_2$ | false: $57/4$ vs $65/4$ |
| same 3 | 5 | $A = 2\cdot 2 + (7/2)^2$ | false: $A = 57/4$ |
| 8aee5c0b | final answer | $A = 25$ | false: $A = 57/4$ |
| b8e4395e | 18 | $\frac43\sqrt[4]{13824} = \frac43\cdot 12\sqrt2$ | false: ≈14.46 vs ≈22.63 |
| b8e4395e | 38 | $\sqrt[4]{128/3} = 2\sqrt2/\sqrt[4]{3}$ | false: ≈2.556 vs ≈2.149 |
| d7977957 | 3, 3, 4 | $-x(a+b) - y(b+c) - z(c+a) + 16 = 0$ and two rewrites | false: with $x = a-b$, $y = b-c$, $z = c-a$, the left side is identically 16 |
| 9b2ba84b | 8 | $8 - 12 + 6 + 1 - 3 + 1 - 1 = 2$ | false: the sum is 0 |

Other counts:
- Links: 1,127 confirmed, 1,848 read in total.
- Refuted but not reported: 42, all for the reasons listed in §2.
- 2,591 members unreadable, mostly geometry and products.
- 693 rows left to the modular checker.

**Adversarial set** (`benchmarks/synthetic/adversarial_solutions.jsonl`, 18 solutions; `adversarial-results.json`): 1 note, on `right-answer-wrong-factorization`, and 0 on the other 17 (4 clean, 13 with non-equality flaws). I added the both-readings rule after seeing that miss, so that item is not a held-out result.

## 5. What it misses (by design or not yet)

- **Geometry** (angles, segment names) and decimals are not read.
- **Root errors in constrained settings.** For example, d7977957's real slip is step 2, $a^2b - ab^2 = -x(a+b)$, which isn't reported because $a, b, c$ are constrained by the problem's cubic hypothesis. Only its consequences are.
- **Non-equality errors.** Wrong final-answer sets (W2), missing existence arguments (G1) and missing bounds (G2) are untouched.
- **Rubric wording.** The rubric's tool-note sentence speaks of "every residue of the domain they name" (modular notes). The equality notes are self-explanatory, but the rubric doesn't mention them; I left it unchanged.

## 6. Offline checks

- Full suite: 749 passed, 1 deselected. This includes 53 new tests in `tests/test_equality_claims.py`, covering:
  - reading and refusals;
  - each certificate;
  - each non-reporting rule;
  - parts;
  - bounds;
  - sandbox equality and timeout;
  - examiner wiring;
  - no defects;
  - no `eval`/`sympify`.
- ruff (app, tests, scripts) and mypy (app): clean.
- No live provider access: tests and scans ran under `./isolated.sh` (dead loopback provider, no key).

## 7. Running app unaffected

The read-only fingerprint at 08:20:57Z and 09:08:28Z is identical apart from its timestamp line. Reloader PID 18152 and server PID 67124 are unchanged. Nothing was edited, run or restarted in `/Users/qnrj/Code/math-teacher`; its saved evidence was only read.

## 8. Next steps and decisions

1. **Live check, needs your approval.** Run the examiner on A1 and W1 with and without the equality notes (guarded, examiner only, a few requests, well under SGD 0.05) to see whether the notes change the verdict.
2. **Your decision: should certain refutations block?** Numeric refutations, and refutations from the solution's own facts, could become defects like the modular checker's explicit refutations. They don't block now, so acceptance is unchanged.
3. **Optionally**, one rubric sentence telling the examiner that equality notes are exact computations. That changes the rubric, so it would need its own A/B.

## Files

- Code: `services/api/app/verification/equality_claims.py` (new). Edited: `app/agents/critic.py`, `app/agents/orchestrator.py`, `app/tools/sandbox.py`.
- Tests: `tests/test_equality_claims.py`, `tests/equality_slow_targets.py`.
- Records, in `iso-records/equality-checker/`:
  - scripts: `scan.py`, `show_step.py`, `show_lessons.py`, `timing.py`;
  - scan outputs: `scan-v0.txt` (first version) to `scan-final.txt`;
  - `dev-lessons.txt`, `adversarial-results.json`, `timing.txt`;
  - `tests-full-after.txt`, `lint-after.txt`;
  - `equality-checker-focused.diff` (6 files).
- Start snapshot and app fingerprints: `iso-records/equality-checker-start/`.

---

**Correction (2026-11-30, later the same day).** §1 first said the examiner missed the equality "8 of 8 times". The calibration had 4 W1 judgements (all "correct") and 4 A1 judgements (none naming the step-4 equality).
