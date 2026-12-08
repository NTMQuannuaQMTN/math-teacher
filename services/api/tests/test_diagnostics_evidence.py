"""Diagnostic evidence capture (app/diagnostics/evidence.py) and the diagnostic script (scripts/diagnose_solve.py).

Fully offline: model replies come from the scripted in-process provider, and every non-loopback socket connection
is refused (the `_no_network` fixture below counts attempts; each test asserts there were none). The only sockets
used are the local test PostgreSQL and the check sandbox's local pipes.
"""

from __future__ import annotations

import ast
import json
import os
import runpy
import socket
import stat
import subprocess
import sys
import uuid
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel
from sqlalchemy import text

from app.agents.orchestrator import SolveInput, SolveOutcome
from app.container import Container
from app.diagnostics import evidence, spend_guard
from app.providers.base import ChatMessage, ChatRequest, ChatResult, ProviderError, Usage
from app.providers.gateway import CallContext, InvalidModelOutput, ModelCallFailed
from tests.conftest import ScriptedProvider
from tests.test_solving import FORMAL_REPLY, GOOD, critique, orchestrator, part, reply, solution

API_DIR = Path(__file__).resolve().parents[1]
SCRIPT = API_DIR / "scripts" / "diagnose_solve.py"
GUARD_LINE = 'if __name__ == "__main__":  # REQUIRED: sandbox child processes re-import this file as "__mp_main__"'
# A second correct solution with different wording: a different solution version (digest) than GOOD.
def unguarded_copy(tmp_path: Path) -> Path:
    """The real script with its `__main__` guard removed (negative control), still pointing at the repository."""
    source = SCRIPT.read_text(encoding="utf-8")
    assert source.count(GUARD_LINE) == 1
    source = source.replace(GUARD_LINE, "if True:")
    source = source.replace("Path(__file__).resolve().parents[1]", f"Path({str(API_DIR)!r})")
    source = source.replace("Path(__file__).resolve().parents[3]", f"Path({str(API_DIR.parents[1])!r})")
    copy = tmp_path / "diagnose_unguarded.py"
    copy.write_text(source, encoding="utf-8")
    return copy


GOOD_2 = reply({**solution(part(solutions=[{"x": "2"}, {"x": "3"}])).model_dump(),
                "approach_vi": "Phân tích $x^2-5x+6=(x-2)(x-3)$."})


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    """Refuse every connection that is not to this machine, and record the attempt."""
    attempts: list[Any] = []
    real_connect, real_connect_ex = socket.socket.connect, socket.socket.connect_ex

    def local(address: Any) -> bool:
        host = address[0] if isinstance(address, tuple) else address
        return not isinstance(host, str) or host in ("127.0.0.1", "::1", "localhost") or host.startswith("/")

    def connect(self: socket.socket, address: Any) -> Any:
        if self.family in (socket.AF_INET, socket.AF_INET6) and not local(address):
            attempts.append(address)
            raise OSError("network access blocked in offline tests")
        return real_connect(self, address)

    def connect_ex(self: socket.socket, address: Any) -> Any:
        if self.family in (socket.AF_INET, socket.AF_INET6) and not local(address):
            attempts.append(address)
            raise OSError("network access blocked in offline tests")
        return real_connect_ex(self, address)

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    return attempts


def read(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def spans(records: list[dict[str, Any]], kind: str | None = None) -> list[dict[str, Any]]:
    """Start and end records merged by id, in start order."""
    merged: dict[str, dict[str, Any]] = {}
    for r in records:
        if r["event"] in ("start", "end"):
            merged.setdefault(r["id"], {}).update({k: v for k, v in r.items() if k not in ("event", "at")})
    return [s for s in merged.values() if kind is None or s["kind"] == kind]


def children(records: list[dict[str, Any]], parent_id: str, kind: str) -> list[dict[str, Any]]:
    return [s for s in spans(records, kind) if s.get("parent_id") == parent_id]


def points(records: list[dict[str, Any]], kind: str) -> list[dict[str, Any]]:
    return [r for r in records if r["event"] == "point" and r["kind"] == kind]


def normalized(outcome: SolveOutcome) -> dict[str, Any]:
    """Everything a solve decides and returns, minus wall-clock timings."""
    best = outcome.best
    return {
        "state": outcome.state.value, "error_code": outcome.error_code, "attempts": outcome.attempts,
        "cost": str(outcome.cost_sgd), "topics": outcome.topics,
        "trace": [{k: v for k, v in t.items() if k != "ms"} for t in outcome.trace],
        "status": best.status if best else None,
        "solution": best.solution.model_dump() if best else None,
        "critique": best.critique.model_dump() if best and best.critique else None,
        "curriculum": best.curriculum.status if best and best.curriculum else None,
        "defects": best.defects if best else None,
        "hints": [h.model_dump() for h in outcome.hints],
        "formalization": outcome.formalization.model_dump() if outcome.formalization else None,
    }


def request_log(provider: ScriptedProvider) -> list[dict[str, Any]]:
    return [{"schema": r.schema_name, "thinking": r.thinking, "max_tokens": r.max_tokens, "timeout": r.timeout_seconds,
             "temperature": r.temperature, "messages": [m.model_dump(mode="json") for m in r.messages]}
            for r in provider.requests]


def script_rich_scenario(provider: ScriptedProvider) -> None:
    """Transport retry + JSON repair in attempt 1, an examiner error, then a revised attempt 2 whose examiner is
    unavailable (two tries, each a reply and its repair, all unusable)."""
    provider.critique_reply = None
    provider.push(FORMAL_REPLY)
    provider.push(ProviderError("server_error", "502 from upstream", status=502))  # transport retry
    provider.push('{"solved": true}')                                               # schema-invalid → repair
    provider.push(GOOD)                                                             # repair answer: valid
    provider.push(critique(("", 1, "error", "Bước 1 sai dấu.")))                     # examiner: error
    provider.push(GOOD_2)                                                           # revision (thinking)
    for _ in range(4):
        provider.push("not json at all")                                            # examiner unavailable


async def solve(c: Container) -> SolveOutcome:
    return await orchestrator(c).run_solve(SolveInput("Giải $x^2-5x+6=0$.", ["algebra"], None))


# --- 1. the diagnostic entry point -------------------------------------------------------------------------------

def test_the_script_does_no_work_at_import_time() -> None:
    """Top level: docstring, imports, constants, definitions and one `__main__` guard. Nothing else."""
    tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
    guards = []
    for node in tree.body:
        if isinstance(node, ast.Expr):
            assert isinstance(node.value, ast.Constant) and node is tree.body[0], ast.dump(node)  # the docstring
        elif isinstance(node, ast.If):
            guards.append(node)
        else:
            assert isinstance(node, ast.Import | ast.ImportFrom | ast.Assign | ast.AnnAssign | ast.FunctionDef
                              | ast.AsyncFunctionDef), ast.dump(node)
    assert len(guards) == 1 and ast.unparse(guards[0].test) == "__name__ == '__main__'"
    imported = {a.name.split(".")[0] for n in tree.body if isinstance(n, ast.Import | ast.ImportFrom)
                for a in n.names} | {n.module.split(".")[0] for n in tree.body if isinstance(n, ast.ImportFrom)
                                     and n.module}
    assert "app" not in imported, "app modules are imported inside diagnose(), never at import time"


def _run_as_mp_main(path: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Execute a file the way a spawn/forkserver child imports the parent's main module (runpy, "__mp_main__";
    CPython multiprocessing.spawn._fixup_main_from_path), with every way into a solve booby-trapped."""
    started: list[str] = []

    def trap(name: str) -> Any:
        def boom(*args: Any, **kwargs: Any) -> Any:
            for a in args:
                if hasattr(a, "close"):
                    a.close()  # an un-awaited coroutine passed to asyncio.run
            started.append(name)
            raise RuntimeError(f"{name} called during import")
        return boom

    import asyncio as aio

    import app.container
    import app.workers.solve_job
    monkeypatch.setattr(aio, "run", trap("asyncio.run"))
    monkeypatch.setattr(app.container, "build_container", trap("build_container"))
    monkeypatch.setattr(app.workers.solve_job, "build_orchestrator", trap("build_orchestrator"))
    monkeypatch.setattr(sys, "argv", [str(path), "--item", "hcm-2025-thuong/2b", "--live"])
    try:
        runpy.run_path(str(path), run_name="__mp_main__")
    except (RuntimeError, SystemExit):
        pass
    return started


def test_re_importing_the_script_as_mp_main_starts_nothing(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    assert _run_as_mp_main(SCRIPT, monkeypatch) == []
    # Negative control: the same file without its guard starts a solve on import (the 2026-11-27 defect).
    assert _run_as_mp_main(unguarded_copy(tmp_path), monkeypatch) == ["asyncio.run"]


DRIVER = """
import asyncio, json, sys, __main__
script = sys.argv[1]
sys.argv = [script, "--item", "hcm-2025-thuong/2b"]   # no --live: even a re-run main() only prints a dry run
__main__.__file__ = script                           # the check sandbox now treats the script as the main module
from app.tools.sandbox import run_check
payload = {"variables": ["x"], "expression": "x+1", "relations": ["x=1"], "expected": "2"}
result = asyncio.run(run_check("value", payload, 60))
print("CHECK_RESULT " + json.dumps(result))
"""


def _sandbox_reimport(script: Path) -> str:
    """Run one real tool check from a process whose main module is `script`: the sandbox's forkserver child
    re-imports it as "__mp_main__", exactly as in the 2026-11-27 run. Network: SoCLaaS and proxies point at a dead
    local port, so nothing could leave the machine."""
    # PYTHONUNBUFFERED: a sandbox child exits with os._exit, which would drop buffered output of a re-run main().
    env = {**os.environ, "PYTHONPATH": str(API_DIR), "PYTHONUNBUFFERED": "1", "SOCLAAS_BASE_URL": "http://127.0.0.1:9/v1",
           "SOCLAAS_API_KEY": "offline-test-key", "HTTPS_PROXY": "http://127.0.0.1:9",
           "HTTP_PROXY": "http://127.0.0.1:9", "NO_PROXY": "127.0.0.1,localhost"}
    done = subprocess.run([sys.executable, "-c", DRIVER, str(script)], cwd=API_DIR, env=env, capture_output=True,
                          text=True, timeout=180)
    return done.stdout + done.stderr


def test_the_real_check_sandbox_re_import_starts_nothing(tmp_path: Path) -> None:
    output = _sandbox_reimport(SCRIPT)
    result = json.loads(output.split("CHECK_RESULT ", 1)[1].splitlines()[0])
    assert result["ok"] and result["result"]["outcome"] == "confirmed", output
    assert "DRY RUN" not in output  # the script's main() never ran in the child
    # Negative control: without the guard, the child process runs the script's main() inside the check.
    assert "DRY RUN" in _sandbox_reimport(unguarded_copy(tmp_path))


def test_without_live_the_script_builds_nothing(monkeypatch: pytest.MonkeyPatch,
                                                capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.syspath_prepend(str(SCRIPT.parent))
    import diagnose_solve

    import app.container
    monkeypatch.setattr(app.container, "build_container", lambda *a, **k: pytest.fail("container built"))
    assert diagnose_solve.main(["--item", "hcm-2025-thuong/2b"]) == 0
    assert "DRY RUN" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="held-out test split"):
        diagnose_solve.main(["--item", "thainguyen-2022-chuyen/2", "--live"])


# --- 2. evidence: provider calls, format rounds, transport retries ---------------------------------------------

class Small(BaseModel):
    answer: int


async def _structured(c: Container) -> Small:
    assert c.gateway is not None
    result = await c.gateway.structured(tier="fast", ctx=CallContext("probe", None, None), output=Small,
                                        max_tokens=200, schema_name="small", max_retries=0,
                                        messages=[ChatMessage(role="user", content="Answer.")])
    return result.value


def truncated_reply(request: ChatRequest) -> ChatResult:
    return ChatResult(content='{"answer": 12', model=request.model, finish_reason="length",
                      usage=Usage(prompt_tokens=100, completion_tokens=200), latency_ms=5)


async def test_valid_invalid_truncated_and_failed_replies_are_distinguishable(
        container: Container, provider: ScriptedProvider, tmp_path: Path, _no_network: list[Any]) -> None:
    path = tmp_path / "e.jsonl"
    with evidence.recording(evidence.Recorder(path, "r1")):
        provider.push('{"answer": 5}')
        assert (await _structured(container)).answer == 5
        provider.push('{"answer": "five"}')
        provider.push('{"answer": 6}')
        assert (await _structured(container)).answer == 6
        provider.push(truncated_reply)
        with pytest.raises(InvalidModelOutput):
            await _structured(container)
        provider.push(ProviderError("server_error", "503", status=503))
        provider.push(ProviderError("server_error", "503", status=503))
        with pytest.raises(ModelCallFailed):
            await _structured(container)
    records = read(path)
    calls = spans(records, "structured_call")
    assert [c["outcome"] for c in calls] == ["valid", "valid", "truncated", "provider_failed"]
    rounds = [children(records, c["id"], "format_round") for c in calls]
    assert [[r["outcome"] for r in rs] for rs in rounds] == [
        ["valid"], ["schema_invalid", "valid"], ["truncated"], ["provider_failed"]]
    invalid = rounds[1][0]
    assert invalid["returned_content"]["text"] == '{"answer": "five"}' and not invalid["is_repair"]
    assert invalid["parse_errors"][0]["path"] == "answer" and invalid["parse_errors"][0]["type"] == "int_parsing"
    assert rounds[1][1]["is_repair"] and rounds[1][1]["round"] == 1
    trunc = rounds[2][0]
    assert trunc["provider_truncated"] and trunc["finish_reason"] == "length"
    assert trunc["returned_content"]["capture_truncated"] is False and trunc["parse_errors"][0]["type"] == "json_decode"
    failed = children(records, rounds[3][0]["id"], "provider_call")
    assert [(p["transport_attempt"], p["outcome"], p["http_status"]) for p in failed] == [
        (1, "provider_server_error", 503), (2, "provider_server_error", 503)]
    assert all(p["ledger_call_id"] and p["reserved_sgd"] and p["ledger_charged_sgd"] for p in failed)
    retry_events = [e for e in points(records, "transport_retry") if e["parent_id"] == rounds[3][0]["id"]]
    assert [(e["after_attempt"], e["reason"]) for e in retry_events] == [(1, "quick_retry")]
    assert len(points(records, "transport_give_up")) == 1
    assert _no_network == []


async def test_capture_truncation_is_marked_separately_from_provider_truncation(
        container: Container, provider: ScriptedProvider, tmp_path: Path) -> None:
    path = tmp_path / "e.jsonl"
    long_valid = json.dumps({"answer": 7, "padding": "x" * 500})
    with evidence.recording(evidence.Recorder(path, "r2", max_text_chars=60)):
        provider.push(long_valid)
        assert (await _structured(container)).answer == 7
    (round_,) = spans(read(path), "format_round")
    content = round_["returned_content"]
    assert content["capture_truncated"] is True and content["chars_total"] == len(long_valid)
    assert len(content["text"]) == 60 and round_["provider_truncated"] is False and round_["outcome"] == "valid"


# --- 3. evidence: solver attempts, examiner linkage, editor -----------------------------------------------------

async def test_attempts_repairs_retries_and_examiners_are_linked_correctly(
        container: Container, provider: ScriptedProvider, tmp_path: Path, _no_network: list[Any]) -> None:
    script_rich_scenario(provider)
    path = tmp_path / "e.jsonl"
    with evidence.recording(evidence.Recorder(path, "r3")):
        outcome = await solve(container)
    assert outcome.best is not None and outcome.best.status == "VERIFIED"
    records = read(path)
    (run,) = spans(records, "solve_run")
    attempts = children(records, run["id"], "solve_attempt")
    assert [(a["index"], a["stage"], a["thinking"], a["outcome"]) for a in attempts] == [
        (1, "solve", False, "solution"), (2, "revise", True, "solution")]
    first, second = attempts
    assert first["solution_digest"] != second["solution_digest"]
    assert first["verification"]["status"] == "VERIFIED" and first["curriculum"]["status"] == "COMPLIANT"
    assert any("Bước 1 sai dấu" in f for f in first["revision_feedback"]) and first["escalate_next"] is True

    # Attempt 1: one structured call, its first reply after a transport retry, then one JSON repair.
    (call,) = children(records, first["id"], "structured_call")
    round0, round1 = children(records, call["id"], "format_round")
    assert round0["outcome"] == "schema_invalid" and round0["transport_attempts"] == 2
    assert [p["outcome"] for p in children(records, round0["id"], "provider_call")] == ["provider_server_error", "ok"]
    assert round1["is_repair"] and round1["outcome"] == "valid"
    assert [p["outcome"] for p in children(records, round1["id"], "provider_call")] == ["ok"]

    # Each examiner run sits under the attempt it judged and names the exact solution version it read.
    (exam1,) = children(records, first["id"], "examiner")
    (exam2,) = children(records, second["id"], "examiner")
    assert exam1["reviewed_solution_digest"] == first["solution_digest"] and exam1["outcome"] == "available"
    assert exam1["findings"]["issues"][0]["severity"] == "error"
    assert exam2["reviewed_solution_digest"] == second["solution_digest"] and exam2["outcome"] == "unavailable"
    exam2_calls = children(records, exam2["id"], "structured_call")
    assert [c["outcome"] for c in exam2_calls] == ["invalid_after_repairs", "invalid_after_repairs"]

    # The editor is linked to its input and output versions.
    (edit,) = spans(records, "edit")
    assert edit["parent_id"] == run["id"] and edit["input_solution_digest"] == second["solution_digest"]
    (edit_result,) = points(records, "edit_result")
    assert edit_result["input_solution_digest"] == second["solution_digest"] and edit_result["kept"] is True
    assert run["final_solution_digest"] == edit_result["output_solution_digest"]
    assert _no_network == []


async def test_capture_on_or_off_gives_the_same_decisions_and_outcome(
        container: Container, provider: ScriptedProvider, tmp_path: Path) -> None:
    script_rich_scenario(provider)
    plain = await solve(container)
    plain_requests = request_log(provider)
    provider.requests.clear()
    script_rich_scenario(provider)
    with evidence.recording(evidence.Recorder(tmp_path / "e.jsonl", "r4")) as recorder:
        recorded = await solve(container)
    assert recorder.records_written > 20 and not recorder.failed
    assert normalized(recorded) == normalized(plain)
    assert request_log(provider) == plain_requests


async def test_an_evidence_writing_failure_does_not_change_the_solve(
        container: Container, provider: ScriptedProvider, tmp_path: Path) -> None:
    script_rich_scenario(provider)
    plain = await solve(container)
    provider.requests.clear()
    script_rich_scenario(provider)
    blocker = tmp_path / "not-a-directory"
    blocker.write_text("x")
    with evidence.recording(evidence.Recorder(blocker / "e.jsonl", "r5")) as recorder:
        broken = await solve(container)
    assert recorder.failed and recorder.records_written == 0
    assert normalized(broken) == normalized(plain)


def test_hooks_are_inert_without_a_recorder_and_never_raise(tmp_path: Path) -> None:
    def explode() -> None:
        raise ZeroDivisionError

    assert not evidence.active()
    with evidence.span("x", lazy=explode) as span:  # lazy fields are not even evaluated
        span.set(more=explode)
    evidence.annotate(field=explode)
    evidence.emit("y", field=explode)
    with evidence.recording(evidence.Recorder(tmp_path / "e.jsonl", "r6")) as recorder:
        with evidence.span("x") as span:
            span.set(bad=explode)  # a failing capture disables the recorder instead of raising
    assert recorder.failed


async def test_artifacts_exclude_secrets_hidden_reasoning_and_prompts(
        container: Container, provider: ScriptedProvider, tmp_path: Path) -> None:
    secret = "sk-live-TOPSECRET-123456"
    provider.push("<think>private chain of thought about the answer</think>" + FORMAL_REPLY)
    leaky = json.loads(GOOD)
    leaky["parts"][0]["steps"] = [f"Bước 1 (key {secret})."]
    provider.push(json.dumps(leaky, ensure_ascii=False))
    path = tmp_path / "secure" / "e.jsonl"
    with evidence.recording(evidence.Recorder(path, "r7", secrets=[secret])):
        await solve(container)
    text = path.read_text(encoding="utf-8")
    assert secret not in text and "[REDACTED]" in text
    assert "private chain of thought" not in text and '"think_blocks_removed": 1' in text
    for key in ("reasoning_content", "authorization", "api_key", "headers"):
        assert f'"{key}"' not in text
    assert "You convert Vietnamese secondary-school" not in text  # prompts are never captured
    assert stat.S_IMODE(path.stat().st_mode) == 0o600 and stat.S_IMODE(path.parent.stat().st_mode) == 0o700


# --- 4. the script end to end, offline --------------------------------------------------------------------------

def _patch_script(monkeypatch: pytest.MonkeyPatch, container: Container) -> Any:
    monkeypatch.syspath_prepend(str(SCRIPT.parent))
    import diagnose_solve

    import app.config
    import app.container
    monkeypatch.setattr(app.config, "get_settings", lambda: container.settings)
    monkeypatch.setattr(app.container, "build_container", lambda *a, **k: container)
    return diagnose_solve


async def test_the_script_records_a_full_run_offline(container: Container, provider: ScriptedProvider,
                                                     tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                     _no_network: list[Any]) -> None:
    diagnose_solve = _patch_script(monkeypatch, container)
    script_rich_scenario(provider)
    session = tmp_path / "session.json"
    args = diagnose_solve.parse_args(["--item", "hcm-2025-thuong/2b", "--live", "--out-dir", str(tmp_path),
                                      "--session", str(session)])
    assert args.max_text_chars == 200_000
    out, summary = await diagnose_solve.diagnose(args)
    records = read(out / "evidence.jsonl")
    (run,) = spans(records, "diagnostic_run")
    assert run["item"] == "hcm-2025-thuong/2b" and run["split"] == "dev"
    assert "solution cache (bypassed)" in run["stages_excluded"] and run["state"] == "done"
    assert run["models"] == {"fast_model": "fast-test", "reasoning_model": "reason-test"}
    (question,) = children(records, run["id"], "question")
    assert len(children(records, question["id"], "solve_run")) == 1
    (ledger,) = points(records, "ledger_rows")
    assert len(ledger["rows"]) == summary["ledger_calls"] == len(provider.requests)
    assert ledger["foreign_calls_during_run"] == [] and summary["foreign_calls_during_run"] == 0
    provider_calls = spans(records, "provider_call")
    assert {p["ledger_call_id"] for p in provider_calls} == {r["ledger_call_id"] for r in ledger["rows"]}
    # 2026-12-08 (verification.grounding): the scripted formalization (solve x^2 - 5x + 6 = 0) is a test shortcut that
    # does not belong to this item's problem (2x^2 - 7x + 4 = 0, compute A), so it is quarantined instead of
    # certifying the answer: UNVERIFIED, not VERIFIED. The recording checks of this test are unchanged.
    assert summary["status"] == "UNVERIFIED" and summary["evidence_capture_failed"] is None
    assert any("quarantined" in json.dumps(r, ensure_ascii=False) for r in records
               if r.get("kind") == "solve_run" and r.get("event") == "end")
    assert "run_error" not in summary and summary["ledger_open_reservations"] == 0
    # The guard saw every provider request of the run (retries, repairs, examiner, editor, hints included).
    guard = summary["spend_guard"]
    assert guard["requests_allowed"] == len(provider.requests) and guard["pending_count"] == 0
    assert guard["charged_this_run_sgd"] == summary["ledger_charged_sgd"]
    saved = json.loads(session.read_text(encoding="utf-8"))
    assert saved["cap_sgd"] == "1.50" and saved["max_runs"] == 4 and len(saved["runs"]) == 1
    assert saved["runs"][0]["outcome"] == "done" and saved["runs"][0]["ledger_sgd"] == summary["ledger_charged_sgd"]
    assert stat.S_IMODE(session.stat().st_mode) == 0o600
    assert stat.S_IMODE(diagnose_solve.write_summary(out, summary).stat().st_mode) == 0o600
    assert _no_network == []


async def test_a_session_carries_spend_and_runs_across_processes(container: Container, provider: ScriptedProvider,
                                                                 tmp_path: Path,
                                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    diagnose_solve = _patch_script(monkeypatch, container)
    session = tmp_path / "session.json"
    base = ["--item", "hcm-2025-thuong/2b", "--live", "--out-dir", str(tmp_path), "--session", str(session)]
    with pytest.raises(SystemExit, match="needs --session"):
        await diagnose_solve.diagnose(diagnose_solve.parse_args(base[:-2]))
    script_rich_scenario(provider)
    _, first = await diagnose_solve.diagnose(diagnose_solve.parse_args([*base, "--max-runs", "2"]))
    provider.requests.clear()
    script_rich_scenario(provider)
    _, second = await diagnose_solve.diagnose(diagnose_solve.parse_args(base))
    # The second run starts from what the first one cost on the ledger, and the session keeps its own limits.
    assert Decimal(second["session_prior_sgd"]) == Decimal(first["ledger_charged_sgd"]) > 0
    assert second["spend_guard"]["prior_sgd"] == second["session_prior_sgd"]
    with pytest.raises(SystemExit, match="run limit"):
        await diagnose_solve.diagnose(diagnose_solve.parse_args(base))
    assert len(json.loads(session.read_text(encoding="utf-8"))["runs"]) == 2  # a refused run is not registered
    low = tmp_path / "low.json"
    with pytest.raises(SystemExit, match="allowance left"):
        await diagnose_solve.diagnose(diagnose_solve.parse_args(
            [*base[:-1], str(low), "--session-cap-sgd", "0.10", "--min-start-sgd", "0.40"]))
    assert not low.exists()


async def test_the_guard_refuses_before_anything_is_reserved_or_sent(container: Container,
                                                                    provider: ScriptedProvider) -> None:
    provider.push(FORMAL_REPLY)
    provider.push(GOOD)
    guard = spend_guard.SpendGuard(Decimal("0.0001"))
    with spend_guard.guarding(guard), pytest.raises(spend_guard.SessionAllowanceExceeded):
        await solve(container)  # the formalizer is the first request; this stage has no budget handling
    assert provider.requests == [] and guard.requests == 0 and len(guard.refused) == 1
    assert guard.refused[0]["purpose"] == "formalize"
    async with container.db.sessionmaker() as db:
        assert (await db.execute(text("select count(*) from llm_calls"))).scalar_one() == 0


async def test_a_refused_examiner_is_treated_as_no_budget_and_the_solve_completes(
        container: Container, provider: ScriptedProvider) -> None:
    class NoExaminer(spend_guard.SpendGuard):
        def before_reserve(self, amount: Decimal, *, purpose: str, model: str) -> None:
            if purpose == "critique":
                self.refused.append({"purpose": purpose})
                raise spend_guard.SessionAllowanceExceeded()
            super().before_reserve(amount, purpose=purpose, model=model)

    provider.critique_reply = None  # any examiner request reaching the provider would consume the queue and fail
    provider.push(FORMAL_REPLY)
    provider.push(GOOD)
    guard = NoExaminer(Decimal("5"))
    with spend_guard.guarding(guard):
        outcome = await solve(container)
    assert outcome.best is not None and outcome.best.status == "VERIFIED" and outcome.best.critique is None
    assert not [r for r in provider.requests if r.schema_name == "critique"]
    assert guard.refused and guard.requests == len(provider.requests)
    assert [t.get("verdict") for t in outcome.trace if t["state"] == "critique"] == ["unavailable"]


async def test_pending_reservations_count_until_settled() -> None:
    guard = spend_guard.SpendGuard(Decimal("0.10"), prior_sgd=Decimal("0.02"))
    first, second = uuid.uuid4(), uuid.uuid4()
    guard.before_reserve(Decimal("0.05"), purpose="solve", model="m")
    guard.reserved(first, Decimal("0.05"))
    with pytest.raises(spend_guard.SessionAllowanceExceeded):  # 0.02 + 0.05 pending + 0.05 > 0.10
        guard.before_reserve(Decimal("0.05"), purpose="critique", model="m")
    guard.settled(first, Decimal("0.01"))
    guard.before_reserve(Decimal("0.05"), purpose="critique", model="m")  # 0.02 + 0.01 + 0.05 <= 0.10
    guard.reserved(second, Decimal("0.05"))
    guard.released(second)
    assert guard.remaining() == Decimal("0.07") and guard.snapshot()["requests_refused"] == 1
