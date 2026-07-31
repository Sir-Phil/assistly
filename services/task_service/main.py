from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, HTTPException, status, Request, Header
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel
from uuid import UUID
from typing import Optional, Dict, Any, List
import hmac
import hashlib
import json
import os

# Ensure you are importing the explicit async engine instance you created
from .database import engine, get_db, Base 
from .models import Task, TaskState
from .event_bus import publish_event

# Configuration for Webhook Verification
PAYSTACK_SECRET_KEY = os.getenv("PAYSTACK_SECRET_KEY", "your_paystack_secret_key_here")
ENV = os.getenv("ENV", "development")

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

# --- Schemas ---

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

# Pydantic schemas for documenting and validating Paystack payload structure
class PaystackMetadata(BaseModel):
    task_id: UUID
    client_id: UUID

class PaystackData(BaseModel):
    id: int
    domain: str
    status: str
    reference: str
    amount: int  # Amount in kobo (NGN * 100)
    metadata: PaystackMetadata

class PaystackWebhookPayload(BaseModel):
    event: str
    data: PaystackData

# Pydantic schema for task completion proof
class TaskCompleteRequest(BaseModel):
    assistant_id: UUID
    completion_notes: Optional[str] = None
    proof_image_url: Optional[str] = None


# --- Core Task Endpoints ---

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


@app.get("/tasks", response_model=List[TaskResponse])
async def get_all_tasks(
    limit: int = 10, 
    offset: int = 0, 
    db: AsyncSession = Depends(get_db)
):
    """
    Retrieves a list of all created tasks, supporting pagination 
    via limit and offset query parameters.
    """
    result = await db.execute(
        select(Task)
        .order_by(Task.id)  # Keeps sorting consistent
        .limit(limit)
        .offset(offset)
    )
    tasks = result.scalars().all()
    return tasks


@app.post("/tasks/{task_id}/complete", status_code=status.HTTP_200_OK)
async def complete_task(
    task_id: UUID, 
    payload: TaskCompleteRequest, 
    db: AsyncSession = Depends(get_db)
):
    """
    Submits proof of completion, transitions task state to COMPLETED, 
    and triggers the automatic escrow payout sequence to the assistant.
    """
    # 1. Fetch Task
    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalars().first()
    
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail="Task assignment target not found"
        )
        
    # 2. Guard Check: Task must be in ACCEPTED or IN_TRANSIT state
    if task.state not in [TaskState.ACCEPTED, TaskState.IN_TRANSIT]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, 
            detail=f"Cannot complete task currently in '{task.state}' state."
        )
        
    # 3. Transition State
    task.state = TaskState.COMPLETED
    await db.commit()
    
    # 4. Broadcast task.completed event to trigger Escrow Payout
    publish_event(
        event_name="task.completed",
        payload={
            "task_id": str(task.id),
            "client_id": str(task.client_id),
            "assistant_id": str(payload.assistant_id),
            "completion_notes": payload.completion_notes,
            "proof_image_url": payload.proof_image_url
        }
    )
    
    return {
        "status": "success", 
        "message": f"Task {task.id} marked as COMPLETED. Escrow release sequence initiated."
    }


# --- Paystack Webhook Integration ---

@app.post("/webhooks/paystack", status_code=status.HTTP_200_OK)
async def paystack_webhook(
    request: Request,
    payload: PaystackWebhookPayload, # Provides automatic validation and Swagger modeling
    x_paystack_signature: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Receives events asynchronously from Paystack. Confirms transaction success,
    upgrades the task state to MATCHING, and broadcasts payment.captured_success.
    """
    # 1. Read raw body to calculate local HMAC digest
    payload_bytes = await request.body()
    
    # 2. Security validation (Enforced strictly outside development envs)
    if ENV != "development":
        if not x_paystack_signature:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED, 
                detail="Signature verification failed: Missing header"
            )
            
        computed_signature = hmac.new(
            PAYSTACK_SECRET_KEY.encode('utf-8'),
            payload_bytes,
            hashlib.sha512
        ).hexdigest()
        
        if not hmac.compare_digest(computed_signature, x_paystack_signature):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED, 
                detail="Signature verification failed: Hash mismatch"
            )
    else:
        # Graceful warning log in development
        print("[DEV NOTICE] Skipping Paystack HMAC signature check for local Docker evaluation.")

    # 3. Process the capture event
    if payload.event == "charge.success":
        task_id = payload.data.metadata.task_id
        
        # Pull the task from PostgreSQL using your Async Session structure
        result = await db.execute(select(Task).where(Task.id == task_id))
        task = result.scalars().first()
        
        if not task:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task mapping reference not found")
            
        # 4. Handle State Change Transition
        if task.state == TaskState.WAITING_PAYMENT:
            task.state = TaskState.MATCHING
            await db.commit()
            
            # 5. Broadcast success onto redis message broker
            publish_event(
                event_name="payment.captured_success",
                payload={
                    "task_id": str(task.id),
                    "client_id": str(task.client_id),
                    "amount_naira": payload.data.amount / 100.0, # Convert kobo to standard currency unit
                    "reference": payload.data.reference
                }
            )
            return {"status": "success", "message": f"Task {task.id} transitioned to MATCHING."}
            
        return {"status": "ignored", "message": f"Task {task_id} is already in state: {task.state}"}
        
    return {"status": "ignored", "message": f"Unsupported notification event: {payload.event}"}