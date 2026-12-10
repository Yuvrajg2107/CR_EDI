def test_replacement_relevance_and_directional_evidence():
    from app.validation.automatic_knowledge import relationship_passage_supports
    from app.jobs.workers import _research_source_matches
    q = "Replace a straight overflow weir with a labyrinth weir on an irrigation reservoir. How does water depth affect discharge capacity?"
    assert not _research_source_matches(q, "Water reservoir in a planetary system", "")
    assert _research_source_matches(q, "Discharge capacity of labyrinth weirs", "")
    quote = "The discharge coefficient Cd increases when L/B ratio increases."
    assert relationship_passage_supports("depends_on", "Discharge Coefficient (Cd)", "L/B ratio", quote)
    assert not relationship_passage_supports("depends_on", "L/B ratio", "Discharge Coefficient (Cd)", quote)
    quote = "Labyrinth weirs provide an effective means to increase the spillway discharge capacity of dams."
    assert relationship_passage_supports("influences", "Labyrinth Weir", "Discharge Capacity", quote)
    assert not relationship_passage_supports("produces", "Labyrinth Weir", "Discharge Capacity", quote)
    assert not relationship_passage_supports("influences", "Labyrinth Weir", "Discharge Capacity", "It is not true that " + quote)


def test_repeat_search_prefers_new_relevant_evidence(monkeypatch):
    from types import SimpleNamespace as Row
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.jobs.workers import _expand_repeated_sources, discovery_engine
    from app.models.database import Base, DocumentRecord
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    query = "Replace a straight weir with a labyrinth weir on a water reservoir."
    old = Row(title="Labyrinth weir discharge")
    fresh = Row(title="Labyrinth weir equations", abstract="", download_url="https://example.org/paper")
    unrelated = Row(title="Water reservoir on Mars", abstract="", download_url="https://example.org/other")
    with Session(engine) as db:
        db.add(DocumentRecord(title=old.title, url="https://example.org/old", source_name="journal", source_category="category1_papers"))
        db.flush()
        monkeypatch.setattr(discovery_engine, "execute_discovery", lambda **kw: [old, unrelated, fresh, fresh])
        assert _expand_repeated_sources(db, query, [old], None, 2) == [fresh]
        monkeypatch.setattr(discovery_engine, "execute_discovery", lambda **kw: [old])
        assert _expand_repeated_sources(db, query, [old], None, 2) == [old]

def test_installation_search_rejects_sources_that_only_share_the_setting():
    from app.jobs.workers import _research_source_matches

    query = "Install a floating treatment wetland in a stormwater retention pond. What affects nitrate removal?"
    assert not _research_source_matches(query, "Critical percolation threshold restricts Arctic sea ice melt pond coverage", "Properties of melt ponds.")
    assert _research_source_matches(query, "Nitrate removal by floating treatment wetlands", "A field investigation.")


def test_source_statement_supports_a_scoped_contribution():
    from types import SimpleNamespace
    from app.validation.automatic_knowledge import _valid_entity, relationship_passage_supports

    source = "Floating Treatment Wetland (FTW)"
    declaration = "Floating treatment wetland (FTW) is a nature-based solution for stormwater treatment."
    assert _valid_entity(SimpleNamespace(name=source, layer="Layer 1: Product"), declaration)
    passage = "The FTWs contributed to the removal of nitrate from the test pond."
    assert relationship_passage_supports("influences", source, "Removal of nitrate", passage)
    assert not relationship_passage_supports("influences", "Removal of nitrate", source, passage)
    assert not relationship_passage_supports("influences", source, "Removal of nitrate", "The FTWs did not contribute to the removal of nitrate.")

def test_conditional_query_requires_the_technology_in_source():
    from app.jobs.workers import _research_source_matches
    q = "If a mobile phone battery can store twice as much energy and charge faster, what controls heat?"
    assert not _research_source_matches(q, "Dynamics of the mobile phone network", "Societal use of mobile phones.")
    assert _research_source_matches(q, "Mobile phone batteries and charge rate limits", "Thermal measurements of batteries.")
