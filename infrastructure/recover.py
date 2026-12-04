"""Phase 2 & 19: Inspect existing OCI resources and execute bounded recovery without duplicate provisioning."""

import json
from pathlib import Path
from typing import Any, Dict, Optional

from infrastructure.preflight import validate_free_tier_plan
from infrastructure.provision import load_state, save_state


def inspect_resources(oci_clients: Optional[Dict[str, Any]] = None, compartment_id: str = "") -> Dict[str, Any]:
    state = load_state()
    if oci_clients is None:
        return {
            "source": "local_manifest",
            "status": state.get("status", "NOT_STARTED"),
            "resources": state.get("resources", {}),
        }
    compute = oci_clients["compute"]
    instances = compute.list_instances(compartment_id=compartment_id).data
    return {
        "source": "oci_live",
        "instances": [
            {"id": i.id, "display_name": i.display_name, "shape": i.shape, "state": i.lifecycle_state}
            for i in instances
        ],
    }


def evaluate_and_recover(
    cfg: Dict[str, Any],
    lifecycle_state: str,
    oci_clients: Optional[Dict[str, Any]] = None,
    allow_replace: bool = False,
) -> Dict[str, Any]:
    """
    Bounded recovery controller:
    - Respects desired_state (STOPPED / PAUSED / MAINTENANCE -> never restarts).
    - Never creates duplicate instances or paid shapes.
    - Attempts start if unexpectedly STOPPED; only replaces if TERMINATED and allow_replace=True.
    """
    desired = str(cfg.get("desired_state", "STOPPED")).upper()
    if desired in ("STOPPED", "PAUSED", "MAINTENANCE"):
        return {"action": "NONE", "reason": f"Desired state is {desired}; respecting manual stop."}

    preflight = validate_free_tier_plan(cfg)
    if not preflight["eligible"]:
        return {"action": "BLOCKED", "reason": "FREE_TIER_PREFLIGHT_FAILED", "preflight": preflight}

    st = (lifecycle_state or "").upper()
    if st == "RUNNING":
        return {"action": "HEALTHY", "lifecycle_state": st}
    if st == "STOPPED":
        if oci_clients and "start_fn" in oci_clients:
            oci_clients["start_fn"]()
            return {"action": "RESTARTED_INSTANCE"}
        return {"action": "DRY_RUN_RESTART_NEEDED", "lifecycle_state": st}
    if st in ("TERMINATED", "TERMINATING", "MISSING"):
        if not allow_replace:
            return {"action": "AWAITING_USER_APPROVAL", "reason": "Instance terminated; replacement requires approval."}
        state = load_state()
        state["resources"].pop("instance_id", None)
        save_state(state)
        return {"action": "REPLACEMENT_ELIGIBLE"}

    return {"action": "WAIT", "lifecycle_state": st}

