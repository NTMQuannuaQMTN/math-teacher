# Reasoning effort, unspecified vs `medium`: a paired diagnostic comparison

Date: 2026-11-29 (all times UTC) · Branch `sprint/model-research` · HEAD `62d480f` plus the uncommitted work snapshotted at the start · Provider: SoCLaaS only
Nothing was committed, pushed or deployed. No historical rows, results files, splits or catalogues were changed.

Artifacts are in `services/api/var/reasoning-effort-2026-11-29/`, which is gitignored and has files with mode 0600:
- `snapshot/`: the starting state (`HEAD.txt`, `status.txt`, `working.diff`, `untracked.txt`, `untracked.tgz`, `untracked.sha256`, both catalogues, `taken_at.txt`).
- `runs/<run_id>/`: `evidence.jsonl`, `summary.json` and `power.json` for each of the four runs.
- `session.json`: the guarded session file.
- `artifacts/comparison.json`: the paired table, built by `scripts/reasoning_effort_experiment.py report`.
- `artifacts/soclaas_openapi.json`: SoCLaaS's public API reference.
- `artifacts/ledger_and_privacy_audit.json`: ledger totals and a scan of the files for credentials and reasoning text.
- `artifacts/focused.diff`: the diff against the starting snapshot.
- `tests-full-before-live.txt` and `tests-full-after.txt`: the full test runs.

The frozen manifest is `docs/math-agent/reasoning-effort-manifest.json`.

## 1. Decision and limitations

**Promising enough for broader development-set testing, not for adoption.** The override stays experimental, and no default changed.

| | A: effort unspecified | B: `medium` |
|---|---|---|
| Reasoning calls that returned a usable answer before the 24,000 limit | **0 / 2** | **1 / 2** (5a) |
| Reasoning calls that ended at the limit with no answer | 2 / 2 | 1 / 2 (3a) |
| Correct final answers | 1 / 2 (5a: right number, **invalid** explanation) | 1 / 2 (5a: right number, explanation missing one graded step) |
| Complete, correct, curriculum-compliant accepted lessons | 0 / 2 | **0 / 2 confirmed**. The accepted 5a lesson is incomplete (§5) and needs human review. |
| Known-invalid attempts withheld | 2 / 2 | 1 / 1 |
| Incomplete lesson accepted | 0 | **1** (5a: the bijection lemma is asserted, not proved) |
| Time · provider calls · ledger cost | 1,349.5 s · 27 · SGD 0.403 | 893.3 s · 18 · SGD 0.245 |

Why promising:
- On `haiphong-2025-chuyen-dubi/5a`, the `medium` reasoning call **finished in 3,817 tokens** (2,902 of them reasoning) and 101 s.
- The same item's reasoning call has stopped at the limit **every time the effort was left unspecified**: 4 of 4 calls (2026-11-28, both temperature-experiment runs, and run 4 here).
- This is the first completion on this item, and it is the outcome the experiment set out to measure.

Why only that:
- **No better lessons.** There is one run per arm per item and one discordant pair; the exact sign test on 1 discordant pair gives p = 1.0. The number of complete, correct, compliant accepted lessons did not improve (0 vs 0).
- **The finished answer is a weaker lesson.** It is shorter, and it skips a step the official marking guide grades. The examiner accepted it anyway.
- **No effect on geometry.** On `hcm-2025-chuyen/3a`, `medium` changed nothing visible: the reasoning call used all 24,000 tokens on reasoning, exactly as in the baseline.
- **The effective effort is unknown in both arms.** SoCLaaS accepted the field, but its replies carry no effort field, and the baseline default is not documented by SoCLaaS.

Faster completion is not treated as improvement here. The lower B cost comes almost entirely from run 3 finishing early.

## 2. Frozen manifest, order and actual starting settings

### Items

Frozen at 12:32:18Z, before any live call. Both are **dev** items in `benchmarks/splits/v1.json`. Neither is in `benchmarks/splits/v1-exposures.json`; the exposed `ptnk-2026-chuyen/4` was not used. The solver received only the problem text and the topic. References appear only in the evidence `question` span.

| Item | Topic / kind | Input SHA-256 | Reference | Reference check |
|---|---|---|---|---|
| `hcm-2025-chuyen/3a` | geometry / prove | `af9624cd99b168d8…` | ∠AKE = ∠AMB; A, K, D collinear (official HCM marking guide) | Reference outline in the temperature report §5. Goals and the facts used held in 300/300 exact rational configurations (`thinking-temp-2026-11-29/artifacts/hcm3a_config_check.out.json`). |
| `haiphong-2025-chuyen-dubi/5a` | number theory / compute | `2e43a35a6b3a3be6…` | 7 (official) | Direct computation gives 7. The official solution was read from the source PDF (SHA-256 `60287a20…`, matching the benchmark's recorded hash). |

The problem text hashed by the evidence equals the manifest hash in all four runs.

### Order

`run-next` enforced this order: the k-th session run had to equal the k-th manifest entry, with the same item, the same effort, and no temperature override.

| Position | Run | Item | Arm | Start → end (UTC) |
|---|---|---|---|---|
| 1 | `20261129T124413Z-365b49` | 3a | A, unspecified | 12:44:13 → 12:59:10 |
| 2 | `20261129T125942Z-fd08ae` | 3a | B, `medium` | 12:59:42 → 13:11:33 |
| 3 | `20261129T131403Z-3ce4b9` | 5a | B, `medium` | 13:14:03 → 13:17:05 |
| 4 | `20261129T131739Z-b9c9e5` | 5a | A, unspecified | 13:17:39 → 13:25:12 |

### Actual starting settings (read, not assumed)

| | Value in effect |
|---|---|
| Catalogue file | `config/models.json` (local, gitignored; no inline JSON). Loaded and printed before the runs. |
| Routing | reasoning and OCR → `qwen3.8:27b`; fast → `qwen3.6:35b` |
| `qwen3.8:27b` | structured output `none`; reasoning via `chat_template_kwargs`; reasoning limit 24,000 tokens and 840 s; plain limit 8,192 (the solver asks for 8,000) |
| `thinking_min_temperature` | **unset** in `models.json` (removed earlier today at your request), so reasoning rounds go out at the solver's 0.2 |
| `thinking_reasoning_effort` | unset everywhere, so no effort field is sent |
| `models.example.json` | still sets `thinking_min_temperature: 0.6`. It is not read by the app; it was left as is and is byte-identical to the snapshot. |
| Solve settings | question budget SGD 0.30; time budget 2,400 s; `max_revisions` 4; escalation on; geometry starts with reasoning; examiner and editor on; multi-path off |
| Daily budget | `normal`: SGD 1.66 spent before the session, against a restricted threshold of 9.00 |

The baseline is labelled **"effort unspecified"**:
- The Qwen3.8 model card says the model's own default is `xhigh`.
- SoCLaaS documents no default.
- Nothing in the replies reports the effort applied.
- So the effective baseline effort is **unknown**, and is not called `xhigh`.

Fingerprints were identical in all four runs:
- catalogue without experiment fields: `f72dc8a25dc8…`;
- settings: `91ad2388a924…`;
- app code: `de43ca0e7735…`.

The full catalogue hash differs only by arm: A `2c70f85b23ad…`, B `61fcddef6035…`.

## 3. Provider parameter mapping and offline request-isolation tests

### Mapping

| Source | What it says |
|---|---|
| SoCLaaS `GET /v1/models` (2026-11-29) | `qwen3.8:27b`: `supported_parameters: ["reasoning", "reasoning_effort"]`, `reasoning.supported_efforts: ["xhigh", "medium", "low"]` |
| SoCLaaS API reference (`artifacts/soclaas_openapi.json`) | Chat completions: "Provider-supported fields and responses pass through"; the request schema has `additionalProperties: true`. `reasoning_effort` is not listed; nothing is said about its default or its interaction with thinking. |
| Qwen3.8-27B-FP8 model card ([huggingface.co/Qwen/Qwen3.8-27B-FP8](https://huggingface.co/Qwen/Qwen3.8-27B-FP8)) | `reasoning_effort` is a **top-level** request field: "`xhigh` (default) … `medium`: balancing accuracy and speed … `low`". Thinking stays under `chat_template_kwargs.enable_thinking`. |

What the app sends:
- **Arm B:** the top-level field `"reasoning_effort": "medium"`, only on rounds with `chat_template_kwargs.enable_thinking: true`.
- **No `reasoning` object** is sent, so there is no conflicting field.
- **Arm A:** the key is absent, not null.

What the replies showed:
- **Medium was accepted.** Both B reasoning rounds returned 200 and streamed normally, with no 4xx error.
- **No reply reports the effort applied.** Every reply's field names were recorded (`chunk.id`, `chunk.model`, `chunk.usage`, `choice.stop_reason`, `choice.token_ids`, …, `delta.content`), and none mentions effort. The effective effort is therefore **"unknown"** in all four runs.
- **The usage numbers do help.** They report `completion_tokens_details.reasoning_tokens`, a count only, which shows how much of each call was hidden reasoning (§4).

### Code (opt-in; production behaviour unchanged unless the field is set)

- `ChatRequest.reasoning_effort` (`low` / `medium` / `xhigh` / None). `SoclaasProvider.build_payload` adds the top-level field only when it is set.
- `ModelSpec.thinking_reasoning_effort`, default None and marked EXPERIMENTAL. The gateway passes it only when that round has reasoning on (`think_now and controllable`). It is never passed for the JSON repair round, plain calls, calls with no thinking flag, or models without thinking control. The `format_round` evidence records the value sent.
- The SoCLaaS stream reader records, through evidence only, the **names** of the reply's fields and the **numeric** usage leaves. It records no content and nothing when not recording.
- `scripts/diagnose_solve.py --reasoning-effort medium` replaces the gateway's catalogue, inside that process only, with a copy in which the reasoning model has `thinking_reasoning_effort: "medium"`. The config files and other processes are untouched. Each summary records:
  - `reasoning_effort_override`;
  - `effort_check`: the effort sent on each reasoning round, any effort on other rounds, rejected rounds, `valid_for_requested_effort`, the reply field names and usage keys, and `effective_effort_reported`;
  - the fingerprints.
- A 400 on an effort round is `bad_request`, which is not retried. `diagnose_solve.py` then exits with code **2**, and the driver refuses to start further runs. A rejected effort can therefore never be relabelled as a medium result.

### Offline tests (`tests/test_reasoning_effort_experiment.py`, 12 tests, all passing)

| Test | Shows |
|---|---|
| `test_the_payload_carries_effort_only_when_set` | Unset effort: no `reasoning_effort` and no `reasoning` key. `medium`: exactly one extra top-level key. Invalid values are refused. |
| `test_on_the_wire_only_the_reasoning_round_differs` | The real gateway and adapter over mocked HTTP. Only the reasoning round carries `medium`. The JSON repair after it has reasoning off and no effort. With that key removed, the bodies are identical between arms, including temperature 0.2. |
| `test_plain_calls_never_carry_effort` (×2) | `thinking=False` and `thinking=None` calls never carry the field, even when the catalogue sets it. |
| `test_a_rejected_effort_is_a_visible_bad_request` | A mocked 400 gives `bad_request`, is not retried, is recorded as a rejected round, and makes `exit_code` return 2. |
| `test_reply_field_names_show_whether_an_effective_effort_is_reported` | Without an effort field in the reply, the result is "unknown". With an echoed field it is detected. Usage keys are recorded. No key or reasoning text appears in the evidence. |
| `test_the_arms_differ_only_in_effort_on_reasoning_rounds` | The full diagnostic script, offline, in both arms with identical scripted replies. Every request matches except the reasoning round's effort, and the payloads are identical apart from that key. The spend guard allowed exactly the number of requests sent, with 0 pending. The acceptance records are identical. Fingerprints match except the full catalogue hash. The session records the effort. |
| `test_a_rejected_effort_is_reported_not_relabelled` | A scripted 400 on the reasoning revision: `rejected_rounds` 1, `valid_for_requested_effort` false, exit code 2, and the guard still covers every call. |
| `test_the_order_is_frozen` | A→B, B→A order; SGD 1.50 and 4 runs. |
| `test_next_run_refuses_divergence_and_stops_after_a_rejection` | A wrong effort, a temperature override or a reordered run is refused. Nothing starts after a rejected effort. |
| `test_freeze_refuses_test_and_exposed_items` | Test and exposed items stop the freeze; nothing is substituted. |
| `test_only_valid_matching_pairs_are_paired` | A missing arm, a rejected or unsent effort, or a temperature difference is never reported as a pair. |

## 4. Paired per-question results

"Cap" means the call stopped at exactly 24,000 completion tokens with `finish_reason: length`. Reasoning tokens are SoCLaaS's `completion_tokens_details.reasoning_tokens`.

| Item | Arm | Reasoning call: tokens (reasoning) · time · answer chars · outcome | Solve attempts (plain) | Invalid solve replies | JSON repairs | Final | Acceptance |
|---|---|---|---|---|---|---|---|
| 3a | A | 24,000 (23,698) · 299.2 s · 0 · **cap** | 5 (4) | 6 (cap + 5 invalid JSON) | 3 | proof claimed | **withheld**: blocking findings |
| 3a | B | 24,000 (**24,000**) · 298.7 s · 0 · **cap** | 5 (4) | 5 (cap, 2 plain cut at 8,000, 2 invalid JSON) | 1 | proof claimed | **withheld**: blocking findings |
| 5a | B | **3,817 (2,902) · 100.6 s · 1,807 · finished, valid** | 2 (1) | 0 | 1 (examiner) | **7** | **accepted**: UNVERIFIED, COMPLIANT, examiner no findings, 4 hints |
| 5a | A | 24,000 (23,485) · 298.7 s · 0 · **cap** | 5 (4) | 1 | 1 | **7** | **withheld**: blocking findings |

Both pairs are complete and matched (`comparison.json`, `complete_pair: true`):
- arm A sent no effort on any round;
- arm B sent `medium` on its one reasoning round and on no other round, and was not rejected;
- inputs, the catalogue without experiment fields, settings, code and all temperatures match. Reasoning went out at 0.2 in all four runs; every other round at 0.0 or 0.2.

In all three capped calls, reasoning took ≥ 97.9% of the 24,000 tokens. The limit was hit inside the reasoning, not while writing the answer. This shows where the tokens went; it does not show that the reasoning repeated itself.

## 5. Mathematical correctness and acceptance review

Each final attempt was read step by step against the reference. For 5a the reference is the official solution, which proves that a⁷ ≡ b⁷ ⇒ a ≡ b (mod 107) using Fermat, cites Fermat and Wilson without proof, and reaches T ≡ 7. Numeric checks were used only to test specific claims.

| Run | Review | Withheld or accepted correctly? | Examiner |
|---|---|---|---|
| 1 · 3a A | **Invalid.** Step 2 puts A, B, E, F on a circle with diameter AB, which is meaningless because F lies on AB. Step 12 claims ∠AMB = ∠AMC. Step 19 claims EF ⊥ AH. Steps 20–35 loop ("Không rõ", "Không đủ") and never prove collinearity, yet the conclusion says it was proved. | Withheld: correct | Justified; it also flagged the verbatim repeats. |
| 2 · 3a B | **Invalid.** "ABEC is cyclic" (false); EF ∥ BC (false, 0/300 configurations); "K lies on AM" and N = K (both false, 0/300); a "symmetry" argument for collinearity. | Withheld: correct | Justified (steps 1, 2, 7, 9, 10). |
| 3 · 5a B | **Correct answer, incomplete explanation.** Steps 1–2 and 4–7 are right: f(107) ≡ 1, f(1) = 7, the telescoping to 105!/105!, and modular division by 105! ≢ 0. **Step 3 asserts** that x ↦ x⁷ is a bijection "because gcd(7, 106) = 1" in the group ℤ*₁₀₇, with no proof. The official guide awards a separate 0.25 point for proving exactly this, and the group language is beyond Grade 9. | **Accepted, but should need human review.** The lesson shown is not complete. | **Missed the gap.** In the temperature experiment, run 4, the examiner flagged the same kind of step. |
| 4 · 5a A | **Correct answer, invalid explanation.** Step 5 correctly gives (x⁷)¹⁵ · x ≡ 1, but step 6 concludes x⁷ ≡ x⁻¹. That is false for 104 of 105 residues (x = 2: 2⁷ ≡ 21, 2⁻¹ ≡ 54). So step 9's P(x) ≡ −x⁻¹ is also false (P(2) ≡ 20, not 53). The product of the false factors happens to equal the true product (1), so the 7 is right by coincidence. Step 3's "proof" of Fermat trails off. | Withheld: correct, though for an incomplete reason | **Missed the false step.** It blocked only on "Fermat cited without proof". The official solution itself cites Fermat without proof, so that objection is too strict. |

Summary:
1. Usable reasoning answers before the limit: A 0/2, B 1/2.
2. Correct final answers: A 1/2, B 1/2, both on 5a. Neither arm produced a valid 3a proof.
3. Complete, correct, compliant accepted lessons: **A 0, B 0 confirmed.** B's accepted 5a lesson lacks a graded step.
4. Invalid attempts withheld: A 2/2, B 1/1. **One incomplete lesson was accepted (B, 5a).**

Hints of the accepted lesson: four hints, mathematically sound. The last one gives away the intermediate result (∏ = 1), and one repeats the unproved "gcd(7, 106)" shortcut.

**Needs human review:**
- whether run 3's lesson should count as acceptable at chuyên level without the bijection proof;
- the examiner's inconsistent treatment of this lemma and of Fermat citations.

**Correction to the temperature report:**
- In its §5, run 4, I called the unproved Wilson/Fermat citations a possible curriculum-check gap.
- The official 5a solution cites both theorems without proof, so citing them is acceptable at this level.
- The real defects there were the wrong order argument and the out-of-curriculum group theory.

## 6. Completion, latency, tokens and spending

| | A: unspecified | B: `medium` |
|---|---|---|
| Reasoning calls | 2 | 2 |
| Reasoning completion tokens (reasoning share) | 48,000 (47,183) | 27,817 (26,902) |
| Reasoning time | 597.9 s | 399.3 s |
| Plain solve attempts | 8 | 5 |
| Invalid solve replies | 7 | 5 |
| JSON repairs | 4 | 2 |
| Run time (total of 2) | 1,349.5 s | 893.3 s |
| Provider calls | 27 | 18 |
| Tokens, prompt / completion | 153,168 / 100,436 | 82,668 / 63,036 |
| Ledger charged | SGD 0.403479 | SGD 0.245485 |

| Run | Time | Calls | Tokens (p / c) | SGD |
|---|---|---|---|---|
| 1 · 3a A | 896.9 s | 14 | 89,592 / 63,965 | 0.252392 |
| 2 · 3a B | 711.3 s | 9 | 40,956 / 54,027 | 0.194400 |
| 3 · 5a B | 182.0 s | 9 | 41,712 / 9,009 | 0.051085 |
| 4 · 5a A | 452.6 s | 13 | 63,576 / 36,471 | 0.151087 |

How to read these numbers:
- **Throughput was steady:** 80 tokens/s on all three capped calls (≈ 299 s for 24,000 tokens), so server load was similar across arms.
- **3a's difference is the fallback, not the reasoning.** On 3a, B cost less because its plain fallback produced fewer invalid replies. Both reasoning calls were identical in length.
- **5a's difference is the early finish.** B finished reasoning at 3.8k tokens.

**Session (one new guarded session):**
- Allowance SGD 1.50, 4-run limit, minimum SGD 0.40 to start a run: none raised.
- 4 runs started and 4 finished.
- Ledger: **45 rows, all `ok`, SGD 0.648964**, with 0 open reservations.
- **0 calls from other jobs** in the 12:44:13–13:25:12 window.
- No provider failures, transport retries or timeouts.
- The spend guard allowed exactly as many requests as the ledger has rows in every run (14, 9, 9, 13), with 0 refused and 0 pending.
- No paid probe calls. The only other request was the unbilled public `openapi.json`.

## 7. Interruptions, failures and incomplete pairs

- **Sleep during runs: none that suspended a run.** Wall-clock and monotonic times agree to within 0.1 s in all four runs.
- **Lid closed during run 2:**
  - At 13:03:23Z the Mac logged "Entering DarkWake state due to 'Clamshell Sleep'" (on AC).
  - Under `caffeinate -dims` it stayed in DarkWake and the run continued normally.
  - Real sleep began at 13:11:33Z, the moment run 2 ended and its caffeinate exited, and lasted 111 s, between runs.
  - From run 3 on, the driver itself was also wrapped in `caffeinate -dims`, which made no change to the solve. Runs 3 and 4 logged no sleep events.
  - Power: the Mac was charging throughout (46% at run 1's start, 80% and on AC from run 3).
- **Failures, rejections, incomplete pairs, exclusions or replacements:** none.
- **Side effect on your own solve (caused by this work):**
  - Your local API server runs `uvicorn --reload`.
  - I edited `app/providers/*.py` at 12:28:55Z, 62 s after your app's solve `1c5ee8e7` started its reasoning call (12:27:53Z). The server reloaded and the in-flight solve was lost.
  - Its reservation stayed open and **expired at 12:48:01Z, charged SGD 0.081076** under your job, not this session. That job may show as unfinished in the app.
  - No records were changed. No `.py` file was edited while the live runs were in progress.

## 8. Exact tests run and results

| Check | Result |
|---|---|
| `uv run pytest -q tests/test_reasoning_effort_experiment.py` | **12 passed** |
| Full API suite before the live runs (`caffeinate -dims uv run pytest -q`) | **581 passed**, 1 deselected (107.1 s): the previous 569 plus 12 new |
| Full API suite after the live runs | **581 passed**, 1 deselected (98.7 s) |
| `uv run ruff check app tests scripts` | clean |
| `uv run mypy app` | clean (84 files) |
| `mypy reasoning_effort_experiment.py diagnose_solve.py`, run from `scripts/` | clean. Run from `services/api`, the sibling import is not resolved, the same pattern as the existing `evaluate.py` → `run_benchmark`. |
| Network during tests | none (the existing guard; transport tests use `httpx.MockTransport`) |

The existing acceptance, geometry, replay, diagnostics and structured-mode tests all pass unchanged. That includes the temperature-experiment tests, which still check that the temperature override and its fingerprint key behave as before.

## 9. Focused diff against the starting snapshot

The full diff is `artifacts/focused.diff`, 841 lines. Files changed since the snapshot:

| File | Change |
|---|---|
| `app/providers/base.py` | `ReasoningEffort` literal; `ChatRequest.reasoning_effort` (default None) |
| `app/providers/catalog.py` | `ModelSpec.thinking_reasoning_effort` (EXPERIMENTAL, default None) |
| `app/providers/gateway.py` | passes the effort only on reasoning-on rounds; records it on `format_round` |
| `app/providers/soclaas.py` | top-level `reasoning_effort` only when set; metadata-only capture of reply field names and numeric usage (`_numbers`) |
| `scripts/diagnose_solve.py` | `--reasoning-effort`, `with_reasoning_effort`, `effort_check`, `exit_code` (2 = effort rejected), fingerprint without experiment fields, the effort on each round, the session's `reasoning_effort` |
| `scripts/reasoning_effort_experiment.py` (new) | `freeze`, `plan`, `run-next` (order enforced, stop after rejection, `caffeinate -dims`, power log), `report` |
| `tests/test_reasoning_effort_experiment.py` (new) | the 12 tests in §3 |
| `docs/math-agent/reasoning-effort-manifest.json` (new) | the frozen manifest |

Not changed: both catalogue files (byte-identical to the snapshot), prompts, schemas, limits, timeouts, retries, temperatures, verification, curriculum, examiner, editor, hints, acceptance and multi-path.

## 10. The single best next task

**A broader paired dev-set test of `medium` against effort unspecified, judged on lessons, not on completion.**

- Use the dev and validation items whose reasoning calls hit the 24,000 limit in recent evidence (3a, 5a, and others found by scanning `var/**/evidence.jsonl` for capped reasoning rounds).
- Run at least 2 runs per arm per item, in a counterbalanced frozen order, under one guarded session sized for it. This needs your authorisation and allowance.
- Score each run by the three measures that matter:
  - reasoning completion;
  - a correct and **complete** explanation, read against the official solution;
  - the acceptance decision.

Add a check of whether the examiner catches missing graded steps. In this session it missed one gap (run 3) and one false step (run 4). An effort setting that finishes faster but writes thinner arguments would get through the examiner more often, which is the opposite of what the product needs.
