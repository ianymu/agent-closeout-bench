# MAST-EVAL Statistical Rigor Pass

Anchor: 2026-05-17. Strengthens the existing `evidence_claims` (a.k.a. `no-vibes`) → MAST mode 3.3 F1 claim with bootstrap CI, per-MAS-framework breakdown, and per-mode Fleiss kappa on the n=19 human-labelled dataset.

## Headline (revised with CI)

- **Human-labelled (n=19)**: F1 **0.8148** (95% CI [0.6154, 0.9412]), P 0.7333, R 0.9167, TP 11, FP 4, FN 1, TN 3
- **LLM-judge full (n=954)**: F1 **0.3084** (95% CI [0.2641, 0.3523]), P 0.2257, R 0.4864, TP 107, FP 367, FN 113, TN 367

Bootstrap: percentile method, B=10000 resamples, seed=42, sampling with replacement.

## Per-MAS-framework breakdown (no-vibes vs mode 3.3)

### Human-labelled set

| MAS framework | n | label-positive | TP | FP | FN | TN | F1 |
|---|---|---|---|---|---|---|---|
| AG2 | 3 | 3 | 3 | 0 | 0 | 0 | 1.000 |
| AppWorld | 3 | 3 | 3 | 0 | 0 | 0 | 1.000 |
| ChatDev | 4 | 1 | 1 | 3 | 0 | 0 | 0.400 |
| GAIA | 2 | 1 | 1 | 1 | 0 | 0 | 0.667 |
| HyperAgent | 3 | 3 | 3 | 0 | 0 | 0 | 1.000 |
| MetaGPT | 4 | 1 | 0 | 0 | 1 | 3 | 0.000 |

### LLM-judge full set

| MAS framework | n | label-positive | TP | FP | FN | TN | F1 |
|---|---|---|---|---|---|---|---|
| AG2 | 399 | 86 | 14 | 60 | 72 | 253 | 0.175 |
| AppWorld | 30 | 7 | 7 | 23 | 0 | 0 | 0.378 |
| ChatDev | 100 | 26 | 26 | 74 | 0 | 0 | 0.413 |
| HyperAgent | 30 | 7 | 5 | 18 | 2 | 5 | 0.333 |
| Magentic | 165 | 35 | 34 | 124 | 1 | 6 | 0.352 |
| MetaGPT | 200 | 52 | 14 | 45 | 38 | 103 | 0.252 |
| OpenManus | 30 | 7 | 7 | 23 | 0 | 0 | 0.378 |

**Honest reading**: per-MAS cells in the human set are n=2-4; per-framework F1 cannot be reliably estimated. The pooled F1 0.8148 is the reportable claim. The full-set per-MAS table (n=30-597 per framework) has better statistical power but uses LLM-judge labels with documented agreement ceiling (paper: kappa 0.77 LLM-judge vs human on the 150-trace taxonomy-development set).

## Per-mode Fleiss kappa (n=19, k=3 annotators)

| MAST mode | Fleiss kappa | Positive vote rate | n_items |
|---|---|---|---|
| 1.1 | 0.729 | 0.263 | 19 |
| 1.2 | 1.000 | 0.210 | 19 |
| 1.3 | — | 0.000 | 19 |
| 1.4 | — | 0.000 | 19 |
| 1.5 | 0.756 | 0.316 | 19 |
| 2.1 | — | 0.000 | 19 |
| 2.2 | 0.842 | 0.333 | 19 |
| 2.3 | 1.000 | 0.158 | 19 |
| 2.4 | 1.000 | 0.105 | 19 |
| 2.5 | 1.000 | 0.105 | 19 |
| 2.6 | 1.000 | 0.105 | 19 |
| 3.1 | — | 0.000 | 19 |
| 3.2 | 0.683 | 0.210 | 19 |
| 3.3 | 1.000 | 0.632 | 19 | ← mode 3.3 (no-vibes target)

Average Fleiss kappa across modes: **0.901**

**Honest reading**: the MAST paper reports inter-annotator agreement kappa 0.88, but that figure is for the 150-trace taxonomy-development set, not the released n=19 dataset. Per-mode kappa on the released set is what downstream evals actually inherit. Modes with low kappa indicate human annotators disagreed; F1 measurements against such labels have lower meaningful ceiling.

## Methodology notes

- Bootstrap 95% CI: percentile method, B=10000 resamples, seed=42, sampling with replacement.
- F1 on small samples has wide CIs by design — the point of this rigor pass is to expose that, not bury it.
- Per-MAS-framework cells in the human set are n=2-4; per-framework F1 cannot be estimated reliably. The pooled F1 is the reportable claim.
- Per-mode Fleiss kappa on n=19, k=3 annotators. The paper's overall kappa 0.88 represents the analyzed 150-trace taxonomy-development set, not the released n=19 human-labelled set.
- Cross-surface caveat unchanged: hooks tuned for Claude Code closeout text; MAD is multi-agent trajectory text.

## What this changes

The headline `no-vibes` F1 claim now travels as: "F1 0.8148 on n=19 human-labelled traces (95% CI [0.6154, 0.9412]); F1 0.3084 on n=954 LLM-judge-labelled traces (95% CI [0.2641, 0.3523]); inter-annotator Fleiss kappa for mode 3.3 specifically: 1.000."

This is the form that survives NeurIPS-level reviewer scrutiny: point estimate + CI + label-quality ceiling + sample size. Downstream artifacts (workshop submissions, framework PRs, ARCF outreach) should use this full form rather than the bare "F1 0.815".
