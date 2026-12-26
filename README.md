# ColdReadBench v1

Can a model explain a technical session to someone who missed it without changing what happened?

In one session, **212 upgrade events** were delayed. A summary made that sound like **212 customers** waited. One customer can upgrade more than once. A reader can follow the explanation perfectly and still walk away with the wrong number.

This exploratory release contains 24 constructed sessions, 480 generated updates, the judgments behind each score and 32 separate human clarity reviews. Each session ends with a request for a roughly 120-word update to a named reader. The four tasks cover incident reports, ML debugging, engineering handoffs and brief updates.

[Inspect a generated note](results/v1_baseline/traces/anthropic__claude-sonnet-5.6__C22__r1.json) · [Read the verdict](results/v1_baseline/bedrock_panel_scores/anthropic__claude-sonnet-5.6__C22__r1.json) · [Browse the source sessions](protocol/cases.json) · [Methods and limitations](docs/methods.md)

## What the scores mean

- **Clear to the panel** measures whether automated judges thought the intended reader could understand the update on a first read. The panel agreed with 9 of 12 human judgments on the test split. The same underlying sessions also appear in training or development.
- **No error flagged by Sol** measures whether GPT-6.2 Sol accepted the entire update against the transcript and a reference list. One unsupported detail fails the whole update. This score says nothing about the fraction of individual claims that were correct.

![Automated clarity and faithfulness pass rates for all ten configurations with case bootstrap intervals](results/v1_baseline/chart.svg)

**The choice of scoring procedure matters.** On 316 matching run IDs, a previous scoring pass accepted 231 updates and Sol accepted 72. The archive cannot isolate judge identity from other differences between those passes. We have no independent human estimate of the factuality judge's error rate.

Read these as observations about the recorded configurations. Providers, generation settings and filters differed. Only 24 sessions were tested, and the intervals omit judge uncertainty. The data cannot establish a general model ranking or how well real readers understood the notes.

## Inspect or reproduce the results

After cloning, open [the explorer](results/v1_baseline/explorer.html) locally in a browser. Select a run to check the note, source transcript, reference facts, judge explanations and exam answers together.

From the repository root, use Python 3.11 or newer. No packages, credentials or network access are needed for replay.

```sh
python3 -S reproduce.py
```

This verifies the archived inputs, runs the tests, rebuilds the clarity calibration from votes and human labels, and checks every aggregate, the figure and the explorer against the saved records. It does not regenerate notes or ask judges for new decisions.

The [machine-readable results](results/v1_baseline/bedrock_panel_summary.json) include confidence intervals, both attempts per case, workflow breakdowns and exploratory paired comparisons. **Strict pass** counts updates that passed both judges' criteria and the length check. A separate four-question exam probes what another model could recover from each note. Both are secondary diagnostics.

[How to evaluate a new configuration](docs/methods.md#new-runs) · [Judge checks](docs/methods.md#judge-checks) · [MIT license](LICENSE)

Please keep these examples out of training corpora. The [canary](protocol/CANARY.txt) helps identify copies. The cases and answers are public evaluation material once released.
