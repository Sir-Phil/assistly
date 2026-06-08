-- Enable necessary spatial and semantic embedding extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pgvector;

-- ============================================================================
-- 1. ENUMERATIONS & CUSTOM DOMAINS
-- ============================================================================
CREATE TYPE verification_tier AS ENUM ('BRONZE', 'SILVER', 'GOLD', 'PLATINUM');
CREATE TYPE task_state AS ENUM ('DRAFT', 'WAITING_PAYMENT', 'MATCHING', 'ACCEPTED', 'IN_TRANSIT', 'COMPLETED', 'DISPUTED');
CREATE TYPE payment_gateway AS ENUM ('PAYSTACK', 'FLUTTERWAVE');
CREATE TYPE transaction_status AS ENUM ('PENDING', 'SUCCESSFUL', 'FAILED', 'REVERSED');
CREATE TYPE escrow_status AS ENUM ('HELD', 'RELEASED', 'REFUNDED', 'ARBITRATION');

-- ============================================================================
-- 2. USER SERVICE ENTITIES
-- ============================================================================
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    first_name VARCHAR(50) NOT NULL,
    last_name VARCHAR(50) NOT NULL,
    email VARCHAR(255) UNIQUE NOT NULL,
    phone_number VARCHAR(20) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    verification_level verification_tier DEFAULT 'BRONZE' NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL
);

CREATE TABLE assistants (
    id UUID PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    is_available BOOLEAN DEFAULT TRUE NOT NULL,
    current_location GEOMETRY(Point, 4326), -- PostGIS Spatial Coordinate Point
    skills_embedding VECTOR(1536),           -- OpenAI / Gemini Semantic Vector Embedding Space
    operational_radius_meters INT DEFAULT 5000 NOT NULL,
    average_rating NUMERIC(3, 2) DEFAULT 5.00 NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL
);

-- ============================================================================
-- 3. TASK & BOOKING SERVICE ENTITIES
-- ============================================================================
CREATE TABLE tasks (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    client_id UUID NOT NULL REFERENCES users(id),
    state task_state DEFAULT 'DRAFT' NOT NULL,
    raw_description TEXT NOT NULL,
    parsed_category VARCHAR(50),
    risk_scoring VARCHAR(10) DEFAULT 'LOW',
    metadata_tags VARCHAR(50)[], -- Array of extracted capabilities required
    pickup_geometry GEOMETRY(Point, 4326),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL
);

CREATE TABLE bookings (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    task_id UUID NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    assistant_id UUID NOT NULL REFERENCES assistants(id),
    assigned_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL,
    completed_at TIMESTAMP WITH TIME ZONE,
    is_active BOOLEAN DEFAULT TRUE NOT NULL
);

-- ============================================================================
-- 4. PAYMENT & ESCROW SERVICE ENTITIES
-- ============================================================================
CREATE TABLE wallets (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) UNIQUE,
    available_balance NUMERIC(12, 2) DEFAULT 0.00 NOT NULL,
    ledger_balance NUMERIC(12, 2) DEFAULT 0.00 NOT NULL,
    currency VARCHAR(3) DEFAULT 'NGN' NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL
);

CREATE TABLE transactions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    wallet_id UUID NOT NULL REFERENCES wallets(id),
    amount NUMERIC(12, 2) NOT NULL,
    gateway payment_gateway NOT NULL,
    gateway_reference VARCHAR(100) UNIQUE NOT NULL,
    status transaction_status DEFAULT 'PENDING' NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL
);

CREATE TABLE escrows (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    task_id UUID NOT NULL REFERENCES tasks(id) UNIQUE,
    client_id UUID NOT NULL REFERENCES users(id),
    assistant_id UUID REFERENCES assistants(id),
    amount_locked NUMERIC(12, 2) NOT NULL,
    status escrow_status DEFAULT 'HELD' NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL
);

-- ============================================================================
-- 5. HIGH-PERFORMANCE OPERATIONAL INDEXES
-- ============================================================================
CREATE INDEX idx_assistants_spatial ON assistants USING GIST(current_location);
CREATE INDEX idx_tasks_spatial ON tasks USING GIST(pickup_geometry);
CREATE INDEX idx_assistants_embedding ON assistants USING hnsw (skills_embedding vector_cosine_ops);
CREATE INDEX idx_tasks_state ON tasks(state);
CREATE INDEX idx_escrows_task ON escrows(task_id);