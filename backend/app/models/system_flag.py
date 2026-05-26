"""SystemFlag model for platform-level flags and switches"""
from sqlalchemy import Column, Text, DateTime
from app.db import Base
from datetime import datetime, timezone


class SystemFlag(Base):
    __tablename__ = "system_flags"

    key = Column(Text, primary_key=True)
    value = Column(Text, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
