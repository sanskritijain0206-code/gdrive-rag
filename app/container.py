"""Builds every object once and connects them together."""
from app.config import Settings, split_names
from app.connectors.google_drive import GoogleDriveConnector
from app.connectors.local_folder import LocalFolderConnector
from app.embedding.embedder import HashingEmbedder, SentenceTransformerEmbedder
from app.llm.llm_client import LLMClient
from app.search.database import Database
from app.search.retriever import Retriever
from app.search.vector_index import VectorIndex
from app.services.answer_cache import AnswerCache
from app.services.ask_service import AskService
from app.services.sync_service import SyncService


class Container:
    def __init__(self, settings: Settings, connector=None, llm=None):
        """Tests can pass their own connector and llm."""
        self.settings = settings
        self.database = Database(settings.database_path)
        index = VectorIndex()
        embedder = create_embedder(settings)
        self.sync_service = SyncService(
            connector=connector or create_connector(settings),
            database=self.database,
            index=index,
            embedder=embedder,
            chunk_max_chars=settings.chunk_max_chars,
            chunk_overlap_chars=settings.chunk_overlap_chars,
            restricted_folders=split_names(settings.restricted_folders),
            archive_folders=split_names(settings.archive_folders),
            concurrency=settings.sync_concurrency,
        )
        self.ask_service = AskService(
            retriever=Retriever(self.database, index, embedder, settings.min_similarity),
            llm=llm or LLMClient(settings.llm_base_url, settings.llm_model, settings.llm_api_key,
                                 settings.llm_reasoning_effort, settings.llm_fallback_model),
            cache=AnswerCache(),
        )
        self.sync_service.load_index()


def create_connector(settings: Settings):
    if settings.connector == "gdrive":
        return GoogleDriveConnector(settings.google_service_account_file,
                                    settings.google_drive_folder_id)
    if settings.connector == "local":
        return LocalFolderConnector(settings.local_folder)
    raise ValueError(f"Unknown CONNECTOR: {settings.connector}")


def create_embedder(settings: Settings):
    if settings.embedding_provider == "sentence_transformers":
        return SentenceTransformerEmbedder(settings.embedding_model)
    if settings.embedding_provider == "hashing":
        return HashingEmbedder()
    raise ValueError(f"Unknown EMBEDDING_PROVIDER: {settings.embedding_provider}")
