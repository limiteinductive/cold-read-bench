# ColdReadBench v1

Can a model explain a technical session to someone who missed it without changing what happened?

A finance lead needed an update about a billing delay. The session log counted **212 upgrade events**. The [model’s update](results/v1_baseline/traces/anthropic__claude-sonnet-5.6__C22__r1.json) said that customers had to wait and added “212 waited over 10 minutes.” One customer can upgrade twice. The wording changes what a reader would count.

**The AI panel found 268 updates clear. A separate AI judge flagged at least one unsupported claim in 171 of those updates (64%).** Both clarity judges passed the finance update. [The factuality judge flagged the switch from events to customers](results/v1_baseline/bedrock_panel_scores/anthropic__claude-sonnet-5.6__C22__r1.json). We don't know how often human reviewers would agree with its objections.

## What the models did

Each model received a seven-message session and a request for a roughly 120-word update to a specific reader. The 24 constructed sessions cover incident reports, machine learning debugging, engineering handoffs and short team updates.

We tested nine models and one extra setting where Qwen reviewed its own draft. Two attempts per setting on each session gave **480 scheduled runs**. Four produced no usable update. Of the 476 usable attempts, 268 passed clarity.

These counts include repeated text. Qwen kept its original draft in 39 of 48 self-checks. We counted each draft once in the original setting and once in the self-check setting, even when the wording stayed the same.

## How to read the figure

Each dot is the share of 48 attempts that passed one check. The same update can pass either check, both or neither. Unusable attempts count as failures in both columns.

- **Clarity.** Two AI judges read the update and a description of the intended reader. They decided whether the reader could follow it without the session. A third judge settled disagreements.
- **Faithfulness.** GPT-6.2 Sol compared the whole update with the transcript and reference facts. A single unsupported detail fails the update, even if every other claim is correct.

![AI judges gave Gemini 4 Carbon the highest clarity pass rate and the lowest faithfulness pass rate in this pilot.](results/v1_baseline/chart.svg)

Gemini 4 Carbon illustrates the gap. The panel passed 37 of its 48 attempts for clarity. Sol passed four for faithfulness. Those counts alone cannot tell us why the scores differ.

## How much should you trust the judges?

**Clarity has a small human check.** A reviewer labeled 32 separate drafts. Seven were set aside for designing the judging instructions, 13 for development and 12 for testing. The panel matched 9 of 12 test labels. Always predicting failure would match 8. The same underlying sessions appeared in other splits, so this gives little evidence about new sessions.

**Two scoring records gave very different results.** On 316 matching run IDs, an earlier procedure accepted 231 updates and Sol accepted 72. The IDs and word counts match, but the archive cannot prove that both procedures received identical inputs. [The judge checks](docs/methods.md#judge-checks) explain what we tested and what remains uncertain.

This pilot compares recorded configurations. The providers, generation settings and filters differed. The figure shows uncertainty across sessions only. These results leave open which model would best inform a real reader.

## Explore the evidence

- **Read one update.** Download the repository and open [the explorer](results/v1_baseline/explorer.html) locally in a browser. It starts on the finance example. You can check the original wording and compare the same session across models.
- **Check the numbers.** From the repository root, run `python3 -S reproduce.py` with Python 3.11 or newer. It verifies all 480 records and recomputes the results from saved judgments. It uses no network, credentials or third-party packages.
- **Work with the data.** The [results guide](results/README.md) links the source files and explains the additional scores. The [methods](docs/methods.md) document how we ran the pilot. The [code guide](src/README.md) separates offline tools from paid runs.

[MIT license](LICENSE) · Please keep the evaluation examples out of training corpora. The [canary](protocol/CANARY.txt) helps identify copies.
