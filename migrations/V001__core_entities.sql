-- V001: Core customer, booking, case and obligation model
-- PostgreSQL 15+ recommended. UUIDs use gen_random_uuid().
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE customer (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    external_customer_id VARCHAR(128) UNIQUE,
    email VARCHAR(320),
    phone VARCHAR(32),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE employee (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    external_employee_id VARCHAR(128) NOT NULL UNIQUE,
    display_name VARCHAR(200),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE team (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    external_team_id VARCHAR(128) UNIQUE,
    team_name VARCHAR(160) NOT NULL UNIQUE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE employee_team (
    employee_id UUID NOT NULL REFERENCES employee(id),
    team_id UUID NOT NULL REFERENCES team(id),
    is_primary BOOLEAN NOT NULL DEFAULT FALSE,
    joined_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    ended_at TIMESTAMPTZ,
    PRIMARY KEY (employee_id, team_id),
    CHECK (ended_at IS NULL OR ended_at >= joined_at)
);

CREATE TABLE booking (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id UUID NOT NULL REFERENCES customer(id),
    external_booking_id VARCHAR(128) NOT NULL UNIQUE,
    booking_snapshot JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (id, customer_id)
);

CREATE TABLE passenger (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    booking_id UUID NOT NULL REFERENCES booking(id),
    passenger_reference VARCHAR(128) NOT NULL,
    display_name VARCHAR(200),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (booking_id, passenger_reference),
    UNIQUE (id, booking_id)
);

CREATE TABLE refund_case (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    booking_id UUID NOT NULL,
    customer_id UUID NOT NULL,
    incident_reference VARCHAR(160) NOT NULL,
    case_status VARCHAR(40) NOT NULL DEFAULT 'OPEN',
    accountable_owner_id UUID NOT NULL REFERENCES employee(id),
    version INTEGER NOT NULL DEFAULT 1 CHECK (version > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT fk_case_booking_customer
        FOREIGN KEY (booking_id, customer_id) REFERENCES booking(id, customer_id),
    UNIQUE (booking_id, incident_reference),
    UNIQUE (id, booking_id),
    UNIQUE (id, customer_id)
);

CREATE TABLE case_assignment (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    refund_case_id UUID NOT NULL REFERENCES refund_case(id),
    employee_id UUID REFERENCES employee(id),
    team_id UUID REFERENCES team(id),
    assigned_by_employee_id UUID REFERENCES employee(id),
    assignment_reason TEXT,
    assigned_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    ended_at TIMESTAMPTZ,
    CHECK (employee_id IS NOT NULL OR team_id IS NOT NULL),
    CHECK (ended_at IS NULL OR ended_at >= assigned_at)
);
-- One active accountable assignment per case; historical assignments are retained.
CREATE UNIQUE INDEX uq_active_case_assignment
    ON case_assignment(refund_case_id) WHERE ended_at IS NULL;

CREATE TABLE case_status_history (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    refund_case_id UUID NOT NULL REFERENCES refund_case(id),
    previous_status VARCHAR(40),
    new_status VARCHAR(40) NOT NULL,
    changed_by_type VARCHAR(20) NOT NULL CHECK (changed_by_type IN ('CUSTOMER','EMPLOYEE','SYSTEM')),
    changed_by_id UUID,
    reason TEXT,
    changed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE refund_obligation (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    refund_case_id UUID NOT NULL,
    booking_id UUID NOT NULL,
    passenger_id UUID,
    obligation_reference VARCHAR(160) NOT NULL,
    obligation_scope VARCHAR(20) NOT NULL CHECK (obligation_scope IN ('PASSENGER','BOOKING')),
    lifecycle_status VARCHAR(48) NOT NULL DEFAULT 'CANCELLATION_RECEIVED',
    eligibility_status VARCHAR(32) NOT NULL DEFAULT 'PENDING',
    fund_holder VARCHAR(24) NOT NULL DEFAULT 'UNKNOWN'
        CHECK (fund_holder IN ('AIRLINE','MMT','PAYMENT_PARTNER','BANK','UNKNOWN')),
    version INTEGER NOT NULL DEFAULT 1 CHECK (version > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT fk_obligation_case_booking
        FOREIGN KEY (refund_case_id, booking_id) REFERENCES refund_case(id, booking_id),
    CONSTRAINT fk_obligation_passenger_booking
        FOREIGN KEY (passenger_id, booking_id) REFERENCES passenger(id, booking_id),
    CONSTRAINT ck_obligation_scope_passenger
        CHECK ((obligation_scope = 'PASSENGER' AND passenger_id IS NOT NULL)
            OR (obligation_scope = 'BOOKING' AND passenger_id IS NULL)),
    UNIQUE (refund_case_id, obligation_reference),
    UNIQUE (id, refund_case_id)
);

CREATE INDEX ix_case_booking_status ON refund_case(booking_id, case_status);
CREATE INDEX ix_obligation_case ON refund_obligation(refund_case_id);
CREATE INDEX ix_obligation_status ON refund_obligation(lifecycle_status);
