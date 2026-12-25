# ColdReadBench v1

> **Can an LLM compress a messy 7-turn technical session into a ~120-word standalone update that an outsider can understand without losing factual precision?**

**ColdReadBench v1** evaluates how well frontier and open-weight models overcome the Curse of Knowledge when summarizing realistic, noisy 7-turn engineering and ML working sessions (raw logs, stack traces, failed hotfixes, PR/run IDs, metrics, and insider shorthand) into concise (~120-word) plain-English updates for a zero-context reader.

Built following `hamel.dev` evaluation practices:
1. **Human open-coding first:** 32 blinded candidate traces (`4 models x 8 cases`) were hand-labeled before tuning any judge prompt, yielding three concrete failure modes: unintroduced insider referents, missing causal links, and abrupt out-of-context openings or callbacks.
2. **Binary Pass/Fail judges (no Likert scales):** Cold-Read clarity (`PASS/FAIL`), strict zero-tolerance Transcript Faithfulness (`PASS/FAIL`), Word Budget (`75-165` words), and a 4-question Cold-Reader Downstream Exam.
3. **Uniform 3-vendor judge panel (calibrated on train / dev / untouched test human splits):**
   - **Cold-Read clarity:** `Claude Fable 5.2` + `Kimi K3.1`, with `GPT-6.3 Astra` tie-breaking disagreements (`371 / 476 = 77.9%` primary agreement; calibrated at `84.6%` accuracy on human `dev` and `81.8%` on untouched human `test`).
   - **Transcript faithfulness:** `GPT-6.2 Sol` (strict forensic judge: flags even a single compression distortion or premature action claim).
   - **Disclosure:** `GPT-6.3 Astra` appears as both an evaluated candidate and the clarity tie-breaker; `Claude Fable 5.2` shares a vendor with Claude candidates. All raw votes and per-judge rates are saved in `results/v1_baseline/bedrock_panel_scores/`.
4. **Fail-closed ITT accounting:** API errors and length truncations count as failures (`0`) rather than being dropped.

---

## ColdReadBench v1 Results (`N = 24` cases x `2` replicates = `48` runs/model)

![ColdReadBench: explaining what happened to an outsider](results/v1_baseline/chart.png)

*The chart highlights the 8 core frontier and open-weight models. All 10 evaluated arms (480 runs total, including `Qwen4-35B-A3B + Cold-Read Skill` and `INTELLECT-4`) are reported below.*

| Model | Strict Pass *(Clear ∧ Accurate ∧ Budget)* | 95% Case CI | `pass^2` Strict | Clear to Outsider *(3-Vendor)* | Factually Accurate *(`GPT-6.2 Sol`)* | Exam Acc *(4 Qs)* | In Budget | Invalid |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Claude Sonnet 5.6** (`anthropic/claude-sonnet-5.6`) | **47.9%** | `[31.2%, 64.6%]` | **33.3%** | 64.6% | **66.7%** | 41.7% | 95.8% | 0.0% |
| **Claude Opus 5.6** (`anthropic/claude-opus-5.6`) | **37.5%** | `[20.8%, 54.2%]` | 25.0% | 75.0% | 50.0% | 31.8% | 95.8% | 4.2% |
| **GPT-6.3 Astra** (`openai/gpt-6.3-astra`) | **33.3%** | `[16.7%, 50.0%]` | 25.0% | 58.3% | 50.0% | 28.1% | 100.0% | 0.0% |
| **Gemini 4 Neon** (`google/gemini-4-neon`) | **27.1%** | `[14.6%, 41.7%]` | 12.5% | 62.5% | 33.3% | **43.2%** | 100.0% | 0.0% |
| **Claude Opus 5.5** (`anthropic/claude-opus-5.5`) | 12.5% | `[2.1%, 25.0%]` | 8.3% | 68.8% | 16.7% | 38.0% | 97.9% | 0.0% |
| **DeepSeek V4.1 Flash** (`deepseek/deepseek-v4.1-flash-1214`) | 12.5% | `[4.2%, 20.8%]` | 0.0% | 25.0% | 20.8% | 38.5% | 100.0% | 0.0% |
| **Qwen4-35B-A3B + Cold-Read Skill** *(1-pass self-check)* | 10.4% | `[2.1%, 18.8%]` | 0.0% | 52.1% | 14.6% | 30.7% | 97.9% | 0.0% |
| **Qwen4-35B-A3B** (`qwen/qwen4-35b-a3b`, raw) | 8.3% | `[2.1%, 16.7%]` | 0.0% | 41.7% | 16.7% | 32.3% | 97.9% | 0.0% |
| **INTELLECT-4** (`PrimeIntellect/INTELLECT-4`, 284B/13B) | 6.2% | `[0.0%, 16.7%]` | 4.2% | 33.3% | 12.5% | 42.7% | 85.4% | 2.1% |
| **Gemini 4 Carbon** (`google/gemini-4-carbon`) | 4.2% | `[0.0%, 10.4%]` | 0.0% | **77.1%** | 8.3% | 38.5% | 95.8% | 2.1% |

### Key Paired Contrasts (Exact Sign-Flip Tests, `N = 24` cases)
- **The Clarity vs Accuracy Tradeoff (`Gemini 4 Carbon` vs `Gemini 4 Neon`):** `Gemini 4 Carbon` posts the highest clarity of any model (`77.1%`), yet the lowest accuracy (`8.3%`, `-25.0 pp` vs Neon, `p = 0.0093`) because aggressive plain-English smoothing quietly bends technical details (e.g. turning a merged PR into a deployed fix, or retry amplification into total database load).
- **Generational Leap (`Claude Opus 5.6` vs `Claude Opus 5.5`):** Clarity rises modestly (`68.8% -> 75.0%`), while factual accuracy triples (`16.7% -> 50.0%`, `+33.3 pp`, `p = 0.0119`), lifting Strict Pass from `12.5%` to `37.5%` (`p = 0.0578`).
- **Frontier vs Open Weights (`Sonnet 5.6` / `Opus 5.6` vs `Qwen4-35B-A3B`):** `Sonnet 5.6` leads raw `Qwen4` by `+39.6 pp` Strict Pass (`p = 0.0008`, `+50.0 pp` accuracy `p = 0.0004`); `Opus 5.6` leads by `+29.2 pp` Strict Pass (`p = 0.0076`, `+33.3 pp` clarity `p = 0.0054`).
- **1-Pass Self-Critique (`Qwen4 + Skill` vs `Qwen4`):** Adds `+10.4 pp` clarity (`p = 0.0624`) but does not move accuracy (`14.6%` vs `16.7%`) or Strict Pass (`10.4%` vs `8.3%`).

---

## Reproducing Offline (Zero Network Calls)

```bash
uv run python reproduce.py
```

This verifies `protocol/frozen.sha256`, runs all unit tests, replays human `dev`/`test` calibration metrics, and replays the full 480-run Bedrock panel summary from raw score JSONs.

Open `results/v1_baseline/explorer.html` in any browser to inspect every model x case trace, raw note, all judge rationales, faithfulness violations, and cold-reader exam answers.

## Repository Layout

- `protocol/cases.json`: 24 messy 7-turn sessions (`C01`-`C24`) across 4 workflows (`incident_postmortem`, `ml_debug_note`, `pr_arch_handoff`, `interactive_30s`), targeting a ~120-word (`75-165` word) generalist cold-reader handoff.
- `protocol/CANARY.txt`: Canary GUID to prevent training-set contamination.
- `protocol/frozen.sha256`: SHA-256 lock over all cases, prompts, and protocol files.
- `results/open_coding/`: Human open-coding labels (`human_labels.jsonl`), blind key, and `dev`/`test` judge validation outputs.
- `results/v1_baseline/`: All 480 candidate traces (`traces/`), uniform 3-vendor Bedrock panel scores (`bedrock_panel_scores/`), summary stats (`bedrock_panel_summary.json`), editorial chart (`chart.png`), and standalone trace viewer (`explorer.html`).
- `src/`: Evaluation runner, AWS Bedrock / OpenAI-compatible / Vertex AI clients, 3-vendor panel scorer, analyzer, and trace explorer.

## License

MIT (see `LICENSE`).
