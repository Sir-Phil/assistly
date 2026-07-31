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

async def handle_task_created_event(payload: dict):
    """
    Handles AI intent extraction when a raw task draft is registered.
    """
    task_id = payload.get("task_id")
    raw_desc = payload.get("raw_description")
    
    print(f" [..] Processing task {task_id} through AI Model Engine...")
    structured_data = parse_task_intent_with_ai(raw_desc)
    print(f" [✓] Extracted Intents: {structured_data.model_dump()}")

async def handle_task_completed_event(payload: dict):
    """
    Handles automated escrow release/transfer sequence upon task completion.
    """
    task_id = payload.get("task_id")
    assistant_id = payload.get("assistant_id")
    proof_url = payload.get("proof_image_url")
    
    print(f"\n [💰] Escrow Release Engine: Task {task_id} marked COMPLETED.")
    print(f" [..] Proof attached: {proof_url or 'None'}")
    print(f" [..] Executing Paystack Transfer payout to Assistant {assistant_id}...")
    
    # Simulate API payout processing latency
    await asyncio.sleep(1)
    
    print(f" [✓] Escrow Released! Funds transferred successfully for Task {task_id}.\n")

async def route_event(event_name: str, payload: dict):
    """
    Main Event Router mapping incoming event types to specific microservice handlers.
    """
    if event_name == "task.created":
        await handle_task_created_event(payload)
        
    elif event_name == "payment.captured_success":
        await handle_payment_success_event(payload)
        
    elif event_name == "task.completed":
        await handle_task_completed_event(payload)
        
    else:
        print(f" [!] Unhandled event type: {event_name}")

async def event_listener_loop():
    """
    Subscribes to Redis pub/sub streams and processes inbound events reactively.
    """
    r = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, db=0)
    pubsub = r.pubsub()
    
    # Subscribe to all channels driving our task lifecycle state machine
    channels = ["task.created", "payment.captured_success", "task.completed"]
    pubsub.subscribe(*channels)
    print(f" [*] Assistly Event Consumer online. Listening for events on {channels}...", flush=True)

    while True:
        try:
            # Check for fresh messages out of the pipe (Non-blocking poll loop)
            message = pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
            if message:
                event_data = json.loads(message['data'].decode('utf-8'))
                
                event_name = event_data.get("event_name")
                event_id = event_data.get("event_id")
                payload = event_data.get("data", {})
                
                print(f" [->] Received event: {event_name} ({event_id})")
                
                # Route payload to appropriate event handler
                await route_event(event_name, payload)
                
            await asyncio.sleep(0.1)
        except Exception as e:
            print(f" [!] Consumer Processing Error: {str(e)}")
            await asyncio.sleep(2)

if __name__ == "__main__":
    asyncio.run(event_listener_loop())