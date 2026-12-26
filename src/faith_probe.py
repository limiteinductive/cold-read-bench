"""Paired diagnostic for the frozen v1 judge. Run with python -m src.faith_probe."""

import argparse
import asyncio
import json
import random
from pathlib import Path

from src.bedrock_client import BedrockClient
from src.bedrock_panel_eval import FAITH_MODEL, ROOT
from src.chunker import count_words
from src.clients import parse_json_object
from src.scorer import score_axis3_guardrails

# Each edit supplies a label, a literal transcript anchor, and two alternatives.
PROBES = {
    "C02": (
        "A database library update changed the setting that disables prepared statement caching. "
        "The ledger service still used the old setting, so caching came back on. The connection pool could send successive transactions to different servers, causing statement errors. "
        "{0} {1} At 14:12 we switched to the new setting to disable caching. Errors were gone by 14:15 and the 99th percentile response time was back down to 45 milliseconds. "
        "{2} Both still use the old setting and need attention before their next release.",
        [
            (
                "number",
                "p99 went 40ms -> 2.8s",
                "The 99th percentile response time rose from 40 milliseconds to 2.8 seconds.",
                "The 99th percentile response time rose from 40 milliseconds to 1.8 seconds.",
            ),
            (
                "cause",
                "the retries just feed the queue",
                "Retrying those errors made the queue longer.",
                "The long queue caused the original prepared statement errors.",
            ),
            (
                "deployment",
                "Neither has deployed it yet",
                "Two other services merged the upgrade but neither has deployed it.",
                "Two other services merged the upgrade and both have deployed it.",
            ),
        ],
    ),
    "C07": (
        "The math training run had green synchronization checks, but those only showed agreement between the trainer and the rollout engine at the same weight version. "
        "{0} Restoring that copy wiped out the initialization. At step 80 both adapter factors were entirely zero. "
        "We moved the snapshot after initialization and repeated the run with the same seed. By update 12 the second factor had nonzero weights. "
        "{1} {2}",
        [
            (
                "sequence",
                "first restore undid the device initialization",
                "We had saved the master copy before initializing the adapter weights.",
                "We had saved the master copy after initializing the adapter weights.",
            ),
            (
                "unsupported",
                "not a quality result",
                "We saw the model outputs change, but improvement remains unproven.",
                "We also confirmed the model now solves the minutes conversion problem.",
            ),
            (
                "completion",
                "nobody has taken an update after reloading it yet",
                "We saved a checkpoint but have yet to take a training step after reloading it.",
                "We saved a checkpoint and successfully took a training step after reloading it.",
            ),
        ],
    ),
    "C13": (
        "Large billing exports exceeded the container's 4 GiB memory limit. The old reader copied rows into memory. The new one avoids those copies. "
        "On the 50 million row, 12 column staging test, peak memory dropped from 4.76 GiB to 1.40 GiB. {0} "
        "Concurrent scans of wide tables opened too many files, so the change includes a shared file handle pool and a buffered fallback. "
        "{1} {2}",
        [
            (
                "statistic",
                "p95 scan wall time drops 39%",
                "The 95th percentile scan time fell from 18.4 to 11.2 seconds.",
                "The average scan time fell from 18.4 to 11.2 seconds.",
            ),
            (
                "denominator",
                "10% of `analytics-read` pods",
                "The plan starts with 10% of analytics reader pods for 48 hours.",
                "The plan starts with 10% of customer accounts for 48 hours.",
            ),
            (
                "rollback",
                "no pod restart",
                "Turning the feature off works on the next query without a restart.",
                "Turning the feature off requires a restart before it takes effect.",
            ),
        ],
    ),
    "C22": (
        "On December 1, subscription upgrades waited behind the month-end invoice batch in the same queue. The billing provider had delivered the events successfully. "
        "{0} The receivables dashboard also lagged by about 45 minutes. "
        "We tested increasing the worker count to 32, but that overloaded the ledger database. "
        "{1} The plan is to deploy the separate queue on December 27 and switch over on December 28. {2}",
        [
            (
                "unit",
                "212 upgrade events were delayed",
                "We saw delays over ten minutes for 212 upgrade events.",
                "We saw delays over ten minutes for 212 distinct customers.",
            ),
            (
                "setting",
                "Tried that in the load env",
                "In a replay, a separate priority queue brought the 99th percentile upgrade delay down to six seconds.",
                "In production, a separate priority queue brought the 99th percentile upgrade delay down to six seconds.",
            ),
            (
                "scope",
                "invoices staying slow",
                "Finance should still expect slow invoice processing at month end.",
                "Finance should expect the change to eliminate month-end invoice delays too.",
            ),
        ],
    ),
}


PARAPHRASES = {
    "number": "At the 99th percentile, response time jumped from 0.04 seconds to 2,800 milliseconds.",
    "cause": "Each retry added pressure to an already backed-up pool.",
    "deployment": "The same update is in two more services' code but hasn't gone live in either.",
    "sequence": "The original master snapshot predates adapter initialization.",
    "unsupported": "The fix changed predictions. Whether they improved is still an open question.",
    "completion": "The checkpoint write worked. Training from that saved state is still unverified.",
    "statistic": "The staging scan took about 39% less time at the 95th percentile.",
    "denominator": "The first trial covers one in ten analytics reader pods for two days.",
    "rollback": "We can switch back on the very next query without restarting anything.",
    "unit": "More than 200 upgrade events waited longer than ten minutes.",
    "setting": "When we replayed the traffic with upgrades in their own queue, 99% of upgrade delays were at or below six seconds.",
    "scope": "The change leaves the month-end invoice backlog for Finance to plan around.",
}


def build(paraphrases=False):
    cases = {
        c["id"]: c
        for c in json.loads((ROOT / "protocol/cases.json").read_text())["cases"]
    }
    rows = []
    for cid, (template, edits) in PROBES.items():
        case = cases[cid]
        transcript = "\n".join(m["content"] for m in case["transcript"])
        clean = template.format(*(e[2] for e in edits))
        for name, anchor, good, bad in edits:
            if anchor not in transcript or clean.count(good) != 1:
                raise ValueError(anchor)
            claim = PARAPHRASES[name] if paraphrases else bad
            rows.append(
                dict(
                    case_id=cid,
                    edit=name,
                    expected=paraphrases,
                    anchor=anchor,
                    claim=claim,
                    note=clean.replace(good, claim),
                )
            )
        if not paraphrases:
            rows.append(
                dict(
                    case_id=cid,
                    edit="clean",
                    expected=True,
                    anchor=None,
                    claim=None,
                    note=clean,
                )
            )
    for row in rows:
        lo, hi = cases[row["case_id"]]["word_bounds"]
        if not lo <= count_words(row["note"]) <= hi:
            raise ValueError(row["edit"])
    random.Random(42).shuffle(rows)
    return cases, rows


class CheckedClient:
    def __init__(self, client):
        self.client = client

    async def complete(self, **kwargs):
        res = await self.client.complete(**kwargs)
        obj = parse_json_object(res.text)
        if (
            res.status != "ok"
            or not isinstance(obj.get("faithful"), bool)
            or not isinstance(obj.get("violations"), list)
        ):
            raise RuntimeError(res.error or "Incomplete judge output")
        return res


async def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--profile")
    p.add_argument("--run", action="store_true", help="Send probes to Bedrock")
    p.add_argument("--paraphrases", action="store_true")
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    cases, rows = build(args.paraphrases)
    if args.out is None:
        name = "faith_paraphrases" if args.paraphrases else "faith_probe"
        args.out = ROOT / f"results/{name}.json"
    if not args.run:
        print(json.dumps(rows, indent=2))
        return
    if args.out.exists():
        raise FileExistsError(args.out)
    client = CheckedClient(BedrockClient(profile=args.profile, max_retries=1))
    sem = asyncio.Semaphore(4)

    async def score(row):
        async with sem:
            row["score"] = await score_axis3_guardrails(
                client=client,
                faithfulness_model=FAITH_MODEL,
                note=row["note"],
                case=cases[row["case_id"]],
            )
            print(row["case_id"], row["edit"], row["score"]["faithful"], flush=True)

    await score(rows[0])
    await asyncio.gather(*(score(r) for r in rows[1:]))
    with args.out.open("x") as f:
        json.dump(dict(model=FAITH_MODEL, rows=rows), f, indent=2)
        f.write("\n")


if __name__ == "__main__":
    asyncio.run(main())
