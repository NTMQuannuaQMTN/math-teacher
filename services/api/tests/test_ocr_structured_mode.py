"""OCR after the structured-output change (2026-11-28): the `ocr` tier routes to qwen3.8:27b, whose catalogue entry is
now `structured_output: "none"`, so OCR requests no longer send `response_format`.

Offline: the real OCR engine, gateway and SoCLaaS adapter over a mocked HTTP transport, with the catalogue that was
live on 2026-11-28 (tests/fixtures/four_topic_replay/catalog.json). The page image is the SYNTHETIC exam page and the
replies are the recorded model outputs for it (tests/fixtures/ocr/recorded). This shows the request shape and that
such replies still parse; it does not show that the model transcribes real photos as well without JSON mode.
"""

from __future__ import annotations

import base64
import hashlib
import json
from typing import Any

import httpx
import pytest

from app.container import Container
from app.ocr.engine import OCR_MAX_OUTPUT_TOKENS, LlmPageOcr, PageInput
from app.providers.gateway import CallContext, InvalidModelOutput, LLMGateway
from app.providers.soclaas import SoclaasProvider
from tests.conftest import FIXTURES
from tests.replay import replay_catalog

PAGE = (FIXTURES / "ocr" / "images" / "synthetic_page1.png").read_bytes()
RECORDED = (FIXTURES / "ocr" / "recorded" / "synthetic_page1.json").read_text(encoding="utf-8")


class Wire:
    def __init__(self, *contents: str) -> None:
        self.contents = list(contents)
        self.bodies: list[dict[str, Any]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.bodies.append(json.loads(request.content))
        return httpx.Response(200, json={"model": "qwen3.8:27b", "choices": [
            {"message": {"content": self.contents.pop(0)}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 2500, "completion_tokens": 700}})


def engine(container: Container, wire: Wire) -> LlmPageOcr:
    provider = SoclaasProvider("https://soclaas.test/v1", "sk-test-key", 5, transport=httpx.MockTransport(wire))
    return LlmPageOcr(LLMGateway(container.settings, provider, replay_catalog(), container.budget))


def page() -> PageInput:
    return PageInput(page_number=1, page_count=2, data=PAGE, mime_type="image/png", width=850, height=1100,
                     sha256=hashlib.sha256(PAGE).hexdigest())


@pytest.mark.parametrize("wrap", ["bare", "fenced", "prose"])
async def test_ocr_request_has_no_response_format_and_the_reply_parses(container: Container, wrap: str) -> None:
    content = {"bare": RECORDED, "fenced": f"```json\n{RECORDED}\n```",
               "prose": f"Đây là kết quả:\n{RECORDED}\nHết."}[wrap]
    wire = Wire(content)
    outcome = await engine(container, wire).extract(page(), CallContext("ocr", None, None))
    body = wire.bodies[0]
    assert body["model"] == "qwen3.8:27b" and "response_format" not in body  # omitted, not null
    assert body["max_tokens"] == OCR_MAX_OUTPUT_TOKENS
    assert "Reply with one JSON object matching this JSON schema" in body["messages"][0]["content"]
    image = next(p for p in body["messages"][1]["content"] if p["type"] == "image_url")
    assert image["image_url"]["url"] == "data:image/png;base64," + base64.b64encode(PAGE).decode()
    expected = json.loads(RECORDED)
    assert [i.number for i in outcome.page.items] == [i["number"] for i in expected["items"]]
    assert outcome.page.items[1].stem == expected["items"][1]["stem"]


async def test_an_unparseable_ocr_reply_gets_the_one_bounded_repair(container: Container) -> None:
    wire = Wire("Tôi không đọc được trang này.", RECORDED)
    outcome = await engine(container, wire).extract(page(), CallContext("ocr", None, None))
    assert len(wire.bodies) == 2 and "response_format" not in wire.bodies[1]
    assert outcome.page.items
    wire = Wire("không phải JSON", "vẫn không phải JSON", RECORDED)
    with pytest.raises(InvalidModelOutput):
        await engine(container, wire).extract(page(), CallContext("ocr", None, None))
    assert len(wire.bodies) == 2
