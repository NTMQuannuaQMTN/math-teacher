"""Chain context in equality notes (2026-12-01): a failed INTERMEDIATE link is told apart from the chain's endpoints and
from the final answer, and the endpoints are assessed SEPARATELY and conservatively.

Reproduced risk (frozen OFF/ON comparison, G8 notes ON, repetition 1; fixtures/chain_context_2026_12_01): the notes
refuted the links "ab+bc+ca+b^2 = b(a+b)+c(b+c)" and "b(a+b)+c(b+c) = (a+b)(b+c)" of the chain
"2022+b^2 = ab+bc+ca+b^2 = b(a+b)+c(b+c) = (a+b)(b+c)", and the examiner concluded "(2022+b^2) = (a+b)(b+c) là sai",
which is TRUE under ab+bc+ca = 2022. Every other solution here is written for the test. Offline: no provider.
These tests establish note accuracy and plumbing only, not any change in examiner behaviour.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
import sympy as sp

from app.agents.critic import CRITIC_SYSTEM, critic_user
from app.solvers.schemas import ModelSolution
from app.tools import sandbox
from app.verification import acceptance
from app.verification import equality_claims as eq

from .test_equality_claims import solution

FIXTURES = Path(__file__).resolve().parent / "fixtures"
G8 = json.loads((FIXTURES / "provenance_2026_12_01" / "g8_captured.json").read_text(encoding="utf-8"))
G8_PROBLEM = G8["problem_text"]
SAVED = json.loads((FIXTURES / "chain_context_2026_12_01" / "g8_on_rep1_examiner.json").read_text(encoding="utf-8"))
# rubric A as frozen for the 2026-12-01 OFF/ON comparison (iso-records/offon/preflight-manifest.json)
RUBRIC_A_SHA256 = "bf7f17d93afca61bf1f407c26f6b059bd4a4d0135f2579b8764972e78f37a058"
DISCLAIMER = "không cho biết đáp số đúng hay sai"


def reportable(analysis: eq.Analysis) -> list[eq.LinkCheck]:
    return [c for c in analysis.checks if c.reportable]


def ctx(check: eq.LinkCheck) -> dict[str, Any]:
    assert check.chain is not None
    return check.chain


def endpoints(check: eq.LinkCheck) -> dict[str, Any]:
    value: dict[str, Any] = ctx(check)["endpoints"]
    return value


def endpoint_sentence(note: str) -> str:
    return note[note.index("Hai đầu chuỗi"):]


def decisions(analysis: eq.Analysis) -> list[tuple[Any, ...]]:
    return [(c.part, c.step, c.claim, c.outcome, c.certified, c.reportable, c.why_not_reported)
            for c in analysis.checks]


# 1. the captured G8 chains --------------------------------------------------------------------------------------------

async def test_g8_failed_links_and_independently_verified_equal_endpoints_on_both_paths() -> None:
    sol = ModelSolution.model_validate(G8["solution"])
    for analysis in (eq.analyse(G8_PROBLEM, sol), await eq.analyse_bounded(G8_PROBLEM, sol)):
        assert analysis.status == "complete" and analysis.endpoint_status == "complete"
        found = reportable(analysis)
        # the failed links are exactly the earlier ones, now located in their chain: links 2 and 3 of 3
        assert [(c.step, ctx(c)["id"], ctx(c)["link"], ctx(c)["links"]) for c in found] == [
            (3, "p-.s3.c1", 2, 3), (3, "p-.s3.c1", 3, 3), (4, "p-.s4.c1", 2, 3), (4, "p-.s4.c1", 3, 3)]
        for check in found:
            members = ctx(check)["members"]
            k = ctx(check)["link"]
            assert check.claim == f"{members[k - 1]} = {members[k]}"  # the exact adjacent members compared
            assert members[0] == f"2022+{'b' if check.step == 3 else 'c'}^2"
            ends = endpoints(check)
            assert ends["status"] == "equal" and ends["basis"] == "given trusted conditions"
            assert [p["source"] for p in ends["premises"]] == ["hypothesis"]  # never the chain's own links
        notes = eq.examiner_notes(analysis)
        assert len(notes) == 4
        for note in notes:
            assert DISCLAIMER in note and "là SAI" not in note
            assert note.count("đáp số") == note.count(DISCLAIMER)  # the answer is mentioned only to disclaim it
        first, second = notes[0], notes[1]
        assert "mắt nối thứ 2/3 (biểu thức thứ 2 và thứ 3)" in first
        assert "$2022+b^2 = ab+bc+ca+b^2 = b(a+b) + c(b+c) = (a+b)(b+c)$" in first  # the whole written chain
        assert "không cho thấy hai đầu chuỗi khác nhau" in first
        assert endpoint_sentence(first).startswith("Hai đầu chuỗi $2022+b^2 = (a+b)(b+c)$ được đánh giá riêng: ĐÚNG")
        assert "mắt nối thứ 3/3 của cùng chuỗi" in second and "Hai đầu chuỗi" not in second  # not repeated
        assert endpoint_sentence(notes[2]).startswith("Hai đầu chuỗi $2022+c^2 = (c+a)(b+c)$ được đánh giá riêng: ĐÚNG")


def test_g8_endpoints_are_true_independently_and_the_saved_examiner_claim_is_contradicted() -> None:
    a, b, c = sp.symbols("a b c")
    hypothesis = a * b + b * c + c * a - 2022
    # (a+b)(b+c) − (2022 + b²) is exactly the hypothesis polynomial; the same for c
    assert sp.expand((a + b) * (b + c) - (2022 + b**2) - hypothesis) == 0
    assert sp.expand((c + a) * (b + c) - (2022 + c**2) - hypothesis) == 0
    # while the middle members are not equal to their neighbours at a point satisfying it (exact)
    point = {a: sp.Rational(1009, 2), b: 2, c: 2}
    assert hypothesis.subs(point) == 0
    assert (a * b + b * c + c * a + b**2).subs(point) != (b * (a + b) + c * (b + c)).subs(point)
    # the saved ON-1 judgement called exactly these endpoint equalities false; the notes now say they hold
    assert SAVED["verdict"] == "has_issues" and len(SAVED["issues"]) == 2
    assert "kết luận $(2022+b^2) = (a+b)(b+c)$ là sai" in SAVED["issues"][0]["explanation_vi"]
    notes = eq.examiner_notes(eq.analyse(G8_PROBLEM, ModelSolution.model_validate(G8["solution"])))
    for pair in ("$2022+b^2 = (a+b)(b+c)$", "$2022+c^2 = (c+a)(b+c)$"):
        (note,) = [n for n in notes if f"Hai đầu chuỗi {pair}" in n]
        assert f"Hai đầu chuỗi {pair} được đánh giá riêng: ĐÚNG khi dùng $a b + a c + b c = 2022$ (đề bài)" in note


# 2–4. equal endpoints, unequal endpoints, a correct chain -------------------------------------------------------------

def test_a_false_middle_member_with_equal_endpoints() -> None:
    analysis = eq.analyse("Cho số thực $x$.", solution("Ta có $(x+1)^2 = x^2 + x + 1 = x^2 + 2x + 1$."))
    found = reportable(analysis)
    assert [ctx(c)["link"] for c in found] == [1, 2]  # both links through the false middle member fail
    assert all(endpoints(c) == {"domain": [], "status": "equal", "basis": "identity", "detail": "identity"}
               for c in found)
    (first, second) = eq.examiner_notes(analysis)
    assert "ĐÚNG — kiểm tra chính xác: hai biểu thức bằng nhau với mọi giá trị làm chúng xác định" in first
    assert "Hai đầu chuỗi" not in second and DISCLAIMER in second


def test_endpoints_that_really_differ_at_a_domain_verified_witness() -> None:
    analysis = eq.analyse("Cho số thực dương $x$.", solution("Ta có $x^2 + 2x = x(x+1) = x^2 + x$."))
    (check,) = reportable(analysis)  # only the first link is false
    ends = endpoints(check)
    assert ends["status"] == "unequal" and ends["basis"] == "witness"
    x = sp.Rational(ends["witness"]["x"])
    assert x > 0  # the problem's domain holds at the witness
    assert [sp.Rational(v) for v in ends["at_witness"]] == [x**2 + 2 * x, x**2 + x] and x**2 + 2 * x != x**2 + x
    (note,) = eq.examiner_notes(analysis)
    assert "KHÔNG bằng nhau tại $x = 2$" in note and "chỉ khẳng định tại điểm này" in note


def test_a_fully_correct_chain_gives_no_note_and_no_assessment() -> None:
    analysis = eq.analyse("Cho số thực $x$.", solution("Ta có $(x+1)^2 = x^2 + 2x + 1 = x(x+2) + 1$."))
    assert reportable(analysis) == [] and eq.examiner_notes(analysis) == [] and analysis.endpoint_status == ""
    assert all(endpoints(c)["status"] == "not_checked" for c in analysis.checks)


# 5–7. what must never become a verified endpoint claim ----------------------------------------------------------------

def test_unresolved_endpoints_stay_unknown() -> None:
    # true at the only admissible point (x = 2), but the machinery proves neither equality nor a difference
    analysis = eq.analyse("Cho số thực $x > 0$ thỏa mãn $x^2 = 4$.", solution("Ta có $x^2 + x = x(x+2) = 3x$."))
    found = reportable(analysis)
    assert len(found) == 2 and all(endpoints(c)["status"] == "unknown" for c in found)
    note = eq.examiner_notes(analysis)[0]
    assert "CHƯA xác định" in note and "không được coi là đúng hay sai" in note and "ĐÚNG" not in note


def test_endpoints_agreeing_at_one_point_are_not_proved_equal() -> None:
    analysis = eq.analyse("Cho số thực $x$.", solution("Ta có $x^2 + 4 = 4x + 1 = 4x$."))
    x = sp.Symbol("x")
    assert (x**2 + 4 - 4 * x).subs(x, 2) == 0 and sp.expand(x**2 + 4 - 4 * x) != 0  # agree at x = 2 only
    found = reportable(analysis)
    assert found and all(endpoints(c)["status"] == "unequal" for c in found)
    ends = endpoints(found[0])
    assert ends["witness"] != {"x": "2"} and ends["at_witness"][0] != ends["at_witness"][1]


def test_an_endpoint_equality_resting_on_an_unproved_assertion_is_never_confirmed() -> None:
    problem = "Cho hai số thực $x, y$ thỏa mãn $x + y = 4$."
    analysis = eq.analyse(problem, solution("Vì $xy = 3$ nên ta xét tiếp.",
                                            "Ta có $x^2 + y^2 = (x+y)^2 - 2xy = 16 - 2 \\cdot 3 = 16 - 5 = 10$."))
    found = reportable(analysis)
    assert [c.claim for c in found] == ["16 - 2 \\cdot 3 = 16 - 5", "16 - 5 = 10"]
    ends = endpoints(found[0])
    assert ends["status"] == "conditional"
    assert {(p["shown"].split(" (")[0], p["trusted"]) for p in ends["premises"]} == {
        ("$x + y = 4$", True), ("$x y = 3$", False)}
    note = eq.examiner_notes(analysis)[0]
    assert "CHƯA được xác nhận" in note and "chỉ bằng nhau nếu các đẳng thức lời giải tự viết là đúng" in note
    assert "ĐÚNG" not in endpoint_sentence(note)
    # the same statement making the endpoints DIFFER: the witness is said to satisfy it too
    unequal = eq.analyse(problem, solution("Vì $xy = 3$ nên ta xét tiếp.",
                                           "Ta có $x^2 + y^2 = (x+y)^2 - 2xy = 16 - 2 \\cdot 3 = 16 - 5$."))
    (check,) = reportable(unequal)
    assert endpoints(check)["status"] == "unequal" and endpoints(check)["assertions"] == ["$x y = 3$ (bước 1)"]
    assert "kể cả các đẳng thức lời giải tự viết ($x y = 3$ (bước 1))" in eq.examiner_notes(unequal)[0]


# 8. cancelled denominators and integer domains ------------------------------------------------------------------------

def test_cancelled_denominators_and_integer_domains_keep_their_guards() -> None:
    analysis = eq.analyse("Cho số nguyên $x$.", solution("Ta có $\\frac{x^2 - 2x}{x - 2} = x = x^2 - 2x$."))
    (check,) = reportable(analysis)
    ends = endpoints(check)
    x = sp.Rational(ends["witness"]["x"])
    assert ends["status"] == "unequal" and x.is_integer and x != 2  # never the cancelled point, never 1/2
    assert ends["domain"] == ["$x - 2 \\ne 0$ (bước 1, mẫu số)"]
    equal = eq.analyse("Cho số thực $x$.", solution("Ta có $\\frac{x^2 - 4}{x - 2} = x + 3 = x + 2$."))
    found = reportable(equal)
    assert all(endpoints(c)["status"] == "equal" and endpoints(c)["domain"] == ["$x - 2 \\ne 0$ (bước 1, mẫu số)"]
               for c in found)
    assert "với mọi giá trị làm chúng xác định ($x - 2 \\ne 0$ (bước 1, mẫu số))" in eq.examiner_notes(equal)[0]


# 9. several chains in one step, several parts -------------------------------------------------------------------------

def test_chains_and_links_are_associated_per_part_step_and_chain() -> None:
    sol = solution(parts=[
        ("a", ["Ta có $(x+1)^2 = x^2 + x + 1 = x^2 + 2x + 1$, và $(y-1)^2 = y^2 - 2y + 1 = y^2 - y$."], "Xong."),
        ("b", ["Ta có $x^2 - 1 = (x-1)(x+1) = x^2 + 1$."], "Xong.")])
    analysis = eq.analyse("Cho các số thực $x, y$.", sol)
    rows = [(c.part, ctx(c)["id"], ctx(c)["link"], ctx(c)["chains_in_step"], endpoints(c)["status"], c.claim)
            for c in reportable(analysis)]
    assert rows == [
        ("a", "pa.s1.c1", 1, 2, "equal", "(x+1)^2 = x^2 + x + 1"),
        ("a", "pa.s1.c1", 2, 2, "equal", "x^2 + x + 1 = x^2 + 2x + 1"),
        ("a", "pa.s1.c2", 2, 2, "unequal", "y^2 - 2y + 1 = y^2 - y"),
        ("b", "pb.s1.c1", 2, 1, "unequal", "(x-1)(x+1) = x^2 + 1")]
    for check in reportable(analysis):  # each link's members belong to its own chain
        assert check.claim.split(" = ")[0] in ctx(check)["members"]
    assert endpoints(reportable(analysis)[-1])["difference"] == "-2"  # letters cancel: a constant difference
    notes = eq.examiner_notes(analysis)
    assert any("chuỗi đẳng thức thứ 2/2 của bước này $(y-1)^2 = y^2 - 2y + 1 = y^2 - y$" in n for n in notes)
    assert any("hiệu hai đầu chuỗi luôn bằng $-2$, khác 0" in n for n in notes)
    assert all("Vx" not in n for n in notes)  # internal symbol names never leak


# 10. unknown or unsupported endpoint domains --------------------------------------------------------------------------

def test_unread_conditions_or_members_give_conservative_wording() -> None:
    prime = eq.analyse("Cho số nguyên tố $p$.", solution("Ta có $p^2 + 1 = p^2 + 2 = 2p + 1$."))
    (check,) = reportable(prime)  # the constant-difference link is still reported
    assert endpoints(check)["status"] == "unknown" and endpoints(check)["basis"] == "no valid witness (incomplete)"
    assert "có điều kiện của các chữ này mà công cụ chưa đọc được" in eq.examiner_notes(prime)[0]
    unread = eq.analyse("Cho số thực $y$.", solution("Ta có $|y| = y^2 + 2y + 1 = y^2 + 2y + 2$."))
    (check,) = reportable(unread)
    assert endpoints(check) == {"status": "unknown", "basis": "not read", "detail": "an endpoint was not read exactly"}
    assert "CHƯA xác định" in eq.examiner_notes(unread)[0]


# 11. decisions, cap, suppressions, deadline and limits are retained ---------------------------------------------------

@pytest.mark.parametrize("forced", [
    {"status": "equal", "basis": "identity", "detail": "identity"},
    {"status": "unequal", "basis": "constant difference", "difference": "1", "detail": "constant difference"},
    {"status": "unknown", "basis": "not decided", "detail": "forced"}, None])
def test_endpoint_annotations_never_promote_or_suppress_a_link(monkeypatch: pytest.MonkeyPatch,
                                                               forced: dict[str, Any] | None) -> None:
    sol = ModelSolution.model_validate(G8["solution"])
    baseline = eq.analyse(G8_PROBLEM, sol)

    def assess(self: Any, job: Any) -> dict[str, Any]:
        if forced is None:
            raise RuntimeError("endpoint failure")
        return dict(forced)

    monkeypatch.setattr(eq._Reader, "assess_endpoints", assess)
    changed = eq.analyse(G8_PROBLEM, sol)
    assert decisions(changed) == decisions(baseline)
    assert len(eq.examiner_notes(changed)) == len(eq.examiner_notes(baseline)) == 4
    if forced is None:
        assert endpoints(reportable(changed)[0])["basis"] == "checker error"


def test_the_conditional_witness_suppression_and_the_note_cap_are_unchanged() -> None:
    suppressed = eq.analyse("Cho số thực $x$ thỏa mãn $|x|=2$.",
                            solution("Vì $x^2=1$ nên ta xét tiếp.", "Ta có $x^2+1 = 5$."))
    assert eq.examiner_notes(suppressed) == [] and suppressed.endpoint_status == ""
    steps = [f"Ta có $(x+{k})^2 = x^2 + {k}x + {k * k} = x^2 + {2 * k}x + {k * k}$." for k in range(1, 11)]
    capped = eq.analyse("Cho số thực $x$.", solution(*steps))
    assert len(eq.examiner_notes(capped)) == eq.MAX_NOTES and len(reportable(capped)) == 20
    statuses = [endpoints(c)["status"] for c in reportable(capped)]
    assert statuses.count("equal") == 2 * eq.MAX_ENDPOINT_CHAINS  # 8 chains assessed …
    assert statuses.count("not_checked") == 4 and capped.endpoint_status == "budget"  # … the rest counted, not guessed
    assert all(endpoints(c)["why"] == "endpoint chain limit" for c in reportable(capped)
               if endpoints(c)["status"] == "not_checked")


async def test_a_deadline_inside_the_endpoint_phase_keeps_every_link(monkeypatch: pytest.MonkeyPatch) -> None:
    sol = ModelSolution.model_validate(G8["solution"])
    full = eq.analyse(G8_PROBLEM, sol)
    monkeypatch.setitem(sandbox.STREAMS, "equality_analysis", "tests.equality_chain_targets:links_then_spin")
    cut = await eq.analyse_bounded(G8_PROBLEM, sol, deadline_seconds=2.0)
    assert cut.status == "complete" and cut.endpoint_status == "timeout"  # every link was read before the cut
    assert decisions(cut) == decisions(full)
    assert all(endpoints(c) == {"status": "not_checked", "why": "endpoint phase cut off (timeout)"}
               for c in reportable(cut))
    notes = eq.examiner_notes(cut)
    assert len(notes) == 4 and "chưa được công cụ đánh giá" in notes[0] and "CHƯA" not in notes[-1][:40]
    assert [n.split(" Phạm vi:")[0] for n in notes] == [n.split(" Phạm vi:")[0] for n in eq.examiner_notes(full)]


# the examiner input: the context reaches it, rubric A and acceptance are unchanged ------------------------------------

def test_the_assembled_examiner_input_carries_the_context_and_rubric_a_is_unchanged() -> None:
    sol = ModelSolution.model_validate(G8["solution"])
    notes = eq.examiner_notes(eq.analyse(G8_PROBLEM, sol))
    user = critic_user(G8_PROBLEM, sol, notes)
    assert all(note in user for note in notes)
    assert "Hai đầu chuỗi $2022+b^2 = (a+b)(b+c)$ được đánh giá riêng: ĐÚNG" in user
    assert hashlib.sha256(CRITIC_SYSTEM.encode("utf-8")).hexdigest() == RUBRIC_A_SHA256
    kwargs: dict[str, Any] = {"solution": sol, "status": "PARTIALLY_VERIFIED", "verdicts": [], "evidence": [],
                              "critique": None, "reviewed_digest": None, "defects": []}
    decision = acceptance.assess(**kwargs)
    assert (decision.reason, decision.attempt_status) == ("accepted", "PARTIALLY_VERIFIED")
