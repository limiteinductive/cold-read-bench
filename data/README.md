# Looking for the 24 sessions?

Use [protocol/cases.json](../protocol/cases.json) to inspect the prompts or evaluate a model. It contains the conversations, reader descriptions, questions and reference facts used for the reported results.

The four files under [shards](shards/) are earlier drafts. They reuse the same case IDs. Even when they pass structural validation, their instructions, length limits and questions can differ from the published inputs. Combining them will not reproduce the evaluation.

Run `python3 -S reproduce.py` from the repository root to verify the published files and scores.
