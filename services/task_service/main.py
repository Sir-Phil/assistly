from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel
from uuid import UUID
from typing import Optional

# Ensure you are importing the explicit async engine instance you created
from .database import engine, get_db, Base 
from .models import Task, TaskState
from .event_bus import publish_event

@asynccontextmanager
async def lifespan(app: FastAPI):
    # CRITICAL: Use engine.begin() correctly through the async engine context
    async with engine.begin() as conn:
        # This automatically sets up your tables if they don't exist yet
        await conn.run_sync(Base.metadata.create_all)
    yield
    # Clean up engine pools on shutdown if needed
    await engine.dispose()

# Pass the lifespan handler into your FastAPI app initialization
app = FastAPI(
    title="Assistly Africa - Task Service API", 
    version="2.0",
    lifespan=lifespan
)

class TaskCreateRequest(BaseModel):
    client_id: UUID
    raw_description: str
    pickup_location: Optional[str] = None

class TaskResponse(BaseModel):
    id: UUID
    client_id: UUID
    state: TaskState
    raw_description: str
    pickup_location: Optional[str]

    class Config:
        from_attributes = True

@app.post("/tasks", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
async def create_task(payload: TaskCreateRequest, db: AsyncSession = Depends(get_db)):
    """
    Creates a new errand entry in a DRAFT state, then instantly triggers
    the cross-service payment intent generation sequence.
    """
    new_task = Task(
        client_id=payload.client_id,
        raw_description=payload.raw_description,
        pickup_location=payload.pickup_location,
        state=TaskState.DRAFT
    )
    
    db.add(new_task)
    await db.flush() # Secure the UUID without fully committing the outer transaction block
    
    # Fire our first decoupled event to let Payment Service know it needs to generate an invoice
    publish_event(
        event_name="task.created",
        payload={
            "task_id": str(new_task.id),
            "client_id": str(new_task.client_id),
            "raw_description": new_task.raw_description
        }
    )
    
    # Mutate state cleanly to await customer checkout processing
    new_task.state = TaskState.WAITING_PAYMENT
    await db.commit()
    
    return new_task

@app.get("/tasks/{task_id}", response_model=TaskResponse)
async def get_task_details(task_id: UUID, db: AsyncSession = Depends(get_db)):
    task = await db.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task assignment target not found")
    return task