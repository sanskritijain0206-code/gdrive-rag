"""Creates .env and asks for the settings that are still missing."""
import getpass
import json
import re
import secrets
import shutil
import webbrowser
from pathlib import Path

ENV_FILE = Path(".env")
KEY_FILE = Path("credentials/service_account.json")
DOWNLOADS = Path.home() / "Downloads"
GEMINI_KEY_PAGE = "https://aistudio.google.com/api-keys"


def get(text: str, name: str) -> str:
    match = re.search(rf"(?m)^{name}=(.*)$", text)
    return match.group(1).strip() if match else ""


def put(text: str, name: str, value: str) -> str:
    return re.sub(rf"(?m)^{name}=.*$", lambda _: f"{name}={value}", text, count=1)


def find_downloaded_key(folder: Path) -> Path | None:
    """Return the newest Google service account key in a folder."""
    def modified(path: Path) -> float:
        return path.stat().st_mtime

    try:
        for path in sorted(folder.glob("*.json"), key=modified, reverse=True):
            if path.stat().st_size > 10_000:   # a key file is only about 2 KB
                continue
            try:
                content = json.loads(path.read_text(encoding="utf-8"))
            except ValueError:
                continue
            if isinstance(content, dict) and content.get("type") == "service_account":
                return path
    except OSError:
        print("Could not look inside the Downloads folder.")
    return None


def set_up_google_key() -> None:
    KEY_FILE.parent.mkdir(exist_ok=True)
    if KEY_FILE.exists():
        return
    found = find_downloaded_key(DOWNLOADS)
    if found and yes(f"\nUse the Google key '{found.name}' from Downloads?"):
        shutil.move(found, KEY_FILE)
        KEY_FILE.chmod(0o600)
        print("Moved it to the credentials folder.")


def yes(question: str) -> bool:
    return input(f"{question} [Y/n] ").strip().lower() in ("", "y", "yes")


def main() -> None:
    source = ENV_FILE if ENV_FILE.exists() else Path(".env.example")
    text = source.read_text(encoding="utf-8")
    if not ENV_FILE.exists():
        text = put(text, "CONNECTOR", "local")   # sample files until Drive is ready
    if not get(text, "ADMIN_API_KEY"):
        text = put(text, "ADMIN_API_KEY", secrets.token_urlsafe(24))

    if not get(text, "LLM_API_KEY"):
        print("\nCreate a Gemini API key on the page that opens, copy it, and paste it here.")
        print("It stays hidden. No key yet? Just press Enter.")
        webbrowser.open(GEMINI_KEY_PAGE)
        text = put(text, "LLM_API_KEY", getpass.getpass("Key: ").strip())

    set_up_google_key()
    if KEY_FILE.exists() and get(text, "CONNECTOR") == "local":
        if not get(text, "GOOGLE_DRIVE_FOLDER_ID"):
            link = input("\nPaste the link of your Google Drive folder (or press Enter to skip): ")
            folder_id = link.strip().split("?")[0].rstrip("/").split("/")[-1]
            text = put(text, "GOOGLE_DRIVE_FOLDER_ID", folder_id)
        if get(text, "GOOGLE_DRIVE_FOLDER_ID") and yes("\nRead documents from Google Drive now?"):
            text = put(text, "CONNECTOR", "gdrive")

    ENV_FILE.write_text(text, encoding="utf-8")
    ENV_FILE.chmod(0o600)   # only you can read it


if __name__ == "__main__":
    main()
