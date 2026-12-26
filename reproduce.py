"""Offline audit of the archived v1 experiment. Standard library only."""

from collections import Counter
from pathlib import Path
import argparse
import hashlib
import json
import subprocess
import sys
import tempfile

from src.analyze_panel import analyze_panel
from src.chart import NAMES, chart
from src.chunker import count_words
from src.faith_probe import build as probes
from src.faith_repair import build as repairs
from src.scorer import verify_quote_in_chunk
from src.trace_explorer import build_explorer

ROOT = Path(__file__).resolve().parent
BASE = ROOT / "results/v1_baseline"
OC = ROOT / "results/open_coding"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify_hashes(path):
    entries = path.read_text().splitlines()
    require(entries, f"Empty manifest {path}")
    for line in entries:
        digest, name = line.split("  ", 1)
        require(
            hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest,
            f"Hash mismatch: {name}",
        )


def indexed(rows):
    keyed = {x["blind_id"]: x for x in rows}
    require(len(rows) == len(keyed), "Duplicate blind ID")
    return keyed


def calibration():
    labels = indexed(
        [json.loads(x) for x in (OC / "human_labels.jsonl").read_text().splitlines()]
    )
    notes = indexed(read(OC / "notes.json"))
    keys = indexed(read(OC / "blind_key.json"))
    require(
        len(labels) == 32 and keys.keys() == labels.keys() == notes.keys(),
        "Calibration coverage",
    )
    for bid, label in labels.items():
        require(
            keys[bid]["key"] == notes[bid]["key"]
            and notes[bid]["note"]
            and all(keys[bid][k] == label[k] for k in ("case_id", "split"))
            and label["verdict"] in ("pass", "fail"),
            bid,
        )
    bedrock = read(OC / "bedrock_judge_validation.json")
    for split, file in [
        ("dev", "dev_judge_validation_v2"),
        ("test", "test_judge_validation"),
    ]:
        votes = [
            indexed(
                read(OC / (file + ".json"))["anthropic/claude-fable-5.2"]["details"]
            )
        ]
        votes += [
            indexed(bedrock[split][m]["details"])
            for m in ("global.moonshotai.kimi-k3.1", "global.openai.gpt-6.3-astra")
        ]
        ids = {b for b, x in labels.items() if x["split"] == split}
        require(all(set(v) == ids for v in votes), f"Missing votes on {split}")
        counts = Counter()
        for b in ids:
            y = labels[b]["verdict"]
            require(
                all(
                    v[b]["human"] == y
                    and v[b].get("status", "ok") == "ok"
                    and v[b]["judge"] in ("pass", "fail")
                    for v in votes
                ),
                b,
            )
            vote = (
                "pass" if sum(v[b]["judge"] == "pass" for v in votes) >= 2 else "fail"
            )
            counts[y, vote] += 1
        hits = counts["pass", "pass"] + counts["fail", "fail"]
        print(
            f"  {split} · The clarity panel matched {hits}/{len(ids)} human labels "
            f"({counts['pass', 'pass']} passes and {counts['fail', 'fail']} failures)."
        )


def check_run(trace, score, case):
    key = trace["key"]
    require(
        all(
            trace[k] == score[k]
            for k in ("key", "model", "rep", "case_id", "workflow", "status")
        )
        and trace["workflow"] == case["workflow"],
        key,
    )
    p, g, ex = score["axis2_panel"], score["axis3_guardrails"], score["axis1_exam"]
    require(all(v["status"] == score["status"] for v in (p, g, ex)), key)
    if score["status"] != "ok":
        require(
            score["status"] in ("invalid", "truncated")
            and not any(
                (p["consensus_pass"], g["faithful"], g["in_budget"], ex["exam_acc"])
            ),
            key,
        )
        return
    primary = [p["fable_5_2"], p["judge2"]]
    agree = primary[0]["cold_read_pass"] == primary[1]["cold_read_pass"]
    require(agree == p["primary_agree"] == (p["tiebreaker"] is None), key)
    judges = primary if agree else primary + [p["tiebreaker"]]
    require(
        all(
            j["status"] == "ok"
            and j["verdict"] in ("pass", "fail")
            and j["cold_read_pass"] is (j["verdict"] == "pass")
            for j in judges
        ),
        key,
    )
    require(p["consensus_pass"] is (sum(j["cold_read_pass"] for j in judges) >= 2), key)
    words = count_words(trace["note"])
    lo, hi = case["word_bounds"]
    require(words == g["word_count"] and g["in_budget"] is (lo <= words <= hi), key)
    require(
        g["faithful"] is (not g["violations"])
        and all(
            verify_quote_in_chunk(v["exact_quote"], trace["note"])
            for v in g["violations"]
        ),
        key,
    )
    qs = ex["per_question"]
    require(
        set(qs) == {q["id"] for q in case["exam_questions"]}
        and all(type(q["correct"]) is bool for q in qs.values())
        and len(qs) == ex["total_questions"] == 4
        and sum(q["correct"] for q in qs.values())
        == ex["correct_count"]
        == ex["exam_acc"] * 4,
        key,
    )


def replay():
    cases_path = ROOT / "protocol/cases.json"
    cases = {c["id"]: c for c in read(cases_path)["cases"]}
    traces, scores = BASE / "traces", BASE / "bedrock_panel_scores"
    summary = BASE / "bedrock_panel_summary.json"
    expected = read(summary)
    keys = {
        f"{m.replace('/', '__')}__{cid}__r{rep}"
        for m in expected["by_model"]
        for cid in cases
        for rep in (1, 2)
    }
    require(
        len(keys) == 480
        and all({p.stem for p in d.glob("*.json")} == keys for d in (traces, scores)),
        "Expected matching complete grids of 480 runs",
    )
    outcomes = Counter()
    for key in sorted(keys):
        tr = read(traces / (key + ".json"))
        require(
            tr["key"]
            == key
            == f"{tr['model'].replace('/', '__')}__{tr['case_id']}__r{tr['rep']}",
            key,
        )
        score = read(scores / (key + ".json"))
        check_run(tr, score, cases[tr["case_id"]])
        if score["status"] == "ok":
            outcomes[
                score["axis2_panel"]["consensus_pass"],
                score["axis3_guardrails"]["faithful"],
            ] += 1
    actual = analyze_panel(scores)
    require(actual == expected, "Recomputed summary differs from release")
    require(chart(actual) == (BASE / "chart.svg").read_text(), "Stale figure")
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp) / "explorer.html"
        build_explorer(cases_path, traces, scores, summary, dest)
        require(
            dest.read_bytes() == (BASE / "explorer.html").read_bytes(), "Stale explorer"
        )
    earlier = read(BASE / "earlier_votes.json")
    matches = sum(
        hashlib.sha256(
            json.dumps(
                read(scores / (k + ".json"))["axis2_panel"]["fable_5_2"], sort_keys=True
            ).encode()
        ).hexdigest()
        == r["fable_sha256"]
        for k, r in earlier.items()
    )
    require(matches == 320, "Fable cache agreement changed")
    cross = Counter(
        (r["faithful"], read(scores / (k + ".json"))["axis3_guardrails"]["faithful"])
        for k, r in earlier.items()
        if r["faithful"] is not None
    )
    require(
        cross == {(True, False): 159, (False, False): 85, (True, True): 72},
        "Cache comparison changed",
    )
    clear = outcomes[True, True] + outcomes[True, False]
    print(
        f"Verified {len(keys)} scheduled runs. {sum(outcomes.values())} produced usable updates."
    )
    print(
        f"The panel found {clear} updates clear. Sol flagged a factual concern in {outcomes[True, False]} of those."
    )
    print(
        "\nPass rates include all 48 attempts per setting. Unusable attempts count as failures."
    )
    print("Strict requires clarity, no factual flag from Sol and 75 to 165 words.\n")
    for model, name in NAMES.items():
        row = actual["by_model"][model]
        print(
            f"{name:22} clear {row['cold_pass']:6.1%}    no flag {row['faithful_rate']:6.1%}    strict {row['strict_pass']:6.1%}"
        )
    print("\nScoring sensitivity")
    print(
        f"  {sum(cross.values())} runs had a usable earlier factuality decision. "
        f"The earlier pass accepted {cross[True, True] + cross[True, False]} and Sol accepted {cross[True, True] + cross[False, True]}."
    )
    print("  The archive cannot isolate the cause of that difference.")


def diagnostics():
    for name, build in [
        ("faith_probe", probes),
        ("faith_paraphrases", lambda: probes(True)),
        ("faith_repair", repairs),
    ]:
        rows = read(ROOT / f"results/{name}.json")["rows"]
        _, inputs = build()
        actual = [{k: v for k, v in r.items() if not k.endswith("score")} for r in rows]
        require(
            Counter(json.dumps(r, sort_keys=True) for r in actual)
            == Counter(json.dumps(r, sort_keys=True) for r in inputs),
            name,
        )
        if name == "faith_repair":
            pairs = Counter(
                (r["original_score"]["faithful"], r["repaired_score"]["faithful"])
                for r in rows
            )
            print(
                f"  Of {len(rows)} edited pairs, {pairs[False, True]} failed only before editing, "
                f"{pairs[True, True]} passed both times and {pairs[False, False]} failed both times."
            )
        else:
            label = (
                "clean and altered updates" if name == "faith_probe" else "paraphrases"
            )
            hits = sum(r["expected"] == r["score"]["faithful"] for r in rows)
            print(f"  Sol returned the expected verdict on {hits}/{len(rows)} {label}.")


if __name__ == "__main__":
    argparse.ArgumentParser(
        description="Check the archived ColdReadBench v1 pilot offline. Verify inputs, run tests and recompute all scores from saved votes. No API calls."
    ).parse_args()
    print("Checking file integrity and running offline tests…", flush=True)
    verify_hashes(ROOT / "release.sha256")
    verify_hashes(ROOT / "protocol/frozen.sha256")
    subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-q"],
        cwd=ROOT,
        check=True,
    )
    replay()
    print("\nHuman clarity check on separate drafts")
    calibration()
    print(
        "  Sessions overlap across splits. Always predicting failure matched 8/12 test labels."
    )
    print("\nFollow-up checks of Sol's behavior")
    diagnostics()
    print("\nReplay complete. The summary, figure and explorer match the release.")
