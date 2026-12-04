"""Phase 11.5: Official OAuth 2.0 Loopback Authorization Helper for Google Drive (drive.file scope)."""

import argparse
import os
from pathlib import Path


DRIVE_SCOPES = ["https://www.googleapis.com/auth/drive.file"]


def authorize(credentials_path: str, token_path: str) -> None:
    from google_auth_oauthlib.flow import InstalledAppFlow  # type: ignore

    cred_file = Path(credentials_path)
    if not cred_file.exists():
        raise FileNotFoundError(
            f"OAuth client credentials not found at {cred_file}. "
            "Download Desktop OAuth client JSON from Google Cloud Console first."
        )

    flow = InstalledAppFlow.from_client_secrets_file(str(cred_file), DRIVE_SCOPES)
    creds = flow.run_local_server(port=0)

    out_path = Path(token_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(creds.to_json(), encoding="utf-8")
    try:
        os.chmod(out_path, 0o600)
    except Exception:
        pass
    print(f"Google Drive OAuth token saved securely to {out_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Authorize ChainReaction Google Drive Archive (drive.file)")
    parser.add_argument("--credentials", required=True, help="Path to Google OAuth Desktop client JSON")
    parser.add_argument("--token", required=True, help="Output path for OAuth token JSON")
    args = parser.parse_args()
    authorize(args.credentials, args.token)

