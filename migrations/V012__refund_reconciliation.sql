-- V012: Refund reconciliation tracking

CREATE TABLE refund_reconciliation (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    refund_obligation_id UUID NOT NULL
        REFERENCES refund_obligation(id),

    reconciliation_status VARCHAR(32) NOT NULL
        DEFAULT 'RECONCILIATION_REQUIRED',

    reason_code VARCHAR(64) NOT NULL,
    description TEXT,

    related_payment_transaction_id UUID
        REFERENCES payment_transaction(id),

    detected_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resolved_at TIMESTAMPTZ,

    resolution_note TEXT,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT chk_reconciliation_status
        CHECK (
            reconciliation_status IN (
                'RECONCILIATION_REQUIRED',
                'RECONCILED',
                'RECONCILIATION_FAILED'
            )
        ),

    CONSTRAINT chk_reconciliation_resolution
        CHECK (
            (
                reconciliation_status = 'RECONCILIATION_REQUIRED'
                AND resolved_at IS NULL
            )
            OR
            (
                reconciliation_status IN (
                    'RECONCILED',
                    'RECONCILIATION_FAILED'
                )
                AND resolved_at IS NOT NULL
            )
        )
);

-- Only one active reconciliation per obligation.
CREATE UNIQUE INDEX uq_active_refund_reconciliation
    ON refund_reconciliation(refund_obligation_id)
    WHERE reconciliation_status = 'RECONCILIATION_REQUIRED';

-- Efficient lookup of reconciliation history for an obligation.
CREATE INDEX idx_refund_reconciliation_obligation
    ON refund_reconciliation(
        refund_obligation_id,
        detected_at DESC
    );