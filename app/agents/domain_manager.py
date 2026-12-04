"""Universal 14-domain engineering registry and autonomous coverage balancer."""

import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.core.logging_config import logger
from app.models.database import (
    DocumentRecord,
    EngineeringDomainModel,
    ExtractedEntityModel,
)


DEFAULT_ENGINEERING_DOMAINS: List[Dict[str, Any]] = [
    {
        "name": "Semiconductor & Power Electronics",
        "keywords": ["sic", "gan", "mosfet", "igbt", "semiconductor", "inverter", "rectifier", "wafer", "wide bandgap", "transistor"],
        "priority_weight": 1.2,
    },
    {
        "name": "Battery, Energy Storage & Fuel Cells",
        "keywords": ["battery", "solid-state", "lithium", "sodium-ion", "cathode", "anode", "electrolyte", "fuel cell", "supercapacitor", "bms"],
        "priority_weight": 1.2,
    },
    {
        "name": "Electric Motors, Drives & Powertrains",
        "keywords": ["motor", "stator", "rotor", "traction", "powertrain", "pmsm", "axial flux", "winding", "servo", "drivetrain"],
        "priority_weight": 1.1,
    },
    {
        "name": "Thermal Management & Cryogenics",
        "keywords": ["thermal", "heat sink", "vapor chamber", "cold plate", "cryogenic", "phase change", "heat pipe", "cooling", "TIM"],
        "priority_weight": 1.1,
    },
    {
        "name": "Aerospace, Propulsion & Avionics",
        "keywords": ["aerospace", "propulsion", "turbine", "avionics", "rocket", "thruster", "hypersonic", "uav", "flight control", "composite airframe"],
        "priority_weight": 1.0,
    },
    {
        "name": "Robotics, Mechatronics & Autonomous Systems",
        "keywords": ["robot", "actuator", "lidar", "slam", "mechatronics", "autonomous", "manipulator", "kinematics", "cobot", "drone"],
        "priority_weight": 1.1,
    },
    {
        "name": "Advanced Materials, Composites & Metallurgy",
        "keywords": ["alloy", "ceramic", "composite", "graphene", "metamaterial", "carbon fiber", "titanium", "polymer", "metallurgy", "nanomaterial"],
        "priority_weight": 1.1,
    },
    {
        "name": "Renewable Energy & Smart Grid Systems",
        "keywords": ["solar", "photovoltaic", "perovskite", "wind turbine", "microgrid", "hvdc", "grid-forming", "electrolyzer", "smart grid", "mppt"],
        "priority_weight": 1.1,
    },
    {
        "name": "Photonics, Sensors & Quantum Devices",
        "keywords": ["photonic", "laser", "mems", "sensor", "quantum", "optical", "waveguide", "interferometer", "cmos", "lidar"],
        "priority_weight": 1.0,
    },
    {
        "name": "Industrial Automation & Control Systems",
        "keywords": ["plc", "scada", "mpc", "pid", "digital twin", "predictive maintenance", "industrial iot", "fieldbus", "control loop"],
        "priority_weight": 1.0,
    },
    {
        "name": "Biomedical Devices & Microfluidics",
        "keywords": ["biomedical", "microfluidic", "implant", "biosensor", "catheter", "prosthetic", "biocompatible", "pacemaker", "lab-on-chip"],
        "priority_weight": 1.0,
    },
    {
        "name": "Telecommunications, RF & Edge Computing",
        "keywords": ["5g", "6g", "mmwave", "antenna", "rf", "phased array", "edge ai", "fpga", "transceiver", "beamforming"],
        "priority_weight": 1.0,
    },
    {
        "name": "Chemical Process & Catalysis Engineering",
        "keywords": ["catalyst", "reactor", "membrane", "electrolysis", "carbon capture", "ammonia", "hydrogen", "zeolite", "distillation"],
        "priority_weight": 1.0,
    },
    {
        "name": "Structural, Civil & Smart Infrastructure",
        "keywords": ["structural", "concrete", "seismic", "bridge", "smart grid", "geotechnical", "vibration damping", "carbon-negative cement", "monitoring"],
        "priority_weight": 0.9,
    },
]


class EngineeringDomainManager:
    """Manages the 14 universal engineering domains and balances autonomous research coverage."""

    def ensure_seeded(self, db: Session) -> int:
        """Idempotently seed all 14 default engineering domains."""
        existing = {
            row.name: row
            for row in db.query(EngineeringDomainModel).all()
        }
        added = 0
        for item in DEFAULT_ENGINEERING_DOMAINS:
            if item["name"] not in existing:
                db.add(
                    EngineeringDomainModel(
                        name=item["name"],
                        keywords_json=json.dumps(item["keywords"]),
                        priority_weight=item["priority_weight"],
                        enabled=True,
                    )
                )
                added += 1
        if added:
            db.commit()
            logger.info(f"Seeded {added} engineering domain(s) into domain registry.")
        return added

    def refresh_coverage(self, db: Session) -> List[Dict[str, Any]]:
        """Recompute real approved entity & document counts per domain from SQLite."""
        self.ensure_seeded(db)
        domains = db.query(EngineeringDomainModel).all()
        approved_entities = (
            db.query(ExtractedEntityModel)
            .filter(ExtractedEntityModel.review_status == "APPROVED")
            .all()
        )
        documents = db.query(DocumentRecord).all()

        for dom in domains:
            keywords = [str(k).lower() for k in json.loads(dom.keywords_json or "[]") if str(k).strip()]
            ent_count = 0
            for ent in approved_entities:
                blob = f"{ent.name or ''} {ent.description or ''} {ent.layer or ''}".lower()
                if any(kw in blob for kw in keywords):
                    ent_count += 1
            doc_count = 0
            for doc in documents:
                blob = f"{doc.title or ''} {doc.source_category or ''} {doc.source_name or ''}".lower()
                if any(kw in blob for kw in keywords):
                    doc_count += 1
            dom.approved_entity_count = ent_count
            dom.document_count = doc_count

        db.commit()
        return [self.serialize_domain(d) for d in domains]

    def select_next_domain(self, db: Session) -> Optional[EngineeringDomainModel]:
        """Select the highest-need enabled engineering domain not currently in cooldown."""
        self.ensure_seeded(db)
        now = datetime.now(timezone.utc)
        domains = (
            db.query(EngineeringDomainModel)
            .filter(EngineeringDomainModel.enabled == True)
            .all()
        )
        eligible: List[EngineeringDomainModel] = []
        for d in domains:
            cd = d.cooldown_until
            if cd is not None:
                if cd.tzinfo is None:
                    cd = cd.replace(tzinfo=timezone.utc)
                if cd > now:
                    continue
            eligible.append(d)

        if not eligible:
            eligible = domains
        if not eligible:
            return None

        def _score(d: EngineeringDomainModel):
            coverage = (d.approved_entity_count or 0) * 2 + (d.document_count or 0)
            weight = float(d.priority_weight or 1.0)
            last_ts = d.last_researched_at.timestamp() if d.last_researched_at else 0.0
            # Lower coverage / higher weight / older research -> selected first
            return (coverage / max(weight, 0.1), last_ts, d.id)

        eligible.sort(key=_score)
        return eligible[0]

    def mark_domain_researched(
        self,
        db: Session,
        domain_name: str,
        cooldown_minutes: int = 240,
    ) -> None:
        """Record research timestamp and cooldown for a domain."""
        dom = (
            db.query(EngineeringDomainModel)
            .filter(EngineeringDomainModel.name == domain_name)
            .first()
        )
        if not dom:
            return
        now = datetime.now(timezone.utc)
        dom.last_researched_at = now
        dom.cooldown_until = now + timedelta(minutes=cooldown_minutes)
        db.commit()

    def list_domains(self, db: Session) -> List[Dict[str, Any]]:
        """Return all engineering domains ordered by coverage."""
        self.ensure_seeded(db)
        domains = (
            db.query(EngineeringDomainModel)
            .order_by(EngineeringDomainModel.approved_entity_count.asc(), EngineeringDomainModel.id.asc())
            .all()
        )
        return [self.serialize_domain(d) for d in domains]

    @staticmethod
    def serialize_domain(d: EngineeringDomainModel) -> Dict[str, Any]:
        return {
            "id": d.id,
            "name": d.name,
            "keywords": json.loads(d.keywords_json or "[]"),
            "priority_weight": d.priority_weight,
            "approved_entity_count": d.approved_entity_count,
            "document_count": d.document_count,
            "last_researched_at": d.last_researched_at.isoformat() if d.last_researched_at else None,
            "cooldown_until": d.cooldown_until.isoformat() if d.cooldown_until else None,
            "enabled": d.enabled,
        }


domain_manager = EngineeringDomainManager()
