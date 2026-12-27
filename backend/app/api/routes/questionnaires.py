from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.api.deps import Admin, Staff
from app.core.errors import bad_request, conflict, not_found
from app.models import Question, Questionnaire, QuestionnaireAnswer, SecurityControl
from app.schemas import QuestionCreate, QuestionnaireDetail, QuestionnaireOut, QuestionOut, QuestionUpdate

router = APIRouter(prefix="/questionnaires", tags=["Questionnaire management"])


def _get(db, qid: str) -> Questionnaire:
    q = db.get(Questionnaire, qid, options=[selectinload(Questionnaire.questions)])
    if q is None:
        raise not_found("Questionnaire")
    return q


@router.get("", response_model=list[QuestionnaireOut])
def list_questionnaires(actor: Staff):
    rows = actor.db.scalars(select(Questionnaire).options(selectinload(Questionnaire.questions)).order_by(Questionnaire.title))
    return [QuestionnaireOut.model_validate(q).model_copy(update={"question_count": sum(x.is_active for x in q.questions)}) for q in rows]


@router.get("/{questionnaire_id}", response_model=QuestionnaireDetail)
def get_questionnaire(questionnaire_id: str, actor: Staff):
    q = _get(actor.db, questionnaire_id)
    return QuestionnaireDetail.model_validate(q).model_copy(update={"question_count": sum(x.is_active for x in q.questions)})


@router.post("/{questionnaire_id}/questions", response_model=QuestionOut, status_code=201)
def add_question(questionnaire_id: str, data: QuestionCreate, actor: Admin):
    db, q = actor.db, _get(actor.db, questionnaire_id)
    if db.get(SecurityControl, data.control_id) is None:
        raise bad_request("That control does not exist", "unknown_control")
    row = Question(questionnaire_id=q.id, position=max((x.position for x in q.questions), default=0) + 1, **data.model_dump())
    db.add(row)
    db.flush()
    actor.audit("questionnaire.updated", entity_type="question", entity_id=row.id, summary="Added a question")
    db.commit()
    return row


@router.patch("/{questionnaire_id}/questions/{question_id}", response_model=QuestionOut)
def update_question(questionnaire_id: str, question_id: str, data: QuestionUpdate, actor: Admin):
    db, row, changes = actor.db, actor.db.get(Question, question_id), data.model_dump(exclude_unset=True)
    if row is None or row.questionnaire_id != questionnaire_id:
        raise not_found("Question")
    if "text" in changes and changes["text"] != row.text and db.scalar(
            select(func.count()).select_from(QuestionnaireAnswer).where(QuestionnaireAnswer.question_id == row.id)):
        raise conflict("This question already has answers. Retire it and add a new one instead", "question_in_use")
    for k, v in changes.items():
        setattr(row, k, v)
    actor.audit("questionnaire.updated", entity_type="question", entity_id=row.id, summary=f"Changed question: {', '.join(changes)}")
    db.commit()
    return row
