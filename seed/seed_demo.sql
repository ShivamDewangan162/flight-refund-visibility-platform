-- Demo seed: one cancelled three-passenger booking.
-- Run once on a freshly migrated database. Reset the local volume to rerun from scratch.
BEGIN;

INSERT INTO customer (id, external_customer_id, email, phone)
VALUES ('10000000-0000-0000-0000-000000000001', 'DEMO-CUST-001', 'demo.customer@example.test', '+910000000001');

INSERT INTO employee (id, external_employee_id, display_name)
VALUES ('10000000-0000-0000-0000-000000000002', 'DEMO-EMP-001', 'Demo Refund Owner');

INSERT INTO team (id, external_team_id, team_name)
VALUES ('10000000-0000-0000-0000-000000000003', 'DEMO-TEAM-001', 'Refund Operations');

INSERT INTO employee_team (employee_id, team_id, is_primary)
VALUES ('10000000-0000-0000-0000-000000000002', '10000000-0000-0000-0000-000000000003', TRUE);

INSERT INTO booking (id, customer_id, external_booking_id, booking_snapshot)
VALUES (
 '10000000-0000-0000-0000-000000000004',
 '10000000-0000-0000-0000-000000000001',
 'MMT-DEMO-BOOKING-001',
 '{"origin":"BOM","destination":"DEL","passenger_count":3,"airline":"DEMO"}'::jsonb
);

INSERT INTO passenger (id, booking_id, passenger_reference, display_name) VALUES
 ('10000000-0000-0000-0000-000000000005','10000000-0000-0000-0000-000000000004','PAX-1','Passenger One'),
 ('10000000-0000-0000-0000-000000000006','10000000-0000-0000-0000-000000000004','PAX-2','Passenger Two'),
 ('10000000-0000-0000-0000-000000000007','10000000-0000-0000-0000-000000000004','PAX-3','Passenger Three');

INSERT INTO refund_case (id, booking_id, customer_id, incident_reference, case_status, accountable_owner_id)
VALUES ('10000000-0000-0000-0000-000000000008',
        '10000000-0000-0000-0000-000000000004',
        '10000000-0000-0000-0000-000000000001',
        'AIRLINE-CANCEL-001', 'OPEN', '10000000-0000-0000-0000-000000000002');

INSERT INTO case_assignment (id, refund_case_id, employee_id, team_id, assignment_reason)
VALUES ('10000000-0000-0000-0000-000000000029',
        '10000000-0000-0000-0000-000000000008',
        '10000000-0000-0000-0000-000000000002',
        '10000000-0000-0000-0000-000000000003', 'Initial accountable case assignment');

INSERT INTO refund_obligation
 (id, refund_case_id, booking_id, passenger_id, obligation_reference, obligation_scope, lifecycle_status, eligibility_status, fund_holder)
VALUES
 ('10000000-0000-0000-0000-000000000009','10000000-0000-0000-0000-000000000008','10000000-0000-0000-0000-000000000004','10000000-0000-0000-0000-000000000005','OBL-PAX1-BASE','PASSENGER','PAYMENT_PROCESSING','ELIGIBLE','MMT'),
 ('10000000-0000-0000-0000-00000000000a','10000000-0000-0000-0000-000000000008','10000000-0000-0000-0000-000000000004','10000000-0000-0000-0000-000000000006','OBL-PAX2-BASE','PASSENGER','MONEY_RECEIVED_BY_MMT','ELIGIBLE','MMT'),
 ('10000000-0000-0000-0000-00000000000b','10000000-0000-0000-0000-000000000008','10000000-0000-0000-0000-000000000004','10000000-0000-0000-0000-000000000007','OBL-PAX3-BASE','PASSENGER','MONEY_RECEIVED_BY_MMT','ELIGIBLE','MMT');

INSERT INTO external_integration (id, integration_name, integration_type, provider_name)
VALUES
 ('10000000-0000-0000-0000-00000000000c','Demo Airline API','AIRLINE','DEMO_AIRLINE'),
 ('10000000-0000-0000-0000-00000000000d','Demo Payment Partner','PAYMENT_PARTNER','DEMO_PAYMENT_PARTNER');

INSERT INTO refund_event (id, external_integration_id, source_system, source_event_id, event_type, event_timestamp, structured_payload)
VALUES ('10000000-0000-0000-0000-00000000000e',
        '10000000-0000-0000-0000-00000000000c', 'DEMO_AIRLINE', 'AIR-EVT-001',
        'AIRLINE_TRANSFER_CONFIRMED', now() - interval '1 day',
        '{"transfer_reference":"AIR-TRF-001","amount":30000,"currency":"INR"}'::jsonb);

INSERT INTO refund_event_obligation (refund_event_id, refund_obligation_id, processing_status, processed_at)
VALUES
 ('10000000-0000-0000-0000-00000000000e','10000000-0000-0000-0000-000000000009','PROCESSED',now() - interval '1 day'),
 ('10000000-0000-0000-0000-00000000000e','10000000-0000-0000-0000-00000000000a','PROCESSED',now() - interval '1 day'),
 ('10000000-0000-0000-0000-00000000000e','10000000-0000-0000-0000-00000000000b','PROCESSED',now() - interval '1 day');

INSERT INTO obligation_status_history
 (refund_obligation_id, previous_status, new_status, triggering_event_id, source, reason, event_timestamp)
VALUES
 ('10000000-0000-0000-0000-000000000009','AIRLINE_APPROVED','MONEY_RECEIVED_BY_MMT','10000000-0000-0000-0000-00000000000e','DEMO_AIRLINE','Airline transfer confirmed',now() - interval '1 day'),
 ('10000000-0000-0000-0000-00000000000a','AIRLINE_APPROVED','MONEY_RECEIVED_BY_MMT','10000000-0000-0000-0000-00000000000e','DEMO_AIRLINE','Airline transfer confirmed',now() - interval '1 day'),
 ('10000000-0000-0000-0000-00000000000b','AIRLINE_APPROVED','MONEY_RECEIVED_BY_MMT','10000000-0000-0000-0000-00000000000e','DEMO_AIRLINE','Airline transfer confirmed',now() - interval '1 day');

INSERT INTO fund_custody_record (refund_obligation_id, fund_holder, supporting_event_id, source_system, is_current)
VALUES
 ('10000000-0000-0000-0000-000000000009','MMT','10000000-0000-0000-0000-00000000000e','MMT_FINANCE',TRUE),
 ('10000000-0000-0000-0000-00000000000a','MMT','10000000-0000-0000-0000-00000000000e','MMT_FINANCE',TRUE),
 ('10000000-0000-0000-0000-00000000000b','MMT','10000000-0000-0000-0000-00000000000e','MMT_FINANCE',TRUE);

INSERT INTO refund_financial_record
 (id, refund_obligation_id, revision_number, currency, original_amount, deduction_amount, eligible_amount, outstanding_amount, revision_reason, is_current)
VALUES
 ('10000000-0000-0000-0000-00000000000f','10000000-0000-0000-0000-000000000009',1,'INR',10000,0,10000,10000,'Initial verified refund calculation',TRUE),
 ('10000000-0000-0000-0000-000000000010','10000000-0000-0000-0000-00000000000a',1,'INR',10000,0,10000,10000,'Initial verified refund calculation',TRUE),
 ('10000000-0000-0000-0000-000000000011','10000000-0000-0000-0000-00000000000b',1,'INR',10000,0,10000,10000,'Initial verified refund calculation',TRUE);

-- One airline inflow covers all three passenger obligations.
INSERT INTO payment_transaction
 (id, external_integration_id, transaction_type, transaction_status, transaction_reference, amount, currency, occurred_at)
VALUES ('10000000-0000-0000-0000-000000000012','10000000-0000-0000-0000-00000000000c',
        'AIRLINE_INFLOW','PROCESSED','AIR-TRF-001',30000,'INR',now() - interval '1 day');

INSERT INTO payment_allocation (id, payment_transaction_id, refund_obligation_id, financial_record_id, allocated_amount)
VALUES
 ('10000000-0000-0000-0000-000000000013','10000000-0000-0000-0000-000000000012','10000000-0000-0000-0000-000000000009','10000000-0000-0000-0000-00000000000f',10000),
 ('10000000-0000-0000-0000-000000000014','10000000-0000-0000-0000-000000000012','10000000-0000-0000-0000-00000000000a','10000000-0000-0000-0000-000000000010',10000),
 ('10000000-0000-0000-0000-000000000015','10000000-0000-0000-0000-000000000012','10000000-0000-0000-0000-00000000000b','10000000-0000-0000-0000-000000000011',10000);

-- MMT pays passenger 1, then the payment partner reverses part of that payout.
INSERT INTO payment_transaction
 (id, external_integration_id, transaction_type, transaction_status, transaction_reference, amount, currency, occurred_at)
VALUES ('10000000-0000-0000-0000-000000000016','10000000-0000-0000-0000-00000000000d',
        'CUSTOMER_PAYOUT','PROCESSED','PAY-001',10000,'INR',now() - interval '12 hours');

INSERT INTO payment_allocation (id, payment_transaction_id, refund_obligation_id, financial_record_id, allocated_amount)
VALUES ('10000000-0000-0000-0000-000000000017','10000000-0000-0000-0000-000000000016',
        '10000000-0000-0000-0000-000000000009','10000000-0000-0000-0000-00000000000f',10000);

INSERT INTO payment_transaction
 (id, external_integration_id, original_transaction_id, transaction_type, transaction_status, transaction_reference, amount, currency, occurred_at)
VALUES ('10000000-0000-0000-0000-000000000018','10000000-0000-0000-0000-00000000000d',
        '10000000-0000-0000-0000-000000000016','REVERSAL','PROCESSED','REV-001',3000,'INR',now() - interval '1 hour');

INSERT INTO payment_allocation
 (id, payment_transaction_id, refund_obligation_id, financial_record_id, original_allocation_id, allocated_amount)
VALUES ('10000000-0000-0000-0000-000000000019','10000000-0000-0000-0000-000000000018',
        '10000000-0000-0000-0000-000000000009','10000000-0000-0000-0000-00000000000f',
        '10000000-0000-0000-0000-000000000017',3000);

INSERT INTO holiday_calendar (id, calendar_name, jurisdiction_code, timezone_name)
VALUES ('10000000-0000-0000-0000-00000000001a','India Banking Holidays','IN','Asia/Kolkata');
INSERT INTO holiday (holiday_calendar_id, holiday_date, holiday_name)
VALUES ('10000000-0000-0000-0000-00000000001a', DATE '2027-01-26', 'Republic Day');

INSERT INTO refund_policy (id, policy_name, version, jurisdiction_code, airline_code, holiday_calendar_id, effective_from, policy_configuration)
VALUES ('10000000-0000-0000-0000-00000000001b','Demo airline cancellation policy',1,'IN','DEMO',
        '10000000-0000-0000-0000-00000000001a',DATE '2026-01-01','{"deadline_working_days":14}'::jsonb);

INSERT INTO refund_deadline (id, refund_obligation_id, refund_policy_id, revision_number, deadline_at, revision_reason, is_current)
VALUES
 ('10000000-0000-0000-0000-00000000001c','10000000-0000-0000-0000-000000000009','10000000-0000-0000-0000-00000000001b',1,now() + interval '10 days','Initial deadline',TRUE),
 ('10000000-0000-0000-0000-00000000001d','10000000-0000-0000-0000-00000000000a','10000000-0000-0000-0000-00000000001b',1,now() + interval '10 days','Initial deadline',TRUE),
 ('10000000-0000-0000-0000-00000000001e','10000000-0000-0000-0000-00000000000b','10000000-0000-0000-0000-00000000001b',1,now() + interval '10 days','Initial deadline',TRUE);

INSERT INTO refund_exception (refund_obligation_id, exception_type, severity, status, assigned_employee_id, assigned_team_id, description)
VALUES ('10000000-0000-0000-0000-000000000009','PAYMENT_REVERSED','HIGH','OPEN',
        '10000000-0000-0000-0000-000000000002','10000000-0000-0000-0000-000000000003',
        'Customer payout was partially reversed; investigate and recover the outstanding amount.');

INSERT INTO workflow_task (id, refund_case_id, refund_obligation_id, task_type, status, assigned_employee_id, assigned_team_id, due_at)
VALUES ('10000000-0000-0000-0000-00000000001f','10000000-0000-0000-0000-000000000008',
        '10000000-0000-0000-0000-000000000009','INVESTIGATE_PARTIAL_REVERSAL','OPEN',
        '10000000-0000-0000-0000-000000000002','10000000-0000-0000-0000-000000000003',now() + interval '1 day');

INSERT INTO partner_followup (refund_case_id, refund_obligation_id, workflow_task_id, external_integration_id, contact_direction, contact_method, response_summary)
VALUES ('10000000-0000-0000-0000-000000000008','10000000-0000-0000-0000-000000000009',
        '10000000-0000-0000-0000-00000000001f','10000000-0000-0000-0000-00000000000d',
        'OUTBOUND','API','Payment partner asked to investigate partial reversal.');

INSERT INTO conversation (id, customer_id, refund_case_id, channel)
VALUES ('10000000-0000-0000-0000-000000000020','10000000-0000-0000-0000-000000000001',
        '10000000-0000-0000-0000-000000000008','MMT_APP');
INSERT INTO conversation_message (id, conversation_id, sender_type, message_content)
VALUES ('10000000-0000-0000-0000-000000000021','10000000-0000-0000-0000-000000000020',
        'AI','The refund payout was partially reversed. Our operations team is investigating.');
INSERT INTO message_refund_obligation (conversation_message_id, refund_obligation_id, attribution_method, attribution_reason)
VALUES ('10000000-0000-0000-0000-000000000021','10000000-0000-0000-0000-000000000009','SYSTEM_CLASSIFIED','Message concerns passenger 1 refund.');
INSERT INTO conversation_summary (conversation_id, summary_version, summary_content, last_covered_message_id)
VALUES ('10000000-0000-0000-0000-000000000020',1,'Passenger 1 payout was partially reversed; operations follow-up is open.',
        '10000000-0000-0000-0000-000000000021');

INSERT INTO human_handoff (customer_id, refund_case_id, conversation_id, refund_obligation_id, assigned_employee_id, assigned_team_id, handoff_reason)
VALUES ('10000000-0000-0000-0000-000000000001','10000000-0000-0000-0000-000000000008',
        '10000000-0000-0000-0000-000000000020','10000000-0000-0000-0000-000000000009',
        '10000000-0000-0000-0000-000000000002','10000000-0000-0000-0000-000000000003',
        'Partial payment reversal requires human investigation.');

INSERT INTO notification (refund_case_id, refund_obligation_id, recipient_reference, channel, notification_type, deduplication_key, delivery_status)
VALUES ('10000000-0000-0000-0000-000000000008','10000000-0000-0000-0000-000000000009',
        'DEMO-CUST-001','MMT_APP','PAYMENT_REVERSAL_UPDATE','OBL-PAX1:PAYMENT_REVERSAL:MMT_APP','PENDING');

INSERT INTO customer_verification (customer_id, verification_method, verification_status, provider_reference, verified_at, expires_at)
VALUES ('10000000-0000-0000-0000-000000000001','EXISTING_AUTH_SESSION','VERIFIED','DEMO-SESSION-001',now(),now() + interval '30 minutes');

INSERT INTO ai_interaction_log (conversation_id, triggering_message_id, refund_obligation_id, model_name, response_status, latency_ms, input_tokens, output_tokens)
VALUES ('10000000-0000-0000-0000-000000000020','10000000-0000-0000-0000-000000000021',
        '10000000-0000-0000-0000-000000000009','demo-llm','SUCCESS',420,600,120);

INSERT INTO outbox_event (entity_type, entity_id, event_type, payload, correlation_id)
VALUES ('REFUND_OBLIGATION','10000000-0000-0000-0000-000000000009','PAYMENT_REVERSAL_RECORDED',
        '{"reversed_amount":3000,"currency":"INR"}'::jsonb,'10000000-0000-0000-0000-000000000028');

INSERT INTO audit_log (actor_type, actor_id, entity_type, entity_id, action, access_context, outcome)
VALUES ('SYSTEM',NULL,'PAYMENT_TRANSACTION','10000000-0000-0000-0000-000000000018','CREATE',
        '{"reason":"Demo seed reversal transaction"}'::jsonb,'SUCCESS');

COMMIT;
