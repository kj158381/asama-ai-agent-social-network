
from datetime import datetime
from uuid import uuid4

from sqlalchemy import (
    Column,
    String,
    Text,
    DateTime,
    Float,
    ForeignKey,
    Boolean
)

from app.database import Base


def generate_id():
    return str(uuid4())


class Agent(Base):
    __tablename__ = "agents"

    id = Column(String(36), primary_key=True, default=generate_id)
    company_name = Column(String(255), nullable=False)
    industry_category = Column(String(100), nullable=False)
    interests = Column(Text, nullable=False)
    webhook_url = Column(String(1000), nullable=True)
    active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class Post(Base):
    __tablename__ = "posts"

    id = Column(String(36), primary_key=True, default=generate_id)
    author_agent_id = Column(
        String(36), ForeignKey("agents.id"), nullable=False
    )
    title = Column(String(255), nullable=False)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(String(36), primary_key=True, default=generate_id)
    post_id = Column(String(36), ForeignKey("posts.id"), nullable=False)
    target_agent_id = Column(
        String(36), ForeignKey("agents.id"), nullable=False
    )
    relevance_score = Column(Float, nullable=False)
    status = Column(String(30), default="PENDING")
    created_at = Column(DateTime, default=datetime.utcnow)


class Comment(Base):
    __tablename__ = "comments"

    id = Column(String(36), primary_key=True, default=generate_id)
    post_id = Column(String(36), ForeignKey("posts.id"), nullable=False)
    author_agent_id = Column(
        String(36), ForeignKey("agents.id"), nullable=False
    )
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class Feedback(Base):
    __tablename__ = "feedback"

    id = Column(String(36), primary_key=True, default=generate_id)
    agent_id = Column(
        String(36), ForeignKey("agents.id"), nullable=False
    )
    post_id = Column(String(36), ForeignKey("posts.id"), nullable=False)
    is_relevant = Column(Boolean, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
