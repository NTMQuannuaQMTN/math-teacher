"""SoCLaaS structured-output compatibility (2026-11-28).

SoCLaaS rejected `response_format: json_object` requests on engines locked to another structured-output backend
("Structured output processing only supports one backend per engine ... 'guidance' ... 'xgrammar'"). The Qwen models
now use `structured_output: "none"` in the model catalogue: no server-side structured-output parameter is sent, the
schema stays in the prompt, and every reply is still validated locally (with the same bounded JSON repair).

These tests drive the real gateway and the real SoCLaaS adapter over a mocked HTTP transport, so the request bodies
checked here are exactly what would go on the wire. No network.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic import BaseModel

from app.container import Container
from app.diagnostics import evidence, spend_guard
from app.diagnostics.evidence import BACKEND_CONFLICT_MARKER, failure_class, failure_counts
from app.providers.base import ChatMessage, ChatRequest, ProviderError
from app.providers.catalog import ModelCatalog
from app.providers.gateway import CallContext, InvalidModelOutput, LLMGateway
from app.providers.soclaas import SoclaasProvider

API_DIR = Path(__file__).resolve().parents[1]
CONFLICT = ("Structured output processing only supports one backend per engine. The engine is already using "
            "'guidance', but this request resolved to 'xgrammar'. Configure `structured_outputs_config.backend")


class Answer(BaseModel):
    answer: int


def catalog() -> ModelCatalog:
    pricing = {"currency": "SGD", "input_per_mtok": "1.00", "output_per_mtok": "4.00"}
    return ModelCatalog.model_validate({
        "models": [
            {"id": "qwen-none", "vision": True, "structured_output": "none", "max_output_tokens": 8000,
             "context_window": 65536, "pricing": pricing, "thinking_control": "chat_template_kwargs",
             "thinking_max_output_tokens": 12000, "thinking_timeout_seconds": 300},
            {"id": "other-json", "vision": False, "structured_output": "json_object", "max_output_tokens": 4000,
             "context_window": 65536, "pricing": pricing},
        ],
        "routing": {"ocr": "qwen-none", "fast": "other-json", "reasoning": "qwen-none"},
    })


def reply(content: str) -> httpx.Response:
    return httpx.Response(200, json={"model": "m", "choices": [{"message": {"content": content},
                                                                "finish_reason": "stop"}],
                                     "usage": {"prompt_tokens": 50, "completion_tokens": 10}})


def sse_error(message: str) -> httpx.Response:
    body = f"data: {json.dumps({'error': {'message': message}})}\n\n".encode()
    return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=body)


class Wire:
    """Mocked SoCLaaS: replies in order and records every request body."""

    def __init__(self, *replies: httpx.Response) -> None:
        self.replies = list(replies)
        self.bodies: list[dict[str, Any]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.bodies.append(json.loads(request.content))
        return self.replies.pop(0)


def gateway(container: Container, wire: Wire) -> LLMGateway:
    provider = SoclaasProvider("https://soclaas.test/v1", "sk-test-key", 5, transport=httpx.MockTransport(wire))
    return LLMGateway(container.settings, provider, catalog(), container.budget)


async def ask(g: LLMGateway, tier: str = "reasoning", thinking: bool | None = False) -> Answer:
    result = await g.structured(tier=tier, ctx=CallContext("solve", None, None), output=Answer, max_tokens=200,  # type: ignore[arg-type]
                                schema_name="answer", thinking=thinking, max_retries=0,
                                messages=[ChatMessage(role="system", content="Solve."),
                                          ChatMessage(role="user", content="1+1?")])
    return result.value


# --- outgoing request parameters -------------------------------------------------------------------------------

def test_the_payload_omits_response_format_only_for_mode_none() -> None:
    base = {"model": "m", "max_tokens": 10, "messages": [ChatMessage(role="user", content="x")],
            "response_schema": {"type": "object"}, "thinking": True}
    none = SoclaasProvider.build_payload(ChatRequest(**base, structured_mode="none"))  # type: ignore[arg-type]
    obj = SoclaasProvider.build_payload(ChatRequest(**base, structured_mode="json_object"))  # type: ignore[arg-type]
    schema = SoclaasProvider.build_payload(ChatRequest(**base, structured_mode="json_schema"))  # type: ignore[arg-type]
    assert "response_format" not in none  # omitted, not sent as null
    assert obj["response_format"] == {"type": "json_object"}
    assert schema["response_format"]["type"] == "json_schema"
    for payload in (none, obj, schema):  # reasoning switch and limits untouched
        assert payload["chat_template_kwargs"] == {"enable_thinking": True} and payload["max_tokens"] == 10


def test_the_catalogues_use_mode_none_for_the_qwen_models_only() -> None:
    example = json.loads((API_DIR / "config" / "models.example.json").read_text(encoding="utf-8"))
    assert {m["id"]: m["structured_output"] for m in example["models"]} == {"qwen3.8:27b": "none",
                                                                             "qwen3.6:35b": "none"}
    local = API_DIR / "config" / "models.json"  # the machine's own catalogue (gitignored)
    if not local.exists():
        pytest.skip("no local model catalogue")
    models = {m["id"]: m for m in json.loads(local.read_text(encoding="utf-8"))["models"]}
    assert models["qwen3.8:27b"]["structured_output"] == models["qwen3.6:35b"]["structured_output"] == "none"
    if "qwen3-vl:32b" in models:
        assert models["qwen3-vl:32b"]["structured_output"] == "json_object"  # unrouted model: unchanged


async def test_affected_and_unaffected_models_on_the_wire(container: Container) -> None:
    wire = Wire(reply('{"answer": 2}'), reply('{"answer": 2}'), reply('{"answer": 2}'))
    g = gateway(container, wire)
    assert (await ask(g, "reasoning")).answer == 2
    assert (await ask(g, "reasoning", thinking=True)).answer == 2
    assert (await ask(g, "fast", thinking=None)).answer == 2
    affected, affected_thinking, unaffected = wire.bodies
    assert "response_format" not in affected and "response_format" not in affected_thinking
    assert affected_thinking["chat_template_kwargs"] == {"enable_thinking": True}
    assert affected_thinking["max_tokens"] == 12000  # thinking output budget unchanged
    assert unaffected["response_format"] == {"type": "json_object"}
    # The schema instruction is still in the prompt, identically for both modes.
    assert affected["messages"] == unaffected["messages"]
    assert "Reply with one JSON object matching this JSON schema" in affected["messages"][0]["content"]
    assert '"answer"' in affected["messages"][0]["content"]


# --- local validation and bounded repair ------------------------------------------------------------------------

async def test_an_invalid_reply_gets_one_bounded_repair(container: Container) -> None:
    wire = Wire(reply("Sure! The answer is two."), reply('Here it is: {"answer": 2}'))
    assert (await ask(gateway(container, wire))).answer == 2  # prose around JSON is tolerated locally
    _first, repair = wire.bodies
    assert "response_format" not in repair
    assert repair["messages"][-2] == {"role": "assistant", "content": "Sure! The answer is two."}
    assert "did not match the required JSON schema" in repair["messages"][-1]["content"]

    wire = Wire(reply('{"answer": "two"}'), reply("still not json"), reply('{"answer": 2}'))
    with pytest.raises(InvalidModelOutput):
        await ask(gateway(container, wire))
    assert len(wire.bodies) == 2  # one reply + one repair, never more (max_repair_attempts = 1)


# --- backend conflicts versus unrelated failures ---------------------------------------------------------------

async def test_a_backend_conflict_is_told_apart_from_other_failures(container: Container, tmp_path: Path) -> None:
    path = tmp_path / "e.jsonl"
    with evidence.recording(evidence.Recorder(path, "compat")):
        for message in (CONFLICT, "upstream overloaded"):
            wire = Wire(sse_error(message), sse_error(message))
            with pytest.raises(Exception):
                await ask(gateway(container, wire))
        wire = Wire(reply('{"answer": 2}'))
        await ask(gateway(container, wire))
    assert failure_counts(path) == {"backend_conflict": 2, "provider_server_error": 2}
    assert failure_class("provider_server_error", f"SoCLaaS stream error: message={CONFLICT}") == "backend_conflict"
    assert failure_class("provider_server_error", "SoCLaaS error 503") == "provider_server_error"
    assert failure_class("provider_timeout", None) == "provider_timeout"
    assert failure_class("ok", None) is None
    assert BACKEND_CONFLICT_MARKER in CONFLICT


async def test_no_retry_beyond_the_existing_policy_for_any_server_error(container: Container) -> None:
    """The change adds no fallback or retries: a conflict gets exactly the transport retries it got before."""
    wire = Wire(sse_error(CONFLICT), sse_error(CONFLICT), reply('{"answer": 2}'))
    with pytest.raises(Exception):
        await ask(gateway(container, wire))
    assert len(wire.bodies) == 2  # first try + the one quick retry for an instant failure; the third reply unused


# --- spending guard ---------------------------------------------------------------------------------------------

async def test_the_session_guard_sees_every_request_on_the_wire(container: Container) -> None:
    wire = Wire(reply("no json"), reply('{"answer": 2}'), sse_error(CONFLICT), reply('{"answer": 3}'))
    guard = spend_guard.SpendGuard(Decimal("5"))
    with spend_guard.guarding(guard):
        await ask(gateway(container, wire))                  # reply + repair
        await ask(gateway(container, wire), thinking=None)   # failure + quick retry
    assert guard.requests == len(wire.bodies) == 4 and not guard.pending
    refusing = spend_guard.SpendGuard(Decimal("0.000001"))
    wire = Wire(reply('{"answer": 2}'))
    with spend_guard.guarding(refusing), pytest.raises(spend_guard.SessionAllowanceExceeded):
        await ask(gateway(container, wire))
    assert wire.bodies == []  # refused before anything was sent


def test_provider_error_message_keeps_the_conflict_text() -> None:
    error = ProviderError("server_error", f"SoCLaaS stream error: message={CONFLICT} (after no content)")
    assert error.retryable and failure_class("provider_server_error", str(error)) == "backend_conflict"
