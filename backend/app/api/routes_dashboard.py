from collections import Counter
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_admin
from app.core.database import get_db
from app.models.user import User
from app.models.checkin import CheckInLog
from app.models.emotion import EmotionLog
from app.models.recommendation import Recommendation
from app.services.api_metrics import api_metrics

router = APIRouter(tags=['Dashboard analytics'])


def utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def period_start(value, frequency):
    value = utc(value).replace(hour=0, minute=0, second=0, microsecond=0)
    return value.replace(day=1) if frequency == 'monthly' else value - timedelta(days=value.weekday())


def previous_month(value):
    return (value.replace(day=1) - timedelta(days=1)).replace(day=1)


def emotion_dashboard(rows, now=None):
    now = now or datetime.now(timezone.utc)
    parsed = []
    for prediction, created_at in rows:
        emotions = ((prediction or {}).get('transformer') or {}).get('emotions', []) or []
        labels = {item['label'] for item in emotions if isinstance(item, dict) and isinstance(item.get('label'), str)}
        parsed.append((labels, utc(created_at)))
    counts = Counter(label for labels, _ in parsed for label in labels)
    selections = sum(counts.values())
    distribution = [{'label': label, 'count': count,
                     'selection_percent': round(count / selections * 100, 2),
                     'entry_percent': round(count / len(parsed) * 100, 2)}
                    for label, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))]
    trends = {}
    for frequency in ['weekly', 'monthly']:
        dates = [period_start(now, frequency)]
        for _ in range(11):
            dates.append(previous_month(dates[-1]) if frequency == 'monthly' else dates[-1] - timedelta(days=7))
        buckets = {date: {'period': date.date().isoformat(), 'entries': 0, 'counts': {label: 0 for label in counts}} for date in reversed(dates)}
        for labels, created_at in parsed:
            bucket = buckets.get(period_start(created_at, frequency))
            if bucket is not None:
                bucket['entries'] += 1
                for label in labels:
                    bucket['counts'][label] += 1
        trends[frequency] = list(buckets.values())
    return {'total_analyses': len(parsed), 'label_selections': selections,
            'without_selected_emotions': sum(not labels for labels, _ in parsed),
            'distribution': distribution, 'top_emotions': distribution[:3], 'trends': trends,
            'timezone': 'UTC', 'scope': 'All your saved mixed-emotion analyses; temporary analyses are excluded.'}


@router.get('/analytics/dashboard')
async def personal_dashboard(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(EmotionLog.prediction, EmotionLog.created_at).where(EmotionLog.user_id == user.id))).all()
    return emotion_dashboard(rows)


@router.get('/admin/analytics')
async def admin_dashboard(user: User = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    users = (await db.execute(select(func.count()).select_from(User))).scalar_one()
    analyses = (await db.execute(select(func.count()).select_from(CheckInLog))).scalar_one()
    decisions = dict((await db.execute(select(Recommendation.decision, func.count()).group_by(Recommendation.decision))).all())
    total = sum(decisions.values())
    accepted = decisions.get('accepted', 0)
    rejected = decisions.get('rejected', 0)
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    first = today - timedelta(days=29)
    # SQL aggregation returns dates/counts only; admin never receives journal or feedback text.
    timestamp = func.timezone('UTC', Recommendation.created_at) if db.get_bind().dialect.name == 'postgresql' else Recommendation.created_at
    date_column = func.date(timestamp)
    usage = (await db.execute(select(date_column, func.count())
                             .where(Recommendation.created_at >= first).group_by(date_column))).all()
    by_date = {str(date): count for date, count in usage}
    metrics = api_metrics.snapshot()
    return {'registered_users': users, 'active_users': metrics.pop('active_users'),
            'active_definition': 'Unique accounts making authenticated API requests in this process within the last 24 hours, since startup.',
            'saved_analyses': analyses, 'recommendations_generated': total,
            'accepted': accepted, 'rejected': rejected, 'pending': decisions.get('pending', 0),
            'acceptance_rate_percent': round(accepted / total * 100, 2) if total else None,
            'answered_acceptance_rate_percent': round(accepted / (accepted + rejected) * 100, 2) if accepted + rejected else None,
            'usage': [{'date': (first + timedelta(days=i)).date().isoformat(),
                       'count': by_date.get((first + timedelta(days=i)).date().isoformat(), 0)} for i in range(30)],
            'totals_scope': 'Current stored records across all accounts. Deletions reduce totals; temporary previews are excluded. A mixed saved entry counts once.',
            'performance': metrics}
