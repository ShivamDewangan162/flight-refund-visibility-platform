-- V003: Working-day calendars, deadlines, exceptions, tasks, partner follow-ups and outbox
CREATE TABLE holiday_calendar (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    calendar_name VARCHAR(160) NOT NULL,
    jurisdiction_code VARCHAR(32) NOT NULL,
    timezone_name VARCHAR(80) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    UNIQUE (calendar_name, jurisdiction_code)
);

CREATE TABLE holiday (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    holiday_calendar_id UUID NOT NULL REFERENCES holiday_calendar(id),
    holiday_date DATE NOT NULL,
    holiday_name VARCHAR(160) NOT NULL,
    UNIQUE (holiday_calendar_id, holiday_date)
);

CREATE TABLE refund_policy (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    policy_name VARCHAR(160) NOT NULL,
    version INTEGER NOT NULL CHECK (version > 0),
    jurisdiction_code VARCHAR(32) NOT NULL,
    airline_code VARCHAR(32),
    holiday_calendar_id UUID REFERENCES holiday_calendar(id),
    effective_from DATE NOT NULL,
    effective_to DATE,
    policy_configuration JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (policy_name, version),
    CHECK (effective_to IS NULL OR effective_to >= effective_from)
);

ALTER TABLE refund_eligibility_assessment
    ADD CONSTRAINT fk_eligibility_refund_policy
    FOREIGN KEY (refund_policy_id) REFERENCES refund_policy(id);

CREATE TABLE refund_deadline (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    refund_obligation_id UUID NOT NULL REFERENCES refund_obligation(id),
    refund_policy_id UUID NOT NULL REFERENCES refund_policy(id),
    revision_number INTEGER NOT NULL CHECK (revision_number > 0),
    supersedes_deadline_id UUID,
    deadline_at TIMESTAMPTZ NOT NULL,
    revision_reason TEXT NOT NULL,
    deadline_status VARCHAR(24) NOT NULL DEFAULT 'ACTIVE',
    is_current BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (refund_obligation_id, revision_number),
    UNIQUE (id, refund_obligation_id),
    FOREIGN KEY (supersedes_deadline_id, refund_obligation_id)
        REFERENCES refund_deadline(id, refund_obligation_id)
);
CREATE UNIQUE INDEX uq_current_refund_deadline
    ON refund_deadline(refund_obligation_id) WHERE is_current = TRUE;

CREATE TABLE refund_exception (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    refund_obligation_id UUID NOT NULL REFERENCES refund_obligation(id),
    exception_type VARCHAR(64) NOT NULL,
    severity VARCHAR(16) NOT NULL CHECK (severity IN ('LOW','MEDIUM','HIGH','CRITICAL')),
    status VARCHAR(24) NOT NULL DEFAULT 'OPEN',
    assigned_employee_id UUID REFERENCES employee(id),
    assigned_team_id UUID REFERENCES team(id),
    description TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    resolved_at TIMESTAMPTZ,
    CHECK (resolved_at IS NULL OR resolved_at >= created_at)
);

CREATE TABLE workflow_task (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    refund_case_id UUID NOT NULL REFERENCES refund_case(id),
    refund_obligation_id UUID,
    task_type VARCHAR(64) NOT NULL,
    status VARCHAR(24) NOT NULL DEFAULT 'OPEN',
    assigned_employee_id UUID REFERENCES employee(id),
    assigned_team_id UUID REFERENCES team(id),
    due_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at TIMESTAMPTZ,
    CONSTRAINT fk_task_obligation_case
        FOREIGN KEY (refund_obligation_id, refund_case_id)
        REFERENCES refund_obligation(id, refund_case_id),
    UNIQUE (id, refund_case_id)
);

CREATE TABLE partner_followup (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    refund_case_id UUID NOT NULL REFERENCES refund_case(id),
    refund_obligation_id UUID,
    workflow_task_id UUID,
    external_integration_id UUID REFERENCES external_integration(id),
    contact_direction VARCHAR(12) NOT NULL CHECK (contact_direction IN ('OUTBOUND','INBOUND')),
    contact_method VARCHAR(16) NOT NULL CHECK (contact_method IN ('API','EMAIL','PHONE','PORTAL','OTHER')),
    contact_timestamp TIMESTAMPTZ NOT NULL DEFAULT now(),
    response_reference VARCHAR(256),
    response_summary TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (refund_obligation_id, refund_case_id)
        REFERENCES refund_obligation(id, refund_case_id),
    FOREIGN KEY (workflow_task_id, refund_case_id)
        REFERENCES workflow_task(id, refund_case_id)
);

CREATE TABLE sla_policy (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    policy_name VARCHAR(160) NOT NULL,
    version INTEGER NOT NULL CHECK (version > 0),
    scope VARCHAR(16) NOT NULL CHECK (scope IN ('CASE','OBLIGATION')),
    duration_minutes INTEGER NOT NULL CHECK (duration_minutes > 0),
    calendar_type VARCHAR(16) NOT NULL CHECK (calendar_type IN ('WORKING','CALENDAR')),
    holiday_calendar_id UUID REFERENCES holiday_calendar(id),
    effective_from DATE NOT NULL,
    effective_to DATE,
    UNIQUE (policy_name, version),
    CHECK (effective_to IS NULL OR effective_to >= effective_from)
);

CREATE TABLE case_sla (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    refund_case_id UUID NOT NULL REFERENCES refund_case(id),
    refund_obligation_id UUID,
    sla_policy_id UUID NOT NULL REFERENCES sla_policy(id),
    started_at TIMESTAMPTZ NOT NULL,
    due_at TIMESTAMPTZ NOT NULL,
    completed_at TIMESTAMPTZ,
    sla_status VARCHAR(16) NOT NULL DEFAULT 'ACTIVE'
        CHECK (sla_status IN ('ACTIVE','MET','BREACHED','PAUSED')),
    FOREIGN KEY (refund_obligation_id, refund_case_id)
        REFERENCES refund_obligation(id, refund_case_id),
    CHECK (due_at >= started_at)
);

-- Generic transactional outbox. entity_type/entity_id are intentionally polymorphic.
CREATE TABLE outbox_event (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    entity_type VARCHAR(80) NOT NULL,
    entity_id UUID NOT NULL,
    event_type VARCHAR(100) NOT NULL,
    payload JSONB NOT NULL,
    status VARCHAR(16) NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING','PUBLISHED','FAILED')),
    attempt_count INTEGER NOT NULL DEFAULT 0 CHECK (attempt_count >= 0),
    correlation_id UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    published_at TIMESTAMPTZ,
    last_error TEXT
);
CREATE INDEX ix_outbox_pending ON outbox_event(created_at) WHERE status = 'PENDING';

CREATE INDEX ix_deadline_due_current ON refund_deadline(deadline_at)
    WHERE is_current = TRUE AND deadline_status = 'ACTIVE';
CREATE INDEX ix_exception_open ON refund_exception(severity, created_at) WHERE status = 'OPEN';
CREATE INDEX ix_task_team_status_due ON workflow_task(assigned_team_id, status, due_at);
CREATE INDEX ix_partner_followup_case_time ON partner_followup(refund_case_id, contact_timestamp DESC);
