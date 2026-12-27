"""Solve orchestrator: an explicit state machine over typed stages.

CLASSIFY → FORMALIZE → SOLVE → VERIFY → CURRICULUM → (REVISE → VERIFY → CURRICULUM)* → DONE

- FORMALIZE (fast model) and SOLVE (reasoning model) are independent: the solver only learns the variable
  names, never the templates, so verification is not the solver grading itself.
- Every model call goes through the metered gateway (budget reservation, bounded retries).
- Revisions are bounded (`max_revisions`) and stop early when the per-question budget would be exceeded.
- The best attempt is kept: correctness first, then curriculum compliance, then fewer warnings.
"""

from __future__ import annotations

import json
import logging
import re
import time
import uuid
from collections import Counter
from dataclasses import dataclass, field, replace
from decimal import Decimal
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field

from ..billing.budget import BudgetRestricted, UserBudgetExceeded
from ..curriculum.policy import CurriculumReport, Policy, check_curriculum, load_policy
from ..diagnostics import evidence as diag
from ..errors import BudgetExceeded
from ..providers.base import ChatMessage
from ..providers.catalog import ModelNotConfigured, Tier, cost_sgd
from ..providers.gateway import CallContext, InvalidModelOutput, LLMGateway, ModelCallFailed
from ..solvers import prompts
from ..solvers.schemas import (
    EvidenceOut,
    Formalization,
    FormalizationReply,
    Hint,
    ModelSolution,
    PartVerdict,
    VerificationStatus,
)
from ..tools.sandbox import run_check
from ..tutoring.hints import generate_hints
from ..verification import acceptance as acceptance_policy
from ..verification import equality_claims, grounding, modular_claims
from ..verification.acceptance import Acceptance
from ..verification.style import angle_letter_notes, degree_notes, obvious_fact_notes, set_equation_notes
from ..verification.tables import case_list_notes, table_defects
from ..verification.verdict import (
    QUARANTINE_VI,
    CheckRunner,
    drop_invalid_templates,
    inherit_geometry,
    template_errors,
    verify_solution,
)
from .critic import CriticIssue, Critique, critique_solution, issue_text
from .editor import edit_solution, remap_critique, remap_issues, step_deleted
from .multipath import CandidateBatch, MultiPathConfig, generate_candidates

logger = logging.getLogger(__name__)


async def _figure_check(name: str, payload: dict[str, Any]) -> dict[str, Any]:
    return await run_check(name, payload, limit_seconds=30)  # pruning a broken figure takes a few seconds


async def _figure_problems(drawing: Formalization | None, run: CheckRunner = _figure_check) -> list[str]:
    """Why the figure of a formalization cannot be drawn (empty when it can): no geometry at all, an invalid or
    infeasible spec, or objects the engine had to leave out."""
    from ..geometry.service import geometry_spec  # the figure service imports the solver stack

    spec = geometry_spec(drawing)
    if spec is None:
        return ["no drawable geometry: give a geometry template, or the top-level \"figure\" when no part has one"]
    result = await run("figure", {"spec": spec})
    if not result.get("ok"):
        return []  # the check itself timed out: nothing precise to tell the formalizer
    data = result["result"]["data"]
    if data["status"] != "ok":
        return [result["result"]["detail"] or data["status"]]
    problems = [f"{item} could not be built" for item in data.get("left_out") or []]
    if data.get("skipped_given"):
        given = json.dumps(data["skipped_given"], ensure_ascii=False)
        problems.append(f"the given {given} cannot hold together with the other givens in any figure: one of them "
                        "misreads the problem (check the direction of every inequality and which angle is which)")
    goals = data["spec"].get("goals") or []
    for checked in data.get("goals") or []:
        if checked["outcome"] == "refuted" and checked["index"] < len(goals):
            goal = json.dumps(goals[checked["index"]], ensure_ascii=False)
            problems.append(f"the statement to prove {goal} is FALSE on the figure: the problem's statements are true, "
                            "so the construction (or this goal) misreads the problem")
    return problems

TOPICS = ("algebra", "geometry", "number_theory", "combinatorics")
THINKING_CALL_SECONDS = 600  # a reasoning call on SoCLaaS: ~300 s when idle (2026-10), up to the ~900 s stream limit
_RANK: dict[VerificationStatus, int] = {"INCORRECT": 0, "UNSOLVED": 1, "UNVERIFIED": 2, "PARTIALLY_VERIFIED": 3,
                                        "VERIFIED": 4}


class SolveState(StrEnum):
    CLASSIFY = "classify"
    FORMALIZE = "formalize"
    SOLVE = "solve"
    VERIFY = "verify"
    CURRICULUM = "curriculum"
    CRITIQUE = "critique"
    REVISE = "revise"
    HINTS = "hints"
    CANDIDATES = "candidates"  # experimental multi-path generation (app/agents/multipath.py)
    EDIT = "edit"  # final copy edit of the solution text (app/agents/editor.py)
    DONE = "done"
    FAILED = "failed"


class Classification(BaseModel):
    topics: list[Literal["algebra", "geometry", "number_theory", "combinatorics"]] = Field(min_length=1,
                                                                                          max_length=2)


@dataclass(frozen=True)
class SolveInput:
    problem_text: str
    topics: list[str]
    user_id: uuid.UUID | None
    job_id: uuid.UUID | None = None


@dataclass
class Attempt:
    solution: ModelSolution
    verdicts: list[PartVerdict]
    evidence: list[EvidenceOut]
    status: VerificationStatus
    curriculum: CurriculumReport | None
    critique: Critique | None = None
    # Deterministic defects found without any model (e.g. the same step written over and over).
    defects: list[str] = field(default_factory=list)
    # The solution version the examiner read (diagnostics.evidence.digest), so its findings stay tied to that text.
    reviewed_digest: str | None = None
    # Blocking findings made on the pre-edit version about text the edit kept, renumbered onto the current steps:
    # an edit only deletes and trims text, so it never resolves them (verification.acceptance).
    carried: list[CriticIssue] = field(default_factory=list)
    # Blocking findings on steps the edit deleted, kept for the record; the re-read of the edited text decided.
    on_deleted_steps: list[CriticIssue] = field(default_factory=list)

    def acceptance(self) -> Acceptance:
        return acceptance_policy.assess(
            solution=self.solution, status=self.status, verdicts=self.verdicts, evidence=self.evidence,
            critique=self.critique, reviewed_digest=self.reviewed_digest, defects=self.defects, carried=self.carried,
            on_deleted_steps=self.on_deleted_steps,
            curriculum_status=self.curriculum.status if self.curriculum else None)

    def score(self) -> tuple[int, int, int, int]:
        # An attempt the examiner found wrong or incomplete ranks no higher than an honest "chưa giải được": a
        # confident but flawed proof must not win (and is never accepted as a lesson: verification.acceptance).
        flawed = bool(acceptance_policy.blocking_findings(self.critique, self.defects, self.carried))
        rank = min(_RANK[self.status], _RANK["UNSOLVED"]) if flawed else _RANK[self.status]
        compliant = 1 if self.curriculum is None or self.curriculum.compliant else 0
        warnings = -len(self.curriculum.findings) if self.curriculum else 0
        issues = -len(self.critique.issues) if self.critique else 0
        return (rank, compliant, issues, warnings)


@dataclass
class SolveOutcome:
    state: SolveState
    topics: list[str]
    formalization: Formalization | None = None
    # Every geometry part as written (before invalid templates are dropped), for the figure only.
    drawing: Formalization | None = None
    best: Attempt | None = None
    attempts: int = 0
    cost_sgd: Decimal = Decimal(0)
    trace: list[dict[str, Any]] = field(default_factory=list)
    error_code: str | None = None
    error_message: str | None = None
    policy_version: str = ""
    hints: list[Hint] = field(default_factory=list)
    # Whether `best` may be presented as a lesson (verification.acceptance); set once the best attempt is final.
    acceptance: Acceptance | None = None
    # Per part label: is its template supported by the question (verification.grounding)? Untrusted: quarantined.
    trust: dict[str, grounding.Trust] = field(default_factory=dict)


def _templates(formalization: Formalization) -> int:
    return sum(p.template is not None for p in formalization.parts)


def repeated_steps(solution: ModelSolution) -> list[str]:
    """A solver stuck in a loop writes the same step again and again (seen live, 2026-11-03): report every repeat."""
    found: list[str] = []
    for part in solution.parts:
        seen: set[str] = set()
        for index, step in enumerate(part.steps, start=1):
            key = re.sub(r"\s+", " ", step).strip().lower()
            if len(key) > 30 and key in seen:
                found.append(f"{f'ý {part.label} ' if part.label else ''}bước {index}")
            seen.add(key)
    if not found:
        return []
    return [f"Lời giải lặp lại nguyên văn các bước đã viết ({', '.join(found[:6])}"
            f"{', …' if len(found) > 6 else ''}): đây là bế tắc. Hãy giải lại bằng một hướng khác, "
            "không lặp lại bước nào."]


def solution_texts(solution: ModelSolution) -> list[str]:
    texts = [solution.approach_vi]
    for part in solution.parts:
        texts.extend(part.steps)
        texts.append(part.final_answer_latex)
    return texts


def revision_feedback(attempt: Attempt) -> list[str]:
    problems: list[str] = []
    for verdict in attempt.verdicts:
        label = f"Ý {verdict.label}: " if verdict.label else ""
        if verdict.reason_vi.startswith(QUARANTINE_VI):
            continue  # a quarantined template (verification.grounding) is no instruction to the solver
        if verdict.status == "INCORRECT":
            problems.append(f"{label}{verdict.reason_vi}")
        elif verdict.status == "UNVERIFIED" and ("chưa nêu" in verdict.reason_vi or "không khớp" in verdict.reason_vi):
            problems.append(f"{label}{verdict.reason_vi} Hãy điền machine_answer đúng định dạng.")
        elif verdict.status == "UNSOLVED" and "bỏ sót" in verdict.reason_vi:
            problems.append(f"{label}{verdict.reason_vi}")
    # A quarantined part (verification.grounding) has no refuted evidence: nothing of it reaches the solver.
    for item in attempt.evidence:
        if item.outcome == "refuted" and item.data:
            problems.append(f"Dữ liệu kiểm tra ({item.kind}): {prompts.compact_json(item.data)[:400]}")
    if attempt.curriculum:
        for finding in attempt.curriculum.findings:
            where = f" (đoạn: “{finding.excerpt}”)" if finding.excerpt else ""
            problems.append(f"{finding.message}{where}")
    problems.extend(attempt.defects)
    problems.extend(case_list_notes(attempt.solution))
    problems.extend(degree_notes(attempt.solution))
    problems.extend(angle_letter_notes(attempt.solution))
    problems.extend(set_equation_notes(attempt.solution))
    problems.extend(obvious_fact_notes(attempt.solution))
    if attempt.critique:
        problems.extend(f"Giám khảo: {issue_text(i)}" for i in attempt.critique.issues)
    return problems


def mark_remaining_issues(attempt: Attempt) -> None:
    """The examiner's unresolved errors and gaps stay visible to the student on the final attempt: added to the part's
    verdict, and a VERIFIED part (answer checked, reasoning faulted) becomes PARTIALLY_VERIFIED."""
    if attempt.defects and attempt.verdicts:
        first = attempt.verdicts[0]
        attempt.verdicts[0] = first.model_copy(update={"reason_vi": first.reason_vi + " " + attempt.defects[0]})
    blocking = acceptance_policy.blocking_issues(attempt.critique, attempt.carried)
    if not blocking:
        return
    labels = {v.label for v in attempt.verdicts}
    for i, verdict in enumerate(attempt.verdicts):
        issues = [x for x in blocking if x.part == verdict.label or x.part not in labels]
        if not issues:
            continue
        status: VerificationStatus = "PARTIALLY_VERIFIED" if verdict.status == "VERIFIED" else verdict.status
        note = acceptance_policy.REMAINING_ISSUES_NOTE + "; ".join(issue_text(x) for x in issues[:3])
        attempt.verdicts[i] = verdict.model_copy(update={"status": status, "reason_vi": verdict.reason_vi + note})
    if attempt.status == "VERIFIED":
        attempt.status = "PARTIALLY_VERIFIED"


class Orchestrator:
    def __init__(self, gateway: LLMGateway, *, policy: Policy | None = None, run: CheckRunner | None = None,
                 max_revisions: int = 2, question_budget_sgd: Decimal = Decimal("0.30"),
                 solve_max_tokens: int = 8000, formalize_max_tokens: int = 6000,
                 escalate_thinking: bool = True, time_budget_seconds: float = 2400,
                 geometry_thinking_first: bool = False, critic: bool = True,
                 call_timeout_seconds: float | None = None, editor: bool = True) -> None:
        self.editor = editor
        self.call_timeout = call_timeout_seconds
        # A formalization is ~600 output tokens: ~65 s at SoCLaaS's speed on 2026-11-08, so the default 120 s
        # provider deadline timed out 3 of 36 calls. Streamed, a longer deadline is safe.
        self._formalize_timeout = min(call_timeout_seconds or 300, 300)
        self.gateway = gateway
        self.policy = policy or load_policy()
        self.run = run or run_check
        self.max_revisions = max_revisions
        self.question_budget = question_budget_sgd
        self.solve_max_tokens = solve_max_tokens
        self.formalize_max_tokens = formalize_max_tokens
        self.escalate_thinking = escalate_thinking
        self.time_budget = time_budget_seconds
        self.geometry_thinking_first = geometry_thinking_first
        self.critic = critic

    def _can_escalate(self, thinking_used: bool, calls: int, outcome: SolveOutcome, elapsed: float) -> bool:
        # Geometry proofs need long reasoning that SoCLaaS cuts off at ~300 s (4 of 4 live runs, 2026-11-03): their
        # revisions stay plain, so the examiner loop gets several fast rounds instead of one lost 5-minute call.
        if "geometry" in outcome.topics and not self.geometry_thinking_first:
            return False
        return (self.escalate_thinking and not thinking_used and calls <= self.max_revisions
                and outcome.cost_sgd + self._next_cost(True, Decimal(0)) <= self.question_budget
                and elapsed + THINKING_CALL_SECONDS <= self.time_budget)

    def _plain_cost(self) -> Decimal:
        """Upper bound of one plain solve call (a ~4k-token prompt and the whole output allowance)."""
        spec = self.gateway.catalog.for_tier("reasoning")
        try:
            return cost_sgd(spec, 4000, min(self.solve_max_tokens, spec.max_output_tokens),
                            self.gateway.settings.fx_usd_to_sgd)
        except ModelNotConfigured:
            return Decimal(0)

    def _next_cost(self, thinking: bool, last_cost: Decimal) -> Decimal:
        """Upper-bound estimate of the next solve call (a thinking call may use its whole output allowance)."""
        if not thinking:
            return last_cost
        spec = self.gateway.catalog.for_tier("reasoning")
        try:
            return cost_sgd(spec, 4000, spec.thinking_max_output_tokens or spec.max_output_tokens,
                            self.gateway.settings.fx_usd_to_sgd)
        except ModelNotConfigured:
            return Decimal(0)

    def _log(self, outcome: SolveOutcome, state: SolveState, started: float, **detail: Any) -> None:
        outcome.trace.append({"state": state.value, "ms": int((time.monotonic() - started) * 1000), **detail})

    async def formalize(self, data: SolveInput, outcome: SolveOutcome, temperature: float = 0.0) -> None:
        """Independent formalization with one parser-guided repair; invalid parts are dropped, never guessed."""
        outcome.state = SolveState.FORMALIZE
        started = time.monotonic()
        ctx = CallContext("formalize", data.user_id, data.job_id)
        # Geometry figures need a careful construction: a stronger model than the fast tier (configurable).
        tier: Tier = "geometry_formalize" if "geometry" in (outcome.topics or data.topics) else "fast"
        messages = [ChatMessage(role="system", content=prompts.FORMALIZE_SYSTEM),
                    ChatMessage(role="user", content=prompts.formalize_user(data.problem_text))]
        try:
            formal = await self.gateway.structured(tier=tier, ctx=ctx, output=FormalizationReply,
                                                   max_tokens=self.formalize_max_tokens,
                                                   timeout_seconds=self._formalize_timeout, temperature=temperature,
                                                   thinking=False,
                                                   schema_name="formalization", messages=messages)
        except (InvalidModelOutput, ModelCallFailed) as exc:
            outcome.cost_sgd += exc.cost_sgd
            self._log(outcome, SolveState.FORMALIZE, started, error=exc.code)
            return
        outcome.cost_sgd += formal.cost_sgd
        parsed, problems = formal.value.split()
        if parsed is None:
            self._log(outcome, SolveState.FORMALIZE, started, error="invalid_model_output")
            return
        first = inherit_geometry(parsed)
        last_reply = formal.value.model_dump_json()
        problems += template_errors(first)
        formalization, drawing = drop_invalid_templates(first), first
        repair_error = None
        if problems:
            # One repair round with the parser's errors; whatever still does not parse is dropped. A failed or worse
            # repair keeps the valid parts of the first reply.
            try:
                repaired = await self.gateway.structured(
                    tier=tier, ctx=ctx, output=FormalizationReply, max_tokens=self.formalize_max_tokens,
                    timeout_seconds=self._formalize_timeout,
                    temperature=temperature, thinking=False,
                    schema_name="formalization", messages=[
                        *messages, ChatMessage(role="assistant", content=formal.value.model_dump_json()),
                        ChatMessage(role="user", content=prompts.formalize_repair(problems))])
                outcome.cost_sgd += repaired.cost_sgd
                again, _ = repaired.value.split()
                if again is not None:
                    again = inherit_geometry(again)
                    candidate = drop_invalid_templates(again)
                    if _templates(candidate) >= _templates(formalization):
                        formalization, drawing = candidate, again
                        last_reply = repaired.value.model_dump_json()
            except (InvalidModelOutput, ModelCallFailed) as exc:
                outcome.cost_sgd += exc.cost_sgd
                repair_error = exc.code
        # A figure the engine cannot build in any position is a misread construction (e.g. "G, L lần lượt là …"
        # taken the wrong way round): one more round with the engine's exact finding. Kept only if it draws better.
        figure_repaired = False
        figure_trace: dict[str, Any] = {}
        if "geometry" in (outcome.topics or data.topics):
            run = _figure_check if self.run is run_check else self.run
            figure_problems = await _figure_problems(drawing, run)
            figure_trace["figure_problems"] = len(figure_problems)
            if figure_problems:
                try:
                    fixed = await self.gateway.structured(
                        tier=tier, ctx=ctx, output=FormalizationReply, max_tokens=self.formalize_max_tokens,
                        timeout_seconds=self._formalize_timeout,
                        temperature=temperature, thinking=False, schema_name="formalization", messages=[
                            *messages, ChatMessage(role="assistant", content=last_reply),
                            ChatMessage(role="user", content=prompts.formalize_figure_repair(figure_problems))])
                    outcome.cost_sgd += fixed.cost_sgd
                    again, _ = fixed.value.split()
                    if again is not None:
                        again = inherit_geometry(again)
                        remaining = await _figure_problems(again, run)
                        figure_trace["figure_problems_after_repair"] = len(remaining)
                        if len(remaining) < len(figure_problems):
                            formalization, drawing, figure_repaired = drop_invalid_templates(again), again, True
                except (InvalidModelOutput, ModelCallFailed) as exc:
                    outcome.cost_sgd += exc.cost_sgd
        outcome.formalization, outcome.drawing = formalization, drawing
        # TRUST BOUNDARY: the final formalization (first reply or repair alike) is compared with the question's written
        # maths; an unsupported part is quarantined by verification, never replaced by another target.
        outcome.trust = grounding.assess(data.problem_text, formalization)
        quarantined = {label: list(t.reasons) for label, t in outcome.trust.items() if not t.trusted}
        self._log(outcome, SolveState.FORMALIZE, started, parts=len(formalization.parts), repaired=bool(problems),
                  **({"quarantined": quarantined} if quarantined else {}),
                  figure_repaired=figure_repaired, **figure_trace,
                  templates=[p.template.kind if p.template else None for p in formalization.parts],
                  **({"repair_error": repair_error} if repair_error else {}))

    async def figure_only(self, data: SolveInput, *, redraw: bool = False) -> SolveOutcome:
        """Formalize without solving (used to draw a geometry figure before any hint or solution). A redraw samples
        (temperature 0.4): at 0 the provider returns the same formalization, so "Vẽ lại hình" would change nothing."""
        outcome = SolveOutcome(state=SolveState.FORMALIZE, topics=list(data.topics),
                               policy_version=self.policy.version)
        await self.formalize(data, outcome, temperature=0.4 if redraw else 0.0)
        outcome.state = SolveState.DONE
        return outcome

    async def classify(self, data: SolveInput, outcome: SolveOutcome) -> None:
        """CLASSIFY: confirmed topics are reused; the fast model is only asked when none are set."""
        started = time.monotonic()
        if not outcome.topics:
            try:
                result = await self.gateway.structured(
                    tier="fast", ctx=CallContext("classify", data.user_id, data.job_id), output=Classification,
                    max_tokens=200, schema_name="classification", messages=[
                        ChatMessage(role="system", content="Classify this Vietnamese maths problem into one or two "
                                    "of: algebra, geometry, number_theory, combinatorics. Main topic first."),
                        ChatMessage(role="user", content=data.problem_text)])
                outcome.topics = list(result.value.topics)
                outcome.cost_sgd += result.cost_sgd
            except (InvalidModelOutput, ModelCallFailed):
                outcome.topics = []
        self._log(outcome, SolveState.CLASSIFY, started, topics=outcome.topics)

    async def generate_candidates(self, data: SolveInput, config: MultiPathConfig
                                  ) -> tuple[SolveOutcome, CandidateBatch]:
        """Experimental multi-path mode, Phase 1: the same classification, formalization and solver prompt as
        `run_solve`, then several independent candidates (app/agents/multipath.py). Nothing is selected or verified
        here yet, so this is not used to answer students (see Settings.reasoning_mode)."""
        outcome = SolveOutcome(state=SolveState.CLASSIFY, topics=[t for t in data.topics if t in TOPICS],
                               policy_version=self.policy.version)
        await self.classify(data, outcome)
        await self.formalize(data, outcome)
        system = prompts.solve_system(self.policy, outcome.topics, prompts.variable_names(outcome.formalization))
        tier: Tier = "geometry_reasoning" if "geometry" in outcome.topics else "reasoning"
        outcome.state = SolveState.CANDIDATES
        started = time.monotonic()
        batch = await generate_candidates(
            self.gateway, CallContext(purpose="solve", user_id=data.user_id, job_id=data.job_id),
            problem=data.problem_text, system=system, topics=outcome.topics, tier=tier, config=config,
            timeout_seconds=config.timeout_seconds or self.call_timeout)
        outcome.cost_sgd += batch.cost_sgd
        outcome.attempts = sum(c.calls for c in batch.candidates)
        self._log(outcome, SolveState.CANDIDATES, started, **batch.diagnostics())
        outcome.state = SolveState.DONE
        return outcome, batch

    async def run_solve(self, data: SolveInput) -> SolveOutcome:
        # Diagnostic evidence (app/diagnostics/evidence.py, as diag): no-ops unless a diagnostic run is recording.
        with diag.span("solve_run", job_id=data.job_id, topics_given=data.topics, settings={
                "max_revisions": self.max_revisions, "question_budget_sgd": self.question_budget,
                "escalate_thinking": self.escalate_thinking, "time_budget_seconds": self.time_budget,
                "geometry_thinking_first": self.geometry_thinking_first, "critic": self.critic,
                "editor": self.editor, "call_timeout_seconds": self.call_timeout,
                "solve_max_tokens": self.solve_max_tokens, "formalize_max_tokens": self.formalize_max_tokens,
                "policy_version": self.policy.version}) as run_span, diag.attempts():
            outcome = await self._run_solve(data)
            run_span.set(state=outcome.state.value, error_code=outcome.error_code, topics=outcome.topics,
                         attempts=outcome.attempts, cost_sgd_reported=outcome.cost_sgd,
                         status=outcome.best.status if outcome.best else None,
                         final_solution_digest=lambda: diag.digest(outcome.best.solution if outcome.best else None),
                         final_solution=lambda: outcome.best.solution if outcome.best else None,
                         formalization=outcome.formalization, trace=outcome.trace, hints=outcome.hints,
                         acceptance=lambda: outcome.acceptance.record() if outcome.acceptance else None)
            return outcome

    async def _run_solve(self, data: SolveInput) -> SolveOutcome:
        outcome = SolveOutcome(state=SolveState.CLASSIFY, topics=[t for t in data.topics if t in TOPICS],
                               policy_version=self.policy.version)
        ctx = CallContext(purpose="solve", user_id=data.user_id, job_id=data.job_id)
        run_started = time.monotonic()

        await self.classify(data, outcome)

        # FORMALIZE (independent of the solver). A failure only means less verification.
        await self.formalize(data, outcome)

        variables = prompts.variable_names(outcome.formalization)
        system = prompts.solve_system(self.policy, outcome.topics, variables)
        messages = [ChatMessage(role="system", content=system),
                    ChatMessage(role="user", content=prompts.solve_user(data.problem_text))]
        geometry = "geometry" in outcome.topics
        tier: Tier = "geometry_reasoning" if geometry else "reasoning"

        # Escalation: the first attempt runs without hidden reasoning (fast, cheap). One attempt may switch it on
        # when the answer is wrong, missing, unsolved, or the reply was unusable. Geometry proofs start with it: the
        # non-reasoning attempt rarely finds the auxiliary construction, and a failed reasoning call falls back to
        # one plain attempt.
        thinking: bool | None = False if self.escalate_thinking else None
        thinking_used = False
        if geometry and self.escalate_thinking and self.geometry_thinking_first:
            thinking, thinking_used = True, True
        calls = 0
        while True:
            outcome.state = SolveState.SOLVE if calls == 0 else SolveState.REVISE
            calls += 1
            started = time.monotonic()
            # A failed thinking call is not repeated (it can take minutes), nor is a revision: one solution exists.
            retries = 0 if thinking or outcome.best is not None else None
            diag.next_attempt(index=calls, stage=outcome.state.value, tier=tier, thinking=thinking, max_retries=retries)
            try:
                try:
                    solved = await self.gateway.structured(tier=tier, ctx=ctx, output=ModelSolution,
                                                           max_tokens=self.solve_max_tokens, schema_name="solution",
                                                           messages=messages, temperature=0.2, thinking=thinking,
                                                           max_retries=retries, timeout_seconds=self.call_timeout)
                except BudgetRestricted:
                    # Restricted budget mode refuses the reasoning tier: degrade to the fast model.
                    tier = "fast"
                    self._log(outcome, outcome.state, started, degraded="budget_restricted")
                    solved = await self.gateway.structured(tier=tier, ctx=ctx, output=ModelSolution,
                                                           max_tokens=self.solve_max_tokens, schema_name="solution",
                                                           messages=messages, temperature=0.2, thinking=False,
                                                           max_retries=retries, timeout_seconds=self.call_timeout)
            except (BudgetExceeded, UserBudgetExceeded):
                if outcome.best is None:
                    raise
                self._log(outcome, outcome.state, started, stopped="budget")
                diag.annotate_attempt(outcome="stopped_budget")
                break
            except (InvalidModelOutput, ModelCallFailed) as exc:
                outcome.cost_sgd += exc.cost_sgd
                self._log(outcome, outcome.state, started, error=exc.code, thinking=thinking,
                          cost_sgd=str(exc.cost_sgd))
                diag.annotate_attempt(outcome="no_solution", error_code=exc.code, charged_sgd=exc.cost_sgd,
                                      provider_truncated=getattr(exc, "truncated", False))
                thinking_used = thinking_used or bool(thinking)  # a failed reasoning call is not tried again
                if self._can_escalate(thinking_used, calls, outcome, time.monotonic() - run_started):
                    thinking, thinking_used = True, True
                    continue
                # Every retry below must fit the question's cost cap (seen live: failed calls, each charged at its
                # reservation, took one problem to SGD 0.59 against a cap of 0.30).
                if outcome.cost_sgd + self._plain_cost() > self.question_budget:
                    self._log(outcome, SolveState.REVISE, time.monotonic(), skipped="question_budget")
                    if outcome.best is None:
                        outcome.state = SolveState.FAILED
                        outcome.error_code, outcome.error_message = exc.code, exc.message
                        return outcome
                    break
                if thinking and outcome.best is None and calls == 1:
                    thinking = False  # geometry started with reasoning and it failed (often a timeout): one plain try
                    continue
                if (outcome.best is None and calls <= self.max_revisions
                        and time.monotonic() - run_started < 1.5 * self.time_budget):
                    thinking = False  # nothing usable yet (e.g. malformed JSON): one more plain attempt
                    continue
                if (thinking and outcome.best is not None and calls <= self.max_revisions
                        and time.monotonic() - run_started < self.time_budget):
                    thinking = False  # the reasoning revision failed (often a timeout): same feedback, plain call
                    continue
                if outcome.best is None:
                    outcome.state = SolveState.FAILED
                    outcome.error_code, outcome.error_message = exc.code, exc.message
                    return outcome
                break
            if thinking:
                thinking_used = True
            call_seconds = time.monotonic() - started
            outcome.attempts += 1
            outcome.cost_sgd += solved.cost_sgd
            self._log(outcome, outcome.state, started, model=solved.model, thinking=thinking,
                      cost_sgd=str(solved.cost_sgd))
            diag.annotate_attempt(outcome="solution", model=solved.model, charged_sgd=solved.cost_sgd,
                                  solution_digest=lambda value=solved.value: diag.digest(value), solution=solved.value)

            started = time.monotonic()
            verdicts, evidence, status = await verify_solution(outcome.formalization, solved.value, self.run,
                                                               outcome.trust)
            self._log(outcome, SolveState.VERIFY, started, status=status)
            diag.annotate_attempt(verification={"status": status, "verdicts": verdicts, "evidence": evidence})

            started = time.monotonic()
            curriculum = None
            if solved.value.solved:
                curriculum = check_curriculum(solution_texts(solved.value), solved.value.techniques, outcome.topics,
                                              self.policy)
            self._log(outcome, SolveState.CURRICULUM, started,
                      status=curriculum.status if curriculum else "NOT_CHECKED")
            diag.annotate_attempt(curriculum=lambda report=curriculum: None if report is None else {
                "status": report.status, "findings": report.findings, "policy_version": report.policy_version})

            # Finite modular claims written in the steps, checked exhaustively in a killable child process under one
            # deadline (verification/modular_claims.py). Computed ONCE per attempt: a refuted EXPLICIT claim is a
            # defect; the examiner reads the same analysis as notes. A timeout keeps completed checks, never confirms.
            claims = await modular_claims.analyse_bounded(solved.value)
            diag.annotate_attempt(modular_claims=claims.record)

            critique: Critique | None = None
            if self.critic and solved.value.solved and status != "INCORRECT":
                # A second agent checks every step like an examiner (a refuted answer needs no examiner). The written
                # equalities are checked exactly first (verification/equality_claims.py, bounded child process): its
                # refutations reach the examiner as notes only; nothing here blocks acceptance.
                equalities = await equality_claims.analyse_bounded(data.problem_text, solved.value)
                diag.annotate_attempt(equality_claims=equalities.record)
                started = time.monotonic()
                checked = await critique_solution(self.gateway, CallContext("critique", data.user_id, data.job_id),
                                                  data.problem_text, solved.value,
                                                  timeout_seconds=self.call_timeout or 150, claims=claims,
                                                  equalities=equalities)
                if checked is not None:
                    critique = checked.critique
                    outcome.cost_sgd += checked.cost_sgd
                self._log(outcome, SolveState.CRITIQUE, started,
                          verdict=critique.verdict if critique else "unavailable",
                          errors=sum(i.severity == "error" for i in critique.issues) if critique else None,
                          gaps=sum(i.severity == "gap" for i in critique.issues) if critique else None)

            attempt = Attempt(solved.value, verdicts, evidence, status, curriculum, critique,
                              repeated_steps(solved.value) + table_defects(solved.value)
                              + modular_claims.defects(claims),
                              reviewed_digest=diag.digest(solved.value) if critique is not None else None)
            if outcome.best is None or attempt.score() > outcome.best.score():
                outcome.best = attempt

            feedback = revision_feedback(attempt)
            hard = status in ("INCORRECT", "UNSOLVED") or not solved.value.solved or any(
                "chưa nêu" in v.reason_vi for v in verdicts) or any(
                i.severity == "error" for i in (critique.issues if critique else [])) or bool(attempt.defects)
            escalate = hard and self._can_escalate(thinking_used, calls, outcome, time.monotonic() - run_started)
            if not solved.value.solved and escalate:
                feedback = ["Lời giải trước chưa giải được bài. Hãy suy nghĩ kỹ và giải lại từ đầu."]
            diag.annotate_attempt(examiner_available=critique is not None, defects=attempt.defects,
                                  became_best=outcome.best is attempt, hard=hard, escalate_next=escalate,
                                  revision_feedback=feedback)
            if not feedback or calls > self.max_revisions:
                break
            if outcome.cost_sgd + self._next_cost(escalate, solved.cost_sgd) > self.question_budget:
                self._log(outcome, SolveState.REVISE, time.monotonic(), skipped="question_budget")
                break
            # The student is waiting: a revision that would likely end past the time budget is not started.
            if not escalate and time.monotonic() - run_started + call_seconds > self.time_budget:
                self._log(outcome, SolveState.REVISE, time.monotonic(), skipped="time_budget")
                break
            thinking = True if escalate else (False if self.escalate_thinking else None)
            messages = [messages[0], ChatMessage(role="user", content=prompts.revise_user(
                data.problem_text, solved.value.model_dump_json(), feedback))]

        diag.end_attempts()

        # EDIT: a copy editor removes leftovers of scratch work (thinking aloud, abandoned attempts, broken fragments)
        # from the final text; it cannot change mathematics (enforced in app/agents/editor.py).
        if self.editor and outcome.best is not None and outcome.best.solution.solved:
            started = time.monotonic()
            edit_input = outcome.best.solution
            edited, cost = await edit_solution(self.gateway, CallContext("edit", data.user_id, data.job_id),
                                               data.problem_text, outcome.best.solution,
                                               timeout_seconds=self.call_timeout)
            outcome.cost_sgd += cost
            recheck = None
            if edited is not None and edited.parts_edited:
                best = outcome.best
                critique = remap_critique(best.critique, edited.step_map)
                reviewed = best.reviewed_digest  # until the examiner reads the edited text, notes are on the old one
                # The pre-edit blocking findings on text the edit kept (unchanged or trimmed, or the whole part): an
                # edit cannot repair mathematics, so they stay even if the re-read does not repeat them. A finding on
                # a step the edit deleted is about text no longer shown: the re-read of the exact edited version
                # decides, and the finding is recorded (Attempt.on_deleted_steps), not dropped silently.
                pre_edit = acceptance_policy.blocking_issues(best.critique, best.carried)
                gone = [i for i in pre_edit if step_deleted(i, edited.step_map)]
                before_edit = remap_issues([i for i in pre_edit if i not in gone], edited.step_map)
                carried = remap_issues(best.carried, edited.step_map)
                on_deleted = best.on_deleted_steps
                # POST-CLEANING VERIFICATION: the examiner reads the cleaned text again. A part with more errors or gaps
                # than before means the edit removed reasoning: the whole edit is reverted.
                recheck = "kept"
                if self.critic and best.critique is not None:
                    checked = await critique_solution(self.gateway, CallContext("critique", data.user_id, data.job_id),
                                                      data.problem_text, edited.solution,
                                                      timeout_seconds=self.call_timeout or 150)
                    if checked is None:
                        recheck = "unavailable"
                        if edited.steps_removed:  # deletions are not trusted without the examiner's re-read
                            edited, recheck = None, "reverted_unavailable"
                    else:
                        outcome.cost_sgd += checked.cost_sgd
                        before = Counter(i.part for i in best.critique.blocking)
                        after = Counter(i.part for i in checked.critique.blocking)
                        if any(after[part] > before[part] for part in after):
                            edited, recheck = None, "reverted"
                        else:
                            critique = checked.critique  # fresh, and already numbered on the edited steps
                            reviewed, carried = diag.digest(edited.solution), before_edit
                            on_deleted = [*best.on_deleted_steps, *gone]
                if edited is not None:
                    outcome.best = replace(
                        best, solution=edited.solution, critique=critique, reviewed_digest=reviewed, carried=carried,
                        on_deleted_steps=on_deleted,
                        curriculum=check_curriculum(solution_texts(edited.solution), edited.solution.techniques,
                                                    outcome.topics, self.policy))
            self._log(outcome, SolveState.EDIT, started, edited=edited is not None,
                      parts_edited=edited.parts_edited if edited else 0,
                      steps_removed=edited.steps_removed if edited else 0,
                      **({"recheck": recheck} if recheck else {}))
            diag.emit("edit_result", input_solution_digest=lambda: diag.digest(edit_input),
                      output_solution_digest=lambda: diag.digest(outcome.best.solution if outcome.best else None),
                      kept=edited is not None, recheck=recheck, parts_edited=edited.parts_edited if edited else 0,
                      steps_removed=edited.steps_removed if edited else 0, step_map=edited.step_map if edited else None)

        # ACCEPTANCE: may the final version of the best attempt be presented as a lesson? Decided on the exact text
        # that would be shown, before the remaining findings are written into its verdicts.
        if outcome.best is not None:
            outcome.acceptance = outcome.best.acceptance()
            diag.emit("acceptance", **outcome.acceptance.record())
            if not outcome.acceptance.accepted:
                self._log(outcome, SolveState.HINTS, time.monotonic(),
                          skipped=f"not_accepted:{outcome.acceptance.reason}")
            mark_remaining_issues(outcome.best)

        # HINTS: derived once from an accepted solution, checked so they never reveal the answer. A withheld attempt
        # gets none: hints from a flawed solution would teach its mistake.
        if outcome.best is not None and outcome.acceptance is not None and outcome.acceptance.accepted:
            outcome.state = SolveState.HINTS
            started = time.monotonic()
            try:
                generated = await generate_hints(self.gateway, CallContext("hints", data.user_id, data.job_id),
                                                 data.problem_text, outcome.best.solution, outcome.topics, self.policy)
                outcome.hints = generated.hints
                outcome.cost_sgd += generated.cost_sgd
                self._log(outcome, SolveState.HINTS, started, hints=len(generated.hints), dropped=generated.dropped)
            except (BudgetExceeded, UserBudgetExceeded, BudgetRestricted):
                self._log(outcome, SolveState.HINTS, started, skipped="budget")

        outcome.state = SolveState.DONE
        logger.info("solve_done", extra={"attempts": outcome.attempts, "cost_sgd": str(outcome.cost_sgd),
                                         "status": outcome.best.status if outcome.best else None})
        return outcome
