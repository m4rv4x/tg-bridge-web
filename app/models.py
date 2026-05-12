"""Modèles SQLAlchemy."""

from datetime import datetime
from sqlalchemy import BigInteger, Boolean, String, Integer, DateTime, JSON, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Rule(Base):
    __tablename__ = "rules"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String, default="Nouvelle règle")
    source_id: Mapped[int] = mapped_column(BigInteger)
    dest_id: Mapped[int] = mapped_column(BigInteger)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    header: Mapped[str] = mapped_column(String, default="")
    all_keywords: Mapped[list] = mapped_column(JSON, default=list)
    any_keywords: Mapped[list] = mapped_column(JSON, default=list)
    exclude_keywords: Mapped[list] = mapped_column(JSON, default=list)
    min_length: Mapped[int] = mapped_column(Integer, default=0)
    max_length: Mapped[int] = mapped_column(Integer, default=0)
    regex: Mapped[str] = mapped_column(String, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ForwardLog(Base):
    __tablename__ = "forward_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    rule_name: Mapped[str] = mapped_column(String)
    source_id: Mapped[int] = mapped_column(BigInteger)
    dest_id: Mapped[int] = mapped_column(BigInteger)
    preview: Mapped[str] = mapped_column(String, default="")
    status: Mapped[str] = mapped_column(String, default="ok")  # ok, error, filtered
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
