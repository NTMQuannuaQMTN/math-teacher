# Equality checker: assumption provenance and exact constrained counterexamples

2026-12-01. This work ran in the isolated copy only (`/Users/qnrj/Code/math-teacher-isolated`), offline: zero provider calls, nothing committed, pushed or deployed, and the running app untouched.

- **Records:** `iso-records/provenance/`.
- **Start snapshot:** `iso-records/provenance-start/`.
- **Changed code:** one module, `services/api/app/verification/equality_claims.py`.

## 1. Outcome and remaining limitations

**Outcome**

- **Every premise now carries its provenance, and unverified assertions can no longer act as trusted facts.**
  - An equality the solution asserted but the checker could not verify is stored as an *unverified assertion*.
  - Anything decided with one is *conditional*. A restatement can't certify itself, and nothing built on assertions is ever upgraded.
  - A refutation that needs an assertion is worded as a contradiction with the solution's own statements, never as "SAI".
  - A link that is reported or refuted is never stored as a premise.
- **New: bounded, exactly verified counterexamples for asserted transformations under nonlinear hypotheses.** A note is issued only after every stated condition has been re-checked exactly at the point.
- **G8, the motivating miss, is now caught.** All four false links in steps 3 and 4 are refuted at an exact rational point satisfying $ab+bc+ca=2022$ and $a,b,c>0$.
- **Corpus effect** (122 saved solutions):
  - 22 notes before, 27 after;
  - 8 new verified counterexamples, all reviewed and true;
  - 6 notes reworded as conditional;
  - 0 false notes in the final version.

**The corpus review found three problems in my first version, all now fixed generally:**

1. A false note: "số nguyên tố" was read as "số nguyên", and a letter defined through an equation under discussion was searched.
2. A notation objection: "Đặt $t=v^2$. $P(t)=…$" was read as function evaluation.
3. A near miss: a chain naming a letter ("$\Delta = …$") was searched; only a stated range kept it from a false note.

**Remaining limitations**

- **Narrow coverage, deliberately.** Of 27 searches on the corpus, 17 stopped as *incomplete*: radicals of non-letters, `|…|`, primes, parity, roots of equations, requested conditions, and equations under discussion all make their letters opaque. Withholding was the intent, but it means few real lessons get a counterexample.
- **The grid is small** (12 rationals per free letter), and premises are solved only through exact rational roots of degree ≤ 4. A hypothesis without rational points (e.g. $a^2+b^2=3$) gives "no counterexample": inconclusive, never confirmed.
- **Domain words are read only next to a bare list of letters.** A qualifier elsewhere in the sentence (e.g. "$k$ … có 3 chữ số" after another formula) can be missed. When a domain is unstated, letters default to the reals. Witnesses are mostly positive small rationals, but this is still an assumption.
- **Definitions are taken as written.** SymPy simplifies at parse time ($x/x \to 1$), so a domain restriction that disappeared during parsing isn't re-checked.
- **The 4-note cap can now hide downstream notes.** In one corpus lesson, root-cause notes in step 2 displaced two later consequences.
- **Not validated live.** This is an offline engineering change. G8 is a regression case, not fresh evidence, and no examiner judgement was run.

## 2. Assumption handling before and after

**Paths by which an equality became evidence before this change:**

| Path | Before | After |
|---|---|---|
| Problem hypothesis ("Cho … thỏa mãn …") | fact | fact, `source=hypothesis` (trusted) |
| Problem equation ("Giải phương trình …") | equation (other reading only) | unchanged, `source=equation`; letters opaque |
| Case condition, premise before ⇒, trial | step-local fact | step-local fact, `source=case`; its inequalities also step-local |
| "Đặt" of a letter in use (change of variable) | fact | fact, `source=substitution` (trusted) |
| Asserted equality the checker could not verify | **silent, trusted fact for all later steps** | `source=assertion`, **unverified**: results that use it are conditional |
| Asserted link that is reported or refuted by a counterexample | (a refuted link was dropped, but G8's false step-3 link was *not refuted*, so it was stored and "confirmed" the next link) | never stored |
| Goals, retractions, conditions ("để", "sao cho"), alternatives, equivalence rows | not facts | not facts, and their letters are now **opaque** for the rest of the part |
| Requested conditions and cases in the problem text | not facts (2026-12-01 parser fix) | unchanged; letters opaque |

**Provenance rules:**

- **Conditional results.**
  - A decision is *conditional* when any premise it used has `source=assertion`.
  - A conditional *confirmation* gets outcome `conditional`, not `confirmed`: 348 corpus links changed this way.
  - A conditional *refutation* stays reported, worded: "… mâu thuẫn với các đẳng thức chính lời giải đã viết (…; công cụ chưa tự kiểm tra các đẳng thức này) … Nếu các đẳng thức đó đúng thì bước này sai."
- **No circularity.** Conditional results are never stored, so a restated assertion can never certify itself and nothing built on assertions is upgraded.
- **Diagnostics.** Every check records `premises` (shown text, source, trusted), `conditional`, and `search` (the counterexample attempt). These survive the bounded child-process path.
- **Unchanged.** Legitimate scoped assumptions are kept: case facts still hold in their step, and definitions and substitutions are still applied. Ambiguous context stays opaque, so it can never produce a counterexample.

## 3. Counterexample method, supported constraints, execution limits

**When it runs.** Only for an asserted transformation (a chain of three or more members, or a link with a defined name) that is not an identity, and only when none of these applies:

- it introduces a new letter, gives the value of a letter, or sits in a definition sentence;
- it writes a defined function in another variable;
- the chain opens by naming a bare letter (that first link isn't searched).

It also requires that **no letter involved is opaque**, counting every premise and restriction connected through shared letters.

**Constraints represented exactly:**

- equality premises (hypotheses, the active case, substitutions, the solution's earlier assertions);
- inequalities: `<`, `>`, `≤`, `≥`, `≠`, lists like "a, b, c > 0", and chains like "0 < x < 3";
- memberships in ℕ, ℕ*, ℤ, ℚ, ℝ;
- domain words next to a letter list: "số thực dương", "dương", "không âm", "âm", "số nguyên (dương)", "số tự nhiên", "khác 0".

**Treated as unread, making their letters opaque:**

- other qualifiers: "nguyên tố", "chẵn", "lẻ", "chính phương", "phân biệt", "chữ số", …;
- congruences and other set rows;
- `|…|` and other unreadable members;
- alternatives ("hoặc", `\left[`);
- roots of an equation;
- requested conditions;
- equations under discussion.

**Search** (`_counterexample`, deterministic):

- Each connected premise is assigned one letter of degree 1–4 to solve for. The other letters run over the grid 2, 3, 5, ½, 7, 4, 3/2, 6, 1, ⅓, 11, ⅔. Letters stated to be integers get only the integers; letters under a square root get squares, so values stay rational.
- Premises are then solved in order through their exact rational roots, taking at most two roots each.
- **Limits:** 6 letters, 8 premises, 120 grid points, 400 fully verified candidates. Beyond that the result is `limit`.

**Verification** (`_verify_point`, exact; a candidate is accepted only if all of these hold):

- every coordinate is rational (an integer where stated);
- every premise equation holds exactly;
- every restriction and domain holds exactly;
- every denominator in the claim, premises and restrictions is nonzero, and every radicand is ≥ 0;
- the two sides differ (exact zero test).

**Results:**

| Kind | Meaning | Note |
|---|---|---|
| **Supported refutation** | A verified point satisfies every stated condition (and every earlier assertion about these letters), and the sides differ. | "phép biến đổi … không đúng với mọi giá trị thỏa mãn điều kiện đã cho: tại … (thỏa mãn …) thì vế trái = …, vế phải = … (kiểm tra chính xác). Phản ví dụ này chỉ cho thấy bước biến đổi sai, không cho biết đáp số đúng hay sai." |
| **Conditional result** | A certificate (Gröbner reduction or values) that used an unverified assertion. | the contradiction wording in §2 |
| **Inconclusive** | `incomplete` (opaque letters), `none` (no point on the grid), or `limit` | none; recorded in `check.search` |

With no stated condition at all, a verified point gives the existing hedged "not an identity" note; the old unverified witness path is gone. Nothing here calls a model or evaluates model text as code: members go through the existing whitelisted parser. The analysis still runs in the killable child process under the 4 s deadline. Completed checks survive a timeout, and cancellation kills the child (both tested).

## 4. G8 results

Captured lesson: `iso-records/fresh-algebra/lessons.json` G8, copied verbatim into `tests/fixtures/provenance_2026_12_01/g8_captured.json` as a regression case. Problem: "Cho $a,b,c$ là các số thực dương thỏa mãn $ab+bc+ca=2022$ …".

**Before, step 3:** the link "ab+bc+ca+b² = b(a+b)+c(b+c)" was unreported because the variables were constrained and the facts nonlinear. It was then stored as a fact, so the next false link "b(a+b)+c(b+c) = (a+b)(b+c)" came out **"confirmed given the stated facts"**.

**After:** all four false links are supported refutations at the same point. The only premise is the hypothesis; positivity comes from the domain words.

| Step | Link | Point | Left | Right |
|---|---|---|---|---|
| 3 | $ab+bc+ca+b^2 = b(a+b)+c(b+c)$ | $a=\tfrac{1009}{2}, b=2, c=2$ | 2026 | 1021 |
| 3 | $b(a+b)+c(b+c) = (a+b)(b+c)$ | same | 1021 | 2026 |
| 4 | $ab+bc+ca+c^2 = a(c+a)+b(b+c)$ | same | 2026 | 1022149/4 |
| 4 | $a(c+a)+b(b+c) = (c+a)(b+c)$ | same | 1022149/4 | 2026 |

**Verifying the point by hand:**

- Hypothesis: $ab+bc+ca = 1009+4+1009 = 2022$, and $a, b, c > 0$.
- Step 3: $2022+4 = 2026$ versus $2\cdot\tfrac{1013}{2}+2\cdot4 = 1021$.
- Step 4: $a(c+a) = \tfrac{1009}{2}\cdot\tfrac{1013}{2} = \tfrac{1022117}{4}$, plus $b(b+c) = 8$, gives $\tfrac{1022149}{4}$.

The independently supplied witness $a=1, b=288, c=6$ is also verified by `_verify_point`: hypothesis 2022, sides 84966 and 84996.

The note says only that each transformation fails under the conditions, not that the answer is wrong. G8's answer $Q=1$ is in fact correct. With the corrected factorization $b(a+b)+c(a+b)$, there's no note and every link is confirmed. The steps around the error (2 and 5) stay confirmed: the false step-3 link no longer feeds them.

## 5. Valid controls and regression results

`tests/test_equality_provenance.py` holds 27 cases.

| Area | Test | Result |
|---|---|---|
| G8 | captured steps 3–4 refuted with hypothesis-only premises; independent witness verified exactly; corrected factorization gives no note | pass |
| Unchecked assertion | "$ab=3$" (false, unreported) followed by a claim using it: the claim is `conditional`, the premise marked untrusted; a refutation needing it is worded as a contradiction; a numbers-only error is still "SAI" | pass |
| Self-certification and circularity | a restated assertion is never `confirmed`; mutually supporting assertions stay `conditional` | pass |
| Nonlinear truth | $xy=1 \Rightarrow x^2y^2+x = 1+x$ confirmed, no note | pass |
| Cases and scope | true in the case $x=2$: no note. The next step, outside the case, is refuted at $x=3$, not at the old case point. | pass |
| Goals, trials, contradictions, retractions | the G8 false link inside each: no note | pass |
| Invalid candidates | rejected: zero denominator, $x>5$ violated, √ of a negative, a fraction for an integer letter | pass |
| Search respects restrictions | $x>6$ gives witness $x=7$ (2, 3, 5 rejected); $x\ne2$ with denominator $x-2$ gives $x=3$ | pass |
| Exact rational witnesses | $2a+3b=7$, $a,b>0$: point with $2a+3b=7$ exactly | pass |
| Incomplete constraints | primes, $a>\lvert b\rvert$, a congruence, "hoặc": search `incomplete`, no note | pass |
| Letter defined by an equation under discussion | "Gọi $x$ … sao cho $pq+p+4=x^2$": no note (the corpus false-note pattern) | pass |
| Naming a mentioned letter | "Tính biệt thức $\Delta$ …: $\Delta = …$": not searched (the corpus near-miss pattern) | pass |
| No witness | $a^2+b^2=3$ (no rational point): `none`, not reported, not confirmed | pass |
| Work limit | 7 letters: `limit`, refused | pass |
| Timeout | a slow target spins after the first counterexample: status `timeout`, the counterexample kept, plus the "CHƯA" note | pass |
| Cancellation | cancelling `analyse_bounded` kills the child; nothing left running | pass |
| Bounded = in-process | provenance and certificates identical through the child process | pass |
| No status change | G8 notes exist; `acceptance.assess` still gives `accepted` / `PARTIALLY_VERIFIED`; no equality defects | pass |

- **These tests discriminate.** 16 of the first 26 fail on the pre-change checker. The 10 that pass on both are controls or plumbing. The naming test was added after the corpus review.
- **Existing tests updated for intended changes:**
  - `test_equality_claims.py`: the Vi-ét note is now conditional; derivations on Vi-ét values are `conditional`; the witness order changed; the radical test with $x\ge0, x\ne1$ is now a supported refutation at $x=4$.
  - `test_equality_notes_validation.py`: the finished 2026-11-30 runner's mechanics test now freezes its plan on today's inputs. Its frozen run correctly refuses the changed checker, and the refusal test still covers that.

## 6. Every changed corpus note, with mathematical review

The corpus is 122 solutions: the 89-solution saved corpus, the 8 lessons from 2026-11-30, the 7 fresh lessons, and the 18 adversarial items. Notes went from 22 to 27, in 8 solutions. Full text is in `notes-diff-final.txt` and the dumps in `dump-before.json` / `dump-after-final.json`.

| Solution | Change | Review |
|---|---|---|
| val:A1, val:W1, corpus 22d12138, a41531da, b887d560 (steps 4, 5); corpus 8aee5c0b (final answer) | "là SAI … với $x_1+x_2=\tfrac72$ (bước 2), $x_1x_2=2$ (bước 2)" → "mâu thuẫn với các đẳng thức chính lời giải đã viết …; Nếu các đẳng thức đó đúng thì bước này sai" | **Correct reclassification.** The certificate rests on the solution's own step-2 Vi-ét values, which the checker can't verify (the roots are opaque). Those values are in fact true, so each step is indeed wrong; the wording no longer overstates what was proved. |
| fresh:G8 | +4 supported refutations (§4) | **True**, checked by hand. |
| corpus d7977957 (thinking-temperature run, hanoi III.1a-type) | +3: step 2 "$a^2b-ab^2 = -x(a+b)$", "$b^2c-bc^2=-y(b+c)$", "$c^2a-ca^2=-z(c+a)$" with $x=a-b$, … at $(a,b,c)=(0,2,4)$. −2 (steps 3, 4), displaced by the 4-note cap. | **True.** $-x(a+b) = b^2-a^2 \ne ab(a-b)$. The point satisfies the hypothesis ($32=32$). Step-2 sides: 0 vs 4; −16 vs 12; 0 vs −16. These are the root errors. The removed notes were later consequences (constant difference 16) and are still computed, only capped. Step 7 ("$ax(b-c)+cy(b-a) = ax(-y)+cy(-x)$", true error, checked at $(6,2,4)$: −16 vs 80) and step 15 ("$xyz=-16$", hypothesis gives 16, now certified because the false step-2 facts no longer make the facts contradictory) are reportable but capped. |

**Found during review and fixed before the final run (none present in the final version):**

1. **False note**, corpus 32fed4b6 step 2: "$x^2 = pq+p+4 = p(q+1)+4$", witness $p=3, q=2, x=2$. Here $p, q$ are primes and $x$ is defined by "Gọi $x$ … sao cho $pq+p+4=x^2$".
   - Causes: "số nguyên tố" matched "số nguyên"; an equation under discussion made its letters opaque for its own step only.
   - Fix: check unknown qualifiers before consuming known ones; make those letters opaque for the rest of the part; also read domain words in solution steps.
2. **Notation objection**, corpus 86cc1da2 step 11: "Đặt $t=v^2$. $P(t) = …$". The solution reparametrizes $P(v)$; it doesn't evaluate it at $t$. Fix: a defined function written in another variable isn't searched.
3. **Near miss**, corpus 171bb52 step 7: "Tính biệt thức $\Delta$ …: $\Delta = (-199)^2 - …$" was searched as a claim about a free $\Delta$, and only $100\le k\le 999$ kept the grid from a false note. Fix: a chain opening with a bare letter names it, so its first link is never searched. Regression test added.

**Search outcomes on the final corpus:** 27 runs. 8 found (all true, listed above). 17 incomplete, e.g. Vi-ét roots, primes, letters of equations under discussion, G7's $a,b,c$ defined from $x,y,z$ with unread conditions. 2 found no point, both true or unreported links. 0 hit the limit. Sanitized certificates (8 supported, 11 conditional) are in `certificates.json`.

## 7. Tests executed and actual outcomes

- **Full isolated suite:** 828 passed, 1 deselected (the live marker), in 196 s (`tests-full.txt`).
- **Focused files:**
  - `test_equality_provenance.py`: 27 passed.
  - `test_equality_claims.py` and `test_equality_problem_context.py`: 83 passed.
  - Runner tests: 22 passed.
- **Lint and types:** ruff (app, scripts, tests) clean; mypy (app) clean.
- **Saved-solution scan** (`scan-after-detail.txt`, the same scan as the checker report): 89 solutions, notes 13 → 14 (d7977957's cap now filled).
  - Analysis time per solution: median 0.021 s, max 0.465 s (before: 0.010 / 0.214).
  - No timeouts. Well inside the 4 s child-process deadline.

## 8. Notes stay non-blocking; acceptance unchanged

- **Still notes only.** The module still exports no `defects`, and `acceptance.py`, the orchestrator, critic, rubric A, the modular checker, solver settings, model routing, retries and token limits are byte-identical to the start snapshot. Only `equality_claims.py` changed in `app/`.
- **Tested:** a lesson with equality notes leaves `acceptance.assess` and the verification status untouched. The existing test that equality results never become defects passes.
- **Unaffected:** modular defects and carried findings block as before, and the cache, hints, tutoring and solution-version code is untouched.

## 9. Zero provider calls; running app unaffected

- **Zero provider calls.**
  - No live command was run; only `./isolated.sh` (dead loopback provider, no key) and offline Python.
  - The isolated ledger is unchanged: 109 rows, SGD 0.351296, last row 2026-11-30 17:03:09Z, both at start and end (`isolated-ledger-start.txt`, `isolated-ledger-end.txt`).
  - The isolated `.env` has no `SOCLAAS_API_KEY`, and the tests' network guard is unchanged.
- **Running app unaffected.**
  - The read-only fingerprint at the start (2026-11-30T17:15:29Z) and at the end (2026-12-01T01:53:57Z) is identical apart from its timestamp: checkout HEAD, diff and status hashes, `.env` and model config hashes, storage, and app database ledger and job checksums.
  - Reloader PID 18152 and server PID 67124 are unchanged.
  - Nothing in `/Users/qnrj/Code/math-teacher` was edited, restarted or tested.
- **Historical records unchanged.** All 143 files under `iso-records/{fresh-algebra, equality-notes, equality-checker, examiner-calibration, examiner-validation}` are byte-identical to the start snapshot. No frozen experiment was rerun or relabelled. The frozen 2026-11-30 and 2026-12-01 runners still pin their checker hashes and will refuse this checker.

## 10. Focused diff against the isolated start snapshot

`iso-records/provenance/focused.diff` (1126 lines, SHA `c6c61838…`):

| File | Change |
|---|---|
| `app/verification/equality_claims.py` | Provenance on facts; conditional outcomes and wording; restriction, domain and opaque reading; `_counterexample` and `_verify_point`; the naming and reparametrization guards; docstring (498 changed lines) |
| `tests/test_equality_provenance.py` | New: 27 cases |
| `tests/fixtures/provenance_2026_12_01/g8_captured.json` | New: the captured G8 lesson (regression only) |
| `tests/equality_slow_targets.py` | +1 target (counterexample, then spin) |
| `tests/test_equality_claims.py` | 4 tests updated for intended behaviour |
| `tests/test_equality_notes_validation.py` | Mechanics test plan frozen on today's inputs |

## 11. Single best next task

**Re-run the fresh real-output protocol (2026-12-01) on a new, larger frozen set with this checker**: 12–16 unseen dev algebra problems, first-attempt generation, ground truth frozen before the checker runs, then OFF/ON examiner judgements. That spends provider budget, so it needs your approval and a new guarded session.

- This change was developed and reviewed only on known material (G8 and the saved corpus).
- The open questions:
  - Do supported counterexamples appear on unseen real outputs at a useful rate?
  - Do they stay free of false objections?
  - Does the conditional wording still steer the examiner as the "SAI" wording did for A1/W1?
- The incomplete-coverage rate (17 of 27 here) is the main thing that set would measure.
