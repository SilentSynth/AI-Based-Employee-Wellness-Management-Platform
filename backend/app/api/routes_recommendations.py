from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, model_validator, field_validator
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.api.routes_emotions import EmotionRequest, analyze_reflection
from app.api.routes_checkin import delete_reflections
from app.core.database import get_db
from app.models.user import User
from app.models.checkin import CheckInLog
from app.models.emotion import EmotionLog
from app.models.recommendation import Recommendation, RecommendationFeedback, RecommendationComment
from app.services.recommendations import build_suggestions, persist_suggestions, serialize_with_comments

router = APIRouter(tags=['Milestone 3: Recommendations and feedback'])


class RecommendRequest(BaseModel):
    analysis_id: str | None = Field(default=None, min_length=1, max_length=36)
    text: str | None = Field(default=None, min_length=1, max_length=10000)
    mode: Literal['vader','mixed'] = 'vader'

    @model_validator(mode='after')
    def one_source(self):
        if (self.analysis_id is None) == (self.text is None):
            raise ValueError('Supply either an owned analysis_id or text for a temporary preview')
        return self


class FeedbackRequest(BaseModel):
    decision: Literal['accepted','rejected','pending']


class CommentRequest(BaseModel):
    comment: str = Field(max_length=1000)

    @field_validator('comment')
    @classmethod
    def readable_comment(cls,value):
        if any(ord(char)<32 and char not in '\n\r\t' for char in value):
            raise ValueError('Feedback must not contain control characters')
        return value.strip()


@router.post('/analyze')
async def analyze(payload: EmotionRequest, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Canonical analysis endpoint; legacy /emotions/analyze remains supported."""
    return await analyze_reflection(payload,user,db)


@router.post('/recommend')
async def recommend(payload: RecommendRequest, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    if payload.text is not None:
        result = await analyze_reflection(EmotionRequest(text=payload.text,mode=payload.mode,save=False),user,db)
        return {'analysis_id':None,'saved':False,'recommendations':result['recommendations'],
                'safety':result['safety'],'model_error':result.get('model_error')}
    journal = (await db.execute(select(CheckInLog).where(CheckInLog.id==payload.analysis_id,
                CheckInLog.user_id==user.id))).scalar_one_or_none()
    if journal is None: raise HTTPException(404,'Analysis not found')
    mixed = (await db.execute(select(EmotionLog).where(EmotionLog.user_id==user.id,
                  EmotionLog.prediction['journal_id'].as_string()==journal.id))).scalars().first()
    prediction = mixed.prediction if mixed else {'baseline':{'polarity':journal.sentiment_tag},'transformer':None}
    suggestions,safety = build_suggestions(prediction,journal.raw_text)
    try:
        rows = await persist_suggestions(db,user.id,journal.id,suggestions)
        await db.commit()
    except IntegrityError:
        # Concurrent identical generation: preserve the first committed set.
        await db.rollback()
        existing=(await db.execute(select(Recommendation).where(Recommendation.user_id==user.id,
                  Recommendation.analysis_id==payload.analysis_id))).scalars().all()
        if not existing: raise HTTPException(409,'Please retry recommendation generation')
        rows=await serialize_with_comments(db,existing)
    return {'analysis_id':payload.analysis_id,'saved':True,'recommendations':rows,'safety':safety}


@router.post('/recommendations/{recommendation_id}/feedback')
async def feedback(recommendation_id: str, payload: FeedbackRequest,
                   user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    row=(await db.execute(select(Recommendation).where(Recommendation.id==recommendation_id,
         Recommendation.user_id==user.id).with_for_update())).scalar_one_or_none()
    if row is None: raise HTTPException(404,'Recommendation not found')
    if row.decision != payload.decision:
        row.decision=payload.decision
        row.decision_at=None if payload.decision=='pending' else datetime.now(timezone.utc)
        db.add(RecommendationFeedback(user_id=user.id,recommendation_id=row.id,decision=payload.decision))
        await db.commit()
        await db.refresh(row)
    return (await serialize_with_comments(db,[row]))[0]


@router.post('/recommendations/{recommendation_id}/comment')
async def comment_feedback(recommendation_id: str, payload: CommentRequest,
                           user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    row=(await db.execute(select(Recommendation).where(Recommendation.id==recommendation_id,
        Recommendation.user_id==user.id).with_for_update())).scalar_one_or_none()
    if row is None: raise HTTPException(404,'Recommendation not found')
    note=(await db.execute(select(RecommendationComment).where(
        RecommendationComment.recommendation_id==row.id,RecommendationComment.user_id==user.id))).scalar_one_or_none()
    if not payload.comment:
        if note is not None: await db.delete(note)
    elif note is None:
        db.add(RecommendationComment(recommendation_id=row.id,user_id=user.id,comment=payload.comment))
    elif note.comment!=payload.comment:
        note.comment=payload.comment
        note.updated_at=datetime.now(timezone.utc)
    await db.commit()
    return (await serialize_with_comments(db,[row]))[0]


@router.get('/recommendations/history')
async def recommendation_history(limit: int = Query(20,ge=1,le=100), offset: int = Query(0,ge=0),
                                 user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    rows=(await db.execute(select(Recommendation).where(Recommendation.user_id==user.id)
          .order_by(Recommendation.created_at.desc(),Recommendation.id).offset(offset).limit(limit))).scalars().all()
    return await serialize_with_comments(db,rows)


@router.get('/recommendations/analytics')
async def recommendation_analytics(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    rows=(await db.execute(select(Recommendation).where(Recommendation.user_id==user.id))).scalars().all()
    counts={key:sum(row.decision==key for row in rows) for key in ['accepted','rejected','pending']}
    decisions=counts['accepted']+counts['rejected']
    daily={}
    for row in rows:
        if row.decision_at and row.decision!='pending':
            date=row.decision_at.date().isoformat()
            day=daily.setdefault(date,{'date':date,'accepted':0,'rejected':0})
            day[row.decision]+=1
    event_count=(await db.execute(select(func.count()).select_from(RecommendationFeedback)
                                .where(RecommendationFeedback.user_id==user.id))).scalar_one()
    rate=counts['accepted']/decisions if decisions else None
    return {'issued':len(rows),**counts,'decided':decisions,'acceptance_rate':rate,
            'target':.75,'observed_target_met':rate>=.75 if rate is not None else None,
            'feedback_events':event_count,'daily':[daily[day] for day in sorted(daily)],
            'scope':'Current user only; descriptive feedback, not emotion accuracy or a representative pilot claim.',
            'definition':'Accepted / (accepted + rejected), using one current decision per recommendation. Pending excluded.'}


@router.get('/history')
async def history(limit: int = Query(20,ge=1,le=100),offset: int = Query(0,ge=0),
                  user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    entries=(await db.execute(select(CheckInLog).where(CheckInLog.user_id==user.id)
             .order_by(CheckInLog.created_at.desc(),CheckInLog.id).offset(offset).limit(limit))).scalars().all()
    ids=[entry.id for entry in entries]
    recommendations=(await db.execute(select(Recommendation).where(Recommendation.user_id==user.id,
                     Recommendation.analysis_id.in_(ids)))).scalars().all() if ids else []
    cards=await serialize_with_comments(db,recommendations)
    return [{'analysis_id':entry.id,'text':entry.raw_text,'created_at':entry.created_at,
             'sentiment':entry.sentiment_tag,'vader_scores':entry.vader_scores,
             'recommendations':[card for card in cards if card['analysis_id']==entry.id]}
            for entry in entries]


@router.get('/history/{analysis_id}')
async def history_entry(analysis_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    entry = (await db.execute(select(CheckInLog).where(CheckInLog.id == analysis_id,
                                                     CheckInLog.user_id == user.id))).scalar_one_or_none()
    if entry is None:
        raise HTTPException(404, 'Journal entry not found.')
    # Join by the saved journal ID, never by text (identical reflections can be separate entries).
    emotion = (await db.execute(select(EmotionLog).where(EmotionLog.user_id == user.id,
                (EmotionLog.prediction['journal_id'].as_string() == analysis_id) |
                (EmotionLog.prediction['analysis_id'].as_string() == analysis_id))
                .order_by(EmotionLog.created_at.desc(), EmotionLog.id).limit(1))).scalar_one_or_none()
    rows = (await db.execute(select(Recommendation).where(Recommendation.user_id == user.id,
                Recommendation.analysis_id == analysis_id).order_by(Recommendation.created_at, Recommendation.id))).scalars().all()
    return {'analysis_id': entry.id, 'text': entry.raw_text, 'created_at': entry.created_at,
            'source_type': entry.source_type, 'source_filename': entry.source_filename,
            'sentiment': entry.sentiment_tag, 'vader_scores': entry.vader_scores,
            'transformer': (emotion.prediction or {}).get('transformer') if emotion else None,
            'recommendations': await serialize_with_comments(db, rows)}


@router.delete('/history',status_code=204)
async def delete_history(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await delete_reflections(user,db)
