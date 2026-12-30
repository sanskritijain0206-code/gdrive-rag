"""Checks the Google Drive and LLM code against recorded-style replies (no internet)."""
import json

import httpx
import pytest
from googleapiclient.discovery import build
from googleapiclient.http import HttpMockSequence

from app.connectors.base import ConnectorError
from app.connectors.google_drive import DOCX_TYPE, FOLDER_TYPE, GoogleDriveConnector
from app.llm import llm_client
from app.llm.llm_client import LLMClient, LLMError


def drive_with(replies):
    """replies: list of (status, body) returned one after another."""
    http = HttpMockSequence([
        ({"status": str(status)}, body if isinstance(body, bytes) else json.dumps(body))
        for status, body in replies])
    connector = GoogleDriveConnector("unused.json", "ROOT")
    connector._per_thread.service = build("drive", "v3", http=http, cache_discovery=False)
    return connector, http


def item(item_id, name, mime, **extra):
    return {"id": item_id, "name": name, "mimeType": mime, "modifiedTime": "T1", **extra}


def test_drive_reads_all_pages_and_sub_folders():
    connector, _ = drive_with([
        (200, {"id": "ROOT", "trashed": False}),
        (200, {"files": [item("F1", "HR", FOLDER_TYPE)], "nextPageToken": "more"}),
        (200, {"files": [item("A", "a.pdf", "application/pdf", md5Checksum="abc")]}),
        (200, {"files": [item("B", "Leave", "application/vnd.google-apps.document")]}),
    ])
    files = {f.doc_id: f for f in connector.list_files()}
    assert (files["A"].folder, files["A"].file_type, files["A"].fingerprint) == ("", "pdf", "abc")
    assert (files["B"].folder, files["B"].file_type, files["B"].fingerprint) == ("HR", "gdoc", "T1")


def test_google_doc_is_exported_as_docx():
    connector, http = drive_with([
        (200, {"id": "ROOT"}),
        (200, {"files": [item("B", "Leave", "application/vnd.google-apps.document")]}),
        (200, b"docx bytes"),
    ])
    assert connector.download(connector.list_files()[0]) == b"docx bytes"
    url = http.request_sequence[-1][0]
    assert "/files/B/export" in url and DOCX_TYPE.split(".")[-1] in url


def test_folder_that_is_not_shared_gives_an_error():
    connector, _ = drive_with([(404, {"error": {"message": "File not found"}})])
    with pytest.raises(ConnectorError):
        connector.list_files()


def reply_with(text):
    return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(llm_client.time, "sleep", lambda seconds: None)


def ask_llm(*replies, **options):
    """Ask once. replies: responses or errors in order. Returns (answer, request bodies)."""
    replies, bodies = iter(replies), []

    def handle(request):
        bodies.append(json.loads(request.content))
        reply = next(replies)
        if isinstance(reply, Exception):
            raise reply
        return reply

    client = LLMClient("https://llm.test/v1", "main", "key",
                       transport=httpx.MockTransport(handle), **options)
    return client.ask("system", "user"), bodies


@pytest.mark.parametrize("problem", [
    httpx.Response(429), httpx.Response(503), httpx.ReadTimeout("too slow")])
def test_backup_model_is_used_when_the_main_model_is_busy(problem):
    answer, bodies = ask_llm(problem, reply_with("Hi [1]"),
                             fallback_model="backup", reasoning_effort="low")
    assert answer == "Hi [1]"
    assert [body["model"] for body in bodies] == ["main", "backup"]
    assert bodies[0]["reasoning_effort"] == "low"


def test_main_model_is_tried_again_without_a_backup():
    _, bodies = ask_llm(httpx.Response(503), reply_with("Hi"))
    assert [body["model"] for body in bodies] == ["main", "main"]


def test_llm_error_names_the_reason():
    with pytest.raises(LLMError, match="ConnectTimeout"):
        ask_llm(*[httpx.ConnectTimeout("no connection")] * 3)


def test_wrong_key_is_not_tried_again():
    with pytest.raises(LLMError, match="LLM_API_KEY"):
        ask_llm(httpx.Response(401))
