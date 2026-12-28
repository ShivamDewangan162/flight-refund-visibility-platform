-- V005: Generic audit log, remaining indexes and database protection
CREATE TABLE audit_log (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_type VARCHAR(20) NOT NULL CHECK (actor_type IN ('CUSTOMER','EMPLOYEE','SYSTEM','SERVICE')),
    actor_id UUID,
    entity_type VARCHAR(80) NOT NULL,
    entity_id UUID NOT NULL,
    action VARCHAR(40) NOT NULL,
    old_values JSONB,
    new_values JSONB,
    access_context JSONB NOT NULL DEFAULT '{}'::jsonb,
    outcome VARCHAR(16) NOT NULL DEFAULT 'SUCCESS' CHECK (outcome IN ('SUCCESS','DENIED','FAILED')),
    correlation_id UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ix_audit_entity_time ON audit_log(entity_type, entity_id, created_at DESC);
CREATE INDEX ix_audit_actor_time ON audit_log(actor_type, actor_id, created_at DESC);

-- Financial and deadline revision payload is immutable; only is_current may change.
CREATE OR REPLACE FUNCTION prevent_financial_revision_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF (to_jsonb(NEW) - 'is_current') IS DISTINCT FROM (to_jsonb(OLD) - 'is_current') THEN
        RAISE EXCEPTION 'Financial revision content is immutable; only is_current may change';
    END IF;
    RETURN NEW;
END; $$;
CREATE TRIGGER trg_financial_revision_immutable
BEFORE UPDATE ON refund_financial_record
FOR EACH ROW EXECUTE FUNCTION prevent_financial_revision_mutation();

CREATE OR REPLACE FUNCTION prevent_deadline_revision_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF (to_jsonb(NEW) - 'is_current') IS DISTINCT FROM (to_jsonb(OLD) - 'is_current') THEN
        RAISE EXCEPTION 'Deadline revision content is immutable; only is_current may change';
    END IF;
    RETURN NEW;
END; $$;
CREATE TRIGGER trg_deadline_revision_immutable
BEFORE UPDATE ON refund_deadline
FOR EACH ROW EXECUTE FUNCTION prevent_deadline_revision_mutation();


CREATE OR REPLACE FUNCTION prevent_historical_record_delete() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Historical records in % cannot be deleted', TG_TABLE_NAME;
END; $$;
CREATE TRIGGER trg_no_delete_financial_revision
BEFORE DELETE ON refund_financial_record
FOR EACH ROW EXECUTE FUNCTION prevent_historical_record_delete();
CREATE TRIGGER trg_no_delete_deadline_revision
BEFORE DELETE ON refund_deadline
FOR EACH ROW EXECUTE FUNCTION prevent_historical_record_delete();
CREATE TRIGGER trg_no_delete_refund_event
BEFORE DELETE ON refund_event
FOR EACH ROW EXECUTE FUNCTION prevent_historical_record_delete();
CREATE TRIGGER trg_no_delete_obligation_status_history
BEFORE DELETE ON obligation_status_history
FOR EACH ROW EXECUTE FUNCTION prevent_historical_record_delete();

-- Version columns are used by application-side optimistic locking.
-- Every update must include WHERE id = :id AND version = :expected_version,
-- and set version = version + 1. A zero-row update means a concurrent change occurred.

-- Audit records are append-only for the application role. Create/use a dedicated
-- application role and grant INSERT/SELECT, but not UPDATE/DELETE, on audit_log.
-- Example (run with an appropriately privileged database administrator):
-- REVOKE UPDATE, DELETE, TRUNCATE ON audit_log FROM refund_app;
-- GRANT INSERT, SELECT ON audit_log TO refund_app;

-- Operational indexes
CREATE INDEX ix_obligation_active_deadline_lookup
    ON refund_obligation(lifecycle_status, updated_at);
CREATE INDEX ix_case_owner_status ON refund_case(accountable_owner_id, case_status);
CREATE INDEX ix_followup_task_time ON partner_followup(workflow_task_id, contact_timestamp DESC);
CREATE INDEX ix_payment_transaction_reference ON payment_transaction(transaction_reference)
    WHERE transaction_reference IS NOT NULL;
