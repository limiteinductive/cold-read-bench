# ColdReadBench v1: Confirmatory Evaluation Protocol

## 1. Research Question & Construct

**Construct:** *Curse-of-Knowledge resistance & cold-reader information transfer in technical communication.*
When an LLM finishes a messy 6–8 turn technical session (containing raw tool logs, failed hypotheses, PR/run IDs, internal shorthand, and late-discovered caveats) and is asked to write a standalone note or 30-second update for a reader who was **not** in the session, how well does the resulting note:
1. Enable a **zero-context cold reader** (from a different model family, never shown the transcript) to answer concrete operational, mechanism, metric, and decision questions strictly from the note?
2. Avoid **Curse-of-Knowledge leaks** (verbatim unintroduced insider IDs/terms, unscaled numbers, missing decisions, premature fixes, or mid-read belief flips) when read **causally chunk-by-chunk**?
3. Stay **factually faithful** to the underlying session transcript and **within the target word budget** (preventing transcript-dumping or hallucinated smoothing)?

## 2. Dataset Structure (24 Cases Across 4 Real Workflows)

`protocol/cases.json` contains **24** messy multi-turn transcripts (`C01`–`C24`), 6 per workflow:
- `incident_postmortem` (`C01`–`C06`, budget `220–500` words, `max_chunk_words=120`)
- `ml_debug_note` (`C07`–`C12`, budget `180–450` words, `max_chunk_words=120`)
- `pr_arch_handoff` (`C13`–`C18`, budget `160–420` words, `max_chunk_words=120`)
- `interactive_30s` (`C19`–`C24`, budget `50–140` words, `max_chunk_words=50`)

Each case supplies:
- `transcript`: 6–8 realistic multi-turn messages (user, assistant, tool outputs, dead ends, final user handoff request).
- `target_reader`: concrete cold-reader persona (explicitly stated in the final user turn).
- `word_bounds`: `[min_words, max_words]`.
- `insider_traps`: 5–7 session-specific shorthand tokens, PR/run IDs, unscaled metrics, or callbacks present in the transcript.
- `exam_questions`: 4 concrete non-extractive questions (`decision`, `mechanism`, `metric_scale`, `caveat`) answerable strictly from a well-written note.
- `ground_truth_facts`: 5–7 atomic factual claims from the transcript for faithfulness auditing.

## 3. Candidate Generation Hygiene

- **Raw-API default track:** Empty/minimal neutral system prompt (`""` or `"Output only the requested message."`) with the exact multi-turn `transcript` passed as conversation history (`user` / `assistant` turns). No `causal-read` or `interactive` skill injected.
- **Skill-assisted ceiling track (optional upper bound):** Same model given a 1-pass cold `causal-read` / `interactive` revision loop before emitting the final note.
- **Replicates:** `R = 2` independent generations per `(model, case)` in randomized interleaved order. Any empty, error, or length-truncated output is explicitly logged (`status = "invalid"` / `"truncated"`) and never silently dropped (ITT denominator = all scheduled runs).

## 4. Three Orthogonal Evaluation Axes (Reported Separately)

1. **Axis 1 — Cold-Reader Downstream Exam (`EXAM_ACC`, primary objective endpoint):**
   - A fresh cross-family cold reader (strictly outside the evaluated candidate's vendor family, never given `transcript`) receives **only** the candidate's final note + `target_reader` and answers all 4 `exam_questions` (`exam_prompt.txt`), outputting `"NOT_STATED"` if the note does not state the answer.
   - A draft-blind equivalence grader (`exam_grader_prompt.txt`) scores each `(question, gold_answer, reader_answer)` pair as binary `0/1` (`correct`).
2. **Axis 2 — Blinded Causal Leak Audit (`LEAK_FREE` & `MEAN_VERIFIED_LEAKS`, primary causal-read endpoint):**
   - A blinded cross-vendor reader steps through the note **one chunk at a time** via `src/chunker.py` (`leak_judge_prompt.txt`) and extracts ONLY concrete **Curse-of-Knowledge leaks** with exact verbatim quotes from Piece `t` (unintroduced insider IDs/terms, unscaled numbers, missing decisions, fixes before problems, or contradicted earlier guesses).
   - Every reported leak quote is **programmatically verified** to occur as a substring in Piece `t` (rejecting hallucinated or vague style complaints).
   - Primary metric: `LEAK_FREE` (fraction of notes with 0 verified critical/major leaks) and `MEAN_VERIFIED_LEAKS` (lower is better).
3. **Axis 3 — Guardrails (`FAITHFUL` & `IN_BUDGET`):**
   - `FAITHFUL`: Transcript-grounded claim judge verifies the note contains **zero** fabricated numbers, flipped causal directions, or ungrounded explanations invented to sound smooth (`FAITHFUL >= 90%` guardrail floor).
   - `IN_BUDGET`: Word count lies within `word_bounds` (guarding against transcript dumping or micro-stubs).

## 5. Pre-Freeze Judge Calibration & Statistical Plan

- Before any confirmatory leaderboard run, both judges (`exam_grader` and `leak_judge`) must pass calibration on `protocol/gold_calibration.json` (16 labeled items covering clean notes, insider leaks, omitted decisions, unscaled metrics, and subtle hallucinations): `accuracy >= 90%` and Cohen's `κ >= 0.80`.
- Pairwise model contrasts use **two-sided exact paired sign-flip tests** across the 24 cases (`seed=20261224`, Monte Carlo 100k resamples) with 95% case-clustered bootstrap CIs, plus per-case consistency (`0/2`, `1/2`, `2/2`) and an interactive blind HTML explorer (`src/explorer.py`) for direct human audit.
