-- Exception assignment history

CREATE TABLE exception_assignment (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    exception_id UUID NOT NULL
        REFERENCES refund_exception(id),

    employee_id UUID
        REFERENCES employee(id),

    team_id UUID
        REFERENCES team(id),

    assigned_by_employee_id UUID
        REFERENCES employee(id),

    assignment_reason TEXT NOT NULL,

    assigned_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    ended_at TIMESTAMPTZ,

    CONSTRAINT chk_exception_assignment_owner
        CHECK (
            employee_id IS NOT NULL
            OR team_id IS NOT NULL
        ),

    CONSTRAINT chk_exception_assignment_dates
        CHECK (
            ended_at IS NULL
            OR ended_at >= assigned_at
        ),

    CONSTRAINT chk_exception_assignment_reason
        CHECK (LENGTH(TRIM(assignment_reason)) > 0)
);

-- Only one active assignment per exception
CREATE UNIQUE INDEX uq_active_exception_assignment
ON exception_assignment(exception_id)
WHERE ended_at IS NULL;

-- Preserve existing ownership as legacy assignment history
INSERT INTO exception_assignment (
    exception_id,
    employee_id,
    team_id,
    assignment_reason,
    assigned_at
)
SELECT
    id,
    assigned_employee_id,
    assigned_team_id,
    'Legacy assignment migrated; original reason and assigning employee unavailable.',
    created_at
FROM refund_exception
WHERE assigned_employee_id IS NOT NULL
   OR assigned_team_id IS NOT NULL;