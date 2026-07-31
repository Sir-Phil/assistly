import enum
from sqlalchemy import Column, String, Text, Enum, DateTime, ForeignKey, Boolean
from sqlalchemy.dialects.postgresql import UUID
from geoalchemy2 import Geography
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
    assistant_id = Column(UUID(as_uuid=True), ForeignKey("assistants.id"), nullable=True) 
    state = Column(Enum(TaskState), default=TaskState.DRAFT, nullable=False)
    raw_description = Column(Text, nullable=False)
    
    # PostGIS stores geography/geometry coordinates as a hex string internally
    # For now, we store the raw text or geometry reference point
    pickup_location = Column(String, nullable=True) 
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class Assistant(Base):
    __tablename__ = "assistants"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String, nullable=False)
    is_active = Column(Boolean, default=True)
    is_available = Column(Boolean, default=True)
    
    # PostGIS geography point (longitude, latitude) SRID 4326
    current_location = Column(Geography(geometry_type='POINT', srid=4326), nullable=True)
    
    # Categorical skills of the assistant (e.g., ["procurement", "delivery"])
    skills = Column(String, nullable=True)