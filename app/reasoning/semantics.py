"""Semantic Dependency Registry mapping ControlledPredicates to reasoning operations (WP1 / WP4 / WP5)."""

from dataclasses import dataclass
from typing import Dict


@dataclass(frozen=True)
class PredicateSemantics:
    predicate: str
    category: str  # causal_influence | parameter_dependency | constraint | model_binding | structural | principle
    forward_allowed: bool
    backward_allowed: bool
    forward_direction: str  # "source_to_target" | "target_to_source" | "none"
    backward_direction: str  # "target_to_source" | "source_to_target" | "none"


# Structural predicates (contains, consists_of, made_of, part_of, fabricated_from, connected_to)
# are NEVER promoted to causal influence automatically (T14).
PREDICATE_SEMANTICS_REGISTRY: Dict[str, PredicateSemantics] = {
    "influences": PredicateSemantics("influences", "causal_influence", True, True, "source_to_target", "target_to_source"),
    "drives": PredicateSemantics("drives", "causal_influence", True, True, "source_to_target", "target_to_source"),
    "controls": PredicateSemantics("controls", "causal_influence", True, True, "source_to_target", "target_to_source"),
    "produces": PredicateSemantics("produces", "causal_influence", True, True, "source_to_target", "target_to_source"),
    "enables": PredicateSemantics("enables", "causal_influence", True, True, "source_to_target", "target_to_source"),
    "emits": PredicateSemantics("emits", "causal_influence", True, True, "source_to_target", "target_to_source"),
    "absorbs": PredicateSemantics("absorbs", "causal_influence", True, True, "source_to_target", "target_to_source"),
    "converts": PredicateSemantics("converts", "causal_influence", True, True, "source_to_target", "target_to_source"),
    "transmits": PredicateSemantics("transmits", "causal_influence", True, True, "source_to_target", "target_to_source"),
    "conducts": PredicateSemantics("conducts", "causal_influence", True, True, "source_to_target", "target_to_source"),
    "dissipates_heat": PredicateSemantics("dissipates_heat", "causal_influence", True, True, "source_to_target", "target_to_source"),
    "interacts_with": PredicateSemantics("interacts_with", "causal_influence", True, True, "source_to_target", "target_to_source"),
    # Parameter dependency: target depends on source (A depends_on B => B -> A forward, A -> B backward)
    "depends_on": PredicateSemantics("depends_on", "parameter_dependency", True, True, "target_to_source", "source_to_target"),
    # Physical constraint: A constrained_by B => B constrains A
    "constrained_by": PredicateSemantics("constrained_by", "constraint", False, True, "none", "source_to_target"),
    # Model / Principle bindings: retrieve mechanism/model, not causal on their own
    "is_modelled_by": PredicateSemantics("is_modelled_by", "model_binding", False, False, "none", "none"),
    "characterized_by": PredicateSemantics("characterized_by", "model_binding", False, False, "none", "none"),
    "governed_by": PredicateSemantics("governed_by", "principle", False, False, "none", "none"),
    # Structural / material associations: context only unless a separate causal link exists
    "contains": PredicateSemantics("contains", "structural", False, False, "none", "none"),
    "consists_of": PredicateSemantics("consists_of", "structural", False, False, "none", "none"),
    "part_of": PredicateSemantics("part_of", "structural", False, False, "none", "none"),
    "made_of": PredicateSemantics("made_of", "structural", False, False, "none", "none"),
    "fabricated_from": PredicateSemantics("fabricated_from", "structural", False, False, "none", "none"),
    "connected_to": PredicateSemantics("connected_to", "structural", False, False, "none", "none"),
}


def get_predicate_semantics(predicate: str) -> PredicateSemantics:
    key = (predicate or "").strip().lower()
    if key in PREDICATE_SEMANTICS_REGISTRY:
        return PREDICATE_SEMANTICS_REGISTRY[key]
    # Unknown predicates must NEVER become causal by default
    return PredicateSemantics(
        predicate=key or "unknown",
        category="unknown",
        forward_allowed=False,
        backward_allowed=False,
        forward_direction="none",
        backward_direction="none",
    )

