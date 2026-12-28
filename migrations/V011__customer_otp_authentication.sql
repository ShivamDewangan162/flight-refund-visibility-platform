
-- V011: Customer OTP Authentication and Sessions

-- Store OTP hashes, never plaintext OTPs.
ALTER TABLE customer_verification
ADD COLUMN otp_hash VARCHAR(128);

-- Ensure verification ID and customer ID are uniquely linked.
ALTER TABLE customer_verification
ADD CONSTRAINT uq_customer_verification_id_customer
UNIQUE (id, customer_id);

-- Customer authenticated sessions.
CREATE TABLE customer_session (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    customer_id UUID NOT NULL
        REFERENCES customer(id),

    verification_id UUID NOT NULL,

    session_token_hash VARCHAR(128) NOT NULL UNIQUE,

    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),

    expires_at TIMESTAMPTZ NOT NULL,

    last_used_at TIMESTAMPTZ,

    revoked_at TIMESTAMPTZ,

    CHECK (expires_at > created_at),

    CHECK (revoked_at IS NULL OR revoked_at >= created_at),

    FOREIGN KEY (verification_id, customer_id)
        REFERENCES customer_verification(id, customer_id)
);

-- Efficient lookup of customer verification records.
CREATE INDEX ix_customer_verification_customer_created
ON customer_verification(customer_id, created_at DESC);

-- Efficient lookup of active customer sessions.
CREATE INDEX ix_customer_session_active
ON customer_session(customer_id, expires_at)
WHERE revoked_at IS NULL;
