# ColdReadBench v1 as run

This retrospective record describes the December 2026 pilot. Use [cases.json](../protocol/cases.json) and the [saved scores](../results/v1_baseline/bedrock_panel_scores/) to audit the run. The [original proposal](../protocol/protocol.md) and [hash list](../protocol/frozen.sha256) are preserved for comparison. They first appear alongside the results in Git. A checksum establishes file identity, never when a decision was made.

## Cases and scope

Each of four workflows contributes six English sessions. Seven messages supply a technical problem, evidence and discussion, then a handoff request. All configurations see the same cases. Repeating each twice produces 48 scheduled notes per configuration. The unit for inference is a session.

Treat these as constructed exercises. The archive does not establish a sampling frame, exact authorship, source incidents or independent expert verification of each transcript, reference fact and exam key. Earlier [draft shards](../data/shards/) differ from the final inputs. In C01 the transcript explains replay while a reference says replay is underway. A judge can be sensitive to that discrepancy. Other reference errors may remain. No prospective holdout or decontamination test was performed.

## Generation

The following groups describe saved metadata and runner defaults. The archive lacks invocation logs for establishing exact decoding arguments, immutable model revisions, reasoning settings, random seeds per call or matched inference budgets. Model names identify the recorded configurations. Service availability may change.

- Claude Sonnet 5.6, Claude Opus 5.6 and GPT-6.3 Astra have Bedrock provider IDs. The [runner](../src/run_bedrock_candidate.py) requests up to 8,192 tokens and leaves temperature to the provider.
- Gemini 4 Carbon has a Vertex provider ID. The [runner](../src/run_vertex_candidate.py) requests 8,192 tokens at temperature 0.6.
- Claude Opus 5.5, DeepSeek V4.1 Flash, Gemini 4 Neon, INTELLECT-4 and Qwen4-35B-A3B have OpenAI-compatible trace fields. The [runner](../src/runner.py) defaults to 4,096 tokens at 0.6 and retries empty completions. Exact routes and overrides are unverified.
- Qwen4 + self-check starts from each corresponding Qwen draft. [The historical script](../src/panel_eval.py) asks Qwen to critique it, keeps passing drafts and otherwise requests a revision at 0.6 with an 8,192-token limit. Of 48 drafts, 39 were reused unchanged and nine changed. This adds inference and shares drafts with the raw configuration.

The generation schedule across providers and token usage were incompletely logged. Each scheduled run stays in the denominator. Two Opus 5.6 C09 responses were content-filtered, INTELLECT-4 C08 r1 returned no visible text at its limit and Carbon C07 r1 was truncated. These four count as zero on all axes. Reported rates include service behavior. The other 476 records have all three axis statuses marked valid.

## What changed from the proposal

The final task uses a common budget of 75 to 165 words, including endpoints. The [counter](../src/chunker.py) splits non-whitespace runs into chunks of at most 16 characters. The proposal had workflow-specific limits. The reported clarity judge sees the whole note in one pass. The proposed chunked leak audit is absent from this score.

The original protocol prioritized an exam and leak audit, requested a cross-family reader, set pre-run calibration targets and specified a 90% faithfulness floor. The pilot instead emphasizes whole-note clarity and faithfulness. It uses Claude Fable 5.2 as exam reader even for Claude outputs. No configuration reached the faithfulness floor. The archive does not demonstrate that the proposed calibration gates were met. Strict pass, the dual-axis presentation and all contrasts are exploratory.

## Judge checks

**Clarity.** [The prompt](../protocol/cold_read_judge_prompt.txt) supplies a target reader, rubric, examples and note. Claude Fable 5.2 and Kimi K3.1 agreed on 371 of 476 valid runs. GPT-6.3 Astra broke the remaining 105 ties, voting fail 98 times. Astra is also a candidate. Fable shares a provider family with Claude candidates. The historical scorer could reuse prior Fable votes. Matching earlier records exist for 320 valid runs. The cache extract includes SHA-256 digests of the earlier Fable votes for comparison with the final records. A match alone cannot prove reuse. No independent reader study tested the resulting scores.

The 32 [annotated notes](../results/open_coding/notes.json) are a separate pilot with four configurations and eight sessions. The [key](../results/open_coding/blind_key.json) links [labels and critiques](../results/open_coding/human_labels.jsonl) to those notes. Do not join them to baseline text by filename. The split has 7 training, 13 development and 12 test notes. The same seven test sessions occur elsewhere in the split. Rubric examples overlap benchmark scenarios. There is no second annotator record or evidence that judge selection was independent of test results.

Replay joins Fable's saved validation votes with Kimi and Astra votes by blind ID. The majority agreed on 11/13 development notes and 9/12 test notes. It rejected 6/8 human failures and accepted 3/4 human passes on test. Always failing would agree on 8/12. The previous 81.8% figure used a reduced denominator. This release retains every labeled test item. Training items do not contribute to these rates.

**Faithfulness.** [Sol's prompt](../protocol/faithfulness_judge_prompt.txt) includes a reference list, full transcript and candidate note. Unsupported claims, contradictions and reversed explanations fail. Omissions alone are allowed. Quote checks verify that text appears in the note. They cannot establish whether the criticism is warranted. The archive contains parsed judgments. Historical length limits cut off some explanations mid-sentence.

An [earlier cache extract](../results/v1_baseline/earlier_votes.json) retains valid faithfulness decisions for 316 run IDs with valid final records. Four had another invalid axis in the earlier pass. The earlier scorer could reuse cached decisions and otherwise configured DeepSeek V4.1 Flash. Individual judge provenance is incomplete. On these IDs 72 passed both, 85 failed both and 159 passed only the earlier procedure. Identical run IDs and matching word counts support comparison but cannot prove identical prompts, inputs or service versions. This discrepancy cannot determine which judge was right.

We ran two follow-up checks with the Sol prompt. These tests are diagnostic and were designed after viewing results.

- Four constructed notes, one per workflow, shared three single-claim edits each. Sol [accepted all four and caught all 12 errors](../results/faith_probe.json). It [accepted 12 paraphrases](../results/faith_paraphrases.json). The controls share text and cover only four sessions.
- [Sixteen paired retests](../results/faith_repair.json) compare original notes with one edited passage. After a preliminary draw repeated cases, we sampled four distinct cases per workflow with seed 42 and one single-flag note per case among the eight original chart configurations, excluding INTELLECT-4 and Qwen self-check. Fourteen failed again and passed after editing. One passed both times. One failed both times on different details. The edits were informed by the judge's explanations. This design cannot estimate false alarms or missed errors on a representative sample.

**Exam.** Fable receives the persona, note and four questions, with instructions to abstain on missing information. Sol compares each response with a reference answer. Missing answers score zero. Some keys demand details the writing request did not explicitly ask for. Only 54/476 valid decision answers passed. The exam reflects coverage and automated grading as well as clarity.

## Statistics

Average the two replicates within each session, then average the 24 session means. The field `strict_pass2` is the fraction of sessions where both attempts passed. The [analyzer](../src/analyze_panel.py) bootstraps whole sessions with replacement 10,000 times using seed 20261224. Intervals use the sorted draws at zero-based positions 250 and 9750. They describe variation across these tasks under resampling, conditional on observed outputs and votes.

Each paired contrast uses the first configuration minus the second on shared sessions. The released analyzer counts all sign assignments to the paired differences, including ties, with a two-sided absolute-sum statistic. This replaces the earlier 50,000-draw simulation. Exactness is conditional on sign exchangeability under the null. There are 180 unadjusted comparisons across four metrics and 45 pairs. They are exploratory. No winner or causal explanation follows from these contrasts.

## New runs

Offline replay is the default. The following optional commands send the cases to paid external services. They require a Prime inference credential, AWS credentials and access to the judge models in [the scorer](../src/bedrock_panel_eval.py). Set `MODEL` to an accessible provider ID. Use a fresh output directory for each configuration. Existing filenames can otherwise be reused.

```sh
uv sync --locked
run=$(mktemp -d)
uv run python -m src.runner --generate-only --provider prime --models "${MODEL:?choose a model}" --out-dir "$run"
uv run python -m src.bedrock_panel_eval --out-dir "$run"
uv run python -m src.analyze_panel --panel-scores-dir "$run/bedrock_panel_scores" --out "$run/summary.json"
```

The generation client reads `PRIME_API_KEY` or a local Prime config. The panel uses the standard AWS credential chain in us-east-1. Inspect invalid runs before comparing results. A new run uses stricter response validation and fresh Fable calls. Historical scores have not been rewritten. The older parsing code could accept malformed faithfulness responses as passes. Raw replies are unavailable for retrospective validation. Exact regeneration is not guaranteed.
