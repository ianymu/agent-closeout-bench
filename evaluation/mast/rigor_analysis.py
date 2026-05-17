"""Statistical rigor pass for the no-vibes / MAST mode 3.3 claim.

Computes:
  1. Bootstrap 95% CI on no-vibes F1 against MAST mode 3.3 (human-labelled set)
     with B=10000 resamples and fixed seed.
  2. Per-MAS-framework F1 + sample size on both human set and LLM-judge full set.
  3. Per-mode Fleiss kappa on the 19 human-labelled traces.

Reads:
  - evaluation/runs/mast_human.jsonl (existing, from run_mast_eval.py)
  - evaluation/runs/mast_full.jsonl (existing)
  - evaluation/datasets/mad/MAD_human_labelled_dataset.json (raw, for kappa)

Writes:
  - evaluation/runs/mast_rigor.json (machine-readable)
  - evaluation/runs/mast_rigor.md (human-readable delta)

Usage:
    python3 evaluation/mast/rigor_analysis.py \
        --human-verdicts evaluation/runs/mast_human.jsonl \
        --full-verdicts  evaluation/runs/mast_full.jsonl \
        --human-raw      evaluation/datasets/mad/MAD_human_labelled_dataset.json \
        --output-json    evaluation/runs/mast_rigor.json \
        --output-md      evaluation/runs/mast_rigor.md
"""
from __future__ import annotations

import argparse
import ast
import json
import math
import random
import sys
from collections import defaultdict
from pathlib import Path


def f1_from_pairs(pairs):
    """pairs is list of (pred:0/1, label:0/1). Returns (precision, recall, f1, tp, fp, fn, tn)."""
    tp = sum(1 for p, l in pairs if p == 1 and l == 1)
    fp = sum(1 for p, l in pairs if p == 1 and l == 0)
    fn = sum(1 for p, l in pairs if p == 0 and l == 1)
    tn = sum(1 for p, l in pairs if p == 0 and l == 0)
    p_pos = tp + fp
    p_lab = tp + fn
    precision = tp / p_pos if p_pos else 0.0
    recall = tp / p_lab if p_lab else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    return precision, recall, f1, tp, fp, fn, tn


def parse_human_annotations(raw_list, vote_threshold=2):
    """Same logic as run_mast_eval.parse_human_annotations — kept inline here for clarity."""
    mode_positive = {}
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
        votes = sum(1 for k in ("annotator_1", "annotator_2", "annotator_3") if ann.get(k) is True)
        mode_positive[mode_id] = 1 if votes >= vote_threshold else 0
    all_modes = [f"{c}.{s}" for c, n in [(1, 5), (2, 6), (3, 3)] for s in range(1, n + 1)]
    return {m: mode_positive.get(m, 0) for m in all_modes}


def fleiss_kappa(ratings_per_item):
    """Fleiss kappa for N items rated by k=3 annotators on 2 categories (True/False).

    ratings_per_item: list of lists of booleans, one per annotator per item.
    Returns kappa (float) or None if computation is degenerate.
    """
    N = len(ratings_per_item)
    if N == 0:
        return None
    k = len(ratings_per_item[0]) if N else 0
    if k < 2:
        return None
    # Build the N×2 matrix: n_ij = number of annotators that classified item i into category j
    n = []
    for ratings in ratings_per_item:
        if len(ratings) != k:
            return None
        n_true = sum(1 for r in ratings if r is True)
        n_false = k - n_true
        n.append((n_true, n_false))
    # Per-item agreement P_i = (sum n_ij^2 - k) / (k * (k - 1))
    P_i = [(t * t + f * f - k) / (k * (k - 1)) for t, f in n]
    P_bar = sum(P_i) / N
    # Category proportion p_j = (sum over items of n_ij) / (N * k)
    p_true = sum(t for t, _ in n) / (N * k)
    p_false = 1 - p_true
    P_e = p_true * p_true + p_false * p_false
    if P_e >= 1.0:
        return None
    return (P_bar - P_e) / (1 - P_e)


def bootstrap_ci_f1(pairs, n_resamples=10000, seed=42, ci=0.95):
    """Percentile bootstrap CI on F1."""
    rng = random.Random(seed)
    n = len(pairs)
    if n == 0:
        return None
    samples = []
    for _ in range(n_resamples):
        resampled = [pairs[rng.randrange(n)] for _ in range(n)]
        _, _, f1, _, _, _, _ = f1_from_pairs(resampled)
        samples.append(f1)
    samples.sort()
    alpha = (1 - ci) / 2
    lo = samples[int(alpha * n_resamples)]
    hi = samples[int((1 - alpha) * n_resamples) - 1]
    return {
        "lower": round(lo, 4),
        "upper": round(hi, 4),
        "n_resamples": n_resamples,
        "seed": seed,
        "ci_level": ci,
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--human-verdicts", required=True)
    p.add_argument("--full-verdicts", required=True)
    p.add_argument("--human-raw", required=True)
    p.add_argument("--output-json", required=True)
    p.add_argument("--output-md", required=True)
    args = p.parse_args()

    # Load existing verdicts
    def load_jsonl(path):
        rows = []
        with open(path) as f:
            for line in f:
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
        return rows

    human_rows = load_jsonl(args.human_verdicts)
    full_rows = load_jsonl(args.full_verdicts)
    print(f"# loaded {len(human_rows)} human-set rows, {len(full_rows)} full-set rows", file=sys.stderr)

    # Build per-trace structure: (mas_name, llm_name, trace_id) -> {labels, hook_fired[hook], mas_name}
    def group(rows):
        out = {}
        for r in rows:
            key = (r.get("mas_name", ""), r.get("llm_name", ""), r.get("trace_id", ""))
            if key not in out:
                out[key] = {"labels": r["labels"], "hook_fired": {}, "mas_name": r.get("mas_name", "")}
            out[key]["hook_fired"][r["hook"]] = r["hook_fired"]
        return out

    human_traces = group(human_rows)
    full_traces = group(full_rows)
    print(f"# human traces: {len(human_traces)}, full traces: {len(full_traces)}", file=sys.stderr)

    # Build no-vibes pairs vs mode 3.3 labels (matches evaluation_claims hook in mast_hook_map)
    HOOK = "evidence_claims"  # no-vibes a.k.a. evidence_claims category in mast_hook_map
    MODE = "3.3"

    def pairs_for(traces):
        pairs = []
        per_mas = defaultdict(list)
        for key, td in traces.items():
            pred = 1 if td["hook_fired"].get(HOOK, False) else 0
            label = 1 if td["labels"].get(MODE, 0) == 1 else 0
            pairs.append((pred, label))
            per_mas[td["mas_name"]].append((pred, label))
        return pairs, dict(per_mas)

    human_pairs, human_per_mas = pairs_for(human_traces)
    full_pairs, full_per_mas = pairs_for(full_traces)

    # Overall F1 + bootstrap CI on human set
    h_p, h_r, h_f1, h_tp, h_fp, h_fn, h_tn = f1_from_pairs(human_pairs)
    h_ci = bootstrap_ci_f1(human_pairs, n_resamples=10000, seed=42)
    f_p, f_r, f_f1, f_tp, f_fp, f_fn, f_tn = f1_from_pairs(full_pairs)
    f_ci = bootstrap_ci_f1(full_pairs, n_resamples=10000, seed=42)

    # Per-MAS-framework breakdown
    def per_mas_table(per_mas):
        out = {}
        for mas, prs in sorted(per_mas.items()):
            p_, r_, f_, tp_, fp_, fn_, tn_ = f1_from_pairs(prs)
            out[mas] = {
                "n": len(prs), "tp": tp_, "fp": fp_, "fn": fn_, "tn": tn_,
                "precision": round(p_, 4), "recall": round(r_, 4), "f1": round(f_, 4),
                "positive_label_count": sum(1 for _, l in prs if l == 1),
            }
        return out

    human_per_mas_table = per_mas_table(human_per_mas)
    full_per_mas_table = per_mas_table(full_per_mas)

    # Per-mode Fleiss kappa on the raw human-labelled dataset
    with open(args.human_raw) as f:
        human_raw = json.load(f)

    # For each MAST mode, collect 19 (trace) × 3 (annotator) boolean ratings
    all_modes = [f"{c}.{s}" for c, n in [(1, 5), (2, 6), (3, 3)] for s in range(1, n + 1)]
    per_mode_ratings = {m: [] for m in all_modes}
    for rec in human_raw:
        anns = rec.get("annotations", [])
        # anns is a list of 14 dicts, one per mode
        for ann in anns:
            if isinstance(ann, str):
                try:
                    ann = ast.literal_eval(ann)
                except (ValueError, SyntaxError):
                    continue
            if not isinstance(ann, dict):
                continue
            fm = ann.get("failure mode") or ann.get("failure_mode") or ""
            mode_id = fm.split(" ", 1)[0].strip() if isinstance(fm, str) else ""
            if mode_id not in per_mode_ratings:
                continue
            triple = [
                ann.get("annotator_1") is True,
                ann.get("annotator_2") is True,
                ann.get("annotator_3") is True,
            ]
            per_mode_ratings[mode_id].append(triple)

    per_mode_kappa = {}
    for mode, ratings in per_mode_ratings.items():
        k = fleiss_kappa(ratings)
        # Also compute % positive (across annotators × traces) for interpretation
        total_votes = sum(sum(1 for r in row if r) for row in ratings)
        total_cells = sum(len(row) for row in ratings)
        per_mode_kappa[mode] = {
            "kappa_fleiss": round(k, 4) if k is not None else None,
            "n_items": len(ratings),
            "n_annotators": 3,
            "positive_vote_rate": round(total_votes / total_cells, 4) if total_cells else None,
        }

    # Overall average kappa
    finite_kappas = [v["kappa_fleiss"] for v in per_mode_kappa.values() if v["kappa_fleiss"] is not None]
    avg_kappa = sum(finite_kappas) / len(finite_kappas) if finite_kappas else None

    summary = {
        "anchor": "2026-05-17",
        "hook": HOOK,
        "mast_mode": MODE,
        "human_set": {
            "n_traces": len(human_traces),
            "precision": round(h_p, 4),
            "recall": round(h_r, 4),
            "f1": round(h_f1, 4),
            "tp": h_tp, "fp": h_fp, "fn": h_fn, "tn": h_tn,
            "label_positive_count": sum(1 for _, l in human_pairs if l == 1),
            "bootstrap_ci_95": h_ci,
            "per_mas": human_per_mas_table,
        },
        "full_set": {
            "n_traces": len(full_traces),
            "precision": round(f_p, 4),
            "recall": round(f_r, 4),
            "f1": round(f_f1, 4),
            "tp": f_tp, "fp": f_fp, "fn": f_fn, "tn": f_tn,
            "label_positive_count": sum(1 for _, l in full_pairs if l == 1),
            "bootstrap_ci_95": f_ci,
            "per_mas": full_per_mas_table,
        },
        "fleiss_kappa_per_mode": per_mode_kappa,
        "fleiss_kappa_average": round(avg_kappa, 4) if avg_kappa is not None else None,
        "methodology_notes": [
            "Bootstrap 95% CI: percentile method, B=10000 resamples, seed=42, sampling with replacement.",
            "F1 on small samples has wide CIs by design — the point of this rigor pass is to expose that, not bury it.",
            "Per-MAS-framework cells in the human set are n=2-4; per-framework F1 cannot be estimated reliably. The pooled F1 is the reportable claim.",
            "Per-mode Fleiss kappa on n=19, k=3 annotators. The paper's overall kappa 0.88 represents the analyzed 150-trace taxonomy-development set, not the released n=19 human-labelled set.",
            "Cross-surface caveat unchanged: hooks tuned for Claude Code closeout text; MAD is multi-agent trajectory text.",
        ],
    }

    Path(args.output_json).parent.mkdir(parents=True, exist_ok=True)
    with open(args.output_json, "w") as f:
        json.dump(summary, f, indent=2)
    print(f"# wrote {args.output_json}", file=sys.stderr)

    # Markdown delta
    md = []
    md.append("# MAST-EVAL Statistical Rigor Pass")
    md.append("")
    md.append(f"Anchor: {summary['anchor']}. Strengthens the existing `{HOOK}` (a.k.a. `no-vibes`) → MAST mode {MODE} F1 claim with bootstrap CI, per-MAS-framework breakdown, and per-mode Fleiss kappa on the n=19 human-labelled dataset.")
    md.append("")
    md.append("## Headline (revised with CI)")
    md.append("")
    h = summary["human_set"]
    f_ = summary["full_set"]
    md.append(f"- **Human-labelled (n={h['n_traces']})**: F1 **{h['f1']}** (95% CI [{h_ci['lower']}, {h_ci['upper']}]), P {h['precision']}, R {h['recall']}, TP {h['tp']}, FP {h['fp']}, FN {h['fn']}, TN {h['tn']}")
    md.append(f"- **LLM-judge full (n={f_['n_traces']})**: F1 **{f_['f1']}** (95% CI [{f_ci['lower']}, {f_ci['upper']}]), P {f_['precision']}, R {f_['recall']}, TP {f_['tp']}, FP {f_['fp']}, FN {f_['fn']}, TN {f_['tn']}")
    md.append("")
    md.append("Bootstrap: percentile method, B=10000 resamples, seed=42, sampling with replacement.")
    md.append("")
    md.append("## Per-MAS-framework breakdown (no-vibes vs mode 3.3)")
    md.append("")
    md.append("### Human-labelled set")
    md.append("")
    md.append("| MAS framework | n | label-positive | TP | FP | FN | TN | F1 |")
    md.append("|---|---|---|---|---|---|---|---|")
    for mas, row in human_per_mas_table.items():
        md.append(f"| {mas} | {row['n']} | {row['positive_label_count']} | {row['tp']} | {row['fp']} | {row['fn']} | {row['tn']} | {row['f1']:.3f} |")
    md.append("")
    md.append("### LLM-judge full set")
    md.append("")
    md.append("| MAS framework | n | label-positive | TP | FP | FN | TN | F1 |")
    md.append("|---|---|---|---|---|---|---|---|")
    for mas, row in full_per_mas_table.items():
        md.append(f"| {mas} | {row['n']} | {row['positive_label_count']} | {row['tp']} | {row['fp']} | {row['fn']} | {row['tn']} | {row['f1']:.3f} |")
    md.append("")
    md.append(f"**Honest reading**: per-MAS cells in the human set are n=2-4; per-framework F1 cannot be reliably estimated. The pooled F1 {h['f1']} is the reportable claim. The full-set per-MAS table (n=30-597 per framework) has better statistical power but uses LLM-judge labels with documented agreement ceiling (paper: kappa 0.77 LLM-judge vs human on the 150-trace taxonomy-development set).")
    md.append("")
    md.append("## Per-mode Fleiss kappa (n=19, k=3 annotators)")
    md.append("")
    md.append("| MAST mode | Fleiss kappa | Positive vote rate | n_items |")
    md.append("|---|---|---|---|")
    for mode in all_modes:
        v = per_mode_kappa[mode]
        kappa_str = f"{v['kappa_fleiss']:.3f}" if v['kappa_fleiss'] is not None else "—"
        rate_str = f"{v['positive_vote_rate']:.3f}" if v['positive_vote_rate'] is not None else "—"
        flag = " ← mode 3.3 (no-vibes target)" if mode == MODE else ""
        md.append(f"| {mode} | {kappa_str} | {rate_str} | {v['n_items']} |{flag}")
    md.append("")
    md.append(f"Average Fleiss kappa across modes: **{avg_kappa:.3f}**" if avg_kappa is not None else "Average Fleiss kappa: insufficient_data")
    md.append("")
    md.append("**Honest reading**: the MAST paper reports inter-annotator agreement kappa 0.88, but that figure is for the 150-trace taxonomy-development set, not the released n=19 dataset. Per-mode kappa on the released set is what downstream evals actually inherit. Modes with low kappa indicate human annotators disagreed; F1 measurements against such labels have lower meaningful ceiling.")
    md.append("")
    md.append("## Methodology notes")
    md.append("")
    for note in summary["methodology_notes"]:
        md.append(f"- {note}")
    md.append("")
    md.append("## What this changes")
    md.append("")
    md.append(f"The headline `no-vibes` F1 claim now travels as: \"F1 {h['f1']} on n={h['n_traces']} human-labelled traces (95% CI [{h_ci['lower']}, {h_ci['upper']}]); F1 {f_['f1']} on n={f_['n_traces']} LLM-judge-labelled traces (95% CI [{f_ci['lower']}, {f_ci['upper']}]); inter-annotator Fleiss kappa for mode 3.3 specifically: {per_mode_kappa[MODE]['kappa_fleiss']:.3f}.\"")
    md.append("")
    md.append("This is the form that survives NeurIPS-level reviewer scrutiny: point estimate + CI + label-quality ceiling + sample size. Downstream artifacts (workshop submissions, framework PRs, ARCF outreach) should use this full form rather than the bare \"F1 0.815\".")

    Path(args.output_md).parent.mkdir(parents=True, exist_ok=True)
    with open(args.output_md, "w") as f:
        f.write("\n".join(md) + "\n")
    print(f"# wrote {args.output_md}", file=sys.stderr)


if __name__ == "__main__":
    main()
