# Math agent — baseline (Phase 1)

Written 2026-11-18. Every number below says where and when it was measured. "Not measured" means not measured.

## 1. Architecture as it exists

The app is a Next.js 16 web app (`apps/web`) in front of a FastAPI service (`services/api`). In production, a Cloudflare Worker proxies to the API, which runs in a Cloudflare Container. The data and model layers:
- Postgres stores the data, and S3/R2 stores the files.
- All model calls go through one gateway (`providers/gateway.py`) to SoCLaaS (Qwen 3.x).
- The gateway meters every call against a daily budget ledger (`billing/budget.py`).

Your requested pipeline maps onto the existing code like this:

| Requested stage | Existing implementation |
| --- | --- |
| Data ingestion + normalization | Upload → OCR with a vision model, segmented into questions → LaTeX normalizer (`ocr/latex.py`) → the student confirms the text. Benchmark items live in hand-transcribed JSONL (`benchmarks/authentic`). |
| Problem classification | `Orchestrator.classify` (fast model; the student's confirmed topics win). |
| Reference retrieval | **Missing.** No retrieval of verified examples. |
| Multi-attempt solver | `Orchestrator.run_solve`: one solve, then up to 4 revisions driven by the checks; geometry starts with reasoning. Experimental independent candidates: `agents/multipath.py` (Phase 1 of the multi-path plan, generation only). |
| Independent verifier | Three layers: (1) **deterministic checks** against an independent formalization written by a separate model call (`verification/verdict.py`, `tools/checks.py`: substitution, solution sets, extremum, divisibility, counting, geometry goals on sampled figures, residue tables); (2) **curriculum policy** (`curriculum/policy_v1.json`, 61 entries: prohibited methods, self-talk); (3) an **examiner agent** (`agents/critic.py`) that marks each step and never sees the solver's reasoning. |
| Error analysis → retry | `revision_feedback`: tool refutations, examiner errors and gaps, and deterministic style notes (degree-4 expansions, Greek angle names, set equations, case lists) are fed back to the solver. |
| Solution cleaner | `agents/editor.py`: per-step keep / delete / trim decisions, applied by code. Deletions and trims need evidence they're scratch work; the conclusion and any derivation used later are protected. |
| Post-cleaning verification | **Partial.** Only the curriculum check is re-run. The machine answers can't change, so the tool verdicts still hold. The examiner is **not** re-run on the cleaned text. |
| Verified student solution | Status VERIFIED / PARTIALLY_VERIFIED / UNVERIFIED / INCORRECT / UNSOLVED, shown to the student with the remaining issues. Progressive hints come after (`tutoring/hints.py`). |
| Evaluation + feedback dataset | `scripts/evaluate.py` (new, resumable, frozen split), `run_benchmark.py`, `figure_benchmark.py`, `solve_batch.py`, and the rating page. |

The verifier's statuses map onto the requested vocabulary like this:

| Requested | Existing status |
| --- | --- |
| verified | VERIFIED |
| partially_verified | PARTIALLY_VERIFIED |
| contradicted / incorrect | INCORRECT |
| unverified | UNVERIFIED or UNSOLVED |

## 2. Data and licences

- `benchmarks/authentic/exams-2023-2026.jsonl`: 118 items from published entrance papers. Sources, with URL, access date and SHA-256, are in `sources.json`. 62 items have a machine-checkable reference answer.
- The licences are those of the published papers. They're used here for internal evaluation only, never redistributed as a dataset; that limits what a public dataset could contain.
- `benchmarks/rating/problems-2026-11-14.jsonl`: 41 problems transcribed from five official papers (HSG Hà Nội and TP.HCM 2024–2026, KHTN 2026 vòng 2), from toanmath.com. None has a reference answer yet; the owner rates them on the rating page.
- **Frozen split** (`benchmarks/splits/v1.json`, `scripts/make_splits.py`). Split by whole question, so no part of a problem leaks across sets, and stratified by topic:

| Set | Items | With a checkable answer |
| --- | --- | --- |
| Dev | 61 | 31 |
| Validation | 30 | 16 |
| Test (held-out) | 27 | 15 |

  The test set is identical to the multi-path experiment's held-out set, and `evaluate.py` refuses it without `--final-test`.

## 3. Measured so far

| What | When | Result |
| --- | --- | --- |
| Test suites | 2026-11-18 | Backend 428 passed (ruff and mypy clean); web unit 16 passed; TypeScript check clean. E2E 13 passed on 2026-11-14 (not re-run today). |
| Rating run: 41 problems, all four topics (no reference answers) | 2026-11-14/15 | VERIFIED 5, PARTIALLY 5, UNVERIFIED 19, INCORRECT 6, UNSOLVED 5, no solution 1. Median 6.8 min per problem. SGD 7.80 total. Accuracy not measured (awaiting the owner's ratings). |
| Figure benchmark: 24 geometry items | 2026-11-08 | 22/24 figures correct per subquestion (17 → 22 after fixes). |
| Old benchmark, 72 items | 2026-10-29 | 8/16 checkable answers correct, 0 false VERIFIED, mean SGD 0.12, 445 s. **Stale:** it predates the examiner loop, streaming and the accuracy-first settings. |
| **Baseline-v1** (25 dev problems with reference answers) | 2026-11-18 | **Running.** Results go to `benchmarks/results/eval-baseline-v1.*` and §6. |

## 4. Known limitations and bugs

1. **No retrieval of verified examples.**
2. **No post-cleaning re-verification by the examiner.**
3. **The formalizer misses some problem shapes** (equalities from Vi-ét written as inequality conditions, "khi và chỉ khi" as one statement), so the tool checks can't run and those parts end UNVERIFIED (seen 2026-11-13).
4. **Algebra answers can be wrong when revisions are lost.** In the rating run, 6 answers were caught wrong by the tools. In several, the revision that should have fixed them died on SoCLaaS 5xx errors. Fixed since: an instant failure now gets one quick retry in the gateway.
5. **Geometry proofs are mostly UNVERIFIED or UNSOLVED.** Numeric goal checks on figures are evidence, not proofs; the examiner reads the argument.
6. **Budget ledger:** some reservations were expired while their calls were still running (2026-11-14). That over-charges slightly. **Fixed 2026-11-18:** the expiry cutoff used the API's clock against Postgres timestamps; it now uses the database clock (see PROGRESS).
7. **SoCLaaS is slow and shared:** about 13 output tokens/s, and streams end at about 900 s. A hard proof can need more reasoning than one call allows.
8. **The examiner misses arithmetic slips.** One wrong residue-table cell got through; it's now caught deterministically by `verification/tables.py`.

## 5. Recommended implementation order

1. Finish the baseline (this run) and record it.
2. **Post-cleaning verification (Phase 5):** re-run the examiner on edited parts when steps were removed, and revert any part that gains blocking issues. Small, and it protects students directly.
3. **Retrieval of verified examples (Phase 2/3):** a small store of human-reviewed or official solutions, matched by topic and keywords, given to the solver as method hints. Needs reviewed data first (the rating page feeds it).
4. **Formalizer coverage (Phase 4):** Vi-ét equalities, "iff" statements. This raises how often the tools can check an answer.
5. **Multi-path Phase 2 (independent candidates + verification), evaluated on dev, then validation.**
6. **Adversarial verifier set:** intentionally wrong solutions, to measure false acceptance (Phase 6).

## 6. Baseline-v1 results

(Filled in from `benchmarks/results/eval-baseline-v1.metrics.json` when the run ends.)
