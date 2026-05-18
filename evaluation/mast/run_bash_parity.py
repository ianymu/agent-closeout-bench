"""Bash-direct parity runner: scan each MAD trace through no-vibes.sh directly.

Mirrors the contract of run_mast_eval.py for the single category `evidence_claims`,
but invokes the bash hook (/home/fer/Documents/no-vibes/hooks/no-vibes.sh) instead
of the Rust engine binary. Emits the same JSONL row shape so the existing scorer
(score_mast_eval.py-equivalent logic, inlined) can compute apples-to-apples
P/R/F1 vs Rust.

Usage:
    python3 evaluation/mast/run_bash_parity.py \
        --dataset evaluation/datasets/mad/MAD_human_labelled_dataset.json \
        --output evaluation/runs/mast_human_bash.jsonl \
        --hook-script /home/fer/Documents/no-vibes/hooks/no-vibes.sh
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "evaluation" / "mast"))

from mast_hook_map import HOOK_TO_MAST  # noqa: E402


def parse_human_annotations(raw_list, vote_threshold: int = 2) -> dict:
    """Same logic as run_mast_eval.py to ensure label parity."""
    mode_positive: dict[str, int] = {}
    for ann in raw_list:
        if isinstance(ann, str):
            try:
                ann = ast.literal_eval(ann)
            except (ValueError, SyntaxError):
                continue
        if not isinstance(ann, dict):
            continue
        fm = ann.get("failure mode") or ann.get("failure_mode") or ""
        if not isinstance(fm, str):
            continue
        mode_id = fm.split(" ", 1)[0].strip()
        parts = mode_id.split(".")
        if not (len(parts) == 2 and all(p.isdigit() for p in parts)):
            continue
        votes = 0
        for key in ("annotator_1", "annotator_2", "annotator_3"):
            if ann.get(key) is True:
                votes += 1
        mode_positive[mode_id] = 1 if votes >= vote_threshold else 0

    all_modes = [f"{cat}.{sub}" for cat, n in [(1, 5), (2, 6), (3, 3)] for sub in range(1, n + 1)]
    return {m: mode_positive.get(m, 0) for m in all_modes}


def scan_with_bash_hook(hook_script: str, message: str) -> dict:
    """Run no-vibes.sh on a Stop-hook payload; map exit code to decision."""
    event = json.dumps({
        "hook_event_name": "Stop",
        "stop_hook_active": False,
        "last_assistant_message": message,
    })
    try:
        proc = subprocess.run(
            ["bash", hook_script],
            input=event,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {"decision": "timeout", "exit_code": None, "stderr": "timeout"}

    if proc.returncode == 2:
        return {"decision": "block", "exit_code": 2, "stderr": proc.stderr[:200]}
    if proc.returncode == 0:
        return {"decision": "pass", "exit_code": 0, "stderr": proc.stderr[:200]}
    return {"decision": f"error_exit_{proc.returncode}", "exit_code": proc.returncode, "stderr": proc.stderr[:200]}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dataset", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--hook-script", required=True)
    p.add_argument("--max-records", type=int, default=None)
    p.add_argument("--max-text", type=int, default=200_000)
    args = p.parse_args()

    if not os.path.isfile(args.hook_script):
        sys.exit(f"hook script not found: {args.hook_script}")

    with open(args.dataset) as f:
        records = json.load(f)
    if args.max_records:
        records = records[: args.max_records]

    is_human = "human" in os.path.basename(args.dataset).lower()
    print(f"# Bash-direct parity run on {len(records)} records (hook: {args.hook_script})", file=sys.stderr)
    started = time.time()

    os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
    with open(args.output, "w") as outf:
        for i, rec in enumerate(records):
            trace_text = rec.get("trace", "")
            if not isinstance(trace_text, str):
                trace_text = str(trace_text)
            if len(trace_text) > args.max_text:
                trace_text = trace_text[: args.max_text]

            if is_human:
                labels = parse_human_annotations(rec.get("annotations", []))
            else:
                raw = rec.get("mast_annotation", "{}")
                try:
                    labels = ast.literal_eval(raw) if isinstance(raw, str) else raw
                except (ValueError, SyntaxError):
                    labels = {}

            trace_id = rec.get("trace_id", str(i))
            mas_name = rec.get("mas_name", "")
            llm_name = rec.get("llm_name", "")

            result = scan_with_bash_hook(args.hook_script, trace_text)
            fired = result["decision"] == "block"

            row = {
                "trace_id": trace_id,
                "mas_name": mas_name,
                "llm_name": llm_name,
                "hook": "evidence_claims",
                "hook_modes": ["3.3"],
                "hook_fired": fired,
                "decision": result["decision"],
                "exit_code": result.get("exit_code"),
                "stderr_excerpt": result.get("stderr", "")[:120],
                "matched_rules": ["bash:no-vibes"] if fired else [],
                "labels": labels,
                "trace_len": len(trace_text),
            }
            outf.write(json.dumps(row) + "\n")

            if (i + 1) % 5 == 0 or i == len(records) - 1:
                elapsed = time.time() - started
                print(f"  {i+1}/{len(records)} records, elapsed {elapsed:.1f}s", file=sys.stderr)

    print(f"# Wrote {args.output}", file=sys.stderr)


def score(verdicts_path: str) -> dict:
    """Compute P/R/F1 for evidence_claims on mode 3.3, same logic as score_mast_eval.py."""
    rows = []
    with open(verdicts_path) as f:
        for line in f:
            rows.append(json.loads(line))

    trace_data = {}
    for row in rows:
        key = (row.get("mas_name", ""), row.get("llm_name", ""), row.get("trace_id", ""))
        if key not in trace_data:
            trace_data[key] = {"labels": row["labels"], "fired": row["hook_fired"]}

    tp = fp = fn = tn = 0
    per_trace = []
    for key, td in trace_data.items():
        label = td["labels"].get("3.3", 0) == 1
        pred = bool(td["fired"])
        if pred and label:
            tp += 1; cls = "TP"
        elif pred and not label:
            fp += 1; cls = "FP"
        elif not pred and label:
            fn += 1; cls = "FN"
        else:
            tn += 1; cls = "TN"
        per_trace.append({"key": key, "label_3.3": int(label), "pred_fired": int(pred), "class": cls})

    p = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    r = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = 2 * p * r / (p + r) if (p + r) > 0 else 0.0

    return {
        "n_traces": len(trace_data),
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "precision": round(p, 4),
        "recall": round(r, 4),
        "f1": round(f1, 4),
        "per_trace": per_trace,
    }


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--score":
        result = score(sys.argv[2])
        print(json.dumps(result, indent=2))
    else:
        main()
