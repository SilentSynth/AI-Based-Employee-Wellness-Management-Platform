from datetime import date, datetime, time, timedelta, timezone
from typing import Literal

from pydantic import BaseModel, Field, model_validator, field_validator
from sqlalchemy import select, func

from app.models.checkin import CheckInLog
from app.models.emotion import EmotionLog
from app.models.recommendation import Recommendation
from app.services.recommendations import serialize_with_comments
from app.nlp.taxonomy import ORIGINAL_LABELS


class JournalFilters(BaseModel):
    search: str = Field(default='', max_length=200)
    sentiment: Literal['Positive','Neutral','Negative'] | None = None
    emotion: str | None = Field(default=None, max_length=40)
    date_from: date | None = None
    date_to: date | None = None

    @field_validator('emotion')
    @classmethod
    def known_emotion(cls, value):
        if value is not None and value not in set(ORIGINAL_LABELS) | {'optimism'}:
            raise ValueError('Unknown emotion label')
        return value

    @model_validator(mode='after')
    def valid_dates(self):
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError('Start date must not be after end date')
        return self


class JournalSearch(JournalFilters):
    limit: int = Field(default=10, ge=1, le=100)
    offset: int = Field(default=0, ge=0)


class JournalExport(JournalFilters):
    format: Literal['csv','pdf']


async def journal_rows(db, user_id, filters, limit=10, offset=0):
    predictions = (await db.execute(select(EmotionLog.prediction).where(EmotionLog.user_id == user_id))).scalars().all()
    by_id = {}
    for prediction in predictions:
        key = prediction.get('journal_id') or prediction.get('analysis_id')
        if key:
            by_id[key] = (prediction.get('transformer') or {}).get('emotions', [])
    conditions = [CheckInLog.user_id == user_id]
    if filters.search.strip():
        escaped = filters.search.strip().replace('\\','\\\\').replace('%','\\%').replace('_','\\_')
        conditions.append(CheckInLog.raw_text.ilike('%' + escaped + '%', escape='\\'))
    if filters.sentiment:
        conditions.append(CheckInLog.sentiment_tag == filters.sentiment)
    if filters.emotion:
        ids = [key for key, values in by_id.items() if any(item.get('label') == filters.emotion for item in values)]
        conditions.append(CheckInLog.id.in_(ids))
    if filters.date_from:
        conditions.append(CheckInLog.created_at >= datetime.combine(filters.date_from, time.min, timezone.utc))
    if filters.date_to:
        conditions.append(CheckInLog.created_at <= datetime.combine(filters.date_to, time.max, timezone.utc))
    total = (await db.execute(select(func.count()).select_from(CheckInLog).where(*conditions))).scalar_one()
    rows = (await db.execute(select(CheckInLog).where(*conditions).order_by(CheckInLog.created_at.desc(),CheckInLog.id).limit(limit).offset(offset))).scalars().all()
    records = [{'id':row.id,'raw_text':row.raw_text,'created_at':row.created_at,'sentiment_tag':row.sentiment_tag,
                'vader_scores':row.vader_scores,'source_type':row.source_type,'source_filename':row.source_filename,
                'emotions':by_id.get(row.id, [])} for row in rows]
    return records, total


async def add_export_recommendations(db, user_id, records):
    if not records:
        return records
    rows = (await db.execute(select(Recommendation).where(Recommendation.user_id == user_id,
                         Recommendation.analysis_id.in_([row['id'] for row in records])))).scalars().all()
    cards = await serialize_with_comments(db, rows)
    for row in records:
        row['recommendations'] = [card for card in cards if card['analysis_id'] == row['id']]
    return records
