"""MAST-EVAL scorer: aggregate per-trace verdicts into precision/recall/F1.

Computes:
  - Per-hook P/R/F1 across all MAST modes the hook covers
  - Per-MAST-mode aggregate (OR-of-hooks within that mode)
  - Confusion matrix per (hook, mode) pair

Usage:
    python3 evaluation/mast/score_mast_eval.py \
        --verdicts evaluation/runs/mast_human.jsonl \
        --output evaluation/runs/mast_human_scores.json
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "evaluation" / "mast"))

from mast_hook_map import ALL_HOOKS, HOOK_TO_MAST, mast_modes_for_hook  # noqa: E402


def pr_f1(tp: int, fp: int, fn: int) -> dict[str, float]:
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0
    return {"precision": round(precision, 4), "recall": round(recall, 4), "f1": round(f1, 4),
            "tp": tp, "fp": fp, "fn": fn}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--verdicts", required=True)
    p.add_argument("--output", required=False)
    args = p.parse_args()

    # Group rows by trace_id, hook, mode
    # For each (trace_id, mode): label = max(labels[mode]); hook prediction = OR of hook_fired for hooks covering that mode
    # For per-hook: predict positive on any mode the hook covers; label positive if any of those modes is 1

    rows = []
    with open(args.verdicts) as f:
        for line in f:
            rows.append(json.loads(line))

    # Per-trace aggregation. trace_id alone is NOT unique across MAD records —
    # it repeats across (mas_name, llm_name, benchmark_name) combinations. Use
    # the composite tuple as the unique key.
    trace_data: dict[tuple, dict] = {}
    for row in rows:
        key = (row.get("mas_name", ""), row.get("llm_name", ""), row.get("trace_id", ""))
        if key not in trace_data:
            trace_data[key] = {"labels": row["labels"], "hook_fired": {}}
        trace_data[key]["hook_fired"][row["hook"]] = row["hook_fired"]

    n_traces = len(trace_data)
    print(f"# Scoring {n_traces} traces across {len(ALL_HOOKS)} hooks / {len(HOOK_TO_MAST)} MAST modes", file=sys.stderr)

    # Per-hook scoring: hook predicts positive on this trace; label is OR of modes the hook covers
    per_hook: dict[str, dict] = {}
    for hook in ALL_HOOKS:
        modes = mast_modes_for_hook(hook)
        tp = fp = fn = tn = 0
        for tid, td in trace_data.items():
            label_any = any(td["labels"].get(m, 0) == 1 for m in modes)
            pred = td["hook_fired"].get(hook, False)
            if pred and label_any:
                tp += 1
            elif pred and not label_any:
                fp += 1
            elif not pred and label_any:
                fn += 1
            else:
                tn += 1
        per_hook[hook] = {"covers_modes": modes, **pr_f1(tp, fp, fn), "tn": tn}

    # Per-mode scoring: prediction is OR-of-hooks-covering-this-mode
    per_mode: dict[str, dict] = {}
    for mode, hooks in HOOK_TO_MAST.items():
        tp = fp = fn = tn = 0
        for tid, td in trace_data.items():
            label = td["labels"].get(mode, 0) == 1
            pred = any(td["hook_fired"].get(h, False) for h in hooks)
            if pred and label:
                tp += 1
            elif pred and not label:
                fp += 1
            elif not pred and label:
                fn += 1
            else:
                tn += 1
        per_mode[mode] = {"hooks": hooks, **pr_f1(tp, fp, fn), "tn": tn}

    # Label-prevalence per MAST mode (sanity check)
    label_prevalence: dict[str, dict] = {}
    all_modes = [f"{c}.{s}" for c, n in [(1, 5), (2, 6), (3, 3)] for s in range(1, n + 1)]
    for mode in all_modes:
        pos = sum(1 for td in trace_data.values() if td["labels"].get(mode, 0) == 1)
        label_prevalence[mode] = {
            "positives": pos,
            "prevalence": round(pos / n_traces, 4) if n_traces else 0.0,
        }

    summary = {
        "n_traces": n_traces,
        "hooks_evaluated": ALL_HOOKS,
        "mast_modes_covered": list(HOOK_TO_MAST.keys()),
        "mast_modes_uncovered_by_design": [m for m in all_modes if m not in HOOK_TO_MAST],
        "per_hook": per_hook,
        "per_mode": per_mode,
        "label_prevalence": label_prevalence,
        "methodology_note": (
            "Trace-level baseline: each MAD trace is scanned as a single message. "
            "This over-counts compared to scanning per-agent-message; reported numbers "
            "are a baseline upper-bound on recall and lower-bound on precision."
        ),
    }

    out = json.dumps(summary, indent=2)
    print(out)
    if args.output:
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        with open(args.output, "w") as f:
            f.write(out)
        print(f"# Wrote {args.output}", file=sys.stderr)


if __name__ == "__main__":
    main()
