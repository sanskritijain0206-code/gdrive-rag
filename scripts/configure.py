"""Creates .env and asks for the settings that are still missing."""
import getpass
import re
import secrets
from pathlib import Path

ENV_FILE = Path(".env")
KEY_FILE = Path("credentials/service_account.json")


def get(text: str, name: str) -> str:
    match = re.search(rf"(?m)^{name}=(.*)$", text)
    return match.group(1).strip() if match else ""


def put(text: str, name: str, value: str) -> str:
    return re.sub(rf"(?m)^{name}=.*$", lambda _: f"{name}={value}", text, count=1)


def main() -> None:
    KEY_FILE.parent.mkdir(exist_ok=True)
    if ENV_FILE.exists():
        text = ENV_FILE.read_text(encoding="utf-8")
    else:
        text = Path(".env.example").read_text(encoding="utf-8")
        text = put(text, "CONNECTOR", "local")   # sample files until Drive is ready
        text = put(text, "ADMIN_API_KEY", secrets.token_urlsafe(24))

    if not get(text, "LLM_API_KEY"):
        print("\nPaste your Gemini API key and press Enter (it stays hidden).")
        print("No key yet? Just press Enter.")
        text = put(text, "LLM_API_KEY", getpass.getpass("Key: ").strip())

    if KEY_FILE.exists() and not get(text, "GOOGLE_DRIVE_FOLDER_ID"):
        link = input("\nPaste the link of your Google Drive folder (or press Enter to skip): ")
        folder_id = link.strip().split("?")[0].rstrip("/").split("/")[-1]
        if folder_id:
            text = put(text, "GOOGLE_DRIVE_FOLDER_ID", folder_id)
            text = put(text, "CONNECTOR", "gdrive")

    ENV_FILE.write_text(text, encoding="utf-8")
    ENV_FILE.chmod(0o600)   # only you can read it


if __name__ == "__main__":
    main()
