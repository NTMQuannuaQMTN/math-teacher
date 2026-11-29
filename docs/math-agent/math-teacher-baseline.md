# Math Teacher: two-question baseline diagnosis

Date of runs: 2026-11-27 (UTC 13:01–13:19). Repository `NTMQuannuaQMTN/math-teacher`, branch `sprint/model-research`.
This is a diagnosis only. No model, prompt, solver, infrastructure or deployment setting was changed.

> **Read §8 first if you are reviewing the numbers.** My diagnostic harness had a bug: its entry point had no
> `if __name__ == "__main__":` guard. It invalidated the *verification* step of both runs. Every number below is
> labelled as recorded, re-computed offline, or estimated, and §8 explains what was affected.

---

## 1. Executive summary

| | Easy: `hcm-2025-thuong/2b` (Vi-ét) | Hard: `hanoi-2025-chuyen/III.1b` (minimum under a cyclic constraint) |
| --- | --- | --- |
| Reference answer | 57/4 (official marking guide) | 8 (teacher solution) |
| App's final answer | **57/4: correct**, valid, curriculum-compliant | **12: wrong.** Its own step 4 derives 8 and then the final answer says 12. |
| Status the app assigns to this output | VERIFIED (re-computed; the run recorded UNVERIFIED because of my harness) | INCORRECT (re-computed; the run recorded UNVERIFIED because of my harness) |
| Wall time (recorded) | 67.4 s (≈48 s without the harness artefact; estimate) | 1,044.6 s (17.4 min) |
| Provider calls (ledger) | 9 (2 failed with HTTP 5xx) | 19 (10 failed with HTTP 5xx) |
| Cost (ledger) | SGD 0.182, of which 0.163 (90%) was charged for 2 failed calls | SGD 0.381, of which 0.233 (61%) was charged for 10 failed calls |

Main findings, all with direct evidence:

1. **The hard question's time went into solver replies that were thrown away.** 902 s of 1,045 s (86%) were spent on three long
   solver calls whose output was discarded:
   - a reply that failed the JSON schema twice (141.6 s, then a 79.7 s repair);
   - an 18,285-token *thinking* reply (435.2 s) lost because its JSON repair call hit two instant 5xx errors;
   - a reply cut off at the 8,000-token output limit (238.2 s).

   Only the fourth attempt (103.8 s) was usable.
2. **The plain (non-thinking) solver writes its scratch work into the student-facing steps.** This happens despite the prompt
   rule against it ([prompts.py:139-142](services/api/app/solvers/prompts.py#L139-L142)). The usable hard reply's step 4 is a
   long exploration that contains:
   - "Chờ đã, tính lại …" and "Không.";
   - a derivative ("Ta dùng đạo hàm (không được dùng)");
   - a correct proof that the minimum is 8.

   The final answer field says 12 at the point (2, 2, 2). That point violates the constraint: (a−b)(b−c)(c−a) = 0, not 16.
   The same family of failure happened on 2026-11-18: answer 12 at (2, 0, −2).
3. **SoCLaaS returned instant HTTP 5xx on 12 of 28 calls (43%).** The app charges every failed call its full reservation, so on the
   hard question the SGD 0.30 per-question cap was reached largely on failures. The revision that would have fixed the answer
   was then skipped (`skipped: question_budget`).
4. **The examiner raised a false alarm on the correct easy solution** ("has_issues", 2 errors). That started a reasoning revision
   whose two failed calls produced 90% of the easy question's cost. The examiner's report on that attempt is not stored, so the
   alleged errors cannot be inspected.
5. **The deterministic verifier works when it runs correctly.** Offline, in 0.17 s, it refutes the hard answer exactly: the claimed
   minimum point violates the hypothesis. It confirms 57/4 exactly in 0.64 s.

Two questions are diagnostic cases, not an accuracy benchmark. The hard item was answered correctly in three October runs on older
pipelines (§5.6).

## 2. Environment and reproducibility

| Item | Value |
| --- | --- |
| Branch / HEAD | `sprint/model-research` @ `28c3748` ("update", 2026-11-18 00:29 +0800) |
| Working tree | **Uncommitted work present and preserved:** 12 modified tracked files (+571/−71 lines) and 20 untracked files. The code that ran is HEAD plus this diff. Fingerprint: first 16 hex characters of `sha256(git diff HEAD)` = `1a547597b40e0404`. |
| Pipeline version | `PIPELINE_VERSION = "solve-2026.11.4"` ([schemas.py:18](services/api/app/solvers/schemas.py#L18); uncommitted bump) |
| Provider | SoCLaaS `https://soclaas-api.comp.nus.edu.sg/v1`, key configured (not shown) |
| Models (from [config/models.json](services/api/config/models.json), routing) | reasoning / solve / examiner: **`qwen3.8:27b`**; fast / formalize / edit / hints: **`qwen3.6:35b`**; OCR: `qwen3.8:27b` |
| Prices used by the ledger | qwen3.8:27b USD 0.404351 / 2.365332 per M tokens (in/out); qwen3.6:35b USD 0.41181 / 1.456571; FX 1.35 SGD/USD |
| Effective settings (read via `get_settings()`, equal to code defaults in [config.py](services/api/app/config.py)) | `solve_max_revisions=4` (l.76), `solve_critic_enabled=True` (l.78), `solve_editor_enabled=True` (l.80), `solve_escalate_thinking=True` (l.82), `solve_time_budget_seconds=2400` (l.85), `solve_call_timeout_seconds=840` (l.88), `question_budget_sgd=0.30` (l.75), `soclaas_max_retries=1` (l.43), `daily_budget_sgd=10.00` / restricted 9.00 / warning 7.00 (l.59-61), `reservation_ttl_seconds=1200` (l.65), `reasoning_mode="single"` (l.107; multi-path disabled, enforced by the validator at l.141) |
| Other limits in code | solve output cap 8,000 tokens ([orchestrator.py:244](services/api/app/agents/orchestrator.py#L244)); thinking output cap 24,000 (models.json); check sandbox timeout 10 s ([sandbox.py:17](services/api/app/tools/sandbox.py#L17)); one quick retry for an instant failure ([gateway.py:149, 211-237](services/api/app/providers/gateway.py#L211-L237)); one JSON repair round ([gateway.py:271-310](services/api/app/providers/gateway.py#L271-L310)) |
| Budget state | 2026-11-27 ledger before the runs: spent SGD 0, reserved 0. Budget controls were not changed. |
| Local services | Docker Desktop was not running. I started it and ran `docker compose up -d postgres`, the existing service with its existing volume. Stored data was intact (2,006 ledger rows, 39 solutions). No configuration was changed. The API server and worker were not started. |

**How the solves were run.** [`app/workers/solve_job.py:52`](services/api/app/workers/solve_job.py#L52) runs
`build_orchestrator(c).run_solve(SolveInput(text, topics, owner, job_id))`. I made that same call from a script, with a fresh
random `job_id`, so that every provider call can be read back from the `llm_calls` ledger.

- **Cache:** this path never consults the solution cache, which lives in
  [`app/solvers/service.py:53-86`](services/api/app/solvers/service.py#L53-L86). The app's supported bypass is `force: true` on
  `POST …/solve` ([routes.py:217](services/api/app/api/v1/routes.py#L217)), and `scripts/evaluate.py` uses the same direct call.
  No stored data was deleted.
- **What this path skips:** OCR, question review, the job queue and persisting the `solutions` row. Topics came from the
  benchmark item (`algebra`), the same way a confirmed question passes its topics, so the classify model call was skipped in both
  runs.

Reproduce from `services/api` with the script below. **Keep the `__main__` guard**: its absence caused the defect described in
§8.

```python
import asyncio, json, sys, uuid
from sqlalchemy import select
from app.agents.orchestrator import SolveInput
from app.config import get_settings
from app.container import build_container
from app.models import LlmCall
from app.workers.solve_job import build_orchestrator

async def main(item_id: str) -> None:
    item = next(json.loads(l) for l in open("../../benchmarks/authentic/exams-2023-2026.jsonl")
                if json.loads(l)["id"] == item_id)
    c = build_container(get_settings()); job = uuid.uuid4()
    out = await build_orchestrator(c).run_solve(SolveInput(item["problem_text"], [item["topic"]], None, job))
    async with c.db.sessionmaker() as s:
        calls = (await s.scalars(select(LlmCall).where(LlmCall.job_id == job))).all()
    print(out.trace, out.best.status if out.best else None, len(calls))
    await c.aclose()

if __name__ == "__main__":   # REQUIRED: the check sandbox's forkserver children re-import __main__
    asyncio.run(main(sys.argv[1]))
```

**Documentation vs. current code.**

| Document | Status |
| --- | --- |
| [docs/math-agent/baseline.md:23](docs/math-agent/baseline.md#L23) says the examiner is not re-run after cleaning | Outdated. The uncommitted [orchestrator.py:586-604](services/api/app/agents/orchestrator.py#L586-L604) re-runs it and reverts edits that add blocking issues. |
| [benchmarks/REPORT.md](benchmarks/REPORT.md) | Stale. It covers runs from 2026-10-21 and 2026-10-29, before the examiner loop, streaming, the editor and the current limits. |
| `benchmarks/results/eval-baseline-v1.metrics.json` | Stale. Computed when the run had 2 rows; the JSONL has 11 of 25. The run stopped on 2026-11-18 and was never resumed. |
| [docs/math-agent/PROGRESS.md](docs/math-agent/PROGRESS.md) says baseline-v1 is "in progress" | Not running: stopped at 11/25. |

## 3. Two-question results table

| Field | Easy `hcm-2025-thuong/2b` | Hard `hanoi-2025-chuyen/III.1b` |
| --- | --- | --- |
| Split | dev (`benchmarks/splits/v1.json`) | dev |
| Reference answer (source) | 57/4: Sở GD&ĐT TP.HCM *Đáp án và hướng dẫn chấm*, PDF p.3 (`answer_status: official`) | 8, equality at (−2, 0, 2): teacher solution by CLB Toán Cơ Sở, PDF p.3 (`answer_status: teacher`) |
| Final answer shown | "Vậy giá trị của biểu thức $A$ là $\frac{57}{4}$." | "Giá trị nhỏ nhất của $P$ là $12$." (machine point a=b=c=2) |
| Answer correct | **Yes** | **No** |
| Explanation valid | Yes | No: contradictory, contains an invalid case analysis, prohibited method, self-talk |
| Curriculum | COMPLIANT; same method as the official guide | NON_COMPLIANT: `calculus` (derivative), `self_talk` |
| Verification recorded in run | UNVERIFIED: "Kiểm tra quá thời gian cho phép" (**harness artefact**, §8) | UNVERIFIED: same artefact, plus the examiner's contradiction finding |
| Verification for this output (offline re-run, no model calls) | **VERIFIED**: exact, "Tính trực tiếp: giá trị bằng 57/4.", 0.64 s | **INCORRECT**: exact, "Điểm đạt cực trị không thỏa mãn điều kiện đề bài.", 0.17 s |
| Wall time (recorded) | 67.4 s | 1,044.6 s |
| Solver attempts (trace) | 3 solve calls (1 ok, 1 failed, 1 ok); 1 revision used | 4 solve calls (3 failed or unusable, 1 usable); revision 5 skipped for budget |
| Provider calls (ledger) | 9: 7 ok, 2 HTTP 5xx | 19: 9 ok, 10 HTTP 5xx |
| Tokens (ledger, successful calls) | prompt 23,325 / completion 1,984 | prompt 45,176 / completion 38,727 |
| Cost: orchestrator-reported / ledger | SGD 0.181911 / 0.181911 | SGD 0.317141 / **0.380917** (cap is 0.30) |
| First identifiable maths error | None found | Step 4, see §5.4 |

## 4. Easy question: `hcm-2025-thuong/2b`

### 4.1 Question

As stored in `benchmarks/authentic/exams-2023-2026.jsonl`; checked against the paper image (Bài 2, PDF p.1):

> Cho phương trình $2x^2-7x+4=0$ có hai nghiệm phân biệt $x_1,x_2$. Không giải phương trình, hãy tính giá trị của biểu thức
> $A=x_1(3x_2+x_1)+x_2^2$.

**Why "easy":** this is from the general (đại trà) grade-10 entrance exam. It's a one-step Vi-ét computation worth 0.75 points,
and it was VERIFIED in 67 s on 2026-11-18 (baseline-v1 row).

### 4.2 Trusted reference

Source: the Sở's official marking guide, from `source_url` in `benchmarks/authentic/sources.json`
(`hcm-2025-thuong-de-hdc`). I fetched it once, rendered it locally, and did not add it to the repository. Transcription:

> b) Theo hệ thức Vi-ét $x_1+x_2=-\frac ba=\frac72$, $x_1x_2=\frac ca=2$ (0,25 điểm).
> $A=3x_1x_2+x_1^2+x_2^2=3x_1x_2+(x_1+x_2)^2-2x_1x_2$ (0,25 điểm) $=\frac{57}{4}$ (0,25 điểm).

I checked this independently with SymPy: A = 57/4 for either labelling of the roots.

### 4.3 App output (final attempt; full text in Appendix A.4)

- **Steps:**
  1. Δ = 17 > 0.
  2. Vi-ét: S = 7/2, P = 2.
  3. A = 3x₁x₂ + x₁² + x₂².
  4. x₁² + x₂² = 33/4.
  5. A = 6 + 33/4 = 57/4.
  6. Conclusion.
- **Final answer:** 57/4.
- **Hints (4):** concept → observation → strategy → key step. None of them reveals the value.
- **Examiner on the final attempt:** "correct".

### 4.4 Mathematical review

- **Answer:** correct.
- **Explanation:** valid, with every step justified.
- **Method:** the same as the official guide, using only Grade 9 tools (Vi-ét, the identity for x₁² + x₂²). The curriculum check
  found nothing.
- **First mathematical error:** none.

**Examiner false alarm (unresolved).** The examiner marked the *first* attempt "has_issues" with **2 errors** (trace row 6).
That first attempt's text and its examiner report are not stored: only the best attempt is kept. So I cannot tell whether the
first attempt had a real defect. The resubmitted solution has the same answer and method, and the examiner then accepted it in
0.8 s. **Needs human review** if the first-attempt text can be recovered; with current instrumentation it cannot.

### 4.5 Timing (recorded unless marked)

| Stage | Duration | Notes |
| --- | --- | --- |
| Classify | 0 s | Topics supplied, no call |
| Formalize | 2.3 s | Fast model, `value` template with the Vi-ét relations. Prompt 9,822 tokens (the formalizer prompt includes the full geometry spec section). |
| Solve, attempt 1 (plain) | 11.2 s | 606 output tokens |
| Verify | 10.4 s | **Artefact**: the real check takes 0.64 s (§8) |
| Curriculum | 3 ms | COMPLIANT |
| Examiner | 9.1 s | has_issues, 2 errors (see §4.4) |
| Revision 1 (thinking) | 3.6 s | Two instant HTTP 5xx: original plus quick retry. Charged SGD 0.0817 each, the reservation of a thinking call. |
| Revision 2 (plain) | 16.8 s | 625 output tokens |
| Verify | 10.0 s | **Artefact** |
| Examiner | 0.8 s | correct |
| Copy editor | 0.7 s | No change |
| Hints | 2.5 s | 4 hints |
| **Total** | **67.4 s recorded**; ≈48 s without the two artefact timeouts (**estimate**) | |

## 5. Hard question: `hanoi-2025-chuyen/III.1b`

### 5.1 Question

As stored; checked against the paper image, Câu III, PDF p.1:

> Với các số thực $a,b,c$ thỏa mãn $a^2b+b^2c+c^2a+16=ab^2+bc^2+ca^2$. Tìm giá trị nhỏ nhất của biểu thức $P=a^2+b^2+c^2$.

**Transcription note.** On the paper, III.1 has a part **a)** "Chứng minh $(a-b)(b-c)(c-a)=16$" before b). The benchmark item gives
only the stem and part b, so the app solves without that stepping stone. Both items are marked
`transcription_status: transcribed_needs_review`.

**Why "hard" and why this one:**
- It's from the chuyên Toán paper and is an extremum question with a cyclic, non-symmetric constraint.
- It has a **documented failure** in the current pipeline family (§5.6).
- It's in the dev split, not the held-out test split.

### 5.2 Trusted reference

Source: teacher solution by CLB Toán Cơ Sở, pages 1–6 of the source PDF
(`hanoi-2025-chuyen-de-giai` in `sources.json`), rendered locally. Transcription of the solution:

> a) … $\Leftrightarrow (a-b)(b-c)(c-a)=16$.
> b) Ta có $(a-b)(b-c)(c-a)=16$. Không mất tính tổng quát, giả sử $a=\min\{a,b,c\}$. Đặt $x=b-a,\ y=c-b \Rightarrow c-a=x+y>0$.
> Khi đó $xy(x+y)=16$, thì $xy>0$. Ta có $16=xy(x+y)\le\frac{(x+y)^2}{4}(x+y)=\frac{(x+y)^3}{4}\Leftrightarrow x+y\ge4$.
> $3P=3(a^2+b^2+c^2)=(a+b+c)^2+(a-b)^2+(b-c)^2+(c-a)^2$. Suy ra $3P\ge x^2+y^2+(x+y)^2\ge\frac32(x+y)^2\ge24$. Do đó $P\ge8$.
> Vậy GTNN của $P$ là 8 và dấu bằng xảy ra chẳng hạn khi $a=-2,\ b=0,\ c=2$.

Independent check (SymPy):
- The identity $ab^2+bc^2+ca^2-(a^2b+b^2c+c^2a)=(a-b)(b-c)(c-a)$ holds.
- At (−2, 0, 2) the product is 16 and P = 8.
- A numeric search over the constraint gives min P ≈ 8.000.

**Note on the reference's WLOG step.** "Giả sử a = min" is valid because the constraint and P are invariant under the cyclic
shift a→b→c→a, which brings the minimum to a.

### 5.3 App output (final, post-editor; full text in Appendix B.4)

- **`approach_vi`:** "Biến đổi điều kiện đã cho thành dạng tích các hiệu bình phương, từ đó suy ra $a=b=c$. …". This is false;
  the solution's own step 5 notes that a = b = c gives 0 = 16.
- **Final answer:** "Giá trị nhỏ nhất của $P$ là $12$." `machine_answer`: value `12`, point `{a: 2, b: 2, c: 2}`.
- **Steps 1–3:** a correct rearrangement and a correct proof of the identity, giving $(a-b)(b-c)(c-a)=16$.
- **Step 4:** a long exploration that:
  - tries WLOG a ≥ b ≥ c, finds a contradiction, and enumerates the orders;
  - treats the order a > c > b;
  - minimises over a shift parameter t (vertex of a parabola), giving $P\ge\frac23(x^2+xy+y^2)=\frac23\left(u^2-\frac{16}{u}\right)$;
  - tries Cô-si ("Cách này chưa trực tiếp …");
  - uses a derivative ("Ta dùng đạo hàm (không được dùng)", $k'(u)$, $k''(u)$);
  - factors $u^3-12u-16=(u-4)(u+2)^2$;
  - shows $u\ge4$ from the discriminant;
  - concludes "Vậy giá trị nhỏ nhất của $P$ là 8", equality at (2, −2, 0).
- **Step 5:** re-checks (2, −2, 0), and ends "Tôi đã chứng minh $P\ge8$. Vậy đáp án là 8."
- **Examiner (final attempt):** has_issues.
  - **error:** "Kết luận cuối cùng … là 12, trong khi phần lập luận … là 8";
  - **presentation:** self-talk;
  - **presentation:** derivative.

  This finding is correct.
- **Hints (4):** generated in this run. In the real app path they would not be generated, because the status would be INCORRECT
  (§8).

### 5.4 Mathematical review

- **Final answer:** incorrect (12 vs 8). The machine point (2, 2, 2) gives $(a-b)(b-c)(c-a)=0\ne16$.
- **Explanation:** invalid as a whole, and self-contradictory.

The underlying derivation in step 4 is essentially a correct alternative proof that the minimum is 8: minimise over the common
shift, then $u=x+y\ge4$. It is buried in scratch work.

**First identifiable error.** Step 4:

> "Xét các số $a, b, c$. Không mất tính tổng quát, giả sử $a \ge b \ge c$."

This WLOG is invalid. The hypothesis is only cyclically symmetric, and swapping two variables changes the sign of
$(a-b)(b-c)(c-a)$. With $a\ge b\ge c$ the product is ≤ 0, which contradicts = 16. The text notices this
("giả sử $a \ge b \ge c$ là không đúng") and abandons it.

**First error left standing.** In the same step's case list:

> "Giả sử $c > a > b$. Khi đó $a-b < 0, b-c < 0, c-a > 0$. Tích dương. Thỏa mãn."

If $c>a>b$ then $a-b>0$, so the product is negative and this order is **not** admissible. The admissible orders are $a>c>b$,
$b>a>c$ and $c>b>a$, the three cyclic rotations of one order. The solution then treats only $a>c>b$ and never says why the other
orders reduce to it. That is a gap, fixable by cyclic invariance.

**Decisive error.** The stated result: "Giá trị nhỏ nhất của $P$ là $12$" with point $(2,2,2)$, which contradicts the step's own
conclusion of 8 and violates the hypothesis.

**Curriculum.**
- The derivative ($k'(u)$, $k''(u)$) is outside the Grade 9 programme. Policy rule `calculus`,
  [policy_v1.json:261](services/api/app/curriculum/policy_v1.json#L261).
- Self-talk is rule `self_talk`, [policy_v1.json:380](services/api/app/curriculum/policy_v1.json#L380).
- The vertex formula $t=-\frac{b}{2a}$ for a general quadratic is normally Grade 10. Completing the square is the Grade 9
  equivalent. **Needs human review** on whether a marker would accept it.

### 5.5 Timing (recorded; per-call detail in Appendix B.2)

| Stage | Duration | What happened (ledger) |
| --- | --- | --- |
| Classify | 0 s | Topics supplied, no call |
| Formalize | 2.0 s | `extremum` template, correct condition |
| Solve, attempt 1 (plain) | **225.6 s** | 5xx, then quick retry ok: 141.6 s, 3,598 tokens. The reply failed schema validation (not truncated). JSON repair round: 5xx, retry ok, 79.7 s, 4,207 tokens, still invalid → `invalid_model_output`. |
| Attempt 2 (escalated, thinking on) | **438.4 s** | Ok in 435.2 s, **18,285 tokens**. The gateway then made a repair call, which happens only when a reply fails validation ([gateway.py:271-310](services/api/app/providers/gateway.py#L271-L310)). That repair hit two instant 5xx → `model_call_failed`. The whole reasoning was discarded. Raw reply not stored. |
| Attempt 3 (plain) | **238.2 s** | **8,000 tokens = the output cap** → truncated → `invalid_model_output`. No repair, by design: "a repair would hit the same output limit". |
| Attempt 4 (plain) | 106.4 s | 5xx, then retry ok: 103.8 s, 3,621 tokens. Usable JSON. |
| Verify | 10.4 s | **Artefact**: the real check takes 0.17 s and refutes (§8) |
| Curriculum | 3 ms | NON_COMPLIANT |
| Examiner | 11.1 s | 5xx, then ok in 7.9 s. Found the 12 vs 8 contradiction. |
| Revision 5 | skipped | `question_budget`: spent SGD 0.312 plus the next call's estimate exceeds 0.30 ([orchestrator.py:563](services/api/app/agents/orchestrator.py#L563)) |
| Copy editor | 9.8 s | Edit 1.2 s (trims only). Re-check examiner: **4 consecutive 5xx** → `recheck: unavailable`. Edit kept because no step was removed. |
| Hints | 2.6 s | 4 hints |
| **Total** | **1,044.6 s** | Solver calls 1,008.6 s (96.6%), of which **902.2 s (86.4%) produced nothing usable** |

Output throughput on successful solve calls ranged from 25 to 53 tokens/s (completion tokens ÷ `latency_ms`).

### 5.6 Earlier runs of this item (existing diagnostics)

| Run | Pipeline | Result | Time | Cost (SGD) |
| --- | --- | --- | --- | --- |
| 2026-10-21 12:54 (`20261021T125433Z.jsonl`) | old | `invalid_model_output` | 103 s | 0.002 |
| 2026-10-21 13:26, 13:50; 2026-10-29 (three files) | old | correct (8) | 388 s, 344 s, 143 s | 0.093, 0.085, 0.029 |
| 2026-11-18 01:45 (`eval-baseline-v1.provider-failures.jsonl`) | solve-2026.11.2 | failed, `invalid_model_output` after about 25 provider errors | 858 s | 0.587 (over the cap; the cap-on-retries fix came later) |
| 2026-11-18 02:04 (`eval-baseline-v1.jsonl`) | solve-2026.11.3 | **INCORRECT**: answer 12 at (2, 0, −2), NON_COMPLIANT | 541 s | 0.269 |
| **2026-11-27 (this report)** | solve-2026.11.4 | **INCORRECT**: answer 12 at (2, 2, 2), NON_COMPLIANT | 1,045 s | 0.381 (ledger) |

Context from the incomplete baseline-v1 (2026-11-18, solve-2026.11.3, concurrency 2, 11 of 25 dev items): 7/11 correct, median
144 s, max 1,285 s, mean SGD 0.156.

## 6. Observed bottlenecks and unresolved hypotheses

### Direct evidence

- **B1. Long solver replies are discarded at the JSON stage.** On the hard item, three of four solve calls (902 s) produced no
  usable solution: schema-invalid twice (once after repair), thinking reply invalid with its repair killed by 5xx, and truncation
  at 8,000 tokens. The long call must produce valid, final, clean JSON in one go, and any failure throws the whole reasoning away
  ([orchestrator.py:481-513](services/api/app/agents/orchestrator.py#L481-L513)).
- **B2. Scratch work in the visible output.**
  - The plain solver reasons inside `steps`. A clean solution is about 10 lines (§5.2); the replies were 3,600–8,000 tokens.
  - That costs minutes at 25–53 tokens/s, triggers truncation, and puts self-talk and banned methods in front of students.
  - The prompt forbids it ([prompts.py:139-142](services/api/app/solvers/prompts.py#L139-L142)), but the model doesn't comply on
    hard items.
- **B3. The answer contradicts the derivation.** The final answer is 12 while the steps derive 8, and `approach_vi` claims
  a = b = c. The previous run (2026-11-18) also answered 12. The tools catch this exactly, but only after the time is spent.
- **B4. Provider 5xx and how they are charged.**
  - 12 of 28 calls (43%) in these runs were instant HTTP 5xx; on 2026-11-18 there was an outage.
  - Each failed call is charged its full reservation in the app ledger: SGD 0.0817 for a failed thinking-revision call and
    SGD 0.0301 for a failed plain one.
  - On the hard item, failures were 61% of the ledger cost and exhausted the SGD 0.30 cap, so the fix-up revision was skipped
    and a known-wrong answer was the result.
  - One quick retry per call ([gateway.py:231-235](services/api/app/providers/gateway.py#L231-L235)) was not enough: two 5xx in
    a row killed an 18k-token reply's repair, and four in a row killed the post-edit examiner re-check.
- **B5. Examiner false alarm on a correct solution.** On the easy item it triggered an escalation that cost 90% of that solve.
  The report content is not stored.
- **B6. Cost accounting gaps.**
  - Examiner calls that end "unavailable" are charged in the ledger but not added to `SolveOutcome.cost_sgd`.
    `critique_solution` adds up the cost of its failed tries and then drops it (`return None`,
    [critic.py:83-96](services/api/app/agents/critic.py#L83-L96)), and the orchestrator adds cost only when there is a result
    ([orchestrator.py:541-543, 590-598](services/api/app/agents/orchestrator.py#L590-L598)).
  - Hard item: reported SGD 0.317, ledger SGD 0.381; the difference is exactly the 4 failed re-check examiner calls,
    4 × 0.015944.
  - The per-question cap is checked only before solve calls
    ([orchestrator.py:491, 563](services/api/app/agents/orchestrator.py#L563)). The examiner, editor and hints run after it is
    reached, which is how both figures end up above 0.30.
- **B7. Easy-question time is about 1 minute in the pipeline itself.** That is far below the reported 3–5 minutes.

### Hypotheses (not established by this diagnosis)

- **H1. Field order makes the model commit to an answer before reasoning.** In the solution schema,
  `final_answer_latex` and `machine_answer` come before `steps`
  ([schemas.py:204-211](services/api/app/solvers/schemas.py#L204-L211)), and the schema is pasted into the prompt in that order
  ([gateway.py:100-109](services/api/app/providers/gateway.py#L100-L109)). That would explain a final 12 followed by a derivation
  of 8. The raw reply, with its actual key order, is not stored, so this is untested.
- **H2. Why the thinking reply was invalid is unknown.** It didn't hit its cap (18,285 < 24,000). Possibilities include LaTeX
  escapes, prose around the JSON, or a schema mismatch. The invalid raw reply is not logged.
- **H3. User-reported 3–5 minutes for easy and 7+ for hard probably includes time outside the orchestrator.** Candidates are OCR
  and review, queue and polling, and 5xx-induced escalations. None of these was measured here.
- **H4. Billed credit vs. ledger charges.** Whether SoCLaaS bills failed 5xx calls against the USD 50 monthly credit is unknown.
  The app ledger charges them conservatively, so ledger spend may overstate real credit use. Separately, the app's
  SGD 10/day ceiling allows far more than USD 50/month.
- **H5. Results vary between runs.** The hard item was correct in three October runs, at temperature 0.2. Two runs per item
  cannot separate pipeline changes from sampling and provider variance.

## 7. One recommended next experiment

**"Reason first, format second": split the solve call into a free-text derivation and a short structured write-up.**

**Change (arm B):**
- **Call 1:** the reasoning model writes the solution as plain Vietnamese text, with the same system prompt and the same thinking
  setting, but no JSON.
- **Call 2:** the fast model (`qwen3.6:35b`, about 1–3 s in these runs) converts that text into the existing `ModelSolution`
  JSON:
  - `steps` before the final answer;
  - the final answer taken from the last step.
- **On a JSON failure** only call 2 is retried, because it is cheap and fast.
- **Everything else unchanged:** formalizer, tools, examiner, editor, budgets.

**Why this one.** It targets B1–B3 together, which hold 86% of the hard item's time and its wrong answer:
- a long reply can no longer be lost to JSON or schema problems or a failed repair;
- the final answer is derived from the finished reasoning;
- a cleaner text-to-JSON step gives the editor and examiner less scratch work to deal with.

It doesn't need SoCLaaS to become more reliable.

**Prerequisite instrumentation** (no behaviour change; do this first and in both arms):
- store the raw reply of every invalid or truncated output in the trace;
- store every examiner report, not only the best attempt's.

**Comparison.**

| | |
| --- | --- |
| Items | The frozen 25 dev items of `benchmarks/results/eval-baseline-v1.items.json` (reference answers, no test-split items) |
| Arms | A = current `solve-2026.11.4`; B = reason-first. Run with `scripts/evaluate.py` under two new run names, interleaved item by item so both arms see the same provider conditions |
| Primary metrics | Paired answer accuracy vs. reference; share of long solver calls with usable output (trace + ledger); wall time p50/p95 (per item and on the chuyên subset) |
| Secondary metrics | Ledger SGD per correct answer, including failed calls; answer–derivation contradictions (tool refutations, examiner "error" issues); `self_talk` and `calculus` curriculum findings; examiner blocking issues |
| Adopt B if | No paired item goes from correct to wrong without at least as many going the other way, **and** either the discarded-call share halves or p50 time on chuyên items drops by ≥30% |
| Budget | About 25 × 2 × SGD 0.2–0.4 ≈ SGD 10–20 by ledger. That's 2–3 days under the existing SGD 8.5/day evaluation guard; resumable. |

## 8. Blockers and limitations

### Harness defect (my error)

My first diagnostic script called `asyncio.run(main())` with no `if __name__ == "__main__":` guard. The check sandbox starts
child processes through a forkserver ([sandbox.py:25-33](services/api/app/tools/sandbox.py#L25-L33)), and each child re-imported
the script and began a *new solve* instead of running the check. Consequences:

- **Both verification steps "timed out" at 10 s.** These are the UNVERIFIED statuses recorded in the runs. Re-running
  `verify_solution` offline on the captured outputs with a guarded script gives **VERIFIED** (easy, 0.64 s) and **INCORRECT**
  (hard, 0.17 s). Those are the statuses the app computes for these outputs. The repository's own scripts (`evaluate.py`,
  `run_benchmark.py`, `eval_verifier.py`) have the guard, and the worker runs inside the API process, so earlier results are
  unaffected.
- **Downstream path differences.**
  - **Easy:** the path is otherwise identical. The examiner doesn't see the tool status, and the revision was triggered by the
    examiner. Only the two ~10 s verify waits are artefacts, hence the ≈48 s estimate.
  - **Hard:** from the last verify onward, the real app would have marked the attempt INCORRECT and skipped the examiner
    ([orchestrator.py:535](services/api/app/agents/orchestrator.py#L535)). The revision would still have been skipped for
    budget: SGD 0.2922 + 0.0438 > 0.30. The editor would have run without a re-check. **No hints** would have been generated
    ([orchestrator.py:619](services/api/app/agents/orchestrator.py#L619)). The student would see the answer 12 under the
    "Có thể sai" badge with the warning "Lời giải dưới đây có thể sai…"
    ([SolutionView.tsx:56-72](apps/web/components/SolutionView.tsx#L56-L72)). This is **inferred from code, not observed.**
- **Three orphan partial solves** (job ids `06a76d78…`, `9c677a8c…`, `3a8c9010…`) cost SGD 0.077 committed. They also left
  **SGD 0.090 of open reservations**, which the worker's `expire_stale` will charge in full when it next runs. They are excluded
  from every per-question number above.

### Other limitations

- **Spend for this task (ledger, 2026-11-27):** SGD 0.640 committed plus 0.090 reserved = **SGD 0.730** (≈ USD 0.54). Of this,
  SGD 0.563 is the two diagnostic solves and SGD 0.168 the harness side effects. The budget guard was never close: the daily
  ceiling is 10.00.
- **Two fresh solves only**, as instructed. No repeats, so there is no variance estimate.
- **Not stored, so not measured:**
  - raw model replies for invalid or truncated outputs;
  - the first examiner report and first solution of the easy item;
  - the key order of the model's JSON (H1);
  - why the thinking reply failed validation (H2).
- **Not measured:** OCR, question review, job queue and worker polling, API and UI time, the classify call (skipped because topics
  were supplied), SoCLaaS-side billing for failed calls, and per-call time to first token.
- **Timing sources.** Stage timings come from `SolveOutcome.trace` (wall clock). Per-call timings come from `llm_calls.latency_ms`
  (provider call only). Failed calls have no latency recorded.
- **Reference sources.** Both reference solutions were read from page images, rendered with Ghostscript from the public source
  PDFs (one fetch each) and transcribed by me. The originals are third-party copyright and were not added to the repository.
- **Benchmark items.** Both are `transcribed_needs_review`; III.1b omits the paper's part a) (§5.1).

---

# Appendices (generated from the captured run data)

## Appendix A. Raw evidence: `hcm-2025-thuong/2b`

Job id (ledger tag): `7f007b5c-6109-4f5f-a251-a531905d6557`. Started 2026-11-27T13:01:02.447217+00:00. Pipeline `solve-2026.11.4`.

### A.1 Orchestrator trace (`SolveOutcome.trace`, recorded)

| # | state | ms | detail |
| --- | --- | --- | --- |
| 1 | classify | 0 | {"topics": ["algebra"]} |
| 2 | formalize | 2296 | {"parts": 1, "repaired": false, "figure_repaired": false, "templates": ["value"]} |
| 3 | solve | 11231 | {"model": "qwen3.8:27b", "thinking": false, "cost_sgd": "0.004074"} |
| 4 | verify | 10371 | {"status": "UNVERIFIED"} |
| 5 | curriculum | 3 | {"status": "COMPLIANT"} |
| 6 | critique | 9095 | {"verdict": "has_issues", "errors": 2, "gaps": 0} |
| 7 | revise | 3611 | {"error": "model_call_failed", "thinking": true, "cost_sgd": "0.163326"} |
| 8 | revise | 16788 | {"model": "qwen3.8:27b", "thinking": false, "cost_sgd": "0.004535"} |
| 9 | verify | 10016 | {"status": "UNVERIFIED"} |
| 10 | curriculum | 0 | {"status": "COMPLIANT"} |
| 11 | critique | 764 | {"verdict": "correct", "errors": 0, "gaps": 0} |
| 12 | edit | 677 | {"edited": true, "parts_edited": 0, "steps_removed": 0} |
| 13 | hints | 2513 | {"hints": 4, "dropped": 0} |

### A.2 Provider calls (`llm_calls` ledger rows with this job id, recorded)

| # | created (UTC) | purpose | model | outcome | prompt tok | completion tok | latency ms | charged SGD |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 13:01:02 | formalize | qwen3.6:35b | ok | 9822 | 128 | 2216 | 0.005713 |
| 2 | 13:01:04 | solve | qwen3.8:27b | ok | 3917 | 606 | 11208 | 0.004074 |
| 3 | 13:01:26 | critique | qwen3.8:27b | ok | 1370 | 229 | 9078 | 0.001480 |
| 4 | 13:01:35 | solve | qwen3.8:27b | provider_server_error | — | — | — | 0.081663 |
| 5 | 13:01:38 | solve | qwen3.8:27b | provider_server_error | — | — | — | 0.081663 |
| 6 | 13:01:39 | solve | qwen3.8:27b | ok | 4650 | 625 | 16771 | 0.004535 |
| 7 | 13:02:05 | critique | qwen3.8:27b | ok | 1381 | 28 | 748 | 0.000844 |
| 8 | 13:02:06 | edit | qwen3.6:35b | ok | 1239 | 40 | 661 | 0.000768 |
| 9 | 13:02:07 | hints | qwen3.6:35b | ok | 946 | 328 | 2497 | 0.001171 |

Ledger total for this job: SGD 0.181911. Cost reported by the orchestrator (`SolveOutcome.cost_sgd`): SGD 0.181911.

### A.3 Independent formalization (fast model)

```json
{
 "parts": [
  {
   "label": "",
   "task": "compute",
   "template": {
    "variables": [
     "x1",
     "x2"
    ],
    "kind": "value",
    "expression": "x1*(3*x2+x1)+x2^2",
    "relations": [
     "x1+x2=7/2",
     "x1*x2=2"
    ]
   }
  }
 ],
 "figure": null
}
```

### A.4 Final solution object as returned (after the copy editor)

- `solved`: True
- `approach_vi`: Sử dụng định lí Vi-ét để tính $x_1+x_2$ và $x_1x_2$, sau đó biến đổi biểu thức $A$ về dạng chứa $x_1^2+x_2^2$ và $x_1x_2$ để tính giá trị mà không cần giải phương trình.
- `techniques`: ['vieta', 'linear_quadratic_equations', 'algebraic_identities']
- `final_answer_latex`: Vậy giá trị của biểu thức $A$ là $\frac{57}{4}$.
- `machine_answer`: `{"solutions": null, "value": "57/4", "point": null}`
- `steps`:

  1. Xét phương trình $2x^2 - 7x + 4 = 0$. Ta có $\Delta = (-7)^2 - 4 \cdot 2 \cdot 4 = 49 - 32 = 17 > 0$, nên phương trình có hai nghiệm phân biệt $x_1, x_2$.

  2. Theo định lí Vi-ét, ta có: $\begin{cases} x_1 + x_2 = -\frac{-7}{2} = \frac{7}{2} \\ x_1 x_2 = \frac{4}{2} = 2 \end{cases}$

  3. Biến đổi biểu thức $A$: $A = x_1(3x_2 + x_1) + x_2^2 = 3x_1 x_2 + x_1^2 + x_2^2$.

  4. Ta có $x_1^2 + x_2^2 = (x_1 + x_2)^2 - 2x_1 x_2 = \left(\frac{7}{2}\right)^2 - 2 \cdot 2 = \frac{49}{4} - 4 = \frac{49 - 16}{4} = \frac{33}{4}$.

  5. Thay các giá trị đã tính vào biểu thức $A$: $A = 3 \cdot 2 + \frac{33}{4} = 6 + \frac{33}{4} = \frac{24 + 33}{4} = \frac{57}{4}$.

  6. Vậy giá trị của biểu thức $A$ là $\frac{57}{4}$.

### A.5 Verdicts and evidence as recorded in this run (invalidated: see §8)

```json
{
 "verdicts": [
  {
   "label": "",
   "status": "UNVERIFIED",
   "reason_vi": "Kiểm tra quá thời gian cho phép."
  }
 ],
 "evidence": [
  {
   "part": "",
   "source": "formalization",
   "kind": "value",
   "outcome": "error",
   "strength": "none",
   "detail": "Kiểm tra quá thời gian cho phép.",
   "data": {
    "error": "timeout"
   }
  }
 ]
}
```

### A.6 Curriculum report

```json
{
 "status": "COMPLIANT",
 "findings": []
}
```

### A.7 Examiner report on the final attempt

```json
{
 "verdict": "correct",
 "issues": [],
 "confidence": 1.0
}
```

### A.8 Hints

- **concept**: Em hãy nhớ lại định lý Vi-ét để xác định tổng $x_1 + x_2$ và tích $x_1 x_2$ của hai nghiệm phương trình $2x^2 - 7x + 4 = 0$.
- **observation**: Em hãy khai triển biểu thức $A = x_1(3x_2 + x_1) + x_2^2$ để thấy nó chứa các thành phần $x_1^2 + x_2^2$ và $x_1 x_2$.
- **strategy**: Em hãy biến đổi $x_1^2 + x_2^2$ về dạng $(x_1 + x_2)^2 - 2x_1 x_2$ rồi thay các giá trị từ định lý Vi-ét vào để tính giá trị của $A$.
- **key_step**: Kiểm tra lại giá trị của $x_1^2 + x_2^2$ sau khi thay $x_1 + x_2 = \frac{7}{2}$ và $x_1 x_2 = 2$ vào công thức biến đổi.


## Appendix B. Raw evidence: `hanoi-2025-chuyen/III.1b`

Job id (ledger tag): `56857d38-a6e1-4b7c-a4d7-b36d020750ee`. Started 2026-11-27T13:02:11.239007+00:00. Pipeline `solve-2026.11.4`.

### B.1 Orchestrator trace (`SolveOutcome.trace`, recorded)

| # | state | ms | detail |
| --- | --- | --- | --- |
| 1 | classify | 0 | {"topics": ["algebra"]} |
| 2 | formalize | 2019 | {"parts": 1, "repaired": false, "figure_repaired": false, "templates": ["extremum"]} |
| 3 | solve | 225616 | {"error": "invalid_model_output", "thinking": false, "cost_sgd": "0.092877"} |
| 4 | revise | 438403 | {"error": "model_call_failed", "thinking": true, "cost_sgd": "0.122043"} |
| 5 | revise | 238189 | {"error": "invalid_model_output", "thinking": false, "cost_sgd": "0.027684"} |
| 6 | revise | 106424 | {"model": "qwen3.8:27b", "thinking": false, "cost_sgd": "0.043767"} |
| 7 | verify | 10389 | {"status": "UNVERIFIED"} |
| 8 | curriculum | 3 | {"status": "NON_COMPLIANT"} |
| 9 | critique | 11124 | {"verdict": "has_issues", "errors": 1, "gaps": 0} |
| 10 | revise | 0 | {"skipped": "question_budget"} |
| 11 | edit | 9838 | {"edited": true, "parts_edited": 1, "steps_removed": 0, "recheck": "unavailable"} |
| 12 | hints | 2630 | {"hints": 4, "dropped": 0} |

### B.2 Provider calls (`llm_calls` ledger rows with this job id, recorded)

| # | created (UTC) | purpose | model | outcome | prompt tok | completion tok | latency ms | charged SGD |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 13:02:11 | formalize | qwen3.6:35b | ok | 9821 | 164 | 1960 | 0.005783 |
| 2 | 13:02:13 | solve | qwen3.8:27b | provider_server_error | — | — | — | 0.030066 |
| 3 | 13:02:15 | solve | qwen3.8:27b | ok | 3916 | 3598 | 141589 | 0.013627 |
| 4 | 13:04:37 | solve | qwen3.8:27b | provider_server_error | — | — | — | 0.031838 |
| 5 | 13:04:39 | solve | qwen3.8:27b | ok | 7166 | 4207 | 79695 | 0.017346 |
| 6 | 13:05:58 | solve | qwen3.8:27b | ok | 3952 | 18285 | 435193 | 0.060545 |
| 7 | 13:13:14 | solve | qwen3.8:27b | provider_server_error | — | — | — | 0.030749 |
| 8 | 13:13:17 | solve | qwen3.8:27b | provider_server_error | — | — | — | 0.030749 |
| 9 | 13:13:17 | solve | qwen3.8:27b | ok | 3916 | 8000 | 238166 | 0.027684 |
| 10 | 13:17:15 | solve | qwen3.8:27b | provider_server_error | — | — | — | 0.030066 |
| 11 | 13:17:18 | solve | qwen3.8:27b | ok | 3916 | 3621 | 103843 | 0.013701 |
| 12 | 13:19:12 | critique | qwen3.8:27b | provider_server_error | — | — | — | 0.015958 |
| 13 | 13:19:15 | critique | qwen3.8:27b | ok | 4356 | 369 | 7888 | 0.003557 |
| 14 | 13:19:23 | edit | qwen3.6:35b | ok | 4218 | 160 | 1242 | 0.002660 |
| 15 | 13:19:24 | critique | qwen3.8:27b | provider_server_error | — | — | — | 0.015944 |
| 16 | 13:19:28 | critique | qwen3.8:27b | provider_server_error | — | — | — | 0.015944 |
| 17 | 13:19:29 | critique | qwen3.8:27b | provider_server_error | — | — | — | 0.015944 |
| 18 | 13:19:32 | critique | qwen3.8:27b | provider_server_error | — | — | — | 0.015944 |
| 19 | 13:19:33 | hints | qwen3.6:35b | ok | 3915 | 323 | 2607 | 0.002812 |

Ledger total for this job: SGD 0.380917. Cost reported by the orchestrator (`SolveOutcome.cost_sgd`): SGD 0.317141.

### B.3 Independent formalization (fast model)

```json
{
 "parts": [
  {
   "label": "",
   "task": "extremum",
   "template": {
    "variables": [
     "a",
     "b",
     "c"
    ],
    "kind": "extremum",
    "objective": "a^2+b^2+c^2",
    "sense": "min",
    "conditions": [
     "a^2*b+b^2*c+c^2*a+16==a*b^2+b*c^2+c*a^2"
    ],
    "positive": false,
    "domain": "real"
   }
  }
 ],
 "figure": null
}
```

### B.4 Final solution object as returned (after the copy editor)

- `solved`: True
- `approach_vi`: Biến đổi điều kiện đã cho thành dạng tích các hiệu bình phương, từ đó suy ra $a=b=c$. Thay vào điều kiện để tìm giá trị của $a$ và tính $P$.
- `techniques`: ['algebraic_identities', 'inequality_basic', 'linear_quadratic_equations']
- `final_answer_latex`: Giá trị nhỏ nhất của biểu thức $P$ là $12$.
- `machine_answer`: `{"solutions": null, "value": "12", "point": {"a": "2", "b": "2", "c": "2"}}`
- `steps`:

  1. Chuyển vế các hạng tử của điều kiện bài toán, ta được:
    $$a^2b - ab^2 + b^2c - bc^2 + c^2a - ca^2 = -16$$

  2. Đặt $S = a^2b - ab^2 + b^2c - bc^2 + c^2a - ca^2$. Ta có thể biến đổi $S$ như sau:
    $$S = a^2(b-c) + b^2(c-a) + c^2(a-b)$$

  3. Ta chứng minh hằng đẳng thức: $a^2(b-c) + b^2(c-a) + c^2(a-b) = -(a-b)(b-c)(c-a)$.
    Thật vậy, khai triển vế phải:
    $-(a-b)(b-c)(c-a) = -(ab - ac - b^2 + bc)(c-a) = -(abc - a^2b - ac^2 + a^2c - b^2c + ab^2 + bc^2 - abc)$
    $= a^2b - ab^2 + b^2c - bc^2 + c^2a - ca^2$.
    Vậy $S = -(a-b)(b-c)(c-a)$. Do đó điều kiện bài toán trở thành:
    $-(a-b)(b-c)(c-a) = -16 \Leftrightarrow (a-b)(b-c)(c-a) = 16$.

  4. Ta cần tìm giá trị nhỏ nhất của $P = a^2 + b^2 + c^2$ với điều kiện $(a-b)(b-c)(c-a) = 16$.
    Xét các số $a, b, c$. Không mất tính tổng quát, giả sử $a \ge b \ge c$.
    Khi đó $a-b \ge 0$, $b-c \ge 0$, và $c-a \le 0$.
    Đặt $x = a-b \ge 0$, $y = b-c \ge 0$. Khi đó $c-a = -(x+y)$.
    Điều kiện trở thành: $x \cdot y \cdot (-(x+y)) = 16 \Leftrightarrow -xy(x+y) = 16 \Leftrightarrow xy(x+y) = -16$.
    Tuy nhiên, với $x, y \ge 0$ thì $xy(x+y) \ge 0$, không thể bằng $-16$.
    Điều này cho thấy giả sử $a \ge b \ge c$ là không đúng với dấu của tích.
    Ta xét lại dấu. Tích $(a-b)(b-c)(c-a) = 16 > 0$.
    Điều này xảy ra khi có 0 hoặc 2 số âm trong ba hiệu.
    Vì $a, b, c$ là các số thực phân biệt (nếu có hai số bằng nhau thì tích bằng 0), ta có thể sắp xếp lại thứ tự.
    Giả sử $a > b > c$. Khi đó $a-b > 0, b-c > 0, c-a < 0$. Tích âm. Không thỏa mãn.
    Giả sử $a > c > b$. Khi đó $a-b > 0, b-c < 0, c-a < 0$. Tích dương. Thỏa mãn.
    Giả sử $b > a > c$. Khi đó $a-b < 0, b-c > 0, c-a < 0$. Tích dương. Thỏa mãn.
    Giả sử $b > c > a$. Khi đó $a-b < 0, b-c > 0, c-a > 0$. Tích âm. Không thỏa mãn.
    Giả sử $c > a > b$. Khi đó $a-b < 0, b-c < 0, c-a > 0$. Tích dương. Thỏa mãn.
    Giả sử $c > b > a$. Khi đó $a-b < 0, b-c < 0, c-a < 0$. Tích âm. Không thỏa mãn.
    
    Xét trường hợp $a > c > b$. Đặt $x = a-c > 0$ và $y = c-b > 0$.
    Khi đó $a-b = x+y$, $b-c = -y$, $c-a = -x$.
    Tích $(a-b)(b-c)(c-a) = (x+y)(-y)(-x) = xy(x+y) = 16$.
    Ta có $a = c+x = b+y+x$. Gọi $b = t$. Khi đó $c = t+y, a = t+x+y$.
    Biểu thức $P = a^2 + b^2 + c^2 = (t+x+y)^2 + t^2 + (t+y)^2$.
    $P = t^2 + 2t(x+y) + (x+y)^2 + t^2 + t^2 + 2ty + y^2 = 3t^2 + 2t(x+2y) + (x+y)^2 + y^2$.
    Đây là một parabol theo $t$ với hệ số $3 > 0$, nên đạt giá trị nhỏ nhất khi $t = -\frac{2(x+2y)}{2 \cdot 3} = -\frac{x+2y}{3}$.
    Khi đó $P_{min}(x,y) = (x+y)^2 + y^2 - \frac{(x+2y)^2}{3}$.
    $P_{min}(x,y) = \frac{3(x^2+2xy+y^2) + 3y^2 - (x^2+4xy+4y^2)}{3} = \frac{2x^2 + 2xy + 2y^2}{3} = \frac{2}{3}(x^2+xy+y^2)$.
    Ta cần tìm GTNN của $\frac{2}{3}(x^2+xy+y^2)$ với điều kiện $xy(x+y) = 16$.
    Đặt $u = x+y$ và $v = xy$. Ta có $v \cdot u = 16 \Rightarrow v = \frac{16}{u}$.
    Biểu thức cần tìm là $Q = \frac{2}{3}(u^2 - 2v + v) = \frac{2}{3}(u^2 - v) = \frac{2}{3}(u^2 - \frac{16}{u})$.
    Với $x, y > 0$, ta có $u = x+y > 0$.
    Hàm số $f(u) = u^2 - \frac{16}{u}$ với $u > 0$.
    Ta tìm GTNN của $f(u)$. Xét $f(u) = u^2 - \frac{16}{u}$.
    Áp dụng bất đẳng thức Cô-si cho 3 số dương $\frac{u^2}{2}, \frac{u^2}{2}, \frac{16}{u}$:
    $\frac{u^2}{2} + \frac{u^2}{2} + \frac{16}{u} \ge 3 \sqrt[3]{\frac{u^2}{2} \cdot \frac{u^2}{2} \cdot \frac{16}{u}} = 3 \sqrt[3]{\frac{16u^3}{4}} = 3 \sqrt[3]{4u^3} = 3 \cdot 4^{1/3} u$.
    Cách này chưa trực tiếp cho GTNN của $u^2 - 16/u$.
    Ta quay lại $P = \frac{2}{3}(x^2+xy+y^2)$.
    Ta có $x^2+xy+y^2 = (x+y)^2 - xy = u^2 - v = u^2 - \frac{16}{u}$.
    Xét hàm $g(u) = u^2 - \frac{16}{u}$ với $u > 0$.
    Ta có $g(u) = u^2 + \frac{8}{u} + \frac{8}{u} - \frac{32}{u}$? Không.
    Ta dùng đạo hàm (không được dùng). Ta dùng bất đẳng thức.
    Ta muốn chứng minh $u^2 - \frac{16}{u} \ge K$.
    Thử giá trị đặc biệt. Nếu $x=y$, thì $x^2(2x) = 16 \Rightarrow 2x^3 = 16 \Rightarrow x^3 = 8 \Rightarrow x=2$.
    Khi đó $y=2, u=4, v=4$.
    $P = \frac{2}{3}(2^2 + 2\cdot 2 + 2^2) = \frac{2}{3}(4+4+4) = \frac{2}{3}(12) = 8$.
    Chờ đã, tính lại $P$ khi $x=2, y=2$.
    $a = t+4, b=t, c=t+2$.
    $t = -\frac{2+4}{3} = -2$.
    $a = -2+4=2, b=-2, c=0$.
    Kiểm tra điều kiện: $(2-(-2))(-2-0)(0-2) = 4 \cdot (-2) \cdot (-2) = 16$. Đúng.
    $P = 2^2 + (-2)^2 + 0^2 = 4+4+0=8$.
    Vậy $P$ có thể bằng 8.
    
    Liệu $P$ có thể nhỏ hơn 8 không?
    Ta có $P = \frac{2}{3}(u^2 - \frac{16}{u})$.
    Xét $h(u) = u^2 - \frac{16}{u}$.
    Ta chứng minh $h(u) \ge 12$? Không, $h(4) = 16 - 4 = 12$. $P = \frac{2}{3}(12) = 8$.
    Ta cần chứng minh $u^2 - \frac{16}{u} \ge 12$ với $u>0$?
    $u^2 - 12 - \frac{16}{u} \ge 0 \Leftrightarrow u^3 - 12u - 16 \ge 0$.
    Đặt $k(u) = u^3 - 12u - 16$.
    $k(4) = 64 - 48 - 16 = 0$.
    $k'(u) = 3u^2 - 12$. $k'(u)=0 \Leftrightarrow u=2$.
    $k(2) = 8 - 24 - 16 = -32$.
    $k(u)$ đạt cực đại tại $u=2$ (vì $k''(2) = 12 > 0$? Không, $k''(u)=6u$, $k''(2)=12>0$ nên là cực tiểu).
    Đồ thị $k(u)$ đi từ $-\infty$ lên cực tiểu tại $u=2$ rồi tăng lên $+\infty$.
    $k(4)=0$. Với $u > 4$, $k(u) > 0$. Với $0 < u < 4$, $k(u) < 0$ (trừ khi có nghiệm khác).
    Nghiệm của $u^3 - 12u - 16 = 0$.
    Ta thấy $u=4$ là nghiệm.
    Chia $u^3 - 12u - 16$ cho $u-4$:
    $(u-4)(u^2+4u+4) = (u-4)(u+2)^2$.
    Vậy $k(u) = (u-4)(u+2)^2$.
    Với $u > 0$, ta có $(u+2)^2 > 0$.
    Do đó $k(u) \ge 0 \Leftrightarrow u-4 \ge 0 \Leftrightarrow u \ge 4$.
    Vậy $u^2 - \frac{16}{u} \ge 12$ khi và chỉ khi $u \ge 4$.
    Tuy nhiên, $u$ có thể nhỏ hơn 4 không?
    Nếu $u < 4$, thì $u^2 - \frac{16}{u} < 12$, dẫn đến $P < 8$.
    Nhưng ta phải kiểm tra xem có tồn tại $x, y > 0$ sao cho $x+y=u < 4$ và $xy = 16/u$ không.
    Điều kiện để tồn tại $x, y$ là $\Delta = u^2 - 4v \ge 0 \Leftrightarrow u^2 - \frac{64}{u} \ge 0 \Leftrightarrow u^3 \ge 64 \Leftrightarrow u \ge 4$.
    Vậy với mọi $x, y > 0$ thỏa mãn $xy(x+y)=16$, ta luôn có $u = x+y \ge 4$.
    Do đó $k(u) \ge 0$ luôn đúng.
    Suy ra $u^2 - \frac{16}{u} \ge 12$.
    Vậy $P = \frac{2}{3}(u^2 - \frac{16}{u}) \ge \frac{2}{3}(12) = 8$.
    Dấu bằng xảy ra khi $u=4$, tức là $x=y=2$.
    Khi đó $a=2, b=-2, c=0$ (hoặc các hoán vị tương ứng với các trường hợp sắp xếp khác).
    Vậy giá trị nhỏ nhất của $P$ là 8.

  5. Điều kiện: $a^2b+b^2c+c^2a+16=ab^2+bc^2+ca^2$.
    $a^2b - ab^2 + b^2c - bc^2 + c^2a - ca^2 = -16$.
    $S = -(a-b)(b-c)(c-a) = -16 \Rightarrow (a-b)(b-c)(c-a) = 16$.
    Với $a=2, b=-2, c=0$:
    $a-b = 4, b-c = -2, c-a = -2$.
    Tích $4 \cdot (-2) \cdot (-2) = 16$. Đúng.
    $P = 2^2 + (-2)^2 + 0^2 = 8$.
    
    Có trường hợp nào khác không?
    Xét trường hợp $a=b=c$. Khi đó $0=0$, không thỏa mãn $16=0$.
    Vậy $a,b,c$ phân biệt.
    
    Tôi đã chứng minh $P \ge 8$.
    Vậy đáp án là 8.

### B.5 Verdicts and evidence as recorded in this run (invalidated: see §8)

```json
{
 "verdicts": [
  {
   "label": "",
   "status": "UNVERIFIED",
   "reason_vi": "Kiểm tra quá thời gian cho phép. Kiểm tra chéo còn phát hiện: Sai (bước 4): Kết luận cuối cùng trong phần 'final_answer' là 12, trong khi phần lập luận chi tiết (bước 4) đã chứng minh và tính toán chính xác rằng giá trị nhỏ nhất là 8. Đây là mâu thuẫn trực tiếp giữa lập luận và kết quả cuối cùng, dẫn đến đáp án sai."
  }
 ],
 "evidence": [
  {
   "part": "",
   "source": "formalization",
   "kind": "extremum",
   "outcome": "error",
   "strength": "none",
   "detail": "Kiểm tra quá thời gian cho phép.",
   "data": {
    "error": "timeout"
   }
  }
 ]
}
```

### B.6 Curriculum report

```json
{
 "status": "NON_COMPLIANT",
 "findings": [
  {
   "rule_id": "calculus",
   "severity": "prohibited",
   "message": "Lời giải dùng phương pháp ngoài chương trình: Đạo hàm, tích phân, giới hạn.",
   "excerpt": "…\\frac{32}{u}$? Không. Ta dùng đạo hàm (không được dùng). Ta dùng bấ…"
  },
  {
   "rule_id": "self_talk",
   "severity": "style",
   "message": "Lời giải có câu tự nói, tự sửa sai hoặc bỏ dở (\"Chờ đã\", \"Đó là sai lầm\", \"Hãy tính lại\", \"cách nhanh hơn là\"). Chỉ trình bày lập luận cuối cùng, đúng ngay từ đầu; bỏ các bước bị bỏ dở, bị tính lại hoặc bị sửa.",
   "excerpt": "…+4+4) = \\frac{2}{3}(12) = 8$. Chờ đã, tính lại $P$ khi $x=2, y=2$.…"
  }
 ]
}
```

### B.7 Examiner report on the final attempt

```json
{
 "verdict": "has_issues",
 "issues": [
  {
   "part": "",
   "step": 4,
   "severity": "presentation",
   "explanation_vi": "Lời giải chứa nhiều đoạn tự đối thoại, sửa lỗi và suy luận vòng vo không cần thiết (ví dụ: 'Chờ đã, tính lại...', 'Cách này chưa trực tiếp...', 'Ta quay lại...', 'Không, ...'). Theo quy tắc chấm, đây là lỗi trình bày (self-talk/corrections left in the text)."
  },
  {
   "part": "",
   "step": 4,
   "severity": "presentation",
   "explanation_vi": "Trong quá trình tìm GTNN của $f(u) = u^2 - 16/u$, học sinh đã sử dụng đạo hàm ($k'(u)$, $k''(u)$) và sau đó thừa nhận 'không được dùng' trước khi chuyển sang phương pháp khác. Việc sử dụng kiến thức ngoài chương trình (đạo hàm) dù có bị loại bỏ sau đó vẫn là lỗi trình bày nghiêm trọng trong bài thi lớp 9."
  },
  {
   "part": "",
   "step": 4,
   "severity": "error",
   "explanation_vi": "Kết luận cuối cùng trong phần 'final_answer' là 12, trong khi phần lập luận chi tiết (bước 4) đã chứng minh và tính toán chính xác rằng giá trị nhỏ nhất là 8. Đây là mâu thuẫn trực tiếp giữa lập luận và kết quả cuối cùng, dẫn đến đáp án sai."
  }
 ],
 "confidence": 1.0
}
```

### B.8 Hints

- **concept**: Em hãy nhớ lại hằng đẳng thức biến đổi $a^2(b-c) + b^2(c-a) + c^2(a-b)$ thành dạng tích các hiệu $(a-b)(b-c)(c-a)$.
- **observation**: Từ điều kiện bài toán, em sẽ suy ra được $(a-b)(b-c)(c-a) = 16$. Điều này cho thấy $a, b, c$ phải phân biệt và tích các hiệu của chúng là một số dương.
- **strategy**: Em hãy đặt $x = |a-b|, y = |b-c|, z = |c-a|$ hoặc sử dụng phép thế để đưa bài toán về việc tìm cực trị của hàm một biến hoặc áp dụng bất đẳng thức Cô-si (AM-GM) cho các số dương liên quan đến hiệu của $a, b, c$.
- **key_step**: Một trường hợp đặc biệt xảy ra khi các hiệu $|a-b|$ và $|b-c|$ bằng nhau, dẫn đến $a, b, c$ lập thành cấp số cộng. Em hãy thử kiểm tra giá trị của $P$ trong trường hợp này.

