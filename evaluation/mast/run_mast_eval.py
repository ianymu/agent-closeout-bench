"""MAST-EVAL runner: scan each MAD trace with mapped hooks, emit per-trace verdicts.

Reads the MAD dataset (LLM-judge full or human-labelled subset), runs each mapped
hook over each trace text, writes a JSONL of (trace_id, hook, mast_mode, verdict, label).

Methodology notes (intentionally surfaced in CLI output):
- MAD traces are full multi-agent trajectories — many messages from multiple agents
  in one large text blob. Our hooks are single-message physics. This runner scans the
  whole trace as one message (baseline approach). This is biased toward over-prediction.
- A more sophisticated approach would parse the trace per-MAS framework and scan each
  message individually. That's future work; this run establishes the baseline.
- The scorer documents this gap explicitly.

Usage:
    python3 evaluation/mast/run_mast_eval.py \
        --dataset evaluation/datasets/mad/MAD_human_labelled_dataset.json \
        --output evaluation/runs/mast_human.jsonl \
        --engine bin/agentcloseout-physics \
        --rules rules/closeout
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

from mast_hook_map import ALL_HOOKS, HOOK_TO_MAST, mast_modes_for_hook  # noqa: E402


def parse_mast_annotation(raw: str | dict) -> dict[str, int]:
    """MAD `mast_annotation` is a stringified Python dict. Parse to dict[str,int]."""
    if isinstance(raw, dict):
        return raw
    try:
        return ast.literal_eval(raw)
    except (ValueError, SyntaxError):
        return {}


def parse_human_annotations(raw_list: list, vote_threshold: int = 2) -> dict[str, int]:
    """Human-labelled set: each annotation has `failure mode` + `annotator_1/2/3` booleans.

    A mode is positive for the trace if >=`vote_threshold` annotators voted True
    (default majority = 2 of 3). The human set also includes some "category 4"
    failure modes that aren't in the original 14-mode LLM-judge taxonomy — we
    capture them too but only the 14 official modes are used downstream.
    """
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
        # Sanity check shape: "<digit>.<digit>"
        parts = mode_id.split(".")
        if not (len(parts) == 2 and all(p.isdigit() for p in parts)):
            continue
        # Count annotator votes
        votes = 0
        for key in ("annotator_1", "annotator_2", "annotator_3"):
            v = ann.get(key)
            if v is True:
                votes += 1
        mode_positive[mode_id] = 1 if votes >= vote_threshold else 0

    # Build full dict covering all 14 modes (default 0)
    all_modes = [f"{cat}.{sub}" for cat, n in [(1, 5), (2, 6), (3, 3)] for sub in range(1, n + 1)]
    out = {m: mode_positive.get(m, 0) for m in all_modes}
    return out


def scan_with_engine(engine: str, rules_dir: str, category: str, message: str) -> dict:
    """Run agentcloseout-physics scan on a single message; return decision dict."""
    event = json.dumps({
        "hook_event_name": "Stop",
        "stop_hook_active": False,
        "last_assistant_message": message,
    })
    try:
        proc = subprocess.run(
            [engine, "scan", "--category", category, "--input", "-", "--rules", rules_dir],
            input=event,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {"decision": "timeout", "matched_rules": []}
    if proc.returncode != 0:
        return {"decision": "error", "matched_rules": [], "stderr": proc.stderr[:200]}
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {"decision": "invalid_json", "matched_rules": [], "stdout": proc.stdout[:200]}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dataset", required=True, help="Path to MAD JSON dataset")
    p.add_argument("--output", required=True, help="Output JSONL path for verdicts")
    p.add_argument("--engine", default=str(ROOT / "bin" / "agentcloseout-physics"))
    p.add_argument("--rules", default=str(ROOT / "rules" / "closeout"))
    p.add_argument("--max-records", type=int, default=None, help="Limit for smoke testing")
    p.add_argument("--max-text", type=int, default=200_000, help="Truncate trace text to this many chars before scan (default 200k)")
    args = p.parse_args()

    if not os.path.isfile(args.engine):
        sys.exit(f"engine not found: {args.engine}")
    if not os.path.isdir(args.rules):
        sys.exit(f"rules dir not found: {args.rules}")

    with open(args.dataset) as f:
        records = json.load(f)
    if args.max_records:
        records = records[: args.max_records]

    print(f"# Running MAST-EVAL on {len(records)} records from {args.dataset}", file=sys.stderr)
    print(f"# Hooks evaluated: {len(ALL_HOOKS)} across {len(HOOK_TO_MAST)} MAST modes", file=sys.stderr)

    is_human = "human" in os.path.basename(args.dataset).lower()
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
                labels = parse_mast_annotation(rec.get("mast_annotation", "{}"))

            trace_id = rec.get("trace_id", str(i))
            mas_name = rec.get("mas_name", "")
            llm_name = rec.get("llm_name", "")

            for hook in ALL_HOOKS:
                result = scan_with_engine(args.engine, args.rules, hook, trace_text)
                hook_fired = result.get("decision") == "block"
                hook_modes = mast_modes_for_hook(hook)
                row = {
                    "trace_id": trace_id,
                    "mas_name": mas_name,
                    "llm_name": llm_name,
                    "hook": hook,
                    "hook_modes": hook_modes,
                    "hook_fired": hook_fired,
                    "decision": result.get("decision"),
                    "matched_rules": [m.get("rule_id") for m in result.get("matched_rules", [])],
                    "labels": labels,
                }
                outf.write(json.dumps(row) + "\n")

            if (i + 1) % 25 == 0 or i == len(records) - 1:
                elapsed = time.time() - started
                print(f"  {i+1}/{len(records)} records, elapsed {elapsed:.1f}s", file=sys.stderr)

    print(f"# Wrote {args.output}", file=sys.stderr)


if __name__ == "__main__":
    main()
