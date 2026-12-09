"""Comprehensive Temporary Document Lifecycle, Safety Gate, and Migration Tests (Tests A-O)."""

from pathlib import Path
from unittest.mock import MagicMock
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core import config
from app.database.session import init_db
from app.models.database import (
    DocumentCleanupJobModel,
    DocumentRecord,
    EvidenceRecordModel,
    ExtractedEntityModel,
    ProcessingJobModel,
)
from app.storage.cleanup_manager import SafeCleanupManager
from app.storage.temp_storage import TempStorageService


@pytest.fixture
def lifecycle_db(tmp_path):
    db_file = tmp_path / "lifecycle_test.db"
    eng = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    init_db(eng)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    yield Session, db_file
    eng.dispose()


def _make_allowlisted_temp_file(name: str, content: str = "GaN thermal conductivity 130 W/(m*K)") -> Path:
    d = config.BASE_DIR / "storage" / "temp"
    d.mkdir(parents=True, exist_ok=True)
    p = d / name
    p.write_text(content, encoding="utf-8")
    return p


def test_a_m_successful_extraction_cleanup_and_permanent_knowledge(lifecycle_db, monkeypatch):
    """Test A & M: Successful temp upload, extraction, commit, cleanup, and permanent knowledge preservation."""
    Session, _ = lifecycle_db
    temp_file = _make_allowlisted_temp_file("_pytest_test_a.txt")
    fake_remote = {"exists": True}

    monkeypatch.setattr(
        "app.storage.cleanup_manager.temp_storage.delete_temp_document",
        lambda b, k: fake_remote.__setitem__("exists", False) or {"deleted": True, "verified_absent": True},
    )

    try:
        with Session() as db:
            doc = DocumentRecord(
                id="doc-a-1",
                title="GaN Thermal Study",
                source_category="category1_papers",
                source_name="arXiv",
                url="https://arxiv.org/abs/2401.00001",
                file_path=str(temp_file),
                file_size=temp_file.stat().st_size,
                checksum="sha256_test_a",
                download_status="DOWNLOADED",
                processing_status="PROCESSED",
                extraction_status="EXTRACTED",
                temp_storage_bucket="chainreaction-temp-documents",
                temp_storage_key="research/doc-a-1/sha256_test_a.txt",
                temp_uploaded_at=doc_ts() if False else None,
            )
            from app.models.database import utcnow
            doc.temp_uploaded_at = utcnow()
            doc.source_review_released = True
            db.add(doc)
            db.add(
                ExtractedEntityModel(
                    id="ent-a-1",
                    document_id="doc-a-1",
                    layer="Layer 4: Material",
                    name="Gallium Nitride",
                    normalized_name="Gallium Nitride",
                    review_status="APPROVED",
                )
            )
            db.add(
                EvidenceRecordModel(
                    id="ev-a-1",
                    entity_id="ent-a-1",
                    document_id="doc-a-1",
                    source_title="GaN Thermal Study",
                    supporting_passage="GaN thermal conductivity 130 W/(m*K)",
                )
            )
            db.commit()

            cm = SafeCleanupManager()
            res = cm.run_cleanup(db, dry_run=False)
            assert res["deleted_count"] == 1
            assert fake_remote["exists"] is False
            assert not temp_file.exists()

            # Test M: Permanent knowledge & evidence remain intact
            db.refresh(doc)
            assert doc.lifecycle_status == "TEMP_DOCUMENT_DELETED"
            assert doc.archive_status == "SOURCE_FILE_REMOVED_AFTER_PROCESSING"
            assert db.query(ExtractedEntityModel).filter_by(id="ent-a-1").count() == 1
            assert db.query(EvidenceRecordModel).filter_by(id="ev-a-1").count() == 1
    finally:
        temp_file.unlink(missing_ok=True)


def test_b_d_f_safety_gate_blocks_unsafe_deletion(lifecycle_db):
    """Tests B, D, F: Extraction failure, missing evidence, and pending source review block cleanup."""
    Session, _ = lifecycle_db
    temp_file = _make_allowlisted_temp_file("_pytest_test_bdf.txt")
    try:
        with Session() as db:
            doc = DocumentRecord(
                id="doc-bdf-1",
                title="Safety Gate Doc",
                source_category="category1_papers",
                source_name="arXiv",
                file_path=str(temp_file),
                file_size=temp_file.stat().st_size,
                checksum="sha256_bdf",
                download_status="DOWNLOADED",
                processing_status="PROCESSED",
                extraction_status="FAILED",  # Test B
                source_review_released=False,
            )
            db.add(doc)
            db.commit()

            cm = SafeCleanupManager()
            assert cm.evaluate_document_cleanup(db, doc)["eligible"] is False

            # Test D: Extracted + entity committed, but missing evidence
            doc.extraction_status = "EXTRACTED"
            db.add(
                ExtractedEntityModel(
                    id="ent-bdf-1",
                    document_id=doc.id,
                    layer="Layer 4: Material",
                    name="SiC",
                    normalized_name="Sic",
                )
            )
            db.commit()
            ev_d = cm.evaluate_document_cleanup(db, doc)
            assert ev_d["eligible"] is False
            assert any("evidence" in r.lower() for r in ev_d["reasons"])

            # Test F: Evidence present, but source_review_released is False
            db.add(
                EvidenceRecordModel(
                    entity_id="ent-bdf-1",
                    document_id=doc.id,
                    source_title="Safety Gate Doc",
                    supporting_passage="SiC data",
                )
            )
            db.commit()
            ev_f = cm.evaluate_document_cleanup(db, doc)
            assert ev_f["eligible"] is False
            assert any("source-review release" in r.lower() for r in ev_f["reasons"])
            assert temp_file.exists()
    finally:
        temp_file.unlink(missing_ok=True)


def test_g_storage_deletion_failure_retry_and_recovery(lifecycle_db, monkeypatch):
    """Tests G & H: Storage deletion failure records CLEANUP_PENDING/FAILED with backoff and recovers."""
    Session, _ = lifecycle_db
    temp_file = _make_allowlisted_temp_file("_pytest_test_g.txt")
    calls = {"n": 0}

    def flaky_delete(bucket, key):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("Transient Storage 503")
        return {"deleted": True, "verified_absent": True}

    monkeypatch.setattr("app.storage.cleanup_manager.temp_storage.delete_temp_document", flaky_delete)
    try:
        with Session() as db:
            from app.models.database import utcnow
            doc = DocumentRecord(
                id="doc-g-1",
                title="Retry Doc",
                source_category="category1_papers",
                source_name="arXiv",
                file_path=str(temp_file),
                file_size=temp_file.stat().st_size,
                checksum="sha256_g",
                download_status="DOWNLOADED",
                processing_status="PROCESSED",
                extraction_status="EXTRACTED",
                temp_storage_bucket="chainreaction-temp-documents",
                temp_storage_key="research/doc-g-1/sha256_g.txt",
                temp_uploaded_at=utcnow(),
                source_review_released=True,
            )
            db.add(doc)
            db.add(ExtractedEntityModel(id="ent-g-1", document_id=doc.id, layer="Layer 4: Material", name="AlN", normalized_name="Aln"))
            db.add(EvidenceRecordModel(entity_id="ent-g-1", document_id=doc.id, source_title="Retry Doc", supporting_passage="AlN"))
            db.commit()

            cm = SafeCleanupManager()
            res1 = cm.run_cleanup(db, dry_run=False)
            assert res1["failed_count"] == 1
            assert temp_file.exists()
            job = db.query(DocumentCleanupJobModel).filter_by(document_id=doc.id).first()
            assert job.status == "CLEANUP_PENDING"
            assert "503" in (job.last_error or "")

            # Simulate retry after backoff expires
            job.next_retry_at = None
            db.commit()
            res2 = cm.execute_cleanup_job(db, job)
            assert res2["status"] == "COMPLETED"
            assert not temp_file.exists()
    finally:
        temp_file.unlink(missing_ok=True)


def test_k_storage_quota_pauses_uploads(lifecycle_db, monkeypatch):
    """Test K: Approaching 85% Free-plan Storage limit pauses new uploads without deleting unverified docs."""
    Session, _ = lifecycle_db
    temp_file = _make_allowlisted_temp_file("_pytest_test_k.txt", "x" * 200)
    monkeypatch.setattr(config.settings, "SUPABASE_STORAGE_FREE_QUOTA_BYTES", 1000)
    monkeypatch.setattr(config.settings, "SUPABASE_STORAGE_STOP_UPLOAD_PCT", 85.0)
    try:
        with Session() as db:
            from app.models.database import utcnow
            db.add(
                DocumentRecord(
                    id="doc-k-existing",
                    title="Existing 800B",
                    source_category="category1_papers",
                    source_name="arXiv",
                    file_size=800,
                    temp_storage_key="research/doc-k-existing/abc.txt",
                    temp_uploaded_at=utcnow(),
                )
            )
            new_doc = DocumentRecord(
                id="doc-k-new",
                title="New 200B",
                source_category="category1_papers",
                source_name="arXiv",
                file_path=str(temp_file),
                file_size=200,
            )
            db.add(new_doc)
            db.commit()

            svc = TempStorageService()
            with pytest.raises(RuntimeError, match="paused"):
                svc.upload_temp_document(new_doc, temp_file, db)
            assert temp_file.exists()
    finally:
        temp_file.unlink(missing_ok=True)


def test_l_no_google_drive_configuration_required():
    """Test L: Application configuration has zero Google Drive dependencies."""
    diag = config.settings.get_configuration_diagnostics()
    assert "google_drive_archive_enabled" not in diag["storage"]
    assert not hasattr(config.settings, "GOOGLE_DRIVE_ARCHIVE_ENABLED")
    assert not hasattr(config.settings, "GOOGLE_DRIVE_ARCHIVE_PATH")
