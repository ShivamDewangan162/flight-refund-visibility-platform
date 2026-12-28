-- Add resolution details to refund exceptions

ALTER TABLE refund_exception
ADD COLUMN resolution_note TEXT,
ADD COLUMN resolved_by_employee_id UUID;

-- Link resolver to employee
ALTER TABLE refund_exception
ADD CONSTRAINT fk_exception_resolved_by_employee
FOREIGN KEY (resolved_by_employee_id)
REFERENCES employee(id);

-- Require complete resolution details for resolved exceptions
ALTER TABLE refund_exception
ADD CONSTRAINT chk_exception_resolution_details
CHECK (
    (
        status = 'RESOLVED'
        AND resolved_at IS NOT NULL
        AND resolved_by_employee_id IS NOT NULL
        AND resolution_note IS NOT NULL
        AND LENGTH(TRIM(resolution_note)) > 0
    )
    OR
    (
        status <> 'RESOLVED'
        AND resolved_at IS NULL
        AND resolved_by_employee_id IS NULL
        AND resolution_note IS NULL
    )
);