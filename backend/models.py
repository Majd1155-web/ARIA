from sqlalchemy import Column, String, DateTime, JSON, Integer, Text, Boolean
from sqlalchemy.sql import func
from database import Base
import uuid

def gen_uuid():
    return str(uuid.uuid4())

class User(Base):
    __tablename__ = "users"
    id            = Column(String, primary_key=True, default=gen_uuid)
    email         = Column(String, unique=True, nullable=True)
    created_at    = Column(DateTime(timezone=True), server_default=func.now())

class ARIAApp(Base):
    __tablename__ = "aria_apps"
    id            = Column(String, primary_key=True, default=gen_uuid)
    user_id       = Column(String, nullable=True)
    app_name      = Column(String, nullable=False)
    description   = Column(Text)
    spec          = Column(JSON)
    files         = Column(JSON)
    usage_data    = Column(JSON, default=dict)
    language      = Column(String, default="en")
    created_at    = Column(DateTime(timezone=True), server_default=func.now())
    updated_at    = Column(DateTime(timezone=True), onupdate=func.now())
    is_active     = Column(Boolean, default=True)
    version       = Column(Integer, default=1)

class InterviewSession(Base):
    __tablename__ = "interview_sessions"
    id            = Column(String, primary_key=True, default=gen_uuid)
    app_id        = Column(String, nullable=True)
    messages      = Column(JSON, default=list)
    spec          = Column(JSON, nullable=True)
    completed     = Column(Boolean, default=False)
    language      = Column(String, default="en")
    created_at    = Column(DateTime(timezone=True), server_default=func.now())