"""Main FastAPI Application Entrypoint with Lifespan Recovery and Approved Graph Sync."""

from contextlib import asynccontextmanager
from pathlib import Path
import threading
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from app.agents.db_integrator import database_integration_agent
from app.agents.domain_manager import domain_manager
from app.agents.master_orchestrator import master_orchestrator
from app.api.routes import router as api_router
from app.core.config import settings
from app.core.logging_config import logger
from app.database.session import SessionLocal, init_db
from app.jobs.queue import job_queue
from app.jobs.workers import (
    run_discovery_and_collection_job,
    run_discovery_and_extraction_job,
    run_extraction_job,
)
from app.models.database import (
    ExtractedEntityModel,
    ExtractedRelationshipModel,
    MathematicalModelModel,
    ResearchHistoryModel,
)
from app.storage.archive_manager import archive_manager
from app.validation.data_quality import quarantine_unverified_legacy_records


def seed_baseline_knowledge():
    """Seed initial authoritative engineering knowledge across the Six Layers if DB is empty."""
    with SessionLocal() as db:
        if db.query(ExtractedEntityModel).count() > 0:
            return

        logger.info("Seeding baseline six-layer engineering knowledge base...")

        prod = ExtractedEntityModel(
            name="LED Television",
            normalized_name="Led Television",
            layer="Layer 1: Product",
            category="Consumer Optoelectronics",
            description="Solid-state flat panel television system using LED/micro-LED arrays for backlighting and emissive illumination.",
            technical_function="High-dynamic-range visual display with integrated audio and digital signal processing.",
            review_status="APPROVED",
            extraction_method="BASELINE_SEED",
            approved_by="baseline_seed",
            confidence=0.98,
        )
        db.add(prod)
        db.flush()

        sub1 = ExtractedEntityModel(
            name="Power Management Subsystem",
            normalized_name="Power Management Subsystem",
            layer="Layer 2: Subsystem",
            category="Switched-Mode Power Conversion",
            description="Regulates AC mains voltage down to stabilized low-voltage DC rails (12V, 5V, 3.3V) for driver electronics and backlight arrays.",
            technical_function="High-efficiency DC-DC and AC-DC voltage conversion.",
            review_status="APPROVED",
            extraction_method="BASELINE_SEED",
            approved_by="baseline_seed",
            confidence=0.96,
        )
        sub2 = ExtractedEntityModel(
            name="Display & Backlight Subsystem",
            normalized_name="Display & Backlight Subsystem",
            layer="Layer 2: Subsystem",
            category="Optoelectronic Display",
            description="Provides uniform planar luminance through matrix-addressed LED backlight arrays and diffuser wave guides.",
            technical_function="Controlled spatial photon emission.",
            review_status="APPROVED",
            extraction_method="BASELINE_SEED",
            approved_by="baseline_seed",
            confidence=0.96,
        )
        sub3 = ExtractedEntityModel(
            name="Thermal Dissipation Subsystem",
            normalized_name="Thermal Dissipation Subsystem",
            layer="Layer 2: Subsystem",
            category="Heat Transfer & Enclosure",
            description="Conducts and radiates parasitic heat away from semiconductor junctions to the ambient environment.",
            technical_function="Thermal impedance minimization.",
            review_status="APPROVED",
            extraction_method="BASELINE_SEED",
            approved_by="baseline_seed",
            confidence=0.95,
        )
        db.add_all([sub1, sub2, sub3])
        db.flush()

        comp1 = ExtractedEntityModel(
            name="Power MOSFET Switch",
            normalized_name="Power Mosfet Switch",
            layer="Layer 3: Component",
            category="Semiconductor Power Switch",
            description="High-voltage metal-oxide-semiconductor field-effect transistor executing high-frequency pulse-width modulation.",
            technical_function="Low-loss power switching.",
            review_status="APPROVED",
            extraction_method="BASELINE_SEED",
            approved_by="baseline_seed",
            confidence=0.95,
        )
        comp2 = ExtractedEntityModel(
            name="High-Power InGaN LED Chip",
            normalized_name="High-Power Ingan Led Chip",
            layer="Layer 3: Component",
            category="Solid-State Emitter",
            description="Direct bandgap semiconductor diode emitting high-lumen optical flux under forward bias current.",
            technical_function="Electrical-to-optical photon conversion.",
            review_status="APPROVED",
            extraction_method="BASELINE_SEED",
            approved_by="baseline_seed",
            confidence=0.96,
        )
        comp3 = ExtractedEntityModel(
            name="Extruded Aluminium Heat Sink",
            normalized_name="Extruded Aluminium Heat Sink",
            layer="Layer 3: Component",
            category="Passive Thermal Conductor",
            description="Finned metallic structure maximizing convection surface area for heat transfer.",
            technical_function="Passive convective heat dissipation.",
            review_status="APPROVED",
            extraction_method="BASELINE_SEED",
            approved_by="baseline_seed",
            confidence=0.95,
        )
        db.add_all([comp1, comp2, comp3])
        db.flush()

        mat1 = ExtractedEntityModel(
            name="Gallium Nitride",
            normalized_name="Gallium Nitride",
            layer="Layer 4: Material",
            category="Wide Bandgap III-V Semiconductor",
            description="Direct bandgap crystalline semiconductor compound with high breakdown electric field (3.3 MV/cm) and high electron saturation velocity.",
            technical_function="High-frequency, high-temperature power semiconductor channel.",
            review_status="APPROVED",
            extraction_method="BASELINE_SEED",
            approved_by="baseline_seed",
            confidence=0.98,
        )
        mat2 = ExtractedEntityModel(
            name="Silicon",
            normalized_name="Silicon",
            layer="Layer 4: Material",
            category="Group IV Semiconductor",
            description="Standard indirect bandgap semiconductor material utilized in microelectronics and power switches.",
            technical_function="Bulk semiconductor substrate.",
            review_status="APPROVED",
            extraction_method="BASELINE_SEED",
            approved_by="baseline_seed",
            confidence=0.98,
        )
        mat3 = ExtractedEntityModel(
            name="Aluminium Alloy 6063",
            normalized_name="Aluminium Alloy 6063",
            layer="Layer 4: Material",
            category="Metallic Thermal Conductor",
            description="Architectural extruded alloy with thermal conductivity of ~200 W/(m*K).",
            technical_function="High-conductivity heat sink structure.",
            review_status="APPROVED",
            extraction_method="BASELINE_SEED",
            approved_by="baseline_seed",
            confidence=0.97,
        )
        db.add_all([mat1, mat2, mat3])
        db.flush()

        prin1 = ExtractedEntityModel(
            name="Electroluminescence",
            normalized_name="Electroluminescence",
            layer="Layer 5: Physical/Chemical Principle",
            category="Optoelectronic Phenomenon",
            description="Optical and electrical phenomenon in which a material emits light in response to the passage of an electric current or a strong electric field.",
            technical_function="Spontaneous radiative electron-hole recombination.",
            review_status="APPROVED",
            extraction_method="BASELINE_SEED",
            approved_by="baseline_seed",
            confidence=0.99,
        )
        prin2 = ExtractedEntityModel(
            name="Joule Heating",
            normalized_name="Joule Heating",
            layer="Layer 5: Physical/Chemical Principle",
            category="Thermodynamic Loss",
            description="Process by which the passage of an electric current through an electrical conductor produces thermal energy (I^2 * R).",
            technical_function="Resistive electrical-to-thermal energy conversion.",
            review_status="APPROVED",
            extraction_method="BASELINE_SEED",
            approved_by="baseline_seed",
            confidence=0.99,
        )
        prin3 = ExtractedEntityModel(
            name="Fourier Heat Conduction",
            normalized_name="Fourier Heat Conduction",
            layer="Layer 5: Physical/Chemical Principle",
            category="Thermal Transport",
            description="Fundamental law governing conductive heat flux proportional to negative temperature gradient.",
            technical_function="Directional thermal dissipation.",
            review_status="APPROVED",
            extraction_method="BASELINE_SEED",
            approved_by="baseline_seed",
            confidence=0.99,
        )
        db.add_all([prin1, prin2, prin3])
        db.flush()

        mod1 = MathematicalModelModel(
            model_name="Fourier Law of Thermal Conduction",
            equation="q = -k * \\nabla T",
            notation="LaTeX",
            variables_json='{"q": "Heat flux vector", "k": "Thermal conductivity", "T": "Temperature gradient"}',
            units_json='{"q": "W/m^2", "k": "W/(m*K)", "T": "K"}',
            assumptions="Isotropic, homogeneous media under steady-state conduction.",
            model_type="THEORETICAL",
            confidence=0.98,
            review_status="APPROVED",
            extraction_method="BASELINE_SEED",
            approved_by="baseline_seed",
        )
        mod2 = MathematicalModelModel(
            model_name="Shockley Diode Characteristic Equation",
            equation="I = I_s * (e^{\\frac{q V}{n k_B T}} - 1)",
            notation="LaTeX",
            variables_json='{"I": "Current", "I_s": "Reverse saturation current", "V": "Applied voltage", "k_B": "Boltzmann constant", "T": "Absolute temperature"}',
            units_json='{"I": "A", "V": "V", "k_B": "J/K", "T": "K"}',
            assumptions="Ideal one-dimensional p-n junction with low injection level.",
            model_type="THEORETICAL",
            confidence=0.98,
            review_status="APPROVED",
            extraction_method="BASELINE_SEED",
            approved_by="baseline_seed",
        )
        db.add_all([mod1, mod2])
        db.flush()

        rels = [
            ExtractedRelationshipModel(source_entity_id=prod.id, target_entity_id=sub1.id, predicate="contains", explanation="LED TV incorporates power management subsystem.", review_status="APPROVED", extraction_method="BASELINE_SEED", approved_by="baseline_seed"),
            ExtractedRelationshipModel(source_entity_id=prod.id, target_entity_id=sub2.id, predicate="contains", explanation="LED TV incorporates display backlight subsystem.", review_status="APPROVED", extraction_method="BASELINE_SEED", approved_by="baseline_seed"),
            ExtractedRelationshipModel(source_entity_id=prod.id, target_entity_id=sub3.id, predicate="contains", explanation="LED TV incorporates thermal dissipation subsystem.", review_status="APPROVED", extraction_method="BASELINE_SEED", approved_by="baseline_seed"),
            ExtractedRelationshipModel(source_entity_id=sub1.id, target_entity_id=comp1.id, predicate="contains", explanation="Power management subsystem employs MOSFET switches.", review_status="APPROVED", extraction_method="BASELINE_SEED", approved_by="baseline_seed"),
            ExtractedRelationshipModel(source_entity_id=sub2.id, target_entity_id=comp2.id, predicate="contains", explanation="Display backlight employs InGaN LED chips.", review_status="APPROVED", extraction_method="BASELINE_SEED", approved_by="baseline_seed"),
            ExtractedRelationshipModel(source_entity_id=sub3.id, target_entity_id=comp3.id, predicate="contains", explanation="Thermal subsystem employs extruded heat sinks.", review_status="APPROVED", extraction_method="BASELINE_SEED", approved_by="baseline_seed"),
            ExtractedRelationshipModel(source_entity_id=comp1.id, target_entity_id=mat1.id, predicate="made_of", explanation="Next-gen power MOSFET is fabricated from Gallium Nitride.", review_status="APPROVED", extraction_method="BASELINE_SEED", approved_by="baseline_seed"),
            ExtractedRelationshipModel(source_entity_id=comp1.id, target_entity_id=mat2.id, predicate="made_of", explanation="Standard power MOSFET is fabricated from Silicon.", review_status="APPROVED", extraction_method="BASELINE_SEED", approved_by="baseline_seed"),
            ExtractedRelationshipModel(source_entity_id=comp2.id, target_entity_id=mat1.id, predicate="made_of", explanation="InGaN blue emitter uses Gallium Nitride crystalline structure.", review_status="APPROVED", extraction_method="BASELINE_SEED", approved_by="baseline_seed"),
            ExtractedRelationshipModel(source_entity_id=comp3.id, target_entity_id=mat3.id, predicate="made_of", explanation="Heat sink is fabricated from Aluminium Alloy 6063.", review_status="APPROVED", extraction_method="BASELINE_SEED", approved_by="baseline_seed"),
            ExtractedRelationshipModel(source_entity_id=comp2.id, target_entity_id=prin1.id, predicate="governed_by", explanation="LED light output is governed by electroluminescence.", review_status="APPROVED", extraction_method="BASELINE_SEED", approved_by="baseline_seed"),
            ExtractedRelationshipModel(source_entity_id=comp1.id, target_entity_id=prin2.id, predicate="governed_by", explanation="Switching resistive loss is governed by Joule heating.", review_status="APPROVED", extraction_method="BASELINE_SEED", approved_by="baseline_seed"),
            ExtractedRelationshipModel(source_entity_id=comp3.id, target_entity_id=prin3.id, predicate="governed_by", explanation="Heat dissipation is governed by Fourier heat conduction.", review_status="APPROVED", extraction_method="BASELINE_SEED", approved_by="baseline_seed"),
        ]
        db.add_all(rels)
        db.commit()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logger.info("Initializing ChainReaction Platform database, migrations, and graph...")
    init_db()
    seed_baseline_knowledge()
    with SessionLocal() as db:
        domain_manager.ensure_seeded(db)
        stale_hist = db.query(ResearchHistoryModel).filter(ResearchHistoryModel.outcome_status == "RUNNING").all()
        for h in stale_hist:
            h.outcome_status = "INTERRUPTED_ON_RESTART"
            h.outcome_summary = (h.outcome_summary or "") + " [Interrupted by server restart]"
        if stale_hist:
            db.commit()
        q_stats = quarantine_unverified_legacy_records(db)
        if sum(q_stats.values()) > 0:
            logger.info(f"Phase 10 reversible data quality isolation applied: {q_stats}")
        database_integration_agent.sync_approved_to_graph(db)

    job_queue.register_handler("DISCOVERY_AND_EXTRACTION", run_discovery_and_extraction_job)
    job_queue.register_handler("DISCOVERY_AND_COLLECTION", run_discovery_and_collection_job)
    job_queue.register_handler("EXTRACTION", run_extraction_job)
    job_queue.recover_stale_jobs()
    job_queue.start_dispatcher(interval_seconds=15.0)

    if settings.GOOGLE_DRIVE_ARCHIVE_ENABLED and archive_manager.get_drive_root() is not None:
        def _startup_archive_recovery():
            try:
                with SessionLocal() as adb:
                    res = archive_manager.archive_pending_documents(adb)
                    logger.info(f"Startup archive recovery completed: {res}")
            except Exception as exc:
                logger.warning(f"Startup archive recovery error: {exc}")
        threading.Thread(target=_startup_archive_recovery, name="CR-ArchiveRecovery", daemon=True).start()

    if settings.BACKGROUND_AGENTS_ENABLED and settings.BACKGROUND_AUTO_START:
        master_orchestrator.start(owner="web_server")

    logger.info("System startup complete. Ready to serve requests.")
    yield
    logger.info("Shutting down ChainReaction Platform gracefully...")
    master_orchestrator.stop(owner="web_server")
    job_queue.shutdown(wait=False)


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.VERSION,
    description="ChainReaction of Innovation: Multi-Layer Engineering Knowledge Representation & Autonomous Intelligence Platform",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:8000", "http://localhost:8000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.API_V1_STR)

WEB_DIR = Path(__file__).parent / "web"


@app.get("/")
def serve_index():
    """Serve the single-page dashboard application."""
    return FileResponse(WEB_DIR / "index.html")
