# Equality checker: lost denominator restrictions and missed integer domains

2026-12-01. This work ran in the isolated copy only (`/Users/qnrj/Code/math-teacher-isolated`), offline: zero provider calls, nothing committed, pushed or deployed, and the running app untouched.

- **Records:** `iso-records/domain-guard/`.
- **Start snapshot:** `iso-records/domain-guard-start/`.

## 1. Outcome and limitations

**Outcome**

- **Both reproduced false notes are gone,** through the public path in-process and through the bounded child process. Each step now ends *inconclusive* ("no counterexample"), never "confirmed".
- **Domain guards are taken from the written expression as it is parsed,** before SymPy can simplify them away. That covers denominators, radicands, and variable exponents, which are marked unsupported. They travel with provenance through facts, definitions, substitutions, cases and whole chains, and a counterexample must satisfy them exactly.
- **Stated integer and other domains are read in four supported forms:**
  - next to a letter list;
  - after an equation, as "(và) đều/cùng/cũng là … số nguyên/dương/…", including across line breaks;
  - as explicit memberships;
  - as trailing qualifiers in a solution sentence.

  Any other qualifier phrase has an unresolved scope and makes its letters opaque, so no counterexample is claimed.
- **A soundness hole found and closed while doing this.** The certificate path, which refutes a link because it is false at every value fixed by the facts, now discards points outside the domains. Discarding points *strengthens* a refutation, so only trusted restrictions may do it: the problem's hypotheses and domains, the active case, and the claim's own guards. A restriction or integer domain the solution merely asserted never may (§3, §7).
- **No real error is lost.** G8's four genuine counterexamples are unchanged. Corpus notes stay at 27, with the same points and values (§6, §7).

**Limitations** (no claim of general soundness: the corpus passing is not a proof)

- **Supported guards** are those of `/`, `\frac`, `mod`, floor division, `\sqrt`, `\sqrt[n]` with a numeric index, and rational exponents.
  - An odd root is guarded as radicand ≥ 0, because SymPy's root of a negative is not the real root. That is conservative: it only shrinks the search.
  - `|…|`, trigonometric functions, `\log` and similar are already unreadable members, so their letters are opaque.
- **Qualifier patterns are deliberately few.** Anything else ("có một số là số nguyên", "chẵn", "nguyên tố", qualifiers on expressions such as "$x+y$ chẵn") is refused as unresolved or unsupported. That is sound, but it withholds notes.
- **A domain stated inside a solution case** ("Với $x$ nguyên: …") is applied to the whole part. That only removes candidate points; it never adds a note.
- **Tautology detection** for non-polynomial facts uses a cheap expansion test. A tautology it misses leaves its letters opaque (conservative).
- **Unchanged since before:** a certificate of the form "the sides differ by a constant given the facts" (Gröbner remainder) does not check that a real point satisfying every domain exists. If the stated facts and domains have no common point, such a refutation would be vacuous. I found no such case in the corpus, but it is unhandled.
- **Not validated live.** This is an offline fix. The reproductions are test cases, not evaluation evidence.

## 2. Both reproductions, before and after

Script: `reproduce.py`, which runs `analyse` and the app's `analyse_bounded` (killable child process) on the full problem and solution texts.

**A. Cancelled denominator.** Problem: "Cho các số thực $x,y$ thỏa mãn $x^2=4$ và $\frac{x-2}{x-2}=1$. Rút gọn biểu thức." Step: "Ta có $(x+2)y = xy+2y = 2xy+4y$."

| | Result |
|---|---|
| Before (`reproduction-before.txt`) | **False note**: "phép biến đổi $xy+2y = 2xy+4y$ không đúng … tại $x = 2$, $y = 2$ (thỏa mãn $x^2 = 4$) …". The parser turned $\frac{x-2}{x-2}$ into 1, so the hypothesis became $1 = 1$ and was dropped together with $x \ne 2$. Search restrictions: none. |
| After (`reproduction-after.txt`) | No note. The search carries "$x - 2 \ne 0$ (đề bài, mẫu số) [hypothesis]"; the only valid value is $x=-2$, where both sides are 0, so the search finds nothing: inconclusive. |

**B. Integer qualifier after an equation.** Problem: "Cho hai số $x,y$ thỏa mãn $2x^2-5x+2=0$ và đều là số nguyên. Rút gọn biểu thức." Step: "Ta có $(2x-4)y = 2xy-4y = 4xy-8y$."

| | Result |
|---|---|
| Before | **False note** at $x = \tfrac12$, $y = 2$ (sides −6 and −12). "đều là số nguyên" follows the equation, not a letter list, and was never read. |
| After | No note. $x, y$ are integers, so the roots $\{\tfrac12, 2\}$ reduce to $x = 2$, where both sides are 0: inconclusive. |

In both cases the in-process and bounded results are identical.

## 3. Domain-guard representation, provenance and propagation

**Capture.** In `app/tools/expr.py`, `_Converter` takes an optional `guards` list. When the list is absent, nothing changes; other callers (`tables.py`, `verdict.py`, the modular checker) don't pass it. When present, each guard is recorded as its operation is built, before evaluation:

| Written | Guard |
|---|---|
| `a / b`, `\frac{a}{b}`, `a mod b`, `a // b` | ("nonzero", b) |
| `a**r` with r a negative number | ("nonzero", a) |
| `a**r` with r a non-integer rational | ("nonnegative", a) |
| `a**e` with e a non-rational number or a variable | ("unsupported", …): the letters become opaque |
| `sqrt(a)`, `cbrt(a)`, `root(a, n)` with numeric n | ("nonnegative", a) |
| `root(a, n)` with non-numeric n | ("unsupported", a) |

Guards with no letter are dropped: numeric division by zero is already an error. Because each guard is recorded *before* the operation is applied, $\frac{x-2}{x-2}$ yields $x-2 \ne 0$ although its value is 1.

**Representation.** `_guard_restrictions` turns guards into `_Restriction(expr, rel, shown, source)`:

- `rel` is `!=` or `>=`;
- `shown` names where the guard was written and why, e.g. "(đề bài, mẫu số)" or "(bước 1, biểu thức dưới căn)";
- `source` gives its provenance.

**Propagation:**

| Where the expression is written | Where its guards go |
|---|---|
| A problem fact ("Cho … thỏa mãn …") | Standing restrictions, `source=hypothesis`, **also when the equality simplifies to a tautology** (the old code dropped the whole fact) |
| A case condition | The step's local restrictions, `source=case` |
| A solution assertion stored as a fact | Standing restrictions, `source=assertion` |
| A definition ("Xét $Q = …$", "Đặt $t = …$") | Stored on the definition and attached to **every use of the name, whatever its value simplifies to**. Also standing restrictions from that point (`hypothesis` in the problem, `substitution` in the solution): the expression exists only on its domain. |
| An inequality or restriction | Its members' guards, with the same provenance |
| A link of a chain | The guards of **every member of the chain**, `source=claim`; a chain asserts its members equal where they are all defined |

**Searched letters.** Defined names are now found from the **written tokens**, not from the simplified expression, so a cancelled name still brings its guards. The counterexample search always includes the claim's guards and their letters: in "$\frac{(z-1)y}{z-1} = y = 2y$", $z$ is assigned and checked $\ne 1$, even though neither side contains it.

**Verification.** `_verify_point` re-checks every premise, restriction and guard exactly, along with integer domains, the claim's own denominators and radicands, and that the sides differ. The witness grid was **not** changed.

**Certificate path.** `_Decider._in_domain` keeps a point fixed by the facts only if every **trusted** restriction holds there exactly. Trusted means the problem's hypotheses and domains, the active case, the claim's guards, and substitutions. Integer domains count only when the problem states them.

- A restriction that shares letters with the point but isn't fixed by it blocks the certificate.
- With no valid point left, nothing is certified.
- Untrusted restrictions (solution assertions, solution-stated domains, sentence pre-pass items) may shrink the *counterexample search*, which is always safe, but never *strengthen a refutation*.

That rule was added after the corpus review: a solution's own "$x \ge -82$" had excluded a point (§7).

## 4. Qualifier patterns and conservative refusal

**Supported:**

| Form | Example | Effect |
|---|---|---|
| Next to a letter list | "Cho các số nguyên $x, y$ …", "Cho các số $x, y$ nguyên …", "$a,b,c$ là các số thực dương" | domain on those letters |
| After an equation, same sentence group | "… thỏa mãn $2x^2-5x+2=0$ và đều là số nguyên", also across a line break or ":" | applied to the group's letter lists |
| Explicit membership | $x, y \in \mathbb{Z}$, $\mathbb{N}$, $\mathbb{N}^*$, $\mathbb{Z}^+$, $\mathbb{Q}$, $\mathbb{R}$ | domain on those letters |
| Trailing qualifier in a solution sentence | "Ta có … với $x$ nguyên.", "… với $x > 0$" | pre-pass: restricts every claim of that sentence, including those before it |

Domain words read: "số nguyên dương", "nguyên dương", "số tự nhiên (khác 0)", "số nguyên", **"nguyên" on its own (new)**, "không âm", "âm", "dương", "khác 0". "số nguyên tố" is never read as "số nguyên".

**Refused:** the letters become opaque, the search returns `incomplete`, and there's no note.

- A domain or qualifier phrase not next to a letter list and not in the "đều/cùng/cũng là" form, e.g. "trong đó có một số là số nguyên".
- Qualifiers that aren't represented: "nguyên tố", "chẵn", "lẻ", "chính phương", "phân biệt", "chữ số", …, including those on expressions ("$x+y$ chẵn").
- Unread rows: congruences, other sets, `|…|`, alternatives.
- Guards that can't be represented, such as variable exponents.

**Scope.** Goals, requested conditions, cases and trials keep their earlier roles (provenance report §2). A domain only ever *removes* candidate points, so applying one more widely than intended can lose a note but can't create a false one.

## 5. Regression tests and actual results

`tests/test_equality_domain_guards.py` has 20 cases, all passing. Run against the **pre-fix** checker and parser, 16 fail. The 4 that pass on both are controls for forms already handled before: ℤ membership, "các số nguyên $x, y$", primes, and a variable exponent.

| Test | What it checks |
|---|---|
| Both reproductions (×2) | no note via `analyse` and `analyse_bounded`; search `none`, never `confirmed` |
| Case A direct verification | the reader keeps "$x - 2 \ne 0$ (đề bài, mẫu số)"; `_verify_point` rejects $x=2, y=2$ (outside the domain) and $x=-2, y=2$ (sides equal) |
| Case B direct verification | $x, y$ integers; `_verify_point` rejects $x=\tfrac12$ |
| Nearby genuinely false transformations | A: "$xy+2y = 3xy+2y$" gives a witness with $x=-2$, $y\ne0$. B: "$2xy-4y = 2xy-3y$" gives a witness with $x=2$, integers. |
| Definition and substitution | "Xét $Q = \frac{(x-2)y}{x-2}$": no note for a step true at $x=-2$, with or without $Q$ in the claim; a genuinely false step gets witness $x=-2$; "Đặt $t = \frac{y}{x-2}$" in the solution also restricts $x$ |
| Several denominators and radicals | roots 1, 2, 3 with $\frac{x-1}{x-1}$ and $\frac{x-3}{x-3}$: only $x=2$, no note. $x^2=9$ with $\sqrt{x}\cdot\sqrt{x}=x$: only $x=3$, no note, and a genuine error gets witness $x=3$. |
| A guard's letter disappears | "$\frac{(z-1)y}{z-1} = y = 2y$": the witness assigns $z \ne 1$, and the verified list contains "$z - 1 \ne 0$" |
| Unrepresentable domain | variable exponent $x^n$: `incomplete`, no note |
| Integer domains (×5) | trailing "đều là số nguyên", the same across a line break, $\in\mathbb{Z}$, "$x, y$ nguyên", "các số nguyên $x, y$": no note |
| Trailing solution qualifier | without it the genuine counterexample $x=\tfrac12$ is found; "… với $x$ nguyên." suppresses it |
| Asserted domain never strengthens | "Cho **số nguyên** $x$ …": "$6x-2 = 1$" is refuted (only $x=2$ is valid). "Cho số thực $x$ …", with or without the solution's "Vì $x$ là số nguyên": not refuted. |
| Unresolved and unsupported qualifiers (×3) | "có một số là số nguyên", "$x$ là số nguyên tố", "$x+y$ chẵn": all `incomplete`, no note |
| Case domain | a part-a) case "Với $x$ nguyên" doesn't suppress part b)'s genuine counterexample at $x=\tfrac12$ |

**Other behaviour these tests and the existing ones cover:**

- G8's genuine counterexamples are still found.
- Provenance, circularity and conditional results are unchanged.
- Deadline, work limit, timeout and cancellation still behave as before.

These are covered by `tests/test_equality_provenance.py` (27 cases, passing).

**Existing test updated:** `test_equality_claims.py::test_square_roots_of_a_variable_are_read_as_t_squared`. Its counterexample now also lists the claim's guards and the defined $Q$'s domain ("$\sqrt{x}-1 \ne 0$ (đề bài, mẫu số)"); it asserts provenance rather than a count.

**Full suite:** 848 passed, 1 deselected (`tests-full.txt`). ruff (app, scripts, tests) and mypy (app) are clean.

## 6. G8 and valid controls

- **G8** (captured lesson; regression only): all four false links in steps 3–4 are still refuted at $a=\tfrac{1009}{2}$, $b=c=2$, with the same sides: 2026 vs 1021; 1021 vs 2026; 2026 vs $\tfrac{1022149}{4}$ twice. The only change is that the notes now also list the problem's denominator guard $(a+b)^2(a+c)^2(b+c)^2 \ne 0$ (from $Q$'s definition) among the conditions the point satisfies, which it does.
- **Valid controls:** these all produce no note.
  - the corrected G8 factorization;
  - every true step in the new tests;
  - G5 and G6 from the fresh set;
  - the earlier provenance controls.
- **Certificates:** `certificates.json` lists 8 supported refutations (each with point, premises, restrictions and every condition verified there) and 19 inconclusive searches (`incomplete` or `none`).

## 7. Every changed corpus note and decision, with review

The corpus is the same 122 solutions as before: 89 saved, 8 validation, 7 fresh, 18 adversarial. Notes stayed at 27 before and after. Only one solution's note *text* changed, and no note was added or removed (`notes-diff.txt`).

| Solution | Change | Review |
|---|---|---|
| fresh:G8 (4 notes) | the condition list now includes the problem's denominator guard | Correct: same point, same values, and the guard holds at the point. |

Seven unreported link decisions changed (`changed-decisions.txt`):

| Solution / link | Before → after | Review |
|---|---|---|
| 9d5549cb b) step 1: "$P = 2$" ×2, "$a = 0$", "$b = 0$" ×2 | `refuted` → `inconclusive` / `conditional` | **An invalid certificate removed.** The step is a long case analysis; before, "$P = 2$" was "false at all 4 values" because facts from different cases ($c = 2$ and $64 - 16b^2 = b^2$) were combined. Now the domain $a,b,c \ge 0$ can't be checked at those points, so nothing is certified. Never reported either way. |
| F5 step 5: "$m = \frac{23+7}{8}$" | `inconclusive` → `refuted` (unreported: an alternatives row) | Correct. "Tìm … các giá trị nguyên của $m$" is a trusted problem domain; of $\{\tfrac{15}{4}, 2\}$ only $m=2$ is valid, where the candidate $\tfrac{15}{4}$ is false. It's a candidate list, not an error, and it isn't reported. |
| 437b946d step 2: "$2S = …$" | search `none` → `incomplete` | Conservative: inequality rows with radicals of polynomials in the step make $a,b,c$ opaque. |

**Caught during this review and fixed:** the first version of `_in_domain` used every restriction. In 00fbf64e step 9, the solution's own step-5 statement "$x \ge -82$" excluded $x = -\tfrac{5699}{4}$ and produced a (correct but conditional) refutation. A wrong solution-stated restriction could do the same falsely. Now only trusted restrictions exclude points, and that decision is back to `inconclusive`. A test covers it ("Asserted domain never strengthens").

**Timing:** a first version tested for tautologies with `sp.simplify`, which raised the worst-case solution to 1.17 s. The cheap expansion test brings it back to median 0.023 s and max 0.472 s per solution, with no timeouts, inside the 4 s deadline (`scan-after-detail.txt`).

## 8. Notes stay non-blocking; acceptance unchanged

- **Changed files:** `app/verification/equality_claims.py`, and `app/tools/expr.py` (an optional, off-by-default guard list).
- **Byte-identical to the start snapshot:** `acceptance.py`, the orchestrator, critic, rubric A, the modular checker, the solver, model routing and configuration, retries, token limits, and the cache, hints and tutoring code.
- **Still notes only.** The equality module exports no `defects`; the tests "equality results never become defects" and "a note never upgrades or downgrades verification or acceptance" pass. The other `parse` callers are unaffected (`tests/test_tools.py` passes).

## 9. Zero provider calls; running app unaffected

- **Zero provider calls.** Only `./isolated.sh` (dead loopback provider, no `SOCLAAS_API_KEY` in the isolated `.env`) and offline Python were run. The isolated ledger is unchanged: 109 rows, SGD 0.351296, last row 2026-11-30 17:03:09Z, both at start and end.
- **Running app unaffected.** The read-only fingerprint at 2026-12-01T02:05:54Z and at 02:25:02Z is identical apart from its timestamp: checkout HEAD, diff and status hashes, `.env` and model configuration hashes, storage, and the app database's ledger and job checksums. Reloader PID 18152 and server PID 67124 are unchanged. Nothing in the app checkout was edited, restarted or tested.
- **Historical records unchanged.** All 192 files under `iso-records/` from the start snapshot are byte-identical, including every earlier manifest, hash and raw result. No frozen experiment was rerun, and the frozen runners still refuse this checker.

## 10. Focused diff against the isolated start snapshot

`iso-records/domain-guard/focused.diff` (766 lines, SHA `cec4fea5…`):

| File | Change |
|---|---|
| `app/tools/expr.py` | optional `guards` list in `_Converter` and `parse` (34 changed lines; default behaviour identical) |
| `app/verification/equality_claims.py` | guards through members, definitions (written tokens), facts (tautologies included), restrictions and whole chains; `_guard_restrictions`; trusted-only `_Decider._in_domain`; `trusted_integers`; "nguyên" and membership `^+`; `_qualifiers` with sentence groups; the solution-sentence pre-pass; docstring (237 changed lines) |
| `tests/test_equality_domain_guards.py` | new: 20 cases |
| `tests/test_equality_claims.py` | 1 assertion updated (provenance instead of a count) |

## 11. Single best next task

**Close the last unguarded certificate path:** "the sides differ by a constant given the facts" (Gröbner remainder) and "false at every value" when the facts alone don't fix finitely many points.

- **Why:** both can still be vacuous if the stated facts and trusted domains have no common real point, e.g. a hypothesis forcing $x = \tfrac12$ together with "$x$ là số nguyên".
- **Fix:** require a domain-verified witness point (the same exact `_verify_point` machinery) before any such certificate becomes a note, and record the witness in the certificate.
- **Cost:** offline only, with a small, testable change. It should come before the next live evaluation, which needs approval for provider spend.
