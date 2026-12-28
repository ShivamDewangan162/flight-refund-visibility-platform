-- V006: Final integrity hardening discovered during implementation review.
-- Financial transaction identity and allocation rows are append-only. Status changes remain allowed.

ALTER TABLE human_handoff
    ADD CONSTRAINT ck_handoff_obligation_requires_case
    CHECK (refund_obligation_id IS NULL OR refund_case_id IS NOT NULL);

CREATE OR REPLACE FUNCTION prevent_payment_transaction_financial_mutation()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF (to_jsonb(NEW) - 'transaction_status') IS DISTINCT FROM
       (to_jsonb(OLD) - 'transaction_status') THEN
        RAISE EXCEPTION 'Payment transaction financial identity is immutable; only transaction_status may change';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_payment_transaction_financial_immutable
BEFORE UPDATE ON payment_transaction
FOR EACH ROW EXECUTE FUNCTION prevent_payment_transaction_financial_mutation();

CREATE OR REPLACE FUNCTION prevent_payment_allocation_mutation()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Payment allocations are append-only; create a reversal allocation instead';
END;
$$;

CREATE TRIGGER trg_payment_allocation_no_update
BEFORE UPDATE ON payment_allocation
FOR EACH ROW EXECUTE FUNCTION prevent_payment_allocation_mutation();

CREATE TRIGGER trg_payment_allocation_no_delete
BEFORE DELETE ON payment_allocation
FOR EACH ROW EXECUTE FUNCTION prevent_payment_allocation_mutation();

-- Every partner contact/reply is the recorded execution of a workflow task.
ALTER TABLE partner_followup
    ALTER COLUMN workflow_task_id SET NOT NULL;
