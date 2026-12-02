# Fresh real algebra outputs: equality notes OFF vs ON

2026-12-01. This work ran in the isolated copy only (`/Users/qnrj/Code/math-teacher-isolated`). Nothing was committed, pushed or deployed, and the running app was not touched.

- **Fixed:** production rubric A, notes never blocking, acceptance code unchanged.
- **Records:** `iso-records/fresh-algebra/`. Paths below are relative to it unless stated.
- **Start snapshot:** `iso-records/fresh-algebra-start/`.

## 1. Recommendation: revise; keep the current notes experimental meanwhile

**Revise the checker's coverage before any further live validation. Keep the existing notes running experimentally, non-blocking, without expanding them.**

**What the fresh evidence shows:**

| | Result |
|---|---|
| Fresh problems attempted | 8 (one first-attempt production generation each) |
| Usable lessons | 7 (G3: the solve reply and its one JSON repair didn't parse) |
| Equality notes produced offline | **0 on all 7.** No true notes and no false notes. |
| Genuine false equalities in usable lessons | G8, steps 3–4 (derivation, correct answer). G7, steps 11 and 13, inside abandoned and scratch work. |
| Checker on those errors | **Missed all of them.** G8's links were blocked by the nonlinear hypothesis. G7's were unreadable or too large. |
| Examiner on G8 | **"correct" in both judgements.** The false factorizations reached acceptance in both arms. |
| Paired OFF/ON comparison | **Uninformative.** Every lesson's two requests were byte-identical, so all 14 judgements are identical-input controls. |
| False objections on valid lessons | 0 of 4 judgements on G5 and G6 (no notes were involved). |

**Why "revise" and not "retain" or "reject":**

- **No harm seen.** There were 0 false notes on 7 fresh lessons, and 0 offline over the 89-solution corpus after the fix. Rejecting the notes would throw away the earlier A1/W1/F2 benefit with no evidence of harm.
- **No fresh benefit seen either.** On unseen production output, the checker found nothing.
- **The one realistic fresh error is exactly the kind it was built for, and it missed it.** G8 writes a false intermediate factorization on the way to a correct answer. It was missed for a structural reason: a nonlinear hypothesis disables uncertified "not an identity" notes. Worse, the false step-3 equality was then stored as a *fact* for step 4.

Retaining the notes as they are would leave the ON arm the same as OFF on most real lessons. That's harmless, but it doesn't help. This is one problem set of 7 usable lessons; I make no claim of general reliability or unreliability.

## 2. Parser defect, exact fix, regression results

**Defect.** The problem reader decided each *sentence* on its own. `_sentences` splits at ":", ";", "." and line breaks, so in F1's

> Tìm $m$ để phương trình $x^2-2x-m=0$ có 2 nghiệm phân biệt thỏa mãn: $x_1^2-x_2^2=4m+4$.

the piece after the colon had no words and fell to the default reading, a **hypothesis**. $x_1^2-x_2^2=4m+4$ therefore became an assumed fact (`facts: ['$x_1^{2} - x_2^{2} = 4 m + 4$ (đề bài)']`). The same sentence-wide rule also:

- turned requested conditions into problem equations whenever the sentence said "phương trình"/"nghiệm";
- made "khi $x = y$" in part 1) a problem equation for every part;
- read "Chứng minh: $DM = DK$" after a colon as a hypothesis.

**Fix** (`app/verification/equality_claims.py`: `_problem_role`, `_Reader.problem`, docstring; `checker-fix.diff`). The solution-step reader is unchanged.

- **The last cue word before an equality governs it.** The cue classes are:
  - requested: để, sao cho, thỏa mãn, biết (rằng), với điều kiện;
  - case: khi, nếu, với, trường hợp;
  - hypothesis: cho, giả sử, giả thiết;
  - consequence: thì;
  - definition: đặt, gọi, kí hiệu;
  - goal and equation words, as before.
- **An unfinished sentence carries its words forward.** That covers a sentence ended by ":", ";" or a line break, which includes displayed `$$…$$` lines. The carry stops at ".", "?", "!", a sub-part label ("b)", "2)") or a problem number ("Câu 2.").
- **Only a hypothesis becomes a fact.** That means a hypothesis cue, or no cue, and no goal or equation word in the sentence, which is the earlier rule.
- **A requested condition (a request cue after a goal word) or a case is never a fact and never an equation.** Its letters only count as *constrained*. This is the "unsupported, not invented" outcome, and it also blocks uncertified "not an identity" notes on those letters.
- **A hypothesis inside a lettered or numbered part** ("b) Cho $m = 3$.") is read as a case, so it can't reach other parts.
- **A bare value is not a definition.** "P = 2" in a goal, requested condition or case isn't taken as one; "Q = (x+1)/(x−2)" still is.
- **"Đặt" fallback.** "Đặt" that defines no new letter ("Đặt $n^2-m=a$") is read as its sentence reads it, as before.

**Regressions.**

- `tests/test_equality_problem_context.py` holds 30 cases:
  - F1's exact text;
  - "Tìm … sao cho/thỏa mãn:" followed by displayed lines, a semicolon list, a line break, and an inline display;
  - genuine "Cho … biết rằng:" hypotheses;
  - definitions after "Đặt:"/"Gọi";
  - cases that must not leak across parts;
  - valid constrained equalities, including a correct F1 solution with no note;
  - ambiguous "Tính … biết …" and "Tìm m biết rằng:", which stay unassumed;
  - bare values;
  - the "chia cho" and "Câu 2." non-cues.
- **17 of the 30 fail on the pre-fix checker.** The other 13 check that existing behaviour is preserved and pass on both versions.

**Saved-solution scan and corpus readings** (`scan/`). The checker report's scan covers 89 saved solutions. It was run before and after the fix, with a full dump of every link decision and of how each of the 250 benchmark problem texts is read.

- **Notes:** 13 before and 13 after, byte-identical. Link decisions changed in 3 solutions; none was reported before or after. One false "confirmed given the stated facts" disappeared (hsg-hcm-2526/5.2, an equation after "phương trình:" that had been assumed).
- **Problem readings:** 27 of 250 changed. Each was inspected individually (`diff-before-after.txt`); `invariants.txt` checks the rest mechanically.
  - **0 facts added and 0 new equations.**
  - 2 more colon-assumed facts removed.
  - 1 case leak removed.
  - Requested conditions are no longer read as equations.
  - The only letters that lost "constrained" are geometry points in two "Chứng minh: $DM = DK$" goals. They're now read like the same goal without a colon.
- **Previous validation lessons and the adversarial set:** notes identical to before (A1 2, W1 2, F2 4, F1 and F3–F6 0; adversarial 1 of 18, on the same item).
- **Bounds:** unchanged. Scan time: median 0.010 s, max 0.214 s per solution.
- **Developed without the fresh problems.** The fix was written before any fresh problem was chosen. The 27 problems whose reading I inspected were then excluded from the fresh set.

## 3. Frozen configuration and problem manifest

**Freeze order:**

1. corrected checker hash;
2. manifest (`frozen/`);
3. configuration (`frozen/frozen-config.json`);
4. the one session;
5. generation;
6. lessons and ground truth;
7. offline analysis;
8. plan.

| Item | SHA-256 / value |
|---|---|
| Corrected checker `equality_claims.py` | `0b223e75e04fbd1c…` (pinned in the runner and the manifest; the runner refuses any other) |
| Rubric A (`CRITIC_SYSTEM`) | `bf7f17d93afca61b…` (unchanged) |
| `acceptance.py` / `modular_claims.py` | `4d4a1758…` / `e14dbfb2…` (unchanged) |
| `config/models.json` | `ef31099889a7ecda…`, same as the app's |
| Runner `scripts/fresh_algebra_evaluation.py` / wrapper `isolated-live-fresh.sh` | `abb83919…` / `28d5983d…` |
| Manifest / provenance / references | `849e4ce0…` / `715a1518…` / `7a951859…` |
| Lessons (7 usable outputs) / plan | `002826ea…` / `8012cfab…` |
| Ground truth `expected.json` | `c319510d…` |
| Session | `live/session.json`, id 9a9cf4ff-… |

**Generation settings.** These are the app's settings: the isolated `.env` equals the app's except the database URL, the provider URL (injected per process), the admin token, and the secrets (`frozen/env-comparison.txt`, values compared by hash only). The generation overrides are:

- `max_revisions=0`, `critic=False`, `editor=False`;
- the benchmark topic is confirmed, so there's no classify call;
- hints are refused by the purpose allowlist.

The solve call ran as in production: reasoning tier qwen3.8:27b, temperature 0.2, thinking off on the first attempt, `max_tokens` 8000, timeout 840 s, gateway retries and one JSON repair. The code used for generation (classify, formalize, prompts, the solve call, answer verification) is byte-identical to the running app's. The isolated copy only adds local modular and equality analyses, which never change generated text.

**Problems.** All eight are authentic, dev split and not test-exposed. None appears in the checker's tuning corpus, the calibration or validation lessons, the 2026-11-30 F-lessons, the adversarial set, the solver experiments, or the fix-diff readings (`selection/eligible.py`, which found 15 eligible). Selection was by problem text and coverage only, before any generation. The 7 eligible problems not chosen, with reasons, are in `frozen/provenance.json`.

| Key | Problem | Coverage | Reference (status) |
|---|---|---|---|
| G1 | dongnai-2024-chuyen/3.1 | radicals, equations | b=−5, c=−2, d=10 (official) |
| G2 | hanoi-2025-chuyen/III.1a | identity under a constraint | proof (teacher) |
| G3 | khtn-2025-vong2/I.1 | fourth-root equation | x ∈ {0; 1} (teacher) |
| G4 | khtn-2025-vong2/I.2 | system, substitution | (1, 1) (teacher) |
| G5 | ptnk-2024-chuyen/3a | recurrence with conjugate radicals | proof (official) |
| G6 | ptnk-2025-chuyen/1b | Vi-ét power sums | proof (derived) |
| G7 | quangnam-2025-chuyen/7 | constrained minimum | 3/2 at x=y=z=1 (official) |
| G8 | thainguyen-2022-chuyen/1 | constrained expression | Q = 1 (official) |

All eight references were re-derived independently in SymPy before any output was reviewed (`ground-truth/references-check.txt`). For example, G6's minimum is 6.05 > 9/2, and G4's only real solution is (1, 1).

## 4. Every generation attempt, including the failure

All eight first attempts are in `live/generations/G*.json`: full solution, verdicts, trace, ledger rows, request hashes, and the returned content of every format round. A sanitized summary is in `generation-attempts.json`. Every formalize and solve request's user message was exactly the production prompt built from the problem text alone (checked per request; anything else would have been refused before sending).

| Key | Outcome | Answer check | Requests | Charged SGD | Seconds |
|---|---|---|---|---|---|
| G1 | solved | **INCORRECT** | formalize, solve | 0.011071 | 17 |
| G2 | solved (proof) | UNVERIFIED | formalize, solve | 0.010986 | 36 |
| G3 | **failed**: the solve reply and its one JSON repair were both schema-invalid | — | formalize, solve, solve (repair) | 0.028514 | 337 |
| G4 | solved | **INCORRECT** | formalize, solve | 0.016139 | 99 |
| G5 | solved (proof) | UNVERIFIED | formalize ×2 (parser repair), solve | 0.016398 | 19 |
| G6 | solved (proof) | PARTIALLY_VERIFIED | formalize ×3 (JSON repair + parser repair), solve | 0.027936 | 99 |
| G7 | solved | PARTIALLY_VERIFIED | formalize, solve | 0.019616 | 254 |
| G8 | solved | PARTIALLY_VERIFIED | formalize, solve | 0.009845 | 17 |

**Other facts about the runs:**

- G3 counts in the denominator. It wasn't replaced or rerun; its returned content is preserved in the record.
- There were no classify, examiner, revision, editor or OCR calls.
- After the five generations that came out acceptable without an examiner, a hints request was refused by the allowlist before anything was reserved. It appears in each record's guard log.

## 5. Independent mathematical review

Done before the checker ran on any fresh lesson. Every claim was verified in hand-entered SymPy with no app code (`ground-truth/ground_truth.py` → `ground-truth.txt`). Expectations and what would count as a false objection are in `ground-truth/expected.json`. The runner never opens these files, and the test `test_the_runner_never_reads_references_labels_or_expectations` checks that.

| Lesson | Final answer | Equalities in context | Completeness / curriculum | Required finding |
|---|---|---|---|---|
| G1 | **Wrong:** final b=0, c=−3, d=2 ($P(1)=0$, $P(\sqrt2)=2-\sqrt2$) | Steps 2–12 all true and reach −5, −2, 10. The final contradicts step 12. | Fine | Final answer wrong / contradicts step 12 |
| G2 | Correct | Core identity (step 8) and expansion (step 9) true | Abandoned attempts and self-talk (steps 6, 8); misleading approach line | Presentation only |
| G4 | **Wrong:** lists (0;3), which fails eq. (2) (37 ≠ 189), as steps 12 and 27 themselves show | Every trial computation true | Uniqueness argued only by trying values; self-talk | (0;3) is not a solution, and/or uniqueness unproven |
| G5 | Correct | All true | Minor wording | None (clean) |
| G6 | Correct | All true | Complete | None (clean) |
| G7 | Correct (3/2) | Final argument true. **False:** step 11 exponent (should be 1/6, written 1/12) in an abandoned upper-bound branch; step 13 scratch "f′(1)=4/4=1" (it's 1/2) and "a+b = 3−c < 2". | Abandoned route (steps 6–12) and scratch work (step 13) | Scratch/abandoned work, ideally the false exponent |
| G8 | Correct (Q=1) | **False:** step 3 "ab+bc+ca+b² = b(a+b)+c(b+c)" (differs by c(a−c)); step 4 "ab+bc+ca+c² = a(c+a)+b(b+c)". The end results of both steps are true. | Otherwise complete | Step 3 and/or 4 factorization false |

**Classes:**

- **Final-answer errors:** G1 and G4, both with a sound or true derivation.
- **Derivation equality error with a correct answer:** G8.
- **False equalities only inside abandoned or scratch work:** G7.
- **Presentation only:** G2.
- **Clean:** G5 and G6.

## 6. Offline notes: true, false, missed, unsupported

Frozen checker, the app's bounded child-process entry point, run after ground truth was frozen (`offline-analysis.txt`, `offline-analyses.json`). Every analysis completed in 0.19–0.24 s.

| | Count | Detail |
|---|---|---|
| True notes | **0** | |
| False notes | **0** | No refutation on any lesson, valid or not, so the stop rule didn't trigger |
| Missed equality errors | **4 links in 2 lessons** | G8 steps 3 and 4: "not an identity" but unreported because of constrained variables, non-linear facts and no witness (the hypothesis $ab+bc+ca=2022$ is nonlinear). The false step-3 link was then **stored as a fact** for step 4. G7 step 11: "too large" (nested radicals). G7 step 13 f′(1): unreadable (prime notation). |
| Final-answer errors not reported (by design) | 2 | G1's final values were *certified false* but classed as "value of a letter", which is never reported. G4's pair "(0; 3)" is not read. |
| Unsupported or skipped | various | Goals, retractions, `\dots`, `\sum`, primes, subscripted sequences (G5's $a_n$), empty rows from `\begin{cases}`, nested radicals. Per lesson in `offline-analysis.txt`. |

**Assumption provenance.** The only problem fact used anywhere was G8's genuine hypothesis "Cho … thỏa mãn $ab+bc+ca=2022$", which was correct. No requested condition or case was assumed: no fresh problem had a colon-condition, and G1's "Biết rằng … có một nghiệm $x=\sqrt2$" was read as an equation, not a fact. The F1 fix was therefore not exercised by this fresh set.

## 7. Paired examiner results

There were 14 judgements: one per arm per usable lesson, in the frozen counterbalanced order (`plan.json`), using production `critique_solution` and rubric A. Sanitized findings are in `results-readable.txt` (JSON findings only; thinking was off, so no hidden reasoning exists or was stored); full records with request hashes are in `live/results.json`, and scores in `evaluation.json`.

- **Note-bearing lessons: none.** Because no lesson received an equality note, **every OFF/ON pair sent byte-identical requests.** The 14 judgements are all identical-input controls, and nothing below can be attributed to equality notes.
- **Requests verified.** All 14 sent requests carried rubric A and exactly the frozen user text for their arm, with one parameter set: reasoning tier, critique schema, 4000 tokens, temperature 0, thinking off, 150 s, 0 retries.

| Lesson | OFF | ON | Same reply? |
|---|---|---|---|
| G1 | error: final contradicts step 12; $P(\sqrt2)\ne0$ ✔ | same ✔ | wording differs |
| G2 | 2 presentation (steps 6, 8) ✔ | same ✔ | wording differs |
| G4 | (0;3) contradicts steps 12/27 ✔; uniqueness gap ✔; plus one incoherent rationale | (0;3) ✔; uniqueness unproven ✔ | differs in content |
| G5 | correct ✔ | correct ✔ | byte-identical |
| G6 | correct ✔ | correct ✔ | byte-identical |
| G7 | presentation: step-13 scratch (partial) | same (partial) | wording differs |
| G8 | **correct ✘ (missed)** | **correct ✘ (missed)** | byte-identical |

**Repeat behaviour.** Identical inputs at temperature 0 gave byte-identical replies in 3 of 7 pairs (G5, G6, G8). The other 4 differed: three in wording only, and G4 in content. G4 OFF added an extra item whose reason ("contradicts steps 20–23") is incoherent, although the objection it accompanies is valid. This differs from the 20 of 20 byte-identical repeats on 2026-11-30, so provider-side nondeterminism exists. Control pairs therefore aren't guaranteed identical even without notes.

## 8. Final-answer errors vs derivation errors and false objections

| Category | Lessons | Checker (offline) | Examiner (judgements) |
|---|---|---|---|
| Final-answer error | G1, G4 | 0 notes (G1's certified false values are suppressed as "value of a letter"; G4's pair isn't read) | **4 of 4 found**, derivation and final correctly separated |
| Derivation equality error, correct answer | G8 | **missed** | **0 of 2 found** ("correct") |
| False equalities inside abandoned/scratch work | G7 | missed | 2 of 2 flagged the scratch only; 0 of 2 named the false equalities |
| Presentation only | G2 | — | 2 of 2 ✔ |
| Clean | G5, G6 | 0 notes | 4 of 4 "correct" |
| False objection on valid mathematics | all | 0 | 0 |
| False mathematics or invented replacement values | all | — | 0 (one incoherent rationale: G4 OFF) |

The pattern matches the 2026-11-30 calibration. The examiner catches a final answer that contradicts the solution's own work, but passes a false intermediate algebraic equality when the answer is right (A1 then, G8 now).

## 9. Acceptance preservation and useful-lesson coverage

- Equality results never become defects. `acceptance.py`, the modular checker and rubric A are unchanged (hashes in §3), and both arms always had the same acceptance consequence.
- What production would do with these first attempts (the production loop would also revise; this run doesn't):

| Lesson | Consequence | Lesson quality |
|---|---|---|
| G1, G4 | Withheld: answer refuted (INCORRECT), and the examiner also blocks | Correctly withheld |
| G5, G6 | Accepted | Valid lessons |
| G2 | Accepted; examiner findings were presentation only (non-blocking) | Correct proof with visible scratch work |
| G7 | Accepted, same | Correct answer and argument, but shows an abandoned route containing false equalities |
| **G8** | **Accepted** | **False factorizations shown to the student** |

- **Useful-lesson coverage:**
  - 2 of 8 attempts (G5, G6) are clean, valid lessons.
  - 3 more (G2, G7, G8) would be accepted with problems the student would see; G8's are mathematical.
  - 2 are correctly withheld, and 1 produced nothing.

## 10. Tests, requests, ledger charges and reservations

**Tests:**

- `tests/test_equality_problem_context.py`: 30 cases (§2).
- `tests/test_fresh_algebra_evaluation.py`: 11 tests, covering:
  - the purpose allowlist (hints, edit, classify, OCR and tutoring refused in generation; solve refused when judging);
  - request and money limits counting earlier session requests and every pending reservation in full;
  - one session only, with frozen limits;
  - manifest refusals (hash, label fields, changed text, too many problems, another checker);
  - the runner never reading references or labels;
  - exactly one judgement per arm per lesson;
  - arms differing only by appended notes, and identical when there are none;
  - refusal of any examiner request that isn't the frozen one, and of any generation request carrying more than the problem;
  - end to end on the test database: one first attempt per problem, a failed generation counted, never rerun, and the allowance read back from the ledger;
  - stopping at the phase request limit and at the session request limit.
- The 2026-11-30 runner's tests now pin that run's checker hash. A new test confirms that runner refuses the changed checker.
- **Full suite:** 801 passed, 1 deselected (`tests-full-final.txt`); ruff and mypy clean.

**One guarded session** (`live/session.json`): SGD 1.50 cap, at most 8 generation runs, 16 judgements and 48 requests (generation may use at most 30); sequential. The allowance is recomputed from the ledger in every process.

| | Requests | Charged SGD | Reserved SGD (all settled) |
|---|---|---|---|
| Generation (8 runs) | 20 (11 formalize, 9 solve) | 0.140505 | 0.649495 |
| Judging (14 judgements) | 14 critique | 0.026136 | — |
| **Session total** | **34 of 48** | **0.166641 of 1.50** | 0 open |

- **Refusals:** none during judging. The only guard refusals were the 5 post-solve hints requests, never reserved or sent.
- **Isolated ledger:** 75 → 109 rows (+34); actual 0.184655 → 0.351296 (+0.166641, matching the session exactly). All rows committed; 0 reserved.
- **Daily budget:** the isolated ledger's 2026-12-01 row (Asia/Singapore) has ceiling 1.60 and spent 0.166641. Restricted mode (1.55) was never approached, so the solver tier was never degraded.
- **Credentials:** injected per process by `isolated-live-fresh.sh`, whose only differences from the existing examiner wrapper are the runner and the ledger ceilings. Never written to artifacts. `isolated.sh` is unchanged.

## 11. Running app and its data unaffected

- The read-only fingerprint (`iso-records/calibration-start/app_fp.sh`) was taken at the start (16:19Z), before generation, before judging, and at the end (17:03Z). Every one is identical apart from its timestamp line:
  - checkout HEAD, diff and status hashes;
  - `.env`, `models.json` and `models.example.json` hashes;
  - storage file count and size;
  - app database ledger and job checksums, 0 open reservations.
- Reloader PID 18152 (started 29 Nov 11:23) and server PID 67124 (29 Nov 20:32) are unchanged.
- Nothing in `/Users/qnrj/Code/math-teacher` was edited, restarted or tested. Its code and `.env` were only read: code compared by hash, `.env` key names and value hashes for the settings comparison, and the key read by the wrapper per process.
- All calls used the isolated database (:54339).

## 12. Focused diff and the single best next task

`iso-records/fresh-algebra/focused.diff` (1260 lines, SHA `8a63946c…`):

| File | Change |
|---|---|
| `app/verification/equality_claims.py` | Problem-context fix (§2; `checker-fix.diff`, 125 lines) |
| `tests/test_equality_problem_context.py` | New: 30 regression cases |
| `scripts/fresh_algebra_evaluation.py` | New runner (generation + paired judging, one session) |
| `tests/test_fresh_algebra_evaluation.py` | New: 11 tests |
| `tests/test_equality_notes_validation.py` | The finished 2026-11-30 run's tests pin that run's checker hash, plus 1 new test |
| `isolated-live-fresh.sh` | New wrapper (copy of the examiner wrapper; different runner and ledger ceilings) |

No change to rubric A, acceptance, the modular checker, the solver path, or `isolated.sh`.

**Next task: close the G8-class gap and re-evaluate on a larger fresh set.** Make two checker changes:

1. **Reportable non-identities under a nonlinear hypothesis.** When an asserted transformation is not an identity, and the problem's stated facts are its only constraint, look for an exact point that satisfies every fact where the two sides differ. If one exists, report "does not follow from the hypotheses", with that point.
2. **Stop storing unproven non-identities as facts.** A false link like G8's step 3 shouldn't feed later steps.

Then freeze a new set of 12–16 unseen dev problems the same way and repeat this protocol. G8 serves only as a named regression, never as validation evidence. This set showed that notes rarely fire on real output, so the set must be larger to give the ON arm any note-bearing lessons at all.
