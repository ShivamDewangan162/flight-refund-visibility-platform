-- Run after seed/seed_demo.sql. Tests expected failures inside savepoints/exception blocks.
-- All temporary successful inserts are rolled back at the end.
BEGIN;

DO $$
DECLARE v_status TEXT;
BEGIN
    SELECT transaction_status INTO v_status
      FROM payment_transaction
     WHERE id = '10000000-0000-0000-0000-000000000016';
    IF v_status <> 'PARTIALLY_REVERSED' THEN
        RAISE EXCEPTION 'Expected original payout status PARTIALLY_REVERSED, got %', v_status;
    END IF;

    IF (SELECT COUNT(*) FROM refund_event_obligation
        WHERE refund_event_id = '10000000-0000-0000-0000-00000000000e'
          AND processing_status = 'PROCESSED') <> 3 THEN
        RAISE EXCEPTION 'Expected one airline event processed against three obligations';
    END IF;

    IF (SELECT SUM(allocated_amount) FROM payment_allocation
        WHERE payment_transaction_id = '10000000-0000-0000-0000-000000000012') <> 30000 THEN
        RAISE EXCEPTION 'Expected airline inflow allocations to total INR 30,000';
    END IF;
END $$;

-- 1. Duplicate external source event must be rejected (unique index).
DO $$
DECLARE rejected BOOLEAN := FALSE;
BEGIN
    BEGIN
        INSERT INTO refund_event (external_integration_id, source_system, source_event_id, event_type)
        VALUES ('10000000-0000-0000-0000-00000000000c','DEMO_AIRLINE','AIR-EVT-001','DUPLICATE_TEST');
    EXCEPTION WHEN unique_violation THEN rejected := TRUE;
    END;
    IF NOT rejected THEN RAISE EXCEPTION 'Duplicate source event was not rejected'; END IF;
END $$;

-- 2. Cross-booking obligation must be rejected (composite foreign key).
DO $$
DECLARE rejected BOOLEAN := FALSE;
BEGIN
    INSERT INTO booking (id, customer_id, external_booking_id)
    VALUES ('20000000-0000-0000-0000-000000000001',
            '10000000-0000-0000-0000-000000000001','MMT-OTHER-BOOKING');
    BEGIN
        INSERT INTO refund_obligation
          (refund_case_id, booking_id, passenger_id, obligation_reference, obligation_scope)
        VALUES ('10000000-0000-0000-0000-000000000008',
                '20000000-0000-0000-0000-000000000001',NULL,'INVALID-CROSS-BOOKING','BOOKING');
    EXCEPTION WHEN foreign_key_violation THEN rejected := TRUE;
    END;
    IF NOT rejected THEN RAISE EXCEPTION 'Cross-booking obligation was not rejected'; END IF;
END $$;

-- 3. Conversation cannot reference another customer's case.
DO $$
DECLARE rejected BOOLEAN := FALSE;
BEGIN
    INSERT INTO customer (id, external_customer_id)
    VALUES ('20000000-0000-0000-0000-000000000002','DEMO-OTHER-CUSTOMER');
    BEGIN
        INSERT INTO conversation (customer_id, refund_case_id, channel)
        VALUES ('20000000-0000-0000-0000-000000000002',
                '10000000-0000-0000-0000-000000000008','MMT_APP');
    EXCEPTION WHEN foreign_key_violation THEN rejected := TRUE;
    END;
    IF NOT rejected THEN RAISE EXCEPTION 'Cross-customer conversation was not rejected'; END IF;
END $$;

-- 4. A second active assignment for the same case must be rejected.
DO $$
DECLARE rejected BOOLEAN := FALSE;
BEGIN
    BEGIN
        INSERT INTO case_assignment (refund_case_id, team_id, assignment_reason)
        VALUES ('10000000-0000-0000-0000-000000000008',
                '10000000-0000-0000-0000-000000000003','Duplicate active assignment test');
    EXCEPTION WHEN unique_violation THEN rejected := TRUE;
    END;
    IF NOT rejected THEN RAISE EXCEPTION 'Second active case assignment was not rejected'; END IF;
END $$;

-- 5. A second current financial revision must be rejected by the partial unique index.
DO $$
DECLARE rejected BOOLEAN := FALSE;
BEGIN
    BEGIN
        INSERT INTO refund_financial_record
          (refund_obligation_id, revision_number, supersedes_record_id, currency,
           original_amount, deduction_amount, eligible_amount, outstanding_amount,
           revision_reason, is_current)
        VALUES ('10000000-0000-0000-0000-000000000009',2,
                '10000000-0000-0000-0000-00000000000f','INR',10000,0,10000,10000,
                'Expected failure: old current revision not deactivated',TRUE);
    EXCEPTION WHEN unique_violation THEN rejected := TRUE;
    END;
    IF NOT rejected THEN RAISE EXCEPTION 'Two current financial revisions were not rejected'; END IF;
END $$;

-- 6. Cumulative reversals cannot exceed original payout amount.
DO $$
DECLARE rejected BOOLEAN := FALSE;
BEGIN
    BEGIN
        INSERT INTO payment_transaction
          (external_integration_id, original_transaction_id, transaction_type,
           transaction_status, transaction_reference, amount, currency)
        VALUES ('10000000-0000-0000-0000-00000000000d',
                '10000000-0000-0000-0000-000000000016','REVERSAL','PROCESSED',
                'REV-OVER-LIMIT',8000,'INR');
    EXCEPTION WHEN raise_exception THEN rejected := TRUE;
    END;
    IF NOT rejected THEN RAISE EXCEPTION 'Excess cumulative reversal was not rejected'; END IF;
END $$;

-- 7. Allocation totals cannot exceed the transaction amount.
DO $$
DECLARE rejected BOOLEAN := FALSE;
BEGIN
    INSERT INTO payment_transaction
      (id, external_integration_id, transaction_type, transaction_status,
       transaction_reference, amount, currency)
    VALUES ('20000000-0000-0000-0000-000000000003',
            '10000000-0000-0000-0000-00000000000d','CUSTOMER_PAYOUT','PROCESSED',
            'TEST-ALLOC-LIMIT',1.00,'INR');

    INSERT INTO payment_allocation
      (id, payment_transaction_id, refund_obligation_id, financial_record_id, allocated_amount)
    VALUES ('20000000-0000-0000-0000-000000000004',
            '20000000-0000-0000-0000-000000000003',
            '10000000-0000-0000-0000-000000000009',
            '10000000-0000-0000-0000-00000000000f',0.60);

    BEGIN
        INSERT INTO payment_allocation
          (payment_transaction_id, refund_obligation_id, financial_record_id, allocated_amount)
        VALUES ('20000000-0000-0000-0000-000000000003',
                '10000000-0000-0000-0000-00000000000a',
                '10000000-0000-0000-0000-000000000010',0.50);
    EXCEPTION WHEN raise_exception THEN rejected := TRUE;
    END;
    IF NOT rejected THEN RAISE EXCEPTION 'Allocation total above transaction amount was not rejected'; END IF;
END $$;

ROLLBACK;

SELECT 'All integrity tests passed' AS result;
