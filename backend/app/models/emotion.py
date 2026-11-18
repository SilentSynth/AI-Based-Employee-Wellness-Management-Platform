import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Text, JSON, DateTime, ForeignKey
from app.models.base import Base


class EmotionLog(Base):
    __tablename__ = "emotion_logs"
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    text = Column(Text, nullable=False)
    prediction = Column(JSON, nullable=False)
    # Legacy column retained for existing databases; records workflow version, not checkbox consent.
    consent_version = Column(String(30), nullable=False, default="analysis-v2")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
