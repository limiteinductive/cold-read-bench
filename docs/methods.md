# How ColdReadBench v1 was scored

Imagine receiving an update about a billing delay. Can you follow it without asking for background? Would you come away believing anything the original conversation does not support? We evaluated those questions separately.

The [worked example](../results/README.md) follows one update from its source to its scores. This page explains the December 2026 pilot and the limits of those scores.

## Cases and scope

Each of four workflows contributes six English sessions. Seven messages supply a technical problem, evidence and discussion, then a handoff request. All configurations see the same cases. Repeating each twice produces 48 scheduled notes per configuration. When estimating uncertainty, we keep both attempts from a session together.

Treat these as constructed exercises. The archive does not establish a sampling frame, exact authorship, source incidents or independent expert verification of each transcript, reference fact and exam key. Earlier [draft shards](../data/shards/) differ from the final inputs. For example, in the released C01 transcript the team describes how to resend invoice messages. A reference fact says the team is already resending them. A judge can be sensitive to that discrepancy. Other reference errors may remain. No prospective holdout or decontamination test was performed.

## What counts as a pass?

1. **Clarity.** The AI panel sees the update and the intended reader’s background. It checks whether a first-time reader could follow the explanation.
2. **Faithfulness.** GPT-6.2 Sol sees the source session and a list of reference facts. One unsupported claim fails the entire update.
3. **Length.** A local [word counter](../src/chunker.py) accepts 75 to 165 words, inclusive. It splits long strings without spaces into pieces of at most 16 characters.

The figure shows the first two checks independently. A **strict pass** requires all three on one attempt. A separate exam tests what another model can answer after reading the update. The exam grade does not enter strict pass.

Four of the 480 scheduled attempts were unusable. They score zero on every measure. When discussing judgments on actual updates, we use the other 476.

## Judge checks

### How closely did the clarity panel agree with people?

[The prompt](../protocol/cold_read_judge_prompt.txt) supplies a target reader, rubric, examples and note. Claude Fable 5.2 and Kimi K3.1 agreed on 371 of 476 valid runs. GPT-6.3 Astra broke the remaining 105 ties, voting fail 98 times. Astra is also a candidate. Fable shares a provider family with Claude candidates. No independent reader study tested the resulting scores.

One reviewer labeled 32 updates for clarity. These [annotated notes](../results/open_coding/notes.json) are a separate pilot with four configurations and eight sessions. The [key](../results/open_coding/blind_key.json) links [labels and critiques](../results/open_coding/human_labels.jsonl) to those notes. Do not join them to baseline text by filename.

Seven notes were reserved for designing judge instructions, 13 for refining them and 12 for testing them. These splits refer to judge development. No candidate was trained as part of this evaluation. All seven sessions behind the 12 test notes also appear in training or development. Rubric examples overlap benchmark scenarios. There is no second annotator record or evidence that judge selection was independent of test results.

The offline check joins Fable's saved validation votes with Kimi and Astra votes by blind ID. The majority agreed on 11/13 development notes and 9/12 test notes. It rejected 6/8 human failures and accepted 3/4 human passes on test. Always failing would agree on 8/12. We include all 12 test items. An earlier report used 11 and gave 81.8%. Training items do not contribute to these rates.

### How sensitive is faithfulness to the scoring procedure?

[Sol's prompt](../protocol/faithfulness_judge_prompt.txt) includes a reference list, full transcript and candidate note. Unsupported claims, contradictions and reversed explanations fail. Omissions alone are allowed. Quote checks verify that text appears in the note. They cannot establish whether the criticism is warranted. The archive contains parsed judgments. Historical length limits cut off some explanations mid-sentence.

The historical parser could accept a malformed reply as a pass. Without raw replies we cannot count how often that happened.

An [earlier cache extract](../results/v1_baseline/earlier_votes.json) contains 333 matching run IDs. We have no earlier record for the other 143 usable updates. Of the 333 matches, 17 have no valid earlier faithfulness decision. That leaves 316 pairs. Of the 316, 72 passed both checks, 85 failed both and 159 passed only the earlier procedure. Four had a problem with a different check in the earlier pass, but their faithfulness decisions were usable.

The earlier scorer could reuse saved decisions. For new judgments it specified DeepSeek V4.1 Flash. We cannot tell which judge supplied every earlier decision. Identical run IDs and matching word counts support comparison but cannot prove identical prompts, inputs or service versions. This discrepancy cannot determine which judge was right.

We ran two follow-up checks with the Sol prompt. These tests are diagnostic and were designed after viewing results.

- **Can Sol distinguish a factual change from a paraphrase?** We wrote one note per workflow. For each note we made three versions, each with one deliberate error. Sol [accepted all four and caught all 12 errors](../results/faith_probe.json). It [accepted 12 paraphrases](../results/faith_paraphrases.json). The controls share text and cover only four sessions.
- **Does the same flag recur, and does correcting it change the decision?** [Sixteen paired retests](../results/faith_repair.json) compare original notes with one edited passage. Fourteen failed again and passed after editing. One passed both times. One failed both times on different details. The edits were informed by the judge's explanations. This design cannot estimate false alarms or missed errors on a representative sample.

For the retest we wanted different sessions. An initial draw repeated cases, so we sampled four distinct sessions per workflow using seed 42. We selected one note with a single flagged passage from each session. The sampling pool excluded INTELLECT-4 and Qwen self-check, which were absent from the original eight-setting chart.

### What does the exam measure?

Claude Fable 5.2 sees the update, a description of the intended reader and four questions. It has no access to the transcript. The questions ask what caused the problem, what the team decided, how large the effect was and what caveat remains. We ask Fable to abstain when information is missing. Sol compares each response with a reference answer. Missing answers score zero. Some keys demand details the writing request did not explicitly ask for. For the question about what the team decided, the grader accepted only 54 of 476 answers. The exam reflects coverage and automated grading as well as clarity.

## Statistics

Average the two replicates within each session, then average the 24 session means. For example, one strict pass in two attempts gives that session 50% toward `strict_pass`. It contributes zero to `strict_pass2`, which counts sessions where both attempts passed.

The [analyzer](../src/analyze_panel.py) bootstraps whole sessions with replacement 10,000 times using seed 20261224. Intervals use the sorted draws at zero-based positions 250 and 9750. They describe variation across these tasks under resampling, conditional on observed outputs and votes.

Each paired contrast uses the first configuration minus the second on shared sessions. The released analyzer counts all sign assignments to the paired differences, including ties, with a two-sided absolute-sum statistic. This replaces the earlier 50,000-draw simulation. Exactness is conditional on sign exchangeability under the null. We tested 45 configuration pairs on four metrics each (clarity, faithfulness, strict pass and exam score). These 180 comparisons are exploratory, with no adjustment for multiple testing. No winner or causal explanation follows from these contrasts.

## Generation

The following groups describe saved metadata and runner defaults. The archive lacks invocation logs for establishing exact decoding arguments, immutable model revisions, reasoning settings, random seeds per call or matched inference budgets. Model names identify the recorded configurations. Service availability may change.

- Claude Sonnet 5.6, Claude Opus 5.6 and GPT-6.3 Astra have Bedrock provider IDs. The [runner](../src/run_bedrock_candidate.py) requests up to 8,192 tokens and leaves temperature to the provider.
- Gemini 4 Carbon has a Vertex provider ID. The [runner](../src/run_vertex_candidate.py) requests 8,192 tokens at temperature 0.6.
- Claude Opus 5.5, DeepSeek V4.1 Flash, Gemini 4 Neon, INTELLECT-4 and Qwen4-35B-A3B have OpenAI-compatible trace fields. The [runner](../src/runner.py) defaults to 4,096 tokens at 0.6 and retries empty completions. Exact routes and overrides are unverified.
- Qwen4 + self-check starts from each corresponding Qwen draft. [The historical script](../src/panel_eval.py) asks Qwen to critique it, keeps passing drafts and otherwise requests a revision at 0.6 with an 8,192-token limit. Of 48 drafts, 39 were reused unchanged and nine changed. This adds inference and shares drafts with the raw configuration.

The generation schedule across providers and token usage were incompletely logged. Each scheduled run stays in the denominator. Two Opus 5.6 C09 responses were content-filtered, INTELLECT-4 C08 r1 returned no visible text at its limit and Carbon C07 r1 was truncated. These four count as zero on all axes. Reported rates include service behavior. The other 476 records have valid scores for clarity, faithfulness and the exam.

The historical scorer could reuse earlier Fable votes. The [earlier records](../results/v1_baseline/earlier_votes.json) include SHA-256 hashes for comparison with the final Fable votes. We found 320 matches. A match alone cannot prove reuse.

## What changed from the proposal

This retrospective record describes the December 2026 pilot. Use [cases.json](../protocol/cases.json) and the [saved scores](../results/v1_baseline/bedrock_panel_scores/) to audit the run. The [original proposal](../protocol/protocol.md) and [hash list](../protocol/frozen.sha256) are preserved for comparison. The source repository first recorded them alongside the results. A checksum establishes file identity, never when a decision was made.

The proposal used different word budgets for each workflow. All final sessions use the same budget. The reported clarity judge sees the whole note in one pass. An earlier plan asked judges to read one piece at a time to spot unexplained insider references. That check is absent from the reported scores.

The proposal prioritized the exam and the check for insider references. It asked for a reader from a different model family, set accuracy targets for the judges and specified a 90% faithfulness floor. The pilot instead emphasizes whole-note clarity and faithfulness. It uses Claude Fable 5.2 as exam reader even for Claude outputs. No configuration reached the faithfulness floor. The archive does not demonstrate that the proposed calibration gates were met. The two headline measures, strict pass and all comparisons are exploratory.

## New runs

Offline replay is the default. The following optional commands send the cases to paid external services. They require a Prime inference credential, AWS credentials and access to the judge models in [the scorer](../src/bedrock_panel_eval.py). Set `MODEL` to an accessible provider ID. Use a fresh output directory for each configuration. Existing filenames can otherwise be reused.

```sh
uv sync --locked
run=$(mktemp -d)
uv run python -m src.runner --generate-only --provider prime --models "${MODEL:?choose a model}" --out-dir "$run"
uv run python -m src.bedrock_panel_eval --out-dir "$run"
uv run python -m src.analyze_panel --panel-scores-dir "$run/bedrock_panel_scores" --out "$run/summary.json"
```

The generation client reads `PRIME_API_KEY` or a local Prime config. The panel uses the standard AWS credential chain in us-east-1. Inspect invalid runs before comparing results. A new run uses stricter response validation and fresh Fable calls. Historical scores have not been rewritten. Exact regeneration is not guaranteed.
