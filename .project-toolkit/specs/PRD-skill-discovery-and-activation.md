# PRD: Skill discovery and activation under host listing budgets

| Field | Value |
|---|---|
| Status | Draft |
| Created | 2026-11-29 |
| Tracking issue | Related: #1944, #7779, #7801, #7871, #7887, #7912, #7914 |
| Availability | `SPEC-skill-catalog-listing-caps.md` |
| Outcome program | [#7914](https://github.com/rjmurillo/ai-agents/issues/7914) |
| Children | `PRD-natural-language-composition-and-voice.md`, `PRD-skill-activation-measurement.md` |
| Evidence | `.project-toolkit/analysis/skill-discovery-activation-discovery-2026-11-29.md` |

## 1. Executive summary

A person states a need in plain words, typed or dictated, without knowing skill names. The right skill or skills activate. Each host stays within its listing budget. This PRD owns the interface requirements and routing coverage that complement the catalog spec and the outcome program (#7914). It does not define a second task-outcome gate or a second catalog cut list.

## 2. Problem statement

The owner rejected a hidden-skill design on 2026-11-28 because it needed explicit names, prevented several independent activations, and failed for dictated text. Fitting a listing budget alone does not establish that the model uses skills during work.

The routing eval of record (`evals/reports/skill-description-routing-2026-11-26.md`) measured correct rates of 0.947 and 0.962 after shortening on Sonnet and Opus with all descriptions shown. In contrast, the SWE-bench evidence for #7914 shows zero Skill calls in 330 toolkit runs served only by `claude-sonnet-5-5` at `2bec8b73e2` (2026-11-28). Of those runs, 192 had every description visible and still made zero Skill calls (2026-11-28, `2bec8b73e2` and candidate arms). These are different instruments. Stub routing is not evidence of activation during real work. The earlier counts of 1 and 2 activations per 45 tasks included turns served by a different model and do not establish Sonnet activation.

## 3. Target users and jobs

| Role | Job | Evidence |
|---|---|---|
| Owner-operator | Dictate or type a task and get all applicable skills without a name | Owner statements below |
| Plugin consumer | Use skills on the first request beside other installed skills | ASSUMPTION |
| Unattended session | Act on task text without a human to correct a missed route | ASSUMPTION |
| Skill author | Know the budget and get a gate verdict before a change ships | Catalog spec and #7912 |

Only one user supplied direct requirements. No market size or additional interviews are claimed.

## 4. Strategic context and ownership

| Concern | Owning record |
|---|---|
| Listing fit, cuts, budget ratchets, shorter descriptions | `SPEC-skill-catalog-listing-caps.md`, #7887, #7912 |
| Plain-task activation, passive context cost, paired outcome evaluation | #7914 |
| Voice, no skill names, several independent skills per request | This PRD and composition PRD |
| Routing eval at real caps, shared listings and composition | Measurement PRD |

The coordinator owns fold sequencing. The description-budget workstream owns budget code and description cuts. The SWE-bench workstream owns the program evidence and evaluation design. This work changes documents only. The owner's net-improvement bar for the toolkit is recorded in #7914: higher pass rate at comparable cost, or equal pass rate at materially lower cost. Parity at twice the cost fails.

## 5. Solution overview

### Durable interface requirements

| ID | Requirement | Source |
|---|---|---|
| R-A | Natural language is the interface. No mandatory slash or exact name | Owner, 2026-11-28 |
| R-B | Voice dictation counts, including text without punctuation or exact spelling | Owner, 2026-11-28: "also doesn't work if I'm voice dictating into the prompt window" |
| R-C | One request can activate several independent skills | Owner, 2026-11-28: "but I can't invoke multiple skills this way" |
| R-D | A user need not learn internal skill names | Owner rejection, 2026-11-28 |
| R-E | Each host stays within its listing budget | Owner, 2026-11-28 |
| R-F | Evals gate description edits and cuts | Owner, 2026-11-28 |
| R-G | Efficiency matters without a loss of effectiveness | Owner, 2026-11-25; outcome decision in #7914 |
| R-H | Engineering skills activate on their own; use the gstack pattern and fold suitable skills | Owner, 2026-11-29 |
| R-I | Only the owner decides the Copilot ship set and any host budget raise | Owner, 2026-11-28 |

The concrete rejection and quotes are in the composition PRD. All skills can also be user-invoked (owner, 2026-11-29). Model-initiated and explicit invocation are separate paths.

### Direction of record (2026-11-29)

The owner said "they should fire on their own" about engineering skills and endorsed "gstack's pattern and load-time injection for claude". Claude Code and Codex take priority, then Copilot. REPORTED by the coordinator, not independently checked against the owner's exact list: approval for the first 18 reconciled folds, preserving `chestertons-fence` and `software-engineering-library`. The coordinator owns that list and its ADR change. The first fold merged in #7913; serving-model attribution for the routing eval merged in #7916 (2026-11-29). The remaining candidates are not approved here. The 200-character cap for new or changed descriptions is on main in #7912. Exact description text and mechanism choices still need evidence. Load-time injection here means a command embedded in a skill, after selection. It does not approve a host hook, and does not by itself solve activation.

### Budget arithmetic

Source: independent recount of shipped trees at `b79eebd5f4` (2026-11-29), after #7912. Copilot uses modeled project-entry overhead of 93 characters. Claude Code's measured plugin entry overhead is 21 characters plus name and description. Its recorded 30,000-character cap reserves 6,137 for built-ins and header and 3,000 for margin, leaving 20,863 for this plugin. See `scripts/skill_description_budget.json`. The full description totals at `df26bfb752` and `b79eebd5f4` match (2026-11-29); the model for Claude plugin overhead changed. The Claude listing budget is report-only until the tree fits and enforcement is enabled.

| Host | Skills and full modeled cost (2026-11-29, `b79eebd5f4`) | At current count with every description clipped at 200 chars | Mean description to fit |
|---|---|---|---|
| Claude Code (30,000-character host cap) | 104, 35,334 chars | 24,400 chars | 165.3 chars within 20,863 |
| Copilot CLI | 103, 42,419 chars | 31,581 chars | 38.3 chars within 15,000 |

Clipping is arithmetic, not a valid candidate. An existing shorter description retains its length. Copilot's 15,000 cap is inferred; another upstream source states 30,000. Both hosts share listing room with other sources. Codex needs its own measured design point. Do not treat Claude's 30,000 as a universal cap: the previously observed formula would yield 8,000 for a 200,000-token window, if no override applies.

| Scenario | Claude Code plugin cost model | Copilot project cost model |
|---|---|---|
| 70 entries at 200 chars, mean name 14.3 | About 16,471 | About 21,511 |
| 70 entries at 130 chars, mean name 14.3 | About 11,571 | About 16,611 |
| 13 lifecycle entries at 1,024 chars, mean name 15 | 13,780, hypothetical (violates 200 cap) | 14,716, hypothetical (violates 200 cap) |
| 42 entries at name plus description of 260 chars each | 11,802, hypothetical | 14,826, hypothetical |

These scenarios do not specify which skills to remove. All fit claims are for this plugin's share only, not the user's whole catalog. At 8,000 even the 70-entry compact scenario does not fit. Forty-two entries at 260 characters may violate the per-description cap, depending on name length. The mechanism tests in the composition PRD apply to any fold, including a move to a pack.

## 6. Success metrics

Primary: share of typed, dictated, and multi-skill requests for which the expected skill set activates at each host's real cap. Baselines for dictated and multi-skill sets: NOT RUN. Absolute thresholds remain owner inputs. The measurement PRD defines proposed routing delta gates; they do not measure delivered work.

The program ladder has four distinct evidence requirements: listing coverage (catalog spec), routing and real-task activation (this PRD and #7914 respectively), effectiveness and efficiency (#7914). Report all separately. A pass on routing does not establish net improvement.

## 7. Epics and requirements

| Epic | Scope | Requirement owner |
|---|---|---|
| E1 | Shared-budget probe | Measurement PRD, M-01 to M-04 |
| E2 | Host budget record and enforcement | Catalog spec, #7912; M-05 describes the remaining evidence gap |
| E3 | Routing at real caps with composition, voice and no-match queries | Measurement PRD, M-06 to M-10, M-16 |
| E4 | Visibility diagnostic | Measurement PRD, M-14 to M-15 |
| E5 | Compact entries and folded capabilities | Catalog workstream; composition tests C-01 to C-13 |
| E6 | Activation mechanism | #7914; composition tests C-01 to C-13 |
| E7 | Catalog reduction | Catalog workstream, SPEC REQ-3, REQ-8, REQ-9 |
| E8 | Optional packs or host gaps | Owner decision if the ship set changes; composition tests |

E1 and E2 supply the conditions for E3's shared-listing arm. E3's multi-skill scorer needs full call traces. Existing description work uses the gates already in force. Mechanisms and folds cannot claim composition or voice success without the corresponding evidence. The #7914 program supplies the task-level gate and its entry conditions. No separate task evaluation is scheduled here.

- U-01. A mechanism review records all three composition tests, including any moved capability. A missing capability or required manual invocation fails; an unknown box is not a pass.
- U-02. A description edit or cut passes the applicable registered gates. The measurement PRD specifies routing scopes; #7914 owns the program outcome gate. No gate changes after a score is read.
- U-03. Each activation claim names the host, served model, listing cap, shared listing condition and query kind.
- U-04. A change to the Copilot ship set or a host budget stops for the owner.
- U-05. A removal meets SPEC REQ-8 and REQ-9 and the SPEC's security review conditions.

## 8. Out of scope

A second cut list, a second SWE-bench evaluation, implementation of any mechanism, changes to an ADR, and a budget raise. Those belong to the owning workstreams or the owner.

## 9. Dependencies and risks

- #7912 records the Claude Code budget. Confirm enforcement after the description cuts land. It does not establish fit for a shared catalog.
- The routing harness currently records the first Skill call. A composition score needs all calls and the expected set, fixed before scoring.
- Real dictation and co-occurrence samples are missing. A synthetic set tests text noise only.
- A short description may preserve routing while real tasks still make no Skill call. The paired program evaluates that gap.
- Hooks that add context are not equivalent to hooks that the owner approves. ADR-130 requires plugin context to arrive through skills. Any proposal that conflicts needs an owner decision and architecture review.

## 10. Open questions and owner decisions

- D1: the overall direction is recorded above. The exact folds beyond the first approved set and activation channels remain under the coordinator's decision process.
- D2: Copilot ship set. All skills preserves feature coverage but exceeds the modeled cap; a subset saves room but changes the shipped product. Decide only with measured shared room and routing evidence.
- D3: host budgets. No raise is proposed here. Record each host's measured default and assumptions before considering a change.
- Which real dictated phrases and skill combinations should the query sets contain? Which numeric targets govern the proposed routing gates? The owner sets them before any scored candidate run.

## Self-assessment

Strongest evidence: dated owner requirements, the listing measurement model, and the separated routing and real-task evidence. Weakest evidence: voice and multi-skill routing have no baseline. Next step for this scope: register and run the baseline query sets, not a second outcome program.
