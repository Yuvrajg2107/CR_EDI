"""Phase 1: Oracle Cloud Always Free Preflight & Zero-Cost Eligibility Validator."""

import json
from pathlib import Path
from typing import Any, Dict, List


ALLOWED_FREE_SHAPES = {"VM.Standard.A1.Flex", "VM.Standard.E2.1.Micro"}


def validate_free_tier_plan(cfg: Dict[str, Any], existing_ocpus: float = 0.0, existing_ram_gb: float = 0.0, existing_storage_gb: float = 0.0) -> Dict[str, Any]:
    """
    Verify proposed OCI VM stays strictly within Always Free limits for a 31-day (744h) month
    and rejects any paid shapes or unauthorized spending.
    """
    blockers: List[str] = []
    warnings: List[str] = []

    if cfg.get("allow_paid_infrastructure", False):
        blockers.append("allow_paid_infrastructure must be false under zero-cost policy.")

    vm = cfg.get("vm", {})
    shape = vm.get("shape", "")
    ocpus = float(vm.get("ocpus", 0))
    ram_gb = float(vm.get("memory_in_gbs", 0))
    boot_gb = float(vm.get("boot_volume_size_in_gbs", 50))
    limits = cfg.get("free_tier_limits", {})
    max_ocpu_h = float(limits.get("max_monthly_ocpu_hours", 1500))
    max_gb_h = float(limits.get("max_monthly_gb_hours", 9000))
    max_storage = float(limits.get("max_combined_storage_gb", 200))

    if shape not in ALLOWED_FREE_SHAPES:
        blockers.append(f"Shape '{shape}' is not in Always Free allowlist {sorted(ALLOWED_FREE_SHAPES)}.")

    if boot_gb < 50:
        blockers.append("OCI Ubuntu boot volume minimum is 50 GB.")

    # 31-day worst-case month = 744 hours
    total_ocpus = existing_ocpus + ocpus
    total_ram = existing_ram_gb + ram_gb
    total_storage = existing_storage_gb + boot_gb

    monthly_ocpu_hours = total_ocpus * 744.0
    monthly_gb_hours = total_ram * 744.0

    if monthly_ocpu_hours > max_ocpu_h:
        blockers.append(f"31-day OCPU-hours ({monthly_ocpu_hours:.0f}) exceed cap ({max_ocpu_h:.0f}).")
    if monthly_gb_hours > max_gb_h:
        blockers.append(f"31-day memory GB-hours ({monthly_gb_hours:.0f}) exceed cap ({max_gb_h:.0f}).")
    if total_storage > max_storage:
        blockers.append(f"Combined block/boot storage ({total_storage:.0f} GB) exceeds cap ({max_storage:.0f} GB).")

    net = cfg.get("network", {})
    if net.get("expose_ollama_publicly", False):
        blockers.append("Ollama port 11434 must never be exposed publicly.")
    if net.get("expose_api_publicly", False):
        warnings.append("API public exposure enabled; prefer SSH tunnel for initial deployment.")
    if net.get("ssh_allowed_cidr") in ("", "YOUR_PUBLIC_IP/32", None):
        warnings.append("Configure network.ssh_allowed_cidr to your authorized IP/32 before provisioning.")

    return {
        "eligible": len(blockers) == 0,
        "blockers": blockers,
        "warnings": warnings,
        "projected_31d": {
            "ocpus": total_ocpus,
            "memory_gb": total_ram,
            "storage_gb": total_storage,
            "ocpu_hours": round(monthly_ocpu_hours, 1),
            "gb_hours": round(monthly_gb_hours, 1),
        },
    }


def check_oci_cli_available() -> Dict[str, Any]:
    import shutil
    oci_bin = shutil.which("oci")
    sdk_installed = False
    try:
        import oci  # type: ignore  # noqa: F401
        sdk_installed = True
    except ImportError:
        sdk_installed = False
    return {
        "oci_cli_installed": oci_bin is not None,
        "oci_cli_path": oci_bin,
        "oci_python_sdk_installed": sdk_installed,
    }


if __name__ == "__main__":
    cfg_path = Path(__file__).parent / "infrastructure_config.example.json"
    data = json.loads(cfg_path.read_text(encoding="utf-8"))
    print(json.dumps({"preflight": validate_free_tier_plan(data), "tooling": check_oci_cli_available()}, indent=2))

