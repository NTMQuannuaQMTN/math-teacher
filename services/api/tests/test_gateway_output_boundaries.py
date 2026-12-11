from __future__ import annotations

import json

import pytest

from app.container import Container
from app.providers.base import ChatResult, Usage
from app.providers.gateway import InvalidModelOutput, extract_json
from tests.conftest import ScriptedProvider
from tests.test_gateway import CTX, MSG, Answer


def test_fenced_answer_after_latex_preamble() -> None:
    reply = 'For the set $S={x}$, use the following answer.\n```json\n{"value": 7}\n```'
    assert extract_json(reply) == {"value": 7}


@pytest.mark.parametrize('reply', [
    '<think>unfinished reasoning and an example {"value": 7}',
    '```json\n{"value": 1}\n```\n```json\n{"value": 2}\n```',
    '```json\n{"outer": {"value": 1}\n```',
])
def test_incomplete_or_ambiguous_replies_are_not_guessed(reply: str) -> None:
    with pytest.raises(json.JSONDecodeError):
        extract_json(reply)


@pytest.mark.parametrize(('caller_timeout', 'expected'), [(40.0, 40.0), (600.0, 300.0), (None, 300.0)])
async def test_explicit_timeout_caps_thinking(container: Container, provider: ScriptedProvider,
                                             caller_timeout: float | None, expected: float) -> None:
    provider.push('{"value": 3}')
    await container.gateway.structured(tier='reasoning', ctx=CTX, messages=MSG, output=Answer,
                                       max_tokens=500, schema_name='answer', thinking=True,
                                       timeout_seconds=caller_timeout)
    assert provider.requests[0].timeout_seconds == expected


async def test_timeout_without_catalogue_thinking_timeout(container: Container, provider: ScriptedProvider) -> None:
    spec = container.gateway.catalog.for_tier('reasoning')
    spec.thinking_timeout_seconds = None
    provider.push('{"value": 3}')
    await container.gateway.structured(tier='reasoning', ctx=CTX, messages=MSG, output=Answer,
                                       max_tokens=500, schema_name='answer', thinking=True, timeout_seconds=40)
    assert provider.requests[0].timeout_seconds == 40


async def test_fenced_answer_avoids_a_paid_format_repair(container: Container, provider: ScriptedProvider) -> None:
    provider.push('Let $S={x}$.\n```json\n{"value": 7}\n```')
    result = await container.gateway.structured(tier='reasoning', ctx=CTX, messages=MSG, output=Answer,
                                                max_tokens=500, schema_name='answer')
    assert result.value.value == 7
    assert result.calls == 1 and len(provider.requests) == 1


async def test_repair_keeps_full_visible_reply_and_original_plain_limits(container: Container,
                                                                        provider: ScriptedProvider) -> None:
    visible = 'Invalid format but visible solution text: ' + 'x' * 6500 + 'END_OF_VISIBLE_REPLY'
    provider.push(visible)
    provider.push('{"value": 3}')
    result = await container.gateway.structured(tier='reasoning', ctx=CTX, messages=MSG, output=Answer,
                                                max_tokens=500, schema_name='answer', thinking=True,
                                                timeout_seconds=40)
    assert result.value.value == 3 and result.calls == 2
    repair = provider.requests[1]
    assert repair.thinking is False and repair.reasoning_effort is None
    assert repair.max_tokens == 500 and repair.timeout_seconds == 40
    assert repair.messages[-2].content == visible


async def test_truncated_incomplete_fence_is_not_completed(container: Container, provider: ScriptedProvider) -> None:
    provider.push(lambda request: ChatResult(content='Visible answer:\n```json\n{"value":\n```',
                                              model=request.model, finish_reason='length', latency_ms=1,
                                              usage=Usage(prompt_tokens=200, completion_tokens=50)))
    with pytest.raises(InvalidModelOutput) as exc:
        await container.gateway.structured(tier='reasoning', ctx=CTX, messages=MSG, output=Answer,
                                           max_tokens=500, schema_name='answer', thinking=True)
    assert exc.value.truncated is True
    assert len(provider.requests) == 1
