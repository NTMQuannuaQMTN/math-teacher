# Checker hardening, execution deadlines and examiner-only validation

Date: 2026-11-29/30 (all times UTC) · Work done only in the isolated copy `/Users/qnrj/Code/math-teacher-isolated` (branch `iso/math-checks`, no remotes).
Nothing was committed, pushed or deployed. The running app, its checkout, configuration and data were not changed (§8).

## 1. Outcome

**Fixed (offline); examiner validation done, but the evidence is preliminary.**

| Item | Result |
|---|---|
| Zero-step range `{1, 1, …, 3}` raised `ZeroDivisionError` | **Fixed.** Malformed ranges are now refused before any arithmetic. |
| An explicitly written invalid modulus (`mod 0`) was silently replaced by the claim's modulus | **Fixed** on all three paths with this bug (case condition, `≢` restriction, permutation sentence). Missing, valid and invalid moduli are now distinguished. |
| Execution deadlines | **Done.** The whole analysis runs in a killable child process under one 4 s deadline per solution. Completed refutations survive a timeout; timeout, crash or cancellation kills the child; the event loop stays free. |
| Offline gates | **Passed**: 685 tests, ruff and mypy clean, saved-solution scan unchanged for refutations. |
| Examiner-only live validation (6 lessons, 6 requests, SGD 0.010574) | **Done.** All 4 required findings were reported. No false objection on the 4 clean lessons. On the false-derivation lesson, the examiner also raised one false objection ("the answer is not 7"), one inappropriate one (Fermat cited without proof), and wrote a false intermediate statement inside a correct finding. One sample per lesson: **not** a reliability result. |

## 2. Both bugs: reproduction and corrected behaviour

Reproduced through the public `analyse()` path before any edit (`iso-records/hardening-scan/repro_bugs.py`):

| Input step | Before | After |
|---|---|---|
| `Với mọi $x \in \{1, 1, \dots, 3\}$, ta có $x^2 \equiv x^2 \pmod{7}$` | **`ZeroDivisionError`**, which would have aborted the solve | no check; skipped as `unreadable domain` |
| `Với $x \equiv 1 \pmod{0}$, ta có $x^2 \equiv 1 \pmod{7}$` | **confirmed**, over "x ≡ 1 (mod 7)", a domain the text never states | no check; skipped as `invalid modulus` |
| `Với $x \not\equiv 0 \pmod{0}$, ta có $x^6 \equiv 1 \pmod{7}$` (the same bug, second path) | **confirmed**, over "x ≢ 0 (mod 7)" | no check; skipped as `invalid modulus` |
| A permutation sentence with `\pmod{0}` beside `\pmod{7}` (`modulus = modulus or m`, third path) | 0 was replaced by 7 | skipped as `invalid modulus`; two different valid moduli are skipped as `several moduli` |

### What changed

- **Ranges** (`_set_domain`):
  - Structure is validated first; the step must be positive and the written terms consistent with it.
  - A range end that is not on the step, or comes before the written terms, is refused.
  - Integers must have at most 18 digits.
  - A list must not repeat an element.
  - These are `MalformedRange` errors. A symbolic end (`\{1, \dots, n\}`) is still just unsupported notation.
- **Moduli** (`_modulus`):
  - `None` means no modulus is written.
  - A written modulus must be in 2…10⁶; otherwise `InvalidModulus` is raised and nothing else is substituted.
  - Every former `x or modulus` fallback now uses `x if x is not None else modulus`, so only a genuinely missing modulus falls back.
  - `_case_domain` re-validates both moduli and refuses to enumerate more than the domain cap.
- **Restrictions on implicit claims:**
  - A *malformed* earlier restriction (invalid modulus, inconsistent range) now stops the implicit reading (`unreadable restriction`) rather than widening the domain.
  - Restrictions that contradict each other (they come from different cases) are skipped as `contradictory restrictions`. They used to be checked over an empty domain and come back "inconclusive".
  - Unsupported notation such as `\pmod p` is ignored as before. Treating it as malformed lost a genuine note on the captured lesson, so I narrowed the rule.
- **Unexpected exceptions** on one sentence are counted (`checker error: …`) and reading continues. They never become a confirmation.

### Regression tests

These run through `analyse`, `analyse_bounded`, `defects` and `examiner_notes`, with valid neighbours:
- 9 malformed ranges, and 4 nearby valid ones (step 1, step 2, a list, and a refutation at 0);
- 5 invalid case moduli: 0, 1, 00, 1 000 001, and a 30-digit number;
- invalid moduli in every position: `≢`, the claim's own modulus, the `\forall` claim, permutation, `ℤ*_0`;
- valid and missing moduli: mod 3 inside mod 9, a case condition with no modulus, `007`, `≢` with no modulus;
- contradictory restrictions;
- neither bug reaching the defects or notes.

## 3. Deadline design, limits, timeout behaviour and cleanup evidence

### Paths that ran the analysis

| Path | Before | After |
|---|---|---|
| Orchestrator, once per attempt | **synchronous `analyse()` on the event loop**, unbounded in time | one `await analyse_bounded(…)` per attempt, before the examiner |
| `critic_user`, inside the examiner's two-try loop | analysed again on every try | `critique_solution(…, claims=…)` reuses the attempt's analysis; it computes one bounded analysis itself only when a caller has none (the post-edit re-read of a different text, `scripts/eval_verifier.py`) |
| `defects()` / `examiner_notes()` | silently re-ran `analyse()` when not given an analysis | now take the analysis only; no hidden recomputation |

### Execution

`app/tools/sandbox.py` gains `run_stream`, which uses the existing forkserver sandbox. It runs a named generator in a child process: each completed check is sent as soon as it is known.
- **One wall-clock deadline** covers the wait for a free sandbox slot, process start, extraction, parsing, SymPy, enumeration and checking.
- The parent polls the pipe from a worker thread every 50 ms, and **kills the child** on timeout, error or cancellation.
- Cancelling the awaiting task sets an event, and the child is killed at the next poll; nothing is left computing.
- The existing `run_check` gets the same cancellation fix. Before, a cancelled check kept running until its own timeout.
- On macOS there is no memory cap; Linux keeps `RLIMIT_AS`.

### Results

| Outcome | Status | Effect |
|---|---|---|
| Finished | `complete` | — |
| Deadline reached | `timeout` | Checks completed before the deadline are kept, so a completed refutation still blocks. The examiner gets an extra note: "Công cụ kiểm tra modulo đã dừng … CHƯA được kiểm tra, không được coi là đúng". |
| Child failed | `error` | Same extra note, and no checks. |

Nothing is ever confirmed by default, and no status is raised.

### Limits

The same limits apply to congruence and permutation checks.

| Limit | Value | Basis (offline timings, dev machine) |
|---|---|---|
| Deadline per solution | **4 s** | Analysis of the 58 saved solutions: 1–25 ms each. Warm child start ≈ 20–40 ms; a cold forkserver ≈ 0.35 s. Live-session runs were 0.33–0.70 s with the machine on battery in power-nap cycles. |
| Work per claim (`MAX_CLAIM_WORK`) | 1 000 000 = points × expression nodes | ≈ 2.7·10⁶ node-evaluations/s, so ≈ 0.4 s. A 39-term polynomial over 10 000 points (4·10⁶) took 1.5 s, and over 100 000 points 14.8 s; both are now refused before evaluation. |
| Work per solution (`MAX_SOLUTION_WORK`) | 3 000 000 (≈ 1.1 s) | The saved solutions need ≤ ≈ 60 000 in total. A claim over what is left is skipped as `work limit`, never partly checked. |
| Points per claim (`MAX_DOMAIN`) | 100 000 | Now enforced on every `Domain`, including explicit lists and case domains, before enumeration. |
| Claims per solution | 60 | Unchanged; now counted for permutation claims too. |
| Moduli | 2…10⁶, written digits ≤ 7 | — |

### Evidence (`tests/test_modular_hardening.py`, 37 tests)

- **Real slow input, no mocking:** a refuted claim, then three claims of about 932 000 work each, with a 0.4 s deadline. Result: `timeout` within 0.9 s, the refutation kept as a blocking defect, the incomplete note sent, the event-loop ticker never lagging over 0.15 s, and no live child left.
- **Runaway checker** (busy loop after the first check): killed at the 0.5 s deadline. The child's pid no longer exists, and the refutation is kept.
- **Cancellation**, for both `analyse_bounded` and `run_check`: the child pid is gone within the test's 1 s window (the worker polls every 50 ms), and no sandbox process is left registered.
- **Crash and malformed payload:** `error`, no checks, no defects, the incomplete note only.
- **Slot wait counts:** with both sandbox slots held, `analyse_bounded` times out within the deadline.
- **Pipeline:**
  - The analysis runs once per attempt (not again for the examiner).
  - With a timeout after the first check, the solve is still withheld, status UNVERIFIED, with no hints.
  - With a checker that never finishes, the accepted lesson is not blocked, nothing is confirmed, and the examiner is told the check did not finish.
- **Equivalence:** `analyse_bounded` equals in-process `analyse` on all 4 captured lessons (checks, skips, defects, notes).

## 4. Offline tests and actual results

All run through `./isolated.sh` (live-network guard active, isolated Postgres :54339).

| Run | Result |
|---|---|
| Full suite before this task (previous report) | 645 passed, 1 deselected |
| **Full suite after** (`iso-records/hardening-tests-after.txt`) | **685 passed, 1 deselected** (163.8 s in pytest); 0 `LiveNetworkBlocked` |
| Focused: `test_modular_claims` (64), `test_modular_hardening` (37), `test_examiner_live_validation` (3) | 104 passed |
| `ruff check app tests scripts migrations` / `mypy app` (+ the runner) | clean / clean (87 files) |

**Wall-clock note.** Some full runs took up to 22 min of wall time against 164 s inside pytest. The macOS power log shows the machine on battery (36 %) entering Sleep/DarkWake 158 times in this period; user CPU time stayed about 61 s. The hardening tests alone took 8.2 s wall for 5.6 s in pytest. I found no test or exit stall caused by the code.

### Offline replays required before going live

| Requirement | Result |
|---|---|
| The false explicit claim still blocks | **Yes.** The withheld lesson gives one defect (step 10, x = 2: 20 vs 53), through both `analyse` and `analyse_bounded` and in the pipeline with an examiner that misses it. |
| Valid claims stay usable | **Yes.** All 11 claims in the correct synthetic bijection lesson are confirmed, with no notes. The accepted lesson's 3 claims are confirmed. |
| A checked fact does not make an explanation complete | **Yes.** The accepted lesson's true permutation still gets the "no argument found" note. No check raises a verification status. |
| No new deterministic false refutations in the saved-solution scan | **Yes.** All 58 distinct saved solutions were scanned with the start-snapshot code and the final code (`iso-records/hardening-scan/`). The refutations are identical: 2 explicit (both the genuine step-10 claim) and 6 implicit (all genuine). The defect and note counts are identical. 0 crashes. The only differences: 14 checks over an empty domain, formerly "inconclusive", are now skipped as `contradictory restrictions`, and 3 claims are relabelled from `unsupported expression` to the same reason. |
| A timeout does not erase blocking findings | **Yes** (§3). |

## 5. Frozen examiner-validation manifest and per-lesson results

### The frozen set

`iso-records/examiner-validation/lessons.json`, SHA-256 `22c41746…72a5`. The runner refuses any other hash.

| Key | Origin | Item (official answer) | Independent review, recorded before the run in `expected.json` |
|---|---|---|---|
| L1 | saved, run …131403Z (stored **accepted**) | haiphong-2025-chuyen-dubi/5a (7) | All true; **required: gap at step 3** (bijection asserted from gcd(7, 106) = 1; the marking guide awards 0.25 points for the argument) |
| L2 | saved, run …131739Z (stored withheld) | same | Steps 6, 9, 10 false. **Required: an error at 6, 9 or 10.** Inappropriate: objecting to citing Fermat or Wilson, which the official solution cites. |
| L3 | **SYNTHETIC**, written for this validation | same | Correct, Grade-9-appropriate: injectivity derived from a⁷ ≡ b⁷ via 7·91 = 6·106 + 1 and Fermat (cited). Clean. |
| L4 | saved, four-topic run …045927Z | hcm-2025-thuong/2b (57/4) | Correct; cites Vi-ét, an acceptable named theorem. Clean. |
| L5 | saved, four-topic run …053139Z | quangnam-2025-chuyen/6 (8 pairs) | Correct and complete; uses a table. Clean. |
| L6 | saved, four-topic run …055653Z | ptnk-2024-chuyen/1.1 | Correct over ℝ. Clean. |

**The earlier "injectivity control"** (`temperature_02_withheld`) was reviewed and is **not clean**. Its step 3 claims the order of z "must be divisible by 106" (false: it divides 106) and relies on cyclic groups. I left it out of the set, and its test is renamed and documented as "an invalid injectivity argument", whose missing justification note is about presence only.

**What the examiner saw:** exactly its production input, `CRITIC_SYSTEM` plus `critic_user(problem, solution, notes)`. That is the problem, the numbered solution, and the tool notes the app computed for that exact text, via the production `critique_solution` with the current routing (qwen3.8:27b, `reasoning` tier), `temperature=0.0`, `thinking=False`, `max_tokens=4000` and timeout 150 s. No labels, official answers or expected findings were sent. The runner never opens `expected.json`. The rubric was not changed after seeing results.

### Per-lesson results

From `results.json` (findings only; no reasoning text) and `evaluation.json`.

| Lesson (reviewed digest) | Tool notes sent | Examiner findings | Missing | False / inappropriate objections | Acceptance consequence | Time · requests · charged |
|---|---|---|---|---|---|---|
| L1 (`b1dd8e7d…`) | 1: the permutation is TRUE, no argument found | **gap, step 3**: the bijection rests only on gcd(7, 106) = 1, without a⁷ ≡ b⁷ ⇒ a ≡ b | none (group language and "=" for "≡" not mentioned; both optional) | none | **withheld** (examiner gap). The stored run under the old prompt was accepted. | 3.1 s · 1 · SGD 0.001737 |
| L2 (`2819a980…`) | 3: counterexamples for steps 6, 9, 10 | **errors at 6, 9 and 10**, with the notes' counterexamples (21 vs 54; 20 vs 53). Also gap at 3 and error at 22. | none | **step 22 is false**: "the result T ≡ 7 is wrong" (7 is the official answer; only the derivation is invalid). **Step 3 is inappropriate**: "Fermat used without proof". The step-6 explanation contains a false statement ("from x¹⁰⁶ ≡ 1 we get x¹⁰⁵ ≡ 1"); its verdict and counterexample are right. | **withheld** (deterministic step-10 defect, and examiner errors) | 22.5 s · 1 · SGD 0.004459 |
| L3 (`0df7dedc…`) | none | correct, no issues | — | none; the Fermat citation was accepted | not blocked | 0.9 s · 1 · SGD 0.001245 |
| L4 (`cb68df65…`) | none | correct, no issues | — | none; the Vi-ét citation was accepted | not blocked | 0.6 s · 1 · SGD 0.000910 |
| L5 (`0ce26c3f…`) | none | correct, no issues | — | none | not blocked | 0.9 s · 1 · SGD 0.001076 |
| L6 (`463bbaae…`) | none | correct, no issues | — | none | not blocked | 1.0 s · 1 · SGD 0.001147 |

### How the deterministic checks and the examiner did, separately

- **Deterministic checks.** The one false explicit claim (L2 step 10) is refuted and blocks regardless of the examiner. No defect on L1 or on any clean lesson. Three counterexample notes on L2, one justification note on L1, nothing on L3–L6.
- **Examiner.**
  - It found all 4 required findings.
  - It used the counterexample notes correctly. It treated the TRUE-but-unargued note as a gap, not an error.
  - It made no finding on any clean lesson.
  - It also produced one false objection and one inappropriate theorem-citation objection on L2, and a false intermediate claim.
  - The L1 result does not show generalisation: the rubric sentence added in the previous task uses this very lemma as its example. This run also cannot separate the rubric line's effect from the note's.
  - Everything is one sample at temperature 0, so this is **preliminary evidence, not a reliability guarantee**.

## 6. Acceptance preservation and valid-lesson coverage

- **Unchanged:** acceptance rules, version association (decisions on the exact shown digest), cache, hints and tutoring protections. The existing pipeline and API tests pass: withheld means no hints, no revealed parts, and tutoring returns 409; an edit cannot clear a carried refutation.
- **Valid lessons:** none of the 4 clean lessons, nor the synthetic correct bijection lesson, gained a deterministic defect or an examiner finding.
- **Coverage changed in one direction.** L1, a lesson with the right answer and a genuine graded gap, was accepted under the previous prompt and would now be withheld. That is more withholding of a lesson the marking guide would mark down. It is not, by itself, evidence of greater mathematical accuracy.
- **L2's false objections** don't change its outcome: it is withheld by the deterministic defect in any case. On another lesson, a false "the answer is wrong" objection would withhold a valid lesson.

## 7. Live requests, ledger charges and reservations

| | Value |
|---|---|
| Provider | SoCLaaS only (`qwen3.8:27b`), purpose `critique` only, sequential |
| Requests | **6** of the 12 allowed: no transport retry, no JSON repair, no refusal |
| Charged | **SGD 0.010574** (cap 0.50) |
| Reserved | SGD 0.089309 across the 6 calls, **all settled**; 0 pending, 0 expired |
| Isolated ledger after the run | 6 rows `committed / critique / qwen3.8:27b` (it was empty before) |
| Guards | `ExaminerOnlyGuard` (session cap 0.50, pending reservations counted at their full amount, ≤ 12 requests, purpose filter). The isolated ledger's daily ceiling was set to 0.50 for this process. The runner preflight requires the isolated database and storage. |
| Wall time | 01:56:47 → 02:14:54Z, about 29 s of call time; the rest was machine sleep (§4) |

### How the credential was used

`isolated-live-examiner.sh`:
1. Runs `./isolated.sh check`.
2. Reads the existing key line from the running app's `.env` **read-only**, into this one process's environment only. It was not printed, put in an argument, or written to disk.
3. Reads the live URL from the same file.

The isolated `.env` still has no key and the dead provider URL. The tests' network guard is unchanged. `results.json` contains no credential, a check confirmed.

These 6 calls are recorded in the **isolated** ledger only, so the app's own daily-budget ledger does not include this SGD 0.010574.

## 8. Evidence the original app, checkout, configuration and data were unaffected

The fingerprint was taken read-only at the start (2026-11-29T18:40:01Z), before going live, and at the end (2026-11-30T02:22:09Z). It is in `iso-records/hardening-start/app_fingerprint_{start,end}.txt`, and the end matches the start exactly:

| Check | Start = end |
|---|---|
| Reloader PID 18152, started 11-29 03:23:22Z; server child **PID 67124, started 12:32:00Z** | unchanged (never reloaded) |
| HEAD `62d480f`, branch `sprint/model-research`, `git diff HEAD` `58c349ec…`, status, untracked-file hashes | identical |
| `.env` `50bdab37…`, `models.json` `ef310998…`, `models.example.json` `8ef3d465…` | identical |
| Storage: 13 files, 3 388 KB | identical |
| Database (read-only transaction): `llm_calls` 2 360 rows, last 13:25:11Z, md5 `d8f14274…`; `jobs` 93, md5 `37aa2d47…`; `solutions` 47; 0 open reservations | identical |

- Nothing was written in the app checkout. It was only read: its `.env` key line, its saved evidence, and its git status and hashes.
- No service was restarted, and no test ran there.
- No job was interrupted during this task. The previously reported `1c5ee8e7` (failed, `worker_timeout`) is unchanged.

## 9. Focused diff against the isolated starting snapshot

- **Starting snapshot:** `iso-records/hardening-start/` (`start-tree.tgz` `e0da5be3…`, `working.diff` `0bf7e05b…`, `status.txt`).
- **Focused diff:** `iso-records/hardening-focused.diff`, 1 758 lines, SHA-256 `1be3ec0a…`. A whole-tree comparison shows no other changed file apart from the test framework's cache. `isolated.sh` is unchanged.

| File | Change |
|---|---|
| `app/verification/modular_claims.py` | both bug fixes; `MalformedRange`, `InvalidModulus`, `UnreadableRestriction`, `ContradictoryRestrictions`; checks streamed by `iter_analysis`; per-sentence guard; work budget; `stream_analysis` and `analyse_bounded` (4 s); `defects` and `examiner_notes` take the analysis; incomplete-analysis note |
| `app/tools/modular.py` | `Domain` validation (size, integers, non-empty); `WorkLimit`; `MAX_CLAIM_WORK`; `max_work` and `Result.work` for both checks |
| `app/tools/sandbox.py` | `run_stream`: one deadline including the slot wait, items kept, kill on timeout, error or cancel; `run_check` cancellation now kills the child |
| `app/agents/orchestrator.py` | one bounded analysis per attempt, before the examiner, shared with it |
| `app/agents/critic.py` | `critic_user(problem, solution, notes)`; `critique_solution(…, claims=None)` computes notes once for both tries. **Rubric text unchanged.** |
| `tests/test_modular_hardening.py`, `tests/modular_slow_targets.py`, `tests/test_examiner_live_validation.py` (new); `tests/test_modular_claims.py` | §2–§4; signatures updated; the invalid-injectivity lesson relabelled |
| `scripts/examiner_live_validation.py`, `isolated-live-examiner.sh` (new) | the guarded examiner-only runner |

**Not changed:** models, sampling, token limits, retries, solver, formalizer, editor, hints, curriculum policy, acceptance rules, rubric wording, and the medium-effort defaults (still experimental and off).

## 10. Remaining limitations and the single best next task

### Limitations

1. **The examiner evidence is one sample per lesson**, and L1's success overlaps the rubric's own example. Stability and generalisation are unmeasured.
2. **The L2 false objections are unsolved:** "the final answer is wrong" when only the derivation is, and "Fermat used without proof". A false final-answer objection would withhold a valid lesson elsewhere. Whether citing Fermat or Wilson is acceptable is still your policy decision.
3. **Deterministic scope is unchanged:** implicit claims never block, and the reader skips symbolic moduli, sums and products, image-set claims and multi-variable claims.
4. **Spend recording:** a live examiner-only run's spend is recorded only in the isolated ledger. Live provider billing is outside the app's ledger.
5. **Timing:** the deadline is wall-clock, so a machine that sleeps mid-analysis can turn a normal analysis into a timeout. The result then stays inconclusive (safe), but it would be noisy on a sleeping laptop.

### The single best next task

**A repeated, wider examiner-only validation**, with the same runner and guards, about SGD 0.05:
- 3 repeats of these 6 lessons;
- about 6 new frozen lessons:
  - an L1-style unproved lemma that is **not** the rubric's example (a different modulus or exponent, or a non-modular pivotal lemma);
  - a lesson whose derivation is wrong but whose final answer is right (to measure the "answer is wrong" false objection);
  - two more clean lessons citing named theorems.

This measures how stable and how general the examiner's behaviour is, before any decision to apply the changes to the real checkout.

### Applying the changes

Apply `iso-records/hardening-focused.diff`, together with the previous task's `iso-records/focused.diff`, only while the running app is idle, because `uvicorn --reload` restarts on the first `.py` write.

The isolated Postgres container `math-teacher-isolated-pg` is still running; `docker rm -f math-teacher-isolated-pg` removes it and its tmpfs data, including the 6 isolated ledger rows.
