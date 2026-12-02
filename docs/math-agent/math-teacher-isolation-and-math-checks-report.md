# Isolated development and deterministic checks of finite modular claims

Date: 2026-11-29 (all times UTC) · Source branch `sprint/model-research` at `62d480f` plus its uncommitted work
Nothing was committed, pushed or deployed. No provider calls were made. The running app, its checkout and its data were not changed.

## 1. Outcome

**Partially fixed.**

| Problem | Result |
|---|---|
| Editing code restarts the running app | **Fixed for this work.** All edits and tests happened in an isolated clone outside every watched path, with its own Postgres container and no provider key. The app's server process was the same before and after (§3). |
| A false modular claim in a lesson goes unnoticed (x⁷ ≡ x⁻¹, P(x) ≡ −x⁻¹ mod 107) | **Fixed offline.** Explicitly quantified false claims are refuted exhaustively, with a counterexample, and **block acceptance** as deterministic defects. Implicitly quantified ones become counterexample notes for the examiner. |
| A true pivotal lemma asserted without proof (x ↦ x⁷ permutes ℤ*₁₀₇) is accepted | **Partly fixed.** The fact is checked (true, exhaustively). The missing argument is detected structurally and sent to the examiner, with a targeted rubric line. Whether the examiner then reports the gap **awaits live validation**, so this case is **not** blocked offline. |

Reported separately, as asked:
- **Correctness:** both captured lessons have the correct number, 7.
- **Truth of the claims:** one lesson contains three false congruences. The other contains only true ones.
- **Explanation completeness:** one lesson is invalid; the other is missing a graded step.
- **Accepted-lesson coverage:** unchanged for valid lessons. One invalid-derivation lesson that the examiner missed is now withheld.

Withholding more is not presented here as greater mathematical accuracy.

## 2. Source and isolated development locations

| | Path |
|---|---|
| Running app's checkout (read-only throughout) | `/Users/qnrj/Code/math-teacher` (API: `services/api`, served by `uvicorn --reload` on :8000; web on :3000) |
| Isolated copy (all edits and tests) | `/Users/qnrj/Code/math-teacher-isolated`: a `git clone --no-local` (not a worktree), branch `iso/math-checks`, **no remotes** |
| Isolated records | `/Users/qnrj/Code/math-teacher-isolated/iso-records/`: `start-tree.tgz` (isolated starting snapshot), `tests-before.txt`, `tests-after.txt`, `focused.diff` |
| Guard script | `/Users/qnrj/Code/math-teacher-isolated/isolated.sh` |
| This report | `/Users/qnrj/Code/math-teacher-isolated/docs/math-agent/math-teacher-isolation-and-math-checks-report.md` |

**How the starting state was reproduced:**
- The working diff of the original (`git diff HEAD`, SHA-256 `58c349ec…`) was applied to the same commit.
- All 12 untracked source and test entries were copied. Their SHA-256s matched one by one.
- The non-secret, gitignored `config/models.json` was copied.
- `services/api/.env` (credentials) was **not** copied.
- The isolated `git diff HEAD` hashes to the same `58c349ec…`.

The original's state at start was recorded outside both checkouts:
- HEAD, status, working diff, untracked list and hashes;
- `.env` and catalogue hashes;
- the uvicorn process table;
- a read-only database fingerprint.

## 3. Isolation boundaries and evidence that the running app was unaffected

### Inspection (read-only)

- **Reloader and server.** PID 18152 is the reloader, started 03:23:22Z; it watches its working directory `services/api`. PID **67124** is its server child, started **12:32:00Z**. That is when the previous task wrote `tests/test_reasoning_effort_experiment.py`, which confirms that any `.py` change under `services/api` restarts the server.
- **Defaults point at the app.** The app's `.env` points at Postgres `127.0.0.1:54329/mathtutor` and holds a SoCLaaS key. The code's **default** `DATABASE_URL` is the same database.
- **Tests do too.** By default the tests create their database on that same server (`TEST_DATABASE_ADMIN_URL` default).

### Boundaries of the isolated copy

| Boundary | Isolated setting | Why it cannot reach the app |
|---|---|---|
| Files | `/Users/qnrj/Code/math-teacher-isolated`, a separate clone with no remotes | Outside the app checkout, so the reloader never sees it. Nothing can be pushed to the original. |
| Database | Container `math-teacher-isolated-pg` (postgres:17-alpine, local image, tmpfs), `127.0.0.1:54339/isodev` | A different server process and port. Tests create and drop their own database there (`TEST_DATABASE_ADMIN_URL`). |
| Storage | `services/api/var/storage` inside the isolated copy; tests use pytest tmp dirs | Never the app's `var/storage` |
| Providers | No `SOCLAAS_API_KEY` anywhere; `SOCLAAS_BASE_URL=http://127.0.0.1:9/v1` (dead port); the tests' `_no_live_network` guard blocks every non-loopback socket | No key, no reachable endpoint, and a guard |
| Ports | :8100 if a dev server is ever needed (none was started) | The app uses :8000 and :3000 |
| Environment | `isolated.sh` unsets every inherited provider, database and storage variable | Nothing leaks in from the shell |

The isolated `.env` mirrors the app's **non-secret** values, so tests behave identically. A first attempt with fixture providers in `.env` made 19 tests fail, because test settings inherit `.env` fields; that version was replaced.

**The guard refuses unsafe configuration before any command.** `isolated.sh` checks the location, remotes, `.env` contents, the container, and the settings and test URLs as resolved in Python. It refused, and exited with code 3, in all five negative tests:
- the app's database in `.env`;
- a provider key in `.env`;
- a live provider setting;
- being run from inside the app checkout;
- the isolated database being stopped.

### Evidence the running app was unaffected

Checked after every edit batch and at the end:

| Check | Start (15:20:20Z) | End | |
|---|---|---|---|
| Reloader PID / start | 18152 / 03:23:22Z | 18152 / 03:23:22Z | unchanged |
| Server child PID / start | **67124 / 12:32:00Z** | **67124 / 12:32:00Z** | **never restarted** |
| App checkout: HEAD, `git diff HEAD` hash, `status`, untracked files and hashes | recorded | identical | no new files |
| `.env`, `models.json`, `models.example.json` SHA-256 | recorded | identical | |
| App storage | 13 files, 3,388 KB | 13 files, 3,388 KB | |
| App database: `llm_calls` (count, max times, md5 over id/status/charge), `jobs` (count, md5 over id/status/updated), `solutions` count | 2,360 / 93 / 47 | identical | **0 ledger rows since 15:20:20Z** |

Uvicorn's own reload log goes to your terminal and was not readable from here. Process identity and start time are the evidence instead; a reload replaces the server child process.

**The previously interrupted solve was not repaired.** Job `1c5ee8e7` (12:27:24Z) is now `failed` with `worker_timeout`. The app's own sweep set that at 13:19:24Z, and its expired reservation was charged SGD 0.081076 as reported before. Both records were left as they are.

A pre-existing git worktree `/Users/qnrj/.local/mt-serve` (detached at `cd1f02a`) was noticed and not touched.

## 4. Mathematical diagnosis: truth vs explanation quality

Inputs: the dev item `haiphong-2025-chuyen-dubi/5a`, T = ∏₍ₓ₌₁…₁₀₇₎ (1 + x + … + x⁶) mod 107. The official answer is 7, and the official solution proves the injectivity of x ↦ x⁷ using Fermat, and cites Fermat and Wilson without proof.

Saved evidence, copied read-only into `tests/fixtures/modular_claims_2026_11_29/captured_lessons.json`. User, owner and job IDs were not copied. The lessons are the stored final versions.

| | Accepted lesson (`…131403Z-3ce4b9`, `medium`) | Withheld lesson (`…131739Z-b9c9e5`, unspecified) |
|---|---|---|
| Solution version shown | `b1dd8e7d95d2417a`; examiner reviewed the same digest | `2819a980f595c15d`; examiner reviewed the same digest |
| Formalization / tool verification | no template, so UNVERIFIED (no evidence) | no template, so UNVERIFIED |
| Acceptance | `accepted`, examiner "correct" | `blocking_findings`, `both`. The examiner's blocking reasons were: step 3's Fermat "proof" is circular (justified), and Fermat used without proof (contradicted by the official key). **It did not mention the false steps.** |
| Numerical answer | **7: correct** | **7: correct**, by coincidence |
| Truth of the assertions | All checked assertions are true. Step 3: x ↦ x⁷ permutes ℤ*₁₀₇, **true** (all 106 residues). Steps 1 and 7: numeric congruences, true. | Step 6, x⁷ ≡ x⁻¹ (x ≢ 0): **false** at 104/106 (x = 2: 21 vs 54). Step 9, P(x) ≡ (x⁻¹ − 1)/(x − 1): **false** (x = 2: 20 vs 53). Step 10, "∀x ∈ {2, …, 106}: P(x) ≡ −x⁻¹": **false** at 104/105. Steps 2, 4, 8 and 20–22 are true. The product of the false factors happens to equal the true product, so 7 survives. |
| Justification supplied | Step 3 gives only "gcd(7, 106) = 1 (vì 106 = 2·53)". **No derivation of a ≡ b from a⁷ ≡ b⁷, and no table.** The official guide awards 0.25 points for exactly this. | The derivation rests on false steps 6, 9 and 10, so it is **invalid**. |
| Method and curriculum | Group-theory language (ℤ*_p, "nhóm nhân", "cấp") is beyond Grade 9. Citing Fermat or Wilson is fine at chuyên level, per the official key. | Proves Wilson; its "proof" of Fermat trails off. Citing Fermat would have been acceptable. |

Neither correct final number is evidence that its derivation is valid.

## 5. Exact changes and focused diff against the isolated starting snapshot

Focused diff: `iso-records/focused.diff`, 1,265 lines, SHA-256 `187d777f…`, against `iso-records/start-tree.tgz`.

| File | Change |
|---|---|
| `app/tools/modular.py` (new, 236 lines) | Exact, bounded checker. `check_congruence` (∀x ∈ D: lhs ≡ rhs mod m) and `check_permutation` (x ↦ f permutes the residue set D). Expressions come from the **existing whitelisted parser** (`app/tools/expr.parse`, AST-based, no code execution), parsed with SymPy evaluation **off** so poles are kept. They are evaluated by a small residue evaluator: integers, the variable, +, ·, integer powers, and division only by invertible residues; otherwise the point is **undefined** and never refuted. Limits: modulus 2…10⁶, domain ≤ 100,000 points, plus the parser's size and exponent limits. Results are exhaustive (confirmed or refuted with a witness) or inconclusive. `Domain` supports ranges, residues with exclusions, and units ℤ*_m. |
| `app/tools/checks.py` | Registers `modular_congruence` and `modular_permutation` in the existing `REGISTRY`, so they run in the existing sandbox. Invalid payloads give `inconclusive`, never `confirmed`. |
| `app/verification/modular_claims.py` (new, 591 lines) | Reads the finite modular claims **written in a lesson's steps** (the same approach as the existing residue-table check, `tables.py`). See below. |
| `app/agents/orchestrator.py` | Adds `modular_claims.defects` to the attempt's deterministic defects (beside `repeated_steps` and `table_defects`). Records the analysis in diagnostic evidence (`modular_claims`). |
| `app/verification/acceptance.py` | Adds the new defect opening to `DEFECT_MARKERS`, so stored rows are recognised. |
| `app/agents/critic.py` | `critic_user` appends the tool notes, but only when there are any; otherwise the prompt is byte-identical to before. `CRITIC_SYSTEM` gains two sentences: a pivotal lemma asserted without proof is a gap (with the permutation example), and how to read tool notes. **No rule about Fermat or Wilson was added or removed.** |
| `tests/test_modular_claims.py` (new) and `tests/fixtures/modular_claims_2026_11_29/captured_lessons.json` (new) | §7 |

What `modular_claims.py` reads:
- **Explicit claims block acceptance.** These are congruences whose sentence states the domain ("với mọi $x ∈ D$", "Với $x \not\equiv c \pmod m$, …", "$x$ không chia hết cho $m$", "Với $n ≡ c \pmod k$, …"), numeric congruences, and permutation claims ("ánh xạ $x \mapsto f$ là song ánh/hoán vị trên $D$", or "$f: D → D$ … $f(x) ≡ …$"). A refuted explicit claim becomes a **defect**: `Kiểm tra đủ theo modulo cho thấy khẳng định sai (bước k): … — với x = 2: vế trái ≡ 20, vế phải ≡ 53 (mod 107) (sai ở 104/105 giá trị) …`.
- **Implicit claims only inform the examiner.** These are congruences asserted without a stated quantifier. They are checked over the intersection of every restriction the part has already stated for the variable, the reading most favourable to the solution. A refutation becomes a **conditional note** for the examiner ("Nếu hiểu là với mọi giá trị trong … thì khẳng định này SAI — …"), **never a defect**.
- **Unargued permutations get a note.** A permutation claim with no argument in its part (no f(a) ≡ f(b) congruence between two letters, no table) gets a **justification note**: the fact is TRUE, no argument was found, here is the reason given; decide whether it is a gap. The module never declares an explanation complete.
- **Some statements are skipped and counted, never guessed.** These are:
  - hypotheses, goals and definitions (Giả sử, Nếu, khi, Ta chứng minh, Gọi, Đặt, Xét…);
  - equations or conditions under discussion (phương trình, nghiệm, để, chỉ khi, sao cho, cần…);
  - retracted guesses ("?", "sai");
  - several variables, or uppercase or named constants (T, "Gọi $p = 107$");
  - sums, products and factorials;
  - a modulus not written in the claim, or an unreadable or oversized domain.
- **Named functions are expanded.** A function defined in the part ("Xét $P(x) = 1 + x + … + x^6$") is substituted wherever it is used.
- **Statuses are never raised.** A confirmed claim does not change any verification status.

Not changed: models, sampling, token limits, retries, solver prompts and schema, the formalizer, the editor, hints, the curriculum policy, acceptance rules, and the medium-effort defaults. The effort override stays experimental and off.

## 6. Captured-case before/after results (offline)

| Case | Before | After |
|---|---|---|
| Withheld lesson, replayed with an examiner that **misses** the error (`CORRECT` reply) | **accepted** (shown by disabling the new defect in the same test): a false derivation shown as a lesson | **withheld**, `blocking_findings`, `both`. The finding is the step-10 refutation (x = 2: 20 vs 53; 104/105). Status stays UNVERIFIED, no hints, and the solution digest matches the reviewed digest. The examiner is also sent notes for steps 6, 9 and 10. |
| Same lesson as stored live | withheld for examiner gaps, one of them unjustified, and the false steps unnoticed | withheld; the deterministic defect now names the real error, whatever the examiner says |
| Accepted lesson, replayed with its stored examiner verdict ("correct") | accepted | **accepted (unchanged)**. Step 3's permutation is checked TRUE (106 residues) and the examiner is sent a justification note. **Whether the examiner now reports the gap is awaiting live validation.** A replayed or scripted reply cannot show what a changed prompt does. |
| Control: an earlier lesson that argues injectivity (from x⁷ ≡ y⁷) | — | permutation true and counted as argued, no note, no defect. Its flawed order argument remains the examiner's job. |
| Control: an earlier lesson whose final answer (100) contradicts its steps (7) | — | no defect and nothing falsely refuted. This error is outside this check's scope. |
| **All 58 distinct saved solutions** (`var/**/evidence.jsonl`, test fixtures, `benchmarks/results`) | — | 122 claims checked. **Explicit refutations: 2**, both run 4's step 10 in two versions, both genuine. **Implicit refutations: 6**, all from the genuine x⁷ ≡ x⁻¹ family. A first scan flagged 4 more (equations under discussion: "phương trình $x^7 ≡ 1$ có bao nhiêu nghiệm", "Để $P(x) ≡ 0$, ta cần…"). Those are now skipped, and each is a regression test. **No valid lesson gained a defect.** |

## 7. Tests executed and actual outcomes

All in the isolated copy, via `./isolated.sh`, with the live-network guard active.

| Run | Result |
|---|---|
| Baseline full suite, before any edit | **581 passed**, 1 deselected (162.2 s), the same as the original checkout |
| `tests/test_modular_claims.py` | **64 passed** |
| Related suites (`test_solving`, `test_acceptance`, `test_acceptance_replay`, `test_tables`, `test_tools`, `test_diagnostics_evidence`) | all passed (189, then 161 after the last change) |
| Full suite after the changes | **645 passed**, 1 deselected (162.6 s): 581 plus 64 new; 0 `LiveNetworkBlocked` |
| `ruff check app tests scripts migrations` / `mypy app` | clean / clean (86 files) |

What the new tests cover:
- **The captured false claim:** refuted with an independently recomputed counterexample (2⁷ ≡ 21, 2⁻¹ ≡ 54).
- **Correct analogues kept:** x¹⁰⁵ ≡ x⁻¹, x¹⁰⁶ ≡ 1, and the quotient identity.
- **The permutation fact:** checked on its exact domain. Ten (modulus, exponent) pairs are compared with an independent count, including failing cases (7, 3), (11, 5), (13, 4), (15, 2) and the composite modulus 15. Wrong-domain and undefined maps are refuted.
- **Poles and invertibility:** points where a side is undefined are never refuted, and composite moduli count only units as defined.
- **Explicit claims on other moduli and exponents:** case conditions (mod 3 within mod 9), numeric claims, and permutation claims. Hypotheses, goals, retractions, symbolic moduli, products, several variables and named constants are skipped. Unreadable or oversized domains are never treated as stated.
- **Limits and unsupported input:** the modulus bounds, the domain cap, the exponent cap, functions, non-integer exponents, unknown symbols, and code-like input. In the sandbox, `exec('1')` gives `inconclusive`.
- **The examiner's input:** the notes are present when there is something to report and absent otherwise. The rubric line is present, and the rubric contains no Fermat or Wilson rule.
- **The pipeline:** before/after on the withheld lesson; the accepted lesson stays available and is not "verified"; a copy edit that deletes the false scratch step still leaves the attempt withheld, decided on the edited text's digest; via the API, a refuted lesson is withheld, gets no hints, shows no parts, refuses tutoring (409), and its marker matches the defect text.

## 8. Remaining gaps, and what needs live validation

1. **Live validation needed: does the examiner act on the new notes?** Specifically, whether it reports step 3 of the accepted lesson as a gap, and whether the implicit-claim notes improve its error detection without new false findings.
2. **Implicit claims never block.** When the quantifier is not written, refutations only inform the examiner. By design: blocking would risk false withholding.
3. **The reader is deliberately narrow.** It reads only numeric moduli written in the claim.
   - Not read: symbolic moduli (`\pmod p`), sums and products, factorials, image-set claims ("khi x chạy qua D thì x⁷ chạy qua …"), negated congruences, and claims in several variables.
   - Because condition and hypothesis words are skipped, some real claims are missed (false negatives).
4. **Carried defects keep pre-edit step numbers.** If a copy edit renumbers steps, a carried defect cites the old number. This already applies to the residue-table defects.
5. **Out of scope.** The other captured errors (a wrong group-order argument; a final answer contradicting the steps) are not modular-claim errors.
6. **Policy questions for you, left unchanged:**
   - The examiner blocked run 4 partly for citing Fermat without proof, which the official key also does.
   - The curriculum check flags Fermat as `discouraged` in one lesson but not in another.
   - Any relaxation here would loosen acceptance, so it was not made.
7. **The accepted lesson still uses group language beyond Grade 9.** Nothing deterministic flags that.

## 9. Zero provider calls and no production-data changes

- **No provider calls:**
  - No live run, probe or evaluation was made.
  - The isolated environment has no key and a dead provider URL.
  - The full suites report 0 blocked live connections.
  - The app ledger has **0 rows created after 15:20:20Z**, and its md5 fingerprint is unchanged.
- **No other network use:** the virtual environment was built offline from uv's cache (`UV_OFFLINE=1`), and the Postgres image was already local.
- **No production or app data changed:**
  - the app's database, ledger, reservations, stored solutions, storage, `.env` and catalogues are byte-identical or fingerprint-identical (§3);
  - the interrupted job was left as it is;
  - nothing was written into the app checkout.

## 10. Reproducible instructions for future isolated development

```bash
# 1. Clone the app checkout's current state (reads the original only; nothing is written there)
ORIG=/Users/qnrj/Code/math-teacher; ISO=/Users/qnrj/Code/math-teacher-isolated
git -C $ORIG diff HEAD > /tmp/working.diff; git -C $ORIG ls-files --others --exclude-standard > /tmp/untracked.txt
git clone -q --no-local "$ORIG" "$ISO" && git -C "$ISO" checkout -q "$(git -C $ORIG rev-parse HEAD)" -B iso/work
git -C "$ISO" apply /tmp/working.diff && git -C "$ISO" remote remove origin
(cd $ORIG && while IFS= read -r f; do mkdir -p "$ISO/$(dirname "$f")"; cp -p "$f" "$ISO/$f"; done < /tmp/untracked.txt)
cp -p $ORIG/services/api/config/models.json $ISO/services/api/config/   # no secrets; NEVER copy .env

# 2. A separate database server (tmpfs: nothing persists)
docker run -d --name math-teacher-isolated-pg -e POSTGRES_USER=isodev -e POSTGRES_PASSWORD=isodev \
  -e POSTGRES_DB=isodev -p 127.0.0.1:54339:5432 --tmpfs /var/lib/postgresql/data postgres:17-alpine

# 3. The isolated .env (no credentials; the app's non-secret values, except database, provider URL and admin token)
cat > $ISO/services/api/.env <<'ENV'
ENVIRONMENT=development
LOG_LEVEL=INFO
DATABASE_URL=postgresql+asyncpg://isodev:isodev@127.0.0.1:54339/isodev
SOCLAAS_BASE_URL=http://127.0.0.1:9/v1
SOCLAAS_TIMEOUT_SECONDS=120
SOCLAAS_MAX_RETRIES=1
MODEL_CATALOG_PATH=config/models.json
FX_USD_TO_SGD=1.35
OCR_PROVIDER=soclaas
DAILY_BUDGET_SGD=10.00
RESTRICTED_BUDGET_SGD=9.00
WARNING_BUDGET_SGD=7.00
PER_USER_DAILY_BUDGET_SGD=1.50
ADMIN_EMAILS=[]
ADMIN_DEV_TOKEN=isolated-dev-token
STORAGE_BACKEND=local
STORAGE_LOCAL_DIR=var/storage
S3_BUCKET=math-tutor
S3_REGION=auto
RUN_EMBEDDED_WORKER=true
WORKER_CONCURRENCY=2
ENV
chmod 600 $ISO/services/api/.env   # gitignored; never add a SOCLAAS_API_KEY line
# …and copy the guard script: cp /Users/qnrj/Code/math-teacher-isolated/isolated.sh $ISO/ (it hard-codes the app path)

# 4. Its own virtual environment, offline
(cd $ISO/services/api && UV_OFFLINE=1 UV_PROJECT_ENVIRONMENT=$PWD/.venv uv sync --frozen)

# 5. Work only through the guard (refuses unsafe configuration, exit code 3)
cd $ISO && ./isolated.sh check && ./isolated.sh pytest -q
# Before/after any edit, confirm the app's server was not reloaded:
ps -o pid,lstart -p "$(pgrep -f 'multiprocessing.spawn.*spawn_main' | head -1)"
# Clean up when done:  docker rm -f math-teacher-isolated-pg
```

To bring the reviewed changes into the real checkout later, apply `iso-records/focused.diff` and copy the new files. Do that only when the running app is idle, because `uvicorn --reload` will restart on the first `.py` write.

## 11. The single best next task

**A guarded live validation of the examiner change on dev items, judged on findings rather than withholding.**
- Re-run the examiner only, not the solver, on saved dev lessons with known ground truth: the two captured lessons, the injectivity control, and a few clean lessons. Use the new prompt.
- Record whether it reports the accepted lesson's missing bijection proof as a gap.
- Record whether it uses the counterexample notes, and whether any new false findings appear on valid lessons.

This needs your authorisation and a small allowance; it is the only part of this work that offline tests cannot establish.
