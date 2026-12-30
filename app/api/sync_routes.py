"""POST /sync-drive and GET /documents"""
from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, Request

from app.api.schemas import DocumentInfo, SyncResponse
from app.api.security import is_admin
from app.connectors.base import ConnectorError
from app.services.sync_service import SyncAlreadyRunning

router = APIRouter()


@router.post("/sync-drive", response_model=SyncResponse)
async def sync_drive(request: Request):
    """Bring the knowledge base up to date with the Drive folder."""
    try:
        report = await request.app.state.container.sync_service.sync()
    except SyncAlreadyRunning:
        raise HTTPException(status_code=409, detail="A sync is already running")
    except ConnectorError as error:
        raise HTTPException(status_code=502, detail=str(error))
    return asdict(report)


@router.get("/documents", response_model=list[DocumentInfo])
def list_documents(request: Request, admin: bool = Depends(is_admin)):
    """Show what is stored. Restricted files are only shown to an admin."""
    rows = request.app.state.container.database.get_documents().values()
    return [DocumentInfo(**{**dict(row), "chunks": row["chunk_count"]})
            for row in rows if admin or not row["restricted"]]
