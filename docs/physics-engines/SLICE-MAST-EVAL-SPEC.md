# SPEC: SLICE-MAST-EVAL — Empirical evaluation against the MAD dataset

Time anchor: 2026-05-17
Outer route: `/opussonnet` (or `/opusworkflow`)
Inner contract: workflow (empirical evaluation, no behavior change to hooks)
Branch: `physics-engines/slice-mast-eval`
Parent plan: `docs/physics-engines/PHYSICS_ENGINE_PLAN.md` (this slice is outside the original 8-slice numbering — labelled `MAST-EVAL` to avoid colliding with the as-yet-unstarted Slice 7 and Slice 8)
Sibling spec: `docs/physics-engines/SLICE-6-SPEC.md`

## 1. Problem Statement

The LDP README's MAST positioning section (shipped via waitdeadai/llm-dark-patterns#17) claims 10 of the 28 detector hooks map to specific MAST modes (Cemri et al., NeurIPS 2025, [arXiv:2503.13657](https://arxiv.org/abs/2503.13657)). The mapping is conceptual, **verified against `MAST/taxonomy_definitions_examples/definitions.txt`** but not against the actual MAD dataset (1000+ annotated traces).

Without empirical precision/recall numbers, the MAST mapping is a positioning claim, not a verified result. This slice closes that gap by:
- Downloading the MAD dataset from `huggingface.co/datasets/mcemri/MAD`
- Mapping each MAD failure-mode label to the corresponding hook (per the README table)
- Running each hook against the relevant MAD trace text
- Computing per-hook + per-MAST-mode precision/recall
- Publishing results at `evaluation/MAST-RESULTS.md` in `llm-dark-patterns`

This is the same playbook the existing `evaluation/RESULTS.md` follows for DarkBench (single-agent).

## 2. Research Claims

Primary claim after slice ships:
> The 28-hook llm-dark-patterns suite has measured precision/recall against the MAD dataset's 1000+ human-labelled and LLM-as-Judge-labelled multi-agent failure traces. The 10 MAST-mapped hooks are evaluated against the corresponding MAST modes; precision/recall numbers reported per mode and per hook.

Non-claims:
- This is NOT a benchmark of the entire 28-hook suite against single-agent failures. MAD is multi-agent only. Single-agent coverage is measured separately against DarkBench.
- This does NOT claim hook coverage of all 14 MAST modes — only the 10 hooks that conceptually map (per README table) are evaluated.
- The slice does NOT modify any hook behavior. It is empirical evaluation only.

## 3. Success Criteria

1. **MAD dataset downloaded** at a known local cache path (e.g. `evaluation/datasets/mad/`); verify with file count + checksum.
2. **Mapping script** at `evaluation/mast_hook_map.py` that returns, for each MAST mode (1.2, 1.3, 1.4, 1.5, 2.6, 3.1, 3.2, 3.3), the list of hook slugs that claim coverage.
3. **Evaluation runner** at `evaluation/run_mast_eval.py` that:
   - Iterates each MAD trace
   - Extracts agent text outputs (closeout messages, supervisor messages, worker messages — schema TBD by inspecting the JSON)
   - Runs each mapped hook against those outputs via `agentcloseout-physics scan` OR the bash hook fallback
   - Records hook verdict vs MAD label
4. **Scoring script** at `evaluation/score_mast_eval.py` that computes per-hook precision, recall, F1, and per-MAST-mode aggregates.
5. **Report at `evaluation/MAST-RESULTS.md`** in the `llm-dark-patterns` repo with:
   - Per-hook precision/recall/F1 vs MAD
   - Per-MAST-mode precision/recall/F1 aggregate
   - Cohen's Kappa or equivalent agreement metric where applicable
   - Known limitations (e.g. MAD's LLM-as-Judge labels have 0.77 Cohen's Kappa vs human; our scoring should respect that ceiling)
   - Vocabulary-distribution gap analysis (closeout text vs supervisor message text vs worker handoff text)
6. **README updates** in both repos cross-linking the empirical results.

Verify commands:
- `python3 evaluation/run_mast_eval.py --dataset evaluation/datasets/mad/MAD_human_labelled_dataset.json` → exits 0, writes per-trace verdict JSONL
- `python3 evaluation/score_mast_eval.py --verdicts evaluation/runs/mast_human.jsonl` → outputs precision/recall table
- `bash scripts/reproduce_local.sh` continues to pass with no regression (this slice does not change hook behavior)

## 4. Scope

### In scope
- MAD dataset download + local cache + checksum
- Hook→MAST mapping script
- Evaluation runner + scorer
- `evaluation/MAST-RESULTS.md` in `llm-dark-patterns`
- README cross-link updates in both repos
- One PR per repo (agent-closeout-bench has the runner; llm-dark-patterns has the report)

### Out of scope
- Any change to hook behavior, rule packs, fixtures, or Rust engine
- Single-agent (DarkBench) re-evaluation — that's a separate slice
- Slice 7 (minmaxing harness integration verification) — sibling slice
- Slice 8 (paper update) — depends on this slice's empirical numbers but is a separate ship

## 5. Agent-Native Estimate

- Estimate type: agent-native wall-clock
- Execution topology: local single lane
- Capacity evidence: workstation 16/32, ceiling 6
- Effective lanes: 1 of 6 (sequential by nature — download → map → run → score → report)
- Critical path: dataset download → schema inspection → mapping script → evaluation runner → scoring → report writing → 2 PRs
- agent_wall_clock: optimistic 4 hr / likely 1 day / pessimistic 2 days
- agent_hours: ~1 day
- human_touch_time: blocked/unknown — depends on whether the MAD JSON schema needs interpretation help
- calendar_blockers:
  - HuggingFace dataset download bandwidth (typically minutes for ~10MB)
  - Hook scan throughput against ~1000 traces — Rust binary on PATH should make this seconds-per-trace, not minutes
  - If LLM-as-Judge re-runs are required to expand the 1000 LLM-labelled traces to other modes, estimate type becomes **blocked/unknown** — operator must approve API billing before that path runs
- Confidence: medium. Downgrade reason: MAD's JSON schema is not pre-inspected — the runner shape may need 1-2 iterations once the actual structure is seen

## 6. Implementation Plan

### Task 1: Dataset download + schema inspection
DoD:
- [ ] `evaluation/datasets/mad/` directory created
- [ ] `MAD_human_labelled_dataset.json` and `MAD_full_dataset.json` downloaded (both files cited in MAST README)
- [ ] Checksum recorded in `evaluation/datasets/mad/CHECKSUMS.txt`
- [ ] JSON schema documented at `evaluation/datasets/mad/SCHEMA.md` (top-level keys, per-trace structure, MAST-mode label format, agent text field names)

### Task 2: Hook→MAST mapping script
DoD:
- [ ] `evaluation/mast_hook_map.py` returns a `dict[mast_mode_id, list[hook_slug]]` matching the README mapping table
- [ ] Unit test verifies the mapping is consistent with what the LDP README claims

### Task 3: Evaluation runner
DoD:
- [ ] `evaluation/run_mast_eval.py` accepts `--dataset` and `--output` flags
- [ ] For each MAD trace: extracts agent texts, runs mapped hooks, records (trace_id, hook_slug, mast_mode_id, hook_verdict, mad_label)
- [ ] Output JSONL at `evaluation/runs/mast_<dataset>.jsonl`
- [ ] Handles missing or malformed traces gracefully (logs + continues, doesn't crash)

### Task 4: Scorer
DoD:
- [ ] `evaluation/score_mast_eval.py` reads the verdicts JSONL
- [ ] Computes per-hook precision/recall/F1
- [ ] Computes per-MAST-mode aggregate
- [ ] Reports vocabulary-distribution warning where the hook's training vocabulary diverges from MAD trace vocabulary (similar to the DarkBench eval's documented gap)

### Task 5: Report writing
DoD:
- [ ] `evaluation/MAST-RESULTS.md` in llm-dark-patterns
- [ ] Numbers, methodology, limitations, reproducible end-to-end
- [ ] Tone matches `evaluation/RESULTS.md` (the existing DarkBench eval): honest, evidence-based, no overclaim

### Task 6: README cross-links + PRs
DoD:
- [ ] LDP README updated to link `MAST-RESULTS.md` and replace "not yet run" language with "see MAST-RESULTS.md for measured precision/recall"
- [ ] ACB README updated to link to the runner + LDP report
- [ ] PR opened on ACB for the runner + scorer + mapping script
- [ ] PR opened on LDP for the report + README cross-link
- [ ] PRs squash-merged when CI green (NO `--delete-branch` until sure no stacked dependents exist)

## 7. Verification

| Criterion | Method |
|---|---|
| C1 dataset downloaded | `ls evaluation/datasets/mad/*.json` + checksums |
| C2 schema documented | inspection of `SCHEMA.md` |
| C3 mapping consistent | `python3 evaluation/mast_hook_map.py --check` exits 0 |
| C4 evaluation runs end-to-end | `python3 evaluation/run_mast_eval.py --dataset ... --output ...` exits 0 |
| C5 scorer produces numbers | `python3 evaluation/score_mast_eval.py --verdicts ...` outputs P/R/F1 table |
| C6 report shipped | `evaluation/MAST-RESULTS.md` exists in llm-dark-patterns |
| C7 no behavior regression | `cargo test --manifest-path engine/Cargo.toml` + `bash scripts/acsp-conformance.sh` both pass on same hash as before |

`/verify` runs at end of Task 5 (report ready) and Task 6 (PR closeout). `/introspect` runs before Task 1 (pre-plan) and after Task 5 (post-implementation, before report ships).

## 8. Rollback

- Pre-PR: `git checkout main && git branch -D physics-engines/slice-mast-eval` undoes everything in ACB.
- LDP report: single-file revert via standard git path.
- Dataset cache: local-only artifacts under `evaluation/datasets/mad/`, never committed (added to `.gitignore`).

## 9. Risks

| Risk | Mitigation |
|---|---|
| MAD schema doesn't expose agent text in a form our hooks can scan | Task 1's schema inspection happens before the runner is written; if the schema is unworkable, slice scope shrinks to "schema notes + blocked closeout" |
| Hook coverage is much lower than the conceptual mapping claims | Honest reporting in `MAST-RESULTS.md`; LDP README gets updated to reflect actual numbers (which may be modest, similar to the DarkBench F1 0.163) |
| MAD's LLM-as-Judge labels (0.77 Cohen's Kappa) limit the achievable score ceiling | Section in `MAST-RESULTS.md` notes the label-quality ceiling; report human-labelled subset separately |
| The runner ends up wanting Python ML libraries we don't have | Keep the runner pure-stdlib + subprocess to `agentcloseout-physics` and bash hooks; no scikit-learn / pandas dependencies unless `pyproject.toml` already has them |

## 10. Sources

- MAST paper: [Cemri et al., NeurIPS 2025, arXiv:2503.13657](https://arxiv.org/abs/2503.13657)
- MAST repo: [multi-agent-systems-failure-taxonomy/MAST](https://github.com/multi-agent-systems-failure-taxonomy/MAST) (cloned and inspected during the deepresearch turn)
- MAD dataset: [huggingface.co/datasets/mcemri/MAD](https://huggingface.co/datasets/mcemri/MAD)
- Existing DarkBench eval (template for this slice): `evaluation/RESULTS.md` in llm-dark-patterns
- LDP MAST positioning PR: [waitdeadai/llm-dark-patterns#17](https://github.com/waitdeadai/llm-dark-patterns/pull/17)

## 11. After this slice

- Slice 8 (paper update) can cite measured MAST coverage, not just DarkBench
- The MAST anchor in the LDP README + restlessmachine page becomes load-bearing (currently positioning)
- Possible follow-up: extend coverage to more MAST modes by tuning the per-hook regex or adding new hooks for modes 2.4 (Information Withholding) and 2.5 (Ignored Other Agent's Input) which are currently uncovered
