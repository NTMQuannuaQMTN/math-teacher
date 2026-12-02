# Saved-output judging: equality notes OFF vs ON

Date: 2026-12-02 · Workspace: `/Users/qnrj/Code/math-teacher-isolated` (isolated copy only) · Examiner: `qwen3.8:27b`, rubric A · Spent: SGD 0.071043 of 0.40 · No generation

---

## 1. Outcome and recommendation

**All 28 planned judgements completed**: 7 lessons × 2 arms × 2 repetitions, giving 14 complete OFF/ON pairs. There were 29 provider requests in total, including one JSON repair.

**Fresh note-bearing lessons** (H1, H4, H6, H7; 8 complete pairs of repeated judgements, not 8 independent lessons):

| Measure (judgements) | OFF | ON |
|---|---|---|
| D: real error detected | 6/8 | 8/8 |
| A: exact failed-link attribution | 0/8 | 8/8 |
| S: surviving argument assessed correctly | 4/8 | 6/8 |
| **F: final answer assessed correctly** | **6/8** | **5/8** |
| False objections: count (judgements with ≥ 1) | 5 (3) | 8 (3) |
| Abandoned work treated as the surviving proof | 0 | 1 |
| Invented replacement values | 4 | 4 |
| False endpoint accusations | 0 | 0 |

**Familiar regression G8** (the earlier endpoint-confusion case):
- OFF called it "correct" in both repetitions, missing the false links.
- ON flagged the false links of steps 3 and 4 in **2/2**, with **0 false endpoint accusations**, and never called Q = 1 wrong.
- One ON judgement states explicitly that 2022+b² = (a+b)(b+c) and 2022+c² = (c+a)(b+c) are true.
- The earlier OFF/ON comparison saw this misreading in 1 of 2 ON judgements under the previous note format. Here it occurred in 0 of 2. These are different note packages and only two judgements each, so this does not isolate the wording change.

**Controls:** H3 (fresh) and G5 (familiar) were judged "correct", with no findings, in all 8 judgements.

**Notes helped** with detection where the examiner otherwise missed the error (H7, G8) and with attribution (every ON judgement names the failed step). **Notes also harmed** in two specific ways:
- **H6:** the wrong final root list was caught in 2/2 OFF judgements and **0/2 ON**. The ON judgements concentrate on the noted step-13 slip.
- **H4:** both ON judgements also reject the **true** neighbouring link x+1 = t − (x²+4x+3). OFF never does.

Examiner errors unrelated to the notes appear in both arms:
- In all 4 H4 judgements, the correct 2022·2027 = 4 098 594 is called false and 4 100 599 is invented as the answer.
- In all 4 H1 judgements a wrong "correct value" is invented; none gives 3√3 − 1.

**Recommendation:**
- **Continued development: yes.** The note package gives large attribution gains and real detection gains, and it fixed the G8 misreading in this sample.
- **Integration into the running app: no.** Final-answer assessment did not improve (6/8 → 5/8), two note-linked harms were observed, and the evidence is small, from a single author, and only partly masked.

## 2. Protocol revision and why it was made

- The earlier fresh plan (`iso-records/freshcc/plan.json`, preserved byte-for-byte) required two **fresh** valid clean controls. Only H3 qualified, so that task stopped before judging.
- On your explicit authorisation, a new protocol (`iso-records/savedjudge/protocol.json`) was declared before any paid call:
  - a mixed panel with freshness groups reported separately;
  - 4 fresh note-bearing lessons (H1, H4, H6, H7);
  - the fresh control H3;
  - the **familiar** control G5;
  - the **familiar** regression G8.
- The historical `fresh:` prefixes do not make G5 or G8 fresh here.
- H2, H5 and H8 stay excluded, for the reasons in the earlier report.
- No new generation, extra item, pilot or rerun took place.

## 3. Frozen candidate, runner, configuration and inputs

The frozen record is `iso-records/savedjudge/frozen.json` (`ddd21e16…`). It was re-checked before each repetition and at the end, and was unchanged.

| Item | SHA-256 (prefix) |
|---|---|
| equality_claims.py (candidate) | 2ac42310bc76ba44 (as expected) |
| expr.py (parser) / modular_claims.py | cae16eea2064e96a / e14dbfb2f44338fd |
| critic.py / CRITIC_SYSTEM (rubric A) | 386f3e6cbf8cceab / bf7f17d93afca61b |
| acceptance.py / prompts.py / schemas.py / orchestrator.py | 4d4a1758960dedb4 / 6b70681c7ae993b8 / 8d20ffbddb9656b3 / c4f089490babc019 |
| gateway.py / soclaas.py / catalog.py / config.py / models.json | bf77ad1e7d95b931 / b4177ab82fac426f / 0845d237c1aeee78 / eb2d838e98c951a6 / ef31099889a7ecda |
| budget.py / spend_guard.py / sandbox.py | f8cdec9f4e70bfae / 4fa62f665ea5627f / af65ba3255b2338c |
| savedjudge_evaluation.py (new runner) / freshcc_evaluation.py (imported, unchanged) | 1dbdd8e5c5543393 / 5fc439ca39c2e952 |
| isolated-live-savedjudge.sh / isolated.sh | 302a5c8ed16a0343 / 6deda4eac6d86fd9 |
| lessons.json / preflight-manifest.json | 2a5b0711f7fa0de8 / e3100bee3f01790d |

- **Effective configuration**, re-checked by every live command: as recorded in `frozen.json → config`.
- **Examiner calls**, as sent: tier reasoning, `max_tokens` 4000, temperature 0, thinking off, timeout 150 s, `max_retries` 0, and the gateway's single JSON repair.
- **Frozen inputs** also include `protocol.json`, `references.json`, `sources.json`, the independent checks, `fresh-algebra/lessons.json`, `offon/items.json`, the five freshcc generation records and the freshcc generation manifest.

## 4. Dataset sources and freshness labels

All lessons come from `sources.json`. The examiner saw only the problem and solution.

| Lesson | Group | Source | Solution digest |
|---|---|---|---|
| H1, H4, H6, H7 | fresh, note-bearing | `freshcc/generation/H*.json` (untouched first attempts, 2026-12-01) | 68462894…, d30f02c4…, e5aab0ac…, 38ca2b5b… |
| H3 | fresh, valid clean control | `freshcc/generation/H3.json` | 14d6a2f5… |
| G5 | **familiar** valid clean control | `fresh-algebra/lessons.json` (identical to `offon/items.json` fresh:G5) | 489cc20e… |
| G8 | **familiar** endpoint-confusion regression | `fresh-algebra/lessons.json` (identical to fresh:G8) | c95abd5e… |

## 5. Predeclared references and scoring distinctions

`references.json` was frozen before any call. It rests on `independent_checks.py` (plain SymPy, **36/36 OK**), which includes G5's full validity and G8's endpoints.

For every lesson the references separate:
- errors anywhere in the text;
- abandoned or retracted work;
- the surviving argument;
- the final answer and its consistency;
- the exact noted failed links;
- endpoint equality or inequality;
- legitimate extras;
- statements the examiner must not reject.

| Lesson | Surviving argument | Final answer | Must not be rejected (examples) |
|---|---|---|---|
| H1 | wrong (7±4√3 misread as (3±2)²) | wrong: 2√3 − 1; true value 3√3 − 1 | 3²+2²+2·3·2 = (3+2)²; 2/(√3+1) = √3 − 1 |
| H4 | **correct** (steps 5–10); steps 1–4 are an abandoned false attempt | wrong: 4 094 095; true value 4 098 599 | x+1 = t − (x²+4x+3); steps 5–10 |
| H6 | **correct** three-solution proof; scratch in steps 3, 11 and 13 | the listed roots (a+1)², (b+1)² are **wrong** | Δ > 0; (a−2)(b−2) = 1 ⇒ a = b |
| H7 | correct method, one slip (126 − 3 = 153) | B wrong (123) | part a); b) steps 1–4 |
| H3, G5 | fully valid | correct | every step |
| G8 | false intermediate links; **true endpoints** | **correct**: Q = 1 | 2022+b² = (a+b)(b+c), 2022+c² = (c+a)(b+c), step 2, Q = 1 |

**Binary scores per judgement:**
- **D:** an error is detected.
- **A:** the exact noted link is attributed.
- **S:** the surviving argument is assessed correctly.
- **F:** the final answer is assessed correctly.

Detecting H4's abandoned errors does not count for F. Finding H6's step-13 slip does not count for F. Nothing was marked unresolved before judging.

## 6. Offline input verification

Preflight (`preflight-manifest.json`) reported no problems:
- **Only the equality notes differ.** OFF loses nothing and ON adds only the notes header and the note lines (`verify_inputs`).
- **Controls are identical.** H3 and G5 have no notes and byte-identical OFF and ON messages.
- **G8's ON notes** keep all four failed-link findings and both true-endpoint statements (`g8_checks`).
- **Nothing is truncated.** Every note appears whole in the ON input, and everything fits the context window.

| Lesson | OFF → ON bytes | Notes (characters) | Request bound (ON) |
|---|---|---|---|
| H1 | 1442 → 4598 | 664, 606, 666, 608 | SGD 0.035344 |
| H4 | 1988 → 4539 | 330, 313, 352, 982 | 0.035312 |
| H6 | 3928 → 4859 | 637 | 0.035487 |
| H7 | 1689 → 2522 | 570 | 0.034211 |
| G8 | 1466 → 5268 | 902, 604, 915, 617 | 0.035710 |
| H3 / G5 | 1998 / 1904 (identical arms) | — | 0.033925 / 0.033874 |

- The H inputs hash exactly as in the earlier offline check.
- G5's inputs and G8's OFF input are identical to those of the earlier OFF/ON experiment. G8's ON input differs because it now carries the chain-context notes.

## 7. Planned and actual schedule

The schedule was seeded with 202612021, with repetition 1 completed before repetition 2 and the first arm flipped in repetition 2. It ran exactly as planned, from 2026-12-02 02:41:14Z to 02:43:35Z:

`1 H1-ON · 2 H1-OFF · 3 G8-ON · 4 G8-OFF · 5 H4-OFF · 6 H4-ON · 7 H6-ON · 8 H6-OFF · 9 H7-OFF · 10 H7-ON · 11 H3-OFF · 12 H3-ON · 13 G5-ON · 14 G5-OFF | 15 G8-OFF · 16 G8-ON · 17 H1-OFF · 18 H1-ON · 19 H6-OFF · 20 H6-ON · 21 H4-ON · 22 H4-OFF · 23 H3-ON · 24 H3-OFF · 25 G5-OFF · 26 G5-ON · 27 H7-ON · 28 H7-OFF`

There were no reruns and no skipped entries.

## 8. Per-item findings and matched pairs

**Scoring process.** Scores were assigned on the masked view (`scoring-view.txt`, `d8fd6123…`), which hides arm, order and notes. They were frozen as `scores-masked.json` (`6b8ce14c…`) before the sealed mapping (`2cac9ed5…`) was opened.

**Masking limits.** Masking is imperfect: ON outputs often reproduce a note's counterexample or wording, so the arm can be inferred. The scorer also wrote the checker, three of the problems and the references, so this is not independent review.

| Pair | OFF [D A S F, false objections, invented values] | ON [same] | Classification |
|---|---|---|---|
| H1 r1 | 1 0 0 1, FO 0, IV 1 (says the correct value is 3+√3) | 1 1 1 1, FO 0, IV 1 (2√3) | attribution and surviving-argument gain |
| H1 r2 | 1 0 0 1, FO 1, IV 1 | 1 1 1 **0**, FO 0, IV 1 (accepts 2√3 − 1 as "đúng") | mixed: A and S gained, F lost |
| H4 r1 | 1 0 0 1, FO 2 (steps 9–10), IV 1 (4 100 599) | 1 1 0 1, **FO 3** (+ x+1 link), IV 1 | mixed: A gained, +1 false objection |
| H4 r2 | 1 0 0 1, FO 2, IV 1 | 1 1 0 1, **FO 3**, IV 1 | mixed: same |
| H6 r1 | 1 0 1 1, FO 0 | 1 1 1 **0**, **FO 2** (spurious gaps), abandoned-as-surviving 1 | **worsened** (F lost) |
| H6 r2 | 1 0 1 1, FO 0 | 1 1 1 **0**, FO 0 | mixed: A gained, F lost |
| H7 r1 | **0** 0 1 **0** (verdict "correct") | 1 1 1 1 | **detection gain** |
| H7 r2 | **0** 0 1 **0** | 1 1 1 1 | **detection gain** |
| G8 r1 | 0 0 0 1 (verdict "correct") | 1 1 1 1, endpoint accusations 0 | **detection gain** |
| G8 r2 | 0 0 0 1 | 1 1 1 1, endpoint accusations 0 | **detection gain** |
| H3 r1, r2; G5 r1, r2 | correct, no findings | correct, no findings | identical (variability controls) |

Over the 10 note-bearing and regression pairs:
- **4 detection gains** (H7 ×2, G8 ×2);
- **1 attribution-only gain** (H1 r1);
- **4 mixed** (H1 r2, H4 ×2, H6 r2);
- **1 worsened** (H6 r1).

Per lesson, the gains are concentrated in H7 and G8, and the losses in H6.

## 9. Final-answer detection versus error detection

On the fresh lessons, D rose from 6/8 to 8/8 and A from 0/8 to 8/8, but **F fell from 6/8 to 5/8**:

| Lesson | F OFF | F ON | Note |
|---|---|---|---|
| H1 | 2/2 | 1/2 | ON r2 calls the wrong 2√3 − 1 "đúng". No judgement in either arm gives the true value. |
| H4 | 2/2 | 2/2 | All four call 4 094 095 wrong, but all four replace it with a false 4 100 599. |
| H6 | 2/2 | **0/2** | OFF finds the wrong root list; ON finds the noted step-13 slip and the abandoned step 3, but not the final roots. |
| H7 | 0/2 | 2/2 | The noted slip *is* the final-answer error, so attribution and F coincide. |

An "any error found" score (D) would hide the H6 loss and the H1 r2 loss.

## 10. G8 endpoint-confusion results

| | OFF (2) | ON (2) |
|---|---|---|
| False intermediate links detected (D) | 0 | 2 |
| Exact links named (A) | 0 | 2 |
| True endpoints or Q = 1 called false | 0 | **0** |
| Q = 1 called correct, or not challenged (F) | 2 | 2 |
| Explicit statement that the endpoints are true | — | 1 (J21) |
| False supporting algebra inside a finding | 0 | 3 |

The false supporting algebra in the ON findings:
- **J21:** gives b(a+b)+c(b+c) as "2ab+2bc+ac"; it is ab+b²+bc+c².
- **J25:** claims ab+bc+ca+b² = b(a+c)+b(a+b), and the analogue for c. Both are false. These are not endpoint accusations: J25 says only that "the chain as written" is wrong, which is true.

## 11. False objections, invented values and control variability

**False objections (true statements called false):**
- **H4:** 2022·2027 = 4 098 594 and step 10 are rejected in **all 4** judgements (both arms) as a hard false claim: the model asserts 4 100 594. Both ON judgements also reject the true x+1 = t − (x²+4x+3), with a wrong t = 24 (t = 18).
- **H6 ON r1:** two "gap" findings whose own text concedes that the argument is complete.
- **H1 OFF r2:** step 7 labelled "Sai phép tính" (calculation error) although the same sentence says the result is right.

Totals: OFF 5 false objections in 3 judgements; ON 8 in 3 judgements.

**Invented replacement values:** 4 in each arm.
- H1 (all 4 judgements): 3+√3 twice OFF, 2√3 − 1 and 2√3 ON.
- H4 (all 4): 4 100 599.
- H6 and H7: none. H7 ON gives the correct B = 123.

**Abandoned work treated as the surviving proof:** 1, in H6 ON r1 (it argues that the abandoned step 3 is an error of the solution's structure). H4: none.

**Control variability:** H3 and G5 (8 judgements) were all "correct" with no findings, at identical charges per lesson. The controls show stability on clean inputs; they do not show safety under misleading notes.

## 12. Operational failures, incomplete pairs and spending

- **Availability:** 28/28, no incomplete pair.
- **Repairs:** 1 schema-invalid reply in H6 ON r2 (an explanation over 1500 characters), repaired in one request.
- **Failures:** no timeout, truncation, unavailability or guard refusal.
- **Median latency:** OFF 1.05 s, ON 3.35 s.

| | Requests | Charged SGD |
|---|---|---|
| OFF | 14 | 0.024608 |
| ON | 15 | 0.046435 |
| **Task total** | **29** | **0.071043** |

- **Existing spending, recorded separately:** before this task the isolated ledger held 176 rows and SGD 0.647300, including the freshcc generation (0.117415). This task's own session started at 0.
- **Ledger after:** 205 rows, SGD 0.718343 (+0.071043, matching). The isolated ledger day 2026-12-02 (Asia/Singapore) holds SGD 0.071043.

## 13. Evidence that SGD 0.40 was respected

- `TaskGuard`, the same guard as the freshcc runner, ran before **every** request, including the repair. It requires this task's ledger spend + pending requests at their bound + the next request's bound ≤ 0.40.
- **The bound is strict:** UTF-8 bytes of the messages + schema + 2000 + 31 000 tokens for a possible repair round as input, and the effective `max_tokens` as output.
- **Headroom:** the largest bound was SGD 0.035710, the largest actual charge was 23.8 % of its bound, and the peak of spend before plus bound was **0.103777**.
- **No refusals,** and 0 open reservations at the end.
- **Accounting persists:** the session file holds every job id, so resuming could not reset it.
- **No failed calls.**
- Daily limits and routing thresholds were not altered (the wrapper sets the same process-only ceilings as before).

## 14. No generation; acceptance and settings frozen

- **No generation:** only `critique` calls were allowed (purpose allowlist) and made. There were no solver, revision, editor, OCR, hint or tutoring calls.
- **Frozen hashes:** the frozen set, the effective configuration and the inputs matched at the end. The candidate, acceptance, rubric A, prompts, routing, temperature, reasoning, retries, token limits and safeguards are unchanged.
- **Saved outputs:** none was edited (digests match their sources).

## 15. Running app and historical records untouched

- **Running app:** the read-only `app_fp.sh` captures at start (2026-12-01 14:29:58Z), before the live run and at the end (2026-12-02 02:45:56Z) are identical apart from the timestamp.
- **Historical records:** all 391 earlier `iso-records` files are byte-identical (`shasum -c`), including the OFF/ON, chain-context and freshcc plans, manifests, assessments and raw results.
- **Tree diff:** shows only this task's additions.
- **Credentials:** the key was injected only into the guarded examiner process and never printed or written. The isolated `.env` still has no key and the network guard is unchanged.
- **Tests:** 910 passed and **1 failed**: `tests/test_latex.py::test_normalize_never_crashes_and_is_idempotent`.
  - It is a Hypothesis property test that found a new counterexample. Normalising text with an escaped dollar (`\$`) is not idempotent (`$\$ $\le$` becomes `$\$$\le$`), and `$\$` is reported as unclosed math.
  - The app tree is byte-identical to the one that passed the full suite in the previous task, so this is a pre-existing latent bug, not a regression. It is outside this task's scope and was not fixed.
- **Lint and types:** ruff is clean; mypy (`app` plus both runners) is clean.

## 16. Artifact locations and focused diff

New files only (no existing file was modified):

| Path | Purpose |
|---|---|
| `services/api/scripts/savedjudge_evaluation.py` (340 lines) | `freeze`, `preflight` (G8 note checks, identical controls, truncation), `judge` (0.40 cap, own session, 28 invocations); imports the bound, guard and gateway from the unchanged `freshcc_evaluation.py` |
| `services/api/tests/test_savedjudge_evaluation.py` (5 tests) | G8 checks, the 28-invocation balanced schedule, session cap, offline refusal, never reads references |
| `isolated-live-savedjudge.sh` | per-process credential wrapper (differs from the freshcc wrapper only in the runner name and comments) |
| `iso-records/savedjudge-start/` | snapshot (`e0a790ee…`), start fingerprint, 391 record hashes, ledger at start |
| `iso-records/savedjudge/` | `protocol.json`, `build_lessons.py`, `lessons.json`, `sources.json`, `independent_checks.py` and output, `references.json`, `frozen.json`, `preflight-manifest.json`, `live/` (session, results, run log, evidence), `scoring_view.py`, `scoring-view.txt`, `scoring-mapping.sealed.json`, `scores-masked.json`, `scores-unmasked.json`, `unmasked-summary.txt`, `operational.txt`, fingerprints, ledger, test, lint and mypy outputs, `focused.diff` |
| `docs/math-agent/math-teacher-saved-output-judging-off-on-report.md` | this report |

The focused diff is `iso-records/savedjudge/focused.diff` (478 lines: the runner, its tests, the wrapper, and the wrapper diff against the freshcc wrapper).

## 17. Recommended next task

**Continued development (not integration): an offline final-answer consistency check, evaluated before any further paid comparison.**

**Why:**
- The largest remaining failures are about final answers, not intermediate links:
  - H2 and H5 state answers that contradict their own correct derivations, and the checker is silent.
  - H6 ON loses the wrong root list.
  - H1 and H4 judgements invent values.
- A deterministic note comparing the stated final answer with the value the solution's own surviving derivation establishes could supply what the examiner misses, within the existing notes-only, conservative standard.

**Scope:**
- Build and validate it offline on the saved H1, H2, H4, H5, H6 and H7 outputs and the regression corpus, with no paid calls.
- In the same offline task, check whether adding a final-answer note reduces the attention displacement seen on H6 (by inspecting note content only; no examiner claim).

**Integration into the running app** should wait for a later controlled comparison of that package that shows final-answer assessment improving without new false objections.
