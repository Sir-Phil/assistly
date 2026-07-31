import json
import asyncio
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text
from .database import AsyncSessionLocal
from .models import Task, Assistant, TaskState

async def find_local_assistants(task_id: UUID, db: AsyncSession):
    """
    Uses PostGIS spatial queries to find the closest available assistants
    within a 10km (10000 meters) radius of the task's pickup location.
    """
    # 1. Fetch the target task
    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalars().first()
    
    if not task or not task.pickup_location:
        print(f"[-] Matcher Error: Task {task_id} has no pickup location defined.", flush=True)
        return []

    print(f"[..] Finding assistants near coordinate: {task.pickup_location}", flush=True)

    # 2. Query assistants within 10km radius using PostGIS ST_DWithin
    spatial_query = text("""
        SELECT id, name, ST_Distance(current_location, ST_GeomFromText(:pickup_loc, 4326)) as distance
        FROM assistants
        WHERE is_active = true 
          AND is_available = true
          AND ST_DWithin(
              current_location, 
              ST_GeomFromText(:pickup_loc, 4326), 
              10000 -- 10 kilometers radius (in meters)
          )
        ORDER BY distance ASC
        LIMIT 5;
    """)

    results = await db.execute(spatial_query, {"pickup_loc": task.pickup_location})
    # Fetch mapping representations so attribute/key access works cleanly
    matched_candidates = results.mappings().all()

    return matched_candidates


async def handle_payment_success_event(event_data: dict):
    """
    Triggered when a payment event is processed.
    """
    raw_task_id = event_data.get("task_id")
    if not raw_task_id:
        print("[-] Matcher Error: Received payment event without a task_id.", flush=True)
        return

    task_id = UUID(str(raw_task_id))
    print(f"[⚡] Matcher detected payment success for Task {task_id}. Initiating geospatial lookup...", flush=True)

    async with AsyncSessionLocal() as db:
        candidates = await find_local_assistants(task_id, db)
        
        if not candidates:
            print(f"[-] No qualified assistants found within 10km for Task {task_id}.", flush=True)
            return

        print(f"[✓] Found {len(candidates)} local candidate(s) nearby:", flush=True)
        for idx, assistant in enumerate(candidates, 1):
            dist_km = round(assistant["distance"] / 1000, 2)
            print(f"   {idx}. {assistant['name']} ({dist_km} km away) - ID: {assistant['id']}", flush=True)
            
        # Assign the closest candidate
        closest_assistant = candidates[0]
        print(f"[-->] Auto-assigning Task {task_id} to closest candidate: {closest_assistant['name']}", flush=True)
        
        # Update Task in DB with assigned assistant ID and new state
        task_result = await db.execute(select(Task).where(Task.id == task_id))
        task = task_result.scalars().first()
        
        if task:
            task.assistant_id = closest_assistant["id"]  # Set the assistant association
            task.state = TaskState.ACCEPTED
            await db.commit()
            print(f"[✓] Task {task_id} successfully assigned to {closest_assistant['name']} and marked as ACCEPTED!", flush=True)
        else:
            print(f"[-] Matcher Error: Could not locate task record for {task_id} to update state.", flush=True)