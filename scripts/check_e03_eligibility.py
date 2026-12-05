#!/usr/bin/env python3
"""Exercise all registered detector guards on synthetic window observations."""

import copy
import json

from e03_b01 import REGISTRATION, classify
from run_segments import require


def main():
    protocol = json.loads(REGISTRATION.read_bytes())
    rule = protocol["eligibility"]
    rows = [{
        "status": "verified", "tick": tick, "sampled": 64, "live_entities": 100,
        "descendant_births": 16, "viable_parent_catalogue": ["uptake"],
        "parent_categories": {"parent_nonviable": 13},
        "attempts_with_viable_parent_and_headroom": 2500, "invalid_attempts_with_headroom": 0,
        "viable_edits_with_headroom": 1249, "retained_gains_with_headroom": 49,
    } for tick in protocol["checkpoint_ticks"]]
    require(classify(rows, rule)["eligible"], "valid synthetic world did not qualify")
    changes = [
        (0, {"viable_parent_catalogue": []}, "reference_unobserved"),
        (0, {"viable_parent_catalogue": ["uptake", "emission"]}, "catalogue_exhausted_at_reference"),
        (1, {"viable_parent_catalogue": ["uptake", "emission"]}, "new_sentinel_observed"),
        (1, {"viable_parent_catalogue": []}, "reference_sentinel_unobserved"),
        (2, {"descendant_births": 15}, "reproduction_below_floor"),
        (2, {"parent_categories": {"parent_nonviable": 14}}, "coverage_below_floor"),
        (3, {"attempts_with_viable_parent_and_headroom": 2447}, "headroom_attempts_below_floor"),
        (3, {"retained_gains_with_headroom": 50}, "retained_gain_fraction_at_or_above_ceiling"),
        (3, {"viable_edits_with_headroom": 0}, "no_viable_edits"),
        (3, {"invalid_attempts_with_headroom": 2}, "destructive_minority_or_tie"),
        (4, {"status": "extinct"}, "extinct"),
        (4, {"status": "missing"}, "missing"),
    ]
    for index, patch, flag in changes:
        altered = copy.deepcopy(rows)
        altered[index].update(patch)
        decision = classify(altered, rule)
        require(not decision["eligible"] and flag in decision["violations_by_tick"][str(rows[index]["tick"])],
                f"eligibility fixture missed {flag}")
    print("Verified the E03 detector and 12 boundary cases.")


if __name__ == "__main__":
    main()
