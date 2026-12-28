-- V002: Integrations, immutable source events, financial revisions and payments
CREATE TABLE external_integration (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    integration_name VARCHAR(160) NOT NULL,
    integration_type VARCHAR(32) NOT NULL CHECK (integration_type IN ('AIRLINE','PAYMENT_PARTNER','INTERNAL_SYSTEM')),
    provider_name VARCHAR(160) NOT NULL,
    configuration JSONB NOT NULL DEFAULT '{}'::jsonb,
    secret_reference VARCHAR(500),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (integration_type, provider_name)
);

CREATE TABLE refund_event (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    external_integration_id UUID REFERENCES external_integration(id),
    source_system VARCHAR(160) NOT NULL,
    source_event_id VARCHAR(256),
    event_type VARCHAR(80) NOT NULL,
    event_timestamp TIMESTAMPTZ,
    received_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    raw_payload_key VARCHAR(1000),
    structured_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX uq_external_source_event
    ON refund_event(external_integration_id, source_event_id)
    WHERE external_integration_id IS NOT NULL AND source_event_id IS NOT NULL;

CREATE TABLE refund_event_obligation (
    refund_event_id UUID NOT NULL REFERENCES refund_event(id),
    refund_obligation_id UUID NOT NULL REFERENCES refund_obligation(id),
    processing_status VARCHAR(20) NOT NULL DEFAULT 'PENDING'
        CHECK (processing_status IN ('PENDING','PROCESSING','PROCESSED','FAILED')),
    processed_at TIMESTAMPTZ,
    processing_error TEXT,
    PRIMARY KEY (refund_event_id, refund_obligation_id),
    CHECK ((processing_status = 'PROCESSED' AND processed_at IS NOT NULL)
        OR (processing_status <> 'PROCESSED' AND processed_at IS NULL))
);

CREATE TABLE obligation_status_history (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    refund_obligation_id UUID NOT NULL REFERENCES refund_obligation(id),
    previous_status VARCHAR(48),
    new_status VARCHAR(48) NOT NULL,
    triggering_event_id UUID REFERENCES refund_event(id),
    source VARCHAR(80) NOT NULL,
    reason TEXT,
    event_timestamp TIMESTAMPTZ,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE refund_eligibility_assessment (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    refund_obligation_id UUID NOT NULL REFERENCES refund_obligation(id),
    assessment_status VARCHAR(20) NOT NULL CHECK (assessment_status IN ('PENDING','ELIGIBLE','INELIGIBLE','NEEDS_REVIEW')),
    refund_policy_id UUID,
    supporting_event_id UUID REFERENCES refund_event(id),
    assessment_reason TEXT,
    assessed_by_type VARCHAR(20) NOT NULL CHECK (assessed_by_type IN ('SYSTEM','EMPLOYEE','PARTNER')),
    assessed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE fund_custody_record (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    refund_obligation_id UUID NOT NULL REFERENCES refund_obligation(id),
    fund_holder VARCHAR(24) NOT NULL CHECK (fund_holder IN ('AIRLINE','MMT','PAYMENT_PARTNER','BANK','UNKNOWN')),
    supporting_event_id UUID REFERENCES refund_event(id),
    source_system VARCHAR(160) NOT NULL,
    verified_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    is_current BOOLEAN NOT NULL DEFAULT TRUE
);
CREATE UNIQUE INDEX uq_current_fund_custody
    ON fund_custody_record(refund_obligation_id) WHERE is_current = TRUE;

CREATE TABLE refund_financial_record (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    refund_obligation_id UUID NOT NULL REFERENCES refund_obligation(id),
    revision_number INTEGER NOT NULL CHECK (revision_number > 0),
    supersedes_record_id UUID,
    supporting_event_id UUID REFERENCES refund_event(id),
    currency CHAR(3) NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),
    original_amount NUMERIC(14,2) NOT NULL CHECK (original_amount >= 0),
    deduction_amount NUMERIC(14,2) NOT NULL DEFAULT 0 CHECK (deduction_amount >= 0),
    eligible_amount NUMERIC(14,2) NOT NULL CHECK (eligible_amount >= 0),
    outstanding_amount NUMERIC(14,2) NOT NULL CHECK (outstanding_amount >= 0),
    revision_reason TEXT NOT NULL,
    is_current BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (refund_obligation_id, revision_number),
    UNIQUE (id, refund_obligation_id),
    FOREIGN KEY (supersedes_record_id, refund_obligation_id)
        REFERENCES refund_financial_record(id, refund_obligation_id),
    CHECK (deduction_amount <= original_amount),
    CHECK (eligible_amount <= original_amount)
);
CREATE UNIQUE INDEX uq_current_financial_revision
    ON refund_financial_record(refund_obligation_id) WHERE is_current = TRUE;

CREATE TABLE payment_transaction (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    external_integration_id UUID NOT NULL REFERENCES external_integration(id),
    original_transaction_id UUID REFERENCES payment_transaction(id),
    transaction_type VARCHAR(32) NOT NULL
        CHECK (transaction_type IN ('AIRLINE_INFLOW','CUSTOMER_PAYOUT','REVERSAL')),
    transaction_status VARCHAR(32) NOT NULL
        CHECK (transaction_status IN ('INITIATED','PROCESSING','PROCESSED','PARTIALLY_REVERSED','REVERSED','FAILED','UNKNOWN')),
    transaction_reference VARCHAR(256),
    amount NUMERIC(14,2) NOT NULL CHECK (amount > 0),
    currency CHAR(3) NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),
    occurred_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK ((transaction_type = 'REVERSAL' AND original_transaction_id IS NOT NULL)
        OR (transaction_type <> 'REVERSAL' AND original_transaction_id IS NULL)),
    UNIQUE (external_integration_id, transaction_reference)
);

CREATE TABLE payment_allocation (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    payment_transaction_id UUID NOT NULL REFERENCES payment_transaction(id),
    refund_obligation_id UUID NOT NULL REFERENCES refund_obligation(id),
    financial_record_id UUID NOT NULL,
    original_allocation_id UUID REFERENCES payment_allocation(id),
    allocated_amount NUMERIC(14,2) NOT NULL CHECK (allocated_amount > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (financial_record_id, refund_obligation_id)
        REFERENCES refund_financial_record(id, refund_obligation_id),
    CHECK (original_allocation_id IS NULL OR original_allocation_id <> id)
);
CREATE UNIQUE INDEX uq_payment_obligation_normal_allocation
    ON payment_allocation(payment_transaction_id, refund_obligation_id)
    WHERE original_allocation_id IS NULL;

-- Enforce cumulative transaction reversal amount under a row lock.
CREATE OR REPLACE FUNCTION enforce_reversal_limit() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    original_amount NUMERIC(14,2);
    already_reversed NUMERIC(14,2);
    original_currency CHAR(3);
    original_type VARCHAR(32);
BEGIN
    IF NEW.transaction_type <> 'REVERSAL' THEN
        RETURN NEW;
    END IF;
    IF TG_OP = 'UPDATE' AND NEW.original_transaction_id IS DISTINCT FROM OLD.original_transaction_id THEN
        RAISE EXCEPTION 'A reversal cannot be reassigned to a different original transaction';
    END IF;
    SELECT amount, currency, transaction_type INTO original_amount, original_currency, original_type
      FROM payment_transaction WHERE id = NEW.original_transaction_id FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'Original transaction % not found', NEW.original_transaction_id; END IF;
    IF original_type = 'REVERSAL' THEN RAISE EXCEPTION 'A reversal cannot reverse another reversal'; END IF;
    IF NEW.currency <> original_currency THEN RAISE EXCEPTION 'Reversal currency must match original transaction'; END IF;
    SELECT COALESCE(SUM(amount),0) INTO already_reversed
      FROM payment_transaction
     WHERE original_transaction_id = NEW.original_transaction_id
       AND transaction_type = 'REVERSAL'
       AND id IS DISTINCT FROM NEW.id
       AND transaction_status <> 'FAILED';
    IF already_reversed + NEW.amount > original_amount THEN
        RAISE EXCEPTION 'Cumulative reversals (%) exceed original amount (%)', already_reversed + NEW.amount, original_amount;
    END IF;
    RETURN NEW;
END; $$;
CREATE TRIGGER trg_enforce_reversal_limit
BEFORE INSERT OR UPDATE OF amount, currency, original_transaction_id, transaction_status
ON payment_transaction FOR EACH ROW EXECUTE FUNCTION enforce_reversal_limit();

-- Enforce allocation totals and reversal-to-original-allocation limits under row locks.
CREATE OR REPLACE FUNCTION enforce_payment_allocation_limits() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    txn_amount NUMERIC(14,2);
    txn_currency CHAR(3);
    txn_type VARCHAR(32);
    txn_original_id UUID;
    financial_currency CHAR(3);
    original_financial_record UUID;
    allocated_so_far NUMERIC(14,2);
    original_alloc_amount NUMERIC(14,2);
    reversed_so_far NUMERIC(14,2);
    original_alloc_txn UUID;
BEGIN
    SELECT amount, currency, transaction_type, original_transaction_id
      INTO txn_amount, txn_currency, txn_type, txn_original_id
      FROM payment_transaction WHERE id = NEW.payment_transaction_id FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'Payment transaction not found'; END IF;

    SELECT currency INTO financial_currency
      FROM refund_financial_record
     WHERE id = NEW.financial_record_id
       AND refund_obligation_id = NEW.refund_obligation_id;
    IF NOT FOUND THEN RAISE EXCEPTION 'Financial revision does not belong to the refund obligation'; END IF;
    IF financial_currency <> txn_currency THEN
        RAISE EXCEPTION 'Payment transaction currency must match linked financial revision currency';
    END IF;

    SELECT COALESCE(SUM(allocated_amount),0) INTO allocated_so_far
      FROM payment_allocation
     WHERE payment_transaction_id = NEW.payment_transaction_id
       AND id IS DISTINCT FROM NEW.id;
    IF allocated_so_far + NEW.allocated_amount > txn_amount THEN
        RAISE EXCEPTION 'Allocations exceed transaction amount';
    END IF;

    IF txn_type = 'REVERSAL' THEN
        IF NEW.original_allocation_id IS NULL THEN
            RAISE EXCEPTION 'Reversal allocation must reference original allocation';
        END IF;
        SELECT allocated_amount, payment_transaction_id, financial_record_id
          INTO original_alloc_amount, original_alloc_txn, original_financial_record
          FROM payment_allocation WHERE id = NEW.original_allocation_id FOR UPDATE;
        IF NOT FOUND OR original_alloc_txn <> txn_original_id THEN
            RAISE EXCEPTION 'Original allocation must belong to the reversed transaction';
        END IF;
        IF NEW.refund_obligation_id <> (SELECT refund_obligation_id FROM payment_allocation WHERE id = NEW.original_allocation_id) THEN
            RAISE EXCEPTION 'Reversal allocation must reference the same refund obligation';
        END IF;
        IF NEW.financial_record_id <> original_financial_record THEN
            RAISE EXCEPTION 'Reversal allocation must retain the original financial revision reference';
        END IF;
        SELECT COALESCE(SUM(pa.allocated_amount),0) INTO reversed_so_far
          FROM payment_allocation pa
          JOIN payment_transaction pt ON pt.id = pa.payment_transaction_id
         WHERE pa.original_allocation_id = NEW.original_allocation_id
           AND pa.id IS DISTINCT FROM NEW.id
           AND pt.transaction_status <> 'FAILED';
        IF reversed_so_far + NEW.allocated_amount > original_alloc_amount THEN
            RAISE EXCEPTION 'Cumulative allocation reversals exceed original allocation';
        END IF;
    ELSIF NEW.original_allocation_id IS NOT NULL THEN
        RAISE EXCEPTION 'Only reversal allocations may reference original_allocation_id';
    END IF;
    RETURN NEW;
END; $$;
CREATE TRIGGER trg_enforce_payment_allocation_limits
BEFORE INSERT OR UPDATE OF payment_transaction_id, refund_obligation_id, original_allocation_id, allocated_amount
ON payment_allocation FOR EACH ROW EXECUTE FUNCTION enforce_payment_allocation_limits();

CREATE INDEX ix_event_obligation_pending ON refund_event_obligation(processing_status) WHERE processing_status <> 'PROCESSED';
CREATE INDEX ix_status_history_obligation_time ON obligation_status_history(refund_obligation_id, recorded_at DESC);
CREATE INDEX ix_eligibility_history_obligation_time ON refund_eligibility_assessment(refund_obligation_id, assessed_at DESC);
CREATE INDEX ix_fund_custody_history_obligation_time ON fund_custody_record(refund_obligation_id, verified_at DESC);
CREATE INDEX ix_payment_allocation_obligation ON payment_allocation(refund_obligation_id);


-- Recalculate the original transaction's reversal status from completed reversals.
-- The reversal-limit trigger reserves in-flight non-failed reversals; this trigger
-- changes the original's display status only for completed reversal movements.
CREATE OR REPLACE FUNCTION refresh_original_transaction_reversal_status() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    target_original_id UUID;
    original_amount NUMERIC(14,2);
    completed_reversals NUMERIC(14,2);
BEGIN
    target_original_id := NEW.original_transaction_id;
    IF target_original_id IS NULL THEN RETURN NEW; END IF;

    SELECT amount INTO original_amount
      FROM payment_transaction WHERE id = target_original_id FOR UPDATE;
    IF NOT FOUND THEN RETURN NEW; END IF;

    SELECT COALESCE(SUM(amount),0) INTO completed_reversals
      FROM payment_transaction
     WHERE original_transaction_id = target_original_id
       AND transaction_type = 'REVERSAL'
       AND transaction_status IN ('PROCESSED','PARTIALLY_REVERSED','REVERSED');

    IF completed_reversals = 0 THEN
        UPDATE payment_transaction
           SET transaction_status = 'PROCESSED'
         WHERE id = target_original_id
           AND transaction_status IN ('PARTIALLY_REVERSED','REVERSED');
    ELSIF completed_reversals >= original_amount THEN
        UPDATE payment_transaction SET transaction_status = 'REVERSED'
         WHERE id = target_original_id;
    ELSE
        UPDATE payment_transaction SET transaction_status = 'PARTIALLY_REVERSED'
         WHERE id = target_original_id;
    END IF;
    RETURN NEW;
END; $$;
CREATE TRIGGER trg_refresh_original_reversal_status
AFTER INSERT OR UPDATE OF amount, original_transaction_id, transaction_status
ON payment_transaction FOR EACH ROW
WHEN (NEW.transaction_type = 'REVERSAL')
EXECUTE FUNCTION refresh_original_transaction_reversal_status();
