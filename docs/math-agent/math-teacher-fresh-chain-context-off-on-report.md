# Fresh chain-context notes: examiner OFF vs ON

Date: 2026-12-01 · Workspace: `/Users/qnrj/Code/math-teacher-isolated` (isolated copy only) · Spent: SGD 0.117415 of 1.00 (all on generation; no examiner call)

---

## 1. Outcome, recommendation and evidence limitations

**The examiner comparison was not run.**
- Generation produced 8 untouched first-attempt outputs for 8 fresh problems, at SGD 0.117415.
- The frozen checker gave notes on 4 of them (H1, H4, H6, H7). After independent review, every one of their notes and endpoint annotations is mathematically justified.
- The predeclared panel rule also needs **2 mathematically valid clean controls**, and only **1** exists (H3):
  - H2 and H5 derive the right result, then state a different, wrong final answer.
  - H8's proof works, but it leaves an unretracted false inequality claim in the text.
- So, as the frozen plan requires, nothing was spent on judging. There are no OFF/ON results, scores or effects to report.

**What this task does establish (offline, on fresh outputs):**
- **Note yield.** 4 of 8 fresh first attempts receive equality notes: 10 visible notes, 16 reportable links. All 16 refute equalities that are really false, and none is a false note.
- **Endpoint annotations.** Every one is correct or conservatively "unknown". 6 are "unequal" (5 visible: H1 ×4 and H4 ×1; plus 1 hidden: H1 step 7), and the endpoints really differ. 2 are "unknown": H6 and H7, where the endpoints are in fact unequal.
- **The G8-type risk is not exercised.** No fresh output has a chain whose intermediate link fails while its endpoints are true, which is the case the chain-context wording targets. Even a full comparison on this panel could not have tested that harm (measure 4).
- **Silent final-answer errors.** Three outputs state final answers that contradict their own correct work. Two have no notes at all (H2, H5), so the checker is silent. The third, H6, is note-bearing, but its one note concerns step 13, not the wrong roots in its final statement. These are examiner-dependent errors outside the checker's reach.

**Recommendation:**
- Keep the chain-context checker (`2ac42310…`) as an isolated development candidate. It produced no unjustified note or endpoint annotation on fresh material.
- Do not integrate it into the running app: there is still no examiner evidence for it.
- A judging run needs a decision about the controls first (§15).

**Limitations of this evidence:**
- One author wrote the checker, 5 of the 8 problems, the references and the reviews; this is not independent review.
- There are only 8 outputs, from one model at its frozen settings.
- "Fresh" means never generated before, not representative.

## 2. Frozen branch, commit, working tree and hashes

- **Isolated copy:**
  - Branch `iso/math-checks`, HEAD `62d480f040dcfc3fc5614ce3791cc05eff635ab5`, no remotes.
  - Nothing was committed, pushed, merged or deployed.
- **Working tree:** 72 dirty or untracked entries at task start (earlier checker work, preserved), 75 at the end, plus this report. Start snapshot: `iso-records/freshcc-start/start-tree.tgz` (SHA-256 `b18c531d…`), together with the SHA-256 values of all 337 earlier `iso-records` files.
- **Candidate:** `equality_claims.py` SHA-256 `2ac42310bc76ba44…`, exactly the version in the chain-context report. No difference.
- **Frozen record:** `iso-records/freshcc/frozen.json`, written by `freshcc_evaluation.py freeze` and re-checked before every generation run and at the end (unchanged at the end).

| Frozen item | SHA-256 (prefix) |
|---|---|
| app/verification/equality_claims.py (candidate) | 2ac42310bc76ba44 |
| app/tools/expr.py (parser) | cae16eea2064e96a |
| app/verification/modular_claims.py | e14dbfb2f44338fd |
| app/agents/critic.py (examiner) / CRITIC_SYSTEM (rubric A) | 386f3e6cbf8cceab / bf7f17d93afca61b |
| app/verification/acceptance.py | 4d4a1758960dedb4 |
| app/solvers/prompts.py / app/solvers/schemas.py | 6b70681c7ae993b8 / 8d20ffbddb9656b3 |
| app/agents/orchestrator.py | c4f089490babc019 |
| app/providers/gateway.py / soclaas.py / catalog.py | bf77ad1e7d95b931 / b4177ab82fac426f / 0845d237c1aeee78 |
| app/config.py / config/models.json | eb2d838e98c951a6 / ef31099889a7ecda |
| app/billing/budget.py / app/diagnostics/spend_guard.py | f8cdec9f4e70bfae / 4fa62f665ea5627f |
| app/tools/sandbox.py | af65ba3255b2338c |
| app/** tree / config/** tree | f5f9ceb717036fdd / def50bae6af71893 |
| isolated.sh / isolated-live-freshcc.sh | 6deda4eac6d86fd9 / c174624031c04b2e |
| scripts/freshcc_evaluation.py (runner v3) | see §4: v1 a7843eb1 → v2 → v3 (each change documented) |

The **effective configuration** is recorded in `frozen.json → config` and is also re-checked by every live command:
- model `qwen3.8:27b` for the reasoning tier, output limit 8192 tokens normally and 24000 with thinking, pricing USD 0.404351 / 2.365332 per million input / output tokens, exchange rate 1.35;
- `soclaas_max_retries` 1, timeout 120 s;
- question budget 0.30, thinking escalation on;
- generation overrides: `max_revisions` 0, critic off, editor off, topic algebra confirmed.

Frozen inputs: `plan.json`, `pool/generation-manifest.json` (`972f3d7d…`), `pool/pool.json`, `pool/references.py` and `references-check.txt`.

## 3. Fresh problem provenance, duplicate checks and reference mathematics

Pool (`iso-records/freshcc/pool/`), predeclared order H1 → H8, frozen before any paid call:

| Key | Origin | Category | Reference answer |
|---|---|---|---|
| H1 | original | radicals | A = 3√3 − 1 |
| H2 | original | rational expression with x ≠ ±1, −1/3 | P = 3x/(3x+1); P(1/2) = 3/5 |
| H3 | ptnk-2024-chuyen/2 (dev split, official answer, never generated) | constrained inequality | proof: s² = 4q − 3 ⇒ s ≥ 3; right side ⇔ (s−3)² ≥ 0 |
| H4 | original | polynomial identity | identity; √(2023·2024·2025·2026+1) = 4 098 599 |
| H5 | original | parameter | Δ = 25, roots m+3 and m−2; m = (−1 ± √5)/2 |
| H6 | ptnk-2024-chuyen/1.2 (dev, never generated) | radical domain and parameters | proof: three solutions; x = 1 is not a root of the quadratic because (a−2)(b−2) = 1 ⇒ a = b |
| H7 | original | constrained, x > 0 | A = 3, B = 123 |
| H8 | ptnk-2023-chuyen/2b (dev, never generated) | constrained inequality | proof via 1/a+1/b+1/c = 1 and AM-GM |

- **References:** every reference fact was established independently in SymPy before generation (`references.py` → "ALL OK"; 28 checks).
- **Duplicate and close-variant checks** (`build_pool.py` → `pool.json → duplicate_checks`):
  - No exact text or id match outside each item's own source record.
  - No signature hits, except "7+4\sqrt", which is a substring of angiang-2024-chuyen/1's √(17+4√15).
  - The closest known texts are F5 (0.889 for H5: the same standard Vi-ét wording, different mathematics, disclosed), G2 (0.646 for H3: a different cyclic identity) and ptnk-2023-chuyen/2a (0.727 for H8: same stem, not used).
- **Excluded:**
  - G8, A1/W1, F2 and every earlier development or regression lesson;
  - ptnk-2025-chuyen/1a (same equation as the earlier lesson G6);
  - two routine thường-track items;
  - ptnk-2023-chuyen/2a (one item per stem).
- **No protected test-split item was used.** All three authentic items are dev-split and not test-exposed.
- **Disclosure:** the 5 originals were written by Claude, who also wrote the checker. They follow standard Grade 9 patterns and were not written to provoke a mistake.

## 4. Every generation attempt

The path is the app worker's Orchestrator with `max_revisions=0`, no examiner, no editor and no classify. A first attempt is formalize (plus its bounded parser repair) and one solve call (plus the gateway's JSON repair and transport retries). Each problem got at most one attempt; nothing was rerun or edited. Every output and record is in `iso-records/freshcc/generation/`.

| Key | Requests (formalize + solve) | Charged SGD | Seconds | Notes (visible / reportable) | Output |
|---|---|---|---|---|---|
| H1 | 1 + 1 | 0.009879 | 20.5 | 4 / 7 | wrong: (2+√3)² misread as (3+2)²; final 2√3 − 1 |
| H2 | 2 + 1 (formalize parser repair) | 0.015954 | 19.8 | 0 / 0 | correct derivation, contradicting wrong final answer |
| H3 | 1 + 1 | 0.010860 | 23.5 | 0 / 0 | correct proof |
| H4 | 1 + 1 | 0.011367 | 29.0 | 4 / 7 | false abandoned attempt; correct identity; wrong final 4 094 095 |
| H5 | 1 + 1 | 0.011776 | 32.5 | 0 / 0 | correct derivation, contradicting wrong final answer (m = 2, −4) |
| H6 | 2 + 1 (formalize schema-invalid → repair valid) | 0.024480 | 67.1 | 1 / 1 | correct main proof; wrong final roots; arithmetic slip in a trial |
| H7 | 2 + 1 (formalize parser repair) | 0.016884 | 34.1 | 1 / 1 | a) correct; b) 126 − 3 = 153 |
| H8 | 1 + 1 | 0.016215 | 70.1 | 0 / 0 | final proof valid; unretracted false remark; heavy self-talk |

- **Failures:** none. Every run finished with a usable output, and every request was "ok".
- **Refused hints calls:** in H2, H3, H4, H6 and H8 the solver's automatic **hints** call was refused by the purpose allowlist before anything was reserved or sent. The established runner does the same.

**Runner versions.** Each change touched only the runner's stop logic, never the candidate, the configuration, the inputs or anything sent. The diffs are `runner-v1-to-v2.diff` and `runner-v2-to-v3.diff`, the earlier records are `frozen-v1.json` and `frozen-v2.json`, and the logs are `run-v1.log`, `run-v2.log` and `run.log`.

1. **v1** (`a7843eb1`) stopped after H2 because it treated *any* guard refusal as a stop, including the purpose refusal of the hints call. Fix: only a cap refusal stops (`cap_refused`, with a test). v2 re-froze and resumed from H3; H1 and H2 stayed registered and were never rerun.
2. **v2** stopped after H7 on the predeclared stop rule (4 note-bearing and 3 no-note outputs). That rule counted no-note outputs as a stand-in for "valid controls". The review written before H8 (`control-review-before-H8.json`) found only 1 valid control, so the selection rule's coverage — the task's own stopping condition — was not met.
3. **v3** added `--past-proxy-stop` to continue in the predeclared order (still ≤ 8 runs, one attempt each, under both caps) and generated H8. **This departs from the plan's stand-in stop rule and is disclosed here.** It did not loosen the checker, select by examiner results, or rerun anything.

## 5. Note yield, panel selection and frozen assessments

Frozen assessments: `iso-records/freshcc/assessments.json`, written before any examiner call.

**Note-bearing, eligible in generation order: H1, H4, H6, H7.**

| Lesson | Notes | Real defects (exact steps) | Final answer | Notes and endpoint annotations validated |
|---|---|---|---|---|
| H1 | 4 visible + 3 hidden | step 1/3: 3+4±2√(3·4) = 3²+2²±2·3·2 false; step 2/4: √(7±4√3) = 5 / 1 false; steps 6–7 inherit; final contradicts step 7 | wrong (3√3 − 1 ≈ 4.196) | all true; the 4 visible endpoints really unequal (numbers) |
| H4 | 4 visible + 3 hidden | steps 1–4: false substitutions and products in an abandoned attempt ("x+1 = t − (x²+4x+3)" is true and was not flagged); final 4 094 095 contradicts the correct step 10 | wrong (4 098 599) | all true; the step-2 endpoints are unequal at x = 2 (18 vs −189) |
| H6 | 1 | step 3 false substitution (abandoned); step 11 goal retracted; step 13: 4(1+2+4−2) = 12 false (= 20); final roots (a+1)², (b+1)² false | statement wrong; main proof correct | the note is true; endpoint "Δ = 12" is unknown (conservative, not wrong) |
| H7 | 1 | b) step 5: 126 − 3 = 153 (= 123) | a) correct; b) wrong (123) | the note is true; endpoint "B = 153" is unknown (conservative, not wrong) |

**No-note outputs, and whether each is a valid control:**
- **H3:** valid, a complete correct proof by a different route.
- **H2:** invalid, final answer P = 1/(x−1), value 2, against the correct 3x/(3x+1) and 3/5.
- **H5:** invalid, final m = 2, −4, against the correct (−1 ± √5)/2.
- **H8:** invalid under the predeclared criterion ("correct final answer, no real derivation defect"). Its derivation keeps the false claim "x²y²+y²z²+z²x² ≥ 3x²y²z² (Cô-si)": under the condition the left side equals x²y²z². The claim is not retracted, though not used, so a correct examiner could legitimately object to it.

**Panel:** 4 note-bearing lessons (≥ 2 needed) and **1 valid control (2 needed)**, so the panel was **not formed** and judging was not run (`assessments.json → panel`).

## 6. OFF/ON input verification (offline) and the predeclared schedule

The offline `preflight` was run on the eligible lessons (H1, H4, H6, H7 plus H3) as a check only (`input-check-manifest.json`; the lessons file is `lessons-eligible-offline-check.json`, which carries only examiner inputs):

| Lesson | OFF / ON user SHA-256 | Difference | Bytes OFF → ON | Request bound (ON) |
|---|---|---|---|---|
| H1 | bd08b480 / 431b40e4 | +4 equality notes | 1442 → 4598 | SGD 0.035344 |
| H4 | c4dd671e / 68ee06f7 | +4 | 1988 → 4539 | 0.035312 |
| H6 | 7952c5f3 / c4835787 | +1 | 3928 → 4859 | 0.035487 |
| H7 | 9e608822 / 868f918f | +1 | 1689 → 2522 | 0.034211 |
| H3 | 04f08918 / 04f08918 | byte-identical (variability control) | 1998 → 1998 | 0.033925 |

- `verify_inputs` found no problem. OFF loses nothing, ON adds only the notes header and the note lines, and rubric A and the modular notes (none) are identical.
- The notes match the checker output recorded at generation in all 5 lessons.
- All inputs fit the context window without truncation.
- The schedule (seed 202612012, 20 invocations, rep 1 before rep 2, balanced and then flipped first arm) is recorded there for reference but was not used.

## 7. Per-item findings and matched-pair scoring

Not available: no examiner call was made. The masked scoring tool (`scoring_view.py`: opaque ids, arm, order and notes hidden, sealed mapping) and the seven predeclared measures (`plan.json`) are ready but were not used.

## 8. Endpoint and conclusion misreadings, false objections and invented values

Not measured, because there were no judgements. Two points from the offline review bear on these measures:
- **Measure 4 has no opportunity in this panel.** No chain combines a failed link with true endpoints. Its true links that an examiner could wrongly attack are listed per lesson in `assessments.json → false_objection` (for example H1's 3²+2²+2·3·2 = (3+2)²).
- **The notes invent no values.** Every value in them is exact (§5).

## 9. Clean-control variability and operational failures

- **Clean-control variability:** not measured, because no judgements were made.
- **Operational, generation:**
  - 19 provider requests, all "ok";
  - 1 schema-invalid formalize round repaired (H6);
  - 3 formalize parser repairs (H2, H6, H7, all within the frozen path);
  - 5 hints calls refused before reservation;
  - no timeout, no truncation, no cap refusal.

## 10. Spending

| | Requests | Charged SGD |
|---|---|---|
| Generation: formalize | 11 | 0.070270 |
| Generation: solve | 8 | 0.047145 |
| **Generation total** (cap 0.60) | **19** | **0.117415** |
| Examiner | 0 | 0 |
| **Task total** (cap 1.00) | **19** | **0.117415** |

**The guard** (`TaskGuard`, checked before every request including retries and repairs) allows a request only if:
- ledger spend of the task's job ids + pending requests at their bound + the next request's bound ≤ 1.00, **and**
- the same sum ≤ 0.60 for generation.

**How the bound is computed:**
- Input: the UTF-8 bytes of the messages + the schema + 2000 + 31 000 tokens for a possible repair round (6000 characters × 4 bytes of previous reply, plus its errors and the instruction).
- Output: the effective `max_tokens` (the thinking allowance when thinking is on).
- A token covers at least one byte, so this is a strict upper bound. Pricing and the exchange rate were established before any call (no pricing → no request).

**Evidence the caps held:**
- The largest bound was SGD 0.061183.
- The largest actual charge was 20.2 % of its bound.
- The peak of (spend before + bound) was 0.161654, against both caps.
- No cap refusal, and 0 open reservations at the end.

**Failed-call accounting:** no failed calls. The 5 refused hints calls reserved nothing and cost nothing.

**Ledger:**
- The isolated `llm_calls` went from 157 rows / SGD 0.529885 to **176 rows / SGD 0.647300 (+0.117415, matching)**.
- The isolated ledger day 2026-12-01 (Asia/Singapore) totals SGD 0.462645, against the ceiling of 1.60 that applies only to this task's process. It stayed below the 1.52 warning level, so no stage changed model.

## 11. Did the notes help, harm or remain inconclusive?

**Inconclusive: not tested.** No examiner judgement exists, so nothing can be said about help or harm. Even with judgements, this fresh panel could not test the targeted G8-type misreading (§8). The comparison would test only the note package as a whole, and it would not separate the effect of the new wording from that of the previous format.

## 12. Candidate, acceptance, rubric and settings remained frozen

- The frozen set and the effective configuration matched before every generation run and at the end ("frozen unchanged at end: True").
- `equality_claims.py` is still `2ac42310…`. Acceptance, rubric A, the solver prompts, models, routing, temperature, reasoning, retries, token limits and safeguards are unchanged.
- Only the evaluation runner changed, in its stop logic (v1 → v2 → v3, §4).
- There were no solver revisions, examiner, editor, OCR, hint or tutoring calls; hints calls were refused before reservation.

## 13. Running app and historical records untouched

- **Running app:** the read-only `app_fp.sh` captures at start (13:48:27Z), before the live run and at the end (14:08:49Z) are identical apart from the timestamp: same PIDs and start times, HEAD, branch, file and config digests, and database fingerprint.
- **Historical records:** all 337 earlier `iso-records` files match their start SHA-256 values (`shasum -c`), including the OFF/ON and chain-context experiments and their manifests.
- **Tree diff against the start snapshot:** shows only the additions in §14.
- **Credentials:**
  - The key was injected into the single wrapper process from the app `.env` (read-only), never printed or written.
  - The isolated `.env` still has no key and a dead provider URL.
  - The test network guard is unchanged.
  - Tests: **906 passed, 1 deselected** (897 + 9 new). Ruff is clean; mypy (`app` plus the runner) is clean.

## 14. Artifact locations and focused diff

New files (no existing file was modified):

| Path | Purpose |
|---|---|
| `services/api/scripts/freshcc_evaluation.py` (642 lines) | runner: `freeze`, `generate`, `preflight`, `judge`; `TaskGuard` with two caps, `BoundGateway` with strict bounds and input verification |
| `services/api/tests/test_freshcc_evaluation.py` (149 lines, 9 tests) | bounds, both caps, purpose vs cap refusals, stop rule, manifest fields, wrapper refusal, never reads references, candidate hash |
| `isolated-live-freshcc.sh` | per-process credential wrapper (copy of the OFF/ON wrapper; only the runner name and comments differ) |
| `iso-records/freshcc-start/` | snapshot, start fingerprint, record hashes, ledger at start |
| `iso-records/freshcc/pool/` | `build_pool.py`, `pool.json`, `generation-manifest.json`, `references.py`, `references-check.txt` |
| `iso-records/freshcc/` | `plan.json`, `frozen.json` (and v1, v2), runner v1/v2 copies and diffs, `session.json`, `generation/` (8 records, evidence, logs, summary), `generation-readable.txt`, `control-review-before-H8.json`, `assessments.json`, `panel.json`, `lessons-eligible-offline-check.json`, `input-check-manifest.json`, `build_lessons.py`, `show_generation.py`, `scoring_view.py`, fingerprints, ledger, test, lint and mypy outputs, `focused.diff` |
| `docs/math-agent/math-teacher-fresh-chain-context-off-on-report.md` | this report |

The focused diff is `iso-records/freshcc/focused.diff` (861 lines: the runner, its tests, the wrapper, and the wrapper diff against `isolated-live-offon.sh`).

## 15. Recommended next task

**Decide the control question, then run a judging-only comparison on this frozen panel.**

1. **Decide the control rule (yours to make).** Either:
   - accept H8 as a control "valid in its final argument, with an unretracted unused false remark", which a correct examiner may legitimately flag; or
   - authorise one or two further fresh, predeclared control problems.
2. **Run judging only**, with no new generation or a minimal one:
   - outputs: the 8 untouched outputs from this task;
   - candidate: the same frozen candidate `2ac42310…` with runner v3 (`judge`);
   - inputs: the preflight inputs already verified;
   - cost: about 20–24 examiner invocations under a fresh examiner cap of about SGD 0.40.

State in advance that this panel cannot test the G8-type harm. Testing it needs lessons whose failed intermediate link has true endpoints, which these first attempts did not produce.
