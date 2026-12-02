# Chain context in equality notes

Date: 2026-12-01 · Workspace: `/Users/qnrj/Code/math-teacher-isolated` (isolated copy only) · Offline: zero provider calls

---

## 1. Outcome and remaining limitations

**Outcome.** Each reportable failed link now carries the context of its written chain. A note about a link in a chain of three or more members now says:

- which link it is, and which two adjacent expressions it compares;
- that its example and side values apply only to those two expressions;
- that the finding alone shows neither that the chain's endpoints differ nor anything about whether the final answer is right;
- what a separate, conservative assessment of the chain's first = last found.

For G8, the notes now say that the endpoint equalities 2022 + b² = (a+b)(b+c) and 2022 + c² = (c+a)(b+c) are **ĐÚNG** (true) under the problem's hypothesis ab+bc+ca = 2022. The frozen OFF/ON examiner called exactly these equalities false in G8's ON repetition 1. The endpoint equalities were also verified independently with SymPy.

**What did not change:**
- Across 100 saved solutions, no decision field changed in any link check: 29 → 29 reportable links and 23 → 23 visible notes.
- All bounded runs completed, and the in-process and bounded notes are identical in all 100.
- Rubric A, acceptance, the solver settings and every other frozen file are byte-identical (§9).
- The task made zero provider calls.

**Remaining limitations:**
- **Examiner behaviour is not shown to improve.** Offline tests establish note accuracy and plumbing only. The wording has not been shown to stop the G8-type misreading; only a later controlled comparison can show that.
- **Notes are longer.** The mean visible note grows from 317 to 457 characters, and G8's four notes total 3038 characters (previously 1980). See §10.
- **Endpoint status is often unknown or unchecked.** Many endpoint results will be "unknown" (no proof, no valid witness) or "not_checked" (chain limit, time budget or deadline). Those are stated as such and never as true or false.
- **No new mathematics.** The assessment reuses the existing decider and witness search only. Equalities that need inequality reasoning stay unknown, even when true; §6 has an example.
- **Little corpus coverage.** Only 6 of the 100 saved solutions contain a chain with a failed link and three or more members, so the endpoint assessment is exercised on 12 corpus links. All 12 were reviewed, and the 9 independent checks pass.

## 2. Isolated branch, commit and working tree

- **Isolated copy:**
  - Branch `iso/math-checks`, HEAD `62d480f040dcfc3fc5614ce3791cc05eff635ab5`, no remotes.
  - Nothing was committed, pushed, merged or deployed.
  - `./isolated.sh check`: isolated database on :54339/isodev, dead-loopback provider, no key.
- **Working tree:**
  - 68 pre-existing dirty or untracked entries at task start, from earlier checker work. They were preserved; the start snapshot is described below.
  - 71 entries at the end, plus this report.
- **Start snapshot:** `iso-records/chainctx-start/start-tree.tgz`, SHA-256 `bc44a5fdc322a56eec9c1ab0216b00efd6bb81e0cb1ed2e50b21e5c24bb864cb`. It also holds the start app fingerprint and SHA-256 values of all 318 earlier `iso-records` files.
- **Checker at start:** `equality_claims.py` SHA-256 `7ca9a466…`, the version frozen for the OFF/ON comparison. At the end it is `2ac42310…`.
- **No repository instruction files exist** (no CLAUDE.md, AGENTS.md or CONTRIBUTING.md). The OFF/ON report and the records under `iso-records/offon/` were read and left untouched.

## 3. The saved G8 examiner mistake and the before/after notes

**Problem:** "Cho $a,b,c$ là các số thực dương thỏa mãn $ab+bc+ca=2022$. Tính … $Q$."

**Saved step 3** (step 4 is analogous, for c):

$$2022+b^2 = ab+bc+ca+b^2 = b(a+b) + c(b+c) = (a+b)(b+c).$$

| Link | Members | Status |
|---|---|---|
| 1 | 2022+b² = ab+bc+ca+b² | true under the hypothesis (confirmed, not reported) |
| 2 | ab+bc+ca+b² = b(a+b)+c(b+c) | **false**: they differ by c(a − c); at (1009/2, 2, 2): 2026 vs 1021 |
| 3 | b(a+b)+c(b+c) = (a+b)(b+c) | **false**: 1021 vs 2026 at the same point |
| endpoints | 2022+b² = (a+b)(b+c) | **true**: (a+b)(b+c) − (2022+b²) = (ab+bc+ca) − 2022 = 0 |

The two old step-3 notes refuted links 2 and 3 only, with the exact counterexample. They never mentioned the endpoints. Their last sentence, "Phản ví dụ này chỉ cho thấy bước biến đổi sai, không cho biết đáp số đúng hay sai" ("this counterexample only shows that the transformation step is wrong; it says nothing about whether the answer is right"), did not say that the chain's ends still agree.

**Saved examiner output** (OFF/ON seq 12, G8 ON repetition 1; copied to `tests/fixtures/chain_context_2026_12_01/g8_on_rep1_examiner.json` together with the SHA-256 `217effe1…` of its source `iso-records/offon/live/results.json`):

> Phép biến đổi $2022+b^2 = ab+bc+ca+b^2 = b(a+b) + c(b+c)$ là sai. … Do đó, kết luận $(2022+b^2) = (a+b)(b+c)$ là sai.

The step-4 issue is the same, for $(2022+c^2) = (c+a)(b+c)$. This was reproduced from the saved output only; no examiner call was made.

**Independent check** (`test_g8_endpoints_are_true_independently…`, `iso-records/chainctx/independent_endpoints.py`):
- `expand((a+b)(b+c) − (2022+b²) − (ab+bc+ca−2022)) = 0`, and the same for c.
- The middle links fail at (1009/2, 2, 2), where the hypothesis holds exactly.

**Before** (note 1 of 4, 489 characters):

> Bước 3: phép biến đổi $ab+bc+ca+b^2 = b(a+b) + c(b+c)$ không đúng với mọi giá trị thỏa mãn điều kiện đã cho: tại $a = \frac{1009}{2}$, $b = 2$, $c = 2$ (thỏa mãn $a b + a c + b c = 2022$ (đề bài), $a > 0$ (đề bài), $b > 0$ (đề bài), $c > 0$ (đề bài), $\left(a + b\right)^{2} \left(a + c\right)^{2} \left(b + c\right)^{2} \ne 0$ (đề bài, mẫu số)) thì vế trái $= 2026$, vế phải $= 1021$ (kiểm tra chính xác). Phản ví dụ này chỉ cho thấy bước biến đổi sai, không cho biết đáp số đúng hay sai.

**After** (note 1 of 4, 902 characters; the finding text before "Phạm vi" is unchanged):

> Bước 3: phép biến đổi $ab+bc+ca+b^2 = b(a+b) + c(b+c)$ không đúng với mọi giá trị thỏa mãn điều kiện đã cho: tại $a = \frac{1009}{2}$, $b = 2$, $c = 2$ (thỏa mãn … (đề bài, mẫu số)) thì vế trái $= 2026$, vế phải $= 1021$ (kiểm tra chính xác). **Phạm vi: nhận xét này chỉ nói về mắt nối thứ 2/3 (biểu thức thứ 2 và thứ 3) của chuỗi đẳng thức $2022+b^2 = ab+bc+ca+b^2 = b(a+b) + c(b+c) = (a+b)(b+c)$; mọi giá trị nêu trên chỉ áp dụng cho hai biểu thức đó. Riêng nhận xét này không cho thấy hai đầu chuỗi khác nhau và không cho biết đáp số đúng hay sai. Hai đầu chuỗi $2022+b^2 = (a+b)(b+c)$ được đánh giá riêng: ĐÚNG khi dùng $a b + a c + b c = 2022$ (đề bài) — kiểm tra chính xác, chỉ dùng điều kiện đã cho, không dùng các mắt nối của chuỗi.**

The added paragraph says: this note concerns only link 2 of 3 (expressions 2 and 3) of the chain shown; the values above apply only to those two expressions; this finding alone does not show that the chain's endpoints differ and says nothing about whether the answer is right; the endpoints were assessed separately and are TRUE using the problem's hypothesis, checked exactly without using the chain's own links.

**After** (note 2 of 4, the second link of the same chain, 604 characters). The finding text is unchanged, and the endpoint assessment is not repeated:

> … thì vế trái $= 1021$, vế phải $= 2026$ (kiểm tra chính xác). **Phạm vi: chỉ nói về mắt nối thứ 3/3 của cùng chuỗi đẳng thức ở ghi chú trên (xem đánh giá riêng về hai đầu chuỗi ở đó); không tự cho thấy hai đầu chuỗi khác nhau, không cho biết đáp số đúng hay sai.**

Here the added paragraph says: this concerns only link 3 of 3 of the same chain as the note above (see the separate endpoint assessment there); it does not by itself show that the endpoints differ and says nothing about whether the answer is right.

Notes 3 and 4 (step 4) follow the same pattern for $2022+c^2 = (c+a)(b+c)$, which is also **ĐÚNG**.

## 4. Chain and link representation and association rules

A new field, `LinkCheck.chain` ([equality_claims.py:1405](../../services/api/app/verification/equality_claims.py#L1405)), is set for every link read. It is built in `_Reader.chain` ([:1891](../../services/api/app/verification/equality_claims.py#L1891), [:2078](../../services/api/app/verification/equality_claims.py#L2078)):

| Key | Meaning |
|---|---|
| `id` | `p{part or -}.s{step or F}.c{n}`, where n counts the chains read in that step, in reading order (e.g. `p-.s3.c1`, `pa.s1.c2`, `pb.sF.c1`). It is stable within one solution and scoped to its part and step. |
| `index`, `chains_in_step` | n, and the number of chains the step has ([:1874](../../services/api/app/verification/equality_claims.py#L1874)) |
| `members`, `member_count` | the written members in order, stripped of surrounding whitespace (at most 12 kept, each clipped to 300 characters; the count is always kept) |
| `link`, `links` | 1-based position: the link compares `members[link-1]` and `members[link]` |
| `first`, `last` | the chain's first and last written members |
| `endpoints` | the separate assessment (§5): `this_link`, `not_checked`, `equal`, `conditional`, `unequal` or `unknown` |

**Association rules:**
- Chains are the existing `_chains` splits: rows, separators, "⇒", text and separate `$…$` segments, with no change to how they are cut. Several chains in one step get separate ids, and several parts get separate `p…` prefixes (`test_chains_and_links_are_associated_per_part_step_and_chain`).
- A two-member chain is marked `this_link`, because its single link is the endpoint comparison itself and the note is unchanged. So is "A = e₁ = e₂" where A is defined by e₁ in that sentence.
- The written expressions are kept as written. The display in notes drops only a trailing sentence "." or "," (`_display_member`, [:2459](../../services/api/app/verification/equality_claims.py#L2459)).
- Notes describe the endpoint assessment **once per chain**, on the first note of that chain in note order. A later note about the same chain gets a one-line back-reference. Because notes keep their existing order and the cap is applied at the end, the full description always comes before the back-reference.

## 5. Endpoint-assessment methods, domains and provenance

`_Reader.assess_endpoints` ([:2094](../../services/api/app/verification/equality_claims.py#L2094)) uses only the existing machinery: `_Decider.decide` and `_counterexample`/`_verify_point`. It never uses a theorem prover and never calls the checker recursively.

| Status | When (and only when) | Wording (Vietnamese note) |
|---|---|---|
| `equal`, basis identity | the numerator of first − last is 0: equal wherever both are defined; the written domain guards are listed | "ĐÚNG — … với mọi giá trị làm chúng xác định (…)" |
| `equal`, basis numbers | the same exact number | "ĐÚNG — … cùng một số" |
| `equal`, given trusted conditions | Gröbner remainder 0 modulo facts that are **all trusted** (problem hypothesis, the active case, a substitution) | "ĐÚNG khi dùng {facts} — … không dùng các mắt nối của chuỗi" |
| `conditional` | the same proof, but it used an unverified assertion of the solution | "CHƯA được xác nhận — … chỉ bằng nhau nếu các đẳng thức lời giải tự viết là đúng" |
| `unequal`, basis numbers or constant difference | exact different numbers, or a constant difference with **no** condition used (also when the letters cancel, e.g. x²−1 vs x²+1) | "SAI — tính chính xác / hiệu … luôn bằng $c$, khác 0" |
| `unequal`, basis witness | `_counterexample` finds an exact point satisfying **every** trusted fact and restriction (connected or not), the premises, the chain's written domain guards and the integer domains, where the two endpoints are finite and differ | "KHÔNG bằng nhau tại … (chỉ khẳng định tại điểm này)". If the point also satisfies unproved statements of the solution, the note lists them ("kể cả các đẳng thức lời giải tự viết (…)") |
| `unknown` | anything else: not decided, finite values not decided, no witness (`none`/`limit`/`incomplete`), an endpoint member not read, or a modular solution where "=" may mean "≡" | "CHƯA xác định — … không được coi là đúng hay sai", with the reason when known |
| `not_checked` | chain limit (8), time budget (1 s) or a deadline in the endpoint phase | "chưa được công cụ đánh giá" |

**Provenance and domains:**
- **Facts.** The facts used are those stated *before* the chain (`facts_before`), never the chain's own links. Unreported non-identities of the chain are still stored as facts for later steps, as before, but the endpoint assessment cannot see them. The provenance of each premise (source, trusted) is recorded.
- **Points never prove equality.** "Confirmed" comes only from an exact identity, exact numbers or a zero remainder. `_at_points` never confirms.
- **Witness requirements.** Witness search uses the same requirements as a fact-dependent link refutation:
  - every trusted fact and restriction is required;
  - opaque (unread) letters block the search;
  - the written domain guards of every member of the chain are required;
  - integer domains are respected;
  - the decision's own points are tried as seeds first.
- **Equality is never inferred** from a failed link, a single agreeing point or a failed search.
- **The endpoint phase runs after every link has been read** (`_events`, [:2231](../../services/api/app/verification/equality_claims.py#L2231)):
  - It covers only chains that still have a reportable link at the end (after trial-value suppression), in note order, at most `MAX_ENDPOINT_CHAINS` = 8, within `ENDPOINT_BUDGET_SECONDS` = 1.0.
  - In the bounded child, the existing `final` item is sent **before** the endpoint phase ([:2295](../../services/api/app/verification/equality_claims.py#L2295)). A deadline or failure inside the endpoint phase therefore leaves every link check and the analysis status intact, and the endpoints are marked `not_checked` ("endpoint phase cut off") ([:2336](../../services/api/app/verification/equality_claims.py#L2336)).
- **No feedback into decisions.** Endpoint annotations never change `reportable`, `outcome`, `certified` or `why_not_reported`. This is tested by forcing each status, and an exception, in `test_endpoint_annotations_never_promote_or_suppress_a_link`.

## 6. Examples of equal, unequal and unknown endpoints

All examples are from the regression tests, except G8, b8e, F2 and d797, which come from the saved corpus.

| Chain (failed link in **bold**) | Endpoint status | What the note says about the endpoints |
|---|---|---|
| G8: 2022+b² = ab+bc+ca+b² **= b(a+b)+c(b+c) = (a+b)(b+c)** | equal (trusted hypothesis) | ĐÚNG khi dùng $ab+ac+bc = 2022$ (đề bài) |
| (x+1)² **= x²+x+1 = x²+2x+1** | equal (identity) | ĐÚNG với mọi giá trị làm chúng xác định |
| (x²−4)/(x−2) **= x+3 = x+2** | equal (identity), domain x−2 ≠ 0 | ĐÚNG … ($x - 2 \ne 0$ (bước 1, mẫu số)) |
| x²+y² = (x+y)²−2xy = **16−2·3 = 16−5 = 10** with x+y = 4 (đề bài) and "Vì $xy = 3$" (an unproved assertion) | conditional | CHƯA được xác nhận — chỉ bằng nhau nếu … ($x y = 3$ (bước 1); công cụ chưa kiểm tra …) |
| b8e step 18: 4/3·∜13824 **= 4/3·12√2** = 16√2 | unequal (numbers) | SAI — đầu chuỗi ≈ 14.4576, cuối chuỗi ≈ 22.6274 |
| F2 step 4: **A = (…)** = 4√14+3, with A defined by the problem | unequal (numbers) | SAI — đầu chuỗi = 3, cuối chuỗi ≈ 17.9666 |
| x > 0: **x²+2x = x(x+1)** = x²+x | unequal (witness) | KHÔNG bằng nhau tại $x = 2$ … (chỉ khẳng định tại điểm này) |
| integer x: (x²−2x)/(x−2) = **x = x²−2x** | unequal (witness x = 5) | x = 2 is excluded by the guard, x = 3 is a tie, and 1/2 is excluded by the integer domain |
| x²+4 **= 4x+1 = 4x** | unequal (witness x = 3) | the endpoints agree at x = 2 (a single point), which is never taken as a proof of equality |
| d797 step 4 (hidden by the cap): … = −x(b−c) − y(b−a) + 16 **= 0** | unequal (constant 16) | the first member is identically 16, matching the frozen reference |
| d797 step 7 (hidden by the cap): abx + bcy − ca(x+y) = … **= ax(−y)+cy(−x)** = −xy(a+c) | unequal (witness (6,2,4)) | hypothesis 200 = 200 at the point; endpoints −16 vs 80 |
| x > 0 with x² = 4: **x²+x = x(x+2) = 3x** | **unknown** | true at the only admissible point (x = 2), but not provable with this machinery, so CHƯA xác định |
| prime p (an unread qualifier): **p²+1 = p²+2** = 2p+1 | unknown (witness search incomplete) | CHƯA xác định … (có điều kiện … chưa đọc được) |
| \|y\| = y²+2y+1 **= y²+2y+2** | unknown (member not read) | CHƯA xác định … (có biểu thức không đọc được chính xác) |

## 7. Offline checks and results

| Check | Result |
|---|---|
| New file `tests/test_equality_chain_context.py` (18 tests, covering spec items 1–11 and the assembled examiner input) | **18 passed** |
| Focused suite (chain context, claims, provenance, conditional and domain witness, domain guards, problem context, notes validation, frozen OFF/ON runner, fresh evaluation) | **201 passed** (`iso-records/chainctx/tests-focused.txt`) |
| Full offline backend suite, `./isolated.sh pytest -q` (network guard on, dead provider) | **897 passed, 1 deselected** (879 before + 18 new; `tests-full.txt`) |
| `ruff check app tests scripts` | All checks passed |
| `mypy app` (and the new test files) | no issues in 88 source files |
| `mypy app scripts` | 17 errors in 9 `scripts/` files, the **same 17 in the start snapshot**; none in `app/` or in this task's files |
| Independent SymPy check of every corpus endpoint claim (`independent_endpoints.py`) | **9/9** |
| Earlier tests whose wording depends on the notes | unchanged and passing. The established phrase "không cho biết đáp số đúng hay sai" is kept in every chain note, so `test_g8_captured_steps_3_and_4…` passes as written. No earlier expected result was edited. |

Mapping of spec items to tests:

| Spec item | Test |
|---|---|
| 1 | `test_g8_failed_links_and_independently_verified_equal_endpoints_on_both_paths` (both `analyse` and `analyse_bounded`); `test_g8_endpoints_are_true_independently_and_the_saved_examiner_claim_is_contradicted` |
| 2 | `test_a_false_middle_member_with_equal_endpoints` |
| 3 | `test_endpoints_that_really_differ_at_a_domain_verified_witness` |
| 4 | `test_a_fully_correct_chain_gives_no_note_and_no_assessment` |
| 5 | `test_unresolved_endpoints_stay_unknown` |
| 6 | `test_endpoints_agreeing_at_one_point_are_not_proved_equal` |
| 7 | `test_an_endpoint_equality_resting_on_an_unproved_assertion_is_never_confirmed` |
| 8 | `test_cancelled_denominators_and_integer_domains_keep_their_guards` |
| 9 | `test_chains_and_links_are_associated_per_part_step_and_chain` |
| 10 | `test_unread_conditions_or_members_give_conservative_wording` |
| 11 | `test_endpoint_annotations_never_promote_or_suppress_a_link` (×4); `test_the_conditional_witness_suppression_and_the_note_cap_are_unchanged` (also checks the chain limit); `test_a_deadline_inside_the_endpoint_phase_keeps_every_link` (new child target `tests/equality_chain_targets.py:links_then_spin`). The existing timeout and cancellation tests (`test_a_timeout_keeps_…`, `test_cancelling_the_analysis_kills_its_child`) pass unchanged. |
| Examiner input | `test_the_assembled_examiner_input_carries_the_context_and_rubric_a_is_unchanged`: `critic_user` contains every note, including the G8 endpoint sentence; the SHA-256 of `CRITIC_SYSTEM` equals the frozen rubric A value `bf7f17d9…`; and `acceptance.assess` is unchanged. |

The tests check semantic properties: statuses, ids, positions, premise provenance, witnesses re-evaluated exactly, and the absence of "ĐÚNG" (true) or "là SAI" ("is FALSE") where they would be wrong. Exact text is checked only for the key sentences. These tests establish note accuracy and plumbing; **they do not show any change in examiner behaviour.**

## 8. Corpus comparison

**Corpus:**
- The same saved corpus as the earlier scans: `iso-records/equality-checker/scan.py` sources, read-only, including the running app's saved diagnostics.
- Plus the 11 frozen OFF/ON items: 100 solutions in total.
- Before: `chainctx/dump-before.json`, made with the frozen checker before any edit. After: `dump-after.json`.
- `compare.py` → `comparison.txt`.

**Results:**
- **Decision fields:** none changed in any link check in any solution (part, step, claim, kind, outcome, certified, reportable, why_not_reported, detail, conditional, witness, sides, search outcome).
- **Reportable links:** 29 → 29. **Visible notes:** 23 → 23. Bounded statuses: 100 complete → 100 complete.
- **Changed notes: 8**, in 4 solutions. In all 8 the original finding text is kept word for word as a prefix; only the old "Phản ví dụ này chỉ cho thấy bước biến đổi sai…" sentence is replaced by the scope paragraph.

| Solution | Notes changed | Endpoint claim (reviewed) |
|---|---|---|
| offon:fresh:G8 | 4/4 | steps 3 and 4: **equal** under the hypothesis (independently verified) |
| offon:val:F2 | 2/4 (steps 2 and 4) | step 2: 2√14/(√2−1) ≈ 18.07 vs 4√7−2√14 ≈ 3.10, **unequal**; step 4: A = 3 vs 4√14+3, **unequal** (verified) |
| corpus:b8e4395eb04ef4cc and its OFF/ON copy | 1/2 each (step 18) | 14.4576 vs 22.6274, **unequal** (verified). The step-38 note is a two-member chain, unchanged. |

**Visible notes vs findings hidden by the cap:**
- Only d797 (both copies) has hidden findings: 7 reportable, 4 visible.
- Its 4 visible notes are on two-member chains and are unchanged.
- Its 3 hidden findings include the step-4 and step-7 chains. Their endpoint assessments are recorded but not shown: step 4 is **unequal** by the constant 16, and step 7 is **unequal** at the witness (6, 2, 4). Both were verified independently, and step 4 matches the frozen OFF/ON reference ("the left side equals 16").

**Endpoint statuses over the 29 reportable links:** this_link 17, unequal 8, equal 4, unknown 0, not_checked 0.

**Unexpected changes:** none in decisions. During development, two display problems were found and fixed before the final run:
1. A cancelling-letter difference was shown with internal symbol names (`Vx^{2}`). It is now reported as a constant difference, with a test.
2. Long radical endpoint values were shown in full. They are now given as an exact short form or a decimal.

Neither problem affected any decision.

## 9. Reportable links, acceptance, rubric A and solver settings unchanged

- **Reportable links:** §8 (0 decision changes over 100 solutions; 29 → 29) and the forced-status test in §7.
- **Frozen files** (`iso-records/chainctx/frozen-hashes-check.txt`, compared with the OFF/ON manifest): `expr.py`, `modular_claims.py`, `critic.py`, `acceptance.py`, `prompts.py`, `gateway.py`, `soclaas.py`, `catalog.py`, `config.py`, `sandbox.py`, `billing/budget.py`, `config/models.json`, the OFF/ON runner and `CRITIC_SYSTEM` (rubric A) are all byte-identical. Only `equality_claims.py` changed.
- **Unchanged behaviour:**
  - no defects are produced, and the existing witness requirements, search limits, `MAX_NOTES` = 4, `DEADLINE_SECONDS` = 4.0, sandbox child and cancellation are as before;
  - the solver, models, routing, temperature, reasoning, retries, revision, token limits, cache, hints, tutoring, billing and deployment are untouched.
- **Behavioural changes, listed separately as the task asked:**
  1. `Analysis` gains `endpoint_status` and `endpoint_seconds` (diagnostic records include them).
  2. In `analyse_bounded`, an analysis whose child sent `final` and then timed out or failed **during the endpoint phase** is "complete" with the endpoints `not_checked`. Before this change that situation could not arise, because `final` was the last item.
  3. The diagnostic record (`Analysis.record`) is larger, because each non-confirmed check now carries its chain context.
- **Frozen OFF/ON runner:** `scripts/frozen_offon_evaluation.py` hashes `equality_claims.py` and will now refuse to run. That is intended: the frozen experiment cannot be mixed with this candidate.

## 10. Runtime and note-length impact

| | Before | After |
|---|---|---|
| In-process analysis (100 solutions): median / max / total | 0.0145 / 0.2276 / 3.41 s | 0.0155 / 0.2262 / 3.58 s |
| Bounded analysis: median / max | 0.070 / 0.290 s | 0.071 / 0.309 s |
| Endpoint phase alone (6 solutions with one): max / median | — | 0.0073 / 0.0041 s (`endpoint-timing.txt`) |
| Timeouts (in-process at 20 s; bounded at the 4 s deadline) | 0 | 0 |
| Endpoint status `budget`, `timeout` or `error` on the corpus | — | 0 (6 complete, 94 not needed) |
| Visible note length: mean / max (characters) | 317 / 502 | 457 / 915 |
| All visible notes of one solution: mean / max | 810 / 1980 | 1169 / 3038 (G8) |

The growth comes from the first note of each chain, which adds about 400 characters. A later note about the same chain adds about 115, and the old 85-character sentence is removed. Two-member chains (17 of the 29 reportable links) add nothing.

## 11. Zero provider calls, running app untouched, historical artifacts preserved

- **Provider:**
  - The isolated ledger `llm_calls` (read-only query) shows 157 rows, SGD 0.529885, last call at 2026-12-01 08:59:38Z. That is identical to the end of the OFF/ON run; this task started at 09:14Z.
  - All work ran under `./isolated.sh` (dead-loopback provider, no key) or as plain SymPy.
  - No credentials were loaded, and no wrapper that injects credentials was used.
- **Running app:**
  - `app_fp.sh` start (09:14:43Z) and end (09:35:49Z) are identical apart from the timestamp: same PIDs and start times, HEAD, branch, file and config digests, and database fingerprint.
  - The running app's saved diagnostics were read only, as corpus input, exactly as in earlier scans. Its database and storage were not used for tests.
- **Historical records:**
  - All 318 pre-existing `iso-records` files (OFF/ON experiment, manifests, references and raw results included) match their start SHA-256 values (`shasum -c`).
  - The tree diff against the start snapshot shows only this task's files, plus Hypothesis test-cache files under `services/api/.hypothesis/`, which pytest writes and git ignores.

## 12. Changed files and focused diff

| File | Change |
|---|---|
| `services/api/app/verification/equality_claims.py` | +326 / −13. Docstring section "CHAIN CONTEXT" [:100](../../services/api/app/verification/equality_claims.py#L100); `LinkCheck.chain` [:1405](../../services/api/app/verification/equality_claims.py#L1405); `Analysis.endpoint_status`/`endpoint_seconds` [:1419](../../services/api/app/verification/equality_claims.py#L1419); `_Step.chains` [:1479](../../services/api/app/verification/equality_claims.py#L1479); limits and `_EndpointJob` [:1487–1520](../../services/api/app/verification/equality_claims.py#L1487); `chains_in_step` [:1874](../../services/api/app/verification/equality_claims.py#L1874); context and the job in `chain()` [:1891](../../services/api/app/verification/equality_claims.py#L1891), [:2078–2092](../../services/api/app/verification/equality_claims.py#L2078); `assess_endpoints` [:2094](../../services/api/app/verification/equality_claims.py#L2094); `_short_value` [:2214](../../services/api/app/verification/equality_claims.py#L2214); `_events`/`iter_analysis`/`stream_analysis` [:2231–2308](../../services/api/app/verification/equality_claims.py#L2231); `analyse_bounded` merge and status [:2310–2350](../../services/api/app/verification/equality_claims.py#L2310); note wording `_endpoint_text`/`_display_member`/`_chain_scope` [:2416–2485](../../services/api/app/verification/equality_claims.py#L2416); `examiner_notes` [:2487](../../services/api/app/verification/equality_claims.py#L2487) |
| `services/api/tests/test_equality_chain_context.py` | new, 18 tests |
| `services/api/tests/equality_chain_targets.py` | new child target for the endpoint-phase deadline test |
| `services/api/tests/fixtures/chain_context_2026_12_01/g8_on_rep1_examiner.json` | new: the saved G8 ON-1 examiner issues, with the source path and SHA-256 |
| `iso-records/chainctx-start/`, `iso-records/chainctx/` | the start snapshot and fingerprint, and the comparison tooling and outputs |
| `docs/math-agent/math-teacher-chain-context-notes-report.md` | this report |

The task-only diff is `iso-records/chainctx/focused.diff` (839 lines: `equality_claims.py` against the start snapshot, plus the three new test files). No other existing file was modified.

## 13. Is this candidate ready for a small fresh examiner comparison?

**Yes, as an isolated development candidate, with these conditions:**
- The notes are now accurate about link scope and endpoints on every corpus case reviewed.
- Decisions are provably unchanged on the corpus.
- The extra cost is a few milliseconds.

**The comparison should:**
- Freeze this version (`equality_claims.py` SHA-256 `2ac42310…`).
- Predeclare "a refuted intermediate link reported as a false endpoint or conclusion" as a harm metric, next to the earlier ones.
- Include lessons with long chains whose middle member is false but whose endpoints are right (G8-like) and lessons whose endpoints are really wrong (F2-like). The corpus has only 6 solutions with assessed chains.
- Watch the longer notes; the G8 total is now 3038 characters.

**Not ready for the running app.** Nothing here shows that the examiner reads the new wording correctly. That claim needs the controlled comparison.
