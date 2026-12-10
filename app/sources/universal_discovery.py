"""Universal Discovery Engine: Query expansion, category routing, and cross-source discovery."""

from typing import List, Dict, Any, Optional
import re
from app.sources.base import SearchResultItem, SourceCategory
from app.sources.registry import source_registry
from app.models.schemas import DiscoveryQueryPlan
from app.core.logging_config import logger


class UniversalDiscoveryEngine:
    """
    Coordinates multi-category engineering knowledge discovery.
    Expands natural-language queries into targeted domain terms across the Six Layers,
    selects appropriate free source adapters, and collects evidence-backed technical records.
    """
    
    def __init__(self):
        self.registry = source_registry

    def plan_query(self, query: str) -> DiscoveryQueryPlan:
        """
        Analyze the engineering inquiry and produce structured search terms across layers
        and select optimal source categories.
        """
        q_lower = query.lower()
        
        # Layer-targeted term generation heuristics
        materials = []
        components = []
        principles = []
        math_terms = []
        target_categories = []
        
        # Domain concept matching
        if any(w in q_lower for w in ["led", "light", "display", "optics", "luminescence"]):
            materials.extend(["GaN", "Gallium Nitride", "InGaN", "Sapphire", "Phosphor"])
            components.extend(["LED Chip", "Driver IC", "Reflector Cup", "Heat Sink", "Diffuser"])
            principles.extend(["Electroluminescence", "Carrier Recombination", "Joule Heating", "Quantum Efficiency"])
            math_terms.extend(["Shockley Equation", "Luminous Flux Formula", "Thermal Resistance Equation"])
            target_categories.extend([
                SourceCategory.CATEGORY_1_PAPERS.value,
                SourceCategory.CATEGORY_3_DATASHEETS.value,
                SourceCategory.CATEGORY_5_SCIENTIFIC.value
            ])
            
        elif any(w in q_lower for w in ["battery", "lithium", "cell", "energy", "ev"]):
            materials.extend(["LiFePO4", "NMC", "Graphite", "Lithium", "Solid Electrolyte"])
            components.extend(["Cathode", "Anode", "Separator", "BMS", "Current Collector"])
            principles.extend(["Intercalation", "SEI Formation", "Diffusion Kinetics", "Electrochemical Impedance"])
            math_terms.extend(["Nernst Equation", "Butler-Volmer Equation", "Fick's Second Law"])
            target_categories.extend([
                SourceCategory.CATEGORY_1_PAPERS.value,
                SourceCategory.CATEGORY_2_PATENTS.value,
                SourceCategory.CATEGORY_5_SCIENTIFIC.value
            ])
            
        elif any(w in q_lower for w in ["semiconductor", "mosfet", "transistor", "power"]):
            materials.extend(["Silicon", "Silicon Carbide (SiC)", "Gallium Nitride (GaN)", "Copper"])
            components.extend(["Power MOSFET", "Gate Driver", "Heat Sink", "Snubber Circuit"])
            principles.extend(["Field Effect", "Avalanche Breakdown", "Thermal Dissipation", "Switching Loss"])
            math_terms.extend(["Drift Diffusion", "Arrhenius Equation", "Thermal Network Foster Model"])
            target_categories.extend([
                SourceCategory.CATEGORY_3_DATASHEETS.value,
                SourceCategory.CATEGORY_1_PAPERS.value,
                SourceCategory.CATEGORY_2_PATENTS.value
            ])
            
        elif any(w in q_lower for w in ["patent", "invention", "novel", "alternative"]):
            target_categories.extend([
                SourceCategory.CATEGORY_2_PATENTS.value,
                SourceCategory.CATEGORY_1_PAPERS.value,
                SourceCategory.CATEGORY_4_REPORTS.value
            ])
        else:
            # Universal discovery crosses all five categories
            target_categories = [cat.value for cat in SourceCategory]
            materials.append(f"{query} material")
            components.append(f"{query} component")
            principles.append(f"{query} physical principle")
            math_terms.append(f"{query} equation model")

        # Ensure unique target categories
        target_categories = list(dict.fromkeys(target_categories))
        if not target_categories:
            target_categories = [cat.value for cat in SourceCategory]

        return DiscoveryQueryPlan(
            original_query=query,
            primary_search_terms=[query, f"{query} engineering", f"{query} performance"],
            alternative_terms=[f"{query} architecture", f"{query} design"],
            material_terms=materials or [f"{query} composition"],
            component_terms=components or [f"{query} specification"],
            principle_terms=principles or [f"{query} mechanism"],
            mathematical_terms=math_terms or [f"{query} model"],
            target_categories=target_categories,
            rationale=f"Cross-layer inquiry routing into {len(target_categories)} source categories."
        )

    def execute_discovery(
        self,
        query: str,
        categories: Optional[List[str]] = None,
        max_results_per_source: int = 5,
        progress_callback: Optional[Any] = None
    ) -> List[SearchResultItem]:
        """
        Execute discovery across selected or auto-planned categories using free adapters.
        """
        plan = self.plan_query(query)
        selected_cats = categories or plan.target_categories
        
        all_results: List[SearchResultItem] = []
        seen_identifiers = set()
        
        adapters_to_query = []
        for cat_str in selected_cats:
            try:
                cat_enum = SourceCategory(cat_str)
                adapters_to_query.extend(self.registry.list_adapters(cat_enum))
            except ValueError:
                continue

        total_adapters = len(adapters_to_query)
        logger.info(f"Executing discovery for '{query}' across {total_adapters} adapters")

        search_query = query
        if len(query.split()) > 6:
            stop = {
                "a", "an", "the", "and", "or", "to", "for", "of", "in", "on", "with", "from", "by",
                "use", "using", "reduce", "improve", "increase", "decrease", "what", "which", "how",
                "can", "you", "trace", "replace", "add", "do", "does", "affect", "conditions", "limit",
                "effects", "effect", "downstream", "upstream", "constraints", "design",
            }
            terms = [w for w in re.findall(r"[A-Za-z0-9-]+", query) if w.lower() not in stop and len(w) >= 2]
            if len(terms) >= 2:
                search_query = " ".join(list(dict.fromkeys(w.casefold() for w in terms))[:12])

        for idx, adapter in enumerate(adapters_to_query):
            if progress_callback:
                progress = int((idx / max(total_adapters, 1)) * 100)
                progress_callback(progress, f"Searching {adapter.name} ({adapter.category.value})...")
                
            try:
                # Query with concise engineering terms for better open-access PDF recall
                results = adapter.search(search_query, limit=max_results_per_source)
                if not results and search_query != query:
                    results = adapter.search(query, limit=max_results_per_source)
                for item in results:
                    key = item.identifier or item.url or item.title
                    if key not in seen_identifiers:
                        seen_identifiers.add(key)
                        all_results.append(item)
            except Exception as e:
                logger.warning(f"Error querying adapter {adapter.name}: {e}")

        if progress_callback:
            progress_callback(100, f"Discovery completed. Found {len(all_results)} verified records.")
            
        return all_results


discovery_engine = UniversalDiscoveryEngine()

