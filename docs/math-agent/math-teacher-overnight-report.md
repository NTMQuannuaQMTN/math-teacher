# Math Teacher overnight report (2026-11-28)

Branch `sprint/model-research`, HEAD `28c3748`. The session ran about 00:35–05:00 SGT; the Mac slept for part of it (see §7).
SoCLaaS only. Nothing was committed, pushed or deployed, no data was deleted, and no credential or setting changed.

## 1. Outcome

**Improved, narrowly. Answer-level improvement is inconclusive.**

**Removed failure mode: over-long replies thrown away.** Solver replies that are valid except for having more than 40
steps were being discarded.
- In the baseline hard run, all 4 completed plain replies were discarded for this reason alone (59, 56, 58 and 50 steps).
  A 24,000-token thinking reply was also truncated with no answer. The solve failed after about 17 minutes of compute.
- With the change, the candidate hard run's first reply (88 steps) was kept. The tools refused its wrong answer, and the
  revision produced the correct minimum, **P = 8 at (2, −2, 0)**, with a valid, curriculum-compliant explanation.
- That is one run per item: it shows the mechanism works, not that accuracy improved overall.

**Spending guard.** It now covers every provider request, and the session stayed inside it: 4 of 4 allowed runs,
SGD 0.8631 of the SGD 1.50 allowance (ledger), no open reservations.

**New root cause found: the provider rejects our JSON-mode requests.**
- 19 of 42 provider calls (45%) failed instantly. All 12 whose detail was captured said *"Structured output processing only supports one backend per engine.
  The engine is already using 'guidance', but this request resolved to 'xgrammar'."*
- The app's ledger charged those failures SGD 0.5828, which is 67.5% of all spend tonight.
- They also pushed an easy question into an expensive reasoning ("thinking") call.
- Not fixed tonight, by the one-change rule; it's the recommended next task (§7).

## 2. What changed and why

Starting state:
- 34 uncommitted entries, with `sha256(git diff HEAD)` prefix `995c8abc820e0673`.
- Snapshot of `services/api/{app,scripts,tests}`, `.gitignore`, `git status` and `git diff HEAD` taken first, in
  `services/api/var/overnight-2026-11-28/start-snapshot/` (gitignored).
- Section 8's diff is against that snapshot only.

| Change | Kind | Files | Why |
| --- | --- | --- | --- |
| **Session spending guard** | Diagnostics and budget (off by default) | new [`app/diagnostics/spend_guard.py`](services/api/app/diagnostics/spend_guard.py); 4 hook lines in [`gateway.py` `_metered_call`](services/api/app/providers/gateway.py#L179-L228) | The orchestrator's cost total is known to be incomplete. The guard checks before every reservation, at the only place the app calls a provider: prior session spend + this run's charges + every pending reservation at full amount + the new reservation ≤ cap. A refusal raises `SessionAllowanceExceeded` (a `BudgetExceeded`) before anything is reserved or sent. |
| **Session control in the diagnostic script** | Diagnostics | [`scripts/diagnose_solve.py`](services/api/scripts/diagnose_solve.py) | Explained below the table. |
| **Provider error detail** | Diagnostics (message text only) | [`app/providers/soclaas.py`](services/api/app/providers/soclaas.py) | A mid-stream SSE `error` object used to become the bare text "SoCLaaS stream error". It now keeps the provider's message, type and code (≤ 200 characters) and whether any content had arrived. Kind and retry behaviour are unchanged. This is what revealed the backend conflict. |
| **Lossless recovery of over-long step lists** (the one solver change) | Solver | [`app/solvers/schemas.py`](services/api/app/solvers/schemas.py): `merge_steps`, `PartSolution._fit_long_step_lists`, `MAX_STEPS = 40`; `PIPELINE_VERSION` → `solve-2026.11.5` | Explained below the table. |
| Routing-key capture fix | Diagnostics | `diagnose_solve.py` | The recorder drops keys named `reasoning`, so the `models` map lost the reasoning model. It now uses `fast_model` / `reasoning_model`. The model is also on every call record. |

**Session control in the diagnostic script:**
- `--live` requires `--session FILE`, which holds the cap (default SGD 1.50) and a run limit (default 4).
- Each run is registered *before* its first call, so failed runs count.
- Prior spend is read from the ledger: charges, plus open reservations at their full amount.
- A run won't start if the allowance left is below `--min-start-sgd` (default 0.40) or the run limit is reached.
- Default capture limit: 200,000 characters per returned text.
- A summary is always written, recording any run error, `foreign_calls_during_run` (ledger rows during the run that don't
  belong to it, which would expose stray child solves), verification timings and the guard snapshot.

**Lossless recovery of over-long step lists:**
- **Evidence:** 4 of 4 rejected plain replies in run 2 failed only on `parts.0.steps: List should have at most 40 items`.
- **Change:** a before-validator joins consecutive steps, one per line, into at most 40 groups. Order and text are kept,
  and an evidence event `steps_merged` is recorded.
- **Unchanged:** the JSON schema shown to the model, hence the prompt (schema hash `5dfb10f98ebb6691` before and after).
  So are verification, curriculum, examiner, editor and hints.
- **Not trusted blindly:** a recovered reply is judged like any other, so a wrong answer is still refused.

## 3. Baseline versus candidate

Measured from evidence, summaries and the ledger. Times are the evidence's monotonic durations, which exclude machine
sleep. "Ledger SGD" is the app's own ledger: failed calls are charged their full reservation, and real SoCLaaS billing
is not confirmed.

| | Run 1: easy, baseline | Run 3: easy, candidate | Run 2: hard, baseline | Run 4: hard, candidate |
| --- | --- | --- | --- | --- |
| Pipeline | solve-2026.11.4 | solve-2026.11.5 | solve-2026.11.4 | solve-2026.11.5 |
| Final answer (reference) | 57/4 (57/4) | 57/4 (57/4) | **none**: run failed (8) | **8 at (2, −2, 0)** (8) |
| Answer correct | yes | yes | — | **yes** |
| Explanation valid | yes (Vi-ét; official method) | yes | — | yes; my review in §3.1, human review advised |
| Verification / curriculum | VERIFIED / COMPLIANT | VERIFIED / COMPLIANT | — / — | PARTIALLY_VERIFIED (extremum: exact at the point, sampled elsewhere) / COMPLIANT |
| Examiner | correct (after one failed try) | correct | — | correct (after one failed try) |
| Solve attempts | 1 plain (3 instant failures) → 1 thinking | 1 plain (answer **25**, refused by the tools) → 1 thinking | 4: plain ×2 rounds, thinking (truncated, empty), plain (instant failures), plain ×2 rounds | 1 plain (88 steps → **merged**; answer 12 at (2, 2, 2), refused) → 1 thinking with tool feedback |
| Solver replies: completed / usable / discarded | 1 / 1 / 0 | 2 / 2 / 0 | **5 / 0 / 5** | **2 / 2 / 0** |
| Provider time on discarded replies | 0 s | 0 s | **1,002 s** | 0 s |
| Run time (monotonic) | 59.1 s | 66.5 s | 1,017 s (1,540 s wall, including about 523 s of machine sleep) | 569.5 s |
| Provider calls (failed) | 12 (7) | 8 (2) | 12 (6) | 10 (4) |
| Ledger SGD (of which on failed calls) | 0.2290 (0.2144) | 0.0816 (0.0601) | 0.3173 (0.1804) | 0.2352 (0.1279) |
| Over the SGD 0.30 per-question cap | no | no | yes (0.317) | no |
| Answer contradicts its own steps | no | no | yes: 3 of 4 discarded replies (answer fields 4 / 12 / 12; steps end at 8 or wander; reply 2 gave 8 at an invalid point) | yes in attempt 1 (12 at (2, 2, 2)); caught by the tools |
| Stray child solves / capture errors | 0 / none | 0 / none | 0 / none | 0 / none |

**What is and isn't supported:**
- **Supported:** over-long replies are no longer discarded.
  - Offline replay of run 2's 4 rejected replies: all 4 now parse; all 4 are still INCORRECT by the tools; curriculum
    findings unchanged.
  - Live, run 4's 88-step reply was used.
- **Not established:** that the candidate makes correct answers more likely.
  - The easy item was solved both times, and its change wasn't exercised (no long step lists).
  - The hard item was solved once, after a thinking revision that used 23,418 of its 24,000 tokens.
  - Without the merge, run 4 would probably have followed run 2's path. That is an inference, not a measurement.

### 3.1 Mathematical review of run 4's final solution

Full text is in the run's evidence (`solve_run.final_solution`).

1. The hypothesis is turned into (a−b)(b−c)(c−a) = 16. The identity is correct.
2. 3P = (a+b+c)² + Σ(a−b)² ≥ D = x² + y² + z².
3. Exactly one of x, y, z is positive. Renaming is justified by the symmetry of D and of the constraints.
4. AM-GM gives s ≥ 4, and s² − 16/s − 12 = (s−4)(s+2)²/s ≥ 0, so D ≥ 24 and P ≥ 8.
5. The equality case (2, −2, 0) is checked.

All steps are valid; I found no mathematical error. It uses only Grade 9 tools, with no self-talk and nothing beyond
degree 3. This is essentially the teacher's method.

Minor issue: the fourth hint gives D ≥ 24 and P ≥ D/3, which nearly reveals the answer.

## 4. Tests executed and results

All offline. SoCLaaS and HTTP(S) proxies were pointed at a dead local port, and the new tests also refuse every
non-loopback socket.

| Check | Result |
| --- | --- |
| Full backend suite, start of session (before live runs) | **488 passed**, 1 deselected (`live`) |
| Full suite after the solver change (`caffeinate -s`) | **497 passed**, 1 deselected, pytest 85 s |
| Full suite, final (after the last change, `caffeinate -s`) | **497 passed**, 1 deselected, pytest 77 s / wall 78 s |
| `tests/test_diagnostics_evidence.py` (16) + `tests/test_step_recovery.py` (9) after the last change | 25 passed |
| `tests/test_soclaas.py` + `tests/test_gateway.py` after the error-detail change | 39 passed |
| `ruff check app scripts tests`; `mypy app` (the project's check) and `mypy scripts/diagnose_solve.py` | clean |
| JSON schema of `ModelSolution` (what the model sees), start vs now | identical (hash `5dfb10f98ebb6691`) |
| Offline replay of run 2's 4 rejected replies through the candidate | 4/4 parse; 4/4 INCORRECT by the tools; curriculum NON_COMPLIANT ×2, COMPLIANT_WITH_WARNINGS ×2 |
| Artifacts: configured secret values, `<think>`, reasoning/credential keys | none found (the only `"reasoning"` strings are the tier name as a value) |

New tests:
- **Guard coverage:** every provider request passes the guard, with charges equal to the ledger.
- **Refusal before sending:** an over-cap request is refused before anything is reserved or sent (0 requests, 0 ledger rows).
- **Refused examiner:** treated as "no budget"; the solve still completes and no examiner request is sent.
- **Pending reservations:** counted until settled.
- **Session carry-over:** session spend and runs carry across processes; the run limit and minimum-allowance refusals hold.
- **Step merging:** keeps every step in order; ≤ 40 untouched; bad input still fails; schema unchanged.
- **Real fixture:** the 59-step reply is recovered and still judged INCORRECT.
- **Solver:** keeps a 45-step reply without a repair round and records `steps_merged`.
- **Error detail:** stream-error text kept, kind still `server_error`.

## 5. Live runs, provider calls, ledger and reservations

| | Value |
| --- | --- |
| Live runs (limit 4) | **4**: easy and hard baseline, easy and hard candidate. All counted, including the failed run 2. |
| Provider calls | **42**: 23 answered, 19 failed instantly. All 12 failures with captured detail (runs 2–4) were the structured-output backend conflict. Run 1's 7 predate the detail fix and looked identical: instant, no content. |
| Ledger charges | **SGD 0.863100**. Day 2026-11-28 ledger total = 0.863100, so nothing else spent. Of which SGD 0.582847 on failed calls. |
| Session guard | allowance SGD 1.50; prior + charged = 0.8631; refusals 0; allowance left SGD 0.6369 |
| Open reservations | **0** from this session. Still open from 2026-11-27: 3 orphan reservations, SGD 0.090210, untouched; the worker's `expire_stale` will charge them in full. |
| Confirmed SoCLaaS billing | **not available.** The ledger charges failed calls their full reservation; whether SoCLaaS bills instant, content-free failures is unknown. |

## 6. Failed experiments and reverts

- **No solver change was reverted.** The step recovery is supported by the evidence above and kept.
- **`caffeinate -i` did not stop the Mac's maintenance sleep.** A full-suite run took 1,883 s wall for 85 s of pytest
  time. `caffeinate -s -i` worked: runs 3 and 4 have wall time equal to monotonic time.
- **The earlier "hung test exits" were machine sleep**, shown by the power log's "Maintenance Sleep" entries, run 2's
  523 s gap between wall and monotonic time, and a stalled test thread with no CPU time. They were not a code defect.

## 7. Remaining issues and the single best next task

**Best next task: stop the structured-output backend conflict.**

Evidence:
- 19 of 42 calls failed instantly; all 12 with captured detail carried the error quoted in §1.
- They account for 67.5% of tonight's ledger spend.
- They cause thinking escalations: run 1's easy question went to a thinking call because 3 plain tries failed this way.

Candidate fix: send no `response_format` (structured mode `none`) for the Qwen models. The gateway already puts the schema
in the prompt for both `json_object` and `none` ([gateway.py `with_schema_instruction`](services/api/app/providers/gateway.py#L101)),
and every reply is validated locally anyway. That makes it a request-configuration change, not a prompt change.

Measure it with the same diagnostic sessions:
- failure rate;
- ledger spend;
- usable-reply rate;
- whether replies without JSON mode still parse.

Also consider settling instant, content-free stream errors at a small amount rather than the full reservation. That
needs a decision on what SoCLaaS actually bills.

**Other open issues:**
- **Answer fields contradict the steps.** Seen in run 2 (3 replies) and run 4 attempt 1. The tools catch it, but only after
  the time is spent. The field-order hypothesis (answer fields come before `steps` in the schema) is now more strongly
  supported, but still untested.
- **The thinking budget is marginal on hard items.** Run 2's thinking reply was cut at 24,000 tokens with an empty answer;
  run 4's used 23,418.
- **Accounting:** the per-question cap is checked only before solve calls (run 2 reached SGD 0.317), and an unavailable
  examiner's cost still isn't added to the reported total (not triggered tonight).
- **Hints:** a hint can nearly reveal the answer (run 4, hint 4).
- **Machine sleep:** unattended runs need `caffeinate -s` or an always-awake host.

## 8. Artifacts and focused diff

**Artifacts** (local, 0600 files, gitignored, no secrets or hidden reasoning; checked in §4), under
`services/api/var/overnight-2026-11-28/artifacts/`:

| Run | Directory |
| --- | --- |
| 1 easy baseline | `20261127T164125Z-36539a/` |
| 2 hard baseline | `20261127T164336Z-7df019/` |
| 3 easy candidate | `20261127T200059Z-2e5ec0/` |
| 4 hard candidate | `20261127T203233Z-bef1ba/` |

Each holds `evidence.jsonl` and `summary.json`; `session-overnight-2026-11-28.json` sits alongside. Originals stay in
`services/api/var/diagnostics/`. The offline test fixture `tests/fixtures/solver_reply_59_steps.json` is run 2's
round-0 reply exactly as returned.

**Focused diff** against the start snapshot. It contains only tonight's changes; every pre-existing uncommitted change
was already in the snapshot. Whitespace-insensitive line counts:

| File | Change |
| --- | --- |
| `app/providers/gateway.py` | +8 / −1 (the import line) |
| `app/providers/soclaas.py` | +12 / −1 |
| `app/solvers/schemas.py` | +30 / −2 (the `max_length` constant and the version string) |
| `scripts/diagnose_solve.py` | +131 / −31 (session control replaces the run body) |
| `tests/test_diagnostics_evidence.py` | +101 / −5 |
| `tests/test_soclaas.py` | +5 / −2 |
| new `app/diagnostics/spend_guard.py` | 106 lines |
| new `tests/test_step_recovery.py` | 85 lines |
| new fixture | 34 lines |

```diff
--- a/services/api/app/providers/gateway.py (start snapshot)
+++ b/services/api/app/providers/gateway.py
@@ -20,7 +20,7 @@
 
 from ..billing.budget import BudgetService, BudgetState
 from ..config import Settings
-from ..diagnostics import evidence
+from ..diagnostics import evidence, spend_guard
 from ..errors import AppError
 from ..logging_setup import request_id_var
 from .base import ChatMessage, ChatProvider, ChatRequest, ChatResult, ImagePart, ProviderError, TextPart
@@ -182,9 +182,13 @@
         if input_estimate + request.max_tokens > spec.context_window:
             raise AppError("Nội dung quá dài để xử lý.", code="input_too_large")
         reserved_amount = cost_sgd(spec, input_estimate, request.max_tokens, self.settings.fx_usd_to_sgd)
+        # Diagnostic session allowance (app/diagnostics/spend_guard.py; no-op unless a diagnostic run is guarded):
+        # refuses the request before anything is reserved or sent.
+        spend_guard.before_reserve(reserved_amount, purpose=ctx.purpose, model=spec.id)
         reservation = await self.budget.reserve(
             amount_sgd=reserved_amount, purpose=ctx.purpose, provider=self.provider.name, model=spec.id,
             tier=tier, user_id=ctx.user_id, job_id=ctx.job_id, request_id=request_id_var.get())
+        spend_guard.reserved(reservation.id, reserved_amount)
         evidence.annotate(ledger_call_id=reservation.id, reserved_sgd=reserved_amount, ledger_job_id=ctx.job_id,
                           request_max_tokens=request.max_tokens, request_thinking=request.thinking)
         try:
@@ -194,8 +198,10 @@
                 exc.charged_sgd = await self.budget.settle(reservation, actual_sgd=None, prompt_tokens=None,
                                                            completion_tokens=None, latency_ms=None,
                                                            outcome=f"provider_{exc.kind}")
+                spend_guard.settled(reservation.id, exc.charged_sgd)
             else:
                 await self.budget.release(reservation, outcome=f"provider_{exc.kind}")
+                spend_guard.released(reservation.id)
             evidence.annotate(outcome=f"provider_{exc.kind}", http_status=exc.status, request_sent=exc.request_sent,
                               ledger_charged_sgd=exc.charged_sgd if exc.request_sent else None,
                               ledger_released=not exc.request_sent, provider_message=str(exc)[:300])
@@ -213,6 +219,7 @@
             prompt_tokens=result.usage.prompt_tokens if result.usage else None,
             completion_tokens=result.usage.completion_tokens if result.usage else None,
             latency_ms=result.latency_ms, outcome="ok")
+        spend_guard.settled(reservation.id, charged)
         evidence.annotate(outcome="ok", ledger_charged_sgd=charged, latency_ms=result.latency_ms,
                           finish_reason=result.finish_reason, usage_reported=result.usage is not None,
                           prompt_tokens=result.usage.prompt_tokens if result.usage else None,
--- a/services/api/app/providers/soclaas.py (start snapshot)
+++ b/services/api/app/providers/soclaas.py
@@ -25,6 +25,15 @@
 IDLE_SECONDS = 180.0  # a stream with no chunk for this long is dead (the server sends reasoning tokens as it thinks)
 
 
+def _stream_error_detail(error: Any) -> str:
+    """A short, printable description of an SSE error object (message, type, code), at most 200 characters."""
+    if isinstance(error, dict):
+        text = "; ".join(f"{k}={error[k]}" for k in ("message", "type", "code", "param") if error.get(k) is not None)
+    else:
+        text = str(error)
+    return " ".join((text or "no detail").split())[:200]
+
+
 class SoclaasProvider:
     name = "soclaas"
 
@@ -156,7 +165,9 @@
             if not isinstance(chunk, dict):
                 continue
             if "error" in chunk:
-                raise ProviderError("server_error", "SoCLaaS stream error")
+                # The provider's own error text is kept in the message (diagnosis only: kind and retries unchanged).
+                raise ProviderError("server_error", f"SoCLaaS stream error: {_stream_error_detail(chunk['error'])} "
+                                    f"(after {'some' if seen else 'no'} content)")
             seen = True
             model = chunk.get("model") or model
             usage = chunk.get("usage") or usage
--- a/services/api/app/solvers/schemas.py (start snapshot)
+++ b/services/api/app/solvers/schemas.py
@@ -13,9 +13,10 @@
 
 from pydantic import BaseModel, Field, ValidationError, field_validator
 
+from ..diagnostics import evidence
 from ..geometry.dsl import GeometrySpec
 
-PIPELINE_VERSION = "solve-2026.11.4"
+PIPELINE_VERSION = "solve-2026.11.5"
 
 Domain = Literal["real", "rational", "integer", "positive_integer", "natural"]
 Expr = Annotated[str, Field(max_length=400, description="Plain ASCII maths, explicit *, ^ for powers, e.g. 2*x^2-3")]
@@ -192,6 +193,20 @@
 
 
 AnswerKind = Literal["solution_set", "value", "count", "extremum", "proof", "construction", "other"]
+
+
+MAX_STEPS = 40
+
+
+def merge_steps(steps: list[str], limit: int) -> list[str]:
+    """Join consecutive steps into `limit` groups as even as possible, in order; every step's text is kept intact."""
+    size, extra = divmod(len(steps), limit)
+    groups, start = [], 0
+    for index in range(limit):
+        end = start + size + (1 if index < extra else 0)
+        groups.append("\n".join(step.strip() for step in steps[start:end]))
+        start = end
+    return groups
 
 
 class MachineAnswer(BaseModel):
@@ -207,10 +222,23 @@
     answer_kind: AnswerKind
     final_answer_latex: str = Field(max_length=2000, description="Vietnamese answer sentence with LaTeX in $...$.")
     machine_answer: MachineAnswer
-    steps: list[str] = Field(min_length=1, max_length=40,
+    steps: list[str] = Field(min_length=1, max_length=MAX_STEPS,
                              description="Numbered-in-order Vietnamese steps with LaTeX in $...$.")
 
+    @field_validator("steps", mode="before")
+    @classmethod
+    def _fit_long_step_lists(cls, value: object) -> object:
+        """Seen live (2026-11-28, hanoi-2025-chuyen/III.1b): 4 of 4 plain solver replies were otherwise valid but had
+        50-59 steps, so the 40-step limit discarded them (and the JSON repair produced 56 and 50). Lossless recovery:
+        consecutive steps are joined (one per line, order and text kept) into at most MAX_STEPS. Nothing else changes:
+        the answer is still judged by the tools, the curriculum check and the examiner."""
+        if isinstance(value, list) and len(value) > MAX_STEPS and all(isinstance(v, str) for v in value):
+            merged = merge_steps(value, MAX_STEPS)
+            evidence.emit("steps_merged", steps_returned=len(value), steps_kept=len(merged))
+            return merged
+        return value
 
+
 class ModelSolution(BaseModel):
     solved: bool
     unsolved_reason_vi: str | None = Field(max_length=500)
--- a/services/api/scripts/diagnose_solve.py (start snapshot)
+++ b/services/api/scripts/diagnose_solve.py
@@ -2,8 +2,14 @@
 
 Run (from services/api). Without --live NOTHING is called: the plan is printed and the script exits.
   uv run python scripts/diagnose_solve.py --item hcm-2025-thuong/2b              # dry run: plan only
-  uv run python scripts/diagnose_solve.py --item hcm-2025-thuong/2b --live       # real SoCLaaS calls, metered
+  uv run python scripts/diagnose_solve.py --item hcm-2025-thuong/2b --live --session var/diagnostics/s1.json
 
+Spending: a live run needs a session file. The session holds an allowance (--session-cap-sgd, default SGD 1.50) and
+a run limit (--max-runs, default 4) shared by all its runs; a run is registered before its first call, so failed runs
+count. Before each run, the session's earlier spend is read from the ledger (charges, and open reservations at their
+full amount). During the run app/diagnostics/spend_guard.py refuses any provider request (solve, retry, JSON repair,
+examiner, editor, hints, …) that would take the session past its allowance, before anything is reserved or sent.
+
 What runs (identical to the solve worker, app/workers/solve_job.py: build_orchestrator(c).run_solve(...)):
   classify (only when the item has no topic) → formalize → solve / revise loop (escalation, JSON repair, transport
   retries) → deterministic verification in the check sandbox → curriculum → examiner → copy editor (+ examiner
@@ -32,6 +38,7 @@
 import sys
 import uuid
 from datetime import UTC, datetime
+from decimal import Decimal
 from pathlib import Path
 from typing import Any
 
@@ -53,8 +60,16 @@
     parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
     parser.add_argument("--item", required=True, help="benchmark id from benchmarks/authentic (dev/validation only)")
     parser.add_argument("--live", action="store_true", help="make the real, metered SoCLaaS calls")
+    parser.add_argument("--session", type=Path, help="session file (required with --live): spending cap and run count "
+                        "shared by every run of the session; created on first use")
+    parser.add_argument("--session-cap-sgd", type=Decimal, default=Decimal("1.50"),
+                        help="allowance for a NEW session: every reservation and charge of its runs, failed calls "
+                             "included, pending reservations at their full amount")
+    parser.add_argument("--max-runs", type=int, default=4, help="run limit for a NEW session (failed runs count)")
+    parser.add_argument("--min-start-sgd", type=Decimal, default=Decimal("0.40"),
+                        help="do not start a run with less allowance left than this")
     parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
-    parser.add_argument("--max-text-chars", type=int, default=20_000, help="bound on each captured text")
+    parser.add_argument("--max-text-chars", type=int, default=200_000, help="bound on each captured text")
     return parser.parse_args(argv)
 
 
@@ -94,6 +109,42 @@
             "uncommitted_files": len([line for line in run("status", "--short").splitlines() if line.strip()])}
 
 
+def read_session(path: Path, cap: Decimal, max_runs: int) -> dict[str, Any]:
+    if path.exists():
+        data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
+        return data
+    return {"created_at": datetime.now(UTC).isoformat(timespec="seconds"), "cap_sgd": str(cap), "max_runs": max_runs,
+            "runs": []}
+
+
+def write_private_json(path: Path, data: dict[str, Any]) -> Path:
+    """Atomic write, 0600 in a 0700 directory."""
+    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
+    tmp = path.with_suffix(path.suffix + ".tmp")
+    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
+    with os.fdopen(fd, "w", encoding="utf-8") as f:
+        json.dump(data, f, ensure_ascii=False, indent=1, default=str)
+    os.replace(tmp, path)
+    return path
+
+
+async def session_spend(c: Any, session: dict[str, Any]) -> dict[str, Any]:
+    """What the session's earlier runs cost, from the ledger (the source of truth across processes): every row of
+    their job ids at its charge, or at its full reservation while still open."""
+    from sqlalchemy import func, select
+
+    from app.models import LlmCall
+
+    job_ids = [uuid.UUID(r["job_id"]) for r in session["runs"]]
+    if not job_ids:
+        return {"prior_sgd": Decimal(0), "open_reservations": 0, "rows": 0}
+    async with c.db.sessionmaker() as db:
+        total, open_count, rows = (await db.execute(select(
+            func.coalesce(func.sum(func.coalesce(LlmCall.actual_sgd, LlmCall.reserved_sgd)), 0),
+            func.count().filter(LlmCall.status == "reserved"), func.count()).where(LlmCall.job_id.in_(job_ids)))).one()
+    return {"prior_sgd": Decimal(total), "open_reservations": int(open_count), "rows": int(rows)}
+
+
 async def diagnose(args: argparse.Namespace) -> tuple[Path, dict[str, Any]]:
     # Imported here, not at module level: keeps `import diagnose_solve` free of app start-up work.
     from sqlalchemy import select
@@ -101,11 +152,13 @@
     from app.agents.orchestrator import SolveInput
     from app.config import get_settings
     from app.container import build_container
-    from app.diagnostics import evidence
+    from app.diagnostics import evidence, spend_guard
     from app.models import LlmCall
     from app.solvers.schemas import PIPELINE_VERSION
     from app.workers.solve_job import build_orchestrator
 
+    if args.session is None:
+        raise SystemExit("--live needs --session: every live run must count against a session allowance")
     item, split = load_item(args.item)
     settings = get_settings()
     run_id = f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{uuid.uuid4().hex[:6]}"
@@ -113,60 +166,106 @@
     recorder = evidence.Recorder(out / "evidence.jsonl", run_id, max_text_chars=args.max_text_chars,
                                  secrets=secret_values(settings))
     job_id = uuid.uuid4()  # tags every ledger row of this run (llm_calls.job_id has no foreign key)
-    c = build_container(settings)
+    session = read_session(args.session, args.session_cap_sgd, args.max_runs)
+    cap, max_runs = Decimal(session["cap_sgd"]), int(session["max_runs"])
     summary: dict[str, Any] = {"run_id": run_id, "item": args.item, "split": split, "job_id": str(job_id),
-                               "pipeline_version": PIPELINE_VERSION, "evidence": str(out / "evidence.jsonl")}
+                               "pipeline_version": PIPELINE_VERSION, "evidence": str(out / "evidence.jsonl"),
+                               "session": str(args.session), "session_cap_sgd": str(cap)}
+    c = build_container(settings)
+    started = datetime.now(UTC)
+    outcome = None
+    rows: list[Any] = []
     try:
         if c.gateway is None:
             raise SystemExit("solver not configured (no SoCLaaS key or model catalogue)")
+        prior = await session_spend(c, session)
+        remaining = cap - prior["prior_sgd"]
+        summary.update({"session_prior_sgd": str(prior["prior_sgd"]), "session_prior_open_reservations":
+                        prior["open_reservations"], "session_runs_before": len(session["runs"])})
+        if len(session["runs"]) >= max_runs:
+            raise SystemExit(f"session run limit reached ({max_runs} runs)")
+        if remaining < args.min_start_sgd:
+            raise SystemExit(f"session allowance left SGD {remaining} < --min-start-sgd {args.min_start_sgd}")
+        # Registered BEFORE any call, so a crashed run still counts (runs and spend).
+        session["runs"].append({"run_id": run_id, "job_id": str(job_id), "item": args.item,
+                                "started_at": started.isoformat(timespec="seconds"), "outcome": "started"})
+        write_private_json(args.session, session)
+        guard = spend_guard.SpendGuard(cap, prior["prior_sgd"])
         before = await c.budget.status()
-        routing = {tier: c.gateway.catalog.for_tier(tier).id for tier in ("fast", "reasoning")}
-        with evidence.recording(recorder), evidence.span(
-                "diagnostic_run", item=args.item, split=split, job_id=job_id, pipeline_version=PIPELINE_VERSION,
-                git=git_state(), models=routing, settings=effective_settings(settings),
-                stages_included=STAGES_INCLUDED, stages_excluded=STAGES_EXCLUDED,
-                budget_before={"spent_sgd": before.spent_sgd, "reserved_sgd": before.reserved_sgd}) as run_span:
-            with evidence.span("question", item=args.item, topic=item.get("topic"), problem_text=item["problem_text"],
-                               reference_answer=item.get("reference_answer"),
-                               answer_status=item.get("answer_status")):
-                outcome = await build_orchestrator(c).run_solve(
-                    SolveInput(item["problem_text"], [item["topic"]] if item.get("topic") else [], None, job_id))
-            async with c.db.sessionmaker() as session:
-                rows = (await session.scalars(select(LlmCall).where(LlmCall.job_id == job_id)
-                                              .order_by(LlmCall.created_at))).all()
+        # Keys "<tier>_model": a bare "reasoning" key would be dropped by the recorder's hidden-reasoning filter.
+        routing = {f"{tier}_model": c.gateway.catalog.for_tier(tier).id for tier in ("fast", "reasoning")}
+        try:
+            with spend_guard.guarding(guard), evidence.recording(recorder), evidence.span(
+                    "diagnostic_run", item=args.item, split=split, job_id=job_id, pipeline_version=PIPELINE_VERSION,
+                    git=git_state(), models=routing, settings=effective_settings(settings),
+                    stages_included=STAGES_INCLUDED, stages_excluded=STAGES_EXCLUDED,
+                    session={"cap_sgd": cap, "prior_sgd": prior["prior_sgd"], "remaining_at_start_sgd": remaining},
+                    budget_before={"spent_sgd": before.spent_sgd, "reserved_sgd": before.reserved_sgd}) as run_span:
+                with evidence.span("question", item=args.item, topic=item.get("topic"),
+                                   problem_text=item["problem_text"], reference_answer=item.get("reference_answer"),
+                                   answer_status=item.get("answer_status")):
+                    outcome = await build_orchestrator(c).run_solve(
+                        SolveInput(item["problem_text"], [item["topic"]] if item.get("topic") else [], None, job_id))
+                after = await c.budget.status()
+                run_span.set(state=outcome.state.value, status=outcome.best.status if outcome.best else None,
+                             budget_after={"spent_sgd": after.spent_sgd, "reserved_sgd": after.reserved_sgd},
+                             spend_guard=guard.snapshot())
+        except Exception as exc:  # recorded, never hidden: the summary says the run did not finish
+            summary.update({"run_error": type(exc).__name__, "run_error_code": getattr(exc, "code", None),
+                            "run_error_message": str(exc)[:300]})
+        finished = datetime.now(UTC)
+        async with c.db.sessionmaker() as db:
+            rows = list((await db.scalars(select(LlmCall).where(LlmCall.job_id == job_id)
+                                          .order_by(LlmCall.created_at))).all())
+            # Calls on the ledger during this run that are NOT this run's: would expose stray solves (e.g. a check
+            # child re-running this script) or any other spending at the same time.
+            foreign = list((await db.scalars(select(LlmCall).where(
+                LlmCall.created_at >= started, LlmCall.created_at <= finished,
+                (LlmCall.job_id != job_id) | LlmCall.job_id.is_(None)))).all())
+        with evidence.recording(recorder):
             evidence.emit("ledger_rows", source="llm_calls (app ledger; failed calls are charged their reservation)",
                           rows=[{"ledger_call_id": r.id, "purpose": r.purpose, "model": r.model, "status": r.status,
                                  "outcome": r.outcome, "reserved_sgd": r.reserved_sgd, "charged_sgd": r.actual_sgd,
                                  "prompt_tokens": r.prompt_tokens, "completion_tokens": r.completion_tokens,
                                  "latency_ms": r.latency_ms, "created_at": r.created_at, "settled_at": r.settled_at}
-                                for r in rows])
-            after = await c.budget.status()
-            run_span.set(state=outcome.state.value, status=outcome.best.status if outcome.best else None,
-                         budget_after={"spent_sgd": after.spent_sgd, "reserved_sgd": after.reserved_sgd})
+                                for r in rows],
+                          foreign_calls_during_run=[{"ledger_call_id": r.id, "job_id": r.job_id, "purpose": r.purpose}
+                                                    for r in foreign])
+        best = outcome.best if outcome is not None else None
+        verify_ms = [t["ms"] for t in (outcome.trace if outcome else []) if t.get("state") == "verify"]
         summary.update({
-            "state": outcome.state.value, "error_code": outcome.error_code,
-            "status": outcome.best.status if outcome.best else None, "attempts": outcome.attempts,
-            "cost_sgd_reported": str(outcome.cost_sgd),
-            "ledger_charged_sgd": str(sum((r.actual_sgd or 0) for r in rows)),
-            "ledger_calls": len(rows), "ledger_open_reservations": sum(r.status == "reserved" for r in rows),
-            "final_answer": [p.machine_answer.model_dump() for p in outcome.best.solution.parts]
-            if outcome.best else None,
+            "elapsed_seconds": round((finished - started).total_seconds(), 1),
+            "state": outcome.state.value if outcome else None, "error_code": outcome.error_code if outcome else None,
+            "status": best.status if best else None, "attempts": outcome.attempts if outcome else None,
+            "cost_sgd_reported": str(outcome.cost_sgd) if outcome else None,
+            "ledger_calls": len(rows),
+            "ledger_charged_sgd": str(sum((r.actual_sgd or Decimal(0)) for r in rows)),
+            "ledger_open_reservations": sum(r.status == "reserved" for r in rows),
+            "ledger_open_reserved_sgd": str(sum((r.reserved_sgd for r in rows if r.status == "reserved"),
+                                                Decimal(0))),
+            "ledger_failed_calls": sum((r.outcome or "").startswith("provider_") for r in rows),
+            "foreign_calls_during_run": len(foreign),
+            "verify_ms": verify_ms,
+            "verification_errors": [e.detail for e in (best.evidence if best else []) if e.outcome == "error"],
+            "spend_guard": guard.snapshot(),
+            "final_answer": [p.machine_answer.model_dump() for p in best.solution.parts] if best else None,
+            "final_answer_latex": [p.final_answer_latex for p in best.solution.parts] if best else None,
             "reference_answer": item.get("reference_answer"),
             "evidence_records": recorder.records_written,
             "evidence_capture_failed": recorder.error,
         })
+        session["runs"][-1].update({"finished_at": finished.isoformat(timespec="seconds"),
+                                    "outcome": summary.get("run_error") or summary["state"],
+                                    "ledger_sgd": summary["ledger_charged_sgd"],
+                                    "open_reserved_sgd": summary["ledger_open_reserved_sgd"]})
+        write_private_json(args.session, session)
     finally:
         await c.aclose()
     return out, summary
 
 
 def write_summary(out: Path, summary: dict[str, Any]) -> Path:
-    out.mkdir(parents=True, exist_ok=True, mode=0o700)
-    path = out / "summary.json"
-    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
-    with os.fdopen(fd, "w", encoding="utf-8") as f:
-        json.dump(summary, f, ensure_ascii=False, indent=1, default=str)
-    return path
+    return write_private_json(out / "summary.json", summary)
 
 
 def main(argv: list[str] | None = None) -> int:
@@ -175,11 +274,12 @@
     if not args.live:
         print(f"DRY RUN (no calls). Item {args.item} ({split}, topic {item.get('topic')}).\n"
               f"Would run: {', '.join(STAGES_INCLUDED)}.\nNot run: {', '.join(STAGES_EXCLUDED)}.\n"
-              f"Evidence would go to {args.out_dir}/<run_id>/. Add --live to make the real, metered calls.")
+              f"Evidence would go to {args.out_dir}/<run_id>/. Add --live --session FILE to make the real, "
+              "metered calls.")
         return 0
     out, summary = asyncio.run(diagnose(args))
     print(write_summary(out, summary).read_text(encoding="utf-8"))
-    return 0
+    return 1 if summary.get("run_error") else 0
 
 
 if __name__ == "__main__":  # REQUIRED: sandbox child processes re-import this file as "__mp_main__"
--- a/services/api/tests/test_diagnostics_evidence.py (start snapshot)
+++ b/services/api/tests/test_diagnostics_evidence.py
@@ -15,15 +15,18 @@
 import stat
 import subprocess
 import sys
+import uuid
+from decimal import Decimal
 from pathlib import Path
 from typing import Any
 
 import pytest
 from pydantic import BaseModel
+from sqlalchemy import text
 
 from app.agents.orchestrator import SolveInput, SolveOutcome
 from app.container import Container
-from app.diagnostics import evidence
+from app.diagnostics import evidence, spend_guard
 from app.providers.base import ChatMessage, ChatRequest, ChatResult, ProviderError, Usage
 from app.providers.gateway import CallContext, InvalidModelOutput, ModelCallFailed
 from tests.conftest import ScriptedProvider
@@ -421,9 +424,7 @@
 
 # --- 4. the script end to end, offline --------------------------------------------------------------------------
 
-async def test_the_script_records_a_full_run_offline(container: Container, provider: ScriptedProvider,
-                                                     tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
-                                                     _no_network: list[Any]) -> None:
+def _patch_script(monkeypatch: pytest.MonkeyPatch, container: Container) -> Any:
     monkeypatch.syspath_prepend(str(SCRIPT.parent))
     import diagnose_solve
 
@@ -431,19 +432,114 @@
     import app.container
     monkeypatch.setattr(app.config, "get_settings", lambda: container.settings)
     monkeypatch.setattr(app.container, "build_container", lambda *a, **k: container)
+    return diagnose_solve
+
+
+async def test_the_script_records_a_full_run_offline(container: Container, provider: ScriptedProvider,
+                                                     tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
+                                                     _no_network: list[Any]) -> None:
+    diagnose_solve = _patch_script(monkeypatch, container)
     script_rich_scenario(provider)
-    args = diagnose_solve.parse_args(["--item", "hcm-2025-thuong/2b", "--live", "--out-dir", str(tmp_path)])
+    session = tmp_path / "session.json"
+    args = diagnose_solve.parse_args(["--item", "hcm-2025-thuong/2b", "--live", "--out-dir", str(tmp_path),
+                                      "--session", str(session)])
+    assert args.max_text_chars == 200_000
     out, summary = await diagnose_solve.diagnose(args)
     records = read(out / "evidence.jsonl")
     (run,) = spans(records, "diagnostic_run")
     assert run["item"] == "hcm-2025-thuong/2b" and run["split"] == "dev"
     assert "solution cache (bypassed)" in run["stages_excluded"] and run["state"] == "done"
+    assert run["models"] == {"fast_model": "fast-test", "reasoning_model": "reason-test"}
     (question,) = children(records, run["id"], "question")
     assert len(children(records, question["id"], "solve_run")) == 1
     (ledger,) = points(records, "ledger_rows")
     assert len(ledger["rows"]) == summary["ledger_calls"] == len(provider.requests)
+    assert ledger["foreign_calls_during_run"] == [] and summary["foreign_calls_during_run"] == 0
     provider_calls = spans(records, "provider_call")
     assert {p["ledger_call_id"] for p in provider_calls} == {r["ledger_call_id"] for r in ledger["rows"]}
     assert summary["status"] == "VERIFIED" and summary["evidence_capture_failed"] is None
+    assert "run_error" not in summary and summary["ledger_open_reservations"] == 0
+    # The guard saw every provider request of the run (retries, repairs, examiner, editor, hints included).
+    guard = summary["spend_guard"]
+    assert guard["requests_allowed"] == len(provider.requests) and guard["pending_count"] == 0
+    assert guard["charged_this_run_sgd"] == summary["ledger_charged_sgd"]
+    saved = json.loads(session.read_text(encoding="utf-8"))
+    assert saved["cap_sgd"] == "1.50" and saved["max_runs"] == 4 and len(saved["runs"]) == 1
+    assert saved["runs"][0]["outcome"] == "done" and saved["runs"][0]["ledger_sgd"] == summary["ledger_charged_sgd"]
+    assert stat.S_IMODE(session.stat().st_mode) == 0o600
     assert stat.S_IMODE(diagnose_solve.write_summary(out, summary).stat().st_mode) == 0o600
     assert _no_network == []
+
+
+async def test_a_session_carries_spend_and_runs_across_processes(container: Container, provider: ScriptedProvider,
+                                                                 tmp_path: Path,
+                                                                 monkeypatch: pytest.MonkeyPatch) -> None:
+    diagnose_solve = _patch_script(monkeypatch, container)
+    session = tmp_path / "session.json"
+    base = ["--item", "hcm-2025-thuong/2b", "--live", "--out-dir", str(tmp_path), "--session", str(session)]
+    with pytest.raises(SystemExit, match="needs --session"):
+        await diagnose_solve.diagnose(diagnose_solve.parse_args(base[:-2]))
+    script_rich_scenario(provider)
+    _, first = await diagnose_solve.diagnose(diagnose_solve.parse_args([*base, "--max-runs", "2"]))
+    provider.requests.clear()
+    script_rich_scenario(provider)
+    _, second = await diagnose_solve.diagnose(diagnose_solve.parse_args(base))
+    # The second run starts from what the first one cost on the ledger, and the session keeps its own limits.
+    assert Decimal(second["session_prior_sgd"]) == Decimal(first["ledger_charged_sgd"]) > 0
+    assert second["spend_guard"]["prior_sgd"] == second["session_prior_sgd"]
+    with pytest.raises(SystemExit, match="run limit"):
+        await diagnose_solve.diagnose(diagnose_solve.parse_args(base))
+    assert len(json.loads(session.read_text(encoding="utf-8"))["runs"]) == 2  # a refused run is not registered
+    low = tmp_path / "low.json"
+    with pytest.raises(SystemExit, match="allowance left"):
+        await diagnose_solve.diagnose(diagnose_solve.parse_args(
+            [*base[:-1], str(low), "--session-cap-sgd", "0.10", "--min-start-sgd", "0.40"]))
+    assert not low.exists()
+
+
+async def test_the_guard_refuses_before_anything_is_reserved_or_sent(container: Container,
+                                                                    provider: ScriptedProvider) -> None:
+    provider.push(FORMAL_REPLY)
+    provider.push(GOOD)
+    guard = spend_guard.SpendGuard(Decimal("0.0001"))
+    with spend_guard.guarding(guard), pytest.raises(spend_guard.SessionAllowanceExceeded):
+        await solve(container)  # the formalizer is the first request; this stage has no budget handling
+    assert provider.requests == [] and guard.requests == 0 and len(guard.refused) == 1
+    assert guard.refused[0]["purpose"] == "formalize"
+    async with container.db.sessionmaker() as db:
+        assert (await db.execute(text("select count(*) from llm_calls"))).scalar_one() == 0
+
+
+async def test_a_refused_examiner_is_treated_as_no_budget_and_the_solve_completes(
+        container: Container, provider: ScriptedProvider) -> None:
+    class NoExaminer(spend_guard.SpendGuard):
+        def before_reserve(self, amount: Decimal, *, purpose: str, model: str) -> None:
+            if purpose == "critique":
+                self.refused.append({"purpose": purpose})
+                raise spend_guard.SessionAllowanceExceeded()
+            super().before_reserve(amount, purpose=purpose, model=model)
+
+    provider.critique_reply = None  # any examiner request reaching the provider would consume the queue and fail
+    provider.push(FORMAL_REPLY)
+    provider.push(GOOD)
+    guard = NoExaminer(Decimal("5"))
+    with spend_guard.guarding(guard):
+        outcome = await solve(container)
+    assert outcome.best is not None and outcome.best.status == "VERIFIED" and outcome.best.critique is None
+    assert not [r for r in provider.requests if r.schema_name == "critique"]
+    assert guard.refused and guard.requests == len(provider.requests)
+    assert [t.get("verdict") for t in outcome.trace if t["state"] == "critique"] == ["unavailable"]
+
+
+async def test_pending_reservations_count_until_settled() -> None:
+    guard = spend_guard.SpendGuard(Decimal("0.10"), prior_sgd=Decimal("0.02"))
+    first, second = uuid.uuid4(), uuid.uuid4()
+    guard.before_reserve(Decimal("0.05"), purpose="solve", model="m")
+    guard.reserved(first, Decimal("0.05"))
+    with pytest.raises(spend_guard.SessionAllowanceExceeded):  # 0.02 + 0.05 pending + 0.05 > 0.10
+        guard.before_reserve(Decimal("0.05"), purpose="critique", model="m")
+    guard.settled(first, Decimal("0.01"))
+    guard.before_reserve(Decimal("0.05"), purpose="critique", model="m")  # 0.02 + 0.01 + 0.05 <= 0.10
+    guard.reserved(second, Decimal("0.05"))
+    guard.released(second)
+    assert guard.remaining() == Decimal("0.07") and guard.snapshot()["requests_refused"] == 1
--- a/services/api/tests/test_soclaas.py (start snapshot)
+++ b/services/api/tests/test_soclaas.py
@@ -109,8 +109,11 @@
 
 async def test_stream_error_and_empty_stream_are_reported() -> None:
     with pytest.raises(ProviderError) as excinfo:
-        await provider(lambda r: sse({"error": {"message": "overloaded"}})).chat(REQ)
-    assert excinfo.value.kind == "server_error"
+        error = {"error": {"message": "overloaded", "type": "server_error", "code": 503}}
+        await provider(lambda r: sse(error)).chat(REQ)
+    assert excinfo.value.kind == "server_error" and excinfo.value.retryable
+    assert str(excinfo.value) == ("SoCLaaS stream error: message=overloaded; type=server_error; code=503 "
+                                  "(after no content)")
     with pytest.raises(ProviderError) as excinfo:
         await provider(lambda r: httpx.Response(200, headers={"content-type": "text/event-stream"},
                                                 content=b"data: [DONE]\n\n")).chat(REQ)
--- /dev/null
+++ b/services/api/app/diagnostics/spend_guard.py
@@ -0,0 +1,106 @@
+"""Session spending allowance for diagnostic runs. OFF by default.
+
+When a diagnostic script activates a `SpendGuard` with `guarding(...)`, every provider request passes through
+`before_reserve` in the gateway (`LLMGateway._metered_call`, the only place the app calls a provider). The request is
+refused BEFORE anything is reserved or sent if
+
+    prior session spend + charged in this run + every pending reservation + this reservation > cap.
+
+Pending reservations count at their full reserved amount until settled; an aborted call stays pending (conservative).
+A refusal raises `SessionAllowanceExceeded`, a `BudgetExceeded`, so the solve stops the same way it does when the
+daily budget is spent: the examiner, editor and hints treat it as "no budget", the solve loop stops revising, and a
+stage with no budget handling ends the run. Without an active guard every hook is a no-op.
+"""
+
+from __future__ import annotations
+
+import uuid
+from collections.abc import Iterator
+from contextlib import contextmanager
+from contextvars import ContextVar
+from decimal import Decimal
+from typing import Any
+
+from ..errors import BudgetExceeded
+
+
+class SessionAllowanceExceeded(BudgetExceeded):
+    code = "session_allowance_exceeded"
+    message = "Diagnostic session allowance reached; the request was not sent."
+
+
+class SpendGuard:
+    def __init__(self, cap_sgd: Decimal, prior_sgd: Decimal = Decimal(0)) -> None:
+        self.cap = Decimal(cap_sgd)
+        self.prior = Decimal(prior_sgd)  # spent and reserved by earlier runs of the session (from the ledger)
+        self.charged = Decimal(0)
+        self.pending: dict[uuid.UUID, Decimal] = {}
+        self.requests = 0
+        self.refused: list[dict[str, Any]] = []
+
+    def committed_and_pending(self) -> Decimal:
+        return self.prior + self.charged + sum(self.pending.values(), Decimal(0))
+
+    def remaining(self) -> Decimal:
+        return self.cap - self.committed_and_pending()
+
+    def before_reserve(self, amount: Decimal, *, purpose: str, model: str) -> None:
+        total = self.committed_and_pending()
+        if total + amount > self.cap:
+            self.refused.append({"purpose": purpose, "model": model, "reservation_sgd": str(amount),
+                                 "session_total_sgd": str(total), "cap_sgd": str(self.cap)})
+            raise SessionAllowanceExceeded(details={"purpose": purpose, "reservation_sgd": str(amount),
+                                                    "session_total_sgd": str(total), "cap_sgd": str(self.cap)})
+        self.requests += 1
+
+    def reserved(self, reservation_id: uuid.UUID, amount: Decimal) -> None:
+        self.pending[reservation_id] = Decimal(amount)
+
+    def settled(self, reservation_id: uuid.UUID, charged: Decimal) -> None:
+        self.pending.pop(reservation_id, None)
+        self.charged += Decimal(charged)
+
+    def released(self, reservation_id: uuid.UUID) -> None:
+        self.pending.pop(reservation_id, None)
+
+    def snapshot(self) -> dict[str, Any]:
+        return {"cap_sgd": str(self.cap), "prior_sgd": str(self.prior), "charged_this_run_sgd": str(self.charged),
+                "pending_sgd": str(sum(self.pending.values(), Decimal(0))), "pending_count": len(self.pending),
+                "requests_allowed": self.requests, "requests_refused": len(self.refused), "refused": self.refused,
+                "remaining_sgd": str(self.remaining())}
+
+
+_GUARD: ContextVar[SpendGuard | None] = ContextVar("diagnostic_spend_guard", default=None)
+
+
+@contextmanager
+def guarding(guard: SpendGuard) -> Iterator[SpendGuard]:
+    token = _GUARD.set(guard)
+    try:
+        yield guard
+    finally:
+        _GUARD.reset(token)
+
+
+def before_reserve(amount: Decimal, *, purpose: str, model: str) -> None:
+    guard = _GUARD.get()
+    if guard is not None:
+        guard.before_reserve(amount, purpose=purpose, model=model)
+
+
+def reserved(reservation_id: uuid.UUID, amount: Decimal) -> None:
+    guard = _GUARD.get()
+    if guard is not None:
+        guard.reserved(reservation_id, amount)
+
+
+def settled(reservation_id: uuid.UUID, charged: Decimal) -> None:
+    guard = _GUARD.get()
+    if guard is not None:
+        guard.settled(reservation_id, charged)
+
+
+def released(reservation_id: uuid.UUID) -> None:
+    guard = _GUARD.get()
+    if guard is not None:
+        guard.released(reservation_id)
--- /dev/null
+++ b/services/api/tests/test_step_recovery.py
@@ -0,0 +1,85 @@
+"""Lossless recovery of over-long step lists (app/solvers/schemas.py, PartSolution._fit_long_step_lists).
+
+Seen live 2026-11-28 (hanoi-2025-chuyen/III.1b): 4 of 4 plain solver replies were valid except for having 50-59
+steps, so the 40-step limit discarded every one of them and the solve failed after 25 minutes. The fixture is one of
+those replies, exactly as returned.
+"""
+
+from __future__ import annotations
+
+import json
+from pathlib import Path
+from typing import Any
+
+import pytest
+from pydantic import ValidationError
+
+from app.agents.orchestrator import SolveInput
+from app.container import Container
+from app.diagnostics import evidence
+from app.providers.gateway import extract_json, require_all_fields
+from app.solvers.schemas import MAX_STEPS, Formalization, ModelSolution, merge_steps
+from app.verification.verdict import verify_solution
+from tests.conftest import ScriptedProvider
+from tests.test_solving import FORMAL_REPLY, local_run, orchestrator, part, solution
+
+FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "solver_reply_59_steps.json").read_text(encoding="utf-8"))
+
+
+def long_solution(n: int) -> dict[str, Any]:
+    body = solution(part(solutions=[{"x": "2"}, {"x": "3"}])).model_dump()
+    body["parts"][0]["steps"] = [f"Bước {i}: $x_{{{i}}}$." for i in range(1, n + 1)]
+    return body
+
+
+@pytest.mark.parametrize("n", [41, 59, 80, 81, 200])
+def test_merging_keeps_every_step_in_order(n: int) -> None:
+    steps = [f"step {i}" for i in range(n)]
+    merged = merge_steps(steps, MAX_STEPS)
+    assert len(merged) == MAX_STEPS
+    assert "\n".join(merged).split("\n") == steps  # nothing lost, nothing reordered
+    sizes = [len(group.split("\n")) for group in merged]
+    assert max(sizes) - min(sizes) <= 1
+
+
+def test_at_most_40_steps_are_left_untouched_and_bad_input_still_fails() -> None:
+    forty = ModelSolution.model_validate(long_solution(40))
+    assert forty.parts[0].steps == long_solution(40)["parts"][0]["steps"]
+    with pytest.raises(ValidationError):  # not a list of strings: no recovery, the schema error stands
+        ModelSolution.model_validate({**long_solution(3), "parts": [{**long_solution(3)["parts"][0],
+                                                                       "steps": [{"x": 1}] * 50}]})
+    with pytest.raises(ValidationError):
+        ModelSolution.model_validate({**long_solution(3), "parts": [{**long_solution(3)["parts"][0], "steps": []}]})
+
+
+def test_the_schema_shown_to_the_model_is_unchanged() -> None:
+    schema = require_all_fields(ModelSolution.model_json_schema())
+    assert schema["$defs"]["PartSolution"]["properties"]["steps"]["maxItems"] == 40
+
+
+async def test_the_live_reply_is_recovered_and_still_judged_by_the_tools() -> None:
+    """The real 59-step reply now parses with all its text, and the tools still refuse its answer: P = 4 at
+    (2, 2, 2), a point that violates the hypothesis (the reference minimum is 8)."""
+    assert FIXTURE["parse_errors_before"][0]["type"] == "too_long"
+    raw = extract_json(FIXTURE["reply"])
+    recovered = ModelSolution.model_validate(raw)
+    steps = recovered.parts[0].steps
+    assert len(raw["parts"][0]["steps"]) == 59 and len(steps) == MAX_STEPS
+    assert "\n".join(steps).split("\n") == [s.strip() for s in raw["parts"][0]["steps"]]
+    _, _, status = await verify_solution(Formalization.model_validate(FIXTURE["formalization"]), recovered, local_run)
+    assert status == "INCORRECT"
+
+
+async def test_the_solver_keeps_a_long_reply_instead_of_repairing_it(container: Container, provider: ScriptedProvider,
+                                                                     tmp_path: Path) -> None:
+    provider.push(FORMAL_REPLY)
+    provider.push(json.dumps(long_solution(45), ensure_ascii=False))
+    path = tmp_path / "e.jsonl"
+    with evidence.recording(evidence.Recorder(path, "steps")):
+        outcome = await orchestrator(container).run_solve(SolveInput("Giải $x^2-5x+6=0$.", ["algebra"], None))
+    assert outcome.best is not None and outcome.best.status == "VERIFIED"
+    assert len(outcome.best.solution.parts[0].steps) == MAX_STEPS
+    assert len([r for r in provider.requests if r.schema_name == "solution"]) == 1  # no JSON repair round needed
+    merged = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
+              if '"steps_merged"' in line]
+    assert merged and {(r["steps_returned"], r["steps_kept"]) for r in merged} == {(45, 40)}
```
