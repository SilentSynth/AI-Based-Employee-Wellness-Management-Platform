from typing import Annotated, Literal
from fastapi import APIRouter, Depends, HTTPException, Query, Response, UploadFile, File, Form
from pydantic import BaseModel, Field
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool
from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.models.emotion import EmotionLog
from app.models.checkin import CheckInLog
from app.models.recommendation import ProcessingReceipt
from app.services.recommendations import build_suggestions, persist_suggestions, remove_linked_records
from app.nlp.document_reader import read_document
from app.nlp.preprocessor import preprocessor
from app.nlp.vader_engine import vader_engine
from app.nlp.emotion_engine import emotion_engine, ModelUnavailable, InferenceBusy, LABELS
from app.nlp.taxonomy import artifact_labels

router = APIRouter(prefix="/emotions", tags=["Milestone 2: Emotion comparison"])


class EmotionRequest(BaseModel):
    text: str = Field(min_length=1, max_length=10000)
    save: bool = False
    mode: Literal['vader', 'mixed'] = 'mixed'
    notice_version: Literal['wellness-v1'] | None = None


@router.get("/status")
async def model_status(user: User = Depends(get_current_user)):
    try:
        await run_in_threadpool(emotion_engine._load)
        return {"available": True, "model": emotion_engine.metadata["base_model"], "labels": artifact_labels(emotion_engine.metadata)}
    except ModelUnavailable as exc:
        return {"available": False, "detail": str(exc), "labels": LABELS}


@router.post("/analyze")
async def analyze(payload: EmotionRequest, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await analyze_reflection(payload, user, db)


async def analyze_reflection(payload, user, db, source_type='direct_text', filename=None):
    cleaned = preprocessor.clean_text(payload.text)
    if not cleaned:
        raise HTTPException(422, "Enter readable text before retrying.")
    baseline_scores, tag, summary = vader_engine.analyze(cleaned)
    result = {"mode": payload.mode, "baseline": {"scores": baseline_scores, "polarity": tag, "summary": summary},
              "transformer": None, "saved": False, "analysis_id": None,
              "support_notice": "If you feel unsafe or overwhelmed, contact a trusted person or qualified human support. This tool is not monitored and cannot provide emergency care."}
    result['recommendations'],result['safety']=build_suggestions(result,cleaned)
    result['processing_notice_version']=payload.notice_version
    if payload.mode == 'mixed':
        try:
            result["transformer"] = await run_in_threadpool(emotion_engine.predict, cleaned)
        except InferenceBusy as exc:
            raise HTTPException(503, str(exc), headers={'Retry-After':'1'}) from exc
        except ModelUnavailable as exc:
            result["model_error"] = str(exc)
            return result  # Baseline remains usable; never persist a failed inference.
    result['recommendations'],result['safety']=build_suggestions(result,cleaned)
    if payload.save:
        journal = CheckInLog(user_id=user.id, source_type=source_type, source_filename=filename,
                             raw_text=payload.text, preprocessed_text=cleaned,
                             vader_scores=baseline_scores, sentiment_tag=tag)
        db.add(journal)
        await db.flush()
        result.update(saved=True, journal_id=journal.id, analysis_id=journal.id)
        row = journal
        if payload.mode == 'mixed':
            row = EmotionLog(user_id=user.id, text=payload.text, prediction={k:v for k,v in result.items() if k!='recommendations'})
            db.add(row)
        if payload.notice_version:
            db.add(ProcessingReceipt(user_id=user.id,analysis_id=journal.id,notice_version=payload.notice_version))
        result['recommendations']=await persist_suggestions(db,user.id,journal.id,result['recommendations'])
        await db.commit()
        await db.refresh(row)
        result.update(saved=True, id=row.id)
    return result


@router.post('/upload')
async def analyze_document(file: UploadFile = File(...), mode: Literal['vader', 'mixed'] = Form('mixed'),
                           save: bool = Form(False), notice_version: Literal['wellness-v1'] | None = Form(None), user: User = Depends(get_current_user),
                           db: AsyncSession = Depends(get_db)):
    text, filename, source_type = await read_document(file)
    result = await analyze_reflection(EmotionRequest(text=text[:10000], mode=mode, save=save,notice_version=notice_version),
                                      user, db, source_type, filename)
    result.update(source_filename=filename, input_truncated=len(text) > 10000)
    return result


@router.get("/history")
async def history(limit: Annotated[int, Query(ge=1, le=100)] = 20,
                  user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(EmotionLog).where(EmotionLog.user_id == user.id)
                            .order_by(EmotionLog.created_at.desc()).limit(limit))).scalars().all()
    return [{"id": r.id, "text": r.text, "created_at": r.created_at, "prediction": r.prediction} for r in rows]


@router.delete("/history", status_code=204)
async def clear_history(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(EmotionLog).where(EmotionLog.user_id == user.id))).scalars().all()
    journal_ids = [r.prediction.get('journal_id') for r in rows if r.prediction.get('journal_id')]
    if journal_ids:
        await remove_linked_records(db,user.id,journal_ids)
        await db.execute(delete(CheckInLog).where(CheckInLog.user_id == user.id, CheckInLog.id.in_(journal_ids)))
    await db.execute(delete(EmotionLog).where(EmotionLog.user_id == user.id))
    await db.commit()
    return Response(status_code=204)
