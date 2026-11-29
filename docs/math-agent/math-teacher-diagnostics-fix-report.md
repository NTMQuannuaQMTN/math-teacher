# Math Teacher: diagnostic script repair and attempt-level evidence capture

Date: 2026-11-28. Repository `NTMQuannuaQMTN/math-teacher`, branch `sprint/model-research`. This task is
instrumentation only:
- no model, prompt, schema, setting or decision logic changed;
- zero live provider calls;
- nothing committed, pushed or deployed.

## 1. Summary of changes

- **New repo-owned diagnostic script** [`services/api/scripts/diagnose_solve.py`](services/api/scripts/diagnose_solve.py).
  The script used for the 2026-11-27 report lived in a temporary session folder, not in the repository, so this replaces it.
  - **Import-safe:** only definitions run at import. App modules are imported inside `diagnose()`, and the entry point sits
    behind `if __name__ == "__main__":`.
  - **Dry run by default:** without `--live` it prints the plan and exits, building nothing and calling nothing.
  - **No held-out items:** test-split items are refused.
- **New opt-in evidence recorder** [`services/api/app/diagnostics/evidence.py`](services/api/app/diagnostics/evidence.py).
  - Off by default: every hook is a no-op unless a diagnostic run activates a recorder.
  - A recorder that fails to write disables itself instead of raising.
  - Output is one local JSONL file per run (0600, in a 0700 directory) under `services/api/var/diagnostics/`, which is
    already gitignored (`var/`, [.gitignore:13](.gitignore#L13)).
- **Hooks at existing boundaries.** Every change is additive: a whitespace-insensitive diff of each file shows 0 removed lines.

  | File | Added lines | What the hook records |
  | --- | --- | --- |
  | `gateway.py` | 43 | Provider calls, transport retries, format/repair rounds |
  | `orchestrator.py` | 38 | Solve run and solver attempts; edit result |
  | `critic.py` | 13 | Examiner run, linked to the solution version it read |
  | `editor.py` | 14 | Edit input and output versions |

- **12 new offline tests** in [`tests/test_diagnostics_evidence.py`](services/api/tests/test_diagnostics_evidence.py).
  Full backend suite: **484 passed**, 1 deselected (the `live` marker).

## 2. Branch, commit and pre-existing working tree

- Branch `sprint/model-research`, HEAD `28c3748` ("update", 2026-11-18 00:29 +0800).
- **Before this task**, there were already 29 uncommitted entries (12 modified tracked files, plus untracked files), with
  `sha256(git diff HEAD)` prefix `1a547597b40e0404`. That work came from earlier sessions and was preserved.
  - Before editing, I copied `services/api/{app,scripts,tests}` and `.gitignore` to a snapshot.
  - Section 11's diff is taken against that snapshot, so it contains only this task's changes.
- Not touched: `.gitignore`, models, prompts, schemas, config, migrations, web app, infrastructure, ledger rows, stored
  solutions.
- Local services: the existing Postgres container (started 2026-11-27) and the existing `s3` container, which I started for
  the S3 test. Both run with their existing volumes and configuration.

## 3. Files changed by this task

| File | Status | Key lines |
| --- | --- | --- |
| `services/api/scripts/diagnose_solve.py` | new, 186 lines | stage lists l.47-50; `load_item` (test split refused) l.61; `secret_values` l.73; `diagnose` (all app imports inside) l.97; `main` (dry run without `--live`) l.172; guard l.185 |
| `services/api/app/diagnostics/evidence.py` | new, 332 lines | `Recorder` l.49; `recording` l.94; `_clean` (redaction, `<think>` removal, forbidden keys, bounds) l.111; `captured_text` l.143; `parse_errors` l.160; `digest` l.171; `span` l.238; `annotate` l.258; `emit` l.265; attempt sequence l.281-333 |
| `services/api/app/diagnostics/__init__.py` | new, 1 line | |
| `services/api/app/providers/gateway.py` | +43 lines (86 with re-indentation) | `_metered_call` annotations l.188, 199, 207; `provider_call` span l.233; transport retry/give-up events l.247-255; `structured_call` span l.291; `format_round` span l.307; round and call outcomes l.313-351 |
| `services/api/app/agents/orchestrator.py` | +38 | `run_solve` wrapper (solve_run span + attempt scope) l.430-446; `next_attempt` l.481; attempt annotations l.500, 506, 544, 550, 559, 589; `end_attempts` l.605; `edit_result` l.648 |
| `services/api/app/agents/critic.py` | +13 | `examiner` span around the unchanged body (now `_critique_solution`) l.84 |
| `services/api/app/agents/editor.py` | +14 | `edit` span around the unchanged body (now `_edit_solution`) l.272 |
| `services/api/tests/test_diagnostics_evidence.py` | new, 449 lines | see §7 |

## 4. The entry-point defect and the repair

**Defect.** The 2026-11-27 script ended with an unguarded `asyncio.run(main())`. The check sandbox runs each tool check in
a child process started by a forkserver ([sandbox.py:25-33](services/api/app/tools/sandbox.py#L25-L33)). CPython prepares
each child by re-importing the parent's main module as `__mp_main__` (`multiprocessing.spawn._fixup_main_from_path`, which
calls `runpy.run_path(main_path, run_name="__mp_main__")`). So every verification check started a fresh solve instead of
checking, which caused:
- the 10 s check timeouts;
- the extra ledger rows;
- a downstream path that differed from the app.

**Repair.**
- Module top level now holds only the docstring, imports of standard-library modules and `pydantic`, path constants, and
  function definitions.
- All `app` imports and all work happen inside `diagnose()`. The single entry point is
  `if __name__ == "__main__": sys.exit(main())`.
- `main()` makes no calls without `--live`.
- Resources are released in `finally: await c.aclose()`.
- The summary is written synchronously after the event loop ends.

**What the diagnostic path covers.** It makes the same call as the worker:
`build_orchestrator(c).run_solve(SolveInput(text, topics, None, job_id))`, see
[solve_job.py:52](services/api/app/workers/solve_job.py#L52).

| | Stages |
| --- | --- |
| Included | classify (only when the item has no topic), formalize, the solve/revise loop, verification in the real sandbox, curriculum, examiner, copy editor plus re-check, hints, budget ledger |
| Excluded | OCR, question review, API request/auth/rate limits, the solution cache, job queue/worker polling, `solutions`-row persistence, geometry figure building, web UI |

The solution cache is never consulted on this path. The app's own supported bypass is `force: true` on
`POST …/solve` ([service.py:70-74](services/api/app/solvers/service.py#L70-L74)).

**Surviving processes.**
- I found no diagnostic, evaluation or forkserver processes from the 2026-11-27 runs.
- During this task, one pytest process from my own earlier focused test run was still alive 17 minutes after reporting
  "12 passed". I stopped it (see §10).
- Old ledger entries were not touched: 2026-11-27 still shows 33 committed rows, the 3 orphan reservations
  (SGD 0.090210) and 39 solutions.

## 5. Evidence format and capture boundaries

Location: `services/api/var/diagnostics/<run_id>/evidence.jsonl` and `summary.json`. Both files are 0600 in a 0700
directory, gitignored and local only. Nothing goes to application logs except a single warning without content if capture
fails.

**Records.** Every record carries `run_id`, `id`, `parent_id`, `kind`, `event` and `at` (UTC ms). `event` is one of:
- `start`: the span opens;
- `end`: the span closes, with `elapsed_ms`, `outcome`, every field annotated while it was open, and `exception` if it
  raised;
- `point`: a single event.

**Span hierarchy.**

```text
diagnostic_run                 script: item, split, job_id, git, models, non-secret settings, stages, budget before/after
└─ question                    item id, topic, problem text, reference answer and its status
   └─ solve_run                orchestrator settings, final state/status, reported cost, final solution + digest,
      │                        formalization, trace, hints
      ├─ solve_attempt         index, stage (solve|revise), tier, thinking, max_retries; outcome (solution|no_solution|
      │  │                     stopped_budget), error_code, provider_truncated, charged_sgd, parsed solution + digest,
      │  │                     verification {status, verdicts, evidence}, curriculum {status, findings, policy_version},
      │  │                     examiner_available, defects, became_best, hard, escalate_next, revision_feedback
      │  ├─ structured_call    purpose, schema, model, thinking_requested, max_tokens, timeout, temperature,
      │  │  │                  structured_mode, max_retries, max_repair_attempts, budget_state, prompt_messages (count
      │  │  │                  only); outcome (valid|truncated|invalid_after_repairs|provider_failed), rounds, charged_sgd
      │  │  └─ format_round    round (0 = first reply, ≥1 = JSON repair), is_repair, thinking, max_tokens, timeout;
      │  │     │               outcome (valid|schema_invalid|truncated|provider_failed), transport_attempts,
      │  │     │               finish_reason, provider_truncated, tokens, returned_content, parse_errors, charged_sgd
      │  │     ├─ provider_call  transport_attempt, model; ledger_call_id (= llm_calls.id), reserved_sgd, ledger_job_id,
      │  │     │                 outcome (ok|provider_<kind>|aborted), http_status, request_sent, ledger_charged_sgd or
      │  │     │                 ledger_released, latency_ms, finish_reason, usage_reported, tokens, returned_model
      │  │     └─ point: transport_retry {after_attempt, reason quick_retry|retry, error_kind, pause_seconds} |
      │  │               transport_give_up {after_attempt, error_kind, retryable}
      │  └─ examiner           reviewed_solution_digest, outcome (available|unavailable), findings (complete critique),
      │     │                  cost_sgd_reported
      │     └─ structured_call … (each examiner try)
      ├─ edit                  input_solution_digest; outcome, output_solution_digest, parts_edited, steps_removed, step_map
      ├─ examiner              (post-edit re-check: reviewed_solution_digest = the edited version)
      └─ point: edit_result    input/output digests, kept, recheck, counts
point: ledger_rows             every llm_calls row of the run's job_id, labelled "app ledger; failed calls are charged
                               their reservation"
```

**Linking rules.**
- An examiner or edit record names the exact solution version it saw by `digest`: the first 16 hex characters of the
  SHA-256 of the solution JSON.
- A solver attempt's `solution_digest` is its parsed solution.
- `provider_call.ledger_call_id` equals `llm_calls.id`, so evidence joins the ledger exactly.

**Returned content** is stored as:

```text
returned_content {available, text, chars_total, capture_truncated, think_blocks_removed}
```

- It is bounded by `--max-text-chars` (default 20,000).
- `capture_truncated` is *our* cut. It is separate from `provider_truncated` / `finish_reason == "length"`, which is the
  provider's.
- Rejected and truncated replies are captured before parsing.
- `parse_errors` gives exact Pydantic errors with field paths (`type`, `path`, `message`), or the JSON decoder's message,
  position, line and column.

**Never captured:**
- prompts (only their message count);
- hidden reasoning: the SoCLaaS adapter keeps only `delta.content`
  ([soclaas.py:139](services/api/app/providers/soclaas.py#L139)), and inline `<think>…</think>` blocks are removed from
  every captured string;
- credentials, headers and environment contents. Every configured `SecretStr` value is redacted to `[REDACTED]` wherever it
  appears, and keys named `authorization`, `api_key`, `headers`, `reasoning_content` and similar are dropped from captured
  objects.

**Marked unavailable or absent:**
- `returned_content.available = false` when there is no content;
- provider failures carry no content, only `outcome = provider_<kind>`;
- `usage_reported = false` when the provider gave no usage;
- open reservations show `charged_sgd = null` in `ledger_rows`.

**Not captured at all:** time-to-first-token and per-chunk stream timing. They are not exposed at the gateway boundary,
and adding them would need provider changes.

**Retention.** There is no automatic deletion; runs stay until removed by hand. The access protection is local-only storage,
file modes and the gitignore.

## 6. Synthetic evidence example

This excerpt was produced offline by `test_attempts_repairs_retries_and_examiners_are_linked_correctly`: scripted provider,
test catalogue prices, no network. In attempt 1:
1. The first transport attempt got a 502.
2. The retry returned `{"solved": true}`, which failed the schema.
3. The JSON repair round returned a valid solution.
4. The examiner then judged that exact version and reported an error, which became the next attempt's feedback.

```json
{
 "solve_attempt": {"id": "solve_attempt-a9159f1544", "parent_id": "solve_run-a5a65dc4e4", "index": 1, "stage": "solve",
   "thinking": false, "outcome": "solution", "solution_digest": "6e71bb94cf7972fe", "escalate_next": true,
   "verification.status": "VERIFIED", "revision_feedback": ["Giám khảo: Sai (bước 1): Bước 1 sai dấu."]},
 "structured_call": {"id": "structured_call-ca4cbd1348", "parent_id": "solve_attempt-a9159f1544", "purpose": "solve",
   "schema": "solution", "model": "reason-test", "thinking_requested": false, "max_tokens": 8000, "max_retries": 1,
   "max_repair_attempts": 1, "outcome": "valid", "rounds": 2, "charged_sgd": "0.041026"},
 "format_rounds": [
  {"id": "format_round-4f3a41c4a2", "parent_id": "structured_call-ca4cbd1348", "round": 0, "is_repair": false,
   "outcome": "schema_invalid", "transport_attempts": 2, "finish_reason": "stop", "provider_truncated": false,
   "returned_content": {"available": true, "text": "{\"solved\": true}", "chars_total": 16, "capture_truncated": false,
                        "think_blocks_removed": 0},
   "parse_errors": [{"type": "missing", "path": "unsolved_reason_vi", "message": "Field required"},
                    {"type": "missing", "path": "approach_vi", "message": "Field required"},
                    {"type": "missing", "path": "techniques", "message": "Field required"},
                    {"type": "missing", "path": "parts", "message": "Field required"}],
   "charged_sgd": "0.040626"},
  {"id": "format_round-a0be64dbe7", "parent_id": "structured_call-ca4cbd1348", "round": 1, "is_repair": true,
   "outcome": "valid", "transport_attempts": 1, "finish_reason": "stop", "provider_truncated": false,
   "returned_content": {"available": true, "text": "{\"solved\": true, … \"steps\": [\"Bước 1.\"]}]}", "chars_total": 352,
                        "capture_truncated": false, "think_blocks_removed": 0},
   "charged_sgd": "0.000400"}],
 "provider_calls_round0": [
  {"id": "provider_call-151de3c37a", "parent_id": "format_round-4f3a41c4a2", "transport_attempt": 1,
   "outcome": "provider_server_error", "http_status": 502, "provider_message": "502 from upstream",
   "ledger_call_id": "89c19fc6-07a0-4073-9db7-3a81551d3a77", "reserved_sgd": "0.040226", "ledger_charged_sgd": "0.040226"},
  {"id": "provider_call-17f5ce38cf", "parent_id": "format_round-4f3a41c4a2", "transport_attempt": 2, "outcome": "ok",
   "ledger_call_id": "408c5c34-528d-4a03-974b-0a282fbbce0e", "reserved_sgd": "0.040226", "ledger_charged_sgd": "0.000400",
   "prompt_tokens": 200, "completion_tokens": 50, "finish_reason": "stop"}],
 "transport_retry": [{"id": "transport_retry-5986dff0b2", "parent_id": "format_round-4f3a41c4a2", "after_attempt": 1,
   "reason": "retry", "error_kind": "server_error", "pause_seconds": 2.0}],
 "examiner": {"id": "examiner-bd6cacf03f", "parent_id": "solve_attempt-a9159f1544",
   "reviewed_solution_digest": "6e71bb94cf7972fe", "outcome": "available",
   "findings": {"verdict": "has_issues", "issues": [{"part": "", "step": 1, "severity": "error",
                "explanation_vi": "Bước 1 sai dấu."}], "confidence": 0.8}}
}
```

In the same run, attempt 2 (thinking on) has its own examiner span with `outcome: "unavailable"`. Under it sit two
`structured_call` children, each `invalid_after_repairs`, and its `reviewed_solution_digest` is attempt 2's digest.

## 7. Offline checks run and their results

Every pytest run used environment overrides that send SoCLaaS and any HTTP(S) proxy to a dead local port:
`SOCLAAS_BASE_URL=http://127.0.0.1:9/v1`, `SOCLAAS_API_KEY=offline-test-key`, `HTTP(S)_PROXY=http://127.0.0.1:9`,
`NO_PROXY=127.0.0.1,localhost`. Ledger and budget code runs against a throwaway test database.

| Check | Result |
| --- | --- |
| `uv run ruff check app scripts tests` | All checks passed |
| `uv run mypy app scripts/diagnose_solve.py` (the project's `make` checks `mypy app`) | Success, 83 files. Adding the test file makes mypy report only that it cannot resolve `diagnose_solve` (put on `sys.path` at runtime); the project does not type-check tests. |
| `pytest tests/test_diagnostics_evidence.py` | **12 passed** (≈16 s) on every run (at least 6 runs) |
| Full backend suite `pytest -q` | **484 passed, 1 deselected** (`live`) in 125 s. Before this task: 471 passed, plus 1 skipped because S3 was down; that S3 test passes once the `s3` container is up. |
| `scripts/diagnose_solve.py --item hcm-2025-thuong/2b` (no `--live`) | Prints the dry-run plan; exit 0 |
| `… --item thainguyen-2022-chuyen/2` | Refused: "is in the held-out test split" |

The new tests (each also asserts the socket guard saw zero non-loopback connections, where relevant):

| Test | What it demonstrates |
| --- | --- |
| `test_the_script_does_no_work_at_import_time` | AST: top level is only docstring, imports, constants, definitions and one `__main__` guard; no `app` import at module level |
| `test_re_importing_the_script_as_mp_main_starts_nothing` | `runpy.run_path(…, run_name="__mp_main__")` with `asyncio.run`, `build_container` and `build_orchestrator` booby-trapped → nothing called. **Negative control:** the same file with the guard removed calls `asyncio.run` |
| `test_the_real_check_sandbox_re_import_starts_nothing` | Runs one real sandbox check from a process whose main module is the script, so the real forkserver child re-imports it. The check succeeds and the script's `main()` does not run. **Negative control:** the unguarded copy's `main()` runs inside the check child and prints its dry-run text; `--live` is absent, so even the control could not spend |
| `test_without_live_the_script_builds_nothing` | `main()` without `--live` never builds a container; the test split is refused |
| `test_valid_invalid_truncated_and_failed_replies_are_distinguishable` | Four outcomes at the gateway: `valid`; `schema_invalid` → repair `valid` (with path `answer`, type `int_parsing`); `truncated` (`finish_reason: length`, `json_decode`); `provider_failed` (two `provider_server_error` calls, one `quick_retry`, one `transport_give_up`, each with ledger id and charge) |
| `test_capture_truncation_is_marked_separately_from_provider_truncation` | A long *valid* reply: `capture_truncated: true`, `provider_truncated: false` |
| `test_attempts_repairs_retries_and_examiners_are_linked_correctly` | 2 attempts (plain, then thinking); attempt 1 = 1 structured call → round 0 (`schema_invalid`, transport attempts error + ok) → round 1 repair (`valid`); examiner 1 under attempt 1 with its digest and the full error finding; examiner 2 under attempt 2, `unavailable`, with two failed structured calls; edit linked to attempt 2's digest |
| `test_capture_on_or_off_gives_the_same_decisions_and_outcome` | The same scripted scenario with and without capture gives identical state, attempts, cost, trace (minus timings), status, solution, critique, curriculum, defects, hints and formalization. Every provider request is identical: schema, thinking, max_tokens, timeout, temperature, full messages |
| `test_an_evidence_writing_failure_does_not_change_the_solve` | Evidence path under a regular file: the recorder fails at the first write, writes nothing, and the solve's outcome is identical to the uncaptured run |
| `test_hooks_are_inert_without_a_recorder_and_never_raise` | With no recorder, lazy fields are never evaluated. With a recorder, a failing field disables capture instead of raising |
| `test_artifacts_exclude_secrets_hidden_reasoning_and_prompts` | A registered secret in a model reply appears only as `[REDACTED]`; a `<think>` block is removed (`think_blocks_removed: 1`); no `reasoning_content`/`authorization`/`api_key`/`headers` keys; no prompt text; file 0600, directory 0700 |
| `test_the_script_records_a_full_run_offline` | `diagnose()` end to end with the test container (scripted provider, real check sandbox): diagnostic_run > question > solve_run; ledger rows equal the provider requests; every `provider_call.ledger_call_id` matches a ledger row; summary written 0600 |

## 8. Evidence that solver behaviour was preserved

1. **The edits are additive.**
   - A whitespace-insensitive diff of `gateway.py`, `orchestrator.py`, `critic.py` and `editor.py` against the pre-task
     snapshot shows **0 removed lines** (43, 38, 13 and 14 added).
   - The gateway's other changed lines are re-indentation from wrapping the existing repair loop in two `with` blocks; the
     statements and their order are unchanged.
   - `critique_solution` and `edit_solution` keep their names and signatures; their unchanged bodies moved into private
     helpers.
2. **The hooks cannot influence decisions.**
   - They return nothing that any caller reads: `span` yields an object used only for `set`.
   - Lazy fields are evaluated only while recording.
   - All capture exceptions are swallowed into `recorder.fail`.
   - The only shared state is three `ContextVar`s owned by the evidence module.
3. **Tests.**
   - The capture-on/off equivalence test compares every returned field and every provider request.
   - The write-failure test shows the same with a broken writer.
   - All 471 pre-existing tests pass unchanged (484 total).
4. **No settings changed.** No change to models, prompts, schemas, routing, output limits, retry counts, revision logic,
   verification, examiner or editor decisions, hints, budget arithmetic, the ledger schema, web code or deployment files.

## 9. Zero live provider calls

- **No live run.** No diagnostic or evaluation command was run with `--live`, and no evaluation script was run at all.
- **Pytest runs used the scripted provider.** The `container` fixture injects `ScriptedProvider`, with live tests
  deselected by `-m 'not live'`.
- **Socket guard.** The new tests install an autouse guard that refuses and records every connection that isn't to
  loopback (`_no_network`). The relevant tests assert the list is empty.
- **Dead-port redirect.** Every pytest command also ran with SoCLaaS and HTTP(S) proxies pointed at `127.0.0.1:9`, so a
  stray call would fail locally.
- **The sandbox subprocess test** gets the same dead-port environment and no `--live`.
- **The ledger agrees.** The local dev ledger has no rows dated 2026-11-28. The 2026-11-27 figures are unchanged: 33
  committed, 3 reserved, SGD 0.640175 spent, SGD 0.090210 reserved.

## 10. Limitations, unresolved findings and next step

- **Not live-verified, by instruction.** Behaviour against SoCLaaS streaming (real `finish_reason` values, chunked replies)
  is covered only by the existing adapter tests.
- **Slow test-process exits (unresolved, likely environmental).**
  - Several runs of the new test file took far longer to *exit* than pytest reported. Worst cases: 478 s against 16 s, and
    one pytest process from my first focused run still alive 17 minutes later, which I stopped. CPU time stayed about 3 s,
    so the process was idle.
  - During the same period a plain `sleep 10` in the shell ran for over 30 s, which points to the machine suspending.
  - Three later runs with a stack-dump watchdog armed after pytest returned exited in about 2 s with no dump. Pre-existing
    test files exited promptly in paired runs.
  - I could not catch a stack trace during a slow exit, so a cause inside the new tests is not ruled out.
- **Behavioural findings, documented and not implemented:**
  1. **The check sandbox re-imports the caller's main module in every check child.** Any future script that calls
     `run_check` without a `__main__` guard will repeat the 2026-11-27 defect. A robust fix would start children from a
     fixed entry module, independent of `__main__`. That changes the sandbox, so it's left for a separate decision.
  2. **These still stand from the 2026-11-27 report:**
     - an unavailable examiner's cost is dropped from `SolveOutcome.cost_sgd` ([critic.py](services/api/app/agents/critic.py),
       body now in `_critique_solution`);
     - the per-question cap is checked only before solve calls;
     - failed provider calls are charged their full reservation.

     The evidence now records each of these exactly: `ledger_charged_sgd` per call, against `cost_sgd_reported`.
- **Retention:** evidence directories are not deleted automatically.
- **Next recommended diagnostic step.**
  - With approval for a small paid run, run `uv run python scripts/diagnose_solve.py --item hanoi-2025-chuyen/III.1b --live`
    once, about SGD 0.3–0.4 by the 2026-11-27 ledger.
  - Then read the `format_round` records for the long solver calls:
    - their `returned_content` and `parse_errors` show why the 3,600–18,000-token replies were rejected;
    - for answer-before-reasoning (H1), the recorded content is the raw reply *before* parsing, so the key order the model
      actually wrote is visible.
  - That run settles H1 and H2 from the earlier report before any solver change is chosen.

## 11. Focused diff (this task only)

Generated with `diff -u` against the pre-task snapshot of `services/api/{app,scripts,tests}`. It contains no lines from the
pre-existing uncommitted work: those were already in the snapshot. New files are shown in full.

```diff
--- a/services/api/app/providers/gateway.py (pre-task snapshot)
+++ b/services/api/app/providers/gateway.py
@@ -20,6 +20,7 @@
 
 from ..billing.budget import BudgetService, BudgetState
 from ..config import Settings
+from ..diagnostics import evidence
 from ..errors import AppError
 from ..logging_setup import request_id_var
 from .base import ChatMessage, ChatProvider, ChatRequest, ChatResult, ImagePart, ProviderError, TextPart
@@ -184,6 +185,8 @@
         reservation = await self.budget.reserve(
             amount_sgd=reserved_amount, purpose=ctx.purpose, provider=self.provider.name, model=spec.id,
             tier=tier, user_id=ctx.user_id, job_id=ctx.job_id, request_id=request_id_var.get())
+        evidence.annotate(ledger_call_id=reservation.id, reserved_sgd=reserved_amount, ledger_job_id=ctx.job_id,
+                          request_max_tokens=request.max_tokens, request_thinking=request.thinking)
         try:
             result = await self.provider.chat(request)
         except ProviderError as exc:
@@ -193,11 +196,15 @@
                                                            outcome=f"provider_{exc.kind}")
             else:
                 await self.budget.release(reservation, outcome=f"provider_{exc.kind}")
+            evidence.annotate(outcome=f"provider_{exc.kind}", http_status=exc.status, request_sent=exc.request_sent,
+                              ledger_charged_sgd=exc.charged_sgd if exc.request_sent else None,
+                              ledger_released=not exc.request_sent, provider_message=str(exc)[:300])
             raise
         except BaseException:
             # Cancellation/unknown failure: the provider may have processed the call. Charge it.
             await asyncio.shield(self.budget.settle(reservation, actual_sgd=None, prompt_tokens=None,
                                                     completion_tokens=None, latency_ms=None, outcome="aborted"))
+            evidence.annotate(outcome="aborted")
             raise
         actual = (cost_sgd(spec, result.usage.prompt_tokens, result.usage.completion_tokens,
                            self.settings.fx_usd_to_sgd) if result.usage else None)
@@ -206,6 +213,11 @@
             prompt_tokens=result.usage.prompt_tokens if result.usage else None,
             completion_tokens=result.usage.completion_tokens if result.usage else None,
             latency_ms=result.latency_ms, outcome="ok")
+        evidence.annotate(outcome="ok", ledger_charged_sgd=charged, latency_ms=result.latency_ms,
+                          finish_reason=result.finish_reason, usage_reported=result.usage is not None,
+                          prompt_tokens=result.usage.prompt_tokens if result.usage else None,
+                          completion_tokens=result.usage.completion_tokens if result.usage else None,
+                          returned_model=result.model)
         return result, charged
 
     async def _call_with_retries(self, spec: ModelSpec, tier: Tier, request: ChatRequest, ctx: CallContext,
@@ -218,7 +230,8 @@
             attempts += 1
             started = time.monotonic()
             try:
-                result, charged = await self._metered_call(spec, tier, request, ctx)
+                with evidence.span("provider_call", transport_attempt=attempts, model=spec.id, tier=tier):
+                    result, charged = await self._metered_call(spec, tier, request, ctx)
                 return result, total + charged, attempts
             except ProviderError as exc:
                 total += exc.charged_sgd
@@ -231,10 +244,16 @@
                 quick = exc.kind in QUICK_RETRY_KINDS and time.monotonic() - started < QUICK_FAILURE_SECONDS
                 if exc.retryable and attempts > retries and quick and not quick_retry_used:
                     quick_retry_used = True
+                    evidence.emit("transport_retry", after_attempt=attempts, reason="quick_retry",
+                                  error_kind=exc.kind, pause_seconds=QUICK_RETRY_PAUSE_SECONDS)
                     await asyncio.sleep(QUICK_RETRY_PAUSE_SECONDS)
                     continue
                 if not exc.retryable or attempts > retries + int(quick_retry_used):
+                    evidence.emit("transport_give_up", after_attempt=attempts, error_kind=exc.kind,
+                                  retryable=exc.retryable)
                     raise ModelCallFailed(retryable=exc.retryable, kind=exc.kind, cost_sgd=total) from exc
+                evidence.emit("transport_retry", after_attempt=attempts, reason="retry", error_kind=exc.kind,
+                              pause_seconds=min(2.0 * attempts, 8.0))
                 await asyncio.sleep(min(2.0 * attempts, 8.0))
 
     async def structured[T: BaseModel](self, *, tier: Tier, ctx: CallContext, messages: list[ChatMessage],
@@ -268,45 +287,69 @@
         calls = 0
         prompt_tokens = completion_tokens = 0
         last_error = ""
-        for repair in range(self.max_repair_attempts + 1):
-            # A JSON repair needs no reasoning: it runs with thinking off, the normal budget and timeout.
-            think_now = bool(thinking) and repair == 0
-            request = ChatRequest(model=spec.id, messages=conversation,
-                                  max_tokens=max_tokens if think_now or not thinking
-                                  else min(spec.max_output_tokens, max_tokens),
-                                  temperature=temperature, response_schema=schema, schema_name=schema_name,
-                                  structured_mode=spec.structured_output,
-                                  thinking=(think_now if thinking else thinking) if controllable else None,
-                                  timeout_seconds=timeout if think_now or not thinking else timeout_seconds)
-            try:
-                result, cost, attempts = await self._call_with_retries(spec, tier, request, ctx, max_retries)
-            except ModelCallFailed as exc:
-                exc.cost_sgd += total_cost
-                raise
-            total_cost += cost
-            calls += attempts
-            if result.usage is not None:
-                prompt_tokens += result.usage.prompt_tokens
-                completion_tokens += result.usage.completion_tokens
-            try:
-                value = output.model_validate(extract_json(result.content))
-                return StructuredResult(value=value, model=spec.id, cost_sgd=total_cost, calls=calls,
-                                        prompt_tokens=prompt_tokens, completion_tokens=completion_tokens)
-            except (json.JSONDecodeError, ValidationError) as exc:
-                last_error = str(exc)[:1500]
-                truncated = result.finish_reason == "length"
-                logger.warning("invalid_structured_output", extra={"model": spec.id, "schema": schema_name,
-                                                                   "truncated": truncated})
-                if truncated:
-                    failure = InvalidModelOutput(details={"schema": schema_name, "truncated": True})
-                    failure.cost_sgd, failure.truncated = total_cost, True
-                    raise failure from exc  # a repair would hit the same output limit
-                conversation = [*messages,
-                                ChatMessage(role="assistant", content=result.content[:6000]),
-                                ChatMessage(role="user", content=(
-                                    "Your previous reply did not match the required JSON schema. "
-                                    f"Validation errors:\n{last_error}\n"
-                                    "Reply again with only a single JSON object that matches the schema."))]
-        failure = InvalidModelOutput(details={"schema": schema_name, "errors": last_error[:500]})
-        failure.cost_sgd = total_cost
-        raise failure
+        # Diagnostic evidence (app/diagnostics/evidence.py): no-ops unless a diagnostic run is recording.
+        with evidence.span("structured_call", purpose=ctx.purpose, schema=schema_name, tier=tier, model=spec.id,
+                           thinking_requested=thinking, max_tokens=max_tokens, timeout_seconds=timeout,
+                           temperature=temperature, structured_mode=spec.structured_output,
+                           max_retries=self.settings.soclaas_max_retries if max_retries is None else max_retries,
+                           max_repair_attempts=self.max_repair_attempts, budget_state=status.state.value,
+                           prompt_messages=len(messages)) as call_span:
+            for repair in range(self.max_repair_attempts + 1):
+                # A JSON repair needs no reasoning: it runs with thinking off, the normal budget and timeout.
+                think_now = bool(thinking) and repair == 0
+                request = ChatRequest(model=spec.id, messages=conversation,
+                                      max_tokens=max_tokens if think_now or not thinking
+                                      else min(spec.max_output_tokens, max_tokens),
+                                      temperature=temperature, response_schema=schema, schema_name=schema_name,
+                                      structured_mode=spec.structured_output,
+                                      thinking=(think_now if thinking else thinking) if controllable else None,
+                                      timeout_seconds=timeout if think_now or not thinking else timeout_seconds)
+                with evidence.span("format_round", round=repair, is_repair=repair > 0, thinking=request.thinking,
+                                   max_tokens=request.max_tokens, timeout_seconds=request.timeout_seconds
+                                   ) as round_span:
+                    try:
+                        result, cost, attempts = await self._call_with_retries(spec, tier, request, ctx, max_retries)
+                    except ModelCallFailed as exc:
+                        round_span.set(outcome="provider_failed", error_kind=exc.kind, charged_sgd=exc.cost_sgd)
+                        call_span.set(outcome="provider_failed", rounds=repair + 1)
+                        exc.cost_sgd += total_cost
+                        raise
+                    total_cost += cost
+                    calls += attempts
+                    if result.usage is not None:
+                        prompt_tokens += result.usage.prompt_tokens
+                        completion_tokens += result.usage.completion_tokens
+                    round_span.set(transport_attempts=attempts, charged_sgd=cost, finish_reason=result.finish_reason,
+                                   provider_truncated=result.finish_reason == "length",
+                                   prompt_tokens=result.usage.prompt_tokens if result.usage else None,
+                                   completion_tokens=result.usage.completion_tokens if result.usage else None,
+                                   returned_content=evidence.captured_text(result.content))
+                    try:
+                        value = output.model_validate(extract_json(result.content))
+                        round_span.set(outcome="valid")
+                        call_span.set(outcome="valid", rounds=repair + 1, charged_sgd=total_cost)
+                        return StructuredResult(value=value, model=spec.id, cost_sgd=total_cost, calls=calls,
+                                                prompt_tokens=prompt_tokens, completion_tokens=completion_tokens)
+                    except (json.JSONDecodeError, ValidationError) as exc:
+                        last_error = str(exc)[:1500]
+                        truncated = result.finish_reason == "length"
+                        round_span.set(outcome="truncated" if truncated else "schema_invalid",
+                                       parse_errors=lambda error=exc: evidence.parse_errors(error))
+                        logger.warning("invalid_structured_output", extra={"model": spec.id, "schema": schema_name,
+                                                                           "truncated": truncated})
+                        if truncated:
+                            call_span.set(outcome="truncated", rounds=repair + 1, charged_sgd=total_cost)
+                            failure = InvalidModelOutput(details={"schema": schema_name, "truncated": True})
+                            failure.cost_sgd, failure.truncated = total_cost, True
+                            raise failure from exc  # a repair would hit the same output limit
+                        conversation = [*messages,
+                                        ChatMessage(role="assistant", content=result.content[:6000]),
+                                        ChatMessage(role="user", content=(
+                                            "Your previous reply did not match the required JSON schema. "
+                                            f"Validation errors:\n{last_error}\n"
+                                            "Reply again with only a single JSON object that matches the schema."))]
+            call_span.set(outcome="invalid_after_repairs", rounds=self.max_repair_attempts + 1,
+                          charged_sgd=total_cost)
+            failure = InvalidModelOutput(details={"schema": schema_name, "errors": last_error[:500]})
+            failure.cost_sgd = total_cost
+            raise failure
--- a/services/api/app/agents/orchestrator.py (pre-task snapshot)
+++ b/services/api/app/agents/orchestrator.py
@@ -26,6 +26,7 @@
 
 from ..billing.budget import BudgetRestricted, UserBudgetExceeded
 from ..curriculum.policy import CurriculumReport, Policy, check_curriculum, load_policy
+from ..diagnostics import evidence as diag
 from ..errors import BudgetExceeded
 from ..providers.base import ChatMessage
 from ..providers.catalog import ModelNotConfigured, Tier, cost_sgd
@@ -427,6 +428,24 @@
         return outcome, batch
 
     async def run_solve(self, data: SolveInput) -> SolveOutcome:
+        # Diagnostic evidence (app/diagnostics/evidence.py, as diag): no-ops unless a diagnostic run is recording.
+        with diag.span("solve_run", job_id=data.job_id, topics_given=data.topics, settings={
+                "max_revisions": self.max_revisions, "question_budget_sgd": self.question_budget,
+                "escalate_thinking": self.escalate_thinking, "time_budget_seconds": self.time_budget,
+                "geometry_thinking_first": self.geometry_thinking_first, "critic": self.critic,
+                "editor": self.editor, "call_timeout_seconds": self.call_timeout,
+                "solve_max_tokens": self.solve_max_tokens, "formalize_max_tokens": self.formalize_max_tokens,
+                "policy_version": self.policy.version}) as run_span, diag.attempts():
+            outcome = await self._run_solve(data)
+            run_span.set(state=outcome.state.value, error_code=outcome.error_code, topics=outcome.topics,
+                         attempts=outcome.attempts, cost_sgd_reported=outcome.cost_sgd,
+                         status=outcome.best.status if outcome.best else None,
+                         final_solution_digest=lambda: diag.digest(outcome.best.solution if outcome.best else None),
+                         final_solution=lambda: outcome.best.solution if outcome.best else None,
+                         formalization=outcome.formalization, trace=outcome.trace, hints=outcome.hints)
+            return outcome
+
+    async def _run_solve(self, data: SolveInput) -> SolveOutcome:
         outcome = SolveOutcome(state=SolveState.CLASSIFY, topics=[t for t in data.topics if t in TOPICS],
                                policy_version=self.policy.version)
         ctx = CallContext(purpose="solve", user_id=data.user_id, job_id=data.job_id)
@@ -459,6 +478,7 @@
             started = time.monotonic()
             # A failed thinking call is not repeated (it can take minutes), nor is a revision: one solution exists.
             retries = 0 if thinking or outcome.best is not None else None
+            diag.next_attempt(index=calls, stage=outcome.state.value, tier=tier, thinking=thinking, max_retries=retries)
             try:
                 try:
                     solved = await self.gateway.structured(tier=tier, ctx=ctx, output=ModelSolution,
@@ -477,11 +497,14 @@
                 if outcome.best is None:
                     raise
                 self._log(outcome, outcome.state, started, stopped="budget")
+                diag.annotate_attempt(outcome="stopped_budget")
                 break
             except (InvalidModelOutput, ModelCallFailed) as exc:
                 outcome.cost_sgd += exc.cost_sgd
                 self._log(outcome, outcome.state, started, error=exc.code, thinking=thinking,
                           cost_sgd=str(exc.cost_sgd))
+                diag.annotate_attempt(outcome="no_solution", error_code=exc.code, charged_sgd=exc.cost_sgd,
+                                      provider_truncated=getattr(exc, "truncated", False))
                 thinking_used = thinking_used or bool(thinking)  # a failed reasoning call is not tried again
                 if self._can_escalate(thinking_used, calls, outcome, time.monotonic() - run_started):
                     thinking, thinking_used = True, True
@@ -518,10 +541,13 @@
             outcome.cost_sgd += solved.cost_sgd
             self._log(outcome, outcome.state, started, model=solved.model, thinking=thinking,
                       cost_sgd=str(solved.cost_sgd))
+            diag.annotate_attempt(outcome="solution", model=solved.model, charged_sgd=solved.cost_sgd,
+                                  solution_digest=lambda value=solved.value: diag.digest(value), solution=solved.value)
 
             started = time.monotonic()
             verdicts, evidence, status = await verify_solution(outcome.formalization, solved.value, self.run)
             self._log(outcome, SolveState.VERIFY, started, status=status)
+            diag.annotate_attempt(verification={"status": status, "verdicts": verdicts, "evidence": evidence})
 
             started = time.monotonic()
             curriculum = None
@@ -530,6 +556,8 @@
                                               self.policy)
             self._log(outcome, SolveState.CURRICULUM, started,
                       status=curriculum.status if curriculum else "NOT_CHECKED")
+            diag.annotate_attempt(curriculum=lambda report=curriculum: None if report is None else {
+                "status": report.status, "findings": report.findings, "policy_version": report.policy_version})
 
             critique: Critique | None = None
             if self.critic and solved.value.solved and status != "INCORRECT":
@@ -558,6 +586,9 @@
             escalate = hard and self._can_escalate(thinking_used, calls, outcome, time.monotonic() - run_started)
             if not solved.value.solved and escalate:
                 feedback = ["Lời giải trước chưa giải được bài. Hãy suy nghĩ kỹ và giải lại từ đầu."]
+            diag.annotate_attempt(examiner_available=critique is not None, defects=attempt.defects,
+                                  became_best=outcome.best is attempt, hard=hard, escalate_next=escalate,
+                                  revision_feedback=feedback)
             if not feedback or calls > self.max_revisions:
                 break
             if outcome.cost_sgd + self._next_cost(escalate, solved.cost_sgd) > self.question_budget:
@@ -571,10 +602,13 @@
             messages = [messages[0], ChatMessage(role="user", content=prompts.revise_user(
                 data.problem_text, solved.value.model_dump_json(), feedback))]
 
+        diag.end_attempts()
+
         # EDIT: a copy editor removes leftovers of scratch work (thinking aloud, abandoned attempts, broken fragments)
         # from the final text; it cannot change mathematics (enforced in app/agents/editor.py).
         if self.editor and outcome.best is not None and outcome.best.solution.solved:
             started = time.monotonic()
+            edit_input = outcome.best.solution
             edited, cost = await edit_solution(self.gateway, CallContext("edit", data.user_id, data.job_id),
                                                data.problem_text, outcome.best.solution,
                                                timeout_seconds=self.call_timeout)
@@ -611,6 +645,10 @@
                       parts_edited=edited.parts_edited if edited else 0,
                       steps_removed=edited.steps_removed if edited else 0,
                       **({"recheck": recheck} if recheck else {}))
+            diag.emit("edit_result", input_solution_digest=lambda: diag.digest(edit_input),
+                      output_solution_digest=lambda: diag.digest(outcome.best.solution if outcome.best else None),
+                      kept=edited is not None, recheck=recheck, parts_edited=edited.parts_edited if edited else 0,
+                      steps_removed=edited.steps_removed if edited else 0, step_map=edited.step_map if edited else None)
 
         if outcome.best is not None:
             mark_remaining_issues(outcome.best)
--- a/services/api/app/agents/critic.py (pre-task snapshot)
+++ b/services/api/app/agents/critic.py
@@ -15,6 +15,7 @@
 from pydantic import BaseModel, Field
 
 from ..billing.budget import BudgetRestricted, UserBudgetExceeded
+from ..diagnostics import evidence
 from ..errors import BudgetExceeded
 from ..providers.base import ChatMessage
 from ..providers.gateway import CallContext, InvalidModelOutput, LLMGateway, ModelCallFailed
@@ -79,6 +80,18 @@
                             timeout_seconds: float = 150) -> CritiqueResult | None:
     """One examiner pass (a second try if the first reply is unusable); None when the critic could not answer, and
     the solve then continues on the tool checks alone."""
+    # Diagnostic evidence: links this examiner run to the exact solution version it read (no-op unless recording).
+    with evidence.span("examiner", purpose=ctx.purpose, reviewed_solution_digest=lambda: evidence.digest(solution),
+                       timeout_seconds=timeout_seconds) as span:
+        result = await _critique_solution(gateway, ctx, problem, solution, timeout_seconds)
+        span.set(outcome="unavailable" if result is None else "available",
+                 findings=result.critique if result is not None else None,
+                 cost_sgd_reported=result.cost_sgd if result is not None else None)
+        return result
+
+
+async def _critique_solution(gateway: LLMGateway, ctx: CallContext, problem: str, solution: ModelSolution,
+                             timeout_seconds: float) -> CritiqueResult | None:
     cost = Decimal(0)
     for _ in range(2):
         try:
--- a/services/api/app/agents/editor.py (pre-task snapshot)
+++ b/services/api/app/agents/editor.py
@@ -24,6 +24,7 @@
 from pydantic import BaseModel, Field
 
 from ..billing.budget import BudgetRestricted, UserBudgetExceeded
+from ..diagnostics import evidence
 from ..errors import BudgetExceeded
 from ..providers.base import ChatMessage
 from ..providers.gateway import CallContext, InvalidModelOutput, LLMGateway, ModelCallFailed
@@ -267,6 +268,19 @@
                         timeout_seconds: float | None = None) -> tuple[EditResult | None, Decimal]:
     """One decision call per part (fast tier, no hidden reasoning, two at a time) and the total cost. A part whose call
     fails keeps its text; None when no call answered."""
+    # Diagnostic evidence: the input and output solution versions of this edit (no-op unless recording).
+    with evidence.span("edit", purpose=ctx.purpose, input_solution_digest=lambda: evidence.digest(solution)) as span:
+        result, cost = await _edit_solution(gateway, ctx, problem, solution, timeout_seconds)
+        span.set(outcome="no_answer" if result is None else "answered", cost_sgd_reported=cost,
+                 output_solution_digest=lambda: evidence.digest(result.solution) if result is not None else None,
+                 parts_edited=result.parts_edited if result is not None else None,
+                 steps_removed=result.steps_removed if result is not None else None,
+                 step_map=result.step_map if result is not None else None)
+        return result, cost
+
+
+async def _edit_solution(gateway: LLMGateway, ctx: CallContext, problem: str, solution: ModelSolution,
+                         timeout_seconds: float | None) -> tuple[EditResult | None, Decimal]:
     gate = asyncio.Semaphore(2)
 
     async def one(index: int) -> tuple[EditDecisions | None, Decimal]:
--- /dev/null
+++ b/services/api/app/diagnostics/__init__.py
@@ -0,0 +1 @@
+"""Opt-in diagnostics. Nothing in this package runs unless a diagnostic script activates it."""
--- /dev/null
+++ b/services/api/app/diagnostics/evidence.py
@@ -0,0 +1,332 @@
+"""Attempt-level evidence capture for diagnostic runs. OFF by default.
+
+Every hook in the app (`span`, `annotate`, `emit`, `next_attempt`, …) is a no-op unless a diagnostic script has
+activated a `Recorder` with `recording(...)` in the current context. Nothing here is ever read back by the app: hooks
+return nothing that a caller decides on, and a recorder that fails to write disables itself instead of raising, so
+capture on or off cannot change a solve.
+
+Records are JSON lines, each with `run_id`, `id`, `parent_id`, `kind` and `event`:
+  - `start` / `end` of a span (`end` carries `elapsed_ms`, `outcome` and everything annotated while it was open),
+  - `point` for a single event (a transport retry, an edit result, ledger rows).
+Spans nest: diagnostic_run > solve_run > solve_attempt > structured_call (or examiner > structured_call) >
+format_round (round 0 = first reply, >0 = JSON repair) > provider_call (transport attempt 1, 2, …).
+
+What is captured: the model's RETURNED content only, bounded (`capture_truncated` marks our own cut, separate from the
+provider's `finish_reason == "length"`), with `<think>…</think>` blocks removed. Never captured: prompts (only their
+size), hidden reasoning (the SoCLaaS adapter does not keep it), credentials, headers or settings secrets; any string
+equal to a registered secret is replaced by "[REDACTED]".
+"""
+
+from __future__ import annotations
+
+import dataclasses
+import hashlib
+import json
+import logging
+import os
+import re
+import time
+import uuid
+from collections.abc import Callable, Iterator, Sequence
+from contextlib import contextmanager
+from contextvars import ContextVar
+from datetime import UTC, date, datetime
+from decimal import Decimal
+from pathlib import Path
+from typing import Any
+
+from pydantic import BaseModel, ValidationError
+
+logger = logging.getLogger(__name__)
+
+DEFAULT_MAX_TEXT_CHARS = 20_000
+_THINK = re.compile(r"<think>.*?(?:</think>|\Z)", re.S | re.I)
+# Keys that could hold hidden reasoning or credentials: dropped wherever they appear in a captured object.
+_FORBIDDEN_KEYS = {"reasoning", "reasoning_content", "thinking_content", "chain_of_thought", "authorization",
+                   "api_key", "soclaas_api_key", "headers", "cookie", "password", "token", "secret"}
+
+
+class Recorder:
+    """Appends evidence records to one local JSONL file (created 0600 in a 0700 directory)."""
+
+    def __init__(self, path: Path, run_id: str, *, max_text_chars: int = DEFAULT_MAX_TEXT_CHARS,
+                 secrets: Sequence[str] = ()) -> None:
+        self.path = path
+        self.run_id = run_id
+        self.max_text_chars = max_text_chars
+        self.secrets = [s for s in secrets if s and len(s) >= 6]
+        self.failed = False
+        self.error: str | None = None
+        self.records_written = 0
+
+    def write(self, record: dict[str, Any]) -> None:
+        if self.failed:
+            return
+        try:
+            self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
+            line = json.dumps({"run_id": self.run_id, **record}, ensure_ascii=False, default=str) + "\n"
+            fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
+            try:
+                os.write(fd, line.encode("utf-8"))
+            finally:
+                os.close(fd)
+            self.records_written += 1
+        except Exception as exc:  # capture must never break a solve
+            self.fail(exc)
+
+    def fail(self, exc: BaseException) -> None:
+        self.failed = True
+        self.error = f"{type(exc).__name__}: {str(exc)[:200]}"
+        logger.warning("diagnostic_evidence_disabled", extra={"error_type": type(exc).__name__})
+
+
+_RECORDER: ContextVar[Recorder | None] = ContextVar("diagnostic_recorder", default=None)
+_CURRENT: ContextVar[Span | None] = ContextVar("diagnostic_span", default=None)
+_ATTEMPTS: ContextVar[_AttemptSequence | None] = ContextVar("diagnostic_attempts", default=None)
+
+
+def active() -> bool:
+    recorder = _RECORDER.get()
+    return recorder is not None and not recorder.failed
+
+
+@contextmanager
+def recording(recorder: Recorder) -> Iterator[Recorder]:
+    """Activate capture for the code run inside this block (and the tasks it starts)."""
+    token = _RECORDER.set(recorder)
+    span_token = _CURRENT.set(None)
+    try:
+        yield recorder
+    finally:
+        _CURRENT.reset(span_token)
+        _RECORDER.reset(token)
+
+
+# --- value preparation (only ever called while a recorder is active) -------------------------------------------
+
+def _now() -> str:
+    return datetime.now(UTC).isoformat(timespec="milliseconds")
+
+
+def _clean(value: Any, recorder: Recorder, depth: int = 0) -> Any:
+    if callable(value) and not isinstance(value, type):
+        value = value()
+    if isinstance(value, BaseModel):
+        value = value.model_dump(mode="json")
+    elif dataclasses.is_dataclass(value) and not isinstance(value, type):
+        value = dataclasses.asdict(value)
+    if isinstance(value, Decimal | uuid.UUID | datetime | date | Path):
+        return str(value)
+    if isinstance(value, str):
+        return _clean_text(value, recorder)
+    if depth > 12:
+        return "[capture depth limit]"
+    if isinstance(value, dict):
+        return {str(k): _clean(v, recorder, depth + 1) for k, v in value.items()
+                if str(k).lower() not in _FORBIDDEN_KEYS}
+    if isinstance(value, list | tuple | set):
+        return [_clean(v, recorder, depth + 1) for v in value]
+    if value is None or isinstance(value, bool | int | float):
+        return value
+    return _clean_text(repr(value), recorder)
+
+
+def _clean_text(text: str, recorder: Recorder) -> str:
+    for secret in recorder.secrets:
+        text = text.replace(secret, "[REDACTED]")
+    text = _THINK.sub("[think block removed]", text)
+    if len(text) > recorder.max_text_chars:
+        text = text[:recorder.max_text_chars] + f" [capture truncated: {len(text)} chars in total]"
+    return text
+
+
+def captured_text(text: str | None) -> Callable[[], dict[str, Any]]:
+    """Returned model content, bounded. Lazy: evaluated only while capturing."""
+    def build() -> dict[str, Any]:
+        recorder = _RECORDER.get()
+        if text is None or recorder is None:
+            return {"available": False}
+        without_think = _THINK.sub("", text)
+        limit = recorder.max_text_chars
+        shown = without_think[:limit]
+        for secret in recorder.secrets:
+            shown = shown.replace(secret, "[REDACTED]")
+        return {"available": True, "text": shown, "chars_total": len(without_think),
+                "capture_truncated": len(without_think) > limit,
+                "think_blocks_removed": len(_THINK.findall(text))}
+    return build
+
+
+def parse_errors(exc: BaseException) -> list[dict[str, Any]]:
+    """Exact parse/schema errors, with field paths for schema errors."""
+    if isinstance(exc, ValidationError):
+        return [{"type": e.get("type"), "path": ".".join(str(p) for p in e.get("loc", ())), "message": e.get("msg")}
+                for e in exc.errors(include_url=False, include_input=False)[:50]]
+    if isinstance(exc, json.JSONDecodeError):
+        return [{"type": "json_decode", "path": None, "message": exc.msg, "position": exc.pos, "line": exc.lineno,
+                 "column": exc.colno}]
+    return [{"type": type(exc).__name__, "path": None, "message": str(exc)[:500]}]
+
+
+def digest(value: BaseModel | None) -> str | None:
+    """Stable short id of a solution version, used to link an examiner or editor to the exact text it saw."""
+    if value is None:
+        return None
+    return hashlib.sha256(value.model_dump_json().encode("utf-8")).hexdigest()[:16]
+
+
+# --- spans ----------------------------------------------------------------------------------------------------
+
+class Span:
+    def __init__(self, recorder: Recorder, kind: str, parent: Span | None) -> None:
+        self.recorder = recorder
+        self.kind = kind
+        self.parent = parent
+        self.id = f"{kind}-{uuid.uuid4().hex[:10]}"
+        self.started = time.monotonic()
+        self.fields: dict[str, Any] = {}
+        self.closed = False
+
+    def set(self, **fields: Any) -> None:
+        try:
+            self.fields.update({k: _clean(v, self.recorder) for k, v in fields.items()})
+        except Exception as exc:
+            self.recorder.fail(exc)
+
+    def close(self, error: BaseException | None = None) -> None:
+        if self.closed:
+            return
+        self.closed = True
+        try:
+            end: dict[str, Any] = {"event": "end", "id": self.id, "kind": self.kind, "at": _now(),
+                                   "elapsed_ms": int((time.monotonic() - self.started) * 1000), **self.fields}
+            if error is not None:
+                end.setdefault("outcome", "exception")
+                end["exception"] = {"type": type(error).__name__, "code": getattr(error, "code", None),
+                                    "message": _clean_text(str(error)[:300], self.recorder)}
+            self.recorder.write(end)
+        except Exception as exc:
+            self.recorder.fail(exc)
+
+
+class _NullSpan:
+    id = None
+
+    def set(self, **fields: Any) -> None:
+        return None
+
+
+NULL = _NullSpan()
+
+
+def _open(kind: str, fields: dict[str, Any]) -> Span | None:
+    recorder = _RECORDER.get()
+    if recorder is None or recorder.failed:
+        return None
+    try:
+        parent = _CURRENT.get()
+        span = Span(recorder, kind, parent)
+        recorder.write({"event": "start", "id": span.id, "parent_id": parent.id if parent else None, "kind": kind,
+                        "at": _now(), **{k: _clean(v, recorder) for k, v in fields.items()}})
+        return span
+    except Exception as exc:
+        recorder.fail(exc)
+        return None
+
+
+@contextmanager
+def span(kind: str, **fields: Any) -> Iterator[Span | _NullSpan]:
+    opened = _open(kind, fields)
+    if opened is None:
+        yield NULL
+        return
+    token = _CURRENT.set(opened)
+    error: BaseException | None = None
+    try:
+        yield opened
+    except BaseException as exc:
+        error = exc
+        raise
+    finally:
+        try:
+            _CURRENT.reset(token)
+        except ValueError:  # reset from another context: restore the parent explicitly
+            _CURRENT.set(opened.parent)
+        opened.close(error)
+
+
+def annotate(**fields: Any) -> None:
+    """Add fields to the innermost open span (recorded with its `end`)."""
+    current = _CURRENT.get()
+    if current is not None and active():
+        current.set(**fields)
+
+
+def emit(kind: str, **fields: Any) -> None:
+    """A single event under the innermost open span."""
+    recorder = _RECORDER.get()
+    if recorder is None or recorder.failed:
+        return
+    try:
+        parent = _CURRENT.get()
+        recorder.write({"event": "point", "id": f"{kind}-{uuid.uuid4().hex[:10]}",
+                        "parent_id": parent.id if parent else None, "kind": kind, "at": _now(),
+                        **{k: _clean(v, recorder) for k, v in fields.items()}})
+    except Exception as exc:
+        recorder.fail(exc)
+
+
+# --- solver attempts (a loop with many exits: one open attempt at a time) --------------------------------------
+
+class _AttemptSequence:
+    def __init__(self, parent: Span | None) -> None:
+        self.parent = parent
+        self.current: Span | None = None
+
+    def close_current(self) -> None:
+        if self.current is not None:
+            self.current.close()
+            self.current = None
+            _CURRENT.set(self.parent)
+
+
+@contextmanager
+def attempts() -> Iterator[None]:
+    """Scope for `next_attempt`; closes the last attempt however the loop ends."""
+    if not active():
+        yield
+        return
+    sequence = _AttemptSequence(_CURRENT.get())
+    token = _ATTEMPTS.set(sequence)
+    try:
+        yield
+    finally:
+        try:
+            sequence.close_current()
+        finally:
+            _ATTEMPTS.reset(token)
+
+
+def next_attempt(**fields: Any) -> None:
+    """Close the previous solver attempt (if any) and open the next; later spans nest under it."""
+    sequence = _ATTEMPTS.get()
+    if sequence is None or not active():
+        return
+    sequence.close_current()
+    _CURRENT.set(sequence.parent)
+    opened = _open("solve_attempt", fields)
+    if opened is not None:
+        sequence.current = opened
+        _CURRENT.set(opened)
+
+
+def annotate_attempt(**fields: Any) -> None:
+    sequence = _ATTEMPTS.get()
+    if sequence is not None and sequence.current is not None and active():
+        sequence.current.set(**fields)
+
+
+def end_attempts() -> None:
+    sequence = _ATTEMPTS.get()
+    if sequence is not None:
+        sequence.close_current()
--- /dev/null
+++ b/services/api/scripts/diagnose_solve.py
@@ -0,0 +1,186 @@
+"""Diagnose one benchmark question end to end through the solve pipeline, with attempt-level evidence.
+
+Run (from services/api). Without --live NOTHING is called: the plan is printed and the script exits.
+  uv run python scripts/diagnose_solve.py --item hcm-2025-thuong/2b              # dry run: plan only
+  uv run python scripts/diagnose_solve.py --item hcm-2025-thuong/2b --live       # real SoCLaaS calls, metered
+
+What runs (identical to the solve worker, app/workers/solve_job.py: build_orchestrator(c).run_solve(...)):
+  classify (only when the item has no topic) → formalize → solve / revise loop (escalation, JSON repair, transport
+  retries) → deterministic verification in the check sandbox → curriculum → examiner → copy editor (+ examiner
+  re-check) → hints. Budget reservation and settlement go through the normal ledger and the configured limits.
+What does NOT run: OCR, question review, the API request (auth, rate limits), the solution cache (never consulted on
+  this path; the app's own bypass is `force: true` on POST /questions/{id}/solve), the job queue and worker polling,
+  persisting a `solutions` row, geometry figure building, and the web UI.
+
+Evidence (app/diagnostics/evidence.py) is written ONLY by this script, to var/diagnostics/<run_id>/ (gitignored, files
+0600): evidence.jsonl (spans: diagnostic_run > question > solve_run > solve_attempt > structured_call|examiner >
+format_round > provider_call, plus point events) and summary.json. The ledger rows of the run (tagged with a fresh
+job_id) are appended at the end. Returned model content is bounded by --max-text-chars; hidden reasoning, prompts,
+credentials and headers are never captured.
+
+IMPORTANT: this module must stay import-safe. The check sandbox starts processes (forkserver/spawn) that re-import
+the main module as "__mp_main__"; any top-level work would run again in every check (the 2026-11-27 defect).
+"""
+
+from __future__ import annotations
+
+import argparse
+import asyncio
+import json
+import os
+import subprocess
+import sys
+import uuid
+from datetime import UTC, datetime
+from pathlib import Path
+from typing import Any
+
+from pydantic import SecretStr
+
+API_DIR = Path(__file__).resolve().parents[1]
+ROOT = Path(__file__).resolve().parents[3]
+BENCH = ROOT / "benchmarks" / "authentic" / "exams-2023-2026.jsonl"
+SPLITS = ROOT / "benchmarks" / "splits" / "v1.json"
+OUT_DIR = API_DIR / "var" / "diagnostics"
+
+STAGES_INCLUDED = ["classify (only without a topic)", "formalize", "solve/revise loop", "verification (sandbox)",
+                   "curriculum", "examiner", "copy editor + re-check", "hints", "budget ledger"]
+STAGES_EXCLUDED = ["OCR", "question review", "API request/auth/rate limits", "solution cache (bypassed)",
+                   "job queue/worker polling", "solutions-row persistence", "geometry figure building", "web UI"]
+
+
+def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
+    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
+    parser.add_argument("--item", required=True, help="benchmark id from benchmarks/authentic (dev/validation only)")
+    parser.add_argument("--live", action="store_true", help="make the real, metered SoCLaaS calls")
+    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
+    parser.add_argument("--max-text-chars", type=int, default=20_000, help="bound on each captured text")
+    return parser.parse_args(argv)
+
+
+def load_item(item_id: str) -> tuple[dict[str, Any], str | None]:
+    """The benchmark item and its split. Test-split items are refused: they must never guide a change."""
+    item = next((json.loads(line) for line in BENCH.read_text(encoding="utf-8").splitlines()
+                 if line.strip() and json.loads(line)["id"] == item_id), None)
+    if item is None:
+        raise SystemExit(f"unknown benchmark item: {item_id}")
+    split = json.loads(SPLITS.read_text(encoding="utf-8"))["items"].get(item_id) if SPLITS.exists() else None
+    if split == "test":
+        raise SystemExit(f"{item_id} is in the held-out test split; use a dev or validation item")
+    return item, split
+
+
+def secret_values(settings: Any) -> list[str]:
+    """Every configured secret, so the recorder can redact it wherever it might appear."""
+    return [v.get_secret_value() for v in vars(settings).values() if isinstance(v, SecretStr) and v.get_secret_value()]
+
+
+def effective_settings(settings: Any) -> dict[str, Any]:
+    """Non-secret settings that shape a solve."""
+    keys = ["llm_provider", "soclaas_base_url", "soclaas_timeout_seconds", "soclaas_max_retries", "daily_budget_sgd",
+            "restricted_budget_sgd", "warning_budget_sgd", "question_budget_sgd", "solve_max_revisions",
+            "solve_critic_enabled", "solve_editor_enabled", "solve_escalate_thinking", "solve_time_budget_seconds",
+            "solve_call_timeout_seconds", "solve_geometry_thinking_first", "reasoning_mode", "reservation_ttl_seconds"]
+    return {k: str(getattr(settings, k, None)) for k in keys}
+
+
+def git_state() -> dict[str, Any]:
+    def run(*args: str) -> str:
+        try:
+            return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=10).stdout.strip()
+        except (OSError, subprocess.SubprocessError):
+            return ""
+    return {"branch": run("rev-parse", "--abbrev-ref", "HEAD"), "commit": run("rev-parse", "--short", "HEAD"),
+            "uncommitted_files": len([line for line in run("status", "--short").splitlines() if line.strip()])}
+
+
+async def diagnose(args: argparse.Namespace) -> tuple[Path, dict[str, Any]]:
+    # Imported here, not at module level: keeps `import diagnose_solve` free of app start-up work.
+    from sqlalchemy import select
+
+    from app.agents.orchestrator import SolveInput
+    from app.config import get_settings
+    from app.container import build_container
+    from app.diagnostics import evidence
+    from app.models import LlmCall
+    from app.solvers.schemas import PIPELINE_VERSION
+    from app.workers.solve_job import build_orchestrator
+
+    item, split = load_item(args.item)
+    settings = get_settings()
+    run_id = f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{uuid.uuid4().hex[:6]}"
+    out: Path = args.out_dir / run_id  # the recorder creates it (0700) on its first write
+    recorder = evidence.Recorder(out / "evidence.jsonl", run_id, max_text_chars=args.max_text_chars,
+                                 secrets=secret_values(settings))
+    job_id = uuid.uuid4()  # tags every ledger row of this run (llm_calls.job_id has no foreign key)
+    c = build_container(settings)
+    summary: dict[str, Any] = {"run_id": run_id, "item": args.item, "split": split, "job_id": str(job_id),
+                               "pipeline_version": PIPELINE_VERSION, "evidence": str(out / "evidence.jsonl")}
+    try:
+        if c.gateway is None:
+            raise SystemExit("solver not configured (no SoCLaaS key or model catalogue)")
+        before = await c.budget.status()
+        routing = {tier: c.gateway.catalog.for_tier(tier).id for tier in ("fast", "reasoning")}
+        with evidence.recording(recorder), evidence.span(
+                "diagnostic_run", item=args.item, split=split, job_id=job_id, pipeline_version=PIPELINE_VERSION,
+                git=git_state(), models=routing, settings=effective_settings(settings),
+                stages_included=STAGES_INCLUDED, stages_excluded=STAGES_EXCLUDED,
+                budget_before={"spent_sgd": before.spent_sgd, "reserved_sgd": before.reserved_sgd}) as run_span:
+            with evidence.span("question", item=args.item, topic=item.get("topic"), problem_text=item["problem_text"],
+                               reference_answer=item.get("reference_answer"),
+                               answer_status=item.get("answer_status")):
+                outcome = await build_orchestrator(c).run_solve(
+                    SolveInput(item["problem_text"], [item["topic"]] if item.get("topic") else [], None, job_id))
+            async with c.db.sessionmaker() as session:
+                rows = (await session.scalars(select(LlmCall).where(LlmCall.job_id == job_id)
+                                              .order_by(LlmCall.created_at))).all()
+            evidence.emit("ledger_rows", source="llm_calls (app ledger; failed calls are charged their reservation)",
+                          rows=[{"ledger_call_id": r.id, "purpose": r.purpose, "model": r.model, "status": r.status,
+                                 "outcome": r.outcome, "reserved_sgd": r.reserved_sgd, "charged_sgd": r.actual_sgd,
+                                 "prompt_tokens": r.prompt_tokens, "completion_tokens": r.completion_tokens,
+                                 "latency_ms": r.latency_ms, "created_at": r.created_at, "settled_at": r.settled_at}
+                                for r in rows])
+            after = await c.budget.status()
+            run_span.set(state=outcome.state.value, status=outcome.best.status if outcome.best else None,
+                         budget_after={"spent_sgd": after.spent_sgd, "reserved_sgd": after.reserved_sgd})
+        summary.update({
+            "state": outcome.state.value, "error_code": outcome.error_code,
+            "status": outcome.best.status if outcome.best else None, "attempts": outcome.attempts,
+            "cost_sgd_reported": str(outcome.cost_sgd),
+            "ledger_charged_sgd": str(sum((r.actual_sgd or 0) for r in rows)),
+            "ledger_calls": len(rows), "ledger_open_reservations": sum(r.status == "reserved" for r in rows),
+            "final_answer": [p.machine_answer.model_dump() for p in outcome.best.solution.parts]
+            if outcome.best else None,
+            "reference_answer": item.get("reference_answer"),
+            "evidence_records": recorder.records_written,
+            "evidence_capture_failed": recorder.error,
+        })
+    finally:
+        await c.aclose()
+    return out, summary
+
+
+def write_summary(out: Path, summary: dict[str, Any]) -> Path:
+    out.mkdir(parents=True, exist_ok=True, mode=0o700)
+    path = out / "summary.json"
+    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
+    with os.fdopen(fd, "w", encoding="utf-8") as f:
+        json.dump(summary, f, ensure_ascii=False, indent=1, default=str)
+    return path
+
+
+def main(argv: list[str] | None = None) -> int:
+    args = parse_args(argv)
+    item, split = load_item(args.item)
+    if not args.live:
+        print(f"DRY RUN (no calls). Item {args.item} ({split}, topic {item.get('topic')}).\n"
+              f"Would run: {', '.join(STAGES_INCLUDED)}.\nNot run: {', '.join(STAGES_EXCLUDED)}.\n"
+              f"Evidence would go to {args.out_dir}/<run_id>/. Add --live to make the real, metered calls.")
+        return 0
+    out, summary = asyncio.run(diagnose(args))
+    print(write_summary(out, summary).read_text(encoding="utf-8"))
+    return 0
+
+
+if __name__ == "__main__":  # REQUIRED: sandbox child processes re-import this file as "__mp_main__"
+    sys.exit(main())
--- /dev/null
+++ b/services/api/tests/test_diagnostics_evidence.py
@@ -0,0 +1,449 @@
+"""Diagnostic evidence capture (app/diagnostics/evidence.py) and the diagnostic script (scripts/diagnose_solve.py).
+
+Fully offline: model replies come from the scripted in-process provider, and every non-loopback socket connection
+is refused (the `_no_network` fixture below counts attempts; each test asserts there were none). The only sockets
+used are the local test PostgreSQL and the check sandbox's local pipes.
+"""
+
+from __future__ import annotations
+
+import ast
+import json
+import os
+import runpy
+import socket
+import stat
+import subprocess
+import sys
+from pathlib import Path
+from typing import Any
+
+import pytest
+from pydantic import BaseModel
+
+from app.agents.orchestrator import SolveInput, SolveOutcome
+from app.container import Container
+from app.diagnostics import evidence
+from app.providers.base import ChatMessage, ChatRequest, ChatResult, ProviderError, Usage
+from app.providers.gateway import CallContext, InvalidModelOutput, ModelCallFailed
+from tests.conftest import ScriptedProvider
+from tests.test_solving import FORMAL_REPLY, GOOD, critique, orchestrator, part, reply, solution
+
+API_DIR = Path(__file__).resolve().parents[1]
+SCRIPT = API_DIR / "scripts" / "diagnose_solve.py"
+GUARD_LINE = 'if __name__ == "__main__":  # REQUIRED: sandbox child processes re-import this file as "__mp_main__"'
+# A second correct solution with different wording: a different solution version (digest) than GOOD.
+def unguarded_copy(tmp_path: Path) -> Path:
+    """The real script with its `__main__` guard removed (negative control), still pointing at the repository."""
+    source = SCRIPT.read_text(encoding="utf-8")
+    assert source.count(GUARD_LINE) == 1
+    source = source.replace(GUARD_LINE, "if True:")
+    source = source.replace("Path(__file__).resolve().parents[1]", f"Path({str(API_DIR)!r})")
+    source = source.replace("Path(__file__).resolve().parents[3]", f"Path({str(API_DIR.parents[1])!r})")
+    copy = tmp_path / "diagnose_unguarded.py"
+    copy.write_text(source, encoding="utf-8")
+    return copy
+
+
+GOOD_2 = reply({**solution(part(solutions=[{"x": "2"}, {"x": "3"}])).model_dump(),
+                "approach_vi": "Phân tích $x^2-5x+6=(x-2)(x-3)$."})
+
+
+@pytest.fixture(autouse=True)
+def _no_network(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
+    """Refuse every connection that is not to this machine, and record the attempt."""
+    attempts: list[Any] = []
+    real_connect, real_connect_ex = socket.socket.connect, socket.socket.connect_ex
+
+    def local(address: Any) -> bool:
+        host = address[0] if isinstance(address, tuple) else address
+        return not isinstance(host, str) or host in ("127.0.0.1", "::1", "localhost") or host.startswith("/")
+
+    def connect(self: socket.socket, address: Any) -> Any:
+        if self.family in (socket.AF_INET, socket.AF_INET6) and not local(address):
+            attempts.append(address)
+            raise OSError("network access blocked in offline tests")
+        return real_connect(self, address)
+
+    def connect_ex(self: socket.socket, address: Any) -> Any:
+        if self.family in (socket.AF_INET, socket.AF_INET6) and not local(address):
+            attempts.append(address)
+            raise OSError("network access blocked in offline tests")
+        return real_connect_ex(self, address)
+
+    monkeypatch.setattr(socket.socket, "connect", connect)
+    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
+    return attempts
+
+
+def read(path: Path) -> list[dict[str, Any]]:
+    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
+
+
+def spans(records: list[dict[str, Any]], kind: str | None = None) -> list[dict[str, Any]]:
+    """Start and end records merged by id, in start order."""
+    merged: dict[str, dict[str, Any]] = {}
+    for r in records:
+        if r["event"] in ("start", "end"):
+            merged.setdefault(r["id"], {}).update({k: v for k, v in r.items() if k not in ("event", "at")})
+    return [s for s in merged.values() if kind is None or s["kind"] == kind]
+
+
+def children(records: list[dict[str, Any]], parent_id: str, kind: str) -> list[dict[str, Any]]:
+    return [s for s in spans(records, kind) if s.get("parent_id") == parent_id]
+
+
+def points(records: list[dict[str, Any]], kind: str) -> list[dict[str, Any]]:
+    return [r for r in records if r["event"] == "point" and r["kind"] == kind]
+
+
+def normalized(outcome: SolveOutcome) -> dict[str, Any]:
+    """Everything a solve decides and returns, minus wall-clock timings."""
+    best = outcome.best
+    return {
+        "state": outcome.state.value, "error_code": outcome.error_code, "attempts": outcome.attempts,
+        "cost": str(outcome.cost_sgd), "topics": outcome.topics,
+        "trace": [{k: v for k, v in t.items() if k != "ms"} for t in outcome.trace],
+        "status": best.status if best else None,
+        "solution": best.solution.model_dump() if best else None,
+        "critique": best.critique.model_dump() if best and best.critique else None,
+        "curriculum": best.curriculum.status if best and best.curriculum else None,
+        "defects": best.defects if best else None,
+        "hints": [h.model_dump() for h in outcome.hints],
+        "formalization": outcome.formalization.model_dump() if outcome.formalization else None,
+    }
+
+
+def request_log(provider: ScriptedProvider) -> list[dict[str, Any]]:
+    return [{"schema": r.schema_name, "thinking": r.thinking, "max_tokens": r.max_tokens, "timeout": r.timeout_seconds,
+             "temperature": r.temperature, "messages": [m.model_dump(mode="json") for m in r.messages]}
+            for r in provider.requests]
+
+
+def script_rich_scenario(provider: ScriptedProvider) -> None:
+    """Transport retry + JSON repair in attempt 1, an examiner error, then a revised attempt 2 whose examiner is
+    unavailable (two tries, each a reply and its repair, all unusable)."""
+    provider.critique_reply = None
+    provider.push(FORMAL_REPLY)
+    provider.push(ProviderError("server_error", "502 from upstream", status=502))  # transport retry
+    provider.push('{"solved": true}')                                               # schema-invalid → repair
+    provider.push(GOOD)                                                             # repair answer: valid
+    provider.push(critique(("", 1, "error", "Bước 1 sai dấu.")))                     # examiner: error
+    provider.push(GOOD_2)                                                           # revision (thinking)
+    for _ in range(4):
+        provider.push("not json at all")                                            # examiner unavailable
+
+
+async def solve(c: Container) -> SolveOutcome:
+    return await orchestrator(c).run_solve(SolveInput("Giải $x^2-5x+6=0$.", ["algebra"], None))
+
+
+# --- 1. the diagnostic entry point -------------------------------------------------------------------------------
+
+def test_the_script_does_no_work_at_import_time() -> None:
+    """Top level: docstring, imports, constants, definitions and one `__main__` guard. Nothing else."""
+    tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
+    guards = []
+    for node in tree.body:
+        if isinstance(node, ast.Expr):
+            assert isinstance(node.value, ast.Constant) and node is tree.body[0], ast.dump(node)  # the docstring
+        elif isinstance(node, ast.If):
+            guards.append(node)
+        else:
+            assert isinstance(node, ast.Import | ast.ImportFrom | ast.Assign | ast.AnnAssign | ast.FunctionDef
+                              | ast.AsyncFunctionDef), ast.dump(node)
+    assert len(guards) == 1 and ast.unparse(guards[0].test) == "__name__ == '__main__'"
+    imported = {a.name.split(".")[0] for n in tree.body if isinstance(n, ast.Import | ast.ImportFrom)
+                for a in n.names} | {n.module.split(".")[0] for n in tree.body if isinstance(n, ast.ImportFrom)
+                                     and n.module}
+    assert "app" not in imported, "app modules are imported inside diagnose(), never at import time"
+
+
+def _run_as_mp_main(path: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
+    """Execute a file the way a spawn/forkserver child imports the parent's main module (runpy, "__mp_main__";
+    CPython multiprocessing.spawn._fixup_main_from_path), with every way into a solve booby-trapped."""
+    started: list[str] = []
+
+    def trap(name: str) -> Any:
+        def boom(*args: Any, **kwargs: Any) -> Any:
+            for a in args:
+                if hasattr(a, "close"):
+                    a.close()  # an un-awaited coroutine passed to asyncio.run
+            started.append(name)
+            raise RuntimeError(f"{name} called during import")
+        return boom
+
+    import asyncio as aio
+
+    import app.container
+    import app.workers.solve_job
+    monkeypatch.setattr(aio, "run", trap("asyncio.run"))
+    monkeypatch.setattr(app.container, "build_container", trap("build_container"))
+    monkeypatch.setattr(app.workers.solve_job, "build_orchestrator", trap("build_orchestrator"))
+    monkeypatch.setattr(sys, "argv", [str(path), "--item", "hcm-2025-thuong/2b", "--live"])
+    try:
+        runpy.run_path(str(path), run_name="__mp_main__")
+    except (RuntimeError, SystemExit):
+        pass
+    return started
+
+
+def test_re_importing_the_script_as_mp_main_starts_nothing(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
+    assert _run_as_mp_main(SCRIPT, monkeypatch) == []
+    # Negative control: the same file without its guard starts a solve on import (the 2026-11-27 defect).
+    assert _run_as_mp_main(unguarded_copy(tmp_path), monkeypatch) == ["asyncio.run"]
+
+
+DRIVER = """
+import asyncio, json, sys, __main__
+script = sys.argv[1]
+sys.argv = [script, "--item", "hcm-2025-thuong/2b"]   # no --live: even a re-run main() only prints a dry run
+__main__.__file__ = script                           # the check sandbox now treats the script as the main module
+from app.tools.sandbox import run_check
+payload = {"variables": ["x"], "expression": "x+1", "relations": ["x=1"], "expected": "2"}
+result = asyncio.run(run_check("value", payload, 60))
+print("CHECK_RESULT " + json.dumps(result))
+"""
+
+
+def _sandbox_reimport(script: Path) -> str:
+    """Run one real tool check from a process whose main module is `script`: the sandbox's forkserver child
+    re-imports it as "__mp_main__", exactly as in the 2026-11-27 run. Network: SoCLaaS and proxies point at a dead
+    local port, so nothing could leave the machine."""
+    # PYTHONUNBUFFERED: a sandbox child exits with os._exit, which would drop buffered output of a re-run main().
+    env = {**os.environ, "PYTHONPATH": str(API_DIR), "PYTHONUNBUFFERED": "1", "SOCLAAS_BASE_URL": "http://127.0.0.1:9/v1",
+           "SOCLAAS_API_KEY": "offline-test-key", "HTTPS_PROXY": "http://127.0.0.1:9",
+           "HTTP_PROXY": "http://127.0.0.1:9", "NO_PROXY": "127.0.0.1,localhost"}
+    done = subprocess.run([sys.executable, "-c", DRIVER, str(script)], cwd=API_DIR, env=env, capture_output=True,
+                          text=True, timeout=180)
+    return done.stdout + done.stderr
+
+
+def test_the_real_check_sandbox_re_import_starts_nothing(tmp_path: Path) -> None:
+    output = _sandbox_reimport(SCRIPT)
+    result = json.loads(output.split("CHECK_RESULT ", 1)[1].splitlines()[0])
+    assert result["ok"] and result["result"]["outcome"] == "confirmed", output
+    assert "DRY RUN" not in output  # the script's main() never ran in the child
+    # Negative control: without the guard, the child process runs the script's main() inside the check.
+    assert "DRY RUN" in _sandbox_reimport(unguarded_copy(tmp_path))
+
+
+def test_without_live_the_script_builds_nothing(monkeypatch: pytest.MonkeyPatch,
+                                                capsys: pytest.CaptureFixture[str]) -> None:
+    monkeypatch.syspath_prepend(str(SCRIPT.parent))
+    import diagnose_solve
+
+    import app.container
+    monkeypatch.setattr(app.container, "build_container", lambda *a, **k: pytest.fail("container built"))
+    assert diagnose_solve.main(["--item", "hcm-2025-thuong/2b"]) == 0
+    assert "DRY RUN" in capsys.readouterr().out
+    with pytest.raises(SystemExit, match="held-out test split"):
+        diagnose_solve.main(["--item", "thainguyen-2022-chuyen/2", "--live"])
+
+
+# --- 2. evidence: provider calls, format rounds, transport retries ---------------------------------------------
+
+class Small(BaseModel):
+    answer: int
+
+
+async def _structured(c: Container) -> Small:
+    assert c.gateway is not None
+    result = await c.gateway.structured(tier="fast", ctx=CallContext("probe", None, None), output=Small,
+                                        max_tokens=200, schema_name="small", max_retries=0,
+                                        messages=[ChatMessage(role="user", content="Answer.")])
+    return result.value
+
+
+def truncated_reply(request: ChatRequest) -> ChatResult:
+    return ChatResult(content='{"answer": 12', model=request.model, finish_reason="length",
+                      usage=Usage(prompt_tokens=100, completion_tokens=200), latency_ms=5)
+
+
+async def test_valid_invalid_truncated_and_failed_replies_are_distinguishable(
+        container: Container, provider: ScriptedProvider, tmp_path: Path, _no_network: list[Any]) -> None:
+    path = tmp_path / "e.jsonl"
+    with evidence.recording(evidence.Recorder(path, "r1")):
+        provider.push('{"answer": 5}')
+        assert (await _structured(container)).answer == 5
+        provider.push('{"answer": "five"}')
+        provider.push('{"answer": 6}')
+        assert (await _structured(container)).answer == 6
+        provider.push(truncated_reply)
+        with pytest.raises(InvalidModelOutput):
+            await _structured(container)
+        provider.push(ProviderError("server_error", "503", status=503))
+        provider.push(ProviderError("server_error", "503", status=503))
+        with pytest.raises(ModelCallFailed):
+            await _structured(container)
+    records = read(path)
+    calls = spans(records, "structured_call")
+    assert [c["outcome"] for c in calls] == ["valid", "valid", "truncated", "provider_failed"]
+    rounds = [children(records, c["id"], "format_round") for c in calls]
+    assert [[r["outcome"] for r in rs] for rs in rounds] == [
+        ["valid"], ["schema_invalid", "valid"], ["truncated"], ["provider_failed"]]
+    invalid = rounds[1][0]
+    assert invalid["returned_content"]["text"] == '{"answer": "five"}' and not invalid["is_repair"]
+    assert invalid["parse_errors"][0]["path"] == "answer" and invalid["parse_errors"][0]["type"] == "int_parsing"
+    assert rounds[1][1]["is_repair"] and rounds[1][1]["round"] == 1
+    trunc = rounds[2][0]
+    assert trunc["provider_truncated"] and trunc["finish_reason"] == "length"
+    assert trunc["returned_content"]["capture_truncated"] is False and trunc["parse_errors"][0]["type"] == "json_decode"
+    failed = children(records, rounds[3][0]["id"], "provider_call")
+    assert [(p["transport_attempt"], p["outcome"], p["http_status"]) for p in failed] == [
+        (1, "provider_server_error", 503), (2, "provider_server_error", 503)]
+    assert all(p["ledger_call_id"] and p["reserved_sgd"] and p["ledger_charged_sgd"] for p in failed)
+    retry_events = [e for e in points(records, "transport_retry") if e["parent_id"] == rounds[3][0]["id"]]
+    assert [(e["after_attempt"], e["reason"]) for e in retry_events] == [(1, "quick_retry")]
+    assert len(points(records, "transport_give_up")) == 1
+    assert _no_network == []
+
+
+async def test_capture_truncation_is_marked_separately_from_provider_truncation(
+        container: Container, provider: ScriptedProvider, tmp_path: Path) -> None:
+    path = tmp_path / "e.jsonl"
+    long_valid = json.dumps({"answer": 7, "padding": "x" * 500})
+    with evidence.recording(evidence.Recorder(path, "r2", max_text_chars=60)):
+        provider.push(long_valid)
+        assert (await _structured(container)).answer == 7
+    (round_,) = spans(read(path), "format_round")
+    content = round_["returned_content"]
+    assert content["capture_truncated"] is True and content["chars_total"] == len(long_valid)
+    assert len(content["text"]) == 60 and round_["provider_truncated"] is False and round_["outcome"] == "valid"
+
+
+# --- 3. evidence: solver attempts, examiner linkage, editor -----------------------------------------------------
+
+async def test_attempts_repairs_retries_and_examiners_are_linked_correctly(
+        container: Container, provider: ScriptedProvider, tmp_path: Path, _no_network: list[Any]) -> None:
+    script_rich_scenario(provider)
+    path = tmp_path / "e.jsonl"
+    with evidence.recording(evidence.Recorder(path, "r3")):
+        outcome = await solve(container)
+    assert outcome.best is not None and outcome.best.status == "VERIFIED"
+    records = read(path)
+    (run,) = spans(records, "solve_run")
+    attempts = children(records, run["id"], "solve_attempt")
+    assert [(a["index"], a["stage"], a["thinking"], a["outcome"]) for a in attempts] == [
+        (1, "solve", False, "solution"), (2, "revise", True, "solution")]
+    first, second = attempts
+    assert first["solution_digest"] != second["solution_digest"]
+    assert first["verification"]["status"] == "VERIFIED" and first["curriculum"]["status"] == "COMPLIANT"
+    assert any("Bước 1 sai dấu" in f for f in first["revision_feedback"]) and first["escalate_next"] is True
+
+    # Attempt 1: one structured call, its first reply after a transport retry, then one JSON repair.
+    (call,) = children(records, first["id"], "structured_call")
+    round0, round1 = children(records, call["id"], "format_round")
+    assert round0["outcome"] == "schema_invalid" and round0["transport_attempts"] == 2
+    assert [p["outcome"] for p in children(records, round0["id"], "provider_call")] == ["provider_server_error", "ok"]
+    assert round1["is_repair"] and round1["outcome"] == "valid"
+    assert [p["outcome"] for p in children(records, round1["id"], "provider_call")] == ["ok"]
+
+    # Each examiner run sits under the attempt it judged and names the exact solution version it read.
+    (exam1,) = children(records, first["id"], "examiner")
+    (exam2,) = children(records, second["id"], "examiner")
+    assert exam1["reviewed_solution_digest"] == first["solution_digest"] and exam1["outcome"] == "available"
+    assert exam1["findings"]["issues"][0]["severity"] == "error"
+    assert exam2["reviewed_solution_digest"] == second["solution_digest"] and exam2["outcome"] == "unavailable"
+    exam2_calls = children(records, exam2["id"], "structured_call")
+    assert [c["outcome"] for c in exam2_calls] == ["invalid_after_repairs", "invalid_after_repairs"]
+
+    # The editor is linked to its input and output versions.
+    (edit,) = spans(records, "edit")
+    assert edit["parent_id"] == run["id"] and edit["input_solution_digest"] == second["solution_digest"]
+    (edit_result,) = points(records, "edit_result")
+    assert edit_result["input_solution_digest"] == second["solution_digest"] and edit_result["kept"] is True
+    assert run["final_solution_digest"] == edit_result["output_solution_digest"]
+    assert _no_network == []
+
+
+async def test_capture_on_or_off_gives_the_same_decisions_and_outcome(
+        container: Container, provider: ScriptedProvider, tmp_path: Path) -> None:
+    script_rich_scenario(provider)
+    plain = await solve(container)
+    plain_requests = request_log(provider)
+    provider.requests.clear()
+    script_rich_scenario(provider)
+    with evidence.recording(evidence.Recorder(tmp_path / "e.jsonl", "r4")) as recorder:
+        recorded = await solve(container)
+    assert recorder.records_written > 20 and not recorder.failed
+    assert normalized(recorded) == normalized(plain)
+    assert request_log(provider) == plain_requests
+
+
+async def test_an_evidence_writing_failure_does_not_change_the_solve(
+        container: Container, provider: ScriptedProvider, tmp_path: Path) -> None:
+    script_rich_scenario(provider)
+    plain = await solve(container)
+    provider.requests.clear()
+    script_rich_scenario(provider)
+    blocker = tmp_path / "not-a-directory"
+    blocker.write_text("x")
+    with evidence.recording(evidence.Recorder(blocker / "e.jsonl", "r5")) as recorder:
+        broken = await solve(container)
+    assert recorder.failed and recorder.records_written == 0
+    assert normalized(broken) == normalized(plain)
+
+
+def test_hooks_are_inert_without_a_recorder_and_never_raise(tmp_path: Path) -> None:
+    def explode() -> None:
+        raise ZeroDivisionError
+
+    assert not evidence.active()
+    with evidence.span("x", lazy=explode) as span:  # lazy fields are not even evaluated
+        span.set(more=explode)
+    evidence.annotate(field=explode)
+    evidence.emit("y", field=explode)
+    with evidence.recording(evidence.Recorder(tmp_path / "e.jsonl", "r6")) as recorder:
+        with evidence.span("x") as span:
+            span.set(bad=explode)  # a failing capture disables the recorder instead of raising
+    assert recorder.failed
+
+
+async def test_artifacts_exclude_secrets_hidden_reasoning_and_prompts(
+        container: Container, provider: ScriptedProvider, tmp_path: Path) -> None:
+    secret = "sk-live-TOPSECRET-123456"
+    provider.push("<think>private chain of thought about the answer</think>" + FORMAL_REPLY)
+    leaky = json.loads(GOOD)
+    leaky["parts"][0]["steps"] = [f"Bước 1 (key {secret})."]
+    provider.push(json.dumps(leaky, ensure_ascii=False))
+    path = tmp_path / "secure" / "e.jsonl"
+    with evidence.recording(evidence.Recorder(path, "r7", secrets=[secret])):
+        await solve(container)
+    text = path.read_text(encoding="utf-8")
+    assert secret not in text and "[REDACTED]" in text
+    assert "private chain of thought" not in text and '"think_blocks_removed": 1' in text
+    for key in ("reasoning_content", "authorization", "api_key", "headers"):
+        assert f'"{key}"' not in text
+    assert "You convert Vietnamese secondary-school" not in text  # prompts are never captured
+    assert stat.S_IMODE(path.stat().st_mode) == 0o600 and stat.S_IMODE(path.parent.stat().st_mode) == 0o700
+
+
+# --- 4. the script end to end, offline --------------------------------------------------------------------------
+
+async def test_the_script_records_a_full_run_offline(container: Container, provider: ScriptedProvider,
+                                                     tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
+                                                     _no_network: list[Any]) -> None:
+    monkeypatch.syspath_prepend(str(SCRIPT.parent))
+    import diagnose_solve
+
+    import app.config
+    import app.container
+    monkeypatch.setattr(app.config, "get_settings", lambda: container.settings)
+    monkeypatch.setattr(app.container, "build_container", lambda *a, **k: container)
+    script_rich_scenario(provider)
+    args = diagnose_solve.parse_args(["--item", "hcm-2025-thuong/2b", "--live", "--out-dir", str(tmp_path)])
+    out, summary = await diagnose_solve.diagnose(args)
+    records = read(out / "evidence.jsonl")
+    (run,) = spans(records, "diagnostic_run")
+    assert run["item"] == "hcm-2025-thuong/2b" and run["split"] == "dev"
+    assert "solution cache (bypassed)" in run["stages_excluded"] and run["state"] == "done"
+    (question,) = children(records, run["id"], "question")
+    assert len(children(records, question["id"], "solve_run")) == 1
+    (ledger,) = points(records, "ledger_rows")
+    assert len(ledger["rows"]) == summary["ledger_calls"] == len(provider.requests)
+    provider_calls = spans(records, "provider_call")
+    assert {p["ledger_call_id"] for p in provider_calls} == {r["ledger_call_id"] for r in ledger["rows"]}
+    assert summary["status"] == "VERIFIED" and summary["evidence_capture_failed"] is None
+    assert stat.S_IMODE(diagnose_solve.write_summary(out, summary).stat().st_mode) == 0o600
+    assert _no_network == []
```
