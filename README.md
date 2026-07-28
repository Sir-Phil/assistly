Here is a comprehensive, production-ready `README.md` that perfectly documents the current architectural stage of Assistly, its event-driven lifecycle, and clear step-by-step instructions to boot, seed, and run the end-to-end flow.

---

# Assistly Africa - Backend Engine

Assistly is an event-driven, microservices-based marketplace platform designed to match on-demand physical tasks with localized assistants across Nigeria.

This repository houses the core backend, implementing a highly decoupled architecture leveraging **FastAPI**, **Redis** as a message broker, **PostgreSQL with PostGIS** for spatial routing, and **Gemini/OpenRouter LLM integration** for automated task extraction and intent processing.

---

## Architecture & Current Lifecycle Stage

The system operates as an asynchronous state machine. Decoupling the web-facing API from intensive background processing (AI analysis and spatial calculations) ensures high throughput and absolute reliability.

### The Task State Machine

| Stage | Trigger | Current State | Target State | Service Responsible | Status |
| --- | --- | --- | --- | --- | --- |
| **1. Ingestion** | Client submits raw text task description | `DRAFT` | `WAITING_PAYMENT` | `task_service` (FastAPI) | **Complete** |
| **2. Analysis** | `task.created` event fired | `WAITING_PAYMENT` | `WAITING_PAYMENT` | `event_consumer` (Gemini Parser) | **Complete** |
| **3. Escrow Hold** | Paystack Webhook captures client deposit | `WAITING_PAYMENT` | `MATCHING` | `task_service` (Paystack Route) | **Complete** |
| **4. Dispatch** | `payment.captured_success` event fired | `MATCHING` | `ASSIGNED` | `event_consumer` (PostGIS Matcher) | **Complete** |

---

## System Topology

```
                   [ Client / Swagger UI ]
                             │ (HTTP)
                             ▼
 ┌────────────────────────────────────────────────────────┐
 │                      TASK SERVICE                      │
 │   - FastAPI Web Layer (Port 8001)                      │
 │   - Handles Task Ingestion                             │
 │   - Processes Paystack Webhooks                        │
 └──────────┬──────────────────────────────┬──────────────┘
            │ (Read/Write)                 │ (Publish Event)
            ▼                              ▼
 ┌────────────────────┐          ┌────────────────────┐
 │  POSTGRES/POSTGIS  │          │   REDIS EVENT BUS  │
 │  - Relational DDL  │          │   - Pub/Sub Broker │
 │  - Spatial Geo     │          │                    │
 └──────────▲─────────┘          └─────────┬──────────┘
            │                              │ (Listen Event)
            │ (Query Match)                ▼
 ┌──────────┴─────────────────────────────────────────────┐
 │                     EVENT CONSUMER                     │
 │   - Background Python Worker Daemon                    │
 │   - AI Processing Pipeline (Gemini/OpenRouter API)     │
 │   - Spatial PostGIS Matching Engine                    │
 └────────────────────────────────────────────────────────┘

```

---

## Infrastructure Stack

* **Runtime:** Python 3.12 (CPython binaries optimized for Linux `aarch64` inside Docker)
* **Package Manager:** `uv` for ultra-fast dependency resolution and isolated virtual environments
* **Web Layer:** FastAPI + Uvicorn
* **Database:** PostgreSQL 15 with the **PostGIS** spatial extension
* **Broker:** Redis 7 (Alpine-based container)

---

## Local Development & Setup

This environment is containerized and optimized to avoid conflict between macOS local filesystems and Linux Docker environments by using anonymous virtual environment volume bounds.

### Prerequisites

* Docker & Docker Compose installed
* An API Key for Gemini or OpenRouter (configured in your `.env` file)

### Step 1: Environment Variables Setup

Create a `.env` file in the project root:

```env
OPENROUTER_API_KEY=your_openrouter_api_key_here
PAYSTACK_SECRET_KEY=your_paystack_test_secret_here
ENV=development

```

### Step 2: Clean and Spin Up Infrastructure

Execute the following commands to clear any active container caches and build the fresh platform architecture:

```bash
# Bring down existing containers and wipe associated volumes
docker compose down -v

# Remove local conflicted virtual environments to allow clean sandboxing
rm -rf .venv

# Boot up Postgres, Redis, and Python services in background mode
docker compose up -d

```

### Step 3: Seed Mock Assistants

We must seed our database with spatial coordinates to run the PostGIS distance calculations. The seeding script creates three mock assistants across Lagos (Alaba, Yaba, and Lekki).

Run the seed script inside the active task service container:

```bash
docker compose run --rm task_service uv run python -m services.task_service.seed_assistants

```

---

## End-to-End Flow Verification Guide

With the system fully online, let's execute and monitor a real-world task flow.

### 1. Stream Event Consumer Logs

In your primary terminal, keep the listener running in the foreground to monitor background events:

```bash
docker compose run --rm event_consumer

```

### 2. Step A: Create the Task (FastAPI Port `8001`)

Open a new terminal tab and issue a new task request via `curl` (or use the interactive Swagger docs at `http://localhost:8001/docs`):

```bash
curl -X 'POST' \
  'http://localhost:8001/tasks' \
  -H 'Content-Type: application/json' \
  -d '{
  "client_id": "c33b6644-8461-42cb-bc28-9c17dfda829c",
  "raw_description": "Go to Alaba International Market, purchase 3 units of heavy-duty solar inverter batteries, and inspect them for any physical defects before shipping to Lekki.",
  "pickup_location": "POINT(3.3784 6.4531)"
}'

```

* **Expected API Response:** `201 Created`, status `WAITING_PAYMENT`.
* **Expected Consumer Log Output:** You will see the consumer intercept the `task.created` event and print the structured JSON metadata extracted by Gemini.

### 3. Step B: Simulate Paystack Webhook Capture

Simulate Paystack processing the client's payment and hitting your secure webhook route.

*Copy the `id` of the task returned from Step A and substitute it in the `task_id` metadata field below:*

```bash
curl -X 'POST' \
  'http://localhost:8001/webhooks/paystack' \
  -H 'Content-Type: application/json' \
  -d '{
    "event": "charge.success",
    "data": {
      "id": 1203459,
      "domain": "test",
      "status": "success",
      "reference": "pay-709fe3ab-d980-485d",
      "amount": 1500000,
      "metadata": {
        "task_id": "cb0b3cd9-631d-41fd-aab0-d7d238106e41",
        "client_id": "c33b6644-8461-42cb-bc28-9c17dfda829c"
      }
    }
  }'

```

* **Expected API Response:** `200 OK` confirming the state transition.
* **Expected Consumer Log Output:**
```text
[⚡] Matcher detected payment success for Task cb0b3cd9-631d-41fd-aab0-d7d238106e41. Initiating geospatial lookup...
[..] Finding assistants near coordinate: POINT(3.3784 6.4531)
[✓] Found 1 local candidate(s) nearby:
   1. Chinedu Alaba-Expert (0.12 km away) - ID: a1111111-1111-1111-1111-111111111111
[-->] Auto-assigning Task cb0b3cd9-631d-41fd-aab0-d7d238106e41 to closest candidate: Chinedu Alaba-Expert
[✓] Task cb0b3cd9-631d-41fd-aab0-d7d238106e41 successfully assigned!

```



---

## Key Development Commands

* **View Active Containers:** `docker compose ps`
* **Tail Web API Logs:** `docker compose logs -f task_service`
* **Restart the Core Services:** `docker compose restart`
* **Inspect Spatial Databases directly:**
```bash
docker exec -it assistly_postgres_local psql -U postgres -d assistly_tasks

```