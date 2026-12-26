# Working with ColdReadBench

## Check the published experiment without calling any models

Run `python3 -S reproduce.py` at the repository root. The [replay script](../reproduce.py) checks the source files, reconstructs the judges' votes and compares the recomputed summary with the published one.

To follow a single case, open the [results guide](../results/README.md). To follow the computation, start with the step that interests you.

- **What did the judges see?** [scorer.py](scorer.py) fills in the [prompts](../protocol/) and parses the replies. [bedrock_panel_eval.py](bedrock_panel_eval.py) combines clarity votes. The [methods](../docs/methods.md) explain changes to parsing since the original run.
- **How does an attempt become a percentage?** [analyze_panel.py](analyze_panel.py) groups two attempts per session and summarizes sessions. [analyze.py](analyze.py) supplies the bootstrap calculation. Its standalone command reads an earlier score format.
- **Where are the figure and explorer built?** [chart.py](chart.py) renders the two checks. [trace_explorer.py](trace_explorer.py) combines the session and judgment files with the [HTML template](explorer_template.html). The replay rebuilds both artifacts in memory or temporary storage.
- **How can I inspect the factuality checks?** Run `python3 -m src.faith_probe` for the deliberately altered notes, add `--paraphrases` for the harmless rewrites, or run `python3 -m src.faith_repair` for edits to model outputs. These commands print inputs. Adding `--run` sends paid requests and requires a fresh output path.

## Evaluate a new model

The [new run instructions](../docs/methods.md#new-runs) use three steps. First, `src.runner --generate-only` requests updates from a provider. Next, `src.bedrock_panel_eval` requests judgments. Both steps can cost money. Finally, `src.analyze_panel` reads those judgments locally.

The Bedrock and Vertex candidate scripts offer alternate ways to generate drafts. Keep each experiment in its own output directory. The runners can reuse existing files, so changing a model setting in place can mix old and new results.

## Earlier experiments

`panel_eval.py` contains the earlier judging procedure and Qwen self-check. `explorer.py` builds a blind comparison between two models. `calibrate.py` calls paid models on a small set of example judgments. `annotate_ui.py` and `annotate_server.py` support human review. `validate_judge_human.py` requests new judgments on the separate pilot notes. None of these commands is needed to verify the published scores.
