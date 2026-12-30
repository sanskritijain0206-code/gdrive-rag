"""Shared test helpers: a fake Drive, a fake LLM, and an app that uses both."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.connectors.base import ConnectorError
from app.connectors.local_folder import LocalFolderConnector
from app.container import Container
from app.main import create_app
from app.models import SourceFile

SAMPLE = Path(__file__).parent.parent / "sample_data"


class FakeDrive:
    """Behaves like Google Drive: a file keeps its id when edited or renamed."""
    source_name = "gdrive"

    def __init__(self):
        local = LocalFolderConnector(str(SAMPLE / "drive_upload"))
        self.files = {f.name: f for f in local.list_files()}
        self.content = {f.doc_id: local.download(f) for f in self.files.values()}
        self.downloads = []
        self.offline = False
        self.broken_downloads = set()

    def list_files(self) -> list[SourceFile]:
        if self.offline:
            raise ConnectorError("Drive is offline")
        return list(self.files.values())

    def download(self, file):
        if file.name in self.broken_downloads:
            raise ConnectorError("Download failed")
        self.downloads.append(file.name)
        return self.content[file.doc_id]

    def edit(self, name, content: bytes):
        self.content[self.files[name].doc_id] = content
        self.files[name].fingerprint += "-edited"


class FakeLLM:
    """Records the prompt and returns a prepared reply."""
    is_configured = True

    def __init__(self):
        self.reply = "The answer [1]."
        self.prompts = []

    def ask(self, system_prompt, user_prompt):
        self.prompts.append(user_prompt)
        return self.reply


@pytest.fixture
def drive():
    return FakeDrive()


@pytest.fixture
def llm():
    return FakeLLM()


@pytest.fixture
def client(tmp_path, drive, llm):
    settings = Settings(_env_file=None, database_path=str(tmp_path / "test.db"),
                        embedding_provider="hashing", admin_api_key="secret")
    with TestClient(create_app(Container(settings, connector=drive, llm=llm))) as test_client:
        yield test_client
