"""Typed contracts between the orchestrator stages and the models.

Two model outputs are kept independent on purpose:
- `Formalization` (fast model) turns the problem statement into checkable templates, WITHOUT solving it.
- `ModelSolution` (reasoning model) solves it and gives each answer in machine-readable form.
Verification plugs the solver's answer into the independent template, so a solver cannot "verify" itself
with a true but irrelevant claim.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, ValidationError, field_validator

from ..diagnostics import evidence
from ..geometry.dsl import GeometrySpec

PIPELINE_VERSION = "solve-2026.11.5"

Domain = Literal["real", "rational", "integer", "positive_integer", "natural"]
Expr = Annotated[str, Field(max_length=400, description="Plain ASCII maths, explicit *, ^ for powers, e.g. 2*x^2-3")]
Assignment = dict[str, Expr]


class _Template(BaseModel):
    variables: list[str] = Field(default_factory=list, max_length=8)

    @field_validator("variables")
    @classmethod
    def _names(cls, value: list[str]) -> list[str]:
        for name in value:
            if not name.replace("_", "").isalnum() or not name[:1].isalpha() or len(name) > 16:
                raise ValueError(f"invalid variable name: {name}")
        return value


class SolveTemplate(_Template):
    kind: Literal["solutions"]
    equations: list[Expr] = Field(min_length=1, max_length=8)
    conditions: list[Expr] = Field(default_factory=list, max_length=8)
    domain: Domain = "real"


class ValueTemplate(_Template):
    kind: Literal["value"]
    expression: Expr
    relations: list[Expr] = Field(default_factory=list, max_length=6,
                                  description="Equations the variables satisfy (empty if none).")


class CountTemplate(BaseModel):
    kind: Literal["count"]
    ranges: dict[str, list[int]] = Field(description="Each integer variable → [low, high] inclusive.")
    conditions: list[Expr] = Field(default_factory=list, max_length=10)
    distinct: bool = False
    ordered: bool = True


class ExtremumTemplate(_Template):
    kind: Literal["extremum"]
    objective: Expr
    sense: Literal["min", "max"]
    conditions: list[Expr] = Field(default_factory=list, max_length=8)
    positive: bool = False
    domain: Domain = "real"


class InequalityTemplate(_Template):
    kind: Literal["inequality"]
    statement: Expr = Field(description="The inequality to prove, e.g. 1/a+1/b>=2")
    conditions: list[Expr] = Field(default_factory=list, max_length=8)
    positive: bool = False
    domain: Domain = "real"


class IdentityTemplate(_Template):
    kind: Literal["identity"]
    lhs: Expr
    rhs: Expr
    conditions: list[Expr] = Field(default_factory=list, max_length=6)
    positive: bool = False


class DivisibilityTemplate(_Template):
    kind: Literal["divisibility"]
    expression: Expr
    divisor: Expr
    conditions: list[Expr] = Field(default_factory=list, max_length=6)
    domain: Domain = "integer"


class ParameterTemplate(_Template):
    """A property of the roots of an equation with a parameter, true for exactly a finite set of parameter values:
    'tìm m để phương trình có hai nghiệm x1, x2 thỏa mãn …' or 'chứng minh … khi và chỉ khi m = …'. `variables` is
    the parameter alone; the answer (or `values`, for a proof) is the full set of parameter values."""
    kind: Literal["parameter"]
    equation: Expr = Field(description="The equation in the unknown, with the parameter, e.g. x^2-2*(m+1)*x+2*m=0")
    unknown: str = Field(max_length=16, description="The equation's unknown, e.g. x")
    roots: list[str] = Field(min_length=1, max_length=4, description="Names the problem gives the roots, e.g. x1, x2")
    distinct: bool = Field(default=False, description="True for 'nghiệm phân biệt'")
    property: list[Expr] = Field(default_factory=list, max_length=4,
                                 description="Relations the roots must satisfy (empty: the roots just exist)")
    conditions: list[Expr] = Field(default_factory=list, max_length=4, description="Conditions on the parameter")
    domain: Literal["real", "integer"] = "real"
    values: list[Expr] = Field(default_factory=list, max_length=8,
                               description="For a proof 'khi và chỉ khi m = …': the stated values; else empty")

    @field_validator("variables")
    @classmethod
    def _one_parameter(cls, value: list[str]) -> list[str]:
        if len(value) != 1:
            raise ValueError("variables must be exactly the parameter, e.g. [\"m\"]")
        return value


class GeometryTemplate(BaseModel):
    kind: Literal["geometry"]
    spec: GeometrySpec


class ExampleTemplate(_Template):
    kind: Literal["example"]
    conditions: list[Expr] = Field(min_length=1, max_length=10)


Template = Annotated[
    SolveTemplate | ValueTemplate | CountTemplate | ExtremumTemplate | InequalityTemplate | IdentityTemplate
    | DivisibilityTemplate | ExampleTemplate | ParameterTemplate | GeometryTemplate,
    Field(discriminator="kind"),
]
TaskKind = Literal["solve", "compute", "count", "extremum", "prove", "construct", "other"]


class PartFormalization(BaseModel):
    label: str = Field(max_length=16, description="Subpart label as in the problem ('a)'), or '' if none.")
    task: TaskKind
    template: Template | None = Field(description="null when the part cannot be expressed by a template.")

    @field_validator("task", mode="before")
    @classmethod
    def _kind_given_as_task(cls, value: object) -> object:
        """Seen live: the template kind written as the task ("parameter" for 'tìm m'). A 'tìm m' is a solve task."""
        return "solve" if value == "parameter" else value


class Formalization(BaseModel):
    parts: list[PartFormalization] = Field(min_length=1, max_length=12)
    figure: GeometrySpec | None = Field(
        default=None, description="Geometry problem whose parts use no 'geometry' template (e.g. a maximum written "
                                  "as an algebraic extremum): the figure's objects and givens, so it can be drawn. "
                                  "null otherwise.")


class FormalizationReply(BaseModel):
    """The formalizer's reply before each part is validated on its own, so a malformed template (an over-long id, a
    relation listed as an object) costs that part's template only, not the whole formalization. The model is shown
    the strict `Formalization` schema."""

    parts: list[dict[str, Any]] = Field(min_length=1, max_length=12)
    figure: dict[str, Any] | None = None

    @classmethod
    def model_json_schema(cls, *args: Any, **kwargs: Any) -> dict[str, Any]:
        return Formalization.model_json_schema(*args, **kwargs)

    def split(self) -> tuple[Formalization | None, list[str]]:
        """The parts that validate (a part whose template does not keeps template=None) and the schema problems."""
        parts: list[PartFormalization] = []
        problems: list[str] = []
        for raw in self.parts:
            try:
                parts.append(PartFormalization.model_validate(raw))
                continue
            except ValidationError as exc:
                where = f"part '{raw.get('label')}'" if raw.get("label") else "the problem"
                errors = [f"{'.'.join(str(x) for x in e['loc'])}: {e['msg']} (got {str(e.get('input'))[:60]!r})"
                          for e in exc.errors(include_url=False)[:4]]
                problems.append(f"{where}: does not match the schema: " + "; ".join(errors))
            try:
                parts.append(PartFormalization.model_validate({**raw, "template": None}))
            except ValidationError:
                pass  # not even a label and a task: the part is left out
        figure = None
        if self.figure:
            try:
                figure = GeometrySpec.model_validate(self.figure)
            except ValidationError as exc:
                errors = [f"{'.'.join(str(x) for x in e['loc'])}: {e['msg']}"
                          for e in exc.errors(include_url=False)[:4]]
                problems.append("figure: does not match the schema: " + "; ".join(errors))
        return (Formalization(parts=parts, figure=figure) if parts else None), problems


AnswerKind = Literal["solution_set", "value", "count", "extremum", "proof", "construction", "other"]


MAX_STEPS = 40


def merge_steps(steps: list[str], limit: int) -> list[str]:
    """Join consecutive steps into `limit` groups as even as possible, in order; every step's text is kept intact."""
    size, extra = divmod(len(steps), limit)
    groups, start = [], 0
    for index in range(limit):
        end = start + size + (1 if index < extra else 0)
        groups.append("\n".join(step.strip() for step in steps[start:end]))
        start = end
    return groups


class MachineAnswer(BaseModel):
    solutions: list[Assignment] | None = Field(
        description="Every solution as {variable: value}; [] means no solution. null if not a solution set.")
    value: Expr | None = Field(description="The number/expression/count/optimum, as plain maths. null if none.")
    point: Assignment | None = Field(description="Where an optimum is attained, or a construction's witness.")


class PartSolution(BaseModel):
    label: str = Field(max_length=16, description="Subquestion label exactly as in the problem ('a)'); '' if the "
                                                  "problem has no subquestions.")
    answer_kind: AnswerKind
    final_answer_latex: str = Field(max_length=2000, description="Vietnamese answer sentence with LaTeX in $...$.")
    machine_answer: MachineAnswer
    steps: list[str] = Field(min_length=1, max_length=MAX_STEPS,
                             description="Numbered-in-order Vietnamese steps with LaTeX in $...$.")

    @field_validator("steps", mode="before")
    @classmethod
    def _fit_long_step_lists(cls, value: object) -> object:
        """Seen live (2026-11-28, hanoi-2025-chuyen/III.1b): 4 of 4 plain solver replies were otherwise valid but had
        50-59 steps, so the 40-step limit discarded them (and the JSON repair produced 56 and 50). Lossless recovery:
        consecutive steps are joined (one per line, order and text kept) into at most MAX_STEPS. Nothing else changes:
        the answer is still judged by the tools, the curriculum check and the examiner."""
        if isinstance(value, list) and len(value) > MAX_STEPS and all(isinstance(v, str) for v in value):
            merged = merge_steps(value, MAX_STEPS)
            evidence.emit("steps_merged", steps_returned=len(value), steps_kept=len(merged))
            return merged
        return value


class ModelSolution(BaseModel):
    solved: bool
    unsolved_reason_vi: str | None = Field(max_length=500)
    approach_vi: str = Field(max_length=1200, description="One or two sentences: the main idea of the solution.")
    techniques: list[str] = Field(max_length=12, description="Ids from the allowed-technique list.")
    parts: list[PartSolution] = Field(max_length=12)


HintLevel = Literal["concept", "observation", "strategy", "key_step"]


class Hint(BaseModel):
    level: HintLevel
    text_vi: str = Field(max_length=800, description="Vietnamese hint with LaTeX in $...$.")


class HintSet(BaseModel):
    hints: list[Hint] = Field(min_length=1, max_length=5)


# --- results ------------------------------------------------------------------------------------------------

VerificationStatus = Literal["VERIFIED", "PARTIALLY_VERIFIED", "UNVERIFIED", "INCORRECT", "UNSOLVED"]
CurriculumStatus = Literal["COMPLIANT", "COMPLIANT_WITH_WARNINGS", "NON_COMPLIANT", "NOT_CHECKED"]


class EvidenceOut(BaseModel):
    part: str
    source: Literal["formalization"]
    kind: str
    outcome: Literal["confirmed", "refuted", "inconclusive", "error"]
    strength: Literal["exact", "exhaustive", "bounded", "sampled", "none"]
    detail: str
    data: dict[str, object] | None = None


class PartVerdict(BaseModel):
    label: str
    status: VerificationStatus
    reason_vi: str


class CurriculumFindingOut(BaseModel):
    rule_id: str
    severity: Literal["prohibited", "discouraged", "style"]
    message: str
    excerpt: str | None = None
