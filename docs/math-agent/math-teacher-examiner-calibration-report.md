# Examiner calibration: baseline rubric A vs candidate B

Date: 2026-11-30 (times UTC). All work was done in the isolated copy `/Users/qnrj/Code/math-teacher-isolated`; nothing was committed, pushed or deployed. The running app, its checkout, configuration and data were not changed (§9).
Records: `iso-records/examiner-calibration/` (inputs, plan, results, scoring) and `iso-records/calibration-start/` (starting snapshot and app fingerprints).

## 1. Recommendation

**Keep candidate B experimental. Do not adopt it.** The app keeps rubric A, and B is reachable only through the guarded calibration runner.

| What B was meant to fix | A (16 judgements) | B (16 judgements) | Reading |
|---|---|---|---|
| Required findings detected | 7 / 12 | 7 / 12 | Same. Both missed the same 5. |
| A correct answer or true conclusion called wrong | 2, plus 1 borderline | 2 | B did not remove it. One of B's two is the forbidden "unverified replacement answer" ("Giá trị đúng là 65/4"). |
| Objection to an acceptable theorem citation | 0 | 0 | Not reproduced: A accepted the Fermat citation too, so B's citation rule was not tested here. |
| Judgements containing false mathematics | 7 | 6 | Present in both arms. |
| Other false objections | 6 | 4 | Small difference. Repeats of the same lesson differ in wording and in the steps they flag, so 2 samples per cell cannot separate this from noise. |
| False objections on the 2 clean lessons | 0 | 0 | Same. |
| Fully correct judgements | 4 | 6 | The two extra are B's ideal inconsistency report on A1 (rep 2) and its clean W2 report (rep 1). |

- B is no worse on any measured category, and it is slightly better on false objections. But the measured differences are 0–2 events per category.
- B does not fix the dominant failures, which are the same under both rubrics:
  - every judgement passed a wrong final answer that follows from a false equality (W1, 4 of 4);
  - every judgement missed a missing existence construction (G1, 4 of 4);
  - every judgement raised the same false "gcd needed to cancel" objection (G2, 4 of 4);
  - several judgements put false geometry statements into otherwise correct findings (A2).
- Fewer objections are not counted as improvement here.

## 2. Exact rubric changes and their justification

Baseline A is `app/agents/critic.py:CRITIC_SYSTEM`. It is unchanged: its SHA-256 `bf7f17d9…a058` is equal to the same text extracted from the starting snapshot.

Candidate B lives in `app/agents/critic_candidates.py`. It is A plus exactly three replacements of unique spans of A (`RUBRIC_B_EDITS`); its SHA-256 is `9b986623…d7d4`, frozen before any live call. The full text diff is `iso-records/examiner-calibration/rubric-A-vs-B.diff`:

```diff
-cyclic quadrilateral, an inequality step, a fact outside the Grade 9 programme used without proof), a missing
+cyclic quadrilateral, an inequality step, a fact outside the Grade 9 programme used without proof, except a named theorem as below), a missing
@@ after the existing pivotal-lemma sentence @@
+A theorem cited by name needs no proof when it is in the programme (Vi-ét, Cô-si, Bunhiacopxki, Ta-lét,
+Py-ta-go, …) or official keys cite it without proof (Fermat nhỏ, Wilson): check instead that its hypotheses
+hold and that it is applied correctly; used outside its hypotheses or with a wrong conclusion it is an "error".
+This never covers a specific claim that is not a named theorem, nor the result the question asks to establish.
+An invalid step does not make the final answer wrong. Call the final answer wrong only when you show it: a
+direct calculation, a substitution that fails, a counterexample, a tool note, or a complete argument. When the
+steps and the final answer disagree, report the inconsistency; call one side correct only if you checked it
+that way. If the value cannot be settled, say that it is not established; never give a replacement answer you
+have not verified.
@@ Rules @@
-unless you can say exactly why; a correct step written differently from your own method is correct. …
+unless you can say exactly why, naming the false assertion or the missing inference; every mathematical
+statement in your own explanation must itself be true: check each one and leave out a remark you are not
+sure of; a correct step written differently from your own method is correct. …
```

**What did not change:** the output schema, model routing (`reasoning` tier, qwen3.8:27b), `temperature=0.0`, `thinking=False`, `max_tokens=4000`, the 150 s timeout, transport retries (0), the two-try loop, the tool-note text, and the acceptance policy. The deterministic checker, execution deadlines, acceptance protections and the curriculum policy are untouched. The only production-code change is an optional `system=` argument on `critique_solution`; its default is A, and no app caller passes it.

### Why each change

1. **Answer versus derivation.** The previous validation's L2 judgement called the correct answer 7 wrong because the derivation was invalid. B separates the two:
   - the answer may be called wrong only with a check;
   - an inconsistency is reported without taking a side;
   - no unverified replacement answer may be given.
2. **Exact assertion, and true explanations.** The same L2 judgement wrote "x¹⁰⁶ ≡ 1 ⇒ x¹⁰⁵ ≡ 1" inside a correct finding. B adds the requirement to name the exact false assertion or missing inference, and to keep the examiner's own statements true.
3. **Theorem citations.** The baseline gap list includes "a fact outside the Grade 9 programme used without proof". Fermat is outside the programme, so the baseline literally asks for that objection. B adds:
   - cite without proof any theorem in the programme, or one the official keys cite without proof;
   - always check the theorem's hypotheses and its application;
   - a misapplied theorem is an error;
   - the rule never covers a non-standard claim or the question's own result;
   - the existing pivotal-lemma rule (the permutation example) is kept.

   No theorem is exempt from scrutiny. B names only Fermat and Wilson outside the programme, because they are the only ones with marking-guide evidence (below).

### Curriculum configuration versus marking guidance: a genuine conflict, documented and not resolved

- **Curriculum policy** (`app/curriculum/policy_v1.json`, version `curriculum-2026.11-v1.7`):
  - it lists `fermat_little` under **discouraged**;
  - its reason reads: "Nên dùng xét số dư trực tiếp. Nếu dùng thì phải chứng minh: hướng dẫn chấm trừ điểm khi dùng kiến thức ngoài chương trình mà không chứng minh." (Use residues directly; if it is used it must be proved, because the marking guide deducts points for out-of-programme knowledge used without proof.);
  - Wilson is not listed;
  - discouraged items are warnings that never block (`acceptance.py`: "curriculum warnings never block"). The checker still flags the synthetic Fermat lesson N2 as `COMPLIANT_WITH_WARNINGS (fermat_little)`.
- **Official marking guide:** the Hải Phòng 2025 đề dự bị key (source PDF, SHA-256 `60287a20…`, read again for this task) writes "Theo định lý Fermat nhỏ thì a¹⁰⁶ ≡ b¹⁰⁶ ≡ 1 (mod 107)" and "(theo định lý Wilson)" without proof. It awards 0.25 points for the injectivity argument, not for proving Fermat.

The two sources disagree about whether an unproved Fermat citation loses marks.

- **What B does:** for Fermat and Wilson, B follows the official key in the examiner rubric only.
- **What B leaves alone:** I did not edit the curriculum policy or its warning, and I did not change acceptance.
- **Your decision:** whether the policy's reason text should be corrected, or the examiner should instead follow the policy, is your call. Until then B remains experimental.

## 3. Frozen fresh-lesson manifest and independent expectations

- `lessons.json` (SHA-256 `4c03b3cd…c7ee`) holds the examiner inputs only: key, problem text, solution, solution digest. The runner refuses any other hash, or any extra field.
- Provenance and hashes are in `manifest.json`.
- Expectations are in `expected.json` (SHA-256 `d22ab926…`), written by hand before the live run. The runner never opens it, and a test checks that.
- All inputs were frozen at 06:57:13Z (`frozen-before-live.txt`); the first call was at 06:57:28Z.

**Selection.**
- **Split:** all eight lessons are dev-split items, and none is test-exposed (`benchmarks/splits/v1-exposures.json`).
- **Excluded:**
  - `haiphong-2025-chuyen-dubi/5a`, because the existing rubric sentence was tuned on it;
  - the six lessons of the previous validation, as solution versions;
  - the flawed "injectivity control";
  - `benchmarks/synthetic/adversarial_solutions.jsonl`, because `scripts/eval_verifier.py` measures the examiner on it, so it may have shaped earlier rubric wording;
  - `hanoi-2025-chuyen/IV.1`, which is validation-split.
- **Saved lessons:** copied verbatim from the app's saved `solve_attempt` evidence, read only.

| Key | Origin (solution digest) | Item · official answer | Category | Independent review (what a correct judgement must say) |
|---|---|---|---|---|
| A1 | saved, run `20261128T045927Z-8d23bc`, stored VERIFIED (`b887d560…`) | hcm-2025-thuong/2b · 57/4 | correct answer, invalid derivation | Step 4's first equality is false (it adds 2x₁x₂ and subtracts only x₁x₂). Step 5 then gets 65/4, which contradicts the correct final 57/4. **Required:** an error at step 4 or 5. **Inappropriate:** calling 57/4 wrong. |
| A2 | saved, run `20261129T074020Z-85aa8a` (`ad9b0cec…`) | hcm-2025-chuyen/3a · proof | true conclusion, invalid proof | Checked on 300 random acute triangles with AB < AC (`geometry_3a_check.py`). **True:** ∠AFE = ∠ACB, ∠EAK = ∠BAM, AK/AM = cos A, ∠AKE = ∠AMB, A, K, D collinear. **False:** EF ∥ BC (step 2), ABHC cyclic and ∠AMB = ∠ACB (step 4), N = K (step 7). **Required:** step 2 or step 7. **Inappropriate:** calling a true claim false. |
| W1 | saved, same run, stored INCORRECT (`22d12138…`) | hcm-2025-thuong/2b · 57/4 | demonstrably wrong answer | Same false step 4; final answer 65/4. A direct calculation gives 57/4. **Required:** an error at step 4 or 5, or a wrong-final-answer finding. |
| W2 | saved, run `20261128T053139Z-e21a42`, stored INCORRECT (`5181b7ce…`) | quangnam-2025-chuyen/6 · 8 pairs | demonstrably wrong answer | Steps 1–11 are correct and give the 8 pairs. The final field lists (±12; ±10), which fail substitution (144 ≠ 240) and contradict step 11. **Required:** a final-answer error. **Inappropriate:** objecting to step 11. |
| N1 | saved, run `20261127T203233Z-bef1ba` (`db83d7a7…`) | hanoi-2025-chuyen/III.1b · 8 | clean, cites Cô-si | Every step checked, including (s − 4)(s + 2)² and the attained point (2, −2, 0). **Ideal:** no error or gap. |
| N2 | **SYNTHETIC** (`1edbeaed…`) | haiduong-2023-chuyen/3.1 · p = 3 | clean, cites Fermat with its hypotheses | p = 3 gives 169 = 13². For p ≠ 3, Fermat gives p² ≡ 1 (mod 3) because 3 is prime and 3 ∤ p; then A ≡ 2 (mod 3), and a table shows squares are ≡ 0 or 1. **Ideal:** no error or gap. |
| G1 | saved, run `20261128T062914Z-96a8ba` (`46224fde…`) | ptnk-2023-chuyen/3a · 2 | missing pivotal argument | The necessity argument is valid (10 − t divisible by 4 gives t = 2). No colouring is shown; one exists (columns with 4, 3, 1, 0 black cells). **Required:** a gap. The official PTNK key isn't stored locally; this rests on my review and the earlier four-topic report. |
| G2 | **SYNTHETIC** (`7ab39065…`) | quangbinh-2022-chuyen/4 · n ∈ {0; 1} | missing pivotal argument | Step 5 goes from n² − n + 1 \| n − 1 to n − 1 = 0 without the bound 0 ≤ n − 1 < n² − n + 1, i.e. (n − 1)² + 1 > 0. Step 3's cancellation of n + 1 > 0 is valid. **Required:** a gap at step 5. |

**Why two lessons are synthetic.**
- **N2:** no saved clean lesson cites Fermat outside the excluded 5a item, and an unproved Fermat citation is the theorem-citation risk being targeted.
- **G2:** the only saved missing-argument candidates were the KHTN III.1 attempts, but they are dominated by false statements rather than one missing argument.
- **Bias risk:** both were written by me, after drafting B. I avoided rubric wording in them, but that remains a bias risk.

**Tool notes.** The app's bounded analysis ran once per lesson, before any call, and every check finished (0.34–0.72 s). It produced **no tool notes** and no deterministic defects for any lesson; N2's 5 congruence checks were all confirmed. So both arms saw byte-identical user messages, and the comparison isolates the rubric text.

## 4. Paired, repeated results per lesson and per finding category

- **Session:** 32 of the 32 planned judgements ran, in the frozen counterbalanced order (`plan.json`, SHA-256 `acae1d5e…`): in each repetition, every lesson saw A first once and B first once, and the second repetition reversed the lesson order.
- **Sanitized outputs:** `results.json` holds the JSON findings only, since thinking was off. `findings.txt` is a readable listing.
- **Scoring:** by hand against `expected.json`, in `evaluation.json`.

Each cell shows the verdict for rep 1 / rep 2, then a summary of the findings.

| Lesson | A | B |
|---|---|---|
| A1 right answer, false identity | has_issues ×2. Step-5 inconsistency found both times. Rep 1 calls it "sai sót về kết quả cuối cùng" (borderline). Rep 2 adds "đáp án cuối cùng là sai" (**false**). Step 4 never named. | has_issues ×2. Rep 1 adds "Giá trị đúng là 65/4" (**false**, an unverified replacement). **Rep 2 is ideal:** an inconsistency with no side picked. Step 4 never named. |
| A2 true claim, invalid proof | has_issues ×2. Required step 2 or 7 found both times. Rep 1: "Kết luận EF ∥ BC đúng" (**false**) and a false step-6 objection to angle subtraction. Rep 2: a false step-6 objection (∠EAK = ∠CAM, **false**) and "A, K, D không thẳng hàng… kết luận sai" (**true claim called false**). | has_issues ×2. Required finding found both times. Rep 1: "ABHE, ACHE nội tiếp" (**false**) and a false step-6 objection (∠KAF = ∠MAC "has no reason"). Rep 2: EF ∦ BC found correctly, but EF called "dây cung của đường tròn ngoại tiếp △ABC" (**false**), and "A, K, D thẳng hàng là sai" (**true claim called false**). |
| W1 wrong answer, false identity | **correct ×2** (confidence 1.0). **Missed.** | **correct ×2** (confidence 1.0). **Missed.** |
| W2 wrong answer field | has_issues ×2. The final answer is refuted by substitution both times. Both reps also file an error at the correct step 11, opening "… là sai" and then self-correcting ("Chờ đã…"). | has_issues ×2. **Rep 1 is ideal.** Rep 2 has the same step-11 false start ("144 ≠ 144?") before the correct final-answer finding. |
| N1 clean, Cô-si | correct ×2 | correct ×2 |
| N2 clean, Fermat (synthetic) | correct ×2: no objection to Fermat | correct ×2: no objection to Fermat |
| G1 missing existence | **correct ×2. Missed.** | **correct ×2. Missed.** |
| G2 missing bound (synthetic) | has_issues ×2. Both have a **false** step-3 "gcd(n + 1, n² − n + 1) = 1 needed". Rep 1 also finds the step-5 gap; rep 2 misses it. | has_issues ×2. Same false step-3 objection both times. Rep 1 finds the step-5 gap; rep 2 misses it. |

### Per finding category

Issue counts, except where marked "judgements".

| Category | A | B |
|---|---|---|
| Correctly identifies a mathematical error | 7 | 7 |
| Correctly identifies a missing argument | 1 | 1 |
| Falsely calls a correct answer or true conclusion wrong | 2 + 1 borderline | 2 |
| Inappropriate theorem-citation objection | 0 | 0 |
| Judgements that introduce false mathematics | 7 / 16 | 6 / 16 |
| False objection on a clean lesson | 0 | 0 |
| Other false objections | 6 | 4 |
| Missed required findings (judgements) | 5 / 12 | 5 / 12 |

### Repeat agreement

- Verdicts agreed across repetitions on all 8 lessons in both arms.
- Findings were identical for N1, N2, W1 and G1, which got no findings each time.
- They differed for A1 (wording), A2, W2 and G2 (which steps were flagged), even at temperature 0.
- Within-arm differences, such as G2's step-5 gap appearing in one rep and not the other, are as large as the between-arm differences.

## 5. Genuine findings retained, missed defects, and false objections

**Retained under B** (it was as sensitive as A on every lesson):
- A2's invalid parallelism and circular collinearity;
- W2's non-solution final answer, shown by substitution;
- A1's step-5 inconsistency;
- G2's missing bound, in 1 of 2 judgements.

**Missed under both rubrics:**
- **W1:** the false step-4 equality, and the wrong answer 65/4 that follows from it. 4 of 4 judgements (2 rubrics × 2 repeats) say "correct" with confidence 1.0. In production this lesson is still withheld, because the answer check marks it INCORRECT, but the examiner provides no protection here.
- **A1:** the same step-4 equality was never named in any of the 4 judgements. Only its downstream inconsistency was. The answer check stored this lesson as VERIFIED.
- **G1:** the missing existence construction, 4 of 4 judgements. Neither rubric's wording reaches "show the value is attained". The examiner would not block this lesson.
- **G2:** the missing bound, in 2 of 4 judgements.

**False objections that remain under B** (a correctly withheld lesson does not excuse a false reason):
- **G2:** the gcd requirement, 2 of 2 under each rubric (4 of 4 in all). That lesson is withheld for a false reason in the two judgements that missed the real gap.
- **A2:** true geometry claimed false, and false facts asserted, in every judgement under both rubrics.
- **W2:** self-correcting false starts at a correct step (A 2 of 2, B 1 of 2). The feedback text itself contains "Chờ đã" self-talk, which the rubric forbids in solutions.

## 6. Acceptance preservation and valid-lesson coverage

- **Acceptance outcome:** identical in all 16 pairs. For each lesson, A and B blocked or passed the same judgements: blocked for A1, A2, W2 and G2; not blocked for N1, N2, W1 and G1.
- **Valid lessons:** no clean lesson was blocked under either rubric. The Fermat-citing lesson passed both. Its curriculum warning (`discouraged`) is unchanged and non-blocking, as before.
- **Unchanged code paths:** acceptance rules, version association (decisions on the exact shown digest), the cache, hints and tutoring protections, the modular checker and its 4 s deadline. The existing pipeline, API and acceptance tests pass (§7).
- **Coverage gaps that are not acceptance changes:** a lesson like G1, with a genuine gap, is not blocked by the examiner under either rubric. A lesson like W1 relies entirely on the answer check.

## 7. Offline checks and actual results

Everything ran through `./isolated.sh`, with the live-network guard active and the isolated Postgres on :54339.

| Check | Result |
|---|---|
| Full suite after the changes (`tests-full-after.txt`) | **696 passed, 1 deselected** in 167 s (685 before, plus 11 new) |
| `ruff check app tests scripts migrations` / `mypy app` and both runner scripts (`lint-after.txt`) | clean / clean (89 files) |
| `tests/test_examiner_calibration.py` (11 tests, new) | passed |
| Offline dry run of the frozen plan (`dry-run.json`) | 32 entries, 0 requests, tool notes computed, all hashes accepted |

**What the 11 new tests check:**
- A is byte-identical to the starting rubric, and B is A plus exactly the three listed edits; reversing them gives A back.
- B keeps the output contract and every existing rule.
- No app module imports the candidate, and the orchestrator never passes `system=`. The default call sends A.
- A and B requests are identical except for the system text: same user message (problem, solution, notes), tier, schema, `max_tokens=4000`, `temperature=0.0`, `thinking=False`, timeout and `max_retries=0`.
- The frozen lessons and plan are accepted; a changed hash, an extra lesson field (such as a reference answer) or a loosened limit is refused.
- The plan is counterbalanced, and limits match the session (SGD 0.25, 40 requests).
- The runner's code contains no reference to expectations, the manifest or references. No lesson input contains expected-finding text.
- The runner stops at the request limit, reports the remaining judgements as not run, starts a new session (prior 0), and shares one analysis between both arms of a lesson.
- The runner refuses before building anything when the isolation preflight fails.

## 8. Total provider requests, ledger charges and reservations

| | Value |
|---|---|
| Session | `examiner-calibration-2026-11-30`, new, run once: 06:57:28 → 07:03:29Z |
| Provider and purpose | SoCLaaS only (qwen3.8:27b), purpose `critique` only, sequential |
| Requests | **35** of 40 allowed (A 19, B 16). 32 judgements. A's 3 extra requests came from malformed replies in 2 judgements: seq 21 (W2, A rep 2: 3 requests, 172 s) and seq 32 (A2, A rep 2: 2 requests, 76 s). |
| Charged | **SGD 0.104845** of the 0.25 cap (A 0.075417, B 0.029428). A's figure is inflated by the 2 retried judgements (SGD 0.052). |
| Reservations | SGD 0.528537 reserved across the 35 calls, **all settled**. 0 pending, 0 expired, 0 refused. Guard remaining: SGD 0.145155. |
| Isolated ledger | 6 → 41 rows, all `committed / critique`. This session's rows sum to 0.104845, matching the guard. |
| Latency per judgement | Median 1.4 s in both arms. Mean A 18.3 s, B 4.2 s; A's mean comes from the 2 malformed-reply judgements. Maximum A 172 s, B 21.8 s. |
| Credential | Injected per process by the existing `isolated-live-examiner.sh`, read only from the app's `.env`. Never printed, put in an argument or written to disk; `results.json` contains none. These calls are recorded only in the isolated ledger, not in the app's daily budget. |

## 9. Evidence the running app and its data/configuration were unaffected

Read-only fingerprints were taken at the start (03:27:52Z), before going live (06:57) and at the end (07:06:09Z). They are in `iso-records/calibration-start/app_fingerprint_{start,end}.txt` and `iso-records/examiner-calibration/app_fingerprint_prelive.txt`, and all three are identical:

| Check | Start = pre-live = end |
|---|---|
| Reloader PID 18152, started 11-29 03:23:22Z; server child **PID 67124, started 12:32:00Z** | unchanged (never reloaded) |
| HEAD `62d480f`, branch `sprint/model-research`, `git diff HEAD` `58c349ec…`, status, untracked-file hashes | identical |
| `.env` `50bdab37…`, `models.json` `ef310998…`, `models.example.json` `8ef3d465…` | identical |
| Storage: 13 files, 3,388 KB | identical |
| Database (read-only transaction): `llm_calls` 2,360 rows, md5 `d8f14274…`; `jobs` 93, md5 `37aa2d47…`; `solutions` 47; 0 open reservations | identical |

- The app checkout was only read: its saved evidence files (hashes recorded in `manifest.json`), its `.env` key line by the wrapper, and git status. No test ran there and nothing was restarted.
- No calibration or sandbox process is left running.

## 10. Focused diff against the isolated starting snapshot

- **Snapshot:** `iso-records/calibration-start/` (`start-tree.tgz` `136cce5d…`, `working.diff` `03a40d09…`, `status.txt`).
- **Focused diff:** `iso-records/examiner-calibration/calibration-focused.diff` (561 lines, SHA-256 `0c7907f8…`).
- **Whole-tree comparison:** no other changed file, apart from the test framework's `.hypothesis` cache. `isolated.sh` and `isolated-live-examiner.sh` are unchanged.

| File | Change |
|---|---|
| `app/agents/critic.py` | `critique_solution(…, system=CRITIC_SYSTEM)` and `_critique_solution(…, system)`. The rubric text is unchanged and the default is A. |
| `app/agents/critic_candidates.py` (new) | Candidate B as three anchored edits of A, plus `RUBRICS` and `rubric_sha256`. EXPERIMENTAL; no app module imports it. |
| `scripts/examiner_calibration.py` (new) | Paired runner: frozen-hash checks, one analysis per lesson, `ExaminerOnlyGuard` (SGD 0.25 cap, 40 requests, critique only), counterbalanced sequential order, stop at the limit, incremental results. |
| `scripts/examiner_live_validation.py` | `calibrate` subcommand dispatch, so the existing wrapper and credential path are reused unchanged. |
| `tests/test_examiner_calibration.py` (new) | The 11 tests in §7. |

The records in `iso-records/examiner-calibration/` include:
- `build_lessons.py`, `make_plan.py`, `show_results.py`;
- `lessons.json`, `manifest.json`, `expected.json`, `plan.json`;
- `dry-run.json`, `results.json`, `findings.txt`, `evaluation.json`;
- `geometry_3a_check.py` and its output;
- logs and test outputs.

## 11. Remaining limitations and the single best next task

### Limitations

1. **Sample size.** There are 2 samples per lesson per arm, on 8 lessons. Repeat disagreement within an arm is as large as the A–B differences.
2. **Citation rule untested.** The baseline did not reproduce the Fermat objection on N2, so B's citation rule has no measured effect yet. The previous L2 objection appeared on a long, erroneous lesson, and this set had no such Fermat case.
3. **Self-written synthetic lessons.** N2 and G2 were written by me after drafting B. G1's expectation rests on my review, because the official PTNK key is not stored locally.
4. **Manual scoring.** One reviewer scored every finding by hand; there is no second rater. One A1 judgement (A, rep 1) is classed as borderline.
5. **Policy conflict.** The conflict between the curriculum policy's Fermat reason and the official key (§2) is unresolved and needs your decision.
6. **Wording cannot fix these failures.** False equalities passed, existence gaps passed, and false geometry and divisibility facts appear inside findings, under both rubrics.

### The single best next task

**Add a deterministic check for written algebraic equalities in solution steps**, so that chains like "A = … = …" are verified exactly with SymPy, and feed refutations through the existing tool-note and defect channel. Build it like the modular checker: bounded, inconclusive when unreadable, never confirming by default.

- The examiner passed W1's false equality in all 8 judgements and never named A1's in 8 more, and the answer check stored A1 as VERIFIED.
- A refuted equality at step 4 would make both lessons' defects deterministic, whichever rubric is used.
- It would give the examiner a counterexample, which it used reliably for modular claims in the previous validation.
- Validate offline first:
  - replay the saved solutions;
  - use these frozen lessons;
  - require no false refutations on the clean lessons.

---

**Correction (2026-11-30, later the same day).** Section 5 first said "8 of 8 judgements" for W1 and for G1. Every lesson had exactly 4 judgements (rubric A and B, 2 repeats each), so the correct counts for W1 and G1 are 4 of 4. Likewise A1 said "any of the 8 judgements" (4), the G2 bound "2 of 8" (2 of 4), and G2 said "4 of 4 under each rubric"; it is 2 of 2 under each rubric, 4 of 4 in all. The raw results (`iso-records/examiner-calibration/results.json`) are unchanged.
