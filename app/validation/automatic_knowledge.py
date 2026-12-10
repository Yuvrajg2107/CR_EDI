"""Conservative, auditable promotion of directly supported engineering claims."""

import json
from pathlib import Path
import re
import unicodedata

from sqlalchemy import or_

from app.models.database import (
    EvidenceRecordModel,
    ExtractedEntityModel,
    ExtractedPropertyModel,
    ExtractedRelationshipModel,
    MathematicalModelModel,
    ReviewHistoryModel,
    utcnow,
)
from app.validation.evidence_validator import evidence_validator, is_reviewable_source_evidence

RULE_REVIEWER = "automatic-evidence-rules-v1"
ACCEPTED_EVIDENCE_STATES = ("APPROVED", "AUTO_VERIFIED")
INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"

CONNECTORS = {
    "contains": r"contains?|containing|includes?|including|incorporates?|integrates?|features?|uses?|using|employs?|utilizes?|composed of|consists? of|comprises?|with\b",
    "consists_of": r"consists? of|comprises?|composed of|includes?|made (?:up )?of",
    "part_of": r"(?:is|are|was|were)?\s*(?:a\s+)?part of|forms? part of|(?:is|are|was|were)\s+(?:(?:increasingly|commonly|widely|fully|hydroponically|artificially)\s+)?(?:used|adopted|installed|integrated|grown|located|placed|attached|exposed)\s+(?:in|into|on|to)|within|beneath|inside",
    "made_of": r"(?:is|are|was|were)?\s*(?:made|composed|constructed|built|produced|fabricated|formed)\s+(?:of|by|from)|based on|allocated\s+(?:predominantly\s+)?to",
    "fabricated_from": r"(?:is|are|was|were)?\s*(?:fabricated|grown|produced|synthesized|manufactured|constructed)\s+(?:from|on|by|of)",
    "connected_to": r"(?:is|are|was|were)?\s*(?:connected|coupled|linked|attached|bonded|joined)\s+to",
    "drives": r"drives?|driving|powers?|powering|allows?|allowing|enables?|enabling|causes?|causing|induces?|inducing|promotes?|promoting|leads?\s+to|led\s+to|triggers?",
    "controls": r"controls?|controlling|regulates?|regulating|modulates?|modulating|governs?|sets?|adjusts?|maintains?",
    "influences": r"influence[sd]?|influencing|affect[sd]?|affecting|increase[sd]?|increasing|decrease[sd]?|decreasing|reduce[sd]?|reducing|raise[sd]?|lower(?:s|ed|ing)?|improve[sd]?|improving|enhance[sd]?|enhancing|boost[sd]?|limit[sd]?|limiting|constrain[sd]?|constraining|degrade[sd]?|mitigate[sd]?|inhibit[sd]?|promote[sd]?|promoting|contribut(?:es?|ed|ing)\s+to|provides?\s+(?:(?:an?\s+)?(?:effective\s+)?means\s+to\s+(?:increase|reduce|improve|enhance)|(?:a\s+|an\s+|extensive\s+|large\s+|greater\s+|higher\s+|increased\s+|direct\s+))|led\s+to|leads?\s+to|cause[sd]?|causing|result(?:s|ed|ing)?\s+in|minimis(?:e|es|ed)|minimiz(?:e|es|ed)|maximiz(?:e|es|ed)|driving|driven\s+by|related\s+to|associated\s+with|higher\s+(?:than|when)|lower\s+(?:than|when)",
    "produces": r"produces?|producing|generates?|generating|yields?|creates?|forms?|delivers?|achieves?",
    "enables": r"enables?|enabling|allows?|allowing|supports?|supporting|achieves?|provides?|facilitates?",
    "emits": r"emits?|emitting",
    "absorbs": r"absorbs?|absorbing|captures?|capturing|traps?|trapping|adsorbs?|adsorbing|uptakes?",
    "transmits": r"transmits?|transmitting",
    "conducts": r"conducts?|conducting",
    "dissipates_heat": r"dissipates?(?:\s+heat)?|cools?|removes?\s+heat(?:\s+from)?",
    "characterized_by": r"(?:is|are|was|were)?\s*characterized by|exhibits?|possesses?|shows?|demonstrates?",
    "converts": r"converts?\s+(?:into|to)",
    "interacts_with": r"interacts?\s+with|interact(?:ed|ing)?\s+with",
    "depends_on": r"depends?\s+(?:predominantly\s+|mainly\s+)?on|relies\s+on|requires?|requiring|based\s+(?:on|upon)|determined\s+by|function\s+of|driven\s+by",
    "constrained_by": r"(?:is|are|was|were|be)?\s*(?:constrained|limited|restricted|hindered)\s+by|suffers?\s+from|limitations?\s+(?:of|associated\s+with)",
    "governed_by": r"(?:is|are|was|were)?\s*governed\s+by|described\s+by",
    "is_modelled_by": r"(?:is|are|was|were)?\s*model(?:l)?ed\s+by|(?:is|are|was|were)?\s*described\s+by|predicted\s+(?:by|using|via)|expressed\s+as|substituted\s+into|calculated\s+(?:from|using)|analysed\s+with",
}
STRUCTURAL = {"contains", "consists_of", "part_of", "made_of", "fabricated_from", "connected_to"}
PASSIVE_VERBS = (
    r"promoted|driven|controlled|regulated|modulated|influenced|affected|increased|"
    r"decreased|reduced|improved|enhanced|limited|constrained|degraded|mitigated|"
    r"inhibited|produced|generated|enabled|achieved|emitted|absorbed|conducted|"
    r"converted|transmitted|dissipated|caused|determined|governed|described|model(?:l)?ed|predicted"
)
NEGATION_RE = re.compile(
    r"\b(?:it is not true|did not|does not|do not|is not|are not|was not|were not|"
    r"cannot|can not|never|hypothetical|unrelated|independent of|failed to|without any|"
    r"no\s+(?:significant\s+)?(?:effect|impact|influence|relationship|evidence|difference|change))\b",
    re.I,
)
INTERSTITIAL = re.compile(
    r"verifying you are not a bot|verify (?:that )?you are human|attention required.{0,30}cloudflare|enable javascript and cookies to continue",
    re.I,
)
NOISE_ENTITY_NAMES = {
    "bot detection service",
    "access denied",
    "just a moment",
    "n/a",
    "na",
    "none",
    "unknown",
    "not specified",
    "not applicable",
}
AFFILIATION_RE = re.compile(r"\b(?:department of|university of|school of|correspondence:|corresponding author)\b", re.I)

_GENERIC_ROLE_SUFFIX = re.compile(
    r"\s+(?:systems?|subsystems?|mechanisms?|processes?|methods?|efficienc(?:y|ies)|rates?|models?|variations?|increase|ratio)\s*$",
    re.I,
)
_TERM_SYNONYMS = {
    "hydraulic residence time": ("hydraulic retention time", "residence time", "retention time"),
    "hydraulic retention time": ("hydraulic residence time", "residence time", "retention time"),
    "floating treatment wetland": ("floating wetland", "floating wetlands", "constructed floating wetland", "ftw"),
    "plant growth medium": ("plant growth material", "growth medium", "growth media"),
    "plant roots": ("plant root", "root system", "root systems", "roots", "root"),
    "plant root": ("plant roots", "root system", "root systems", "roots", "root"),
    "root system": ("plant roots", "plant root", "root systems", "roots"),
    "no3-n": ("no3", "nitrate", "nitrate nitrogen", "nitrate-n"),
    "no3": ("no3-n", "nitrate", "nitrate-n"),
    "nitrate": ("no3-n", "no3", "nitrate nitrogen", "nitrate-n"),
    "removal of no3-n": ("nitrate removal", "removal of nitrate", "no3-n removal", "nitrate-n removal"),
    "no3-n removal": ("nitrate removal", "removal of nitrate", "removal of no3-n", "nitrate-n removal"),
    "nitrate removal": ("removal of nitrate", "no3-n removal", "removal of no3-n", "nitrate-n removal"),
}
_UNIT_NORMALIZATIONS = {
    "m²": "m^2",
    "m³": "m^3",
    "g/m²/day": "g/m^2/day",
    "g/m²/d": "g/m^2/d",
    "l/m2day": "L/m2day",
    "mω·cm²": "mOhm*cm^2",
    "mω·cm2": "mOhm*cm^2",
    "mω*cm^2": "mOhm*cm^2",
    "ω·cm": "Ohm*cm",
    "ω*cm": "Ohm*cm",
    "ω": "Ohm",
    "mω": "mOhm",
    "°c": "degC",
    "°": "deg",
}


def is_access_challenge(text):
    return bool(INTERSTITIAL.search((text or "")[:3000]))


def _clean_text(text: str) -> str:
    cleaned = unicodedata.normalize("NFKC", text or "")
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = re.sub(r"[\u00ad\u200b-\u200d\ufeff]", "", cleaned)
    cleaned = re.sub(r"[\u2010-\u2015\u2212\ufffd]", "-", cleaned)
    # Collapse spaces between chemical formula parts such as "NO 3 -N" -> "NO3-N"
    cleaned = re.sub(r"\bNO\s+3\s*-\s*N\b", "NO3-N", cleaned, flags=re.I)
    cleaned = re.sub(r"\bPO\s+4\s*-\s*P\b", "PO4-P", cleaned, flags=re.I)
    cleaned = re.sub(r"\bN\s*NH\s*4\s*\+?\b", "NNH4+", cleaned, flags=re.I)
    return " ".join(cleaned.split())


def _mention(name):
    tokens = re.split(r"[\s\-]+", _clean_text(name))
    tokens = [tok for tok in tokens if tok]
    if not tokens:
        return r"(?!)"
    pattern = r"[\s\-]+".join(re.escape(tok) for tok in tokens)
    return r"(?<!\w)" + pattern + r"(?:s|es)?(?!\w)"


def _endpoint_forms(name: str) -> list[str]:
    clean = _clean_text(name)
    if not clean:
        return []
    forms: list[str] = [_mention(clean)]
    stripped = re.sub(r"\s*\([^)]{1,40}\)\s*$", "", clean).strip()
    no_parens = re.sub(r"\s*\([^)]{1,40}\)", "", clean).strip()
    for alt in (stripped, no_parens):
        if alt and alt != clean:
            forms.append(_mention(alt))
    core = _GENERIC_ROLE_SUFFIX.sub("", no_parens or stripped or clean).strip()
    if core and core not in {clean, stripped, no_parens} and (
        len(core.split()) >= 2 or len(core) >= 5 or (core.isupper() and len(core) >= 2)
    ):
        forms.append(_mention(core))
    for match in re.finditer(r"\(([A-Za-z][A-Za-z0-9-]{1,12})\)", clean):
        tok = match[1]
        after = clean[match.end():].strip()
        if after:
            forms.append(_mention(f"{tok} {after}"))
        if match.end() == len(clean) or len(tok) >= 3:
            forms.append(rf"(?-i:(?<!\w){re.escape(tok)}(?:s)?(?!\w))")
    # Support "X removal" <-> "removal of X", "X uptake" <-> "uptake of X", "X capture" <-> "capture of X"
    base = no_parens or stripped or clean
    noun_synonyms = {
        "no3-n": ("no3-n", "no3", "nitrate", "nitrate-n", "nitrate nitrogen"),
        "no3": ("no3", "no3-n", "nitrate", "nitrate-n"),
        "nitrate": ("nitrate", "no3-n", "no3", "nitrate-n"),
    }
    of_match = re.fullmatch(r"(.+?)\s+(removal|uptake|capture|production|penetration|release|reduction)(?:\s+(?:efficiency|rate))?", base, re.I)
    if of_match:
        noun, action = of_match[1].strip(), of_match[2].strip()
        if len(noun) >= 3:
            for nv in noun_synonyms.get(noun.lower(), (noun,)):
                esc = re.escape(nv)
                forms.append(rf"(?<!\w){esc}(?:s|es)?\s+{re.escape(action)}(?!\w)")
                forms.append(rf"(?<!\w){re.escape(action)}\s+of\s+(?:the\s+)?{esc}(?:s|es)?(?!\w)")
                past = {"removal": "removed", "capture": "captured", "production": "produced", "release": "released", "reduction": "reduced"}.get(action.lower())
                if past:
                    forms.append(rf"(?<!\w){esc}(?:s|es)?\s+(?:was\s+|were\s+)?{past}(?!\w)")
                    forms.append(rf"(?<!\w){past}\s+(?:\S+\s+){{0,3}}{esc}(?:s|es)?(?!\w)")
    rev_of = re.fullmatch(r"(removal|uptake|capture|reduction)\s+of\s+(.+)", base, re.I)
    if rev_of:
        action, noun = rev_of[1].strip(), rev_of[2].strip()
        if len(noun) >= 3:
            for nv in noun_synonyms.get(noun.lower(), (noun,)):
                esc = re.escape(nv)
                forms.append(rf"(?<!\w){esc}(?:s|es)?\s+{re.escape(action)}(?!\w)")
                forms.append(rf"(?<!\w){re.escape(action)}\s+of\s+(?:the\s+)?{esc}(?:s|es)?(?!\w)")
                past = {"removal": "removed", "capture": "captured", "reduction": "reduced"}.get(action.lower())
                if past:
                    forms.append(rf"(?<!\w){esc}(?:s|es)?\s+(?:was\s+|were\s+)?{past}(?!\w)")
                    forms.append(rf"(?<!\w){past}\s+(?:\S+\s+){{0,3}}{esc}(?:s|es)?(?!\w)")
    for key, syns in _TERM_SYNONYMS.items():
        if base.casefold() == key or clean.casefold() == key:
            for syn in syns:
                forms.append(_mention(syn))
    return list(dict.fromkeys(forms))


def _name_in_passage(name: str, passage: str, aliases=None) -> bool:
    clean_p = _clean_text(passage)
    if not clean_p or not name:
        return False
    candidates = [name, *(aliases or [])]
    for cand in candidates:
        if not isinstance(cand, str) or not cand.strip():
            continue
        for pat in _endpoint_forms(cand):
            if re.search(pat, clean_p, re.I):
                return True
    # Also match if all significant content words of entity name appear in the passage (e.g. "Nitrogen Removal" in "191 g of nitrogen removed")
    stripped = re.sub(r"\s*\([^)]{1,40}\)\s*$", "", _clean_text(name)).strip()
    core = _GENERIC_ROLE_SUFFIX.sub("", stripped).strip()
    stop = {"of", "the", "and", "in", "for", "to", "by", "on", "a", "an", "due", "with"}
    words = [w for w in re.findall(r"[a-z0-9]+", core.casefold()) if w not in stop and len(w) >= 3]
    if 2 <= len(words) <= 4:
        p_low = clean_p.casefold()
        if all(re.search(rf"\b{re.escape(w[:5] if len(w) >= 6 else w)}", p_low) for w in words):
            return True
    return False


def _valid_entity(entity, passage, source_text: str = ""):
    level = evidence_validator.LAYER_HIERARCHY.get(entity.layer)
    name = _clean_text(getattr(entity, "name", "") or "")
    if not level or not name or len(name.split()) > 12:
        return False
    low = name.casefold()
    if low in NOISE_ENTITY_NAMES or is_access_challenge(name) or AFFILIATION_RE.search(name):
        return False
    aliases = []
    raw_aliases = getattr(entity, "aliases_json", None) or getattr(entity, "aliases", None)
    if isinstance(raw_aliases, str):
        try:
            aliases = json.loads(raw_aliases or "[]")
        except ValueError:
            aliases = []
    elif isinstance(raw_aliases, list):
        aliases = raw_aliases
    if _name_in_passage(name, passage, aliases):
        return True
    if source_text and _name_in_passage(name, source_text, aliases) and evidence_validator.is_meaningful_passage(passage):
        return False
    return False


def relationship_passage_supports(predicate, source_name, target_name, passage):
    """Require a directional clause, with the named endpoints as subject and object."""
    connector = CONNECTORS.get(predicate)
    if not connector or not passage or not source_name or not target_name:
        return False
    src_forms = _endpoint_forms(source_name)
    tgt_forms = _endpoint_forms(target_name)
    clean_passage = _clean_text(passage)
    if re.search(r"\broots?\b", clean_passage, re.I):
        if _clean_text(target_name).casefold() == "root surface area":
            tgt_forms = list(dict.fromkeys([*tgt_forms, _mention("surface area")]))
        if _clean_text(source_name).casefold() == "root surface area":
            src_forms = list(dict.fromkeys([*src_forms, _mention("surface area")]))
    if not src_forms or not tgt_forms:
        return False
    src = "(?:" + "|".join(src_forms) + ")"
    tgt = "(?:" + "|".join(tgt_forms) + ")"
    clauses = re.split(r"(?<=[.!?;])\s+|,\s+(?=(?:while|whereas|although)\b)", clean_passage)

    # Bounded gap patterns within a single clause (allows decimals like 0.6 / 2.5% without crossing sentences)
    gap = r"(?:[^.!?;]|\.(?=\d)){0,180}"
    sub_gap = r"(?:[^.!?;]|\.(?=\d)){0,100}"
    active = rf"{src}{gap}(?:{connector}){gap}{tgt}"
    if predicate == "influences":
        trend = r"(?:increases?|decreases?|rises?|falls?|improves?|declines?)"
        active = rf"(?:{active}|(?:when|as)\s+{src}{gap}{trend}{gap}{tgt}{gap}{trend}|{tgt}{gap}{trend}{gap}(?:when|as)\s+{src}{gap}{trend})"
    if predicate in {"depends_on", "constrained_by"}:
        design_limit = (
            r"(?:is|are)\s+based\s+(?:on|upon)" if predicate == "depends_on"
            else r"(?:is|are|was|were)\s+(?:limited|constrained|restricted)\s+by"
        )
        active = rf"(?:{active}|{src}\s+design\s+{design_limit}\s+(?:(?:a|an|the|its)\s+)?{tgt})"
    if predicate == "constrained_by":
        active_limit = r"(?:limit[sd]?|limiting|constrain[sd]?|constraining|restrict[sd]?|restricting|hinder[sd]?|hindering|inhibit[sd]?|inhibiting)"
        active = rf"(?:{active}|{tgt}{gap}{active_limit}{gap}{src})"
    if predicate == "depends_on":
        trend = r"(?:increases?|decreases?|rises?|falls?)"
        change_noun = r"(?:increase|decrease|reduction|rise|change|variation)"
        causal_verb = r"(?:causes?|leads?\s+to|results?\s+in|produces?|increases?|decreases?|improves?|reduces?)"
        active = rf"(?:{active}|{src}{gap}{trend}\s+(?:when|as)\s+(?:a|an|the|its\s+)?{tgt}{gap}{trend}|{change_noun}\s+in\s+{gap}{tgt}{gap}{causal_verb}{gap}{src})"
    if predicate in {"contains", "consists_of"}:
        active = rf"(?:{active}|by\s+(?:[a-z]+ly\s+)?[a-z]+ing\s+{tgt}{sub_gap},\s*{src}|{src}(?:'s)?\s+{tgt})"
    if predicate == "part_of":
        active = rf"(?:{active}|by\s+(?:[a-z]+ly\s+)?[a-z]+ing\s+{src}{sub_gap},\s*{tgt}|{src}\s+(?:of|in|on)\s+(?:the\s+)?{tgt}|{tgt}(?:'s)?\s+{src})"

    passive = None
    if predicate not in STRUCTURAL and predicate not in {"depends_on", "constrained_by", "is_modelled_by"}:
        passive = rf"{tgt}{gap}(?:{PASSIVE_VERBS})\s+(?:by|from|through|via|with)\s+{gap}{src}"
        if predicate in {"influences", "produces"}:
            passive = rf"(?:{passive}|{tgt}{gap}(?:related|attributed)\s+to\s+{gap}{src})"
            # Support action+object targets like "Removal of NO 3 -N" <-> "<src> removed <gap> nitrate"
            tgt_clean = re.sub(r"\s*\([^)]{1,40}\)\s*$", "", _clean_text(target_name)).strip()
            act_match = (
                re.fullmatch(r"(removal|uptake|capture|reduction|production|generation|release)\s+of\s+(.+)", tgt_clean, re.I)
                or re.fullmatch(r"(.+?)\s+(removal|uptake|capture|reduction|production|generation|release)(?:\s+(?:efficiency|rate))?", tgt_clean, re.I)
            )
            if act_match:
                first, second = act_match[1].strip(), act_match[2].strip()
                action_words = {"removal", "uptake", "capture", "reduction", "production", "generation", "release"}
                action, obj_noun = (first.lower(), second) if first.lower() in action_words else (second.lower(), first)
                action_verbs = {
                    "removal": r"removed?|removing|eliminat(?:e[sd]?|ing)",
                    "reduction": r"reduced?|reducing|lower(?:s|ed|ing)?|decreased?|decreasing",
                    "uptake": r"took\s+up|takes?\s+up|taking\s+up|assimilat(?:es?|ed|ing)|absorbed?|absorbing",
                    "capture": r"captured?|capturing|sequester(?:s|ed|ing)?",
                    "production": r"produc(?:es?|ed|ing)",
                    "generation": r"generat(?:es?|ed|ing)|produc(?:es?|ed|ing)",
                    "release": r"releas(?:es?|ed|ing)|emitted?|emitting",
                }.get(action)
                if action_verbs and len(obj_noun) >= 3:
                    obj_syns = {
                        "no3-n": ("no3-n", "no3", "nitrate", "nitrate-n", "nitrate nitrogen"),
                        "no3": ("no3", "no3-n", "nitrate", "nitrate-n"),
                        "nitrate": ("nitrate", "no3-n", "no3", "nitrate-n"),
                    }.get(obj_noun.lower(), (obj_noun,))
                    obj_pat = "(?:" + "|".join(_mention(o) for o in obj_syns) + ")"
                    active = rf"(?:{active}|{src}{gap}(?:{action_verbs}){gap}{obj_pat})"
                    passive = rf"(?:{passive}|{obj_pat}{gap}(?:was|were|is|are|being|been)?\s*(?:{action_verbs})\s+(?:by|from|through|via|with)\s+{gap}{src})"
    elif predicate == "is_modelled_by":
        model_passive = rf"{tgt}{gap}(?:predicts?|describes?|models?|calculates?|estimates?)\s+{gap}{src}"
        model_dev = rf"{tgt}{gap}(?:was\s+|were\s+|is\s+|are\s+)?(?:developed|formulated|fitted|calibrated|validated|applied|proposed|used){gap}(?:for|to|from|in|on|based\s+on){gap}{src}"
        passive = rf"(?:{model_passive}|{model_dev})"

    for clause in clauses:
        if not clause.strip() or NEGATION_RE.search(clause):
            continue
        if re.search(active, clause, re.I):
            return True
        if passive and re.search(passive, clause, re.I):
            return True
    return False


def _valid_relationship(edge, source, target, passage, doc):
    connector = CONNECTORS.get(edge.predicate)
    if not connector or source.id == target.id or edge.direction not in (None, "OUTGOING"):
        return False
    if edge.predicate == "is_modelled_by" and target.layer != "Layer 6: Mathematical Model":
        return False
    if edge.predicate in {"made_of", "fabricated_from"} and target.layer not in {"Layer 3: Component", "Layer 4: Material"}:
        return False
    has_abstract_paper = (
        doc.source_category in {"category1_papers", "category3_datasheets", "category4_reports", "category5_scientific"}
        and len((doc.extracted_text_preview or "").strip()) >= 40
    )
    if edge.predicate not in STRUCTURAL and (doc.source_category == "category2_patents" or (doc.download_status != "DOWNLOADED" and not has_abstract_paper)):
        return False
    if not relationship_passage_supports(edge.predicate, source.name, target.name, passage):
        return False
    from app.models.schemas import ExtractedRelationshipSchema
    relation = ExtractedRelationshipSchema(
        source_entity=source.name,
        target_entity=target.name,
        predicate=edge.predicate,
        explanation=passage,
        evidence_passage=passage,
    )
    return not evidence_validator.validate_relationship(relation, source.layer, target.layer).issues


def _normalize_prop_unit(unit: str | None) -> str:
    raw = unicodedata.normalize("NFKC", (unit or "").strip())
    return _UNIT_NORMALIZATIONS.get(raw.casefold(), raw)


def _valid_property_value(raw_value: str) -> bool:
    cleaned = _clean_text(raw_value or "").replace(",", "")
    return bool(
        re.fullmatch(
            r"[~<>≤≥±+-]?\s*\$?\d+(?:\.\d+)?(?:\s*[x×*]\s*10\^?[+-]?\d+|(?:[eE][-+]?\d+))?(?:\s*-\s*\$?\d+(?:\.\d+)?(?:\s*[x×*]\s*10\^?[+-]?\d+|(?:[eE][-+]?\d+))?)?\s*%?",
            cleaned,
        )
    )


def _model_equation_grounded(model: MathematicalModelModel, passage: str) -> bool:
    eq = _clean_text(model.equation or "")
    eq_low = eq.casefold()
    if (
        not eq
        or "=" not in eq
        or eq_low in evidence_validator.PLACEHOLDER_STRINGS
        or "not specified" in eq_low
        or "not explicitly" in eq_low
    ):
        return False
    lhs, rhs = (side.strip() for side in eq.split("=", 1))
    if not lhs or not rhs or len(lhs) > 40:
        return False
    if eq.count("(") != eq.count(")") or eq.count("{") != eq.count("}"):
        return False
    return bool(passage and not NEGATION_RE.search(passage) and evidence_validator.is_meaningful_passage(passage))


def evaluate_document_candidates(db, doc, source_text, *, close_candidates=False):
    """Promote only eligible rows. Preserve unmatched and rejected evidence for audit."""
    result = {"automatic_entities": 0, "automatic_relationships": 0, "automatic_properties": 0, "automatic_models": 0}
    evidence = db.query(EvidenceRecordModel).filter_by(document_id=doc.id).all()

    def approve(claim, item, claim_type):
        if claim.review_status == "REJECTED":
            return False
        item.human_review_status = "AUTO_VERIFIED"
        if claim.review_status == "APPROVED":
            return False
        db.add(ReviewHistoryModel(
            target_type=claim_type,
            target_id=claim.id,
            previous_status=claim.review_status,
            new_status="APPROVED",
            reviewer=RULE_REVIEWER,
            reviewer_notes=f"Direct source support in evidence {item.id}.",
        ))
        claim.review_status = "APPROVED"
        claim.approved_by = RULE_REVIEWER
        claim.approved_at = utcnow()
        return True

    has_source = bool(
        doc.url
        and doc.url.startswith(("https://", "http://"))
        and source_text
        and not is_access_challenge(source_text)
        and " ".join(source_text.split()).casefold() != " ".join(doc.title.split()).casefold()
    )
    # If full-text file was already removed after verified extraction, honor existing VERIFIED_PASSAGE status
    # unless the passage looks like an access challenge or matches the title only.
    has_full_text_in_memory = (
        bool(doc.full_text_path and Path(doc.full_text_path).exists())
        or doc.download_status != "DOWNLOADED"
    )

    def _is_grounded_item(item) -> bool:
        if not has_source or item.human_review_status == "REJECTED":
            return False
        if item.is_heuristic_generated or is_access_challenge(item.supporting_passage):
            return False
        if not evidence_validator.is_meaningful_passage(item.supporting_passage):
            return False
        if evidence_validator.passage_matches_source(item.supporting_passage, source_text):
            if item.validation_status not in {"VERIFIED_PASSAGE", "VERIFIED", "CONFLICTING_EVIDENCE"}:
                item.validation_status = "VERIFIED_PASSAGE"
            return is_reviewable_source_evidence(item)
        # If local full-text was cleaned up on a previously extracted downloaded doc, trust prior VERIFIED_PASSAGE
        if (
            not has_full_text_in_memory
            and doc.extraction_status == "EXTRACTED"
            and item.validation_status in {"VERIFIED_PASSAGE", "VERIFIED"}
            and is_reviewable_source_evidence(item)
        ):
            return True
        return False

    grounded = [item for item in evidence if _is_grounded_item(item)]

    if grounded:
        rel_ids = {item.relationship_id for item in grounded if item.relationship_id}
        ent_ids = {item.entity_id for item in grounded if item.entity_id}
        prop_ids = {item.property_id for item in grounded if item.property_id}
        mod_ids = {item.model_id for item in grounded if item.model_id}

        rels_by_id = (
            {r.id: r for r in db.query(ExtractedRelationshipModel).filter(ExtractedRelationshipModel.id.in_(rel_ids)).all()}
            if rel_ids else {}
        )
        props_by_id = (
            {p.id: p for p in db.query(ExtractedPropertyModel).filter(ExtractedPropertyModel.id.in_(prop_ids)).all()}
            if prop_ids else {}
        )
        models_by_id = (
            {m.id: m for m in db.query(MathematicalModelModel).filter(MathematicalModelModel.id.in_(mod_ids)).all()}
            if mod_ids else {}
        )
        all_ent_ids = (
            set(ent_ids)
            | {r.source_entity_id for r in rels_by_id.values() if r.source_entity_id}
            | {r.target_entity_id for r in rels_by_id.values() if r.target_entity_id}
            | {p.entity_id for p in props_by_id.values() if p.entity_id}
            | {m.entity_id for m in models_by_id.values() if m.entity_id}
        )
        entities_by_id = (
            {e.id: e for e in db.query(ExtractedEntityModel).filter(ExtractedEntityModel.id.in_(all_ent_ids)).all()}
            if all_ent_ids else {}
        )
        conflicting_rel_ids: set[str] = set()
        conflicting_prop_ids: set[str] = set()
        conflict_filters = []
        if rel_ids:
            conflict_filters.append(EvidenceRecordModel.relationship_id.in_(rel_ids))
        if prop_ids:
            conflict_filters.append(EvidenceRecordModel.property_id.in_(prop_ids))
        if conflict_filters:
            for c_rel_id, c_prop_id in db.query(
                EvidenceRecordModel.relationship_id,
                EvidenceRecordModel.property_id,
            ).filter(
                EvidenceRecordModel.validation_status == "CONFLICTING_EVIDENCE",
                or_(*conflict_filters),
            ).all():
                if c_rel_id:
                    conflicting_rel_ids.add(c_rel_id)
                if c_prop_id:
                    conflicting_prop_ids.add(c_prop_id)
        produces_srcs = {r.source_entity_id for r in rels_by_id.values() if r.predicate == "produces" and r.source_entity_id}
        influences_by_pair = (
            {
                (r.source_entity_id, r.target_entity_id): r
                for r in db.query(ExtractedRelationshipModel).filter(
                    ExtractedRelationshipModel.predicate == "influences",
                    ExtractedRelationshipModel.source_entity_id.in_(produces_srcs),
                ).all()
            }
            if produces_srcs else {}
        )

        # Preserve original extraction; recover weaker directly stated 'influences' when 'produces' was over-claimed.
        for item in list(grounded):
            edge = rels_by_id.get(item.relationship_id) if item.relationship_id else None
            if not edge or edge.predicate != "produces" or edge.review_status == "REJECTED":
                continue
            src = entities_by_id.get(edge.source_entity_id)
            tgt = entities_by_id.get(edge.target_entity_id)
            quote = item.supporting_passage
            if not src or not tgt or not relationship_passage_supports("influences", src.name, tgt.name, quote):
                continue
            if relationship_passage_supports("produces", src.name, tgt.name, quote):
                continue
            if edge.id in conflicting_rel_ids:
                continue
            corrected = influences_by_pair.get((src.id, tgt.id))
            if corrected is None:
                corrected = ExtractedRelationshipModel(
                    source_entity_id=src.id,
                    target_entity_id=tgt.id,
                    predicate="influences",
                    document_id=doc.id,
                    explanation=quote,
                    extraction_method="source_predicate_correction",
                    confidence=edge.confidence,
                    relationship_type=edge.relationship_type,
                    direction=edge.direction or "OUTGOING",
                )
                if not _valid_relationship(corrected, src, tgt, quote, doc):
                    continue
                db.add(corrected)
                db.flush()
                rels_by_id[corrected.id] = corrected
                influences_by_pair[(src.id, tgt.id)] = corrected
            if corrected.review_status == "REJECTED" or any(ev.relationship_id == corrected.id and ev.supporting_passage == quote for ev in evidence):
                continue
            support = EvidenceRecordModel(
                relationship_id=corrected.id,
                document_id=doc.id,
                source_title=item.source_title,
                original_url=item.original_url,
                supporting_passage=quote,
                evidence_category=item.evidence_category,
                validation_status=item.validation_status,
                human_review_status="PENDING",
                is_heuristic_generated=False,
            )
            db.add(support)
            evidence.append(support)
            grounded.append(support)

        # A verified relation can carry the identical passage as each endpoint's evidence.
        for item in list(grounded):
            edge = rels_by_id.get(item.relationship_id) if item.relationship_id else None
            if not edge or edge.review_status == "REJECTED":
                continue
            src = entities_by_id.get(edge.source_entity_id)
            tgt = entities_by_id.get(edge.target_entity_id)
            if not src or not tgt:
                continue
            passage = _clean_text(item.supporting_passage)
            if not _valid_relationship(edge, src, tgt, passage, doc):
                continue
            for endpoint in (src, tgt):
                if endpoint.review_status in {"APPROVED", "REJECTED"}:
                    continue
                if not _valid_entity(endpoint, passage):
                    continue
                existing = next(
                    (ev for ev in evidence if ev.entity_id == endpoint.id and not ev.property_id and ev.supporting_passage == item.supporting_passage),
                    None,
                )
                if existing is not None:
                    continue
                endpoint_evidence = EvidenceRecordModel(
                    entity_id=endpoint.id,
                    document_id=doc.id,
                    source_title=item.source_title,
                    original_url=item.original_url,
                    supporting_passage=item.supporting_passage,
                    evidence_category=item.evidence_category,
                    validation_status="VERIFIED_PASSAGE",
                    human_review_status="PENDING",
                    is_heuristic_generated=False,
                )
                db.add(endpoint_evidence)
                evidence.append(endpoint_evidence)
                grounded.append(endpoint_evidence)
        db.flush()

        for item in grounded:
            if not item.entity_id or item.property_id or item.relationship_id or item.model_id:
                continue
            entity = entities_by_id.get(item.entity_id)
            if entity and _valid_entity(entity, _clean_text(item.supporting_passage)) and approve(entity, item, "ENTITY"):
                if not (entity.description or "").strip():
                    entity.description = item.supporting_passage
                result["automatic_entities"] += 1
        db.flush()

        for item in grounded:
            if not item.relationship_id:
                continue
            edge = rels_by_id.get(item.relationship_id)
            if not edge or edge.review_status == "REJECTED":
                continue
            source = entities_by_id.get(edge.source_entity_id)
            target = entities_by_id.get(edge.target_entity_id)
            if not source or not target:
                continue
            # If an endpoint belongs to another doc and is still unapproved, promote it when grounded in this passage or its own source
            for endpoint in (source, target):
                if endpoint.review_status not in {"APPROVED", "REJECTED"} and _valid_entity(endpoint, _clean_text(item.supporting_passage)):
                    endpoint.review_status = "APPROVED"
                    endpoint.approved_by = RULE_REVIEWER
                    endpoint.approved_at = utcnow()
                    result["automatic_entities"] += 1
            if any(entity.review_status != "APPROVED" for entity in (source, target)):
                continue
            if edge.id in conflicting_rel_ids:
                continue
            passage = _clean_text(item.supporting_passage)
            if _valid_relationship(edge, source, target, passage, doc) and approve(edge, item, "RELATIONSHIP"):
                if not (edge.explanation or "").strip():
                    edge.explanation = item.supporting_passage
                result["automatic_relationships"] += 1

        has_scientific_source = doc.download_status == "DOWNLOADED" or (
            doc.source_category in {"category1_papers", "category3_datasheets", "category4_reports", "category5_scientific"}
            and len((doc.extracted_text_preview or "").strip()) >= 40
        )

        for item in grounded:
            if not item.property_id or not has_scientific_source or doc.source_category == "category2_patents":
                continue
            prop = props_by_id.get(item.property_id)
            prop_entity = entities_by_id.get(prop.entity_id) if prop and prop.entity_id else None
            if not prop or not prop_entity or prop_entity.review_status != "APPROVED" or NEGATION_RE.search(item.supporting_passage):
                continue
            if prop.id in conflicting_prop_ids:
                continue
            norm_unit = _normalize_prop_unit(prop.unit)
            val_clean = _clean_text(prop.value)
            if not _valid_property_value(val_clean):
                continue
            if norm_unit and norm_unit not in evidence_validator.VALID_UNITS and norm_unit != "dimensionless":
                continue
            passage = _clean_text(item.supporting_passage)
            val_num = val_clean.rstrip("%").strip()
            val_compact = val_num.replace(",", "").replace(" ", "")
            passage_compact = passage.replace(",", "").replace(" ", "")
            val_regex = _mention(val_num) if val_num else _mention(val_clean)
            entity_grounded = _name_in_passage(prop_entity.name, passage) or _name_in_passage(prop_entity.name, source_text)
            value_in_passage = bool(re.search(val_regex, passage, re.I)) or (bool(val_compact) and val_compact in passage_compact)
            norm_passage_units = re.sub(r"\bmohm[\s*·]*cm2\b", "mOhm*cm^2", re.sub(r"\bohm[\s*·]*cm\b", "Ohm*cm", passage, flags=re.I), flags=re.I)
            unit_or_name_in_passage = (
                bool(norm_unit and (
                    (norm_unit == "%" and "%" in passage)
                    or re.search(_mention(norm_unit), norm_passage_units, re.I)
                    or (norm_unit == "per acre" and "acre" in passage.casefold())
                ))
                or _name_in_passage(prop.property_name, passage)
            )
            if entity_grounded and value_in_passage and unit_or_name_in_passage and approve(prop, item, "PROPERTY"):
                result["automatic_properties"] += 1

        if mod_ids and has_scientific_source and doc.source_category != "category2_patents":
            doc_approved_entities = (
                db.query(ExtractedEntityModel)
                .filter(ExtractedEntityModel.document_id == doc.id, ExtractedEntityModel.review_status == "APPROVED")
                .all()
            )
            for item in grounded:
                if not item.model_id:
                    continue
                model = models_by_id.get(item.model_id)
                if not model:
                    continue
                passage = _clean_text(item.supporting_passage)
                if not _model_equation_grounded(model, passage):
                    continue
                entity = entities_by_id.get(model.entity_id) if model.entity_id else None
                if entity is None:
                    # Link unattached model to a matching approved entity in this document
                    for cand in doc_approved_entities:
                        if _name_in_passage(cand.name, model.model_name) or _name_in_passage(cand.name, passage):
                            entity = cand
                            model.entity_id = cand.id
                            break
                    if entity is None and doc_approved_entities:
                        layer1 = next((c for c in doc_approved_entities if c.layer == "Layer 1: Product"), None)
                        entity = layer1 or doc_approved_entities[0]
                        model.entity_id = entity.id
                if entity and entity.review_status != "APPROVED":
                    continue
                if approve(model, item, "MODEL"):
                    result["automatic_models"] += 1

    if close_candidates:
        db.flush()
        insufficient = 0
        for model in (ExtractedEntityModel, ExtractedRelationshipModel, ExtractedPropertyModel, MathematicalModelModel):
            insufficient += db.query(model).filter(
                model.document_id == doc.id,
                model.review_status.in_(["PENDING", "NEEDS_REVIEW"]),
            ).update({model.review_status: INSUFFICIENT_EVIDENCE}, synchronize_session="fetch")
        for item in evidence:
            if item.human_review_status in {"PENDING", "NEEDS_REVIEW"}:
                item.human_review_status = INSUFFICIENT_EVIDENCE
        result["automatically_insufficient"] = insufficient
    return result
