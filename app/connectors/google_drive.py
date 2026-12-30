"""Reads files from a Google Drive folder using a service account."""
import threading

from google.oauth2 import service_account
from googleapiclient.discovery import build

from app.connectors.base import ConnectorError
from app.models import SourceFile

READ_ONLY_SCOPE = ["https://www.googleapis.com/auth/drive.readonly"]
FOLDER_TYPE = "application/vnd.google-apps.folder"
DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
FILE_TYPES = {
    "application/pdf": "pdf",
    "application/vnd.google-apps.document": "gdoc",
    DOCX_TYPE: "docx",
    "text/plain": "txt",
}


class GoogleDriveConnector:
    source_name = "gdrive"

    def __init__(self, key_file: str, root_folder_id: str):
        self.key_file = key_file
        self.root_folder_id = root_folder_id
        self._per_thread = threading.local()

    def _service(self):
        """Google's client is not thread-safe, so each thread gets its own."""
        if not hasattr(self._per_thread, "service"):
            credentials = service_account.Credentials.from_service_account_file(
                self.key_file, scopes=READ_ONLY_SCOPE
            )
            self._per_thread.service = build(
                "drive", "v3", credentials=credentials, cache_discovery=False
            )
        return self._per_thread.service

    def list_files(self) -> list[SourceFile]:
        if not self.root_folder_id:
            raise ConnectorError("GOOGLE_DRIVE_FOLDER_ID is not set in .env")
        try:
            # Fails if the folder is not shared with us. Without this check, a lost
            # folder could look empty and the sync would delete all our documents.
            root = self._service().files().get(
                fileId=self.root_folder_id, fields="id, trashed", supportsAllDrives=True
            ).execute(num_retries=3)
            if root.get("trashed"):
                raise ConnectorError("The Drive folder is in the trash")
            return self._walk_folders()
        except ConnectorError:
            raise
        except Exception as error:
            raise ConnectorError(f"Could not read Google Drive: {error}") from error

    def _walk_folders(self) -> list[SourceFile]:
        """Visit the top folder, then every sub-folder found on the way."""
        files = []
        folders_to_visit = [(self.root_folder_id, "")]
        while folders_to_visit:
            folder_id, folder_path = folders_to_visit.pop()
            for item in self._list_folder(folder_id):
                if item["mimeType"] == FOLDER_TYPE:
                    sub_path = f"{folder_path}/{item['name']}".strip("/")
                    folders_to_visit.append((item["id"], sub_path))
                else:
                    files.append(SourceFile(
                        doc_id=item["id"],
                        name=item["name"],
                        folder=folder_path,
                        file_type=FILE_TYPES.get(item["mimeType"], "unsupported"),
                        # Google Docs have no md5, so use their modified time.
                        fingerprint=item.get("md5Checksum") or item["modifiedTime"],
                    ))
        return files

    def _list_folder(self, folder_id: str) -> list[dict]:
        """Drive returns results in pages, so keep asking until the last page."""
        items, page_token = [], None
        while True:
            page = self._service().files().list(
                q=f"'{folder_id}' in parents and trashed = false",
                fields="nextPageToken, files(id, name, mimeType, md5Checksum, modifiedTime)",
                pageSize=200,
                pageToken=page_token,
                supportsAllDrives=True,
                includeItemsFromAllDrives=True,
            ).execute(num_retries=3)
            items.extend(page.get("files", []))
            page_token = page.get("nextPageToken")
            if not page_token:
                return items

    def download(self, file: SourceFile) -> bytes:
        try:
            files = self._service().files()
            if file.file_type == "gdoc":
                # Exporting as .docx keeps the headings and tables.
                request = files.export_media(fileId=file.doc_id, mimeType=DOCX_TYPE)
            else:
                request = files.get_media(fileId=file.doc_id, supportsAllDrives=True)
            return request.execute(num_retries=3)
        except Exception as error:
            raise ConnectorError(f"Download failed: {error}") from error
