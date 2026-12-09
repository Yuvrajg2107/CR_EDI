# Blue LED Historical Case Study: From III-Nitride Materials to White Lighting & LED-Backlit Displays

**Snapshot Reference:** `datasets/evaluation/graph_snapshot/approved_graph_snapshot.json` (`snap-db12d4609af5b8b6`)  
**Review Status:** Student 2 curated & verified (`verified_by_student_pending_expert`); external domain-expert review **PENDING**.

## 1. Historical & Scientific Overview
The high-brightness blue light-emitting diode (LED), pioneered by Akasaki, Amano, and Nakamura in the late 1980s and 1990s, solved two critical materials/device bottlenecks in Group III-nitride semiconductors:
1. **p-Type GaN Conductivity Control** (`src-akasaki-amano-1997-jjap`, `ev-led-002`): Achieving reliable p-type conductivity via Mg-doped GaN enabled efficient hole injection into GaN/InGaN p-n heterostructures.
2. **InGaN/GaN/AlGaN Double-Heterostructure & MQW Active Regions** (`src-nakamura-1994-apl`, `ev-led-001`): Epitaxial MOCVD growth on sapphire substrates with GaN buffer layers produced high-efficiency blue electroluminescence (~450 nm).
3. **Phosphor-Converted White Light & Display Backlights** (`src-nakamura-fasol-1997-book`, `ev-led-003`): Pairing a blue InGaN LED chip with a YAG:Ce phosphor layer converts part of the blue photon flux via Stokes shift down-conversion into yellow emission, yielding broadband white light for both **Solid-State White Lighting** and **LED Television** display backlights.

## 2. Six-Layer Knowledge Representation

| Layer | Entities in `approved_graph_snapshot.json` |
| --- | --- |
| **Layer 1: Product** | `LED Television`, `Solid-State White Lighting` |
| **Layer 2: Subsystem** | `Display & Backlight Subsystem`, `White Phosphor-Converted LED Package` |
| **Layer 3: Component** | `High-Power InGaN LED Chip`, `InGaN/GaN Multiple Quantum Well Active Region` |
| **Layer 4: Material** | `Gallium Nitride`, `Indium Gallium Nitride (InGaN)`, `p-Type GaN Mg-Doped Layer`, `YAG:Ce Phosphor`, `Sapphire Substrate` |
| **Layer 5: Physical/Chemical Principle** | `Electroluminescence`, `Radiative Band-to-Band Recombination`, `Blue Photon Emission`, `Stokes Shift Wavelength Down-Conversion` |
| **Layer 6: Manufacturing/Process** | `MOCVD Epitaxial Growth` |

## 3. Quantitative Model: Planck-Einstein Photon Energy (`phys.photon_energy.v1`)
- **Equation:** `E = h * c / wavelength`
- **Exact SI Constants (`src-nist-codata-si-2019`, `ev-led-004`):**
  - `h = 6.62607015e-34 J*s`
  - `c = 299792458.0 m/s`
- **Validity & Assumptions:** `wavelength > 0`; visible/near-UV LED operating window `380 nm <= wavelength <= 780 nm`; vacuum reference wavelength; monochromatic peak approximation.
- **Structural vs. Causal Separation:** `Sapphire Substrate` -> `InGaN/GaN Multiple Quantum Well Active Region` is marked `part_of` (`STRUCTURAL`, non-causal) so negative test `LED-N01` verifies that structural edges are never promoted to quantitative causal propagation.

## 4. Evaluation Scenarios
- **Forward:** `LED-F01` (465 nm -> 450 nm shift on `High-Power InGaN LED Chip`), `LED-F02` (-5% wavelength shift from 470 nm on `InGaN/GaN MQW Active Region`).
- **Backward:** `LED-B01` (`E >= 2.75 eV` -> `wavelength <= 450.85 nm`), `LED-B02` (`E >= 4.4e-19 J` -> `wavelength <= 451.46 nm`).
- **Negative / Structural:** `LED-N01` (start at `Sapphire Substrate`, must block causal promotion).
