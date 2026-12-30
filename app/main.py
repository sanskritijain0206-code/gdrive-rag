"""Starts the API. Run with: uvicorn app.main:app"""
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import ask_routes, sync_routes
from app.config import Settings
from app.container import Container


def create_app(container: Container | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.container = container or Container(Settings())
        yield

    app = FastAPI(title="Google Drive RAG", version="1.0.0", lifespan=lifespan)
    app.include_router(sync_routes.router)
    app.include_router(ask_routes.router)

    @app.get("/health")
    def health():
        return {"status": "ok"}

    return app


app = create_app()
