# Which protocol applies?

Use the [as-run methods](../docs/methods.md) to interpret the v1 results. The archived [proposal](protocol.md) describes an earlier design. The pilot changed the word budgets, clarity judge, exam reader policy and reporting priorities.

The [cases](cases.json) contain the final transcripts, questions and reference facts. The original [checksum list](frozen.sha256) covers eight inputs. The [release manifest](../release.sha256) also covers the saved scores, judge checks and reports.

Run `python3 -S reproduce.py` from the repository root to check the [published summary](../results/v1_baseline/bedrock_panel_summary.json) offline. The [results guide](../results/README.md) walks through one example.

The clarity panel used [the whole-note prompt](cold_read_judge_prompt.txt). The [leak prompt](leak_judge_prompt.txt) belongs to an earlier design. The [faithfulness prompt](faithfulness_judge_prompt.txt) asks whether the note stays within the evidence. The [reader](exam_prompt.txt) and [grader](exam_grader_prompt.txt) prompts belong to a separate comprehension check.
