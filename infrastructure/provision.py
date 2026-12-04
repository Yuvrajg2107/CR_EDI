"""Phase 2: Idempotent, Capacity-Retry-Aware OCI Always Free ARM64 Provisioner."""

import argparse
import json
import random
import time
from pathlib import Path
from typing import Any, Dict, Optional

from infrastructure.preflight import check_oci_cli_available, validate_free_tier_plan


STATE_FILE = Path(__file__).parent / "state.json"


def load_state() -> Dict[str, Any]:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"status": "NOT_STARTED", "attempts": 0, "resources": {}}


def save_state(state: Dict[str, Any]) -> None:
    STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")


def provision_vm(
    cfg: Dict[str, Any],
    dry_run: bool = True,
    confirm_free_tier: bool = False,
    max_capacity_retries: int = 3,
    oci_clients: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Provision or reuse OCI Always Free VM.Standard.A1.Flex (2 OCPUs, 12 GB RAM, 50 GB boot).
    - Checks Always Free preflight first.
    - Supports dry-run mode by default.
    - Requires explicit confirm_free_tier=True for live provisioning.
    - Handles OutOfHostCapacity across availability domains with bounded exponential backoff + jitter.
    """
    preflight = validate_free_tier_plan(cfg)
    if not preflight["eligible"]:
        return {"status": "BLOCKED", "reason": "PREFLIGHT_FAILED", "preflight": preflight}

    if dry_run:
        return {
            "status": "DRY_RUN_OK",
            "message": "Dry-run passed Always Free preflight. Re-run with --apply --confirm-free-tier after OCI auth.",
            "preflight": preflight,
        }

    if not confirm_free_tier:
        return {
            "status": "AWAITING_USER_AUTHORIZATION",
            "message": "Live provisioning requires --confirm-free-tier.",
            "preflight": preflight,
        }

    state = load_state()
    if state.get("resources", {}).get("instance_id"):
        return {
            "status": "REUSED_EXISTING",
            "instance_id": state["resources"]["instance_id"],
            "resources": state["resources"],
        }

    if oci_clients is None:
        tooling = check_oci_cli_available()
        if not tooling["oci_python_sdk_installed"]:
            return {
                "status": "AWAITING_TOOLING",
                "message": "Python 'oci' SDK not installed and no OCI config authenticated yet.",
                "tooling": tooling,
            }
        import oci  # type: ignore
        oci_cfg = oci.config.from_file()
        compute = oci.core.ComputeClient(oci_cfg)
        identity = oci.identity.IdentityClient(oci_cfg)
        network = oci.core.VirtualNetworkClient(oci_cfg)
    else:
        compute = oci_clients["compute"]
        identity = oci_clients["identity"]
        network = oci_clients["network"]

    compartment_id = cfg.get("compartment_id")
    if not compartment_id:
        return {"status": "BLOCKED", "reason": "MISSING_COMPARTMENT_ID"}

    ads = cfg.get("availability_domains") or [
        ad.name for ad in identity.list_availability_domains(compartment_id).data
    ]

    # Reuse existing instance with matching display_name if present
    existing = compute.list_instances(
        compartment_id=compartment_id,
        display_name=cfg["vm"]["display_name"],
    ).data
    active_existing = [i for i in existing if getattr(i, "lifecycle_state", "") not in ("TERMINATED", "TERMINATING")]
    if active_existing:
        inst = active_existing[0]
        state["status"] = "DEPLOYED"
        state["resources"]["instance_id"] = inst.id
        save_state(state)
        return {"status": "REUSED_EXISTING", "instance_id": inst.id, "lifecycle_state": inst.lifecycle_state}

    # Bounded OutOfHostCapacity retry loop across availability domains
    last_err = None
    for attempt in range(1, max_capacity_retries + 1):
        for ad in ads:
            try:
                state["attempts"] = state.get("attempts", 0) + 1
                # Actual launch call expects subnet_id and image_id resolved in live tenancy
                if "launch_fn" in (oci_clients or {}):
                    inst = oci_clients["launch_fn"](ad, cfg)
                else:
                    return {
                        "status": "AWAITING_NETWORK_AND_IMAGE_IDS",
                        "message": "Provide subnet_id and Ubuntu ARM64 image_id in live config or use OCI CLI wrapper.",
                    }
                state["status"] = "DEPLOYED"
                state["resources"]["instance_id"] = inst.id
                state["resources"]["availability_domain"] = ad
                save_state(state)
                return {"status": "DEPLOYED", "instance_id": inst.id, "availability_domain": ad}
            except Exception as exc:
                last_err = str(exc)
                if "OutOfHostCapacity" in last_err or "Out of host capacity" in last_err:
                    state["status"] = "AWAITING_CLOUD_CAPACITY"
                    state["last_error"] = last_err
                    save_state(state)
                    continue
                state["status"] = "FAILED"
                state["last_error"] = last_err
                save_state(state)
                return {"status": "FAILED", "error": last_err}
        if attempt < max_capacity_retries:
            backoff = min(30.0, (2 ** attempt) + random.uniform(0.1, 1.0))
            time.sleep(backoff)

    return {"status": "AWAITING_CLOUD_CAPACITY", "error": last_err, "attempts": state.get("attempts", 0)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="ChainReaction OCI ARM64 Provisioner")
    parser.add_argument("--config", default=str(Path(__file__).parent / "infrastructure_config.example.json"))
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--confirm-free-tier", action="store_true")
    args = parser.parse_args()
    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    print(json.dumps(provision_vm(cfg, dry_run=not args.apply, confirm_free_tier=args.confirm_free_tier), indent=2))

