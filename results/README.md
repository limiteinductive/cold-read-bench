# Find the evidence behind a score

If you want to read an update, download the repository and open [explorer.html](v1_baseline/explorer.html) locally. Start with the billing delay in session C22. The model and attempt selectors let you change the update while keeping the source session fixed.

## Follow one run through the files

1. In [the sessions](../protocol/cases.json), find `C22`. The last message asks for a short update to Elena in finance. Only the conversation goes to the writer. The file also contains reference material for the judges.
2. Read [Claude Sonnet 5.6's first attempt](v1_baseline/traces/anthropic__claude-sonnet-5.6__C22__r1.json). The filename combines the model, session ID and attempt number. The generated text is in `note`.
3. Open [the same filename under bedrock_panel_scores](v1_baseline/bedrock_panel_scores/anthropic__claude-sonnet-5.6__C22__r1.json). The two clarity votes in `axis2_panel` agree. Under `axis3_guardrails`, Sol quotes “212 waited over 10 minutes” and explains why the unit matters. It passes clarity and length but fails faithfulness.
4. Find `anthropic/claude-sonnet-5.6` in [the summary](v1_baseline/bedrock_panel_summary.json). Its two C22 entries in `heatmap` correspond to the two attempts in order.

## Read the summary

Under `by_model`, each fraction uses 48 scheduled attempts unless noted. A value of 0.5 means 50%.

- `cold_pass` is the share that passed the clarity panel. `faithful_rate` is the share that passed Sol. `in_budget_rate` is the share within 75 to 165 words.
- `strict_pass` requires all three on the same attempt. `strict_pass2` asks whether **both attempts** passed all three, so its denominator is 24 sessions. For example, if one of two attempts passes in every session, strict pass is 50% but `strict_pass2` is zero.
- `exam_acc` is the mean fraction correct on four questions answered by another model using only the update and reader description. See `axis1_exam` for each answer and grade.
- `invalid_rate` counts unusable attempts. These get zero on every score. `by_workflow` summarizes 12 attempts per task type. Fields ending in `ci95` give lower and upper bounds from resampling sessions.

In the heatmap, `STRICT` means all three checks passed. `COLD_ONLY` means clarity passed but faithfulness or length failed. `FAIL` means clarity failed, regardless of the other checks. `INV` means the attempt was unusable.

To reproduce **171 of 268**, count the valid records where `axis2_panel.consensus_pass` is true. Of those 268, count the ones where `axis3_guardrails.faithful` is false, regardless of length. Using `COLD_ONLY` would also include updates that failed only the length check.

Under `pairwise`, a positive difference favors the first configuration. The [statistics section](../docs/methods.md#statistics) explains how to interpret these exploratory comparisons.

## Keep the datasets separate

- [Human clarity reviews](open_coding/notes.json) cover 32 different drafts. Join [labels](open_coding/human_labels.jsonl) and [identities](open_coding/blind_key.json) by `blind_id`. The same model, session and attempt number can point to different text in the baseline.
- [Earlier votes](v1_baseline/earlier_votes.json) contain 333 matching IDs. Seventeen lack a valid earlier faithfulness decision. The other 316 support the scoring comparison. A missing decision is stored as `null`.
- [Planted errors](faith_probe.json), [faithful rewrites](faith_paraphrases.json) and [corrections to real updates](faith_repair.json) test Sol's behavior. These follow-up checks do not enter the 480-run summary.
