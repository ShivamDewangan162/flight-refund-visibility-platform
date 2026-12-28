-- Allow CRITICAL severity in SLA policies.

ALTER TABLE sla_policy
DROP CONSTRAINT chk_sla_policy_severity;

ALTER TABLE sla_policy
ADD CONSTRAINT chk_sla_policy_severity
CHECK (
    severity IS NULL
    OR severity IN ('CRITICAL', 'HIGH', 'MEDIUM', 'LOW')
);


-- Insert CRITICAL exception SLA policy.

INSERT INTO sla_policy (
    policy_name,
    version,
    scope,
    duration_minutes,
    calendar_type,
    holiday_calendar_id,
    effective_from,
    effective_to,
    team_id,
    severity
)
SELECT
    'EXCEPTION_CRITICAL',
    1,
    'EXCEPTION',
    60,
    'WORKING',
    t.holiday_calendar_id,
    CURRENT_DATE,
    NULL,
    t.id,
    'CRITICAL'
FROM team t
WHERE t.team_name = 'Refund Operations'
  AND t.is_active = TRUE
  AND t.holiday_calendar_id IS NOT NULL
ON CONFLICT (policy_name, version)
DO NOTHING;