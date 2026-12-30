"""POST /ask"""
from fastapi import APIRouter, Depends, HTTPException, Request

from app.api.schemas import AskRequest, AskResponse, Passage
from app.api.security import is_admin
from app.llm.llm_client import LLMError
from app.models import SearchFilters

router = APIRouter()


@router.post("/ask", response_model=AskResponse, response_model_exclude_none=True)
def ask(body: AskRequest, request: Request, admin: bool = Depends(is_admin)):
    """Answer a question using only the synced documents."""
    question = body.query.strip()
    if not question:
        raise HTTPException(status_code=422, detail="The query is empty")

    container = request.app.state.container
    filters = SearchFilters(**body.filters.model_dump(), include_restricted=admin)
    try:
        result = container.ask_service.ask(question, filters,
                                           body.top_k or container.settings.top_k)
    except LLMError as error:
        raise HTTPException(status_code=502, detail=str(error))

    passages = None
    if body.include_passages:
        passages = [Passage(doc_id=c.doc_id, file_name=c.file_name, text=c.text)
                    for c in result.chunks]
    return AskResponse(answer=result.answer, sources=result.sources, mode=result.mode,
                       cached=result.cached, passages=passages)
