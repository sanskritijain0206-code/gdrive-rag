import json

from scripts import configure


def run(monkeypatch, tmp_path, env_text, answers):
    downloads = tmp_path / "Downloads"
    downloads.mkdir()
    (downloads / "other.json").write_text("[1, 2]")
    (downloads / "google.json").write_text(json.dumps({"type": "service_account"}))
    (tmp_path / ".env").write_text(env_text)
    replies = iter(answers)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(configure, "DOWNLOADS", downloads)
    monkeypatch.setattr(configure.webbrowser, "open", lambda url: None)
    monkeypatch.setattr(configure.getpass, "getpass", lambda prompt: "llm-key")
    monkeypatch.setattr("builtins.input", lambda prompt: next(replies))
    configure.main()
    return (tmp_path / ".env").read_text(), downloads


ENV = "CONNECTOR=local\nGOOGLE_DRIVE_FOLDER_ID={}\nLLM_API_KEY=\nADMIN_API_KEY=\n"


def test_google_key_is_moved_and_drive_is_turned_on(monkeypatch, tmp_path):
    text, downloads = run(monkeypatch, tmp_path, ENV.format("FOLDER"), ["", ""])
    assert "CONNECTOR=gdrive" in text and "LLM_API_KEY=llm-key" in text
    assert len(configure.get(text, "ADMIN_API_KEY")) > 20
    assert (tmp_path / "credentials/service_account.json").exists()
    assert [p.name for p in downloads.iterdir()] == ["other.json"]


def test_folder_id_is_taken_from_the_link(monkeypatch, tmp_path):
    link = "https://drive.google.com/drive/folders/ABC123?usp=sharing"
    text, _ = run(monkeypatch, tmp_path, ENV.format(""), ["y", link, "y"])
    assert "GOOGLE_DRIVE_FOLDER_ID=ABC123" in text


def test_saying_no_keeps_the_sample_files(monkeypatch, tmp_path):
    text, downloads = run(monkeypatch, tmp_path, ENV.format("FOLDER"), ["n"])
    assert "CONNECTOR=local" in text and (downloads / "google.json").exists()
