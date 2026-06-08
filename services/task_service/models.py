import enum
from sqlalchemy import Column, String, Text, Enum, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
import uuid
from datetime import datetime
from .database import Base

class TaskState(str, enum.Enum):
    DRAFT = "DRAFT"
    WAITING_PAYMENT = "WAITING_PAYMENT"
    MATCHING = "MATCHING"
    ACCEPTED = "ACCEPTED"
    IN_TRANSIT = "IN_TRANSIT"
    COMPLETED = "COMPLETED"
    DISPUTED = "DISPUTED"

class Task(Base):
    __tablename__ = "tasks"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    client_id = Column(UUID(as_uuid=True), nullable=False)
    state = Column(Enum(TaskState), default=TaskState.DRAFT, nullable=False)
    raw_description = Column(Text, nullable=False)
    
    # PostGIS stores geography/geometry coordinates as a hex string internally
    # For now, we store the raw text or geometry reference point
    pickup_location = Column(String, nullable=True) 
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)