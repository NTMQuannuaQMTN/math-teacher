from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from app.api.v1.serialize import solution_out
from app.models import Solution
from app.solvers.service import presented, solution_hints
from app.tutoring.auxiliary import covered_presentation, proof_math_sources, unsupported_math
from tests.test_safe_abstention import row_for

SAVED = json.loads((Path(__file__).parent / "fixtures/auxiliary_consistency/saved-lessons.json").read_text())


@pytest.mark.parametrize("key", sorted(SAVED))
def test_saved_lessons_keep_proof_and_acceptance_and_raw_evidence(key: str) -> None:
    raw = copy.deepcopy(SAVED[key])
    original = copy.deepcopy(raw)
    view = presented(Solution(**raw))
    assert view.acceptance.record() == raw["result"]["acceptance"]
    assert view.verification_status == raw["verification_status"]
    assert view.curriculum_status == raw["curriculum_status"]
    assert view.result["solution"]["parts"] == raw["result"]["solution"]["parts"]
    assert raw == original
    if key == "dhsp-proof-first":
        assert view.result["solution"]["approach_vi"] == ""
        assert "\\frac{1}{a}" in raw["result"]["solution"]["approach_vi"]
    if key == "dhsp-current":
        assert all("x^2+y" not in hint["text_vi"] for hint in view.hints)
        assert any("x^2+y" in hint["text_vi"] for hint in raw["result"]["hints"])
    public = solution_out(Solution(**raw), 1, revealed=True, hints_revealed=10)
    assert public.hints_total == len(view.hints) == len(solution_hints(Solution(**raw)))
    assert len(public.hints) == len(view.hints)


def test_a_blocking_overview_finding_is_never_cleared_by_omission() -> None:
    raw = copy.deepcopy(SAVED["dhsp-proof-first"])
    raw["result"]["acceptance"].update(reason="blocking_findings", findings=["False overview identity"],
                                       unresolved="proof", message_vi="Proof withheld.")
    view = presented(Solution(**raw))
    assert view.acceptance.reason == "blocking_findings" and not view.trusted
    assert view.acceptance.findings == ("False overview identity",)
    assert view.hints == [] and view.result["solution"]["parts"] == []


@pytest.mark.parametrize("bad", [r"$\sqrt{x^2+y}$", r"$x=10$", r"$x=1$", r"$\frac{1}{a}=b$", "$x=y",
                                  r"\sqrt{x^2+y}", "$a$ = $b$"])
def test_new_relations_changed_signs_and_unclosed_math_are_unsupported(bad: str) -> None:
    source = {"parts": [{"steps": [r"$\sqrt{x^2-y}$ và $x=100$.", r"$\frac{z}{a}=b$."]}]}
    assert unsupported_math(bad, proof_math_sources(source))


def test_math_tokens_respect_boundaries_and_only_safe_notation_normalization() -> None:
    sources = proof_math_sources({"parts": [{"steps": [r"$ab=c$; $\left(\frac{a}{b}\right)=c$."]}]})
    assert unsupported_math("$b=c$", sources)
    assert not unsupported_math(r"$\left( \dfrac{a}{b} \right) = c$", sources)
    assert unsupported_math(r"$\frac{b}{a}=c$", sources)


def test_overview_or_other_hints_cannot_self_certify_an_invented_formula() -> None:
    bad = r"$x^2+y=9$"
    model = {"approach_vi": bad, "parts": [{"steps": ["$x^2-y=1$."]}]}
    hints = [{"level": "observation", "text_vi": bad}, {"level": "strategy", "text_vi": bad}]
    shown, kept = covered_presentation(model, hints)
    assert shown["approach_vi"] == "" and kept == []
    assert model["approach_vi"] == bad  # raw diagnostic evidence unchanged


def test_source_is_not_manufactured_across_step_boundaries() -> None:
    sources = proof_math_sources({"parts": [{"steps": ["$a+b$", "$=c$"]}]})
    assert unsupported_math("$a+b=c$", sources)


def test_supported_optional_math_is_kept_and_filtering_is_idempotent() -> None:
    model = {"approach_vi": "Dùng $x^2-y=1$.", "parts": [{"steps": ["Ta có $x^2-y=1$."]}]}
    hints = [{"level": "strategy", "text_vi": "Xét $x^2-y$."}]
    once = covered_presentation(model, hints)
    assert once == (model, hints)
    assert covered_presentation(*once) == once


def test_optional_filter_never_turns_an_unsolved_row_into_a_lesson() -> None:
    raw = copy.deepcopy(SAVED["dhsp-proof-first"]["result"])
    raw.pop("acceptance")
    raw["solution"]["solved"] = False
    raw["solution"]["unsolved_reason_vi"] = "Not solved."
    view = presented(row_for(raw))
    assert not view.trusted and view.hints == []


async def test_generated_hints_keep_existing_leak_and_curriculum_checks(container, provider) -> None:
    from app.curriculum.policy import load_policy
    from app.providers.gateway import CallContext
    from app.solvers.schemas import ModelSolution
    from app.tutoring.hints import generate_hints

    hints = {"hints": [
        {"level": "concept", "text_vi": "Em hãy đọc kỹ giả thiết."},
        {"level": "observation", "text_vi": r"Xét $\sqrt{x^2-y}$."},
        {"level": "observation", "text_vi": r"Xét $\sqrt{x^2+y}$."},
        {"level": "key_step", "text_vi": "Vậy $x=2$."},
        {"level": "strategy", "text_vi": "Em hãy dùng đạo hàm để tìm cực trị."},
    ]}
    raw = json.dumps(hints, ensure_ascii=False)
    provider.hints_reply = raw
    lesson = ModelSolution.model_validate({
        "solved": True, "unsolved_reason_vi": None, "approach_vi": "UNREVIEWED_OVERVIEW_SENTINEL", "techniques": [],
        "parts": [{"label": "", "answer_kind": "value", "steps": [r"Xét $\sqrt{x^2-y}$."],
                   "final_answer_latex": "$2$", "machine_answer": {"value": "2", "solutions": None, "point": None}}],
    })
    result = await generate_hints(container.gateway, CallContext("hints", None), "Đề bài.",
                                  lesson, ["algebra"], load_policy())
    assert [hint.text_vi for hint in result.hints] == [hints["hints"][0]["text_vi"], hints["hints"][1]["text_vi"]]
    assert result.dropped == 3
    assert provider.hints_reply == raw
    assert all("UNREVIEWED_OVERVIEW_SENTINEL" not in str(request.messages) for request in provider.requests)
    # An answer-leak retry remains allowed by the existing policy; unsupported math adds no retry of its own.
    assert all(request.schema_name == "hints" for request in provider.requests)
    assert len(provider.requests) == 2


def test_recorded_fixture_hints_survive_every_hint_filter() -> None:
    """The LLM_PROVIDER=fixture hints (Playwright E2E expects all 3) must pass the leak and
    proof-coverage filters; otherwise the E2E silently drops to fewer hints, as after the coverage guard landed."""
    from app.solvers.schemas import Hint, ModelSolution
    from app.tutoring.auxiliary import covered_hints
    from app.tutoring.hints import find_leaks

    fixtures = Path(__file__).parent / "fixtures/llm"
    solution = ModelSolution.model_validate_json((fixtures / "solution.json").read_text())
    hints = [Hint.model_validate(h) for h in json.loads((fixtures / "hints.json").read_text())["hints"]]
    assert len(hints) == 3
    assert find_leaks(hints, solution) == {}
    sources = proof_math_sources(solution.model_dump())
    assert [unsupported_math(h.text_vi, sources) for h in hints] == [(), (), ()]
    assert len(covered_hints([h.model_dump() for h in hints], sources)) == 3
