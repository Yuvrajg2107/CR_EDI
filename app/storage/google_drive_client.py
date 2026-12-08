"""Phase 12: Google Drive REST API Client (OAuth 2.0 drive.file scope) with Remote Checksum Verification."""

import hashlib
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.config import settings
from app.core.logging_config import logger


DRIVE_SCOPES = ["https://www.googleapis.com/auth/drive.file"]

CLOUD_ARCHIVE_SUBFOLDERS = [
    "01_Processed_Knowledge",
    "02_Research_Evidence",
    "03_Innovation_Relationships",
    "04_Source_Metadata",
    "05_Knowledge_Index_Backups",
    "06_Forger_Research_Logs",
    "07_System_Backups",
    "08_Recovery_Checkpoints",
    "09_Pending_Validation",
]


def compute_md5(file_path: Path) -> str:
    h = hashlib.md5()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class GoogleDriveAPIClient:
    """
    Cloud storage backend using Google Drive API v3 with least-privilege drive.file scope.
    Supports dependency-injected Drive service for isolated unit testing.
    """

    def __init__(
        self,
        credentials_path: Optional[str] = None,
        token_path: Optional[str] = None,
        root_folder_id: Optional[str] = None,
        service: Any = None,
    ):
        self.credentials_path = credentials_path or settings.GOOGLE_DRIVE_OAUTH_CREDENTIALS_PATH
        self.token_path = token_path or settings.GOOGLE_DRIVE_OAUTH_TOKEN_PATH
        self.root_folder_id = root_folder_id or settings.GOOGLE_DRIVE_FOLDER_ID
        self._service = service
        self._auth_error: Optional[str] = None

    def get_auth_status(self) -> Dict[str, Any]:
        if self._service is not None:
            return {"authorized": True, "mode": "injected_or_connected", "error": None}
        if not self.token_path or not Path(self.token_path).exists():
            return {
                "authorized": False,
                "status": "REQUIRES_AUTHORIZATION",
                "error": "OAuth token file not found. Run scripts/authorize_google_drive.py.",
            }
        try:
            svc = self._get_service()
            return {"authorized": svc is not None, "status": "AUTHORIZED" if svc else "REQUIRES_AUTHORIZATION", "error": self._auth_error}
        except Exception as exc:
            return {"authorized": False, "status": "REQUIRES_AUTHORIZATION", "error": str(exc)}

    def _get_service(self):
        if self._service is not None:
            return self._service
        try:
            from google.auth.transport.requests import Request  # type: ignore
            from google.oauth2.credentials import Credentials  # type: ignore
            from googleapiclient.discovery import build  # type: ignore
        except ImportError as exc:
            self._auth_error = f"Google Drive API dependencies not installed: {exc}"
            return None

        if not self.token_path or not Path(self.token_path).exists():
            self._auth_error = "OAuth token file missing."
            return None

        creds = Credentials.from_authorized_user_file(self.token_path, DRIVE_SCOPES)
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
                Path(self.token_path).write_text(creds.to_json(), encoding="utf-8")
            except Exception as exc:
                self._auth_error = f"OAuth token refresh failed (revoked or expired): {exc}"
                return None

        if not creds or not creds.valid:
            self._auth_error = "OAuth credentials invalid; reauthorization required."
            return None

        self._service = build("drive", "v3", credentials=creds, cache_discovery=False)
        self._auth_error = None
        return self._service

    def ensure_folder(self, name: str, parent_id: Optional[str] = None) -> Optional[str]:
        svc = self._get_service()
        if svc is None:
            return None
        q = f"name = '{name}' and mimeType = 'application/vnd.google-apps.folder' and trashed = false"
        if parent_id:
            q += f" and '{parent_id}' in parents"
        res = svc.files().list(q=q, fields="files(id, name)", spaces="drive").execute()
        files = res.get("files", [])
        if files:
            return files[0]["id"]
        meta: Dict[str, Any] = {"name": name, "mimeType": "application/vnd.google-apps.folder"}
        if parent_id:
            meta["parents"] = [parent_id]
        created = svc.files().create(body=meta, fields="id").execute()
        return created.get("id")

    def ensure_archive_structure(self) -> Dict[str, Any]:
        root_id = self.root_folder_id or self.ensure_folder("ChainReaction_Innovation_Storage")
        if not root_id:
            return {"ok": False, "status": "REQUIRES_AUTHORIZATION", "error": self._auth_error}
        self.root_folder_id = root_id
        subfolders = {}
        for sub in CLOUD_ARCHIVE_SUBFOLDERS:
            subfolders[sub] = self.ensure_folder(sub, parent_id=root_id)
        return {"ok": True, "root_folder_id": root_id, "subfolders": subfolders}

    def upload_and_verify(
        self,
        local_path: Path,
        subfolder: str,
        remote_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Upload file to Google Drive and verify remote md5Checksum matches local MD5.
        Never marks REMOTE_VERIFIED without checksum/size verification.
        """
        if not local_path.exists() or not local_path.is_file():
            return {"status": "UPLOAD_FAILED", "error": f"Local file missing: {local_path}"}

        svc = self._get_service()
        if svc is None:
            return {"status": "REQUIRES_AUTHORIZATION", "error": self._auth_error or "Not authorized"}

        root_id = self.root_folder_id or self.ensure_folder("ChainReaction_Innovation_Storage")
        parent_id = self.ensure_folder(subfolder, parent_id=root_id) if root_id else None
        if not parent_id:
            return {"status": "UPLOAD_FAILED", "error": "Could not resolve target Drive subfolder."}

        fname = remote_name or local_path.name
        local_md5 = compute_md5(local_path)

        # Duplicate check inside target folder
        q = f"name = '{fname}' and '{parent_id}' in parents and trashed = false"
        existing = svc.files().list(q=q, fields="files(id, name, md5Checksum, size)").execute().get("files", [])
        if existing:
            ex = existing[0]
            if ex.get("md5Checksum") == local_md5:
                return {"status": "REMOTE_VERIFIED", "file_id": ex["id"], "md5": local_md5, "deduplicated": True}

        try:
            from googleapiclient.http import MediaFileUpload  # type: ignore
            media = MediaFileUpload(str(local_path), resumable=True)
        except ImportError:
            media = str(local_path)
        created = svc.files().create(
            body={"name": fname, "parents": [parent_id]},
            media_body=media,
            fields="id, md5Checksum, size",
        ).execute()
        file_id = created.get("id")
        if not file_id:
            return {"status": "UPLOAD_FAILED", "error": "Drive API returned no file_id."}

        # Explicit remote metadata verification
        meta = svc.files().get(fileId=file_id, fields="id, md5Checksum, size").execute()
        remote_md5 = meta.get("md5Checksum")
        if remote_md5 and remote_md5 == local_md5:
            return {"status": "REMOTE_VERIFIED", "file_id": file_id, "md5": local_md5, "size": meta.get("size")}
        return {"status": "UPLOADED_UNVERIFIED", "file_id": file_id, "error": "Remote checksum unavailable or mismatched."}

    def get_storage_quota(self) -> Dict[str, Any]:
        svc = self._get_service()
        if svc is None:
            return {"available": False, "status": "REQUIRES_AUTHORIZATION", "error": self._auth_error}
        about = svc.about().get(fields="storageQuota").execute()
        return {"available": True, "storageQuota": about.get("storageQuota", {})}
