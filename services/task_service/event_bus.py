import json
import redis
import os
from datetime import datetime
from pydantic import BaseModel, Field
from uuid import UUID, uuid4

REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", 6379))

# Synchronous connection pool for instant fire-and-forget event publishing
redis_client = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, db=0)

class BaseEvent(BaseModel):
    event_id: UUID = Field(default_factory=uuid4)
    event_name: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    version: str = "1.0"

def publish_event(event_name: str, payload: dict):
    """
    Publishes an immutable structural event schema to the Redis Message Bus.
    """
    event = BaseEvent(event_name=event_name)
    full_payload = {
        "event_id": str(event.event_id),
        "event_name": event.event_name,
        "timestamp": event.timestamp.isoformat(),
        "version": event.version,
        "data": payload
    }
    
    # Publish to a channel named after the event type
    redis_client.publish(event_name, json.dumps(full_payload))
    print(f" [x] Published Event: {event_name}")