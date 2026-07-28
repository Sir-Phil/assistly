import json
import asyncio
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text
from .database import session_maker  # Your async sessionmaker
from .models import Task, Assistant, TaskState

async def find_local_assistants(task_id: str, db: AsyncSession):
    """
    Uses PostGIS spatial queries to find the closest, available assistants
    within a 10km (10000 meters) radius of the task's pickup location.
    """
    # 1. Fetch the target task
    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalars().first()
    
    if not task or not task.pickup_location:
        print(f"[-] Matcher Error: Task {task_id} has no pickup location defined.")
        return []

    print(f"[..] Finding assistants near coordinate: {task.pickup_location}")

    # 2. Query assistants within 10km radius using PostGIS ST_DWithin
    # We use a raw SQL spatial boundary check to seamlessly interface with GeoAlchemy2/PostGIS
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
    matched_candidates = results.all()

    return matched_candidates


async def handle_payment_success_event(event_data: dict):
    """
    Triggered when a payment event is processed.
    """
    task_id = event_data.get("task_id")
    print(f"[\u26a1] Matcher detected payment success for Task {task_id}. Initiating geospatial lookup...")

    async with session_maker() as db:
        candidates = await find_local_assistants(task_id, db)
        
        if not candidates:
            print(f"[-] No qualified assistants found within 10km for Task {task_id}.")
            # Here you would typically expand the radius or notify dispatch support
            return

        print(f"[\u2713] Found {len(candidates)} local candidate(s) nearby:")
        for idx, assistant in enumerate(candidates, 1):
            # assistant format: (id, name, distance_in_meters)
            print(f"   {idx}. {assistant.name} ({round(assistant.distance / 1000, 2)} km away) - ID: {assistant.id}")
            
        # Assign the closest one (First element in the sorted results)
        closest_assistant = candidates[0]
        print(f"[-->] Auto-assigning Task {task_id} to closest candidate: {closest_assistant.name}")
        
        # Update Task State in DB
        task_result = await db.execute(select(Task).where(Task.id == task_id))
        task = task_result.scalars().first()
        task.state = TaskState.ACCEPTED # Or TaskState.ASSIGNED if you have that state defined
        await db.commit()
        print(f"[\u2713] Task {task_id} successfully accepted!")