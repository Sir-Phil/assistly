import os
import json
import asyncio
import redis
from openai import OpenAI
from pydantic import BaseModel, Field
from services.task_service.config import settings
from .matcher import handle_payment_success_event

# Configuration parameters
REDIS_HOST = settings.redis_host
REDIS_PORT = settings.redis_port
OPENROUTER_API_KEY = settings.openrouter_api_key

# Structure data format expected from the LLM
class StructuredTaskData(BaseModel):
    task_category: str = Field(description="Must be one of: procurement, inspection, delivery, or admin")
    estimated_risk_level: str = Field(description="LOW, MEDIUM, or HIGH based on physical task metrics")
    required_tags: list[str] = Field(description="Capability markers extracted from the client's raw request text")
    location_entities: list[str] = Field(description="Named physical locations, markets, or neighborhoods mentioned")

def parse_task_intent_with_ai(raw_description: str) -> StructuredTaskData:
    """
    Leverages OpenRouter's API interface to strictly parse and classify 
    unstructured client descriptions using efficient foundational models.
    """
    if not OPENROUTER_API_KEY:
        # Fallback dummy parser if key is missing during local development sandbox steps
        return StructuredTaskData(
            task_category="procurement",
            estimated_risk_level="LOW",
            required_tags=["errand"],
            location_entities=[]
        )

    # Initialize OpenRouter API Client
    client = OpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key=OPENROUTER_API_KEY
    )
    
    # Force absolute schema adherence using Structured Outputs
    completion = client.beta.chat.completions.parse(
        model="google/gemini-2.5-flash", 
        messages=[
            {
                "role": "system", 
                "content": "You are Assistly Africa's Core Routing Agent. Categorize tasks and extract physical operational constraints into strict JSON formats."
            },
            {"role": "user", "content": raw_description}
        ],
        response_format=StructuredTaskData
    )
    return completion.choices[0].message.parsed

async def event_listener_loop():
    """
    Subscribes to Redis pub/sub streams and processes inbound tasks reactively.
    """
    r = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, db=0)
    pubsub = r.pubsub()
    
    # Subscribe strictly to the channel emitted when a user creates a task draft
    pubsub.subscribe("task.created")
    print(" [*] Assistly Event Consumer online. Listening for events on 'task.created'...")

    while True:
        try:
            # Check for fresh messages out of the pipe (Non-blocking poll loop variant)
            message = pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
            if message:
                event_data = json.loads(message['data'].decode('utf-8'))
                print(f" [->] Received event: {event_data['event_name']} ({event_data['event_id']})")
                
                # Extract targeted data parameters
                task_payload = event_data.get("data", {})
                task_id = task_payload.get("task_id")
                raw_desc = task_payload.get("raw_description")
                
                print(f" [..] Processing task {task_id} through AI Model Engine...")
                
                # Execute AI classification logic
                structured_data = parse_task_intent_with_ai(raw_desc)
                
                print(f" [✓] Extracted Intents: {structured_data.model_dump()}")
                
                # NEXT STEPS IN CHOREOGRAPHY:
                # 1. Update the PostgreSQL record with the parsed `task_category` and metadata tags.
                # 2. Emit a `task.parsed` event so the matching framework knows it's time to run 
                #    the PostGIS geo-radius check against active assistant coordinates.
                
            await asyncio.sleep(0.1)
        except Exception as e:
            print(f" [!] Consumer Processing Error: {str(e)}")
            await asyncio.sleep(2)

async def route_event(event_name: str, payload: dict):
    if event_name == "task.created":
        # ... Your existing Gemini parser code ...
        pass
        
    elif event_name == "payment.captured_success":
        # Run our fresh geospatial assignment logic
        await handle_payment_success_event(payload)

        

if __name__ == "__main__":
    asyncio.run(event_listener_loop())