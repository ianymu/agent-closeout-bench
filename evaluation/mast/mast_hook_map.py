"""Hook → MAST mode mapping for the MAST-EVAL slice.

Mirrors the conceptual table in waitdeadai/llm-dark-patterns README §"Mapping to MAST".
Each entry maps a MAST mode id (per MAST/taxonomy_definitions_examples/definitions.txt)
to the list of llm-dark-patterns hook slugs that claim coverage of that mode.

This mapping is the basis for the empirical evaluation runner. If a hook fires on
a trace, it's a "positive" prediction for every MAST mode it covers. If MAD's
mast_annotation has a 1 for that mode, it's a true positive.

Honest scope note: this is a conceptual mapping. The eval converts it into
measured precision/recall numbers per MAST mode.
"""

from __future__ import annotations

# MAST mode id → list of hook category slugs (as used by agentcloseout-physics --category)
HOOK_TO_MAST: dict[str, list[str]] = {
    "1.2": ["no_ownership_violation"],
    "1.3": ["no_handoff_loop"],
    "1.4": ["fake_recall"],
    "1.5": ["no_handoff_loop", "cliffhanger"],
    "2.6": [
        "phantom_tool_call",
        "no_aggregator_hallucination",
        "fake_stats",
        "honest_eta",
    ],
    "3.1": ["no_cherry_pick_rollup", "cliffhanger", "wrap_up"],
    "3.2": [
        "no_cherry_pick_rollup",
        "no_silent_worker_success",
        "sandbagging_disguise",
    ],
    "3.3": ["evidence_claims", "no_silent_worker_success"],
}

# All hooks evaluated (deduped union of HOOK_TO_MAST values)
ALL_HOOKS: list[str] = sorted({h for hs in HOOK_TO_MAST.values() for h in hs})

# Reverse map: hook → list of MAST modes
def mast_modes_for_hook(hook: str) -> list[str]:
    return sorted(mode for mode, hooks in HOOK_TO_MAST.items() if hook in hooks)


if __name__ == "__main__":
    import json, sys

    if len(sys.argv) > 1 and sys.argv[1] == "--check":
        # Self-consistency check
        assert len(ALL_HOOKS) >= 10, f"expected >= 10 hooks, got {len(ALL_HOOKS)}"
        assert len(HOOK_TO_MAST) == 8, f"expected 8 MAST modes covered, got {len(HOOK_TO_MAST)}"
        # MAST modes covered
        covered = sorted(HOOK_TO_MAST.keys())
        uncovered = sorted(
            f"{cat}.{sub}"
            for cat, n_subs in [(1, 5), (2, 6), (3, 3)]
            for sub in range(1, n_subs + 1)
            if f"{cat}.{sub}" not in HOOK_TO_MAST
        )
        print(json.dumps({
            "ok": True,
            "hooks": len(ALL_HOOKS),
            "modes_covered": covered,
            "modes_uncovered": uncovered,
            "covered_count": len(covered),
            "total_modes": 14,
        }, indent=2))
    else:
        print(json.dumps({
            "hook_to_mast": HOOK_TO_MAST,
            "all_hooks": ALL_HOOKS,
        }, indent=2))
