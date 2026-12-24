"""
RAG Chat Router: Cited Q&A over FDA SPL drug labels (boxed_warning, warnings_and_precautions, adverse_reactions).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ai.rag.qa_chain import answer_label_question
from backend.app.core.security import get_current_user
from backend.app.db.models import User
from backend.app.db.session import get_db
from backend.app.schemas.schemas import ChatRequest, ChatResponse, LabelCitation

router = APIRouter(prefix="/chat", tags=["Label RAG Chat"])


@router.post("", response_model=ChatResponse)
def chat_with_labels(
    payload: ChatRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> ChatResponse:
    result = answer_label_question(
        db=db,
        question=payload.question,
        drug_name=payload.drug_name,
        top_k=payload.top_k,
    )
    return ChatResponse(
        answer=result["answer"],
        citations=[LabelCitation(**c) for c in result["citations"]],
        grounded=result["grounded"],
        model_used=result["model_used"],
    )
