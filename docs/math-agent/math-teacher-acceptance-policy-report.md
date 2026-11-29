# Math Teacher: solution acceptance policy

Date: 2026-11-28 (times UTC), 08:48–09:30. Branch `sprint/model-research`. The work was entirely offline: zero live provider calls (§9). Nothing was committed, pushed or deployed.

The starting state was snapshotted to `services/api/var/acceptance-2026-11-28/start-snapshot/` at 08:48:45Z. It holds 40 uncommitted entries, and the SHA-256 of `git diff HEAD` starts with `1f9996ced3d44551`. All earlier uncommitted work is preserved, including the structured-output change and step recovery.

Supporting files are in `services/api/var/acceptance-2026-11-28/artifacts/`:
- `focused.diff`: the diff against the snapshot.
- `openapi.diff`: the API contract change.
- `replay-before.jsonl` and `replay-after.jsonl`: the 12 captured runs replayed on the starting code and on the new code.

## 1. Outcome

A solve attempt with a known, unresolved mathematical problem is no longer presented as a lesson. One shared policy, `app/verification/acceptance.py`, decides this. Its decision is applied at every point where an attempt becomes something a student may trust:
- choosing the best attempt;
- the copy edit;
- what the solve job stores;
- the shared cache;
- hints;
- tutoring;
- the API view.

The same rules apply to rows stored before this change. Those rows are read through the policy and are never rewritten.

### Before and after, on the two failures from the evaluation

These are replayed from the saved replies (§4).

| | Before | After |
|---|---|---|
| **hcm-2025-chuyen/3a**: invalid proof; examiner errors at steps 2 and 3 plus 2 gaps | Stored as PARTIALLY_VERIFIED with 5 hints. Shown as a lesson with all its steps. Shared with other users through the cache, because PARTIALLY_VERIFIED was cacheable. Tutoring available. | Stored as UNSOLVED, with an acceptance record (`blocking_findings`, unresolved: proof). No hints, and the hint call is not made. Not shared. The student reads: *"Chứng minh tìm được còn lỗi hoặc thiếu lập luận chưa được khắc phục, nên hệ thống chưa đưa ra lời giải cho bài này. Em có thể bấm “Giải lại”."* Tutoring refused. The attempt is kept under `result.withheld_attempt`. |
| **haiphong-2025-chuyen/5b**: answer 8, reference 10; examiner gap at step 17 | Stored as UNVERIFIED (already not cacheable) with 5 hints. Shown as a lesson. Tutoring available. | Withheld the same way (unresolved: both): *"Cả đáp số và lời giải đều chưa được xác nhận …"*. Note: this item is withheld only because of the reported **gap**. The examiner itself wrote "Mặc dù kết quả 8 là đúng" ("although the result 8 is correct"), and no tool checks this answer (§4, §10). |

The other 9 solved runs are unchanged: same label, same hints, same model calls, still shared if cacheable. Run 11 (declined by the solver) is also unchanged.

**One deliberate change outside the two failures:** an attempt whose answer a tool *refuted* (INCORRECT) is now withheld too.
- Before, it was shown with its steps under the warning "Lời giải dưới đây có thể sai" ("the solution below may be wrong").
- After, students see why it was withheld. The refuted attempt is kept for review.
- `test_incorrect_results_are_not_shared` was updated to match.

### Three separate measures

These are on the 12 captured runs. Each item is counted once, and the denominators include everything.

| Measure | Before | After | Comment |
|---|---|---|---|
| Correctness of the generated maths: correct answer or valid proof | 9/12 | 9/12 | **Unchanged.** The policy does not change what the solver writes. |
| Known-invalid returned attempts kept from students (#7, #12) | 0/2 | 2/2 | #12 is withheld because of a reported gap, not because its wrong answer was detected. |
| Correct returned outcomes wrongly withheld | n/a | 0/9 | |
| Coverage: an accepted lesson is available | 11/12 presented (9 correct, 2 wrong) | 9/12 accepted (9 correct, 0 wrong) | The 3 without a lesson: #7 and #12 withheld, #11 declined by the solver. |
| Accepted lessons whose explanation is fully valid (manual review) | 6/11 presented | 6/9 accepted | #6 (summary slip), #8 (missing existence example) and #10 (unproved lemma) are still accepted: the examiner did not report them. |

More withholding is not better maths. It means fewer known-bad lessons, at the cost of fewer lessons overall.

## 2. Acceptance decision table

The policy is applied to the exact solution version that would be shown.

| # | Condition | Decision | Student sees | Hints | Cache | Tutoring |
|---|---|---|---|---|---|---|
| 1 | `solved = false` (the solver declined) | `not_solved`: existing behaviour | The solver's own reason | none | no | no |
| 2 | A tool refuted the answer (INCORRECT) | **withheld** (`answer_refuted`, unresolved: both) | "Đáp số … đã bị công cụ kiểm tra bác bỏ …" | none | no | no |
| 3 | An unresolved examiner **error** or **gap**, or a deterministic defect (a repeated step, a wrong residue-table cell) | **withheld** (`blocking_findings`) | One of three Vietnamese messages; see below | none | no | no |
| 4 | Only examiner **presentation** notes and/or curriculum warnings | accepted | The lesson, label unchanged | yes | if VERIFIED or PARTIALLY_VERIFIED and not NON_COMPLIANT (unchanged) | yes |
| 5 | No examiner review exists (unavailable, or the examiner is switched off) | accepted on the tool label alone, `examiner: "unavailable"` | The lesson, plus "Các bước lập luận … chưa được giám khảo đọc lại; hãy tự kiểm tra từng bước." ("not re-read by the examiner; check each step yourself") | yes | as row 4 | yes |
| 6 | The examiner read an earlier version (an edit kept, but the re-read failed) | accepted if nothing blocks, `examiner: "earlier_version"` | The lesson | yes | as row 4 | yes |
| 7 | None of the above | accepted, label unchanged | The lesson | yes | as row 4 | yes |

**What a withheld attempt leaves unresolved.** The `unresolved` field and the message say which part remains open:
- **A proof question:** `proof`, "Chứng minh tìm được còn lỗi hoặc thiếu lập luận …".
- **An answer question whose every answer was confirmed `exact` or `exhaustive` by a tool:** `proof`, "Đáp số đã được công cụ kiểm tra, nhưng lời giải còn lỗi …" ("the answer was checked by the tool, but the solution still has errors …").
- **Otherwise:** `both`, "Cả đáp số và lời giải đều chưa được xác nhận …" ("neither the answer nor the solution is confirmed").

A bounded search, sampled points or an attained value do not establish an answer.

**Rules that keep the labels honest:**
- No row is rejected for its label alone. PARTIALLY_VERIFIED and UNVERIFIED results with no blocking finding are accepted (rows 4–7; test `test_labels_alone_never_decide`).
- An absent examiner finding is not treated as proof. "Accepted" keeps the tool label: VERIFIED means an exact answer check; PARTIALLY_VERIFIED means a bounded search, sampled figures or an attained value; UNVERIFIED means no tool check. The API's `examiner` field says whether the examiner read the exact text shown.

**Edits and versions.** Each examiner review records the solution digest it read (`Attempt.reviewed_digest`). The copy editor can only delete and trim text, so an edit never resolves a mathematical finding.
- **A blocking finding on text the edit kept** (unchanged or trimmed, or a whole-part finding) is carried forward, renumbered (`Attempt.carried`). It is carried even if the examiner's re-read of the edited text does not repeat it.
- **A blocking finding on a step the edit deleted** is about text no longer shown. The examiner's re-read of the exact edited version decides. The finding is kept in the record (`on_deleted_steps`), not dropped silently.
- Only a new solver attempt can resolve a finding.

**Selection is unchanged.** `Attempt.score()` already ranked an attempt with blocking findings no higher than UNSOLVED. It now asks the shared policy, including carried findings. An acceptable attempt still beats a rejected one, before or after it. When no attempt is acceptable, because revisions, time or budget ran out, the best one is stored withheld.

## 3. Files changed

Changes against the snapshot: `services/api/var/acceptance-2026-11-28/artifacts/focused.diff` (1,614 lines, about 75% of them tests) and `openapi.diff`.

| File | +/− | What |
|---|---|---|
| `services/api/app/verification/acceptance.py` (new) | +262 | The policy:<ul><li>rules and limits (docstring);</li><li>`Acceptance` (l.72);</li><li>`blocking_issues` and `blocking_findings` (l.114–125);</li><li>`answers_established` (l.131);</li><li>`assess` for live attempts (l.176);</li><li>`of_stored` and `_legacy` for stored rows (l.198–223);</li><li>`withheld_result` (l.225);</li><li>`presented`, the single read path (l.251).</li></ul> |
| `services/api/app/agents/orchestrator.py` | +54 −12 | <ul><li>`Attempt.reviewed_digest`, `carried` and `on_deleted_steps`; `Attempt.acceptance()` (l.147); `score()` uses the policy (l.157).</li><li>`mark_remaining_issues` uses the shared note (l.246).</li><li>Review digest recorded (l.599).</li><li>Carried and deleted-step findings across the edit (l.646–671).</li><li>Decision before marking, and hints only when accepted (l.690–699).</li><li>Decision added to the diagnostic span.</li></ul> |
| `services/api/app/agents/editor.py` | +20 −7 | `step_deleted` (l.232) and `remap_issues` (l.237), split out of `remap_critique` with the same behaviour. |
| `services/api/app/verification/verdict.py` | +5 −1 | The display-mismatch note named as `DISPLAY_MISMATCH_VI` (l.149); same text. |
| `services/api/app/workers/solve_job.py` | +37 −17 | `stored_solution()` (l.37): stores the decision; a withheld attempt goes under `withheld_attempt`, with status UNSOLVED and NOT_CHECKED (l.57). |
| `services/api/app/solvers/service.py` | +14 −4 | Cache: up to 20 candidates, the first trusted one is shared (l.82–83). `presented()` (l.124). `solution_hints()` returns accepted hints only (l.129). |
| `services/api/app/api/v1/serialize.py` | +12 −5 | Everything read through `presented()` (l.79); new fields `acceptance`, `unresolved` and `examiner` (l.97). |
| `services/api/app/api/v1/schemas.py` | +10 | `SolutionOut.acceptance`, `unresolved` and `examiner` (l.295–302), all optional. |
| `services/api/app/tutoring/service.py` | +8 −1 | Session start and feedback refuse a withheld row: `solution_not_accepted` (l.61, l.121). |
| `services/api/openapi.json`, `apps/web/lib/api-types.ts` | +51, +15 | Regenerated (`make openapi`); additions only. |
| `apps/web/components/HintPanel.tsx` | +14 −6 | With no lesson (`solved === false`), it shows the reason instead of "em có thể xem lời giải đầy đủ" ("you can view the full solution") and hides the reveal button. |
| `apps/web/components/SolutionView.tsx` | +5 | The "chưa được giám khảo đọc lại" (examiner did not re-read) note for an accepted solution with no examiner review. |
| `services/api/scripts/diagnose_solve.py`, `evaluate.py`, `run_benchmark.py` | +2 each | Record the decision next to `correct`, so correctness, rejection and coverage can be reported separately. Their scoring is unchanged. |
| `services/api/tests/conftest.py` | +45 | `_no_live_network` (l.224): an autouse guard that refuses non-loopback connections and DNS lookups. |
| `services/api/tests/replay.py` (new) | +88 | `ReplayProvider`: plays back the captured SoCLaaS replies through the real stack. |
| `services/api/tests/fixtures/four_topic_replay/` (new, 400 KB) | 13 files | Extracted from the saved evidence: problem text (never the reference), run settings, the live catalogue, and each provider call's recorded reply or failure. |
| `services/api/tests/test_acceptance.py`, `test_acceptance_replay.py`, `test_ocr_structured_mode.py`, `test_network_guard.py` (new) | +331, +132, +78, +33 | §5 |
| `services/api/tests/test_api_solve.py` | +13 −2 | The INCORRECT test updated to the withheld behaviour (§1). |

**What did not change:**
- model IDs, prompts and schema field order;
- reasoning settings, output limits and retries;
- solving behaviour and the revision loop;
- the structured-output change and step recovery;
- stored data: no migration, no row rewritten.

## 4. Saved-case replay

`tests/test_acceptance_replay.py` replays each of the 12 captured runs offline. It uses the replies SoCLaaS actually returned, including the recorded timeouts and connection failure, and goes through:
- the real gateway, orchestrator, tool checks, examiner rounds, editor and hint stage;
- then `stored_solution` and the student API view.

**The replay is faithful.** On the starting code:
- all 12 runs reproduce their live status;
- every recorded call is consumed;
- nothing diverges.

(`replay-before.jsonl`; the temporary recording test was deleted afterwards.)

| # | Item | Live status | Decision | Stored as | Hints before → after | Findings on the returned version |
|---|---|---|---|---|---|---|
| 1 | hcm-2025-thuong/2b | VERIFIED | accepted | VERIFIED | 4 → 4 | none |
| 2 | quangnam-2025-chuyen/6 | PARTIALLY_VERIFIED | accepted | PARTIALLY_VERIFIED | 4 → 4 | none |
| 3 | hanoi-2025-chuyen/IV.1 | PARTIALLY_VERIFIED | accepted | PARTIALLY_VERIFIED | 4 → 4 | none |
| 4 | quangninh-2025-thuong/II.7 | UNVERIFIED | accepted | UNVERIFIED | 4 → 4 | none |
| 5 | ptnk-2024-chuyen/1.1 | VERIFIED | accepted | VERIFIED | 4 → 4 | none |
| 6 | dongnai-2024-chuyen/4.1 | PARTIALLY_VERIFIED | accepted | PARTIALLY_VERIFIED | 5 → 5 | none |
| 7 | hcm-2025-chuyen/3a | PARTIALLY_VERIFIED | **withheld** (proof) | UNSOLVED | 5 → **0** | 6 blocking (see below) |
| 8 | ptnk-2023-chuyen/3a | UNVERIFIED | accepted | UNVERIFIED | 4 → 4 | none |
| 9 | hanoi-2025-chuyen/III.1b | PARTIALLY_VERIFIED | accepted | PARTIALLY_VERIFIED | 4 → 4 | none |
| 10 | haiphong-2025-chuyen-dubi/5a | UNVERIFIED | accepted | UNVERIFIED | 4 → 4 | none |
| 11 | khtn-2025-vong2/III.1 | UNSOLVED | not solved (unchanged) | UNSOLVED | 0 → 0 | n/a |
| 12 | haiphong-2025-chuyen/5b | UNVERIFIED | **withheld** (both) | UNSOLVED | 5 → **0** | 1 gap (step 17) |

**What the table shows:**
- **Valid solutions kept:** every accepted run was reviewed by the examiner on the exact text shown (`examiner: "reviewed"`), with no blocking finding. Each makes the same calls as live, hints included.
- **Invalid attempts withheld:** #7 and #12. In both, the only call no longer made is the hint call (about USD 0.001–0.003 each at catalogue prices).
- **#7 (HCM 3a):** the edit deleted 5 steps, and the examiner's re-read still reported 4 blocking findings: errors at steps 2 and 3 (false angle equalities), and 2 whole-proof gaps.
  - 2 more pre-edit findings, on text the edit kept, were carried forward.
  - 4 pre-edit findings sat on deleted steps and are recorded in `on_deleted_steps`.
- **#12 (Hải Phòng 5b):**
  - The existing evidence does identify a blocking defect, the examiner's step-17 gap: "the upper bound |T| ≤ 8 is not rigorous". The policy respects it.
  - No existing check detects that the answer is wrong. The same examiner wrote "Mặc dù kết quả 8 là đúng" ("although the result 8 is correct"). The answer has no tool template, so it is UNVERIFIED.
  - `test_the_5b_limit_without_the_examiner_finding` takes the captured solution and the real tool checks and changes one thing: the examiner verdict is set to clean. The wrong answer 8 is then **accepted** as UNVERIFIED.
  - That test labels itself synthetic. Nothing in the code special-cases this item or its answer.

## 5. Tests run

All runs are offline under the network guard.

| Check | Command (`services/api` unless noted) | Result |
|---|---|---|
| Acceptance, synthetic cases | `uv run pytest tests/test_acceptance.py` | **20 passed** |
| Acceptance, captured replays | `uv run pytest tests/test_acceptance_replay.py` | **13 passed** (12 replays + the 5b limit) |
| OCR offline | `uv run pytest tests/test_ocr_structured_mode.py` | **4 passed** |
| Network guard | `uv run pytest tests/test_network_guard.py` | **3 passed** |
| Full backend suite | `uv run pytest -q` | **545 passed**, 1 deselected (the `live` marker, skipped by default). Re-run at 09:28 after the last edit, with the same result. |
| Focused regression | `uv run pytest tests/test_acceptance.py tests/test_acceptance_replay.py tests/test_ocr_structured_mode.py tests/test_network_guard.py tests/test_structured_mode_compat.py tests/test_api_solve.py tests/test_tutoring.py` | **82 passed** |
| Lint | `uv run ruff check app tests scripts migrations` | all checks passed |
| Types | `uv run mypy app` | no issues in 84 source files |
| API contract | `tests/test_contract.py` (in the suite) | passes after `make openapi` |
| Web typecheck | `npm run typecheck` (`apps/web`) | passed |
| Web unit tests | `npm run test:unit` | 16 passed |
| Web build | `npm run build` | Compiles and renders all 9 routes. On some runs the command then exits 1, because Next's own security-advisory check aborts it after the build ("Your version of Next.js is affected by a known security vulnerability"). Re-running succeeds. Not caused by this change; dependencies were not changed. |
| Bundle secrets | `npm run check:bundle -- .next/static` | 22 client files, no server-only values |
| Vinext build | `npm run build:vinext` | built |
| E2E | `npx playwright test` (fixture LLM and OCR backend, `scripts/e2e_server.py`) | **13 passed**, including "solve → hints first → full verified solution" |

**The 9 required cases, all covered offline:**

| Required case | Test |
|---|---|
| 1. Invalid geometry proof with blocking findings | replay #7 (captured) |
| 2. Numerically verified answer with a blocking error | `test_a_verified_answer_with_a_blocking_error_is_withheld`: unresolved `proof`, message "Đáp số đã được công cụ kiểm tra, nhưng …", no hint call |
| 3. Valid partially verified solution | replays #2, #3, #6, #9 (captured) and `test_labels_alone_never_decide` |
| 4. Presentation-only warning | `test_a_presentation_note_does_not_block` |
| 5. Examiner unavailable | `test_an_unavailable_examiner_keeps_the_uncertainty_visible` (label stays VERIFIED, `examiner: "unavailable"`) and replay #11 |
| 6. Acceptable attempt, then a rejected revision | `test_an_earlier_acceptable_attempt_beats_a_rejected_revision` |
| 7. Editing that changes the version | `test_a_finding_on_kept_text_survives_the_edit` (carried; withheld although the re-read was clean); `test_a_finding_on_a_deleted_step_is_recorded_and_the_reread_decides`; `test_an_edit_the_examiner_did_not_reread_is_labelled_so` (`earlier_version`) |
| 8. Revisions or budget exhausted | `test_no_acceptable_attempt_ends_withheld[revisions]` and `[budget]` (the trace shows `skipped: question_budget`) |
| 9. Cache, hints, API and presentation | `test_a_withheld_result_is_not_a_lesson_anywhere` (the HTTP API end to end); `test_older_rows_are_read_through_the_same_policy_without_rewriting`; `test_an_accepted_older_row_is_still_shared` |

**The policy's own consistency tests:**
- The markers for older rows match what the code writes: the defect texts and the `mark_remaining_issues` note.
- The live and stored decisions agree.
- Only `exact` and `exhaustive` checks establish an answer.
- The Vietnamese messages fit the 500-character field.

## 6. Cache, hints, editing and presentation

- **Storage** (`solve_job.stored_solution`):
  - Every stored result now carries `result.acceptance`: the decision, the findings, the reviewed digest and the shown digest, the attempt's own label and curriculum status, and carried and deleted-step findings.
  - A withheld attempt is stored as the existing "not solved" form (`solved: false`, `unsolved_reason_vi` = the explanation, status UNSOLVED, curriculum NOT_CHECKED). Every existing reader therefore treats it as no lesson.
  - The real attempt is kept under `result.withheld_attempt` (solution, verdicts, evidence, curriculum findings) as diagnostic evidence.
- **Older rows:** `presented()` reads rows without an acceptance record by the marks the old code left:
  - the "Kiểm tra chéo còn phát hiện:" ("cross-check still found:") note that `mark_remaining_issues` appended for blocking findings;
  - the defect texts;
  - the INCORRECT status.

  Such a row is shown withheld, its hints are not served, it is not shared, and the tutor will not use it. The database row stays exactly as stored (asserted in a test).
- **Cache:** only `VERIFIED` and `PARTIALLY_VERIFIED`, not NON_COMPLIANT (unchanged), **and** trusted by the policy. A newer rejected older row no longer hides an older acceptable one, up to 20 candidates.
- **Hints:**
  - They are generated only for an accepted attempt, which also saves the call.
  - `solution_hints()` serves only accepted hints, so older withheld rows' hints are never opened.
  - The hint count used by the reveal gate follows the same rule.
- **Tutoring:** a session cannot start on a withheld row, and feedback is refused if the row is withheld. The tutor's reference is always an accepted solution.
- **Editing:** see §2 (versions). The edit itself is unchanged, including its revert rules.
- **Student presentation:** before the reveal, the hint panel shows the reason and no reveal button. After it, `SolutionView` shows the "Chưa giải được" ("not solved") badge and the reason. The status labels keep their meaning. "Kiểm chứng một phần" (partially verified) still says "Đáp số hoặc mệnh đề đã được kiểm tra, nhưng chưa phải mọi bước lập luận" ("the answer or statement was checked, but not every step of the reasoning").

## 7. OCR, offline

`tests/test_ocr_structured_mode.py` drives the real `LlmPageOcr`, gateway and SoCLaaS adapter over a mocked HTTP transport.
- **Setup:**
  - The catalogue is the one live on 2026-11-28, so `ocr` routes to `qwen3.8:27b` with `structured_output: "none"`.
  - The page is the **synthetic** exam page (`tests/fixtures/ocr/images/synthetic_page1.png`).
  - The replies are the recorded model outputs for it.
- **Findings:**
  - `response_format` is omitted, not sent as null.
  - `max_tokens` is 6,000.
  - The schema instruction is in the system prompt.
  - The image goes as a base64 `data:` URL.
  - The reply parses into the same `OcrPage` whether it is bare JSON, fenced in ```json, or surrounded by prose.
  - A non-JSON reply gets exactly one bounded repair, also without `response_format`. Two bad replies stop after 2 requests.
- **Not verified:** whether the model transcribes **real** photos and handwriting as well without server-side JSON mode. That needs a live, authorised run on `tests/fixtures/ocr/live/`.

## 8. Provider-failure accounting

The evaluation reported 4 provider failures, but its spending table listed 3 "provider failures". Both are correct; they count different things.

- **The 4 failures are failed provider calls.** The saved evidence and the ledger agree, read-only, by ledger call ID:

  | Run | Outcome | Elapsed (monotonic) | Ledger row | Charged |
  |---|---|---|---|---|
  | 1 (2b) | `provider_timeout` | 211 s (the machine slept) | `34138217…`: committed, full reservation | SGD 0.081544 |
  | 10 (dự bị 5a) | `provider_connection` ("HTTP error: ReadError") | 6.7 s | `133c0304…`: committed, full reservation | SGD 0.031775 |
  | 11 (KHTN III.1) | `provider_timeout` | 840 s | `20da400e…`: committed, full reservation | SGD 0.081044 |
  | 12 (5b) | `provider_timeout` | 840 s | `4a0cf451…`: committed, full reservation | SGD 0.084415 |

  None reported token usage. Together they cost SGD 0.278778.
- **The table's 3 are failed rounds,** where a round is one structured reply with its transport retries. In run 10, the connection failure was transport attempt 1 of a round whose retry succeeded. That round's outcome is `valid`, and its SGD 0.043771 includes the failed call's 0.031775.
- So the table's "provider failures: 3 rounds, SGD 0.247" is runs 1, 11 and 12 (0.081544 + 0.081044 + 0.084415 = 0.247003). Its "valid: SGD 0.631" includes the 0.031775.
- Nothing is missing or misclassified. No billing record was changed.

## 9. Zero live calls

- **Test guard:** `tests/conftest.py::_no_live_network` refuses every non-loopback `connect` and every DNS lookup in all tests, except those marked `live`, which are skipped by default.
  - `tests/test_network_guard.py` shows a direct socket, a DNS lookup and an httpx request to the SoCLaaS host are all refused, while loopback, used by the test database, still works.
  - The full suite passed under the guard.
- **Replays and synthetic tests** use `ReplayProvider`, `ScriptedProvider` or `httpx.MockTransport`. E2E uses `LLM_PROVIDER=fixture` with an empty `SOCLAAS_API_KEY`.
- **Ledger (read-only):** the real ledger's latest row is still 08:23:34Z, the last call of run 12 in the earlier evaluation. **0 rows** were created after this task started (08:48:45Z); 2,189 rows in total. Checked again at the end.
- **Only network use observed:** `next build` contacting the npm registry for its security-advisory check. That is a build-tool request, not a provider call.

## 10. Remaining limitations and the next task

- **The policy can only act on findings someone reports.**
  - A wrong answer that no tool refutes and the examiner does not flag is accepted with its honest label, usually UNVERIFIED.
  - #12 is withheld only by the coincidence of a reported gap; the examiner endorsed the wrong answer.
  - #6, #8 and #10 are accepted with the explanation flaws the manual review found, because the examiner reported none.
- **The examiner can be wrong both ways.** A false "gap" withholds a sound solution; nothing here measures how often. In the 12 captured runs, no correct returned outcome was withheld.
- **Multi-part solutions** are accepted or withheld as a whole. One flawed part withholds the others.
- **Older-row detection relies on marks.** It reads the note and defect texts the old code wrote. Older rows have no review digest, so their `examiner` is `unknown`.
- **Deleted steps:** a finding on a step the edit deleted is left to the examiner's re-read, which could miss a hole the deletion created. The finding stays in the record for review.
- **Benchmark scripts** still score the best attempt's maths. They now also record the decision, but their summaries do not yet report coverage separately.

**Single best next task:** give finite combinatorics answers a tool check that can refute them: an exhaustive search over a small finite domain. That covers #12 (the largest valid subset of {1, …, 15}, 2^15 subsets) and #8 (4×4 colourings, 2^16). The manifest's references for these two were confirmed exactly this way.
- Today these answers are UNVERIFIED, so a wrong one is caught only if the examiner happens to object.
- An exhaustive check turns "examiner endorsed 8" into INCORRECT, which this policy already withholds. It also raises correct answers to VERIFIED.
- It improves the correctness signal rather than abstention.
- It is offline-testable against #12's captured reply.
