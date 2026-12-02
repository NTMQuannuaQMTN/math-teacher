# Difficult geometry question withheld: investigation and fix

Date: 2026-11-29 · Branch `sprint/model-research` · Starting commit `62d480f`
Artifacts: `services/api/var/geometry-fix-2026-11-29/` (gitignored)

## Summary

- **The withholding was correct.**
  - Both runs of this question (03:25Z, and the "Giải lại" retry at 04:14Z) were withheld because the proofs they produced are invalid.
  - Every one of the 20 blocking examiner findings points to a step that is wrong or unsupported.
  - Three of them also contain a false side remark, but no rejection depended on one.
  - Each finding was attached to the exact solution version reviewed: the stored digests match the stored text.
- **The proofs shown came from the fallback, not the main solver.**
  - In both runs the first solve call, with hidden reasoning ("thinking"), stopped at exactly 24,000 output tokens, the configured limit, and returned no answer.
  - The same happened on the 2026-11-14 run of the same problem: 3 of 3 thinking calls.
  - The pipeline then fell back to plain (non-thinking) attempts. None of those could prove the problem.
- **The setup is not at fault.**
  - The stored question and the formalization are correct, as are the figure and both circle intersections.
  - Exact rational checks on 300 configurations found no orientation or degeneracy problem.
- **Why the reasoning never finishes is not established**, because the hidden reasoning text is never stored.
  - The likeliest mechanism is degenerate repetition. Solve calls sample at temperature 0.2, which is near-greedy. Qwen's documentation recommends 0.6 for thinking mode and warns that greedy decoding "can lead to … endless repetitions."
  - Visible plain replies at 0.2 do loop verbatim until their output limit. This was captured on a dev item with the same failure chain.
- **Fix (one change):** a reasoning round now samples at no lower than the model's documented thinking-mode temperature: 0.6 for `qwen3.8:27b`.
  - Plain calls, JSON repairs, the examiner, the editor, hints, the output limits and the acceptance policy are unchanged.
- **Not verified live.**
  - This question is benchmark item `ptnk-2026-chuyen/4`, which is in the **held-out test split**. The project's live diagnostic tool refuses test items, and I did not bypass that guard.
  - No provider calls were made, and nothing is charged.
  - Whether the change lets the model finish its reasoning is untested. The best next step is a short authorised run on the dev and validation items that show the same failure chain (§10).

## 1. Located question and runs

### The question

| | |
|---|---|
| Stored question | `18fa6d70-e3cb-4562-8f29-9d848d5089df` |
| Document | `554d3146-…` |
| State | version 2, `confirmed`, OCR confidence 0.93, created 2026-11-29 03:24:37Z |
| Earlier upload of the same problem | `7a33e30c-…` (2026-10-31) |
| Benchmark item | `ptnk-2026-chuyen/4` (Phổ thông Năng khiếu 2026, chuyên), **test split** |

The earlier upload had one solve, on 2026-11-14 (`59bb3195`). Its thinking call was cut at 24,000 tokens after 555 s, a plain call was cut at 8,000, and the run failed with `user_budget_exceeded`.

### The two runs today

| Run | Solution | Job | Wall time | Charged | Result |
|---|---|---|---|---|---|
| 1 | `6c690bc8-43d0-42e2-99db-a682ac5cdd78` | `c1523271` | 03:25:56 → 03:41:28 | SGD 0.163076 | UNSOLVED, `acceptance: blocking_findings / proof` |
| 2, "Giải lại" | `c88e274b-3ee5-4aa9-8ba9-9443e5d730e5` | `bc805951` | 04:14:25 → 04:26:58 | SGD 0.174997 | same |

Figures `c70978b6`, `9b42fb47` and `342b80bf` were all built with status ok.

### Transcription

The stored question, the OCR text and the benchmark text all match the screenshot. Both runs saw all three subparts.

**Correction to the transcription in the request.** Part c asks to prove **A, G, D thẳng hàng**, not "A, G, J". A, G, J are not collinear in general: J lies on AI, G lies on AD, and AI ≠ AD.

| Point | Definition | Stored formalization |
|---|---|---|
| L | second intersection of DJ with (I) | `L = intersection{DJ, cI, exclude D}` |
| G | second intersection of (S) with (I) | `G = intersection{cS, cI, exclude D}`, where `cS = circumcircle(I, D, J)` |

The formalization also defines `X = AL ∩ GJ` with the goal `X ∈ (I)`. Both readings are correct.

### The diagram

The rendered figure is correct. I checked this against the problem rather than taking it on trust.

- Labels sit to the upper right of their points, so the dot under the "G" label is on AD, and the "L" dot is on DJ.
- The extra point X is where AL and GJ meet, and it lies on (I).

## 2. The rejected proofs and the examiner's objections

The full texts are in `tests/fixtures/geometry_fix_2026_11_29/captured_runs.json`. These are the original stored attempts (`result.withheld_attempt`), not reconstructions.

### Run 1

Version `a7934f41363414ce`. The examiner reviewed this exact text; the editor's change was reverted.

| Finding | Excerpt from the stored attempt |
|---|---|
| F0, a3 "Sai" | "nên $EF \perp ID$ … Thực tế, $ID$ là đường phân giác góc $A$ nên $ID \perp EF$ tại $K$." |
| F1, a39 "Thiếu" | steps 29–38: "Góc $\widehat{JID}$ và $\widehat{DIA}$? Không chung." … "Có thể $\widehat{IJD} = \widehat{IDA}$ …"; step 39: "Vậy $\triangle IJD \backsim \triangle IDA$ (g.g)." |
| F2, b8 "Thiếu" | step 3 "Ta có $\widehat{IHD} = \widehat{IDK}$ (cần chứng minh)"; step 8 "Lại có $\widehat{IHD} = \widehat{IDK}$ (cmt)." |
| F3, b10 "Thiếu" | step 9 "$\widehat{IJD} = \widehat{IHD}$"; step 10 "cùng chắn cung $ID$" |
| F4, c17 "Sai" | "$\widehat{IGD} = \widehat{IDA}$ … Điều này chứng tỏ $A, G, D$ thẳng hàng" |
| F5, c22 "Thiếu" | step 21 "Dùng tính chất đồng quy hoặc tiếp tuyến."; step 22 "Kết luận …" |
| F6, a25 (defect detector) | step 25 repeats step 21 word for word ("Ta có $ID = r$. $IA = \frac{r}{\sin\frac{A}{2}}$.") |

### Run 2

Version `cbdce764bdc519c0`. The editor's change was kept and re-reviewed. There are 6 fresh findings plus 7 carried over from before the edit.

| Finding | Excerpt |
|---|---|
| F0 a6, F7 a5 | step 6: "Từ $ID^2 = IJ \cdot IA$ … Lại có $\widehat{JID} = \widehat{DIA}$ (cùng góc). Vậy … (c.g.c)" |
| F1 a3 | Part a never derives $ID^2 = IJ\cdot IA$ (steps 1–5 compute angles only). |
| F2 b3, F9 b3 | "$\widehat{IJD} = 90^\circ$ và $\widehat{IHD} = 90^\circ$" |
| F3 b2, F8 b2 | "$\widehat{IHD} = \widehat{IAD}$ (cùng chắn cung $ID$ trong đường tròn $(S)$ cần chứng minh …)" |
| F6 a5 | "Ta có $\widehat{IJD} = 90^\circ$" |
| F10 b4 | "$I, D, J, H$ cùng thuộc đường tròn đường kính $ID$" |
| F4 c2, F11 c2 | "$\widehat{AGD} = 180^\circ$ (do tính chất tiếp tuyến và góc nội tiếp)" |
| F5 c4, F12 c4 | "$\widehat{APG} = \widehat{ADG}$ (cùng chắn cung $AG$). Do đó $P$ nằm trên $(I)$." |

### Pipeline trace

From the trace column plus the ledger rows.

| Run | Calls in order | Stop reason |
|---|---|---|
| 1 | formalize → **thinking solve: 24,000 tokens, 363 s, no answer** → plain solve: 3,288 tokens, the attempt above → examiner: 2 errors, 4 gaps → plain revision: invalid JSON twice (reply + repair) → editor → re-review → edit reverted | A failed plain revision after a usable attempt ends the loop (existing rule). |
| 2 | formalize → **thinking solve: 24,000 tokens, 383 s, no answer** → plain: cut at 8,000 → plain: 1,328 tokens → examiner: 5 errors, 2 gaps → plain revision → examiner: 5 errors, 2 gaps → plain revision: cut at 8,000 → editor (kept, 7 findings carried) | Revision limit reached (5 calls > `max_revisions` 4). |

- Hints were skipped (`not_accepted:blocking_findings`).
- Neither run reached the per-question budget (SGD 0.30) or the time budget (2,400 s).
- Run 2 spent SGD 0.134955 of its 0.174997 (77%) on the three truncated calls, which produced no attempt.

## 3. Objection-by-objection review

Method:
- Each step was compared against an independent proof I wrote for this report. It is in the appendix, and the solver never sees it.
- Every factual claim was checked in exact rational arithmetic on 300 acute triangles with AB < AC (`config_check.py`, output in `config_check.out.json`).

The rational checks are evidence about the configuration only. They prove nothing about a written proof.

| Run · finding | Verdict | Reasoning |
|---|---|---|
| 1 · F0 (a3: ID ⊥ EF) | **Justified.** Its side remark is false. | ID ⊥ BC, not EF: ID ⊥ EF held in 0 of 300 configurations. The examiner's aside "AD (chứa I và D)" is false (I on AD: 0/300), but the objection does not depend on it. |
| 1 · F1 (a39) | **Justified.** | Steps 29–38 test guesses and reject them ("Không"). The g.g similarity in step 39 rests on angle equalities that are never proved. Steps 21–27 do derive ID² = IJ·IA correctly with trigonometric ratios, so the first claim of part a is valid. It is buried in self-correction. |
| 1 · F2 (b8) | **Justified.** | ∠IHD = ∠IDK is stated as "cần chứng minh" (to be proved) and later cited as "(cmt)" (proved earlier). It is never proved. |
| 1 · F3 (b10) | **Justified.** Its side remark is false. | Step 9 depends on the unproved F2. The examiner's added claim that J and H "may lie on opposite sides" of ID is false: they were on the same side in 300 of 300 configurations. |
| 1 · F4 (c17) | **Justified.** | ∠IGD = ∠IDA does not imply that A, G, D are collinear. Step 5, "∠IGD = ∠IHD (cùng chắn cung ID)", is also unjustified. |
| 1 · F5 (c22) | **Justified.** | No argument is given. |
| 1 · F6 (a25) | **Justified.** | Mechanical finding: the step is a verbatim repeat. |
| 2 · F0 (a6) | **Partly false**, but still blocking. | Using ID² = IJ·IA without proof is circular, and that part is justified. The examiner's second point, that ∠JID = ∠DIA is not a common angle, is **false**: J lies on segment IA (300/300), so "góc I chung" with c.g.c is exactly the right argument. The step is still invalid because its premise is unproved. |
| 2 · F1 (a3) | **Justified.** | Part a never proves ID² = IJ·IA. |
| 2 · F2, F9 (b3) | **Justified.** These two are duplicates. | ∠IHD = 90° is false (0/300). |
| 2 · F3 (b2) | **Justified.** | Step 5 infers ∠IHD = ∠IDK from a concyclicity that itself rests on the false 90° claim. |
| 2 · F4, F11 (c2) | **Justified.** These two are duplicates. | "∠AGD = 180°" is asserted with no argument. |
| 2 · F5, F12 (c4) | **Justified.** These two are duplicates. | "cùng chắn cung AG" is meaningless because A is not on (I). |
| 2 · F6 (a5) | **Justified.** | ∠IJD = 90° is false (0/300). |
| 2 · F7 (a5) | **Justified.** | Same circularity as F0. |
| 2 · F8 (b2) | **Justified.** | ∠IHD = ∠IAD is false (0/300). It would need IA = ID, but IA > r. |
| 2 · F10 (b4) | **Justified.** | The conclusion follows from two false right angles. |

None of the findings is left unresolved. No blocking finding was false; three contain a false side remark (run 1 F0 and F3, run 2 F0). Run 2 also lists three duplicate pairs because carried findings repeat fresh ones. That is cosmetic: it does not change the decision.

### Proof quality per subpart

| Part | Run 1 | Run 2 |
|---|---|---|
| a | ID² = IJ·IA valid (trigonometric). Similarity not proved. False steps and self-talk throughout. | Neither claim proved (circular). |
| b | The key angle equality is never proved. | Built on false right angles. |
| c | Collinearity: invalid inference. Concurrency: no argument. | No argument for either claim. |

**Whole question:** both runs were correctly withheld.

## 4. Root cause

### Facts, from stored rows, the ledger and captured evidence

1. The first solve call of every run of this question used hidden reasoning, because geometry starts with thinking. All three ended at **exactly 24,000 completion tokens**, the configured `thinking_max_output_tokens`, after 363 s, 383 s and 555 s, and each was charged about SGD 0.0787.
   - The reply could not be used (`invalid_model_output`), so no attempt came from the reasoning model.
2. Every earlier truncated thinking call that was captured with content returned **0 characters of answer**:
   - `hcm-2025-chuyen/3a`, `haiphong-2025-chuyen-dubi/5a` and `hanoi-2025-chuyen/III.1b`, all dev/validation items, from the 2026-11-28 evidence.
   - So the cut happens inside the hidden reasoning, not while the answer is being written.
3. Across all 98 completed thinking solve calls in the ledger:
   - **22 stopped at exactly 24,000** tokens;
   - only 3 finished between 22,000 and 23,999;
   - the 2,000-token bands below that hold 1 to 10 calls each.
   - This spike at the cap means the cap is cutting calls short.
4. After a failed reasoning call, the existing rules make every later attempt plain, with an 8,000-token limit. On this problem the plain attempts are invalid, and the examiner and acceptance policy correctly withheld them (§3).
5. The visible plain replies show degenerate repetition at temperature 0.2:
   - Run 1's attempt contains a verbatim repeated step and cycles of "… ? Không".
   - On dev item `hcm-2025-chuyen/3a`, which shows the same chain (`tests/fixtures/four_topic_replay/run07.json`), the plain reply repeats two sentences until its 8,000-token cap. 88% of its 60-character shingles are repeats.
   - Two of run 2's plain calls also stopped at exactly 8,000 tokens. Their content was not captured.
6. All solve calls, thinking included, use temperature 0.2.
   - Qwen's model card and quickstart recommend Temperature 0.6, TopP 0.95 and TopK 20 for thinking mode, and warn that greedy decoding "can lead to performance degradation and endless repetitions". ([Qwen quickstart](https://qwen.readthedocs.io/en/latest/_sources/getting_started/quickstart.md.txt), [Qwen3 model card](https://developer.download.nvidia.com/assets/ace/model_card/Qwen3-8B-Instruct.pdf))
   - This guidance is published for the Qwen3 family. A card specific to `qwen3.8:27b` was not checked.

### Hypotheses (unverified, because the hidden reasoning is never stored)

- **H1 (favoured):** the hidden reasoning falls into repetition at near-greedy temperature and runs to the cap. Facts 2, 3, 5 and 6 are consistent with this.
- **H2:** this model needs more than 24,000 tokens of reasoning for a three-part olympiad-style geometry problem.
  - This is also consistent with fact 3.
  - Raising the cap is not a safe remedy. Median throughput is 52 tokens/s and the 10th percentile is 30 tokens/s, so 24,000 tokens already approach the 840 s thinking timeout and SoCLaaS's roughly 900 s stream cut on slow days.
- **H3:** the model cannot find the part-c argument however long it reasons. If H1 or H2 holds, H3 can only be tested after fixing them.

### Ruled out by evidence

| Candidate cause | Evidence |
|---|---|
| A false examiner objection | §3: every blocking finding is justified. |
| Lost dependencies between parts | The problem text includes all subparts; run 1's part b uses part a's result. |
| Misread circles or second intersections | The formalization defines both exactly as stated. |
| Construction or diagram error | The figure checks out (§1), and the sampled checks confirmed parts b and c. |
| Orientation, point order or degeneracy | In all 300 exact configurations: K and G lie strictly between A and D; J and H lie on the same side of ID; H ≠ I, G ≠ D, L ≠ D. The isosceles case is excluded by AB < AC. |
| Findings attached to the wrong version | `digest(stored attempt)` equals both `reviewed_digest` and `solution_digest` in both runs, and every finding names a step that exists. |
| Budget or time limits | Neither run reached the question budget or time budget. The output limit is the binding limit (fact 1). |

### Two other observations, not causes

- **Possible test-split leakage in the prompt.** Two notation examples in `app/solvers/geometry/__init__.py` use this test item's letters: "Gọi P là giao điểm của AL và GJ", added 2026-10-29, and "$\widehat{MLE} + \widehat{ALE} = 180^\circ$. Vậy A, L, M thẳng hàng", added 2026-11-03. They do not give the proof, but the second echoes the official key's final step. I left them unchanged; this is yours to decide.
- **Run 1 stopped early.** It stopped after one failed plain revision, which is the existing rule when a usable attempt exists. With 4 allowed revisions it could have tried twice more. Run 2 used all four plain revisions without producing a valid proof, so this rule did not decide the outcome.

## 5. The change and focused diff

### What changed

- **New catalog field.** `ModelSpec.thinking_min_temperature` sets the lowest sampling temperature for a round that runs with hidden reasoning switched on.
- **Applied only to reasoning rounds.** The gateway applies it only when reasoning is actually sent for that round (`think_now and controllable`).
  - It acts as a floor, so a caller already above it keeps its own value.
  - JSON-repair rounds, which run without reasoning, plain calls and models without the field are unaffected.
- **Recorded for diagnosis.** The temperature actually sent is now recorded on each `format_round` span.
- **Set for one model only.** The field is 0.6 for `qwen3.8:27b`, in both `config/models.example.json` (tracked) and `config/models.json`.
  - `models.json` is gitignored local configuration. A copy taken before the edit is in `snapshot/models.json.before`.
  - Deployed environments need the same line, and running API and worker processes need a restart.

### What did not change

- prompts, schemas and field order;
- model IDs and routing;
- the 24,000-token reasoning limit and the 8,000-token plain limit;
- timeouts and retries;
- the revision loop, the examiner, the editor and hints;
- acceptance, verification, the cache, and the multi-path setting (still off).

The only effect on the multi-path experiment code is that, if it is enabled with reasoning on, its first candidate's reasoning round is raised from 0.2 to 0.6. Its other candidates already sample at 0.7 to 0.8.

### Focused diff

Also saved as `var/geometry-fix-2026-11-29/focused.diff`. The only file modified before this work was `apps/web/next-env.d.ts`, and it is untouched.

```diff
--- a/services/api/app/providers/catalog.py
+++ b/services/api/app/providers/catalog.py
@@ class ModelSpec(BaseModel):
     thinking_timeout_seconds: float | None = Field(default=None, gt=0)
+    # Lowest sampling temperature for a round with hidden reasoning ON (the vendor's thinking-mode setting; Qwen 3.x
+    # documents 0.6 and warns that greedy decoding "can lead to … endless repetitions"). None = the caller's value.
+    # Never applied to plain calls or JSON-repair rounds.
+    thinking_min_temperature: float | None = Field(default=None, ge=0, le=2)
     notes: str | None = None
--- a/services/api/app/providers/gateway.py
+++ b/services/api/app/providers/gateway.py
@@ async def structured(...)
                 think_now = bool(thinking) and repair == 0
+                # A reasoning round samples at no less than the model's documented thinking-mode temperature:
+                # near-greedy decoding of hidden reasoning can repeat itself until the output limit
+                # (ModelSpec.thinking_min_temperature).
+                round_temperature = temperature
+                if think_now and controllable and spec.thinking_min_temperature is not None:
+                    round_temperature = max(temperature, spec.thinking_min_temperature)
                 request = ChatRequest(model=spec.id, messages=conversation, ...
-                                      temperature=temperature, response_schema=schema, schema_name=schema_name,
+                                      temperature=round_temperature, response_schema=schema, schema_name=schema_name,
@@
                 with evidence.span("format_round", round=repair, is_repair=repair > 0, thinking=request.thinking,
-                                   max_tokens=request.max_tokens, timeout_seconds=request.timeout_seconds
-                                   ) as round_span:
+                                   max_tokens=request.max_tokens, timeout_seconds=request.timeout_seconds,
+                                   temperature=request.temperature) as round_span:
--- a/services/api/config/models.example.json   (and the local config/models.json, same line)
+++ b/services/api/config/models.example.json
       "thinking_max_output_tokens": 24000,
-      "thinking_timeout_seconds": 840
+      "thinking_timeout_seconds": 840,
+      "thinking_min_temperature": 0.6
```

### New files

- `tests/test_geometry_fix_regression.py`: 15 tests.
- `tests/fixtures/geometry_fix_2026_11_29/captured_runs.json`: both captured runs, with user, owner and job IDs removed. It contains content from a test-split item; the tests use it only for the acceptance decision and the version association.

## 6. Offline tests and results

### Full suites

| Check | Before | After |
|---|---|---|
| API test suite | **545 passed**, 1 deselected | **560 passed**, 1 deselected (545 + 15 new) |
| Focused run (new, gateway, acceptance, acceptance replay, geometry, multipath, diagnostics evidence, structured mode) | — | **153 passed** |
| `ruff check app tests` | — | clean |
| `mypy app` | — | clean (84 files) |
| Network | — | none: the network guard in `conftest.py` is active, and the ledger has no rows after 04:26:58Z |

### Does the test detect the change?

With `gateway.py` restored to HEAD, 3 of the 15 new tests fail: the ones that check the change. The other 12 check acceptance and version invariants, which must hold either way, and they pass.

### New tests

| Test | What it shows |
|---|---|
| `test_reasoning_round_uses_the_thinking_temperature_floor` | The reasoning round is sent at 0.6; its JSON repair runs without reasoning at the caller's 0.2. |
| `test_floor_applies_only_to_reasoning_rounds` (×4) | Plain calls, calls with no reasoning flag, and callers above the floor are unchanged; 0.0 with reasoning becomes 0.6. |
| `test_model_without_the_setting_keeps_the_callers_temperature` | The default (`None`) changes nothing. |
| `test_shipped_catalog_sets_the_floor_for_the_reasoning_model_only` (×2) | Only `qwen3.8:27b` gets 0.6; its output limit, timeout and structured mode are unchanged. |
| `test_captured_dev_chain_changes_only_the_reasoning_rounds_temperature` | **The demonstrated root cause, on a dev item** (replay of `hcm-2025-chuyen/3a`): the 24,000-token reasoning call with empty content, then the 8,000-token verbatim loop. Replayed before and after the change, every request is identical except the reasoning round's temperature (0.2 → 0.6). The invalid proof is still withheld (`blocking_findings/proof`), with the same digest and findings and no hints. |
| `test_captured_findings_belong_to_the_version_that_was_reviewed` (×2) | **Version association:** the digest of each stored attempt equals its `reviewed_digest` and `solution_digest`, and every finding names an existing part and step. |
| `test_captured_attempt_stays_withheld` (×2) | **The captured invalid proofs stay withheld:** the real sandbox gives the same tool status as live (UNVERIFIED and PARTIALLY_VERIFIED; never VERIFIED from sampled figures), and the captured findings block acceptance. A clean examiner reading of an *earlier* version does not clear the carried findings (`earlier_version`). |
| `test_captured_failure_chain_is_the_output_limit` | Both runs: the first solve call is reasoning, cut at 24,000 tokens, `invalid_model_output`; every later attempt is plain. |
| `test_valid_related_proof_remains_usable` | **A valid related case is accepted:** a correct Grade-9 proof of part a, checked against the stored formalization, is PARTIALLY_VERIFIED and accepted when the examiner finds nothing. The same text with one reported gap is withheld. |

Existing geometry, acceptance and replay tests all pass unchanged, including the 12 captured four-topic replays and their expected decisions.

### Empirical configuration check

This is separate from the proof review. All 25 checks were run on 300 exact rational configurations.

- All 19 problem statements and configuration facts held in every configuration.
- All 6 false claims made in the attempts or objections failed in every configuration.
- In the excluded case AB = AC, J lies on AD, as expected.

## 7. Before and after

| | Before (captured, live) | After (offline only) |
|---|---|---|
| Part a | Run 1: first claim valid, similarity unproved. Run 2: circular. | Not run. |
| Part b | Invalid in both runs. | Not run. |
| Part c | Invalid in both runs. | Not run. |
| Whole question | Withheld twice, correctly. | Unknown. The change cannot be evaluated offline beyond the shape of the requests. |
| Decisions on identical replies | — | Identical (dev replay and captured runs): acceptance is unaffected. |

## 8. Live calls

**None.**
- No session was created and nothing was reserved or charged. The ledger has no rows after the captured run (04:26:58Z).
- The request allowed up to two live runs of this question. I did not use them, because:
  - the question is the test-split item `ptnk-2026-chuyen/4`;
  - `scripts/diagnose_solve.py` refuses test items ("must never guide a change"), and I did not bypass that guard;
  - the allowance covered this question only, not other items.

## 9. Acceptance was not weakened

- None of these files changed: `acceptance.py`, `critic.py`, `editor.py`, `orchestrator.py`, `verdict.py`, `solve_job.py`, `serialize.py`, the tutoring code, the cache, the prompts.
- Blocking findings still block: the captured attempts and a single gap on otherwise valid text are withheld (§6).
- Sampled figures never give VERIFIED; the captured attempts stay UNVERIFIED and PARTIALLY_VERIFIED.
- A clean examiner reading of an earlier version does not clear carried findings.
- Withheld attempts produce no hints, are not trusted by the cache or tutor, and are stored only under `withheld_attempt`. This path is unchanged and still covered by the replay tests.
- An unavailable examiner is unchanged existing behaviour: the lesson is shown on its tool label, with a visible note that the examiner has not re-read it (acceptance report, row 5). It did not arise here, because the examiner reviewed both runs.
- The increase in withheld lessons is **not** claimed as better accuracy. This report claims no accuracy improvement at all.

## 10. Remaining limitations and the single best next task

### Limitations

1. **H1 vs H2 is unresolved.** Hidden reasoning is not stored, so nobody can see whether the 24,000 tokens were a loop or long, genuine search.
2. **The effect of the change is unmeasured.** A temperature of 0.6 also adds run-to-run variance, which helps some runs and hurts others. It may not solve this problem at all (H3).
3. **The change is model-specific.** It is set only for `qwen3.8:27b`, the model the evidence covers. `qwen3.6:35b` also supports reasoning but is used here only for plain calls.
4. **Plain calls still sample at 0.2**, and the captured loops are in plain replies. Qwen's non-thinking guidance (0.7, with a presence penalty) was not applied: it would change every plain answer, and no evidence here isolates it.
5. **Prompt examples echo this test item** (§4); left as is.
6. **The deployed `models.json` needs the same line**, and running processes need a restart.

### Single best next task

Run one new guarded diagnostic session on the **dev and validation** items whose reasoning calls hit the 24,000 limit with empty content: `hcm-2025-chuyen/3a`, `haiphong-2025-chuyen-dubi/5a` and `hanoi-2025-chuyen/III.1b`.
- Use the change and the existing 200,000-character capture.
- Count how many reasoning calls still end at the cap.
- Add a counts-only repetition statistic of the reasoning stream (no text kept) to separate H1 from H2.
- This needs your authorisation: the allowance in this request covered only this test-split question.

## Appendix: independent reference proof

Written by the investigator for this review. It was never given to the solver, and it has not been checked by any model. Configuration facts it relies on (points lying between others, same side of a line) are the ones the exact check confirms, and which Grade-9 keys state without proof.

### a)

- AE = AF (tangents from A) and IE = IF, so AI is the perpendicular bisector of EF. Hence J ∈ AI and EJ ⊥ AI.
- In △AEI, right-angled at E, with altitude EJ: IE² = IJ·IA. Since IE = ID, **ID² = IJ·IA**.
- So IJ/ID = ID/IA, and the angle at I is common (J lies on IA). Therefore **△IJD ∽ △IDA** (c.g.c).

### b)

- ∠AHI = 90° (H is on the circle with diameter AI), and ∠IJK = 90° (K ∈ EF, EF ⊥ AI).
- △IJK ∽ △IHA (right angles, common angle at I), so IJ/IH = IK/IA and IH·IK = IJ·IA = ID².
- Then ID/IH = IK/ID with the angle at I common, so △IDH ∽ △IKD and **∠IHD = ∠IDK**.
- Also ∠IJD = ∠IDA (from a) = ∠IDK (K lies on segment AD) = ∠IHD. J and H lie on the same side of ID, so **I, D, J, H are concyclic**.

### c), collinearity

- Let G′ be the second intersection of AD with (I).
- △AEG′ ∽ △ADE gives AE² = AG′·AD. △AEI gives AE² = AJ·AI. So AG′·AD = AJ·AI.
- Hence △AJG′ ∽ △ADI, so ∠AJG′ = ∠ADI = ∠G′DI. Therefore ∠G′JI + ∠G′DI = 180°, and G′, J, I, D are concyclic: G′ ∈ (S).
- The circles (S) and (I) are distinct, because I ∈ (S), and they share at most two points. Since G′ ≠ D, G′ = G. So **A, G, D are collinear**.

### c), concurrency

- From the previous step, ∠AJG = ∠ADI = ∠IJD (from a) = ∠AJL (vertical angles).
- Let AL meet (I) again at M. As in the collinearity step, AL·AM = AE² = AJ·AI, so L, M, I, J are concyclic.
- Then ∠MJI = ∠MLI (same arc MI) = ∠LMI (IL = IM) = ∠AJL (exterior angle of the cyclic quadrilateral) = ∠AJG.
- So ∠MJI and ∠AJG are vertical angles, and G, J, M are collinear. Therefore **AL and GJ meet at M ∈ (I)**.
