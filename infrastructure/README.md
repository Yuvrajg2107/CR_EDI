# Oracle Cloud Infrastructure (Always Free ARM64)

## Target Configuration
- **Shape:** `VM.Standard.A1.Flex` (`2` OCPUs, `12 GB` RAM, `50 GB` boot volume)
- **OS:** Ubuntu 24.04 ARM64 (`aarch64`)
- **Monthly 31-day Usage:** `1,488` OCPU-hours (`<= 1,500`), `8,928` GB-hours (`<= 9,000`), `50 GB` storage (`<= 200 GB`).
- **Additional Cost:** ₹0 (`allow_paid_infrastructure: false`).

## Usage
1. Run preflight check: `python -m infrastructure.preflight`
2. Run dry-run provisioner: `python -m infrastructure.provision`
3. After authenticating OCI CLI (`oci session authenticate` or API key config) and setting `compartment_id` + `ssh_allowed_cidr`, run with `--apply --confirm-free-tier`.
4. Connect via SSH tunnel (no public exposure of Ollama or API):
   `ssh -i ~/.ssh/chainreaction_oci -L 8000:127.0.0.1:8000 ubuntu@<VM_PUBLIC_IP>`

