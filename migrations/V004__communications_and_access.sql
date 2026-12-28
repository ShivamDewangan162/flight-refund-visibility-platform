-- V004: Conversations, notifications, handoffs, verification and exceptional case access
CREATE TABLE conversation (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id UUID NOT NULL REFERENCES customer(id),
    refund_case_id UUID,
    channel VARCHAR(24) NOT NULL CHECK (channel IN ('MMT_APP','EMAIL','PHONE','OTHER')),
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    ended_at TIMESTAMPTZ,
    FOREIGN KEY (refund_case_id, customer_id) REFERENCES refund_case(id, customer_id),
    UNIQUE (id, customer_id),
    CHECK (ended_at IS NULL OR ended_at >= started_at)
);

CREATE TABLE conversation_message (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id UUID NOT NULL REFERENCES conversation(id),
    sender_type VARCHAR(20) NOT NULL CHECK (sender_type IN ('CUSTOMER','EMPLOYEE','AI','SYSTEM')),
    message_content TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (id, conversation_id)
);

CREATE TABLE message_refund_obligation (
    conversation_message_id UUID NOT NULL REFERENCES conversation_message(id),
    refund_obligation_id UUID NOT NULL REFERENCES refund_obligation(id),
    attribution_method VARCHAR(24) NOT NULL CHECK (attribution_method IN ('EXPLICIT','SYSTEM_CLASSIFIED','HUMAN_CONFIRMED')),
    attribution_reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (conversation_message_id, refund_obligation_id)
);

CREATE TABLE conversation_summary (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id UUID NOT NULL REFERENCES conversation(id),
    summary_version INTEGER NOT NULL CHECK (summary_version > 0),
    summary_content TEXT NOT NULL,
    last_covered_message_id UUID NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (last_covered_message_id, conversation_id)
        REFERENCES conversation_message(id, conversation_id),
    UNIQUE (conversation_id, summary_version)
);

CREATE TABLE human_handoff (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id UUID NOT NULL REFERENCES customer(id),
    refund_case_id UUID,
    conversation_id UUID,
    refund_obligation_id UUID,
    assigned_employee_id UUID REFERENCES employee(id),
    assigned_team_id UUID REFERENCES team(id),
    handoff_reason TEXT NOT NULL,
    handoff_status VARCHAR(24) NOT NULL DEFAULT 'PENDING',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    resolved_at TIMESTAMPTZ,
    FOREIGN KEY (refund_case_id, customer_id) REFERENCES refund_case(id, customer_id),
    FOREIGN KEY (conversation_id, customer_id) REFERENCES conversation(id, customer_id),
    FOREIGN KEY (refund_obligation_id, refund_case_id)
        REFERENCES refund_obligation(id, refund_case_id),
    CHECK (resolved_at IS NULL OR resolved_at >= created_at)
);

CREATE TABLE notification (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    refund_case_id UUID NOT NULL REFERENCES refund_case(id),
    refund_obligation_id UUID,
    recipient_reference VARCHAR(256) NOT NULL,
    channel VARCHAR(16) NOT NULL CHECK (channel IN ('MMT_APP','EMAIL')),
    notification_type VARCHAR(64) NOT NULL,
    deduplication_key VARCHAR(512) NOT NULL UNIQUE,
    delivery_status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (refund_obligation_id, refund_case_id)
        REFERENCES refund_obligation(id, refund_case_id)
);

CREATE TABLE notification_delivery_attempt (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    notification_id UUID NOT NULL REFERENCES notification(id),
    attempt_number INTEGER NOT NULL CHECK (attempt_number > 0),
    attempt_status VARCHAR(20) NOT NULL,
    provider_reference VARCHAR(256),
    error_detail TEXT,
    attempted_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (notification_id, attempt_number)
);

CREATE TABLE customer_verification (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id UUID NOT NULL REFERENCES customer(id),
    verification_method VARCHAR(32) NOT NULL,
    verification_status VARCHAR(20) NOT NULL,
    provider_reference VARCHAR(256),
    attempt_count INTEGER NOT NULL DEFAULT 1 CHECK (attempt_count > 0),
    verified_at TIMESTAMPTZ,
    expires_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (expires_at IS NULL OR expires_at >= created_at)
);

-- Exceptional case-specific grants only; ordinary access comes from existing MMT roles.
CREATE TABLE case_access (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    refund_case_id UUID NOT NULL REFERENCES refund_case(id),
    employee_id UUID NOT NULL REFERENCES employee(id),
    granted_by_employee_id UUID NOT NULL REFERENCES employee(id),
    permission_scope VARCHAR(32) NOT NULL,
    grant_reason TEXT NOT NULL,
    granted_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ,
    CHECK (expires_at > granted_at),
    CHECK (revoked_at IS NULL OR revoked_at >= granted_at)
);
CREATE INDEX ix_case_access_active ON case_access(employee_id, refund_case_id)
    WHERE revoked_at IS NULL;

CREATE TABLE ai_interaction_log (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id UUID NOT NULL REFERENCES conversation(id),
    triggering_message_id UUID NOT NULL,
    refund_obligation_id UUID REFERENCES refund_obligation(id),
    model_name VARCHAR(160),
    response_status VARCHAR(24) NOT NULL,
    latency_ms INTEGER CHECK (latency_ms IS NULL OR latency_ms >= 0),
    input_tokens INTEGER CHECK (input_tokens IS NULL OR input_tokens >= 0),
    output_tokens INTEGER CHECK (output_tokens IS NULL OR output_tokens >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (triggering_message_id, conversation_id)
        REFERENCES conversation_message(id, conversation_id)
);

CREATE INDEX ix_conversation_messages ON conversation_message(conversation_id, created_at);
CREATE INDEX ix_notification_pending ON notification(created_at) WHERE delivery_status = 'PENDING';
