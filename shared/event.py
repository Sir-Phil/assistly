from pydantic import BaseModel, Field, EmailStr
from uuid import UUID, uuid4
from datetime import datetime
from typing import List, Optional, Dict, Any
from enum import Enum

# ============================================================================
# SHARED BASE ENVELOPE
# ============================================================================
class BaseEvent(BaseModel):
    event_id: UUID = Field(default_factory=uuid4)
    event_name: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    version: str = "2.0"

# ============================================================================
# USER SERVICE EVENTS
# ============================================================================
class UserVerifiedPayload(BaseModel):
    user_id: UUID
    previous_tier: str
    new_tier: str # e.g., 'SILVER' or 'GOLD'
    identity_reference: Optional[str] = None

class UserVerifiedEvent(BaseEvent):
    event_name: str = "user.identity_verified"
    data: UserVerifiedPayload

# ============================================================================
# TASK SERVICE EVENTS
# ============================================================================
class GeoCoordinates(BaseModel):
    latitude: float
    longitude: float

class TaskCreatedPayload(BaseModel):
    task_id: UUID
    client_id: UUID
    raw_description: str
    coordinates: Optional[GeoCoordinates] = None

class TaskCreatedEvent(BaseEvent):
    event_name: str = "task.created"
    data: TaskCreatedPayload

class TaskParsedPayload(BaseModel):
    task_id: UUID
    category: str
    risk_level: str
    tags: List[str]
    locations_extracted: List[str]

class TaskParsedEvent(BaseEvent):
    event_name: str = "task.intent_parsed"
    data: TaskParsedPayload

class TaskMatchedPayload(BaseModel):
    task_id: UUID
    booking_id: UUID
    assistant_id: UUID
    distance_meters: float

class TaskMatchedEvent(BaseEvent):
    event_name: str = "task.matched_to_assistant"
    data: TaskMatchedPayload

# ============================================================================
# PAYMENT & ESCROW SERVICE EVENTS
# ============================================================================
class PaymentCapturedPayload(BaseModel):
    transaction_id: UUID
    task_id: UUID
    client_id: UUID
    amount: float
    currency: str = "NGN"
    gateway_reference: str

class PaymentCapturedEvent(BaseEvent):
    event_name: str = "payment.captured_success"
    data: PaymentCapturedPayload

class EscrowLockedPayload(BaseModel):
    escrow_id: UUID
    task_id: UUID
    amount_secured: float
    ledger_timestamp: datetime

class EscrowLockedEvent(BaseEvent):
    event_name: str = "escrow.funds_secured"
    data: EscrowLockedPayload

class PayoutReleasedPayload(BaseModel):
    task_id: UUID
    assistant_id: UUID
    payout_amount: float
    platform_fee: float
    currency: str = "NGN"

class PayoutReleasedEvent(BaseEvent):
    event_name: str = "escrow.payout_released"
    data: PayoutReleasedPayload