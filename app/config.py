"""All settings in one place. Values come from the .env file."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Where documents come from: "gdrive" or "local" (local is for offline testing)
    connector: str = "gdrive"
    google_service_account_file: str = "credentials/service_account.json"
    google_drive_folder_id: str = ""
    local_folder: str = "sample_data/drive_upload"

    # Storage
    database_path: str = "data/knowledge.db"

    # Chunking (MiniLM reads about 256 tokens, which is roughly 1000 characters)
    chunk_max_chars: int = 800
    chunk_overlap_chars: int = 150

    # Embeddings: "sentence_transformers" or "hashing" (hashing is for offline testing)
    embedding_provider: str = "sentence_transformers"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"

    # Search
    top_k: int = 5
    min_similarity: float = 0.2

    # LLM: any provider with an OpenAI-style chat API (Gemini, Groq, OpenAI...)
    llm_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai"
    llm_model: str = "gemini-3.8-flash"
    llm_fallback_model: str = "gemini-3.5-flash-lite"   # used when the main model is busy
    llm_api_key: str = ""
    llm_reasoning_effort: str = "low"   # leave empty if the provider does not support it

    # Access rules, based on Drive folder names (comma separated)
    restricted_folders: str = "Restricted"
    archive_folders: str = "Archive"
    admin_api_key: str = ""

    # How many files to download and read at the same time
    sync_concurrency: int = 4


def split_names(value: str) -> set[str]:
    """'Restricted, Private' -> {'restricted', 'private'}"""
    return {name.strip().lower() for name in value.split(",") if name.strip()}
