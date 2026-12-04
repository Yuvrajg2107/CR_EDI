"""Phase 16 Storage, Google Drive Staging, Backup, Chat, and Report Tests."""

import json
import sqlite3
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.agents.conversational_agent import ConversationalEngineeringAgent
from app.ai.adapters.mock_adapter import MockAIProviderAdapter
from app.ai.gateway import CentralAIGateway
from app.ai.quota_manager import PersistentQuotaManager
from app.ai.schemas import AIResponse, AIToolCall
from app.database.session import init_db
from app.models.database import ExtractedEntityModel
from app.reports.report_generator import InnovationReportGenerator
from app.storage.archive_manager import ArchiveManager
from app.storage.backup_service import DatabaseBackupService


def test_archive_missing_drive_and_drive_staging(tmp_path, monkeypatch):
    from app.core import config
    db_file = tmp_path / "storage_test.db"
    eng = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    init_db(eng)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    sample = tmp_path / "paper.txt"
    sample.write_text("GaN bandgap 3.4 eV", encoding="utf-8")

    # 1. Missing Drive path -> LOCAL_CREATED fallback
    monkeypatch.setattr(config.settings, "GOOGLE_DRIVE_ARCHIVE_ENABLED", False)
    monkeypatch.setattr(config.settings, "GOOGLE_DRIVE_ARCHIVE_PATH", None)
    mgr = ArchiveManager()
    with Session() as db:
        rec1 = mgr.archive_file(sample, "01_Research_Papers", "PAPER", db)
        assert rec1.status == "LOCAL_CREATED"

        # 2. Configured Drive sync folder -> STAGED_IN_SYNC_FOLDER + duplicate prevented
        drive_dir = tmp_path / "MockGoogleDrive"
        drive_dir.mkdir()
        monkeypatch.setattr(config.settings, "GOOGLE_DRIVE_ARCHIVE_ENABLED", True)
        monkeypatch.setattr(config.settings, "GOOGLE_DRIVE_ARCHIVE_PATH", str(drive_dir))

        rec2 = mgr.archive_file(sample, "01_Research_Papers", "PAPER", db)
        assert rec2.status == "STAGED_IN_SYNC_FOLDER"
        assert Path(rec2.archive_full_path).exists()
        assert (drive_dir / "ChainReaction_Innovation_Storage" / "storage_manifest.json").exists()

        rec_dup = mgr.archive_file(sample, "01_Research_Papers", "PAPER", db)
        assert rec_dup.id == rec2.id

        # 2b. Verify get_drive_root avoids double-nesting when path already ends with ChainReaction_Innovation_Storage
        nested_target = drive_dir / "ChainReaction_Innovation_Storage"
        monkeypatch.setattr(config.settings, "GOOGLE_DRIVE_ARCHIVE_PATH", str(nested_target))
        assert mgr.get_drive_root() == nested_target

        # 3. Consistent DB backup & isolated restore
        bkp_svc = DatabaseBackupService(backup_dir=str(tmp_path / "backups"))
        bkp_rec = bkp_svc.create_backup(db, source_db_path=db_file, tag="test")
        assert bkp_rec.integrity_check == "ok"
        restored = tmp_path / "restored.db"
        res = bkp_svc.restore_backup(Path(bkp_rec.local_path), restored)
        assert res["integrity_check"] == "ok"
        assert restored.exists()
    eng.dispose()


def test_conversational_agent_with_mocked_tools_and_offline_fallback(tmp_path):
    db_file = tmp_path / "chat_test.db"
    eng = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    init_db(eng)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    with Session() as db:
        db.add(
            ExtractedEntityModel(
                name="Gallium Nitride",
                normalized_name="Gallium Nitride",
                layer="Layer 4: Material",
                description="Wide bandgap semiconductor (3.4 eV).",
                review_status="APPROVED",
                approved_by="test",
            )
        )
        db.commit()

        # 1. Offline deterministic fallback when live AI disabled
        agent_offline = ConversationalEngineeringAgent()
        off_res = agent_offline.chat("Tell me about Gallium Nitride", db=db, provider="gemini")
        assert off_res["status"] == "BLOCKED_CONFIG"
        assert "Gallium Nitride" in off_res["reply"]

        # 2. Mocked tool-calling loop
        qm = PersistentQuotaManager(session_factory=Session)
        turn = {"i": 0}

        def chat_handler(req, structured, with_tools):
            turn["i"] += 1
            if turn["i"] == 1:
                return AIResponse(
                    provider="mock",
                    model="gemini-4-hydrogen",
                    agent_role=req.agent_role,
                    request_id=req.request_id,
                    task_type=req.task_type,
                    tool_calls=[AIToolCall(name="search_knowledge_graph", arguments={"query": "Gallium"})],
                    status="OK",
                )
            return AIResponse(
                provider="mock",
                model="gemini-4-hydrogen",
                agent_role=req.agent_role,
                request_id=req.request_id,
                task_type=req.task_type,
                text="Verified knowledge base confirms Gallium Nitride (Layer 4: Material).",
                status="OK",
            )

        gw = CentralAIGateway(quota=qm, adapters={"mock": MockAIProviderAdapter(handler=chat_handler)}, bypass_live_guard_for_mock=True)
        agent_mock = ConversationalEngineeringAgent(gateway=gw)
        on_res = agent_mock.chat("What do we know about Gallium Nitride?", db=db, provider="mock")
        assert on_res["status"] == "OK"
        assert len(on_res["tool_executions"]) == 1
        assert on_res["tool_executions"][0]["tool"] == "search_knowledge_graph"

        # 3. Customized Report generation & HTML persistence
        rep_gen = InnovationReportGenerator(report_dir=str(tmp_path / "reports"))
        rep = rep_gen.generate_report(
            report_type="material_comparisons",
            user_objective="Evaluate Gallium Nitride properties",
            db=db,
            target_entity="Gallium Nitride",
        )
        assert Path(rep["html_path"]).exists()
        assert len(rep_gen.list_reports(db)) == 1
    eng.dispose()

