from tests.conftest import SAMPLE


def sync(client):
    response = client.post("/sync-drive")
    assert response.status_code == 200
    return response.json()


def passages(client, query, headers=None, **filters):
    body = {"query": query, "filters": filters, "include_passages": True}
    response = client.post("/ask", json=body, headers=headers).json()
    return "\n".join(p["text"] for p in response.get("passages", []))


def test_first_sync_reads_good_files_and_skips_bad_ones(client):
    report = sync(client)
    assert len(report["added"]) == 12
    reasons = {item["file"]: item["reason"] for item in report["skipped"]}
    assert reasons == {
        "Office_Photo.png": "Unsupported file type",
        "Empty_Notes.txt": "File is empty",
        "Board_Minutes_Locked.pdf": "PDF is password protected",
        "Corrupt_Report.pdf": "PDF is corrupt or invalid",
    }
    assert report["warnings"][0]["file"] == "Supplier_Email.txt"


def test_second_sync_downloads_only_failed_files(client, drive):
    sync(client)
    drive.downloads.clear()
    report = sync(client)
    assert report["unchanged"] == 12
    assert set(drive.downloads) == {"Empty_Notes.txt", "Board_Minutes_Locked.pdf",
                                    "Corrupt_Report.pdf"}


def test_edit_rename_and_delete(client, drive):
    """The exact steps from sample_data/sync_changes/INSTRUCTIONS.txt"""
    sync(client)
    assert "within 14 days" in passages(client, "What is our refund policy?")
    assert "Employment type: Intern" in passages(client, "How many earned leaves does an intern get?")

    drive.edit("Refund_Policy.pdf", (SAMPLE / "sync_changes/Refund_Policy.pdf").read_bytes())
    drive.files["IT_Security_SOP.txt"].name = "SOP-SEC-014.txt"
    del drive.files["Leave_Policy.docx"]
    drive.downloads.clear()
    report = sync(client)

    assert report["updated"] == ["Refund_Policy.pdf"]
    assert report["renamed"] == ["SOP-SEC-014.txt"]
    assert report["deleted"] == ["Leave_Policy.docx"]
    assert "SOP-SEC-014.txt" not in drive.downloads   # a rename needs no download

    refund = passages(client, "What is our refund policy?")
    assert "within 10 days" in refund and "within 14 days" not in refund
    assert "Employment type: Intern" not in passages(client, "How many earned leaves does an intern get?")


def test_moving_a_file_to_restricted_hides_it(client, drive):
    sync(client)
    drive.files["Refund_Policy.pdf"].folder = "Restricted"
    drive.broken_downloads.add("Refund_Policy.pdf")
    drive.edit("Refund_Policy.pdf", b"new")   # even if the download fails
    sync(client)
    assert "Refund window" not in passages(client, "What is our refund policy?")


def test_failed_download_keeps_old_text_and_is_tried_again(client, drive):
    sync(client)
    drive.edit("Refund_Policy.pdf", (SAMPLE / "sync_changes/Refund_Policy.pdf").read_bytes())
    drive.broken_downloads.add("Refund_Policy.pdf")
    sync(client)
    assert "within 14 days" in passages(client, "What is our refund policy?")
    drive.broken_downloads.clear()
    assert "Refund_Policy.pdf" in sync(client)["updated"]
    assert "within 10 days" in passages(client, "What is our refund policy?")


def test_nothing_is_deleted_when_drive_is_offline(client, drive):
    sync(client)
    drive.offline = True
    assert client.post("/sync-drive").status_code == 502
    assert len(client.get("/documents").json()) == 14
