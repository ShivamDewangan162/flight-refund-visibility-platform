-- ============================================================
-- V009: Exception SLA and Team Working Calendars
-- ============================================================

-- 1. Associate teams with holiday calendars.

ALTER TABLE team
ADD COLUMN holiday_calendar_id UUID
REFERENCES holiday_calendar(id);


-- 2. Create team-specific working hours.
-- ISO weekday: Monday = 1, Sunday = 7.

CREATE TABLE team_working_hours (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    team_id UUID NOT NULL
        REFERENCES team(id),

    day_of_week SMALLINT NOT NULL
        CHECK (day_of_week BETWEEN 1 AND 7),

    start_time TIME NOT NULL,
    end_time TIME NOT NULL,

    CONSTRAINT chk_team_working_hours
        CHECK (end_time > start_time),

    CONSTRAINT uq_team_working_day
        UNIQUE (team_id, day_of_week)
);


-- 3. Extend SLA policies to support exception-level
-- and severity-specific policies.

ALTER TABLE sla_policy
ADD COLUMN team_id UUID
REFERENCES team(id);

ALTER TABLE sla_policy
ADD COLUMN severity VARCHAR(20);

ALTER TABLE sla_policy
DROP CONSTRAINT sla_policy_scope_check;

ALTER TABLE sla_policy
ADD CONSTRAINT sla_policy_scope_check
CHECK (
    scope IN ('CASE', 'OBLIGATION', 'EXCEPTION')
);

ALTER TABLE sla_policy
ADD CONSTRAINT chk_sla_policy_severity
CHECK (
    severity IS NULL
    OR severity IN ('HIGH', 'MEDIUM', 'LOW')
);

ALTER TABLE sla_policy
ADD CONSTRAINT chk_exception_sla_configuration
CHECK (
    scope <> 'EXCEPTION'
    OR (
        team_id IS NOT NULL
        AND severity IS NOT NULL
        AND holiday_calendar_id IS NOT NULL
        AND calendar_type = 'WORKING'
    )
);


-- 4. Verify the default intake team exists.

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM team
        WHERE team_name = 'Refund Operations'
          AND is_active = TRUE
    ) THEN
        RAISE EXCEPTION
            'Active Refund Operations team not found';
    END IF;
END $$;


-- 5. Create a holiday calendar for Refund Operations
-- if it does not already have one.

WITH target_team AS (
    SELECT id
    FROM team
    WHERE team_name = 'Refund Operations'
      AND is_active = TRUE
      AND holiday_calendar_id IS NULL
),
new_calendar AS (
    INSERT INTO holiday_calendar (
        calendar_name,
        jurisdiction_code,
        timezone_name,
        is_active
    )
    SELECT
        'Refund Operations Calendar',
        'IN-MUM-REFUND',
        'Asia/Kolkata',
        TRUE
    FROM target_team
    RETURNING id
)
UPDATE team
SET holiday_calendar_id = new_calendar.id
FROM new_calendar
WHERE team.team_name = 'Refund Operations'
  AND team.holiday_calendar_id IS NULL;


-- 6. Configure Refund Operations working hours.
-- Monday to Friday, 09:00 to 18:00.

INSERT INTO team_working_hours (
    team_id,
    day_of_week,
    start_time,
    end_time
)
SELECT
    id,
    day_number,
    TIME '09:00',
    TIME '18:00'
FROM team
CROSS JOIN generate_series(1, 5) AS day_number
WHERE team_name = 'Refund Operations'
  AND is_active = TRUE
ON CONFLICT (team_id, day_of_week)
DO NOTHING;


-- 7. Create initial exception SLA policies.
-- These are configurable operational planning assumptions.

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
    policy.policy_name,
    1,
    'EXCEPTION',
    policy.duration_minutes,
    'WORKING',
    t.holiday_calendar_id,
    CURRENT_DATE,
    NULL,
    t.id,
    policy.severity
FROM team t
CROSS JOIN (
    VALUES
        ('EXCEPTION_HIGH', 240, 'HIGH'),
        ('EXCEPTION_MEDIUM', 480, 'MEDIUM'),
        ('EXCEPTION_LOW', 1440, 'LOW')
) AS policy(policy_name, duration_minutes, severity)
WHERE t.team_name = 'Refund Operations'
  AND t.is_active = TRUE
  AND t.holiday_calendar_id IS NOT NULL
ON CONFLICT (policy_name, version)
DO NOTHING;


-- 8. Create exception-level SLA tracking.

CREATE TABLE exception_sla (

    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    refund_exception_id UUID NOT NULL
        REFERENCES refund_exception(id),

    sla_policy_id UUID NOT NULL
        REFERENCES sla_policy(id),

    -- Original team responsible when SLA started.
    -- Reassignment does not change this value.
    initial_team_id UUID NOT NULL
        REFERENCES team(id),

    -- Calendar snapshot used to calculate the deadline.
    holiday_calendar_id UUID NOT NULL
        REFERENCES holiday_calendar(id),

    started_at TIMESTAMPTZ NOT NULL,

    due_at TIMESTAMPTZ NOT NULL,

    completed_at TIMESTAMPTZ,

    sla_status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_exception_sla
        UNIQUE (refund_exception_id),

    CONSTRAINT chk_exception_sla_dates
        CHECK (due_at >= started_at),

    CONSTRAINT chk_exception_sla_status
        CHECK (
            sla_status IN (
                'ACTIVE',
                'MET',
                'BREACHED',
                'PAUSED'
            )
        )
);


-- 9. Indexes for SLA monitoring and operations queries.

CREATE INDEX idx_exception_sla_status_due
ON exception_sla (sla_status, due_at);

CREATE INDEX idx_exception_sla_initial_team
ON exception_sla (initial_team_id);

CREATE INDEX idx_sla_policy_team_severity
ON sla_policy (team_id, severity);


-- ============================================================
-- END OF V009
-- ============================================================