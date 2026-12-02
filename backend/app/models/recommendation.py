import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, JSON, String, Text, UniqueConstraint, CheckConstraint
from app.models.base import Base


class Recommendation(Base):
    __tablename__ = 'recommendations'
    __table_args__ = (UniqueConstraint('user_id', 'analysis_id', 'catalog_key', name='uq_recommendation_analysis_catalog'),
                      CheckConstraint("decision IN ('pending','accepted','rejected')", name='ck_recommendation_decision'))
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    analysis_id = Column(String(36), ForeignKey('check_in_logs.id', ondelete='CASCADE'), nullable=False, index=True)
    catalog_key = Column(String(60), nullable=False)
    title = Column(String(200), nullable=False)
    body = Column(Text, nullable=False)
    reason = Column(Text, nullable=False)
    emotion_tags = Column(JSON, nullable=False)
    decision = Column(String(12), nullable=False, default='pending')
    decision_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class RecommendationFeedback(Base):
    __tablename__ = 'recommendation_feedback'
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    recommendation_id = Column(String(36), ForeignKey('recommendations.id', ondelete='CASCADE'), nullable=False, index=True)
    decision = Column(String(12), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class RecommendationComment(Base):
    __tablename__ = 'recommendation_comments'
    recommendation_id = Column(String(36), ForeignKey('recommendations.id', ondelete='CASCADE'), primary_key=True)
    user_id = Column(String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    comment = Column(Text, nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class ProcessingReceipt(Base):
    __tablename__ = 'processing_receipts'
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    analysis_id = Column(String(36), ForeignKey('check_in_logs.id', ondelete='CASCADE'), nullable=False, unique=True)
    notice_version = Column(String(30), nullable=False)
    action = Column(String(40), nullable=False, default='analyze_and_save')
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
