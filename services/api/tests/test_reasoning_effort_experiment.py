"""EXPERIMENT tooling for the 2026-11-29 reasoning-effort comparison (unspecified vs `medium`), fully offline.

1. The wire: the real gateway and the real SoCLaaS adapter over a mocked HTTP transport. Unset effort sends no field;
   `medium` is sent as the top-level `reasoning_effort` field on the reasoning-ON round only; the JSON repair, plain
   calls and calls without a thinking flag never carry it; a 400 is a visible `bad_request` failure; the reply's field
   names and usage numbers are recorded (never content), so an effective-effort field would be seen.
2. The diagnostic script: two offline arms differ only in that field; every other request and payload is identical;
   the spend guard covers every call; acceptance is unchanged; a rejected effort is reported and exits with code 2.
3. The experiment driver: frozen order, no diverged sessions, stop after a rejection, test/exposed items refused,
   unmatched or invalid pairs never reported as paired.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic import BaseModel

from app.container import Container
from app.diagnostics import evidence
from app.providers.base import ChatMessage, ChatRequest, ProviderError
from app.providers.gateway import CallContext, LLMGateway, ModelCallFailed
from app.providers.soclaas import SoclaasProvider
from tests.conftest import ScriptedProvider
from tests.test_diagnostics_evidence import GOOD_2, _patch_script, script_rich_scenario
from tests.test_solving import FORMAL_REPLY, GOOD, critique
from tests.test_structured_mode_compat import catalog as wire_catalog
from tests.test_thinking_temperature_experiment import _load

API_DIR = Path(__file__).resolve().parents[1]
experiment = _load("reasoning_effort_experiment", API_DIR / "scripts" / "reasoning_effort_experiment.py")


class Answer(BaseModel):
    answer: int


def sse(content: str, *, extra: dict[str, Any] | None = None, finish: str = "stop") -> httpx.Response:
    chunks = [{"model": "m", "choices": [{"index": 0, "delta": {"content": content}}]},
              {"model": "m", "choices": [{"index": 0, "delta": {}, "finish_reason": finish}],
               "usage": {"prompt_tokens": 50, "completion_tokens": 10,
                         "completion_tokens_details": {"reasoning_tokens": 7}}, **(extra or {})}]
    body = "".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n"
    return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=body.encode())


class Wire:
    def __init__(self, *replies: httpx.Response) -> None:
        self.replies = list(replies)
        self.bodies: list[dict[str, Any]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.bodies.append(json.loads(request.content))
        return self.replies.pop(0)


def wire_gateway(container: Container, wire: Wire, effort: str | None) -> LLMGateway:
    provider = SoclaasProvider("https://soclaas.test/v1", "sk-test-key", 5, transport=httpx.MockTransport(wire))
    cat = wire_catalog()
    cat = cat.model_copy(update={"models": [m.model_copy(update={"thinking_reasoning_effort": effort})
                                            if m.id == "qwen-none" else m for m in cat.models]})
    return LLMGateway(container.settings, provider, cat, container.budget)


async def ask(g: LLMGateway, thinking: bool | None) -> Answer:
    result = await g.structured(tier="reasoning", ctx=CallContext("solve", None, None), output=Answer,
                                max_tokens=200, schema_name="answer", thinking=thinking, max_retries=0,
                                temperature=0.2, messages=[ChatMessage(role="system", content="Solve."),
                                                           ChatMessage(role="user", content="1+1?")])
    return result.value


# --- 1. the wire --------------------------------------------------------------------------------------------------

def test_the_payload_carries_effort_only_when_set() -> None:
    base: dict[str, Any] = {"model": "m", "max_tokens": 10, "messages": [ChatMessage(role="user", content="x")],
                            "thinking": True}
    unset = SoclaasProvider.build_payload(ChatRequest(**base))
    medium = SoclaasProvider.build_payload(ChatRequest(**base, reasoning_effort="medium"))
    assert "reasoning_effort" not in unset and "reasoning" not in unset  # genuinely omitted, not null
    assert medium.pop("reasoning_effort") == "medium" and "reasoning" not in medium  # one field, no conflicting object
    assert medium == unset
    with pytest.raises(ValueError):
        ChatRequest(**base, reasoning_effort="maximum")


async def test_on_the_wire_only_the_reasoning_round_differs(container: Container) -> None:
    bodies = {}
    for effort in (None, "medium"):
        wire = Wire(sse("not json"), sse('{"answer": 2}'))  # reasoning round invalid -> JSON repair (no reasoning)
        assert (await ask(wire_gateway(container, wire, effort), thinking=True)).answer == 2
        bodies[effort] = wire.bodies
    unset, medium = bodies[None], bodies["medium"]
    assert medium[0]["reasoning_effort"] == "medium"
    assert medium[0]["chat_template_kwargs"] == {"enable_thinking": True}
    assert all("reasoning_effort" not in b for b in unset)
    assert "reasoning_effort" not in medium[1] and medium[1]["chat_template_kwargs"] == {"enable_thinking": False}
    assert [{k: v for k, v in b.items() if k != "reasoning_effort"} for b in medium] == unset
    assert medium[0]["temperature"] == unset[0]["temperature"] == 0.2  # no temperature change


@pytest.mark.parametrize("thinking", [False, None])
async def test_plain_calls_never_carry_effort(container: Container, thinking: bool | None) -> None:
    wire = Wire(sse('{"answer": 2}'))
    await ask(wire_gateway(container, wire, "medium"), thinking=thinking)
    assert "reasoning_effort" not in wire.bodies[0]
    assert wire.bodies[0].get("chat_template_kwargs") == ({"enable_thinking": False} if thinking is False else None)


async def test_a_rejected_effort_is_a_visible_bad_request(container: Container, tmp_path: Path) -> None:
    wire = Wire(httpx.Response(400, json={"error": {"message": "unsupported parameter: reasoning_effort"}}))
    recorder = evidence.Recorder(tmp_path / "e.jsonl", "t")
    with evidence.recording(recorder), pytest.raises(ModelCallFailed) as failed:
        await ask(wire_gateway(container, wire, "medium"), thinking=True)
    assert failed.value.kind == "bad_request" and not failed.value.retryable and len(wire.bodies) == 1
    sys.path.insert(0, str(API_DIR / "scripts"))
    import diagnose_solve
    check = diagnose_solve.effort_check(tmp_path / "e.jsonl", "medium")
    assert check["rejected_rounds"] == 1 and check["valid_for_requested_effort"] is False
    assert diagnose_solve.exit_code({"effort_check": check}) == 2


async def test_reply_field_names_show_whether_an_effective_effort_is_reported(container: Container,
                                                                              tmp_path: Path) -> None:
    sys.path.insert(0, str(API_DIR / "scripts"))
    import diagnose_solve
    for name, extra, expected in (("plain", None, "unknown"),
                                  ("echo", {"reasoning_effort": "medium"}, ["chunk.reasoning_effort"])):
        wire = Wire(sse('{"answer": 2}', extra=extra))
        recorder = evidence.Recorder(tmp_path / f"{name}.jsonl", name)
        with evidence.recording(recorder):
            await ask(wire_gateway(container, wire, "medium"), thinking=True)
        check = diagnose_solve.effort_check(tmp_path / f"{name}.jsonl", "medium")
        assert check["effective_effort_reported"] == expected
        assert "usage.completion_tokens_details.reasoning_tokens" not in check["usage_keys_seen"]
        assert "completion_tokens_details.reasoning_tokens" in check["usage_keys_seen"]
        text = (tmp_path / f"{name}.jsonl").read_text(encoding="utf-8")
        assert "sk-test-key" not in text and '"reasoning_content"' not in text


# --- 2. the diagnostic script --------------------------------------------------------------------------------------

async def _arm(diagnose_solve: Any, provider: ScriptedProvider, tmp_path: Path, name: str, effort: str | None,
               scenario: Any = script_rich_scenario) -> tuple[dict[str, Any], list[ChatRequest]]:
    provider.requests.clear()
    scenario(provider)
    argv = ["--item", "hcm-2025-thuong/2b", "--live", "--out-dir", str(tmp_path / name),
            "--session", str(tmp_path / f"{name}.json")]
    if effort:
        argv += ["--reasoning-effort", effort]
    out, summary = await diagnose_solve.diagnose(diagnose_solve.parse_args(argv))
    return json.loads(diagnose_solve.write_summary(out, summary).read_text(encoding="utf-8")), list(provider.requests)


async def test_the_arms_differ_only_in_effort_on_reasoning_rounds(
        container: Container, provider: ScriptedProvider, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    diagnose_solve = _patch_script(monkeypatch, container)
    assert container.gateway is not None
    original = container.gateway.catalog
    summary_a, requests_a = await _arm(diagnose_solve, provider, tmp_path, "A", None)
    container.gateway.catalog = original
    summary_b, requests_b = await _arm(diagnose_solve, provider, tmp_path, "B", "medium")
    assert original.spec("reason-test").thinking_reasoning_effort is None  # the loaded catalogue was copied

    assert len(requests_a) == len(requests_b)
    thinking = [i for i, r in enumerate(requests_b) if r.thinking is True]
    assert thinking
    for i, (a, b) in enumerate(zip(requests_a, requests_b, strict=True)):
        assert a.reasoning_effort is None
        assert b.reasoning_effort == ("medium" if i in thinking else None)
        pa, pb = SoclaasProvider.build_payload(a), SoclaasProvider.build_payload(b)
        if i in thinking:
            assert pb.pop("reasoning_effort") == "medium"
        assert pa == pb  # identical outgoing payloads otherwise (messages, temperature, limits, thinking flag)

    assert summary_a["effort_check"]["thinking_rounds_sent"] == [None] * len(thinking)
    assert summary_a["effort_check"]["requested"] is None and summary_a["reasoning_effort_override"] is None
    check_b = summary_b["effort_check"]
    assert check_b["thinking_rounds_sent"] == ["medium"] * len(thinking) and check_b["valid_for_requested_effort"]
    assert check_b["non_thinking_rounds_with_effort"] == 0 and check_b["effective_effort_reported"] == "unknown"
    for summary, requests in ((summary_a, requests_a), (summary_b, requests_b)):
        guard = summary["spend_guard"]
        assert guard["requests_allowed"] == len(requests) == summary["ledger_calls"] and guard["pending_count"] == 0
        assert diagnose_solve.exit_code(summary) == 0
    assert summary_a["acceptance"] == summary_b["acceptance"]  # acceptance decision unchanged
    assert summary_a["sent_temperatures"]["other_round_temperatures"] == \
        summary_b["sent_temperatures"]["other_round_temperatures"]
    fa, fb = summary_a["config_fingerprint"], summary_b["config_fingerprint"]
    assert fa["catalogue_sha256"] != fb["catalogue_sha256"]
    for key in ("catalogue_sha256_without_experiment_fields", "settings_sha256", "app_code_sha256"):
        assert fa[key] == fb[key]
    session_b = json.loads((tmp_path / "B.json").read_text(encoding="utf-8"))
    assert session_b["runs"][0]["reasoning_effort"] == "medium"


def rejected_scenario(provider: ScriptedProvider) -> None:
    """As the rich scenario, but the reasoning revision is refused with a 400."""
    provider.critique_reply = None
    provider.push(FORMAL_REPLY)
    provider.push(GOOD)
    provider.push(critique(("", 1, "error", "Bước 1 sai dấu.")))
    provider.push(ProviderError("bad_request", "SoCLaaS rejected the request (400)", status=400))
    provider.push(GOOD_2)
    for _ in range(6):
        provider.push("not json at all")


async def test_a_rejected_effort_is_reported_not_relabelled(
        container: Container, provider: ScriptedProvider, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    diagnose_solve = _patch_script(monkeypatch, container)
    summary, requests = await _arm(diagnose_solve, provider, tmp_path, "B", "medium", rejected_scenario)
    check = summary["effort_check"]
    assert check["rejected_rounds"] == 1 and check["valid_for_requested_effort"] is False
    assert diagnose_solve.exit_code(summary) == 2
    assert summary["spend_guard"]["requests_allowed"] == len(requests)


# --- 3. the experiment driver --------------------------------------------------------------------------------------

def test_the_order_is_frozen() -> None:
    assert [(e["item"], e["arm"], e["reasoning_effort"]) for e in experiment.schedule()] == [
        ("hcm-2025-chuyen/3a", "A", None), ("hcm-2025-chuyen/3a", "B", "medium"),
        ("haiphong-2025-chuyen-dubi/5a", "B", "medium"), ("haiphong-2025-chuyen-dubi/5a", "A", None)]
    assert experiment.MAX_RUNS == 4 and experiment.SESSION_CAP_SGD == "1.50"


def test_next_run_refuses_divergence_and_stops_after_a_rejection() -> None:
    manifest = {"order": experiment.schedule()}
    run = {"run_id": "r1", "item": "hcm-2025-chuyen/3a", "reasoning_effort": None, "thinking_temperature": None}
    assert experiment.next_entry(manifest, {"runs": [run]})["position"] == 2
    with pytest.raises(SystemExit, match="does not match"):
        experiment.next_entry(manifest, {"runs": [{**run, "thinking_temperature": 0.6}]})
    with pytest.raises(SystemExit, match="does not match"):
        experiment.next_entry(manifest, {"runs": [{**run, "reasoning_effort": "medium"}]})
    second = {"run_id": "r2", "item": "hcm-2025-chuyen/3a", "reasoning_effort": "medium",
              "thinking_temperature": None, "effort_rejected": True}
    with pytest.raises(SystemExit, match="rejected reasoning_effort; experiment stopped"):
        experiment.next_entry(manifest, {"runs": [run, second]})


def test_freeze_refuses_test_and_exposed_items(tmp_path: Path) -> None:
    bench, splits, exposures = tmp_path / "b.jsonl", tmp_path / "s.json", tmp_path / "x.json"
    ids = [i for i, _ in experiment.DESIGN]
    bench.write_text("".join(json.dumps({"id": i, "problem_text": "p", "topic": "t"}) + "\n" for i in ids))
    splits.write_text(json.dumps({"items": {i: "dev" for i in ids}}))
    exposures.write_text(json.dumps({"exposures": []}))
    assert len(experiment.freeze(bench, splits, exposures)["items"]) == 2
    exposures.write_text(json.dumps({"exposures": [{"item": ids[1]}]}))
    with pytest.raises(SystemExit, match="exposed"):
        experiment.freeze(bench, splits, exposures)
    splits.write_text(json.dumps({"items": {ids[0]: "test", ids[1]: "dev"}}))
    with pytest.raises(SystemExit, match="test split"):
        experiment.freeze(bench, splits, exposures)


def _m(item: str, effort: str | None, **over: Any) -> dict[str, Any]:
    fp = {"catalogue_sha256_without_experiment_fields": "c", "settings_sha256": "s", "app_code_sha256": "a"}
    check = {"thinking_rounds_sent": [effort], "valid_for_requested_effort": effort is not None,
             "non_thinking_rounds_with_effort": 0}
    return {"run_id": f"{item}-{effort}", "item": item, "requested_reasoning_effort": effort, "input_sha256": "i",
            "config_fingerprint": fp, "effort_check": check, "other_round_temperatures": [0.0, 0.2],
            "sent_thinking_temperatures": [0.2], **over}


def test_only_valid_matching_pairs_are_paired() -> None:
    manifest = {"items": [{"id": x} for x in "pqrs"]}
    rejected = {"thinking_rounds_sent": ["medium"], "valid_for_requested_effort": False,
                "non_thinking_rounds_with_effort": 0}
    rows = {r["item"]: r for r in experiment.paired(manifest, [
        _m("p", None), _m("p", "medium"),
        _m("q", "medium"),
        _m("r", None), _m("r", "medium", effort_check=rejected),
        _m("s", None), _m("s", "medium", sent_thinking_temperatures=[0.6])])}
    assert rows["p"]["complete_pair"] is True
    assert rows["q"]["problems"] == ["missing arm"]
    assert rows["r"]["complete_pair"] is False and "rejected" in rows["r"]["problems"][0]
    assert rows["s"]["problems"] == ["temperatures differ"]
