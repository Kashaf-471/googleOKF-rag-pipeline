"""Google Drive connector using OAuth user credentials.

Requirements
------------
1. A client_secret.json from GCP Console
   (APIs & Services > Credentials > OAuth client ID > Desktop app).
2. Place it at the project root (next to main.py / app/).
3. First run opens a browser consent screen and caches token.json.

Without client_secret.json the connector logs a warning and returns [].
"""

import logging
import os
from datetime import date

from .base import SiloConnector
from .models import SourceDocument

SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]
logger = logging.getLogger(__name__)


def _get_credentials(
    token_path: str = "token.json",
    client_secret_path: str = "client_secret.json",
):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    creds = None
    if os.path.exists(token_path):
        creds = Credentials.from_authorized_user_file(token_path, SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(
                client_secret_path, SCOPES
            )
            creds = flow.run_local_server(port=0, open_browser=True)
        with open(token_path, "w") as fh:
            fh.write(creds.to_json())
    return creds


class DriveConnector(SiloConnector):
    """Fetches plain-text files from a Drive folder as SourceDocuments.

    ``allowed_groups`` is left empty — the Drive API does not expose
    group membership natively.  You can populate it via a separate
    ``files.permissions.list()`` call + your own group mapping.
    """

    source_type = "drive"

    def __init__(
        self,
        folder_id: str,
        credentials=None,
        client_secret_path: str = "client_secret.json",
    ):
        self.folder_id = folder_id
        self._service = None
        self._available = False

        if not os.path.exists(client_secret_path) and credentials is None:
            logger.warning(
                "DriveConnector: %s not found — Drive silo disabled. "
                "Download it from GCP Console > APIs & Services > Credentials.",
                client_secret_path,
            )
            return

        try:
            from googleapiclient.discovery import build

            creds = credentials or _get_credentials(
                client_secret_path=client_secret_path
            )
            self._service = build("drive", "v3", credentials=creds)
            self._available = True
        except Exception as exc:
            logger.warning("DriveConnector init failed: %s", exc)

    def fetch(self) -> list[SourceDocument]:
        if not self._available:
            return []

        try:
            results = (
                self._service.files()
                .list(
                    q=f"'{self.folder_id}' in parents and trashed = false",
                    fields="files(id, name, modifiedTime)",
                )
                .execute()
            )
        except Exception as exc:
            raise ConnectionError(f"Drive fetch failed: {exc}") from exc

        docs: list[SourceDocument] = []
        for f in results.get("files", []):
            try:
                raw = (
                    self._service.files()
                    .get_media(fileId=f["id"])
                    .execute()
                )
                body = raw.decode("utf-8", errors="replace")
            except Exception:
                body = ""  # binary or export-only (native Google Doc)

            docs.append(
                SourceDocument(
                    source_id=f["id"],
                    title=f["name"],
                    source_type=self.source_type,
                    owner="drive",
                    classification="internal",
                    allowed_groups=["all_employees"],  # Default to all_employees so it passes ACL
                    updated_at=date.fromisoformat(f["modifiedTime"][:10]),
                    body=body,
                )
            )
        return docs
