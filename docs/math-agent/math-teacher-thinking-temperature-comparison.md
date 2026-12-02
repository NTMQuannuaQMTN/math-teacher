# Thinking temperature 0.2 vs 0.6: a paired diagnostic comparison

Date: 2026-11-29 (all times UTC) · Branch `sprint/model-research` · Starting commit `62d480f` · Provider: SoCLaaS only
Nothing was committed, pushed or deployed. No historical rows, results files or splits were changed.

Artifacts are in `services/api/var/thinking-temp-2026-11-29/`, which is gitignored and has files with mode 0600:
- `snapshot/`: the starting state (`HEAD.txt`, `status.txt`, `working.diff`, `untracked.tgz` with `untracked.sha256`, `models.json.before`, `taken_at.txt`).
- `runs/<run_id>/`: `evidence.jsonl`, `summary.json` and `power.json` for each of the six runs.
- `session.json`: the guarded session file.
- `artifacts/comparison.json`: the paired table, built from the evidence by `scripts/thinking_temperature_experiment.py report`.
- `artifacts/model_identity.json`: the provider's model metadata (from an unbilled `GET /models` call).
- `artifacts/ledger_and_privacy_audit.json`: ledger totals and a scan of the files for credentials and reasoning text.
- `artifacts/hcm3a_config_check.py` and `.out.json`: exact rational checks of the geometry claims.
- `artifacts/focused.diff`: the diff against the snapshot.
- `tests-full-before-live.txt` and `tests-full-after.txt`: the full test runs.

The frozen manifest is `docs/math-agent/thinking-temperature-manifest.json`.

## 1. Decision and limitations

**Inconclusive.** Keep the change experimental. Do not deploy it or extend it to other models or to plain calls.

| | Arm A (0.2) | Arm B (0.6) |
|---|---|---|
| Thinking calls that returned a usable answer before the limit | **0 / 3** | **1 / 3** (III.1b) |
| Thinking calls that ended at exactly 24,000 tokens with no usable answer | 3 / 3 | 2 / 3 |
| Mathematically correct final answer or proof | 1 / 3 (5a: correct answer, invalid explanation) | 1 / 3 (III.1b) |
| Correct, complete, curriculum-compliant **accepted** lessons | **0 / 3** | **1 / 3** (III.1b) |
| Known-invalid attempts withheld | 3 / 3 | 2 / 2 |
| Accepted lessons that were wrong | 0 | 0 |
| Time · provider calls · ledger cost | 1,981 s · 27 · SGD 0.480 | 1,982 s · 26 · SGD 0.413 |

Why the outcome is inconclusive rather than promising:
- **Only one of the three pairs differs.** On III.1b, arm B's reasoning call finished (14,071 tokens) and produced a correct, accepted lesson, while arm A's call was cut at the limit. On 3a and 5a, both arms were cut at the limit with no answer.
- **One discordant pair is not evidence.** The exact two-sided sign test on 1 discordant pair gives p = 1.0.
- **The same item already finished at 0.2 before.** In earlier, unpaired runs at the old fixed 0.2 (2026-11-27/28 evidence), III.1b's reasoning call finished in **2 of 3** attempts (23,418 and 19,703 tokens). Arm B's completion on III.1b is therefore within what 0.2 already produced on that item.
- **3a and 5a still hit the limit.** Across their earlier 0.2 runs and these four runs, at both temperatures, 6 of 6 reasoning calls ended at 24,000 tokens with no answer. Neither temperature has finished either problem.

Limitations:
- n = 1 per arm per item, so run-to-run variance is not estimated.
- Server load changed during the session. Measured reasoning throughput fell from 70 to 35 tokens/s.
- Reaching the limit does **not** show that hidden reasoning repeats itself. That hypothesis is still untested, since no reasoning text was requested or kept.
- These six runs do not show that a temperature change fixes the root cause.
- Model identity (§2): the official card for the checkpoint SoCLaaS names recommends thinking temperature **1.0**, not 0.6. The 0.6 value came from older Qwen3-family guidance and is not verified guidance for this alias.

## 2. Frozen manifest, order, model identity and configuration

### Items

The manifest was frozen at 07:37:04Z, before the first live call. All three items are **dev** items in `benchmarks/splits/v1.json`; none is test or validation. The solver received only the problem text and the topic. References appear only in the evidence `question` span.

| Item | Topic / kind | Input SHA-256 (problem text) | Reference | Reference check |
|---|---|---|---|---|
| `hcm-2025-chuyen/3a` | geometry / prove | `af9624cd99b168d8…` | ∠AKE = ∠AMB; A, K, D collinear (official marking guide) | Written outline (§5). All goals, and the facts the proof uses, held in 300/300 exact rational configurations. |
| `haiphong-2025-chuyen-dubi/5a` | number theory / compute | `2e43a35a6b3a3be6…` | 7 (official) | Direct computation of ∏(1+x+…+x⁶) mod 107 = 7 |
| `hanoi-2025-chuyen/III.1b` | algebra / compute | `55c2b36d60392863…` | 8 (teacher) | Numeric minimum 8.0; an exact witness (−2; 0; 2) gives 16 and P = 8 |

**Split anomaly, recorded but not changed.** `make_splits.question_key` does not recognise IDs of the form `III.1b`, so `III.1a` and `III.1b` were each split as their own question (dev), while `III.2` (number theory) went with `hanoi-2025-chuyen/III` to **test**. This breaks the rule that all parts of one question share a side. The parts are different problems in different topics, and III.1b shares no content with III.2. III.1b is not a test item, so it was used.

The problem text hashed by the evidence equals the manifest hash in all six runs. Within each pair, the summary's `input_sha256` (text plus topic) is identical.

### Order

Item 1: A then B. Item 2: B then A. Item 3: A then B.
- `run-next` enforced the order: the k-th session run had to equal the k-th manifest entry.
- All six positions ran once, in order. Nothing was skipped, repeated or replaced.

| Position | Run | Item | Arm | Start → end (UTC) |
|---|---|---|---|---|
| 1 | `20261129T074020Z-85aa8a` | 3a | A 0.2 | 07:40:20 → 07:50:58 |
| 2 | `20261129T075122Z-78e447` | 3a | B 0.6 | 07:51:22 → 08:04:06 |
| 3 | `20261129T080433Z-e882de` | 5a | B 0.6 | 08:04:33 → 08:17:34 |
| 4 | `20261129T081811Z-5140ab` | 5a | A 0.2 | 08:18:11 → 08:29:40 |
| 5 | `20261129T083016Z-aa1bad` | III.1b | A 0.2 | 08:30:16 → 08:41:13 |
| 6 | `20261129T084137Z-70963f` | III.1b | B 0.6 | 08:41:37 → 08:48:55 |

### Model identity

Source: provider metadata from `GET /v1/models`, fetched 07:31:46Z (unbilled), in `artifacts/model_identity.json`.

| | |
|---|---|
| Alias used | `qwen3.8:27b` (reasoning; `qwen3.6:35b` is the fast model, used only for plain calls) |
| SoCLaaS description | "HF model Qwen/Qwen3.8-27B-FP8, kv-cache fp8"; display name "Qwen 3.8 27B" |
| Provider reasoning metadata | `supported_parameters: reasoning, reasoning_effort`; efforts `xhigh, medium, low`. The app sends neither, so the server default applies. |
| Checkpoint | Named by the provider as `Qwen/Qwen3.8-27B-FP8`. **Revision unknown.** The provider states the mapping; this work did not verify it independently. |
| Published price | Input 0.319753 and output 2.253095 USD per million tokens. The catalogue's configured 0.404351 and 2.365332 are higher, so the ledger overestimates cost, the conservative direction. |

Official guidance for that checkpoint is the Hugging Face model card ([Qwen/Qwen3.8-27B-FP8](https://huggingface.co/Qwen/Qwen3.8-27B-FP8), [Qwen/Qwen3.8-27B](https://huggingface.co/Qwen/Qwen3.8-27B)), read 2026-11-29 through a fetch tool:
- **Thinking mode:** "`temperature=1.0`, `top_p=0.95`, `top_k=20`, `min_p=0.0`, `presence_penalty=0.0`, `repetition_penalty=1.0`".
- **Non-thinking mode:** "`temperature=0.7`, `top_p=0.80`, `top_k=20`, `min_p=0.0`, `presence_penalty=1.5`".
- **On repetition:** "adjust the `presence_penalty` parameter between 0 and 2 to reduce endless repetition".
- **On output length:** "Reasoning Content: Set the maximum output length to 262,144 tokens", for frameworks with separate reasoning limits.
- **No greedy-decoding warning** appears on these pages.

Consequences:
- Neither 0.2 nor 0.6 is the vendor's setting for this checkpoint.
- The app sets no top_p, top_k or presence_penalty, so it does not follow the card either way.
- The card's reasoning length is roughly 11 times the app's 24,000 limit.

The earlier report's 0.6 came from Qwen3-family guidance. Its catalogue comment has been corrected to say so (§8).

### Configuration

Everything except the experiment setting was identical in all six runs. The fingerprints recorded in each run's summary match:
- catalogue without `thinking_min_temperature`: `f72dc8a25dc8…`;
- solve settings: `91ad2388a924…`;
- app code: `82aa518bc211…`, a content hash of every `app/**/*.py` file.

The full catalogue hash differs only by arm: A `b506eb466fd7…`, B `1c5311d61af7…`.

Solve settings:
- question budget SGD 0.30; time budget 2,400 s;
- `max_revisions` 4; escalation to reasoning on;
- geometry starts with reasoning;
- examiner and editor on; multi-path off.

Limits: reasoning 24,000 tokens and 840 s; plain calls 8,000 tokens.

Retries and repairs: SoCLaaS retries as configured, with one JSON repair.

Ledger: daily budget state `normal` throughout (SGD 0.75 before the session, against a restricted threshold of 9.00, so reasoning was never switched off).

**How the arms were isolated:**
- `diagnose_solve.py --thinking-temperature T` replaces the gateway's catalogue, inside that diagnostic process only, with a copy in which the reasoning model's `thinking_min_temperature` is T.
- `config/models.json` (still 0.6) and every other process (the running local API server) were untouched.
- The floor cannot lower a caller's temperature, so T must be at least the solver's 0.2. For arm A the copy holds 0.2 in place of the shipped 0.6.

## 3. Requested versus actual outgoing temperatures

From each run's evidence: the `format_round` start records carry the temperature of the `ChatRequest` that `SoclaasProvider.build_payload` sends.

| Run | Requested | Reasoning rounds sent | Every other round sent | Match |
|---|---|---|---|---|
| 1 (3a A) | 0.2 | [0.2] | {0.0, 0.2} | yes |
| 2 (3a B) | 0.6 | [0.6] | {0.0, 0.2} | yes |
| 3 (5a B) | 0.6 | [0.6] | {0.0, 0.2} | yes |
| 4 (5a A) | 0.2 | [0.2] | {0.0, 0.2} | yes |
| 5 (III.1b A) | 0.2 | [0.2] | {0.0, 0.2} | yes |
| 6 (III.1b B) | 0.6 | [0.6] | {0.0, 0.2} | yes |

The other rounds are:
- formalization, examiner and editor at 0.0;
- plain solve and revision, and JSON repairs, at 0.2.

The shipped 0.6 floor did **not** raise arm A. This was checked live (above) and offline (§8).

## 4. Paired per-question results

"Cap" means the call stopped at exactly 24,000 completion tokens with `finish_reason: length`. "Answer chars" is the visible answer returned. Hidden reasoning is not part of the reply that is kept.

| Item | Arm | Reasoning call: tokens · time · answer chars · outcome | Solve attempts (plain) | Invalid replies | Final | Acceptance |
|---|---|---|---|---|---|---|
| 3a | A 0.2 | 24,000 · 340 s · 0 · **cap** | 4 (3) | 3 (2 plain cut at 8,000) | proof claimed | **withheld**: blocking findings |
| 3a | B 0.6 | 24,000 · 351 s · 0 · **cap** | 5 (4) | 4 (2 invalid JSON, 1 cut at 8,000) | proof claimed | **withheld**: blocking findings |
| 5a | A 0.2 | 24,000 · 401 s · 0 · **cap** | 5 (4) | 1 | **7 (correct)** | **withheld**: blocking findings |
| 5a | B 0.6 | 24,000 · 441 s · 0 · **cap** | 3 (2) | 2 (1 invalid JSON, 1 cut at 8,000) | 100 (wrong) | **withheld**: blocking findings |
| III.1b | A 0.2 | 24,000 · 405 s · 410 (cut mid-answer) · **cap** | 5 (4) | 2 | 4√2 (wrong) | **withheld**: answer refuted (INCORRECT) |
| III.1b | B 0.6 | **14,071 · 398 s · 2,357 · finished, valid** | 2 (1) | 0 | **8 (correct)** | **accepted**: PARTIALLY_VERIFIED, COMPLIANT, examiner "correct", 5 hints |

In run 5, the visible answer had started (410 characters) when the limit was reached. So the hidden reasoning had ended inside the limit, and the answer was cut. It is still counted as a cap with no usable answer.

Every pair is complete and matched (`comparison.json`, `complete_pair: true`, no problems). Each had both arms, the sent temperature equal to the requested one, and identical input, catalogue, settings and code fingerprints.

## 5. Mathematical review and acceptance outcomes

Method:
- Each final attempt was read step by step against the reference.
- Factual geometry claims were also checked in exact rational arithmetic on 300 acute triangles with AB < AC (`hcm3a_config_check.py`). That checks the configuration only and validates no argument.

**Reference outline for 3a**, from the official guide:
- B, C, E, F lie on the circle with centre M, so △AEF ∽ △ABC and AE/AB = EK/BM.
- ∠AEK = ∠ABM, so △AEK ∽ △ABM (c.g.c), giving ∠AKE = ∠AMB.
- MK ⊥ EF and ND ⊥ BC, so M, D, K, N are concyclic.
- Then ∠NKD = ∠NMD = ∠AMB = ∠AKE, two vertical angles, so A, K, D are collinear.

| Run | Review | Withholding correct? | Examiner |
|---|---|---|---|
| 1 · 3a A | **Invalid.** Step 2 claims EF ∥ BC; EF is antiparallel, and this held in 0/300 configurations. Step 4 claims ∠AMB = ∠ACB (0/300). Step 7 concludes N = K (0/300). Neither claim is proved. | Yes | Blocking findings justified (steps 4, 6, 7). **Two false remarks:** the step-5/6 objection that ∠EAK ≠ ∠BAM is wrong, since the equality is true (300/300; the medians correspond under the similarity), though the solver's argument for it is still invalid; and the step-7 finding itself asserts "EF ∥ BC". |
| 2 · 3a B | **Invalid.** The kept text (3 steps after the editor) proves neither claim. Step 3 calls K the centre of a circle "ABEF", which is meaningless because F lies on AB. The deleted steps say "Ta chấp nhận…" ("we accept…") and cite "kết quả kinh điển" ("a classical result"). | Yes | Justified. Findings on the deleted steps are kept on record. |
| 3 · 5a B | **Wrong answer.** The final answer is 100, but the steps reach 7, so the attempt contradicts itself. The model's first plain reply already had 100; the editor kept it but did not introduce it. | Yes | The contradiction findings are justified. **False remark:** "đáp án đúng là 100" ("the correct answer is 100"), stated twice; the correct remainder is 7. |
| 4 · 5a A | **Correct answer (7), invalid explanation.** Step 3 (x ↦ x⁷ is a bijection) argues that the order of z is *divisible by* 106 and by lcm(7, 106). The correct argument is that the order divides 7 and 106, hence divides 1. The step also uses group theory beyond Grade 9. Wilson's theorem (step 2) and Fermat's little theorem (inside step 3) are both cited without proof. | Yes. A correct answer with an invalid explanation must not be shown as a lesson. | Justified. Its own "correct argument" is also wrong ("divisible by 742"). The curriculum check marked this version COMPLIANT although it uses Wilson's and Fermat's theorems without proof. In run 3 the same check flagged Fermat as `discouraged`. That inconsistency is a possible curriculum-check gap and needs human confirmation. |
| 5 · III.1b A | **Wrong answer.** 4√2 rests on a loose bound |S| ≤ ½P². Its equality case a = b = c violates the constraint. | Yes, refuted by the deterministic check (INCORRECT) | Not run, because the answer was refuted first. |
| 6 · III.1b B | **Correct and complete.** (a−b)(b−c)(c−a) = 16. Exactly one of x, y, z is positive. t = u+v ≥ 4 from (u+v)² ≥ 4uv. S = 2(t² − 16/t) ≥ 24 via t³ − 12t − 16 = (t−4)(t+2)². 3P = (a+b+c)² + S. Witness (−2; 0; 2). Every step checked by hand; Grade-9 methods, degree ≤ 3. | Accepted. This is correct. | "correct", reviewed on the exact version shown (digests match) |

In every run the findings belong to the version reviewed: `reviewed_digest` equals `solution_digest` in runs 1–4 and 6. Run 5's examiner was not run.

The accepted lesson's hints are mathematically sound. **Hint 1 has a typo:** "…−b²c−c²" should be "−c²a". This is a minor student-visible defect.

**Proof quality needing human review:** none of the decisions depends on an unresolved proof. The 3a proofs are invalid on false statements, and the III.1b proof is fully checked. A human should confirm the curriculum treatment of the unproved Wilson and Fermat citations in run 4. It does not change that decision, because the explanation is invalid anyway.

> **Correction (2026-11-29, reasoning-effort report §5):** the official Hải Phòng 5a solution itself cites Fermat's and Wilson's theorems without proof. Citing them is acceptable at this level, so the curriculum-check "gap" suggested above is withdrawn. Run 4's real defects remain the wrong order argument and the group theory beyond Grade 9.

**Summary by measure:**
1. Usable reasoning answers before the limit: A 0/3, B 1/3.
2. Mathematically correct finals: A 1/3 (5a, explanation invalid), B 1/3 (III.1b).
3. Correct, complete, compliant accepted lessons: A 0/3, B 1/3.
4. Known-invalid attempts withheld: 5/5. Wrong lessons accepted: 0.

## 6. Completion, latency, tokens and spending

| | Arm A (0.2) | Arm B (0.6) |
|---|---|---|
| Reasoning calls | 3 | 3 |
| Reasoning completion tokens | 72,000 | 62,071 |
| Reasoning time | 1,146 s | 1,189 s |
| Reasoning throughput (tokens/s, per call) | 70.5, 59.9, 59.2 | 68.4, 54.5, 35.4 |
| Reasoning ledger cost | SGD 0.239538 (all three wasted) | SGD 0.207622 (two wasted) |
| Plain solve attempts | 11 | 7 |
| JSON repairs | 1 | 2 |
| Run time (total of 3) | 1,981.2 s | 1,981.9 s |
| Provider calls | 27 | 26 |
| Tokens, prompt / completion | 153,067 / 124,479 | 128,396 / 107,837 |
| Ledger charged | SGD 0.479576 | SGD 0.413042 |

Per run:

| Run | Time | Calls | Tokens (p / c) | SGD |
|---|---|---|---|---|
| 1 · 3a A | 637.1 s | 7 | 34,510 / 45,549 | 0.163231 |
| 2 · 3a B | 763.6 s | 11 | 49,971 / 49,911 | 0.186548 |
| 3 · 5a B | 780.6 s | 9 | 53,258 / 40,594 | 0.158098 |
| 4 · 5a A | 688.1 s | 12 | 66,824 / 37,483 | 0.156033 |
| 5 · III.1b A | 656.0 s | 8 | 51,733 / 41,447 | 0.160312 |
| 6 · III.1b B | 437.7 s | 6 | 25,167 / 17,332 | 0.068396 |

Arm B's lower total comes entirely from run 6, which finished early. On the four capped pairs' runs the arms cost about the same. Throughput fell during the session (70 → 35 tokens/s), so time comparisons between arms are confounded by server load.

**Session (one new guarded session, `session.json`):**
- Allowance SGD 1.50, 6-run limit, minimum SGD 0.40 to start a run: all diagnose_solve defaults, not raised.
- 6 runs started and 6 finished.
- Ledger: **53 rows, all `ok`, SGD 0.892618**, with 0 open reservations.
- **0 calls from other jobs** in the 07:40:20–08:48:55 window, so nothing else spent during the session.
- No provider failures, transport retries or timeouts.
- In every run the spend guard allowed exactly as many requests as the ledger has rows (7, 11, 9, 12, 8 and 6), with 0 refused and 0 pending. That covers repairs, the examiner, the editor and hints.
- Monotonic and wall-clock run times agree to within 0.1 s.

## 7. Sleep interruptions, failures and incomplete pairs

- **Sleep: none.**
  - Every run ran under `caffeinate -dims`.
  - The macOS power log has no Sleep, Wake or DarkWake events between any run's start and end (`runs/*/power.json`).
  - Wall time and monotonic time agree.
- **Power:** the Mac ran on battery throughout (36% → 23%). `caffeinate` cannot prevent a lid-closed sleep on battery; none happened.
- **Failures:** none. Every run exited 0 with state `done`, no run error, and every ledger row settled.
- **Incomplete pairs:** none. Three complete pairs.
- **Exclusions or replacements:** none.

## 8. Offline tests and actual results

| Check | Result |
|---|---|
| Full API suite before the live runs | **569 passed**, 1 deselected (162.9 s): the previous 560 plus 9 new |
| Full API suite after the live runs | **569 passed**, 1 deselected (153.8 s) |
| `ruff check app tests scripts` | clean |
| `mypy app` | clean (84 files). `mypy` on the new script and `diagnose_solve.py` is clean; `scripts/evaluate.py` has 2 errors that already exist at HEAD. |
| Network during tests | none (the existing network guard) |

New tests in `tests/test_thinking_temperature_experiment.py`, 9 in total:

| Test | What it shows |
|---|---|
| `test_arms_differ_only_in_the_temperature_of_reasoning_rounds` | The full diagnostic script runs offline twice from a catalogue carrying the shipped 0.6 floor. Arm A sends 0.2 and arm B sends 0.6 on the reasoning round. Every other request has identical model, thinking flag, temperature and limit across the arms, including the repair after a reasoning round (0.2). The summaries record the request, the sent temperatures and metadata-only reasoning rounds. The fingerprints match except for the full catalogue hash. The loaded catalogue object and `config/models.json` are unchanged, and the session records the temperature. |
| `test_the_override_is_a_floor_and_cannot_go_below_the_solver` | Values below 0.2 are refused. The override returns a copy, and other models are untouched. |
| `test_round_temperatures_flag_a_mismatch` | A sent temperature that differs from the request is reported as a mismatch; the cap and zero answer characters are detected. |
| `test_the_order_is_frozen_and_counterbalanced` | The A→B, B→A, A→B order; SGD 1.50 and 6 runs. |
| `test_next_run_follows_the_manifest_and_refuses_a_diverged_session` | A failed run still counts. A swapped or reordered session is refused. |
| `test_freeze_refuses_a_test_item` | A test item stops the freeze; no substitute is chosen. |
| `test_only_complete_matching_pairs_are_paired` | A missing arm, a temperature mismatch or a fingerprint mismatch is never reported as a pair. |
| `test_run_metrics_count_cap_hits_and_plain_fallbacks` | Counting of cap hits, plain attempts, repairs and tokens. |
| `test_exposed_test_items_are_left_out_of_held_out_runs` | §9. |

### Diagnostic changes (focused diff: `artifacts/focused.diff`)

`scripts/diagnose_solve.py`:
- adds `--thinking-temperature` (an in-process catalogue copy; refuses values below 0.2);
- records `input_sha256`, `config_fingerprint`, `thinking_temperature_override` and `sent_temperatures` (every round's temperature, and the reasoning rounds' completion metadata, never content);
- adds `thinking_temperature` to session entries.

`scripts/thinking_temperature_experiment.py` (new):
- `freeze`, `plan` and `run-next` (one run at a time, order enforced, `caffeinate -dims`, power log and battery recorded);
- `report` (paired table).

`scripts/evaluate.py`: exposed test items are left out of `--final-test` runs (§9).

`app/providers/catalog.py` and `gateway.py`: **comment-only** corrections. They mark `thinking_min_temperature` as experimental and state that 0.6 is not this checkpoint's guidance. Solver behaviour is unchanged, and the app-code hash was taken after these edits, so it is identical in all six runs.

The experiment did not change `config/models.json` or `models.example.json`. **After the report, at your request, the floor was removed from the local `config/models.json`.** A backup is in `snapshot/models.json.before-floor-removal`. The tracked `models.example.json` still sets 0.6 for `qwen3.8:27b`. The catalogue test now accepts an unset floor in the local file.

## 9. Evaluation-provenance correction

`ptnk-2026-chuyen/4` (PTNK 2026, Câu 4, geometry) is a **test-split** item that has been exposed to development. It is unsuitable for clean held-out performance claims. The exposure happened in three steps:
- **2026-10-29 (`fdf46fd`):** the geometry prompt's notation example uses its construction ("Gọi P là giao điểm của AL và GJ"). It was committed together with the item.
- **2026-11-03 (`4ce0ed4`):** a second prompt example mirrors the final step of its official key ("…Vậy A, L, M thẳng hàng").
- **2026-11-29:** its withheld runs were investigated in detail. An independent reference proof was written into the geometry fix report, and its captured attempts became regression fixtures.

What was done:
- Recorded the exposure in a **new** file, `benchmarks/splits/v1-exposures.json`, with the dates, evidence and consequence.
- `benchmarks/splits/v1.json` is **unchanged**: the item keeps its recorded side, so earlier results stay reproducible.
- `scripts/evaluate.py` now leaves exposed items out of a held-out (`--split test`) run and prints which ones it left out. A test covers this, and checks that the split file still says `test`.
- Historical results files, fixtures and reports are preserved unchanged.
- The item was not used in this comparison, and its reference proof was never given to the solver.

Not done: the two prompt examples in `app/solvers/geometry/__init__.py` still use the item's letters. Changing the prompt would have changed the solver during this experiment. Replacing them is a separate decision for you; it would also need a new held-out baseline.

## 10. The single best next task

**Measure whether the reasoning limit, not the temperature, decides completion on these problems.**

Run one guarded diagnostic session on the same two dev items whose reasoning never finished at either temperature, `hcm-2025-chuyen/3a` and `haiphong-2025-chuyen-dubi/5a`:
- Use the card's thinking settings (temperature 1.0, top_p 0.95, top_k 20) and a larger reasoning limit.
- Raise the reasoning timeout accordingly. At 35–70 tokens/s, 48,000 tokens needs up to about 23 minutes. That conflicts with SoCLaaS's roughly 900 s stream cut, so check the streaming limit with the provider first.
- Keep the same paired design, frozen order and allowance. Record completion metadata only.

This tests the strongest explanation left standing: 3a and 5a, a run of 6 of 6 reasoning calls at the limit across both temperatures, may need more than 24,000 reasoning tokens. Until it is measured, keep `thinking_min_temperature` experimental. Consider unsetting it in local `models.json`; that is your decision.
