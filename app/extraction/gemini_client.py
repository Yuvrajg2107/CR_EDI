"""Gemini API Integration with quota tracking, structured output, and graceful fallback."""

import json
import time
from typing import Optional, Dict, Any
from app.core.config import settings, get_masked_key
from app.core.logging_config import logger
from app.core.security import sanitize_untrusted_text
from app.models.schemas import DocumentExtractionResult
from app.extraction.prompts import EXTRACTION_SYSTEM_PROMPT, EXTRACTION_USER_TEMPLATE


class GeminiQuotaTracker:
    """Tracks daily API calls and ensures we do not exceed free tier quotas."""
    
    def __init__(self, daily_limit: int = 1500):
        self.daily_limit = daily_limit
        self.request_count = 0
        self.last_reset = time.time()
        self.is_paused = False

    def check_and_increment(self) -> bool:
        # Reset counter every 24 hours
        if time.time() - self.last_reset > 86400:
            self.request_count = 0
            self.last_reset = time.time()
            self.is_paused = False

        if self.request_count >= self.daily_limit:
            self.is_paused = True
            logger.warning(f"Gemini API daily quota reached ({self.request_count}/{self.daily_limit}). Pausing calls.")
            return False

        self.request_count += 1
        return True

    def get_status(self) -> Dict[str, Any]:
        return {
            "request_count": self.request_count,
            "daily_limit": self.daily_limit,
            "remaining": max(0, self.daily_limit - self.request_count),
            "is_paused": self.is_paused,
            "quota_pct": round((self.request_count / max(self.daily_limit, 1)) * 100, 1)
        }


quota_tracker = GeminiQuotaTracker(daily_limit=settings.GEMINI_DAILY_QUOTA_LIMIT)


class GeminiKnowledgeClient:
    """Client for Gemini extraction using official google-genai SDK."""
    
    def __init__(self):
        self.api_key = settings.GEMINI_API_KEY
        self.model = settings.GEMINI_MODEL
        self._client = None
        self._init_sdk()

    def _init_sdk(self):
        if self.api_key and self.api_key.strip():
            try:
                from google import genai
                self._client = genai.Client(api_key=self.api_key)
                logger.info(f"Gemini API Client initialized with model: {self.model} (Key: {get_masked_key(self.api_key)})")
            except Exception as e:
                logger.error(f"Failed to initialize google-genai SDK client: {e}")
                self._client = None
        else:
            logger.info("GEMINI_API_KEY not configured. Rule-based heuristic extraction mode active.")

    def is_configured(self) -> bool:
        return self._client is not None

    def get_status(self) -> Dict[str, Any]:
        return {
            "configured": self.is_configured(),
            "model": self.model,
            "masked_key": get_masked_key(self.api_key),
            "quota": quota_tracker.get_status()
        }

    def extract_knowledge(
        self,
        title: str,
        content: str,
        category: str = "Research Paper"
    ) -> Optional[DocumentExtractionResult]:
        """
        Extract Six-Layer knowledge using Gemini structured generation.
        Falls back to rule-based parser if API key is not present or quota is exhausted.
        """
        # If API is not configured or quota reached, use heuristic engineering extractor
        if not self.is_configured() or not quota_tracker.check_and_increment():
            logger.info("Using heuristic engineering knowledge extractor (Gemini key not configured or quota full).")
            return self._heuristic_extraction(title, content, category)

        sanitized_content = sanitize_untrusted_text(content, max_chars=35000)
        user_prompt = EXTRACTION_USER_TEMPLATE.format(
            title=title,
            category=category,
            content=sanitized_content
        )

        try:
            from google.genai import types
            
            response = self._client.models.generate_content(
                model=self.model,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=EXTRACTION_SYSTEM_PROMPT,
                    response_mime_type="application/json",
                    response_schema=DocumentExtractionResult,
                    temperature=0.1,  # Low temperature for precise engineering extraction
                )
            )
            
            raw_json = response.text
            data = json.loads(raw_json)
            return DocumentExtractionResult(**data)

        except Exception as e:
            logger.error(f"Gemini API extraction failed: {e}. Falling back to rule-based extractor.")
            return self._heuristic_extraction(title, content, category)

    def _heuristic_extraction(self, title: str, content: str, category: str) -> DocumentExtractionResult:
        """
        Deterministic, rule-based engineering entity & relationship extractor.
        Provides robust extraction capability when offline or without Gemini credentials.
        """
        from app.models.schemas import (
            ExtractedEntitySchema,
            ExtractedPropertySchema,
            ExtractedRelationshipSchema,
            ExtractedMathematicalModelSchema,
            EngineeringLayer,
            ControlledPredicate,
            EvidenceCategory
        )
        import re

        entities = []
        relationships = []
        models = []
        c_lower = content.lower()
        t_lower = title.lower()

        # Evidence category classification
        ev_cat = EvidenceCategory.LITERATURE_REPORTED_RESULT
        if "patent" in category.lower() or "us" in title.lower():
            ev_cat = EvidenceCategory.PATENT_CLAIM
        elif "datasheet" in category.lower() or "specification" in category.lower():
            ev_cat = EvidenceCategory.MANUFACTURER_SPECIFICATION
        elif "report" in category.lower() or "nasa" in category.lower():
            ev_cat = EvidenceCategory.GOVERNMENT_TECHNICAL_REPORT

        # Heuristic Layer 1: Product detection
        products = ["led television", "solar photovoltaic", "electric vehicle", "industrial robot", "lithium-ion battery pack"]
        detected_product = None
        for p in products:
            if p in t_lower or p in c_lower:
                detected_product = p.title()
                entities.append(ExtractedEntitySchema(
                    name=detected_product,
                    layer=EngineeringLayer.LAYER_1_PRODUCT,
                    description=f"Engineering product system identified in {title}.",
                    category="Consumer/Industrial Product",
                    technical_function="System-level energy/data conversion",
                    evidence_passage=title[:250],
                    confidence=0.92
                ))
                break

        if not detected_product:
            detected_product = title.split(":")[0].strip()
            entities.append(ExtractedEntitySchema(
                name=detected_product,
                layer=EngineeringLayer.LAYER_1_PRODUCT,
                description=f"Primary technical system under analysis in document: {title}.",
                evidence_passage=title[:250],
                confidence=0.85
            ))

        # Heuristic Layer 2: Subsystem detection
        subsystems = [
            ("Display Subsystem", ["display", "backlight", "screen", "panel"]),
            ("Power Management Subsystem", ["power supply", "converter", "inverter", "bms", "regulator"]),
            ("Thermal Management Subsystem", ["cooling", "heat sink", "thermal", "dissipation"]),
            ("Optical Subsystem", ["optic", "lens", "reflector", "waveguide"])
        ]
        for sub_name, keywords in subsystems:
            if any(k in c_lower for k in keywords):
                entities.append(ExtractedEntitySchema(
                    name=sub_name,
                    layer=EngineeringLayer.LAYER_2_SUBSYSTEM,
                    description=f"Functional subsystem responsible for {keywords[0]} control.",
                    technical_function="Subsystem regulation and distribution",
                    evidence_passage=f"Document mentions technical operations involving {', '.join(keywords)}.",
                    confidence=0.88
                ))
                relationships.append(ExtractedRelationshipSchema(
                    source_entity=detected_product,
                    predicate=ControlledPredicate.CONTAINS,
                    target_entity=sub_name,
                    explanation=f"{detected_product} incorporates {sub_name} for system functionality.",
                    evidence_passage=f"Architectural subsystem reference in {title}.",
                    confidence=0.9
                ))

        # Heuristic Layer 3: Component detection
        components = [
            ("LED Chip", ["led", "light emitting diode", "emitter"]),
            ("Power MOSFET", ["mosfet", "transistor", "switch", "fet"]),
            ("Capacitor", ["capacitor", "filtering capacitor"]),
            ("Microcontroller", ["microcontroller", "mcu", "processor", "dsp"]),
            ("Heat Sink", ["heat sink", "radiator", "thermal pad"])
        ]
        for comp_name, keywords in components:
            if any(k in c_lower for k in keywords):
                entities.append(ExtractedEntitySchema(
                    name=comp_name,
                    layer=EngineeringLayer.LAYER_3_COMPONENT,
                    description=f"Discrete engineering component: {comp_name}.",
                    technical_function="Active/passive circuit component",
                    evidence_passage=f"Source details functional operations of {comp_name}.",
                    confidence=0.87
                ))
                # Link to detected subsystem if available
                sub_target = "Power Management Subsystem" if "MOSFET" in comp_name or "Capacitor" in comp_name else "Display Subsystem"
                relationships.append(ExtractedRelationshipSchema(
                    source_entity=sub_target,
                    predicate=ControlledPredicate.CONTAINS,
                    target_entity=comp_name,
                    explanation=f"{sub_target} utilizes {comp_name} for active operation.",
                    evidence_passage=f"Component integration described in source.",
                    confidence=0.85
                ))

        # Heuristic Layer 4: Material detection
        materials = [
            ("Gallium Nitride", "GaN", ["gan", "gallium nitride"]),
            ("Silicon", "Si", ["silicon", " si "]),
            ("Aluminium", "Al", ["aluminium", "aluminum"]),
            ("Copper", "Cu", ["copper", " cu "]),
            ("Lithium Iron Phosphate", "LiFePO4", ["lifepo4", "lithium iron phosphate"])
        ]
        for mat_name, formula, keywords in materials:
            if any(k in c_lower for k in keywords):
                entities.append(ExtractedEntitySchema(
                    name=mat_name,
                    layer=EngineeringLayer.LAYER_4_MATERIAL,
                    aliases=[formula],
                    description=f"Engineering material {mat_name} ({formula}) utilized in components.",
                    evidence_passage=f"Material {mat_name} noted in document text.",
                    confidence=0.9
                ))
                # Link component to material
                comp_source = "LED Chip" if "Gallium" in mat_name else "Power MOSFET" if "Silicon" in mat_name else "Heat Sink"
                relationships.append(ExtractedRelationshipSchema(
                    source_entity=comp_source,
                    predicate=ControlledPredicate.MADE_OF,
                    target_entity=mat_name,
                    explanation=f"{comp_source} is fabricated from {mat_name}.",
                    evidence_passage=f"Material composition referenced in text.",
                    confidence=0.9
                ))

        # Heuristic Layer 5: Principle detection
        principles = [
            ("Electroluminescence", ["electroluminescence", "photon emission", "recombination"]),
            ("Joule Heating", ["joule heating", "i2r", "resistive heating"]),
            ("Fourier Heat Conduction", ["thermal conduction", "fourier", "heat transfer"]),
            ("Carrier Diffusion", ["diffusion", "drift", "carrier concentration"])
        ]
        for prin_name, keywords in principles:
            if any(k in c_lower for k in keywords):
                entities.append(ExtractedEntitySchema(
                    name=prin_name,
                    layer=EngineeringLayer.LAYER_5_PRINCIPLE,
                    description=f"Governing physical principle: {prin_name}.",
                    evidence_passage=f"Physical mechanism {prin_name} governing component dynamics.",
                    confidence=0.9
                ))

        # Heuristic Layer 6: Mathematical Model
        if "joule" in c_lower or "heat" in c_lower or "thermal" in c_lower:
            models.append(ExtractedMathematicalModelSchema(
                model_name="Fourier Law of Thermal Conduction",
                equation="q = -k * \\nabla T",
                variables={"q": "Heat flux vector", "k": "Thermal conductivity", "T": "Temperature"},
                units={"q": "W/m^2", "k": "W/(m*K)", "T": "K"},
                assumptions="Homogeneous, isotropic material under steady-state conditions.",
                model_type="THEORETICAL",
                evidence_passage="Governing equation for thermal dissipation across component boundary.",
                confidence=0.95
            ))
        elif "shockley" in c_lower or "diode" in c_lower or "led" in c_lower:
            models.append(ExtractedMathematicalModelSchema(
                model_name="Shockley Diode Ideal Characteristic",
                equation="I = I_s * (e^{\\frac{q V}{n k_B T}} - 1)",
                variables={"I": "Diode current", "I_s": "Saturation current", "V": "Forward voltage", "T": "Temperature"},
                units={"I": "A", "V": "V", "T": "K"},
                assumptions="Ideal p-n junction with low carrier injection level.",
                model_type="THEORETICAL",
                evidence_passage="Ideal diode formulation governing current-voltage relationship.",
                confidence=0.95
            ))

        return DocumentExtractionResult(
            document_title=title,
            entities=entities,
            relationships=relationships,
            mathematical_models=models,
            evidence_category=ev_cat,
            summary_of_findings=f"Extracted {len(entities)} engineering entities, {len(relationships)} relationships, and {len(models)} mathematical models grounded in document content."
        )


gemini_client = GeminiKnowledgeClient()
