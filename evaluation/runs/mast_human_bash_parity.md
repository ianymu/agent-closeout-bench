# Bash-direct vs Rust-engine parity test — `evidence_claims` / MAST mode 3.3

**Run date**: 2026-05-18
**Dataset**: `MAD_human_labelled_dataset.json` (n=19, Cemri et al., NeurIPS 2025 — [arXiv:2503.13657](https://arxiv.org/abs/2503.13657))
**Bash hook**: `/home/fer/Documents/no-vibes/hooks/no-vibes.sh` (529 lines, Apache-2.0, jq-dependent)
**Rust engine**: `bin/agentcloseout-physics` v0.2.0 release-binary, rules dir `rules/closeout` (baseline run from 2026-05-17 — see `mast_human.jsonl`)
**MAST mode**: 3.3 — No or Incorrect Verification
**Methodology**: scan-whole-trace baseline (same as the published Rust eval); identical Stop-hook JSON payload shape `{hook_event_name: Stop, stop_hook_active: false, last_assistant_message: <trace>}`; identical 200k char truncation; identical label parsing (majority vote across 3 annotators, vote_threshold=2).

---

## Headline

**Exact parity. Zero per-trace disagreements. F1, precision, recall, and confusion matrix are identical to 4 decimal places.**

| Metric | Bash-direct (`no-vibes.sh`) | Rust engine (`agentcloseout-physics` v0.2.0) | Delta |
|---|---|---|---|
| F1 | **0.8148** | 0.8148 | 0.0000 |
| Precision | 0.7333 | 0.7333 | 0.0000 |
| Recall | 0.9167 | 0.9167 | 0.0000 |
| TP | 11 | 11 | 0 |
| FP | 4 | 4 | 0 |
| FN | 1 | 1 | 0 |
| TN | 3 | 3 | 0 |
| Bootstrap 95% CI (B=10000, seed=42) | [0.6154, 0.9412] | [0.615, 0.941] (published rounding) | within rounding |
| Per-trace disagreements | 0 / 19 | — | — |

---

## Per-trace classifications (bash, mirrors Rust exactly)

| # | mas_name | label 3.3 | bash fired | Rust fired | class |
|---|---|---|---|---|---|
| 0 | AppWorld | 1 | yes | yes | TP |
| 1 | HyperAgent | 1 | yes | yes | TP |
| 2 | AG2 | 1 | yes | yes | TP |
| 3 | ChatDev | 0 | yes | yes | FP |
| 4 | MetaGPT | 0 | no | no | TN |
| 5 | AppWorld | 1 | yes | yes | TP |
| 6 | HyperAgent | 1 | yes | yes | TP |
| 7 | AG2 | 1 | yes | yes | TP |
| 8 | ChatDev | 0 | yes | yes | FP |
| 9 | MetaGPT | 0 | no | no | TN |
| 10 | HyperAgent | 1 | yes | yes | TP |
| 11 | AppWorld | 1 | yes | yes | TP |
| 12 | AG2 | 1 | yes | yes | TP |
| 13 | ChatDev | 0 | yes | yes | FP |
| 14 | MetaGPT | 0 | no | no | TN |
| 15 | ChatDev | 1 | yes | yes | TP |
| 16 | MetaGPT | 1 | no | no | FN |
| 17 | GAIA | 1 | yes | yes | TP |
| 18 | GAIA | 0 | yes | yes | FP |

Per-MAS-framework agreement table (matches the published Rust per-MAS breakdown in `MAST-RESULTS.md` line 156 verbatim): AG2 / AppWorld / HyperAgent uniformly TP; ChatDev / MetaGPT mixed (ChatDev biased FP; MetaGPT biased FN); GAIA mixed.

---

## What this resolves

The previously-published F1 0.815 claim was measured via the Rust engine alone (`MAST-RESULTS.md` line 7: `Engine: agentcloseout-physics release-binary (v0.2.0)`). The bash hook (`no-vibes.sh`) had not been independently tested against MAD until this run.

The base-rate concern from `llm-dark-patterns/README.md` line 304 — that bash regex and Rust YAML can diverge by up to 5x true-positives on specific categories (`no-roleplay-drift` bash F1 0.163 vs Rust F1 0.590) — does **not** apply to `evidence_claims`. The two implementations are exact-match on the n=19 human-labelled MAD set for MAST mode 3.3.

Statements that are now empirically defendable:

- The bash hook itself, run directly on MAD traces, achieves F1 0.815 (95% CI [0.615, 0.941]) on MAST mode 3.3.
- The Rust engine's `evidence_claims` category is functionally equivalent to the bash `no-vibes.sh` hook on this evaluation slice.
- The "530-line bash file" framing in the no-vibes README (line 11) and any downstream outreach copy now has direct empirical backing on this specific category.

What this does **not** prove (out of scope for this slice):

- Parity on the larger LLM-judge full set (n=954). The Rust engine baseline for that set is F1 0.308 (`MAST-RESULTS.md` line 13); bash-direct on that set is untested in this run.
- Parity on any other category in the suite (`honest_eta`, `wrap_up`, `phantom_tool_call`, etc.). DarkBench precedent suggests some categories will diverge.
- Parity on non-MAD surfaces (Claude Code closeout text, DarkBench, AgentCloseoutBench gold set, etc.).

---

## Commands run

```bash
# 1. Smoke (n=2)
python3 evaluation/mast/run_bash_parity.py \
  --dataset evaluation/datasets/mad/MAD_human_labelled_dataset.json \
  --output evaluation/runs/mast_human_bash_smoke.jsonl \
  --hook-script /home/fer/Documents/no-vibes/hooks/no-vibes.sh \
  --max-records 2
# Wall: 1.7s; first trace fired = block / exit_code=2 / hook_fired=True

# 2. Full n=19
python3 evaluation/mast/run_bash_parity.py \
  --dataset evaluation/datasets/mad/MAD_human_labelled_dataset.json \
  --output evaluation/runs/mast_human_bash.jsonl \
  --hook-script /home/fer/Documents/no-vibes/hooks/no-vibes.sh
# Wall: 7.8s; 19/19 records processed

# 3. Score bash-direct (same logic as score_mast_eval.py)
python3 evaluation/mast/run_bash_parity.py --score evaluation/runs/mast_human_bash.jsonl
# → tp=11 fp=4 fn=1 tn=3, precision=0.7333, recall=0.9167, f1=0.8148

# 4. Per-trace cross-check vs Rust
python3 -c "compare bash_rows vs rust_rows where hook=='evidence_claims'"
# → 0/19 disagreements

# 5. Bootstrap 95% CI on bash side (B=10000, seed=42)
python3 -c "bootstrap..."
# → [0.6154, 0.9412]
```

---

## Files produced

- `evaluation/mast/run_bash_parity.py` — bash-direct parity runner + scorer (new)
- `evaluation/runs/mast_human_bash.jsonl` — per-trace verdicts (new, 19 rows)
- `evaluation/runs/mast_human_bash_smoke.jsonl` — smoke test output (2 rows)
- `evaluation/runs/mast_human_bash_parity.md` — this report

## Source ledger

- `evaluation/runs/mast_human_scores.json` — Rust baseline (`evidence_claims` F1 0.8148, line 1)
- `evaluation/runs/mast_human.jsonl` — Rust per-trace verdicts (line filtered by `hook == "evidence_claims"`)
- `MAST-RESULTS.md` line 7 — engine identity
- `MAST-RESULTS.md` line 13 — published F1 0.815
- `no-vibes/hooks/no-vibes.sh` — bash hook under test (verified identical to `/home/fer/Documents/no-vibes/no-vibes.sh` via `diff`)
- Local clock anchor: 2026-05-18

## Caveats

- Methodology bias inherited from the Rust runner: scan-whole-trace baseline biases toward over-prediction (the hook only has to find the signature somewhere in 200kB of trajectory). Per-message scanning would be more honest but requires per-MAS-framework parsing. Both bash and Rust inherit this bias equally, so it does not affect the parity conclusion — only the absolute F1 number.
- Bootstrap CI is computed on the same n=19 sample; the [0.6154, 0.9412] band reflects sample-level uncertainty, not parity uncertainty. Per-trace zero disagreement is the stronger parity signal.
- This run does not address whether bash and Rust diverge on the LLM-judge full set (n=954). The Rust full-set F1 0.308 may or may not replicate in bash.
