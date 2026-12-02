"""Independent verifier ("critic"): a second agent reads a finished solution like an examiner and lists its mistakes.

The solver and the critic never share reasoning: the critic sees only the problem and the written solution, so it
judges what a marker would read. Its issues are fed back to the solver for the next round; the loop lives in the
orchestrator.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from ..billing.budget import BudgetRestricted, UserBudgetExceeded
from ..diagnostics import evidence
from ..errors import BudgetExceeded
from ..providers.base import ChatMessage
from ..providers.gateway import CallContext, InvalidModelOutput, LLMGateway, ModelCallFailed
from ..solvers.schemas import ModelSolution
from ..verification import equality_claims, modular_claims

CRITIC_SYSTEM = """You are a strict examiner marking a Vietnamese Grade 9 → lớp 10 chuyên maths solution with the
official marking rules (hướng dẫn chấm). You did not write it. Check it step by step and report every real problem.

Report as "error": a false statement, a wrong computation, a wrong or incomplete final answer, a missed case, a lost
or extraneous root, a conclusion that does not follow, circular reasoning, using what must be proved.
Report as "gap": a claim stated without a reason that a marker would not accept (an angle equality, a similarity, a
cyclic quadrilateral, an inequality step, a fact outside the Grade 9 programme used without proof), a missing
condition (ĐKXĐ, Δ ≥ 0, the equality case of an inequality), a part of the question not answered.
Report as "presentation": self-talk or corrections left in the text ("Chờ đã", "? Không, …", "Tuy nhiên, cách …"),
notation the official keys do not use, steps out of order, a finite case check (remainders, last digits) written
one line per case instead of one table, an inequality or extremum proved by expanding into a polynomial of degree 4
or more when Cô-si, Bunhiacopxki or $a^2 + b^2 \\ge \\frac{(a+b)^2}{2}$ would lower the degree to 2 or 3 first,
angles named by a letter (α, β, γ, φ, x: "Gọi $\\widehat{BAC} = \\alpha$") instead of written with their points
and related directly ("$\\widehat{ADC} = 180^\\circ - \\widehat{ABC}$"), a set of unknowns equated with a set of
values ("$\\{x, y, z\\} = \\{1, 2, 3\\}$") instead of words or membership ($x \\in \\{1; 2\\}$).
A table of cases is the required layout, never an issue in itself: check every entry of it.
A pivotal lemma that a marker expects to see proved is a "gap" when it is only asserted, even if it is true: for
example, that x ↦ x^k permutes the nonzero residues modulo a prime p "because gcd(k, p − 1) = 1", stated without
deriving a ≡ b from a^k ≡ b^k.
Tool notes, when present, come from exact computation over every residue of the domain they name: a claim reported
false is false over that domain (use the counterexample; when the note says the solution did not state the domain,
first decide whether the solution uses the claim for all those values); a claim reported true is only true, and
whether the solution justifies it is still yours to judge.

Rules: judge only what is written; do not solve the problem again in your reply; do not report a step as wrong
unless you can say exactly why; a correct step written differently from your own method is correct. Point to the
part label and the 1-based step number. Explanations in Vietnamese, short and precise, maths in $...$.
verdict = "correct" only when there is no error and no gap. Reply with a single JSON object."""


class CriticIssue(BaseModel):
    part: str = Field(max_length=16, description="Part label as in the solution ('a)'), or '' for the whole.")
    step: int | None = Field(default=None, ge=1, description="1-based step number, or null for the whole part.")
    severity: Literal["error", "gap", "presentation"]
    explanation_vi: str = Field(min_length=1, max_length=1500)


class Critique(BaseModel):
    verdict: Literal["correct", "has_issues"]
    issues: list[CriticIssue] = Field(default_factory=list, max_length=25)
    confidence: float = Field(ge=0, le=1)

    @property
    def blocking(self) -> list[CriticIssue]:
        """Issues that make the solution wrong or incomplete (presentation issues alone do not)."""
        return [i for i in self.issues if i.severity in ("error", "gap")]


@dataclass(frozen=True)
class CritiqueResult:
    critique: Critique
    cost_sgd: Decimal


def critic_user(problem: str, solution: ModelSolution, notes: Sequence[str] = ()) -> str:
    """The examiner's input: the problem, the numbered solution and, only when there are any, the tool notes
    (modular_claims / equality_claims examiner_notes of THIS solution's analyses, computed once by the caller)."""
    parts = [{"label": p.label, "steps": {str(i): s for i, s in enumerate(p.steps, start=1)},
              "final_answer": p.final_answer_latex} for p in solution.parts]
    tool = ("\n\nGhi chú của công cụ kiểm tra (tính toán chính xác, không phải kết luận chấm):\n"
            + "\n".join(f"- {n}" for n in notes)) if notes else ""
    return (f"Đề bài:\n{problem}\n\nLời giải cần chấm (các bước được đánh số):\n"
            f"{json.dumps({'approach': solution.approach_vi, 'parts': parts}, ensure_ascii=False)}{tool}\n\n"
            "Chấm lời giải này theo các quy tắc. Return JSON only.")


async def critique_solution(gateway: LLMGateway, ctx: CallContext, problem: str, solution: ModelSolution,
                            timeout_seconds: float = 150,
                            claims: modular_claims.Analysis | None = None,
                            system: str = CRITIC_SYSTEM,
                            equalities: equality_claims.Analysis | None = None) -> CritiqueResult | None:
    """One examiner pass (a second try if the first reply is unusable); None when the critic could not answer, and
    the solve then continues on the tool checks alone. `claims`: the modular analysis of THIS solution if the caller
    already has it (otherwise it is computed here, bounded, once for both tries). `system`: the rubric; the app always
    uses CRITIC_SYSTEM (only the offline-guarded calibration runner passes an experimental candidate). `equalities`:
    the equality analysis of THIS solution (verification/equality_claims.py), computed here, bounded, if not given."""
    if claims is None:
        claims = await modular_claims.analyse_bounded(solution)
    if equalities is None:
        equalities = await equality_claims.analyse_bounded(problem, solution)
    notes = modular_claims.examiner_notes(claims) + equality_claims.examiner_notes(equalities)
    # Diagnostic evidence: links this examiner run to the exact solution version it read (no-op unless recording).
    with evidence.span("examiner", purpose=ctx.purpose, reviewed_solution_digest=lambda: evidence.digest(solution),
                       timeout_seconds=timeout_seconds) as span:
        result = await _critique_solution(gateway, ctx, problem, solution, timeout_seconds, notes, system)
        span.set(outcome="unavailable" if result is None else "available",
                 findings=result.critique if result is not None else None,
                 cost_sgd_reported=result.cost_sgd if result is not None else None)
        return result


async def _critique_solution(gateway: LLMGateway, ctx: CallContext, problem: str, solution: ModelSolution,
                             timeout_seconds: float, notes: Sequence[str],
                             system: str = CRITIC_SYSTEM) -> CritiqueResult | None:
    cost = Decimal(0)
    for _ in range(2):
        try:
            result = await gateway.structured(
                tier="reasoning", ctx=ctx, output=Critique, max_tokens=4000, schema_name="critique", temperature=0.0,
                thinking=False, timeout_seconds=timeout_seconds, max_retries=0, messages=[
                    ChatMessage(role="system", content=system),
                    ChatMessage(role="user", content=critic_user(problem, solution, notes))])
        except (InvalidModelOutput, ModelCallFailed) as exc:
            cost += exc.cost_sgd
            continue
        except (BudgetExceeded, BudgetRestricted, UserBudgetExceeded):
            return None  # no budget for an examiner: the solve goes on with the tool checks
        return CritiqueResult(result.value, cost + result.cost_sgd)
    return None


def issue_text(issue: CriticIssue) -> str:
    where = f"Ý {issue.part} " if issue.part else ""
    if issue.step:
        where += f"bước {issue.step}"
    label = {"error": "Sai", "gap": "Thiếu lập luận", "presentation": "Trình bày"}[issue.severity]
    return f"{label} ({where.strip() or 'toàn bài'}): {issue.explanation_vi}"
