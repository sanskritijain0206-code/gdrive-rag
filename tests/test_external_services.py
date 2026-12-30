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


def llm_with(*replies):
    replies = iter(replies)
    return LLMClient("https://llm.test/v1", "model", "key",
                     transport=httpx.MockTransport(lambda request: next(replies)))


def test_llm_retries_after_rate_limit(monkeypatch):
    monkeypatch.setattr(llm_client.time, "sleep", lambda seconds: None)
    good = httpx.Response(200, json={"choices": [{"message": {"content": "Hi [1]"}}]})
    assert llm_with(httpx.Response(429), good).ask("system", "user") == "Hi [1]"


def test_llm_wrong_key_gives_a_clear_error():
    with pytest.raises(LLMError, match="LLM_API_KEY"):
        llm_with(httpx.Response(401)).ask("system", "user")


def test_llm_tries_again_after_a_timeout():
    calls = []

    def reply(request):
        calls.append(json.loads(request.content))
        if len(calls) == 1:
            raise httpx.ReadTimeout("too slow")
        return httpx.Response(200, json={"choices": [{"message": {"content": "Hi [1]"}}]})

    client = LLMClient("https://llm.test/v1", "model", "key", "low", httpx.MockTransport(reply))
    assert client.ask("system", "user") == "Hi [1]"
    assert calls[0]["reasoning_effort"] == "low"


def test_llm_error_names_the_reason():
    def reply(request):
        raise httpx.ConnectTimeout("no connection")

    client = LLMClient("https://llm.test/v1", "model", "key", transport=httpx.MockTransport(reply))
    with pytest.raises(LLMError, match="ConnectTimeout"):
        client.ask("system", "user")
