# Scientific Knowledge Review Queue (Targeted Production Readiness)

**Database:** `E:\ChainReaction_Innovation_Platform\chainreaction.db` (read-only audit; zero auto-approvals)

---

## 1. Priority Numeric Properties (`PENDING` -> Human Review)

| Record ID | Entity | Property & Value | Unit | Source Title & URL | Supporting Passage | Validation / Missing Metadata | Recommended Review Action |
|---|---|---|---|---|---|---|---|
| `9447a508-c270-4f4f-ba57-74c592b014f3` | `Gallium Nitride (wurtzite)` | `Thermal conductivity (room temperature, isotopically pure undoped)` = `5.4` | `W/(cm·K)` | *Thermal conductivity of wurtzite gallium nitride* (`https://openalex.org/W4306147487`) | `"For isotopically pure undoped wurtzite gallium nitride, the thermal conductivity at room temperature has been estimated as high as 5.4 W/(cm·K)."` | Normalize `W/(cm·K)` -> `540 W/(m*K)` (note: `540` exceeds synthetic `500` bound; set real experimental bound `300 K`). | **APPROVE** after confirming `300 K` operating condition & linking to `Gallium Nitride`. |
| `98e54a2f-a026-430d-a523-fdda68c6a1af` | `Gallium Nitride (wurtzite)` | `Thermal conductivity (room temperature, bulk-shaped single crystal)` = `2.79` | `W/(cm·K)` | *Thermal conductivity of wurtzite gallium nitride* (`https://openalex.org/W4306147487`) | `"The maximum room temperature value measured for bulkshaped samples of single crystal gallium nitride has been 2.79 W/(cm·K)."` | Normalize `W/(cm·K)` -> `279 W/(m*K)` at `300 K`. | **APPROVE** after confirming `300 K` operating condition. |

## 2. Priority Causal & Model-Binding Relationships (`PENDING` / `NEEDS_REVIEW`)

| Record ID | Source -> Predicate -> Target | Status | Source Title & URL | Supporting Passage | Missing / Notes | Recommended Review Action |
|---|---|---|---|---|---|---|
| `088787d7-b9be-4cd7-a861-cdc54a1f3fc6` | `Dislocation` -> `influences` -> `Thermal Conductivity` | `NEEDS_REVIEW` | *Dislocation Engineering: A New Key to Enhancing Ceramic Performances* (`https://arxiv.org/pdf/2506.22820v1`) | `"dislocations, are recognized for their potential to tune thermal conductivity [20]"` | Missing quantitative parameter model & effect sign (typically reduces `k`). | **REVIEW** as qualitative causal edge (ceramic domain). |
| `854066af-5254-401f-a8e5-fec485dcedd5` | `SiC MOSFET` -> `influences` -> `Motor` | `PENDING` | *Silicon Carbide and Gallium Nitride Power Devices for Electric Vehicle Traction Inverters* (`https://zenodo.org/records/22952744/...`) | `"The motor sees the consequences"` (`VERIFIED_PASSAGE`) | Passage is vague without `dv/dt` / voltage reflection context. | **EDIT / CLARIFY** before approving. |
| `2c8ec822-bb61-443e-babf-6bb6e380cc6a` | `GaN nanowires` -> `is_modelled_by` -> `Phonon dispersion relation` | `PENDING` | *Lattice thermal conductivity of freestanding gallium nitride nanowires* (`https://doi.org/10.1063/1.3463358`) | `"Phonon dispersion relation is obtained in the elastic continuum approximation for each given nanowire"` (`VERIFIED_PASSAGE`) | Needs explicit equation if quantitative use is desired. | **APPROVE** as qualitative model binding. |

## 3. Approved Mathematical Models Requiring Metadata Corrections (Human Review)

1. **`346e739f-eec4-45a9-9c08-d4997d8eead5` — `Fourier Law of Thermal Conduction`**
   - **Stored:** `q = -k * \nabla T`, `units_json={"q": "W/m^2", "k": "W/(m*K)", "T": "K"}`, `entity_id=NULL`, `validity_range=NULL`, `boundary_conditions=NULL`.
   - **Required Review Corrections:**
     - Keep heat-flux form `q = -k * dT_dx` (`q` in `W/m^2`, `dT_dx` in `K/m`, `k` in `W/(m*K)`); do **not** conflate with total 1D heat flow `Q = k * A * delta_T / L` (`W`).
     - Stage `entity_id` binding (`Fourier Heat Conduction`), `boundary_conditions` (`Fixed surface temperatures or steady heat flux`), `validity_range` (`k > 0, isotropic solid`), and linked `evidence_records`.
2. **`a3b51704-f5a3-4814-8897-86bce8b8d779` — `Shockley Diode Characteristic Equation`**
   - **Stored:** `I = I_s * (e^{\frac{q V}{n k_B T}} - 1)`, `units_json={"I": "A", "V": "V", "k_B": "J/K", "T": "K"}`, `entity_id=NULL`, `validity_range=NULL`, `boundary_conditions=NULL`.
   - **Required Review Corrections:**
     - Add missing variable definitions/units for `I_s` (`A`), `q` (`C`, `1.602176634e-19 C`), `n` (`dimensionless`, ideality factor `1..2`), verify dimensionless exponent `(q*V)/(n*k_B*T)`, absolute temperature `T > 0 K`, `validity_range`, and linked `evidence_records`.

## 4. Conflicting Evidence (Must Remain Excluded)
- `da353fc5-7613-4a86-b415-454f634dd375`: *Low lattice thermal conductivity of stanene* (`11.6` vs `1.0`). Keep excluded (`CONFLICTING_EVIDENCE`).

