"""Versioned, non-diagnostic suggestions; no external calls or automated notifications."""
import re
from sqlalchemy import select, delete
from app.models.recommendation import Recommendation, RecommendationFeedback, RecommendationComment, ProcessingReceipt

NOTICE_VERSION = 'wellness-v1'
CATALOG_VERSION = 'curated-v1'
CATALOG = [
    ('notice-progress', 'Notice what went well', 'Write down one thing you appreciated or accomplished. You can return to it later.', ['joy']),
    ('make-space', 'Make space for a difficult moment', 'If it feels useful, pause and write what you need right now. You do not have to resolve everything today.', ['sadness']),
    ('pause-plan', 'Choose one manageable next step', 'Take a short pause if you can, then list one task within your control and when you will revisit the rest.', ['fear']),
    ('step-back', 'Give yourself room before responding', 'Consider a short break before replying. Write down the issue and the outcome you would like from a conversation.', ['anger']),
    ('name-concern', 'Put the concern into words', 'Describe what felt unacceptable and what boundary or practical change would help. Choose an appropriate support channel if you want to raise it.', ['disgust']),
    ('small-checkin', 'A small personal check-in', 'Choose one priority and one thing that would make the rest of your day more manageable.', ['neutral']),
    ('hopeful-next-step', 'Build on what feels possible', 'Write down one outcome you hope for and a small step you can take toward it. Leave room to adjust your plan as things change.', ['optimism']),
    ('trusted-person', 'Consider a conversation', 'If you want company or another perspective, consider reaching out to someone you trust. You choose what to share.', ['sadness', 'fear', 'anger', 'disgust']),
]


def support_notice(text):
    normalized = text.casefold().replace('’', "'")
    # A narrow advisory trigger, not a clinical risk assessment. Keep negation attached.
    patterns = [r"\b(?:i (?:want|plan|intend) to|i am going to|i'm going to) (?:kill|hurt) myself\b",
                r'\bi (?:want|plan|intend) to end my life\b', r'\bi (?:am|feel) (?:in immediate danger|unsafe)\b',
                r'\bi (?:cannot|can\x27t|do not|don\x27t) (?:keep myself|stay) safe\b']
    if not any(re.search(pattern, normalized) for pattern in patterns):
        return None
    return {'priority': 'human_support', 'message': 'This app is not monitored and cannot provide emergency help. If you may be in immediate danger, contact local emergency services or a trusted person who can be with you. You can also seek qualified human support.',
            'automated_assessment': False}


def build_suggestions(analysis, text=''):
    safety = support_notice(text)
    if safety:
        return [{'id': None, 'catalog_key': 'human-support', 'title': 'Connect with human support',
                 'body': safety['message'], 'reason': 'Your wording may describe an immediate safety concern. This is not a diagnosis or a risk determination.',
                 'emotion_tags': [], 'decision': 'pending', 'feedback_available': False,
                 'catalog_version': CATALOG_VERSION}], safety
    labels = []
    supported={label for row in CATALOG for label in row[3]}
    for item in (analysis.get('transformer') or {}).get('emotions', []):
        if item['label'] in supported and item['label'] not in labels:
            labels.append(item['label'])
    selected = []
    if labels:
        # One first suggestion per distinct label before adding a shared support option.
        for label in labels:
            match = next((row for row in CATALOG if row[3] == [label]), None)
            if match and match not in selected: selected.append(match)
        reason = 'Model signals: ' + ', '.join(labels) + '. These are uncertain; choose only what feels relevant.'
    else:
        polarity = analysis.get('baseline', {}).get('polarity', 'Neutral')
        keys = {'Positive':['notice-progress','small-checkin'], 'Negative':['pause-plan','trusted-person']}.get(polarity, ['small-checkin'])
        selected = [row for key in keys for row in CATALOG if row[0] == key]
        reason = f'Based on a word-based {polarity.lower()} sentiment estimate; this does not identify your emotions.'
    if len(selected) < 3 and any(l in labels for l in ['sadness','fear','anger','disgust']):
        shared = CATALOG[-1]
        if shared not in selected: selected.append(shared)
    rows = [{'id': None, 'catalog_key':key, 'title':title, 'body':body, 'reason':reason,
             'emotion_tags':[label for label in tags if label in labels], 'decision':'pending',
             'feedback_available':False, 'catalog_version':CATALOG_VERSION} for key,title,body,tags in selected[:3]]
    return rows, None


def serialize(row, comment=None):
    return {'id':row.id,'analysis_id':row.analysis_id,'catalog_key':row.catalog_key,
            'title':row.title,'body':row.body,'reason':row.reason,'emotion_tags':row.emotion_tags,
            'decision':row.decision,'decision_at':row.decision_at,'created_at':row.created_at,
            'feedback_available':True,'catalog_version':CATALOG_VERSION,
            'feedback_comment':comment.comment if comment else '',
            'feedback_comment_updated_at':comment.updated_at if comment else None}


async def serialize_with_comments(db, rows):
    if not rows: return []
    comments=(await db.execute(select(RecommendationComment).where(
        RecommendationComment.recommendation_id.in_([row.id for row in rows]),
        RecommendationComment.user_id.in_({row.user_id for row in rows})))).scalars().all()
    by_id={(comment.recommendation_id,comment.user_id):comment for comment in comments}
    return [serialize(row,by_id.get((row.id,row.user_id))) for row in rows]


async def persist_suggestions(db, user_id, analysis_id, suggestions):
    existing = (await db.execute(select(Recommendation).where(Recommendation.user_id==user_id,
                Recommendation.analysis_id==analysis_id).order_by(Recommendation.created_at, Recommendation.id))).scalars().all()
    if existing:
        return await serialize_with_comments(db,existing)
    rows=[]
    for item in suggestions:
        row=Recommendation(user_id=user_id,analysis_id=analysis_id,
             **{key:item[key] for key in ['catalog_key','title','body','reason','emotion_tags']})
        db.add(row); rows.append(row)
    await db.flush()
    return [serialize(row) for row in rows]


async def remove_linked_records(db, user_id, analysis_ids=None):
    if analysis_ids == []: return
    statement=select(Recommendation.id).where(Recommendation.user_id==user_id)
    if analysis_ids is not None: statement=statement.where(Recommendation.analysis_id.in_(analysis_ids))
    ids=list((await db.execute(statement)).scalars())
    if ids:
        await db.execute(delete(RecommendationComment).where(RecommendationComment.user_id==user_id,
                         RecommendationComment.recommendation_id.in_(ids)))
        await db.execute(delete(RecommendationFeedback).where(RecommendationFeedback.user_id==user_id,
                         RecommendationFeedback.recommendation_id.in_(ids)))
        await db.execute(delete(Recommendation).where(Recommendation.user_id==user_id,Recommendation.id.in_(ids)))
    receipt=delete(ProcessingReceipt).where(ProcessingReceipt.user_id==user_id)
    if analysis_ids is not None: receipt=receipt.where(ProcessingReceipt.analysis_id.in_(analysis_ids))
    await db.execute(receipt)
