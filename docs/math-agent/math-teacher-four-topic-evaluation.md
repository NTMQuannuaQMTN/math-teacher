# Math Teacher: four-topic evaluation of the SoCLaaS structured-output fix

Date: 2026-11-28 (all run times UTC). Branch `sprint/model-research`. Nothing was committed, pushed or deployed.

Artifacts: `services/api/var/four-topic-2026-11-28/artifacts/`
- `summary.json`: per-question results, per-topic counts, request statistics and ledger.
- `evidence.jsonl`: the 844 evidence records from the 12 runs.
- `runs/*.summary.json`: one summary per run.
- `session.json`: the session file.
- `focused.diff`: the diff against the starting snapshot.

The snapshot of the starting state is in `services/api/var/four-topic-2026-11-28/start-snapshot/`. It holds 38 uncommitted entries, and the SHA-256 of `git diff HEAD` starts with `91d3e9616b30609d`. All of that earlier uncommitted work is preserved.

## 1. Decision

**Keep the change.** `qwen3.8:27b` and `qwen3.6:35b` now send no server-side structured-output parameter.

| | Overnight baseline (`json_object`) | This evaluation (`none`) |
|---|---|---|
| Provider calls | 42 | 105 |
| Backend conflicts | 12 | **0** |
| Other instant server errors | 7 | **0** |
| All provider failures | 19 (45%) | 4 (3.8%): 3 timeouts, 1 connection |
| Usable replies per call | 18/42 (43%) | 86/105 (82%) |
| Completed replies that were valid | 18/23 (78%) | 86/101 (85%) |
| Completed replies that were incomplete JSON | 0/23 | **7/101 (6.9%)** |

Two of the four failures this session were caused by the machine sleeping, not by SoCLaaS (see §8).

**The cost of the change.** Without server-side JSON mode, the model sometimes stops in the middle of a JSON string.
- 7 of 101 completed replies were invalid JSON with `finish_reason: stop`, well below the token limit.
- They all occurred in 2 runs (7 and 12), inside long self-correcting passages. One more reply had an unescaped `"`.
- They cost SGD 0.118 (9.4% of spend). They were absorbed by the existing single repair or by the next solve attempt.
- They did not cause a returned wrong answer. They did waste time and money.

On balance, removing 12 conflicts and 7 undetailed failures per 42 calls outweighs this. The comparison is not controlled, though: different items, a different day, n = 1 per item (see §6).

## 2. The change and the models

The edit is to the model catalogue only: `structured_output` changed from `"json_object"` to `"none"`.

| Model | Routed as | Before | After |
|---|---|---|---|
| `qwen3.8:27b` | reasoning, ocr | `json_object` | `none` |
| `qwen3.6:35b` | fast | `json_object` | `none` |
| `qwen3-vl:32b` | not routed | `json_object` | `json_object` (unchanged) |

It is applied in two places:
- `services/api/config/models.json`: the local catalogue, which is gitignored.
- `services/api/config/models.example.json`: the tracked template.

Both have a `_comment` note explaining the reason.

What mode `none` does:
- `SoclaasProvider.build_payload` leaves the `response_format` key out entirely (it is never sent as null). The adapter code is unchanged.
- The gateway still adds the same schema instruction to the system prompt.
- Every reply is still validated locally, with the same single bounded repair (`max_repair_attempts = 1`).

Nothing else changed: model IDs, prompts, reasoning settings, output limits, retries, step recovery, verification, curriculum, examiner, editor and hints are as before. No retries or fallbacks were added. Multi-path experiments remain disabled.

Two diagnostic additions, which do not affect solving:
- `app/diagnostics/evidence.py` gains `failure_class` and `failure_counts`. They tell a `backend_conflict` apart from other provider errors.
- `scripts/diagnose_solve.py` records `structured_modes` and `provider_failures_by_class` in each run summary.

**Untested side effect:** OCR also routes to `qwen3.8:27b`, so image transcription now runs without JSON mode too. This evaluation was text-only, so OCR was not exercised live.

## 3. Manifest and sources

The manifest is `docs/math-agent/four-topic-manifest.json`, frozen at 04:59:18Z before the first run.
- It lists 12 authentic items from `benchmarks/authentic/exams-2023-2026.jsonl`: 3 per topic, one each at easy, medium and hard.
- Each entry records the exact input, its SHA-256, the topic, the reason for its difficulty level, the reference and the reference source.
- The input hash recorded in every run's evidence matches the manifest.
- The solver received only `problem_text` and the topic (`diagnose_solve.py:208`). References appear only in the evidence `question` span, which is used for evaluation.

Every item was text-only (`has_diagram: false`). Transcriptions are marked `transcribed_needs_review` in the benchmark. I checked them against the source PDFs for the geometry items and the two named algebra items, and checked every reference by computation or against the written solution:
- 2b = 57/4.
- 1.1: three solutions, all with x = y = z.
- Quảng Nam 6: 8 pairs.
- 4.1: (1, 59) and (59, 1).
- dự bị 5a = 7.
- II.7 = 3.
- PTNK 3a: only 2 is possible.
- Hải Phòng 5b = 10.

For the three geometry references I read the solutions in the PDFs (page numbers are in the manifest).

**Gaps in the manifest:**
- No easy, text-only geometry item with a trusted reference exists in the dev split. `hanoi-2025-chuyen/IV.1` was therefore taken from the **validation** split.
- The geometry references are teacher solutions (Hà Nội, KHTN) or an official marking guide (HCM). Two of those PDFs are scans, read from rendered page images.

## 4. All 12 items

Run order: easy algebra first, then one item from each other topic, then the rest. **None were skipped, and every run was used.** No item was repeated, and none of the 4 optional probes was used.

| # | Item | Topic | Level | Split | Kind | Reference |
|---|---|---|---|---|---|---|
| 1 | hcm-2025-thuong/2b | algebra | easy | dev | compute | 57/4 (official) |
| 2 | quangnam-2025-chuyen/6 | number theory | easy | dev | solve | 8 pairs (official) |
| 3 | hanoi-2025-chuyen/IV.1 | geometry | easy | validation | prove | BHCK is a parallelogram (teacher) |
| 4 | quangninh-2025-thuong/II.7 | combinatorics | easy | dev | compute | 3 (official) |
| 5 | ptnk-2024-chuyen/1.1 | algebra | medium | dev | solve | x = y = z ∈ {0; ±1/√2} (official) |
| 6 | dongnai-2024-chuyen/4.1 | number theory | medium | dev | solve | (1; 59), (59; 1) (official) |
| 7 | hcm-2025-chuyen/3a | geometry | medium | dev | prove | △AEK ∼ △ABM; MDKN cyclic (official guide) |
| 8 | ptnk-2023-chuyen/3a | combinatorics | medium | dev | compute | 2 (official) |
| 9 | hanoi-2025-chuyen/III.1b | algebra | hard | dev | compute | 8 (teacher) |
| 10 | haiphong-2025-chuyen-dubi/5a | number theory | hard | dev | compute | 7 (official) |
| 11 | khtn-2025-vong2/III.1 | geometry | hard | dev | prove | △HOM ∼ △KON; OM/ON = AF/AE (teacher) |
| 12 | haiphong-2025-chuyen/5b | combinatorics | hard | dev | compute | 10 (official) |

## 5. Results

**Attempt codes:**
- **P** is a plain attempt and **T** is a thinking attempt.
- "Returned correct" means a correct final answer or a proof that holds up against the reference.
- "Correctly declined" means the app returned UNSOLVED for a problem it could not prove.
- I reviewed each geometry proof by hand against the reference. Sampled figures check only the statement, so they are not counted as proof.

### Per question

1. **2b (algebra, easy): VERIFIED (exact value). Correct (57/4); valid explanation; COMPLIANT.**
   - Attempts: P answered "10" (refused) → T timed out (machine asleep) → P gave 57/4, but the examiner caught step 5 saying 65/4 → P answered 65/4 (refused) → P gave 57/4 with a clean explanation.
   - Contradictions occurred only in attempts that were not returned.
   - No conflicts. 1 failure (the timeout during sleep). 0 repairs.
2. **Quảng Nam 6 (number theory, easy): PARTIALLY_VERIFIED (integer search over [−60, 60]). Correct (8 pairs); valid (parity, then mn = 35); COMPLIANT.**
   - The first P listed (±12, ±10) and was refused. T fixed it.
3. **Hà Nội IV.1 (geometry, easy): PARTIALLY_VERIFIED (statement holds on 24 sampled figures; steps not machine-checked). Valid proof, same method as the reference (BHCK is a parallelogram); COMPLIANT.**
   - One T attempt.
4. **Quảng Ninh II.7 (combinatorics, easy): UNVERIFIED (no template). Correct (3); valid mod-10 invariant proof; COMPLIANT.**
   - The first P answered 10 while its own steps concluded 3. The examiner caught it.
   - 1 repair (examiner text `string_too_long`). 1 truncated reply.
5. **PTNK 1.1 (algebra, medium): VERIFIED (SymPy finds exactly 3 solutions). Correct; valid; COMPLIANT.**
   - The first P gave only (0, 0, 0) and was refused.
6. **Đồng Nai 4.1 (number theory, medium): PARTIALLY_VERIFIED (search over [1, 60]). Correct; the steps are valid; COMPLIANT.**
   - **Contradiction:** `approach_vi` says d²(ab + 2) = 61, while the steps correctly use d(ab + 2) = 61.
7. **HCM 3a (geometry, medium): PARTIALLY_VERIFIED (statement holds on 24 sampled figures). The returned proof is invalid; COMPLIANT_WITH_WARNINGS (self-talk, separate recheck).**
   - **First error, step 3:** the angle equalities are false. The steps then talk to themselves ("… là sai … cần cách tiếp cận khác": "… is wrong … need another approach"), yet the proof ends "Đã chứng minh" ("Proved").
   - The examiner flagged errors, but the proof was still returned. The PARTIALLY_VERIFIED label comes only from the sampled statement.
   - Attempts: T was cut off at 24,000 tokens with empty content → P incomplete JSON → P cut off at 8,000 tokens → P returned the invalid proof → P incomplete JSON → P incomplete JSON.
   - 4 incomplete-JSON replies, 3 repairs, no conflicts.
8. **PTNK 3a (combinatorics, medium): UNVERIFIED. Correct (2), with a gap; COMPLIANT.**
   - The necessity argument is valid: 10 − t must be divisible by 4, so t = 2.
   - **No colouring is shown** to prove t = 2 can actually occur.
   - The first P answered 3 while its steps proved 2. The examiner caught it.
9. **Hà Nội III.1b (algebra, hard): PARTIALLY_VERIFIED (the value is attained at the stated point; none of 1,500 random points goes lower). Correct (8 at (−2, 0, 2)); valid (3P ≥ D, s ≥ 4, (s − 4)(s + 2)² ≥ 0); COMPLIANT.**
   - The plain reply's 54 steps were merged into 40 rather than discarded. Its answer, 6, was refused. T gave 8.
10. **Hải Phòng dự bị 5a (number theory, hard): UNVERIFIED. Correct (7); valid with a small gap; COMPLIANT_WITH_WARNINGS (Fermat's little theorem).**
    - The proof shows x ↦ x⁷ is a bijection and uses 105!/105!.
    - The gap: step 3 states "x⁷ ≡ 1 has gcd(7, 106) solutions" without proof.
    - The first P answered 54 while its steps concluded 7. The examiner caught it.
    - The machine slept with the lid closed during this run, causing 1 connection failure that the transport retry recovered. 2 replies were cut off.
11. **KHTN III.1 (geometry, hard): UNSOLVED. Correctly declined.**
    - T timed out. Two P proofs had gaps flagged by the examiner: ∠HOM = ∠KON was not proved, and OK/OH = AE/AF was not proved. The final P declined.
    - 1 repair (`unsolved_reason_vi` too long).
12. **Hải Phòng 5b (combinatorics, hard): UNVERIFIED. Incorrect (returned 8; the reference is 10); explanation invalid; COMPLIANT_WITH_WARNINGS (self-talk).**
    - **First error, step 17:** it treats a square product ab as breaking the rule, but the condition is about products of three numbers, abc. The upper bound |T| ≤ 8 is never proved.
    - In another attempt, the steps reach a set of 9 and then write "Nhưng đáp án là 8" ("but the answer is 8"). The answer had been committed before the reasoning.
    - T timed out after 840 s (SGD 0.084). 3 incomplete-JSON replies and 1 cut-off reply. 2 repairs.

### Per-question metrics

Time is monotonic, so machine sleep is excluded; wall-clock time is in brackets where it differs. Calls are metered provider calls. Tokens are prompt / completion across all calls.

| # | Status | Time (s) | Calls | Solve attempts | Tokens | Ledger SGD |
|---|---|---|---|---|---|---|
| 1 | VERIFIED | 366 [1,902] | 10 | 5 | 32,063 / 2,954 | 0.107974 |
| 2 | PARTIALLY_VERIFIED | 275 | 6 | 2 | 21,774 / 8,429 | 0.038321 |
| 3 | PARTIALLY_VERIFIED | 349 | 5 | 1 | 17,045 / 10,362 | 0.042039 |
| 4 | UNVERIFIED | 870 | 10 | 2 | 40,589 / 26,349 | 0.105832 |
| 5 | VERIFIED | 347 | 6 | 2 | 23,800 / 8,619 | 0.040108 |
| 6 | PARTIALLY_VERIFIED | 33 | 5 | 1 | 17,106 / 1,458 | 0.013375 |
| 7 | PARTIALLY_VERIFIED | 1,555 | 12 | 4 | 58,514 / 55,053 | 0.206822 |
| 8 | UNVERIFIED | 422 | 8 | 2 | 35,601 / 13,906 | 0.063017 |
| 9 | PARTIALLY_VERIFIED | 544 | 6 | 2 | 26,379 / 23,683 | 0.089291 |
| 10 | UNVERIFIED | 667 [2,565] | 15 | 5 | 66,068 / 38,427 | 0.190038 |
| 11 | UNSOLVED | 1,440 | 10 | 4 | 66,692 / 11,135 | 0.153012 |
| 12 | UNVERIFIED | 1,887 | 12 | 4 | 72,751 / 26,654 | 0.208627 |
| **Total** | | **8,755** | **105** | **34** | **478,382 / 227,029** | **1.258456** |

### Per topic and overall

Failed and declined items stay in the denominator.

| Topic | Returned correct | of which fully valid | Returned incorrect | Correctly declined | Ledger SGD |
|---|---|---|---|---|---|
| Algebra | 3/3 | 3 | 0 | 0 | 0.237373 |
| Number theory | 3/3 | 1 (#6 has a contradiction, #10 a small gap) | 0 | 0 | 0.241734 |
| Geometry | 1/3 | 1 | 1 (#7) | 1 (#11) | 0.401873 |
| Combinatorics | 2/3 | 1 (#8 lacks the existence example) | 1 (#12) | 0 | 0.377476 |
| **Overall** | **9/12** | **6/12** | **2/12** | **1/12** | **1.258456** |

How the verification labels line up with correctness:
- **VERIFIED:** 2 items, both correct.
- **PARTIALLY_VERIFIED:** 5 items. 4 are correct; **#7 is an invalid proof.**
- **UNVERIFIED:** 4 items. 3 are correct and #12 is wrong.
- **UNSOLVED:** 1 item (#11).

No returned answer contradicts its own steps. Contradictions between answers and steps occurred in attempts that were not returned in #1, #4, #8, #10 and #12, and in a summary field in #6.

## 6. Baseline comparison and its limits

The baseline is the overnight diagnosis of 2026-11-27/28: the same pipeline in `json_object` mode, 4 runs on 2 algebra items, SGD 0.863.

| Item | Baseline | This evaluation |
|---|---|---|
| 2b | VERIFIED 57/4: 59 s, 12 calls, 7 failures, SGD 0.229. A second run: VERIFIED, 66 s, 8 calls, 2 conflicts, SGD 0.082 | VERIFIED 57/4: 366 s, 10 calls, 1 failure (sleep), SGD 0.108 |
| III.1b | First run **failed**: 4 replies over the step limit, 6 conflicts, SGD 0.317. Second run: PARTIALLY_VERIFIED 8, 570 s, 10 calls, 4 conflicts, SGD 0.235 | PARTIALLY_VERIFIED 8: 544 s, 6 calls, 0 failures, SGD 0.089 |

Overall request rates are in §1.

**Limits of the comparison:**
- The baseline covered only 2 items, both algebra. There is no baseline in `json_object` mode for the other three topics.
- Each item was run once. The solver is stochastic: 2b took longer this time because the first plain attempt got the answer wrong, not because of the change.
- Step recovery, which merges over-long step lists, was in the starting snapshot. It was not in the baseline's first III.1b run, so that failure is not attributable to the change.
- The cause of the 7 undetailed baseline failures was never logged. They disappeared along with the conflicts, but that does not prove they shared a cause.
- Server load and time of day differed.
- `benchmarks/results/eval-baseline-v1.*` used an older pipeline version and was not used here.

## 7. Offline checks

The new file `services/api/tests/test_structured_mode_compat.py` has 8 tests. They drive the real gateway and the real SoCLaaS adapter over `httpx.MockTransport`, with no network. They check:
- **Request parameters:**
  - Mode `none` leaves `response_format` out (not null); `json_object` and `json_schema` are unchanged.
  - The thinking switch and `max_tokens` are unchanged.
  - Both catalogues set `none` for exactly the two Qwen models; `qwen3-vl:32b` stays `json_object`.
- **Affected and unaffected models on the wire:**
  - No `response_format` is sent for the affected model, in plain or thinking calls; the thinking `max_tokens` stays 12,000.
  - The unaffected model still sends `json_object`.
  - The messages are identical, and the schema instruction is present in both.
- **Valid and invalid replies:**
  - A reply with prose around the JSON is accepted. After an invalid reply, one repair round is sent without `response_format`.
  - When every reply is invalid, the run stops after exactly 2 requests.
- **Conflicts versus other failures:** `failure_counts` gives `{backend_conflict: 2, provider_server_error: 2}`, and the conflict text survives into `ProviderError`.
- **No retries beyond the existing policy:** a conflict gets exactly the one quick retry it got before.
- **Spending guard:** the guard counts every request on the wire (4 of 4), and a refused allowance sends 0 requests.

Full suite:
- **ruff:** all checks passed.
- **mypy:** no issues in 83 source files.
- **pytest:** 505 passed, 1 deselected.

The suite was re-run after the evaluation, with the same result: ruff clean, `mypy app` clean, 505 passed. Running mypy over `scripts/` as well finds 16 errors in 8 older scripts that this task did not change; `diagnose_solve.py` is clean.

## 8. Requests, ledger, remaining allowance and reservations

This was a new session, `var/diagnostics/session-four-topic-2026-11-28.json`, created at 04:59:27Z with a cap of SGD 3.00 and a limit of 12 runs.
- Runs were sequential, each with `--min-start-sgd 0.25` and a capture limit of 200,000 characters.
- Every request went through `LLMGateway._metered_call` under the session spend guard.
- The ledger holds exactly 105 `llm_calls` rows for the session's 12 job IDs, matching the 105 provider calls in the evidence. All 105 are committed.

| | SGD |
|---|---|
| App-ledger charges, 12 runs | **1.258456** |
| Allowance remaining | **1.741544** |
| Open reservations, this session | 0 |
| Probes used | 0 of 4 |

- **Historical open reservations:** the whole ledger holds 7 open reservations from 18 and 27 November. None belongs to this session. They were left untouched, as were all other historical billing records.
- **The app ledger is not SoCLaaS billing.** The ledger is the app's own calculation: catalogue prices × the token usage SoCLaaS reports, with failed calls charged their full reservation. It is deliberately conservative. **SoCLaaS's own charges were not confirmed**, because this environment has no access to the SoCLaaS invoice or portal.
- **Where the money went:**

  | Rounds | Count | SGD |
  |---|---|---|
  | Valid | 86 | 0.631 |
  | Provider failures | 3 | 0.247 |
  | Cut off (`length`) | 6 | 0.245 |
  | Incomplete JSON | 7 | 0.118 |
  | Other schema-invalid (string too long) | 2 | 0.017 |

**Machine sleep.** The Mac ran on battery throughout (58% falling to 49%).
- **Run 1:** the system slept from 05:11Z to 05:26Z. That caused the thinking-call timeout, charged at SGD 0.0815 as a reservation.
- **Run 10:** a clamshell (lid-closed) sleep from 06:49:40Z to 07:21:43Z caused the connection failure.
- From run 2 onwards, runs used `caffeinate -dims`. It cannot prevent clamshell sleep on battery.
- Monotonic times exclude both sleeps. The timeouts in runs 11 and 12 happened with no sleep: those thinking calls really exceeded their time limit.

## 9. Ranked failure patterns and the best next fix

Mathematical failures are backlog items. Nothing in the reasoning was changed in this task.

1. **The answer is committed before the reasoning.**
   - Seen in 6 of 12 runs: #1, #4, #8, #10 and #12, plus #6's summary.
   - `PartSolution` asks for `final_answer_latex` and `machine_answer` *before* `steps`, and `approach_vi` comes before `parts`. A plain reply therefore writes its answer first and then reasons, sometimes to a different result: "Nhưng đáp án là 8" in #12.
   - It costs extra attempts, and in #12 it ended in a wrong returned answer.
2. **Incomplete JSON without server-side JSON mode.**
   - 7 of 101 replies stopped mid-string (`stop`) and 1 had an unescaped `"`. All occurred during long self-correcting passages in #7 and #12. Cost: SGD 0.118.
3. **Thinking calls run out of budget or time** on geometry and hard combinatorics.
   - #7: cut off at 24,000 tokens with empty content. #11 and #12: timeouts (840 s in #12).
   - Including the run 1 sleep timeout, failed rounds cost SGD 0.247 (20% of spend).
4. **An invalid proof is labelled PARTIALLY_VERIFIED** (#7).
   - The label reflects only that the statement holds on sampled figures, which is true for any correctly stated problem.
   - The examiner's error-level findings did not stop the proof being returned.
5. **Self-talk inside returned steps** (#7, #12, and attempts in #10 and #11). The curriculum check only warns.
6. **Arithmetic slips** inside otherwise good attempts: 65/4 against 57/4 in #1, and the product in #10's step 28.

**Best next fix: reorder the solution schema** so the work comes before the answer:
- `steps` before `final_answer_latex` and `machine_answer`;
- `approach_vi` after `parts`.

It is a format-only change aimed at the most frequent pattern, and it may also reduce patterns 2 and 5. It should be tested offline, then on the same 12 frozen items under a new, separately authorised session.

Next in priority:
- **Safety fix for pattern 4:** a proof item with examiner `error` findings should not be returned as PARTIALLY_VERIFIED.
- **Probe for pattern 2:** a short, authorised test of whether SoCLaaS accepts a per-request structured-output backend hint that matches the engine's backend (`guidance`). That would restore guided decoding without the conflict. Earlier work found that `json_schema` mode mangles LaTeX backslashes, so any guided mode must be re-checked for that.

## 10. Focused diff against the snapshot

The full diff is in `services/api/var/four-topic-2026-11-28/artifacts/focused.diff` (312 lines). Files changed in this task:

| File | Change |
|---|---|
| `services/api/config/models.json` (gitignored) | `structured_output`: `"json_object"` → `"none"` for `qwen3.8:27b` and `qwen3.6:35b`; `_comment` note |
| `services/api/config/models.example.json` | The same two lines and the same note |
| `services/api/app/diagnostics/evidence.py` | +30 lines: `BACKEND_CONFLICT_MARKER`, `failure_class`, `failure_counts` |
| `services/api/scripts/diagnose_solve.py` | +6 lines: `structured_modes` and `provider_failures_by_class` in each run summary |
| `services/api/tests/test_structured_mode_compat.py` | New: the 8 tests listed in §7 |
| `docs/math-agent/four-topic-manifest.json` | New: the frozen manifest |
| `docs/math-agent/math-teacher-four-topic-evaluation.md` | New: this report |

The core of the change:

```diff
--- snapshot/config/models.example.json
+++ config/models.example.json
@@ "id": "qwen3.8:27b" @@
-      "structured_output": "json_object",
+      "structured_output": "none",
@@ "id": "qwen3.6:35b" @@
-      "structured_output": "json_object",
+      "structured_output": "none",
```

How to revert: set those two values back to `"json_object"` in both catalogues. The diagnostic additions and tests can stay. The catalogue test would then need its expected values updated.
