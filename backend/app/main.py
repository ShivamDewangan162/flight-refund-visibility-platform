from fastapi import FastAPI, HTTPException, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.database import engine

from uuid import UUID

from collections import defaultdict
from decimal import Decimal

from datetime import datetime, timezone, date, time
from typing import Literal
from app.services.sla_calculator import calculate_sla_deadline

from zoneinfo import ZoneInfo

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger

from app.database import engine

from app.services.policy_retriever import retrieve_policy_sections
from app.services.gemini_client import generate_ai_response

import hashlib
import hmac
import secrets
import os

from datetime import timedelta
from fastapi import Header

import json

class ReconciliationResolveRequest(BaseModel):
    resolution_status: Literal[
        "RECONCILED",
        "RECONCILIATION_FAILED"
    ]
    resolution_note: str = Field(..., min_length=20, max_length=2000)

class CustomerOTPRequest(BaseModel):
    booking_reference: str = Field(
        ...,
        min_length=3,
        max_length=64
    )

    contact: str = Field(
        ...,
        min_length=5,
        max_length=254
    )


class CustomerOTPVerifyRequest(BaseModel):
    verification_id: UUID

    otp: str = Field(
        ...,
        min_length=6,
        max_length=6
    )

class CustomerAIQuestionRequest(BaseModel):
    question: str = Field(
        ...,
        min_length=3,
        max_length=1000
    )

class ExceptionCreationRequest(BaseModel):
    refund_obligation_id: UUID

    exception_type: str = Field(
        ...,
        min_length=3,
        max_length=64
    )

    severity: Literal[
        "CRITICAL",
        "HIGH",
        "MEDIUM",
        "LOW"
    ]

    description: str | None = Field(
        default=None,
        max_length=2000
    )

class ExceptionResolutionRequest(BaseModel):
    resolution_note: str = Field(
        ...,
        min_length=5,
        max_length=2000
    )

class ExceptionAssignmentRequest(BaseModel):
    employee_id: UUID | None = None
    team_id: UUID | None = None
    assignment_reason: str = Field(
        ...,
        min_length=5,
        max_length=2000
    )

# ---------------------------------------------------------
# Customer OTP Authentication Helpers
# ---------------------------------------------------------

OTP_TTL_MINUTES = 5
OTP_MAX_ATTEMPTS = 5
OTP_HASH_ITERATIONS = 200_000


def hash_customer_otp(otp: str) -> str:
    salt = secrets.token_bytes(16)

    digest = hashlib.pbkdf2_hmac(
        "sha256",
        otp.encode("utf-8"),
        salt,
        OTP_HASH_ITERATIONS
    )

    return f"{salt.hex()}:{digest.hex()}"


def verify_customer_otp(otp: str, stored_hash: str) -> bool:
    try:
        salt_hex, digest_hex = stored_hash.split(":")
        salt = bytes.fromhex(salt_hex)

        calculated_digest = hashlib.pbkdf2_hmac(
            "sha256",
            otp.encode("utf-8"),
            salt,
            OTP_HASH_ITERATIONS
        )

        return hmac.compare_digest(
            calculated_digest.hex(),
            digest_hex
        )

    except (ValueError, TypeError):
        return False


def hash_customer_session_token(token: str) -> str:
    return hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()

app = FastAPI(
    title="Flight Refund Tracking API",
    description="Backend API for refund visibility and exception management.",
    version="1.0.0"
)


@app.get("/")
def root():
    return {
        "message": "Flight Refund Tracking API is running."
    }


@app.get("/health")
def health_check():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        return {
            "status": "healthy",
            "database": "connected"
        }

    except SQLAlchemyError:
        return {
            "status": "unhealthy",
            "database": "disconnected"
        }


@app.get("/refund-cases")
def get_refund_cases():

    query = text("""
        SELECT
            rc.id AS case_id,
            rc.incident_reference,
            rc.case_status,
            rc.created_at,

            ro.id AS obligation_id,
            ro.obligation_reference,
            ro.obligation_scope,
            ro.lifecycle_status,
            ro.eligibility_status,
            ro.fund_holder

        FROM refund_case rc

        LEFT JOIN refund_obligation ro
            ON ro.refund_case_id = rc.id

        ORDER BY rc.created_at DESC
    """)

    with engine.connect() as connection:
        rows = connection.execute(query).mappings().all()

    cases = {}

    for row in rows:

        case_id = str(row["case_id"])

        if case_id not in cases:
            cases[case_id] = {
                "case_id": case_id,
                "incident_reference": row["incident_reference"],
                "case_status": row["case_status"],
                "created_at": row["created_at"],
                "obligations": []
            }

        if row["obligation_id"] is not None:
            cases[case_id]["obligations"].append({
                "obligation_id": str(row["obligation_id"]),
                "obligation_reference": row["obligation_reference"],
                "scope": row["obligation_scope"],
                "lifecycle_status": row["lifecycle_status"],
                "eligibility_status": row["eligibility_status"],
                "fund_holder": row["fund_holder"]
            })

    return {
        "total_cases": len(cases),
        "cases": list(cases.values())
    }

@app.get("/refund-cases/{case_id}")
def get_refund_case(case_id: UUID):

    query = text("""
        SELECT
            rc.id AS case_id,
            rc.incident_reference,
            rc.case_status,
            rc.created_at,
            ro.id AS obligation_id,
            ro.obligation_reference,
            ro.obligation_scope,
            ro.lifecycle_status,
            ro.eligibility_status,
            ro.fund_holder

        FROM refund_case rc

        LEFT JOIN refund_obligation ro
            ON ro.refund_case_id = rc.id

        WHERE rc.id = :case_id
    """)

    with engine.connect() as connection:
        rows = connection.execute(
            query,
            {"case_id": case_id}
        ).mappings().all()

    if not rows:
        raise HTTPException(
            status_code=404,
            detail="Refund case not found"
        )

    first = rows[0]

    obligations = []

    for row in rows:
        if row["obligation_id"] is not None:
            obligations.append({
                "obligation_id": str(row["obligation_id"]),
                "obligation_reference": row["obligation_reference"],
                "scope": row["obligation_scope"],
                "lifecycle_status": row["lifecycle_status"],
                "eligibility_status": row["eligibility_status"],
                "fund_holder": row["fund_holder"]
            })

    return {
        "case_id": str(first["case_id"]),
        "incident_reference": first["incident_reference"],
        "case_status": first["case_status"],
        "created_at": first["created_at"],
        "total_obligations": len(obligations),
        "obligations": obligations
    }

@app.get("/refund-obligations/{obligation_id}/financial-summary")
def get_financial_summary(obligation_id: UUID):

    query = text("""
        WITH financial_data AS (
            SELECT
                ro.id AS obligation_id,
                ro.obligation_reference,
                fr.currency,
                fr.eligible_amount,
                fr.outstanding_amount AS recorded_outstanding_amount,

                COALESCE((
                    SELECT SUM(pa.allocated_amount)
                    FROM payment_allocation pa
                    JOIN payment_transaction pt
                        ON pt.id = pa.payment_transaction_id
                    WHERE pa.refund_obligation_id = ro.id
                      AND pt.transaction_type = 'AIRLINE_INFLOW'
                      AND pt.transaction_status = 'PROCESSED'
                ), 0) AS airline_funds_received,

                COALESCE((
                    SELECT SUM(pa.allocated_amount)
                    FROM payment_allocation pa
                    JOIN payment_transaction pt
                        ON pt.id = pa.payment_transaction_id
                    WHERE pa.refund_obligation_id = ro.id
                      AND pt.transaction_type = 'CUSTOMER_PAYOUT'
                      AND pt.transaction_status IN (
                          'PROCESSED',
                          'PARTIALLY_REVERSED',
                          'REVERSED'
                      )
                ), 0) AS gross_customer_payout,

                COALESCE((
                    SELECT SUM(rev.allocated_amount)
                    FROM payment_allocation rev
                    JOIN payment_transaction rev_pt
                        ON rev_pt.id = rev.payment_transaction_id
                    JOIN payment_allocation original
                        ON original.id = rev.original_allocation_id
                    JOIN payment_transaction original_pt
                        ON original_pt.id = original.payment_transaction_id
                    WHERE rev.refund_obligation_id = ro.id
                      AND rev_pt.transaction_type = 'REVERSAL'
                      AND rev_pt.transaction_status = 'PROCESSED'
                      AND original_pt.transaction_type = 'CUSTOMER_PAYOUT'
                ), 0) AS reversed_amount

            FROM refund_obligation ro
            JOIN refund_financial_record fr
                ON fr.refund_obligation_id = ro.id
               AND fr.is_current = TRUE

            WHERE ro.id = :obligation_id
        )

        SELECT *,
            GREATEST(
                gross_customer_payout - reversed_amount, 0
            ) AS net_customer_payout,

            GREATEST(
                eligible_amount -
                GREATEST(gross_customer_payout - reversed_amount, 0),
                0
            ) AS calculated_outstanding

        FROM financial_data
    """)

    with engine.connect() as connection:
        row = connection.execute(
            query,
            {"obligation_id": obligation_id}
        ).mappings().first()

    if row is None:
        raise HTTPException(
            status_code=404,
            detail="Refund obligation or financial record not found"
        )

    return {
        "obligation_id": str(row["obligation_id"]),
        "obligation_reference": row["obligation_reference"],
        "currency": row["currency"].strip(),

        "eligible_amount": str(row["eligible_amount"]),
        "airline_funds_received": str(row["airline_funds_received"]),
        "gross_customer_payout": str(row["gross_customer_payout"]),
        "reversed_amount": str(row["reversed_amount"]),
        "net_customer_payout": str(row["net_customer_payout"]),

        "recorded_outstanding_amount": str(
            row["recorded_outstanding_amount"]
        ),
        "calculated_outstanding_amount": str(
            row["calculated_outstanding"]
        ),

        "financial_reconciliation": (
            "MATCH"
            if row["recorded_outstanding_amount"]
            == row["calculated_outstanding"]
            else "MISMATCH"
        )
    }


@app.get("/refund-cases/{case_id}/financial-summary")
def get_case_financial_summary(case_id: UUID):

    query = text("""
        SELECT
            ro.id AS obligation_id,
            ro.obligation_reference,
            fr.currency,
            fr.eligible_amount,
            fr.outstanding_amount AS recorded_outstanding_amount,

            COALESCE((
                SELECT SUM(pa.allocated_amount)
                FROM payment_allocation pa
                JOIN payment_transaction pt
                    ON pt.id = pa.payment_transaction_id
                WHERE pa.refund_obligation_id = ro.id
                  AND pt.transaction_type = 'AIRLINE_INFLOW'
                  AND pt.transaction_status = 'PROCESSED'
            ), 0) AS airline_funds_received,

            COALESCE((
                SELECT SUM(pa.allocated_amount)
                FROM payment_allocation pa
                JOIN payment_transaction pt
                    ON pt.id = pa.payment_transaction_id
                WHERE pa.refund_obligation_id = ro.id
                  AND pt.transaction_type = 'CUSTOMER_PAYOUT'
                  AND pt.transaction_status IN (
                      'PROCESSED', 'PARTIALLY_REVERSED', 'REVERSED'
                  )
            ), 0) AS gross_customer_payout,

            COALESCE((
                SELECT SUM(rev.allocated_amount)
                FROM payment_allocation rev
                JOIN payment_transaction rev_pt
                    ON rev_pt.id = rev.payment_transaction_id
                JOIN payment_allocation original
                    ON original.id = rev.original_allocation_id
                JOIN payment_transaction original_pt
                    ON original_pt.id = original.payment_transaction_id
                WHERE rev.refund_obligation_id = ro.id
                  AND rev_pt.transaction_type = 'REVERSAL'
                  AND rev_pt.transaction_status = 'PROCESSED'
                  AND original_pt.transaction_type = 'CUSTOMER_PAYOUT'
            ), 0) AS reversed_amount

        FROM refund_obligation ro

        LEFT JOIN refund_financial_record fr
            ON fr.refund_obligation_id = ro.id
           AND fr.is_current = TRUE

        WHERE ro.refund_case_id = :case_id
        ORDER BY ro.obligation_reference
    """)

    with engine.connect() as connection:
        rows = connection.execute(
            query,
            {"case_id": case_id}
        ).mappings().all()

    if not rows:
        raise HTTPException(
            status_code=404,
            detail="Refund case or obligations not found"
        )

    totals = {}
    obligations = []
    missing_records = 0
    has_mismatch = False

    for row in rows:

        if row["currency"] is None:
            missing_records += 1
            obligations.append({
                "obligation_id": str(row["obligation_id"]),
                "obligation_reference": row["obligation_reference"],
                "financial_record_available": False
            })
            continue

        currency = row["currency"].strip()

        eligible = row["eligible_amount"]
        recorded = row["recorded_outstanding_amount"]
        airline = row["airline_funds_received"]
        gross = row["gross_customer_payout"]
        reversed_amount = row["reversed_amount"]

        net = gross - reversed_amount
        calculated_outstanding = max(eligible - net, Decimal("0"))

        reconciliation = (
            "MATCH" if recorded == calculated_outstanding
            else "MISMATCH"
        )

        if reconciliation == "MISMATCH":
            has_mismatch = True

        if currency not in totals:
            totals[currency] = {
                "eligible_amount": Decimal("0"),
                "airline_funds_received": Decimal("0"),
                "gross_customer_payout": Decimal("0"),
                "reversed_amount": Decimal("0"),
                "net_customer_payout": Decimal("0"),
                "recorded_outstanding_amount": Decimal("0"),
                "calculated_outstanding_amount": Decimal("0")
            }

        totals[currency]["eligible_amount"] += eligible
        totals[currency]["airline_funds_received"] += airline
        totals[currency]["gross_customer_payout"] += gross
        totals[currency]["reversed_amount"] += reversed_amount
        totals[currency]["net_customer_payout"] += net
        totals[currency]["recorded_outstanding_amount"] += recorded
        totals[currency]["calculated_outstanding_amount"] += calculated_outstanding

        obligations.append({
            "obligation_id": str(row["obligation_id"]),
            "obligation_reference": row["obligation_reference"],
            "financial_record_available": True,
            "currency": currency,
            "eligible_amount": str(eligible),
            "airline_funds_received": str(airline),
            "gross_customer_payout": str(gross),
            "reversed_amount": str(reversed_amount),
            "net_customer_payout": str(net),
            "recorded_outstanding_amount": str(recorded),
            "calculated_outstanding_amount": str(calculated_outstanding),
            "financial_reconciliation": reconciliation
        })

    totals_output = {
        currency: {
            key: str(value)
            for key, value in amounts.items()
        }
        for currency, amounts in totals.items()
    }

    overall_status = (
        "MISMATCH" if has_mismatch
        else "INCOMPLETE" if missing_records > 0
        else "MATCH"
    )

    return {
        "case_id": str(case_id),
        "total_obligations": len(rows),
        "financial_records_missing": missing_records,
        "totals_by_currency": totals_output,
        "financial_reconciliation": overall_status,
        "obligations": obligations
    }


@app.get("/refund-cases/{case_id}/exceptions")
def get_case_exceptions(
    case_id: UUID,
    status: str | None = None,
    assigned_employee_id: UUID | None = None,
    assigned_team_id: UUID | None = None
):

    # Validate the optional status filter.
    allowed_statuses = {"OPEN", "IN_PROGRESS", "RESOLVED"}

    if status is not None:
        status = status.upper()

        if status not in allowed_statuses:
            raise HTTPException(
                status_code=400,
                detail="Invalid status. Allowed values: OPEN, IN_PROGRESS, RESOLVED"
            )

    query = text("""
        SELECT
            rc.id AS case_id,
            re.id AS exception_id,
            ro.obligation_reference,
            re.exception_type,
            re.severity,
            re.status,
            re.description,
            re.assigned_employee_id,
            re.assigned_team_id,
            re.created_at,
            re.resolved_at,
            re.resolution_note,
            re.resolved_by_employee_id,
            e.display_name AS resolved_by_employee_name

        FROM refund_case rc

        JOIN refund_obligation ro
            ON ro.refund_case_id = rc.id

        LEFT JOIN refund_exception re
            ON re.refund_obligation_id = ro.id

        LEFT JOIN employee e
            ON e.id = re.resolved_by_employee_id

        WHERE rc.id = :case_id
          AND (
              CAST(:status AS VARCHAR) IS NULL
              OR re.status = :status
          )
      AND (
              CAST(:assigned_employee_id AS UUID) IS NULL
              OR re.assigned_employee_id = :assigned_employee_id
          )
      AND (
              CAST(:assigned_team_id AS UUID) IS NULL
              OR re.assigned_team_id = :assigned_team_id
          )

        ORDER BY re.created_at DESC
    """)

    with engine.connect() as connection:
        rows = connection.execute(
            query,
            {
                "case_id": case_id,
                "status": status,
            "assigned_employee_id": assigned_employee_id,
            "assigned_team_id": assigned_team_id
            }
        ).mappings().all()

    # Check case existence separately so an empty filtered
    # result is not incorrectly treated as a missing case.
    if not rows:
        with engine.connect() as connection:
            case_exists = connection.execute(
                text("""
                    SELECT 1
                    FROM refund_case
                    WHERE id = :case_id
                """),
                {"case_id": case_id}
            ).fetchone()

        if not case_exists:
            raise HTTPException(
                status_code=404,
                detail="Refund case not found"
            )

    exceptions = []

    for row in rows:
        if row["exception_id"] is not None:
            exceptions.append({
                "exception_id": str(row["exception_id"]),
                "obligation_reference": row["obligation_reference"],
                "exception_type": row["exception_type"],
                "severity": row["severity"],
                "status": row["status"],
                "description": row["description"],
                "assigned_employee_id": (
                    str(row["assigned_employee_id"])
                    if row["assigned_employee_id"] else None
                ),
                "assigned_team_id": (
                    str(row["assigned_team_id"])
                    if row["assigned_team_id"] else None
                ),
                "created_at": row["created_at"],
                "resolved_at": row["resolved_at"],
                "resolution_note": row["resolution_note"],
                "resolved_by_employee_id": (
                    str(row["resolved_by_employee_id"])
                    if row["resolved_by_employee_id"] else None
                ),
                "resolved_by_employee_name": row["resolved_by_employee_name"]
            })

    return {
        "case_id": str(case_id),
        "filter_status": status,
        "total_exceptions": len(exceptions),
        "exceptions": exceptions
    }
@app.get("/refund-cases/{case_id}/tasks")
def get_case_tasks(case_id: UUID):

    query = text("""
        SELECT
            wt.id AS task_id,
            wt.refund_case_id,
            wt.refund_obligation_id,
            ro.obligation_reference,
            wt.task_type,
            wt.status,
            wt.assigned_employee_id,
            wt.assigned_team_id,
            wt.due_at,
            wt.created_at,
            wt.completed_at

        FROM refund_case rc

        JOIN workflow_task wt
            ON wt.refund_case_id = rc.id

        LEFT JOIN refund_obligation ro
            ON ro.id = wt.refund_obligation_id

        WHERE rc.id = :case_id

        ORDER BY wt.due_at ASC NULLS LAST
    """)

    with engine.connect() as connection:
        rows = connection.execute(
            query,
            {"case_id": case_id}
        ).mappings().all()

    # Verify that the case exists independently of task count
    with engine.connect() as connection:
        case_exists = connection.execute(
            text("SELECT 1 FROM refund_case WHERE id = :case_id"),
            {"case_id": case_id}
        ).first()

    if case_exists is None:
        raise HTTPException(
            status_code=404,
            detail="Refund case not found"
        )

    tasks = []

    for row in rows:
        tasks.append({
            "task_id": str(row["task_id"]),
            "refund_case_id": str(row["refund_case_id"]),
            "refund_obligation_id": (
                str(row["refund_obligation_id"])
                if row["refund_obligation_id"] else None
            ),
            "obligation_reference": row["obligation_reference"],
            "task_type": row["task_type"],
            "status": row["status"],
            "assigned_employee_id": (
                str(row["assigned_employee_id"])
                if row["assigned_employee_id"] else None
            ),
            "assigned_team_id": (
                str(row["assigned_team_id"])
                if row["assigned_team_id"] else None
            ),
            "due_at": row["due_at"],
            "created_at": row["created_at"],
            "completed_at": row["completed_at"]
        })

    return {
        "case_id": str(case_id),
        "total_tasks": len(tasks),
        "tasks": tasks
    }


@app.get("/operations/tasks")
def get_open_operations_tasks():

    query = text("""
        SELECT
            wt.id AS task_id,
            wt.refund_case_id,
            rc.incident_reference,
            ro.obligation_reference,

            wt.task_type,
            wt.status,

            wt.assigned_employee_id,
            e.display_name AS assigned_employee_name,

            wt.assigned_team_id,
            t.team_name AS assigned_team_name,

            wt.due_at,
            wt.created_at,

            CASE
                WHEN wt.due_at < NOW() THEN TRUE
                ELSE FALSE
            END AS is_overdue

        FROM workflow_task wt

        JOIN refund_case rc
            ON rc.id = wt.refund_case_id

        LEFT JOIN refund_obligation ro
            ON ro.id = wt.refund_obligation_id

        LEFT JOIN employee e
            ON e.id = wt.assigned_employee_id

        LEFT JOIN team t
            ON t.id = wt.assigned_team_id

        WHERE wt.status = 'OPEN'

        ORDER BY
            CASE
                WHEN wt.due_at < NOW() THEN 0
                ELSE 1
            END,
            wt.due_at ASC NULLS LAST,
            wt.created_at ASC
    """)

    with engine.connect() as connection:
        rows = connection.execute(query).mappings().all()

    tasks = []

    for row in rows:
        tasks.append({
            "task_id": str(row["task_id"]),
            "refund_case_id": str(row["refund_case_id"]),
            "incident_reference": row["incident_reference"],
            "obligation_reference": row["obligation_reference"],
            "task_type": row["task_type"],
            "status": row["status"],

            "assigned_employee": {
                "id": (
                    str(row["assigned_employee_id"])
                    if row["assigned_employee_id"] else None
                ),
                "name": row["assigned_employee_name"]
            },

            "assigned_team": {
                "id": (
                    str(row["assigned_team_id"])
                    if row["assigned_team_id"] else None
                ),
                "name": row["assigned_team_name"]
            },

            "due_at": row["due_at"],
            "created_at": row["created_at"],
            "is_overdue": row["is_overdue"]
        })

    return {
        "total_open_tasks": len(tasks),
        "overdue_tasks": sum(
            1 for task in tasks if task["is_overdue"]
        ),
        "tasks": tasks
    }


@app.patch("/operations/tasks/{task_id}/complete")
def complete_operations_task(task_id: UUID):

    # DEMO ONLY: Replace with authenticated employee identity later.
    demo_employee_id = UUID(
        "10000000-0000-0000-0000-000000000002"
    )

    with engine.begin() as connection:

        task = connection.execute(
            text("""
                SELECT id, status, refund_case_id
                FROM workflow_task
                WHERE id = :task_id
                FOR UPDATE
            """),
            {"task_id": task_id}
        ).mappings().first()

        if task is None:
            raise HTTPException(
                status_code=404,
                detail="Workflow task not found."
            )

        if task["status"] != "OPEN":
            raise HTTPException(
                status_code=409,
                detail="Only open tasks can be completed."
            )

        completed_at = datetime.now(timezone.utc)

        connection.execute(
            text("""
                UPDATE workflow_task
                SET status = 'COMPLETED',
                    completed_at = :completed_at
                WHERE id = :task_id
            """),
            {
                "task_id": task_id,
                "completed_at": completed_at
            }
        )

        connection.execute(
            text("""
                INSERT INTO audit_log (
                    actor_type,
                    actor_id,
                    entity_type,
                    entity_id,
                    action,
                    new_values,
                    outcome
                )
                VALUES (
                    'EMPLOYEE',
                    :actor_id,
                    'WORKFLOW_TASK',
                    :entity_id,
                    'TASK_COMPLETED',
                    CAST(:new_values AS JSONB),
                    'SUCCESS'
                )
            """),
            {
                "actor_id": demo_employee_id,
                "entity_id": task_id,
                "new_values": json.dumps({
                    "status": "COMPLETED",
                    "completed_at": completed_at.isoformat()
                })
            }
        )

    return {
        "message": "Task completed successfully.",
        "task_id": str(task_id),
        "status": "COMPLETED",
        "completed_at": completed_at
    }


@app.patch("/exceptions/{exception_id}/resolve")
def resolve_exception(
    exception_id: UUID,
    request: ExceptionResolutionRequest
):

    # DEMO ONLY: Replace with authenticated employee identity later.
    demo_employee_id = UUID(
        "10000000-0000-0000-0000-000000000002"
    )

    resolution_note = request.resolution_note.strip()

    if not resolution_note:
        raise HTTPException(
            status_code=422,
            detail="Resolution note cannot be empty"
        )

    with engine.begin() as connection:

        exception = connection.execute(
            text("""
                SELECT id, status, resolved_at,
                       resolved_by_employee_id, resolution_note
                FROM refund_exception
                WHERE id = :exception_id
                FOR UPDATE
            """),
            {"exception_id": exception_id}
        ).mappings().first()

        if exception is None:
            raise HTTPException(
                status_code=404,
                detail="Refund exception not found"
            )

        if exception["status"] == "RESOLVED":
            raise HTTPException(
                status_code=409,
                detail="Exception is already resolved"
            )

        resolved_at = datetime.now(timezone.utc)

        connection.execute(
            text("""
                UPDATE refund_exception
                SET status = 'RESOLVED',
                    resolution_note = :resolution_note,
                    resolved_by_employee_id = :employee_id,
                    resolved_at = :resolved_at
                WHERE id = :exception_id
            """),
            {
                "exception_id": exception_id,
                "resolution_note": resolution_note,
                "employee_id": demo_employee_id,
                "resolved_at": resolved_at
            }
        )


        # Update associated SLA when the exception is resolved.
        sla = connection.execute(
            text("""
                SELECT id, due_at, sla_status
                FROM exception_sla
                WHERE refund_exception_id = :exception_id
                FOR UPDATE
            """),
            {"exception_id": exception_id}
        ).mappings().first()

        sla_status = None

        if sla:
            if sla["sla_status"] == "ACTIVE":

                if resolved_at <= sla["due_at"]:
                    sla_status = "MET"
                else:
                    sla_status = "BREACHED"

                connection.execute(
                    text("""
                        UPDATE exception_sla
                        SET sla_status = :sla_status,
                            completed_at = :completed_at,
                            updated_at = NOW()
                        WHERE id = :sla_id
                    """),
                    {
                        "sla_id": sla["id"],
                        "sla_status": sla_status,
                        "completed_at": resolved_at
                    }
                )

            elif sla["sla_status"] == "BREACHED":
                sla_status = "BREACHED"

                connection.execute(
                    text("""
                        UPDATE exception_sla
                        SET completed_at = :completed_at,
                            updated_at = NOW()
                        WHERE id = :sla_id
                    """),
                    {
                        "sla_id": sla["id"],
                        "completed_at": resolved_at
                    }
                )

            else:
                sla_status = sla["sla_status"]

        old_values = {
            "status": exception["status"],
            "resolved_at": (
                exception["resolved_at"].isoformat()
                if exception["resolved_at"] else None
            ),
            "resolved_by_employee_id": (
                str(exception["resolved_by_employee_id"])
                if exception["resolved_by_employee_id"] else None
            ),
            "resolution_note": exception["resolution_note"]
        }

        new_values = {
            "status": "RESOLVED",
            "resolved_at": resolved_at.isoformat(),
            "resolved_by_employee_id": str(demo_employee_id),
            "resolution_note": resolution_note,
            "sla_status": sla_status
        }

        import json

        connection.execute(
            text("""
                INSERT INTO audit_log (
                    actor_type,
                    actor_id,
                    entity_type,
                    entity_id,
                    action,
                    old_values,
                    new_values,
                    outcome
                )
                VALUES (
                    'EMPLOYEE',
                    :actor_id,
                    'REFUND_EXCEPTION',
                    :entity_id,
                    'EXCEPTION_RESOLVED',
                    CAST(:old_values AS JSONB),
                    CAST(:new_values AS JSONB),
                    'SUCCESS'
                )
            """),
            {
                "actor_id": demo_employee_id,
                "entity_id": exception_id,
                "old_values": json.dumps(old_values),
                "new_values": json.dumps(new_values)
            }
        )

    return {
        "message": "Exception resolved successfully",
        "exception_id": str(exception_id),
        "status": "RESOLVED",
        "resolution_note": resolution_note,
        "resolved_at": resolved_at,
        "resolved_by": "Demo Refund Owner"
    }


@app.patch("/exceptions/{exception_id}/assign")
def assign_exception(
    exception_id: UUID,
    request: ExceptionAssignmentRequest
):

    # DEMO ONLY: Replace with authenticated employee identity later.
    demo_employee_id = UUID(
        "10000000-0000-0000-0000-000000000002"
    )

    assignment_reason = request.assignment_reason.strip()

    if not assignment_reason:
        raise HTTPException(
            status_code=422,
            detail="Assignment reason cannot be empty"
        )

    if request.employee_id is None and request.team_id is None:
        raise HTTPException(
            status_code=422,
            detail="At least one employee or team must be assigned"
        )

    with engine.begin() as connection:

        exception = connection.execute(
            text("""
                SELECT id, status, assigned_employee_id,
                       assigned_team_id
                FROM refund_exception
                WHERE id = :exception_id
                FOR UPDATE
            """),
            {"exception_id": exception_id}
        ).mappings().first()

        if exception is None:
            raise HTTPException(
                status_code=404,
                detail="Refund exception not found"
            )

        if exception["status"] == "RESOLVED":
            raise HTTPException(
                status_code=409,
                detail="Resolved exceptions cannot be reassigned"
            )

        # Validate the new employee, if provided.
        if request.employee_id is not None:
            employee = connection.execute(
                text("""
                    SELECT id
                    FROM employee
                    WHERE id = :employee_id
                      AND is_active = TRUE
                """),
                {"employee_id": request.employee_id}
            ).first()

            if employee is None:
                raise HTTPException(
                    status_code=422,
                    detail="Employee does not exist or is inactive"
                )

        # Validate the new team, if provided.
        if request.team_id is not None:
            team = connection.execute(
                text("""
                    SELECT id
                    FROM team
                    WHERE id = :team_id
                """),
                {"team_id": request.team_id}
            ).first()

            if team is None:
                raise HTTPException(
                    status_code=422,
                    detail="Team does not exist"
                )

        # Capture the previous active assignment.
        old_assignment = connection.execute(
            text("""
                SELECT id, employee_id, team_id
                FROM exception_assignment
                WHERE exception_id = :exception_id
                  AND ended_at IS NULL
                FOR UPDATE
            """),
            {"exception_id": exception_id}
        ).mappings().first()

        old_employee_id = exception["assigned_employee_id"]
        old_team_id = exception["assigned_team_id"]

        # Prevent unnecessary duplicate assignment.
        if (
            old_employee_id == request.employee_id
            and old_team_id == request.team_id
        ):
            raise HTTPException(
                status_code=409,
                detail="Exception is already assigned to this employee and team"
            )

        assigned_at = datetime.now(timezone.utc)

        # Close the previous assignment history record.
        if old_assignment is not None:
            connection.execute(
                text("""
                    UPDATE exception_assignment
                    SET ended_at = :assigned_at
                    WHERE id = :assignment_id
                """),
                {
                    "assignment_id": old_assignment["id"],
                    "assigned_at": assigned_at
                }
            )

        # Update current exception ownership.
        connection.execute(
            text("""
                UPDATE refund_exception
                SET assigned_employee_id = :employee_id,
                    assigned_team_id = :team_id
                WHERE id = :exception_id
            """),
            {
                "exception_id": exception_id,
                "employee_id": request.employee_id,
                "team_id": request.team_id
            }
        )

        # Create the new assignment history record.
        connection.execute(
            text("""
                INSERT INTO exception_assignment (
                    exception_id,
                    employee_id,
                    team_id,
                    assigned_by_employee_id,
                    assignment_reason,
                    assigned_at
                )
                VALUES (
                    :exception_id,
                    :employee_id,
                    :team_id,
                    :assigned_by_employee_id,
                    :assignment_reason,
                    :assigned_at
                )
            """),
            {
                "exception_id": exception_id,
                "employee_id": request.employee_id,
                "team_id": request.team_id,
                "assigned_by_employee_id": demo_employee_id,
                "assignment_reason": assignment_reason,
                "assigned_at": assigned_at
            }
        )

        old_values = {
            "assigned_employee_id": (
                str(old_employee_id) if old_employee_id else None
            ),
            "assigned_team_id": (
                str(old_team_id) if old_team_id else None
            )
        }

        new_values = {
            "assigned_employee_id": (
                str(request.employee_id)
                if request.employee_id else None
            ),
            "assigned_team_id": (
                str(request.team_id)
                if request.team_id else None
            ),
            "assignment_reason": assignment_reason
        }

        # Record the reassignment in the audit log.
        connection.execute(
            text("""
                INSERT INTO audit_log (
                    actor_type,
                    actor_id,
                    entity_type,
                    entity_id,
                    action,
                    old_values,
                    new_values,
                    outcome
                )
                VALUES (
                    'EMPLOYEE',
                    :actor_id,
                    'REFUND_EXCEPTION',
                    :entity_id,
                    'EXCEPTION_REASSIGNED',
                    CAST(:old_values AS JSONB),
                    CAST(:new_values AS JSONB),
                    'SUCCESS'
                )
            """),
            {
                "actor_id": demo_employee_id,
                "entity_id": exception_id,
                "old_values": json.dumps(old_values),
                "new_values": json.dumps(new_values)
            }
        )

    return {
        "message": "Exception reassigned successfully",
        "exception_id": str(exception_id),
        "assigned_employee_id": (
            str(request.employee_id)
            if request.employee_id else None
        ),
        "assigned_team_id": (
            str(request.team_id)
            if request.team_id else None
        ),
        "assignment_reason": assignment_reason,
        "assigned_at": assigned_at,
        "assigned_by": "Demo Refund Owner"
    }

@app.get("/exceptions/{exception_id}/assignments")
def get_exception_assignments(exception_id: UUID):

    with engine.connect() as connection:

        # Check whether the exception exists.
        exception = connection.execute(
            text("""
                SELECT id
                FROM refund_exception
                WHERE id = :exception_id
            """),
            {"exception_id": exception_id}
        ).fetchone()

        if not exception:
            raise HTTPException(
                status_code=404,
                detail="Exception not found"
            )

        # Retrieve the complete assignment history.
        result = connection.execute(
            text("""
                SELECT
                    ea.id,
                    ea.employee_id,
                    e.display_name AS employee_name,
                    ea.team_id,
                    t.team_name,
                    ea.assigned_by_employee_id,
                    ae.display_name AS assigned_by_employee_name,
                    ea.assignment_reason,
                    ea.assigned_at,
                    ea.ended_at
                FROM exception_assignment ea
                LEFT JOIN employee e
                    ON e.id = ea.employee_id
                LEFT JOIN team t
                    ON t.id = ea.team_id
                LEFT JOIN employee ae
                    ON ae.id = ea.assigned_by_employee_id
                WHERE ea.exception_id = :exception_id
                ORDER BY ea.assigned_at ASC
            """),
            {"exception_id": exception_id}
        )

        assignments = result.mappings().all()

    return {
        "exception_id": str(exception_id),
        "total_assignments": len(assignments),
        "assignments": [
            {
                "assignment_id": str(row["id"]),
                "employee_id": (
                    str(row["employee_id"])
                    if row["employee_id"] else None
                ),
                "employee_name": row["employee_name"],
                "team_id": (
                    str(row["team_id"])
                    if row["team_id"] else None
                ),
                "team_name": row["team_name"],
                "assigned_by_employee_id": (
                    str(row["assigned_by_employee_id"])
                    if row["assigned_by_employee_id"] else None
                ),
                "assigned_by_employee_name": (
                    row["assigned_by_employee_name"]
                ),
                "assignment_reason": row["assignment_reason"],
                "assigned_at": row["assigned_at"],
                "ended_at": row["ended_at"],
                "is_current": row["ended_at"] is None
            }
            for row in assignments
        ]
    }

@app.get("/operations/exceptions")
def get_operations_exceptions(
    status: str | None = None,
    severity: str | None = None,
    assigned_employee_id: UUID | None = None,
    assigned_team_id: UUID | None = None
):

    # Validate filters.
    allowed_statuses = {"OPEN", "IN_PROGRESS", "RESOLVED"}
    allowed_severities = {"HIGH", "MEDIUM", "LOW"}

    if status is not None:
        status = status.upper()
        if status not in allowed_statuses:
            raise HTTPException(
                status_code=400,
                detail="Invalid status. Allowed values: OPEN, IN_PROGRESS, RESOLVED"
            )

    if severity is not None:
        severity = severity.upper()
        if severity not in allowed_severities:
            raise HTTPException(
                status_code=400,
                detail="Invalid severity. Allowed values: HIGH, MEDIUM, LOW"
            )

    query = text("""
        SELECT
            re.id AS exception_id,
            rc.id AS case_id,
            rc.incident_reference,
            ro.obligation_reference,
            re.exception_type,
            re.severity,
            re.status,
            re.description,
            re.assigned_employee_id,
            e.display_name AS assigned_employee_name,
            re.assigned_team_id,
            t.team_name AS assigned_team_name,
            re.created_at,
            re.resolved_at,
            re.resolution_note,
            re.resolved_by_employee_id,
            resolver.display_name AS resolved_by_employee_name

        FROM refund_exception re

        JOIN refund_obligation ro
            ON ro.id = re.refund_obligation_id

        JOIN refund_case rc
            ON rc.id = ro.refund_case_id

        LEFT JOIN employee e
            ON e.id = re.assigned_employee_id

        LEFT JOIN team t
            ON t.id = re.assigned_team_id

        LEFT JOIN employee resolver
            ON resolver.id = re.resolved_by_employee_id

        WHERE
            (
                CAST(:status AS VARCHAR) IS NULL
                OR re.status = :status
            )
            AND (
                CAST(:severity AS VARCHAR) IS NULL
                OR re.severity = :severity
            )
            AND (
                CAST(:assigned_employee_id AS UUID) IS NULL
                OR re.assigned_employee_id = :assigned_employee_id
            )
            AND (
                CAST(:assigned_team_id AS UUID) IS NULL
                OR re.assigned_team_id = :assigned_team_id
            )

        ORDER BY
            CASE re.severity
                WHEN 'HIGH' THEN 1
                WHEN 'MEDIUM' THEN 2
                WHEN 'LOW' THEN 3
                ELSE 4
            END,
            re.created_at ASC
    """)

    with engine.connect() as connection:
        rows = connection.execute(
            query,
            {
                "status": status,
                "severity": severity,
                "assigned_employee_id": assigned_employee_id,
                "assigned_team_id": assigned_team_id
            }
        ).mappings().all()

    exceptions = []

    for row in rows:
        exceptions.append({
            "exception_id": str(row["exception_id"]),
            "case_id": str(row["case_id"]),
            "incident_reference": row["incident_reference"],
            "obligation_reference": row["obligation_reference"],
            "exception_type": row["exception_type"],
            "severity": row["severity"],
            "status": row["status"],
            "description": row["description"],
            "assigned_employee_id": (
                str(row["assigned_employee_id"])
                if row["assigned_employee_id"] else None
            ),
            "assigned_employee_name": row["assigned_employee_name"],
            "assigned_team_id": (
                str(row["assigned_team_id"])
                if row["assigned_team_id"] else None
            ),
            "assigned_team_name": row["assigned_team_name"],
            "created_at": row["created_at"],
            "resolved_at": row["resolved_at"],
            "resolution_note": row["resolution_note"],
            "resolved_by_employee_id": (
                str(row["resolved_by_employee_id"])
                if row["resolved_by_employee_id"] else None
            ),
            "resolved_by_employee_name": row["resolved_by_employee_name"]
        })

    return {
        "total_exceptions": len(exceptions),
        "filters": {
            "status": status,
            "severity": severity,
            "assigned_employee_id": (
                str(assigned_employee_id)
                if assigned_employee_id else None
            ),
            "assigned_team_id": (
                str(assigned_team_id)
                if assigned_team_id else None
            )
        },
        "exceptions": exceptions
    }

@app.get("/operations/reconciliation")
def get_operations_reconciliation():

    query = text("""
        SELECT
            rr.id AS reconciliation_id,
            rr.reconciliation_status,
            rr.reason_code,
            rr.description,
            rr.detected_at,

            ro.id AS obligation_id,
            ro.obligation_reference,
            ro.lifecycle_status,
            ro.eligibility_status,

            rc.id AS case_id,
            rc.incident_reference,

            b.external_booking_id,

            fr.currency,
            fr.eligible_amount,
            fr.outstanding_amount,

            rd.deadline_at AS expected_refund_by,

            pt.transaction_reference,
            pt.transaction_type,
            pt.transaction_status,
            pt.amount AS transaction_amount

        FROM refund_reconciliation rr

        JOIN refund_obligation ro
            ON ro.id = rr.refund_obligation_id

        JOIN refund_case rc
            ON rc.id = ro.refund_case_id

        JOIN booking b
            ON b.id = rc.booking_id
            AND b.customer_id = rc.customer_id

        LEFT JOIN refund_financial_record fr
            ON fr.refund_obligation_id = ro.id
            AND fr.is_current = TRUE

        LEFT JOIN refund_deadline rd
            ON rd.refund_obligation_id = ro.id
            AND rd.is_current = TRUE
            AND rd.deadline_status = 'ACTIVE'

        LEFT JOIN payment_transaction pt
            ON pt.id = rr.related_payment_transaction_id

        WHERE rr.reconciliation_status = 'RECONCILIATION_REQUIRED'

        ORDER BY rr.detected_at ASC
    """)

    with engine.connect() as connection:
        rows = connection.execute(query).mappings().all()

    reconciliations = []

    for row in rows:
        reconciliations.append({
            "reconciliation_id": str(row["reconciliation_id"]),
            "reconciliation_status": row["reconciliation_status"],
            "reason_code": row["reason_code"],
            "description": row["description"],
            "detected_at": row["detected_at"],

            "case_id": str(row["case_id"]),
            "incident_reference": row["incident_reference"],
            "booking_reference": row["external_booking_id"],

            "obligation_id": str(row["obligation_id"]),
            "obligation_reference": row["obligation_reference"],
            "refund_status": row["lifecycle_status"],
            "eligibility_status": row["eligibility_status"],

            "currency": row["currency"],
            "eligible_amount": row["eligible_amount"],
            "recorded_outstanding_amount": row["outstanding_amount"],
            "expected_refund_by": row["expected_refund_by"],

            "related_transaction": {
                "reference": row["transaction_reference"],
                "type": row["transaction_type"],
                "status": row["transaction_status"],
                "amount": row["transaction_amount"]
            } if row["transaction_reference"] else None
        })

    return {
        "total_pending_reconciliations": len(reconciliations),
        "reconciliations": reconciliations
    }

@app.get("/operations/reconciliation/{reconciliation_id}")
def get_reconciliation_investigation(reconciliation_id: UUID):

    with engine.connect() as connection:

        # 1. Reconciliation, obligation, case and booking details
        reconciliation = connection.execute(text("""
            SELECT
                rr.id AS reconciliation_id,
                rr.reconciliation_status,
                rr.reason_code,
                rr.description,
                rr.detected_at,
                rr.resolved_at,
                rr.resolution_note,
                rr.related_payment_transaction_id,

                ro.id AS obligation_id,
                ro.obligation_reference,
                ro.lifecycle_status,
                ro.eligibility_status,

                rc.id AS case_id,
                rc.incident_reference,

                b.external_booking_id AS booking_reference

            FROM refund_reconciliation rr

            JOIN refund_obligation ro
                ON ro.id = rr.refund_obligation_id

            JOIN refund_case rc
                ON rc.id = ro.refund_case_id

            JOIN booking b
                ON b.id = rc.booking_id
                AND b.customer_id = rc.customer_id

            WHERE rr.id = :reconciliation_id
        """), {
            "reconciliation_id": reconciliation_id
        }).mappings().first()

        if not reconciliation:
            raise HTTPException(
                status_code=404,
                detail="Reconciliation record not found"
            )

        obligation_id = reconciliation["obligation_id"]

        # 2. Financial revision history
        financial_records = connection.execute(text("""
            SELECT
                id,
                revision_number,
                supersedes_record_id,
                supporting_event_id,
                currency,
                original_amount,
                deduction_amount,
                eligible_amount,
                outstanding_amount,
                revision_reason,
                is_current,
                created_at

            FROM refund_financial_record

            WHERE refund_obligation_id = :obligation_id

            ORDER BY revision_number ASC
        """), {
            "obligation_id": obligation_id
        }).mappings().all()

        # 3. Payment transactions and allocation/reversal links
        transactions = connection.execute(text("""
            SELECT
                pt.id AS transaction_id,
                pt.transaction_type,
                pt.transaction_status,
                pt.transaction_reference,
                pt.amount AS transaction_amount,
                pt.currency,
                pt.occurred_at,
                pt.original_transaction_id,

                opt.transaction_reference
                    AS original_transaction_reference,
                opt.transaction_type
                    AS original_transaction_type,
                opt.transaction_status
                    AS original_transaction_status,

                pa.id AS allocation_id,
                pa.allocated_amount,
                pa.financial_record_id,
                pa.original_allocation_id,

                oa.allocated_amount
                    AS original_allocated_amount,
                ot.transaction_reference
                    AS original_allocation_transaction_reference

            FROM payment_transaction pt

            LEFT JOIN payment_allocation pa
                ON pa.payment_transaction_id = pt.id
                AND pa.refund_obligation_id = :obligation_id

            LEFT JOIN payment_transaction opt
                ON opt.id = pt.original_transaction_id

            LEFT JOIN payment_allocation oa
                ON oa.id = pa.original_allocation_id

            LEFT JOIN payment_transaction ot
                ON ot.id = oa.payment_transaction_id

            WHERE
                pa.refund_obligation_id = :obligation_id
                OR pt.id = :related_transaction_id

            ORDER BY pt.occurred_at ASC
        """), {
            "obligation_id": obligation_id,
            "related_transaction_id":
                reconciliation["related_payment_transaction_id"]
        }).mappings().all()

        # 4. Refund event history
        refund_events = connection.execute(text("""
            SELECT
                re.id AS event_id,
                re.source_system,
                re.source_event_id,
                re.event_type,
                re.event_timestamp,
                re.received_at,
                re.structured_payload,

                reo.processing_status,
                reo.processed_at,
                reo.processing_error

            FROM refund_event_obligation reo

            JOIN refund_event re
                ON re.id = reo.refund_event_id

            WHERE reo.refund_obligation_id = :obligation_id

            ORDER BY re.event_timestamp ASC
        """), {
            "obligation_id": obligation_id
        }).mappings().all()

        # 5. Lifecycle status history
        status_history = connection.execute(text("""
            SELECT
                previous_status,
                new_status,
                triggering_event_id,
                source,
                reason,
                event_timestamp,
                recorded_at

            FROM obligation_status_history

            WHERE refund_obligation_id = :obligation_id

            ORDER BY event_timestamp ASC
        """), {
            "obligation_id": obligation_id
        }).mappings().all()

        # 6. Fund custody history
        custody_history = connection.execute(text("""
            SELECT
                fund_holder,
                supporting_event_id,
                source_system,
                verified_at,
                is_current

            FROM fund_custody_record

            WHERE refund_obligation_id = :obligation_id

            ORDER BY verified_at ASC
        """), {
            "obligation_id": obligation_id
        }).mappings().all()

    return {
        "reconciliation": dict(reconciliation),
        "financial_history": [
            dict(row) for row in financial_records
        ],
        "payment_transactions": [
            dict(row) for row in transactions
        ],
        "refund_events": [
            dict(row) for row in refund_events
        ],
        "status_history": [
            dict(row) for row in status_history
        ],
        "fund_custody_history": [
            dict(row) for row in custody_history
        ]
    }


@app.patch("/operations/reconciliation/{reconciliation_id}/resolve")
def resolve_reconciliation(
    reconciliation_id: UUID,
    request: ReconciliationResolveRequest
):

    with engine.begin() as connection:

        # Lock the reconciliation record
        reconciliation = connection.execute(text("""
            SELECT
                id,
                reconciliation_status,
                reason_code,
                refund_obligation_id
            FROM refund_reconciliation
            WHERE id = :reconciliation_id
            FOR UPDATE
        """), {
            "reconciliation_id": reconciliation_id
        }).mappings().first()

        if not reconciliation:
            raise HTTPException(
                status_code=404,
                detail="Reconciliation record not found"
            )

        if reconciliation["reconciliation_status"] != "RECONCILIATION_REQUIRED":
            raise HTTPException(
                status_code=409,
                detail="This reconciliation has already been resolved"
            )

        old_values = {
            "reconciliation_status": reconciliation["reconciliation_status"],
            "resolution_note": None
        }

        # Update reconciliation
        connection.execute(text("""
            UPDATE refund_reconciliation
            SET
                reconciliation_status = :resolution_status,
                resolved_at = NOW(),
                resolution_note = :resolution_note,
                updated_at = NOW()
            WHERE id = :reconciliation_id
        """), {
            "resolution_status": request.resolution_status,
            "resolution_note": request.resolution_note,
            "reconciliation_id": reconciliation_id
        })

        new_values = {
            "reconciliation_status": request.resolution_status,
            "resolution_note": request.resolution_note
        }

        # Write audit entry
        connection.execute(text("""
            INSERT INTO audit_log (
                actor_type,
                actor_id,
                entity_type,
                entity_id,
                action,
                old_values,
                new_values,
                access_context,
                outcome
            )
            VALUES (
                'SYSTEM',
                NULL,
                'REFUND_RECONCILIATION',
                :entity_id,
                'RECONCILIATION_RESOLVED',
                CAST(:old_values AS JSONB),
                CAST(:new_values AS JSONB),
                CAST(:access_context AS JSONB),
                'SUCCESS'
            )
        """), {
            "entity_id": reconciliation_id,
            "old_values": json.dumps(old_values),
            "new_values": json.dumps(new_values),
            "access_context": json.dumps({
                "source": "OPERATIONS_API",
                "reason_code": reconciliation["reason_code"]
            })
        })

    return {
        "message": "Reconciliation updated successfully",
        "reconciliation_id": str(reconciliation_id),
        "resolution_status": request.resolution_status,
        "resolution_note": request.resolution_note
    }

@app.post("/operations/exceptions", status_code=201)
def create_exception(request: ExceptionCreationRequest):

    default_team_id = UUID(
        "10000000-0000-0000-0000-000000000003"
    )

    try:
        with engine.begin() as connection:

            # 1. Validate refund obligation.
            obligation = connection.execute(
                text("""
                    SELECT id
                    FROM refund_obligation
                    WHERE id = :obligation_id
                """),
                {"obligation_id": request.refund_obligation_id}
            ).mappings().first()

            if not obligation:
                raise HTTPException(
                    status_code=404,
                    detail="Refund obligation not found."
                )

            # 2. Retrieve default team and its working calendar.
            team = connection.execute(
                text("""
                    SELECT
                        t.id,
                        t.team_name,
                        t.holiday_calendar_id,
                        hc.timezone_name
                    FROM team t
                    JOIN holiday_calendar hc
                        ON hc.id = t.holiday_calendar_id
                    WHERE t.id = :team_id
                      AND hc.is_active = TRUE
                """),
                {"team_id": default_team_id}
            ).mappings().first()

            if not team:
                raise HTTPException(
                    status_code=500,
                    detail="Default team or its active calendar is unavailable."
                )

            # 3. Create the exception.
            exception = connection.execute(
                text("""
                    INSERT INTO refund_exception (
                        refund_obligation_id,
                        exception_type,
                        severity,
                        status,
                        assigned_team_id,
                        description
                    )
                    VALUES (
                        :obligation_id,
                        :exception_type,
                        :severity,
                        'OPEN',
                        :team_id,
                        :description
                    )
                    RETURNING id, created_at
                """),
                {
                    "obligation_id": request.refund_obligation_id,
                    "exception_type": request.exception_type,
                    "severity": request.severity,
                    "team_id": default_team_id,
                    "description": request.description
                }
            ).mappings().one()

            exception_id = exception["id"]
            created_at = exception["created_at"]

            # 4. Record initial team assignment.
            connection.execute(
                text("""
                    INSERT INTO exception_assignment (
                        exception_id,
                        employee_id,
                        team_id,
                        assigned_by_employee_id,
                        assignment_reason,
                        assigned_at
                    )
                    VALUES (
                        :exception_id,
                        NULL,
                        :team_id,
                        NULL,
                        :reason,
                        :assigned_at
                    )
                """),
                {
                    "exception_id": exception_id,
                    "team_id": default_team_id,
                    "reason": "Initial system assignment to Refund Operations.",
                    "assigned_at": created_at
                }
            )

            # 5. Find the applicable SLA policy.
            local_timezone = ZoneInfo(team["timezone_name"])
            policy_date = created_at.astimezone(
                local_timezone
            ).date()

            policy = connection.execute(
                text("""
                    SELECT
                        id,
                        duration_minutes,
                        holiday_calendar_id,
                        version
                    FROM sla_policy
                    WHERE scope = 'EXCEPTION'
                      AND team_id = :team_id
                      AND severity = :severity
                      AND holiday_calendar_id = :calendar_id
                      AND effective_from <= :policy_date
                      AND (
                          effective_to IS NULL
                          OR effective_to >= :policy_date
                      )
                    ORDER BY effective_from DESC, version DESC
                    LIMIT 1
                """),
                {
                    "team_id": default_team_id,
                    "severity": request.severity,
                    "calendar_id": team["holiday_calendar_id"],
                    "policy_date": policy_date
                }
            ).mappings().first()

            if not policy:
                raise HTTPException(
                    status_code=500,
                    detail=(
                        "No active SLA policy found for this "
                        "team and exception severity."
                    )
                )

            # 6. Retrieve team working hours.
            working_hour_rows = connection.execute(
                text("""
                    SELECT day_of_week, start_time, end_time
                    FROM team_working_hours
                    WHERE team_id = :team_id
                """),
                {"team_id": default_team_id}
            ).mappings().all()

            working_hours = {
                row["day_of_week"]: (
                    row["start_time"],
                    row["end_time"]
                )
                for row in working_hour_rows
            }

            if not working_hours:
                raise HTTPException(
                    status_code=500,
                    detail="Working hours are not configured for the team."
                )

            # 7. Retrieve holidays.
            holiday_rows = connection.execute(
                text("""
                    SELECT holiday_date
                    FROM holiday
                    WHERE holiday_calendar_id = :calendar_id
                """),
                {"calendar_id": policy["holiday_calendar_id"]}
            ).mappings().all()

            holidays = {
                row["holiday_date"]
                for row in holiday_rows
            }

            # 8. Calculate SLA deadline.
            due_at = calculate_sla_deadline(
                started_at=created_at,
                duration_minutes=policy["duration_minutes"],
                timezone_name=team["timezone_name"],
                working_hours=working_hours,
                holidays=holidays
            )

            # 9. Create SLA record.
            sla = connection.execute(
                text("""
                    INSERT INTO exception_sla (
                        refund_exception_id,
                        sla_policy_id,
                        initial_team_id,
                        holiday_calendar_id,
                        started_at,
                        due_at,
                        sla_status
                    )
                    VALUES (
                        :exception_id,
                        :policy_id,
                        :team_id,
                        :calendar_id,
                        :started_at,
                        :due_at,
                        'ACTIVE'
                    )
                    RETURNING id
                """),
                {
                    "exception_id": exception_id,
                    "policy_id": policy["id"],
                    "team_id": default_team_id,
                    "calendar_id": policy["holiday_calendar_id"],
                    "started_at": created_at,
                    "due_at": due_at
                }
            ).mappings().one()



            # 10. Create immediate senior escalation for CRITICAL exceptions.
            senior_task = None

            if request.severity == "CRITICAL":

                senior_employee_id = UUID(
                    "c62c8937-336c-4201-938e-32fdb73f942d"
                )

                senior_task = connection.execute(
                    text("""
                        INSERT INTO workflow_task (
                            refund_case_id,
                            refund_obligation_id,
                            task_type,
                            status,
                            assigned_employee_id,
                            assigned_team_id,
                            due_at
                        )
                        SELECT
                            ro.refund_case_id,
                            ro.id,
                            'CRITICAL_SENIOR_ESCALATION',
                            'OPEN',
                            :senior_employee_id,
                            :team_id,
                            :created_at
                        FROM refund_obligation ro
                        WHERE ro.id = :obligation_id
                        RETURNING id
                    """),
                    {
                        "senior_employee_id": senior_employee_id,
                        "team_id": default_team_id,
                        "created_at": created_at,
                        "obligation_id": request.refund_obligation_id
                    }
                ).mappings().one()

                # Record immediate senior escalation.
                connection.execute(
                    text("""
                        INSERT INTO audit_log (
                            actor_type,
                            actor_id,
                            entity_type,
                            entity_id,
                            action,
                            new_values,
                            outcome
                        )
                        VALUES (
                            'SYSTEM',
                            NULL,
                            'REFUND_EXCEPTION',
                            :exception_id,
                            'CRITICAL_SENIOR_ESCALATION_CREATED',
                            CAST(:new_values AS jsonb),
                            'SUCCESS'
                        )
                    """),
                    {
                        "exception_id": exception_id,
                        "new_values": json.dumps({
                            "senior_task_id": str(senior_task["id"]),
                            "assigned_employee_id": str(senior_employee_id),
                            "assigned_employee_name": "Senior Refund Specialist",
                            "escalation_type": "IMMEDIATE"
                        })
                    }
                )

            # 10. Write audit record.


            audit_values = {
                "refund_obligation_id": str(request.refund_obligation_id),
                "exception_type": request.exception_type,
                "severity": request.severity,
                "assigned_team_id": str(default_team_id),
                "sla_policy_id": str(policy["id"]),
                "sla_policy_version": policy["version"],
                "sla_started_at": created_at.isoformat(),
                "sla_due_at": due_at.isoformat()
            }

            connection.execute(
                text("""
                    INSERT INTO audit_log (
                        actor_type,
                        actor_id,
                        entity_type,
                        entity_id,
                        action,
                        new_values,
                        outcome
                    )
                    VALUES (
                        'SYSTEM',
                        NULL,
                        'REFUND_EXCEPTION',
                        :exception_id,
                        'EXCEPTION_CREATED',
                        CAST(:new_values AS jsonb),
                        'SUCCESS'
                    )
                """),
                {
                    "exception_id": exception_id,
                    "new_values": json.dumps(audit_values)
                }
            )

            return {
                "message": "Exception created successfully.",
                "exception_id": exception_id,
                "refund_obligation_id": request.refund_obligation_id,
                "exception_type": request.exception_type,
                "severity": request.severity,
                "status": "OPEN",
                "assigned_team": team["team_name"],
                "sla_id": sla["id"],
                "sla_duration_minutes": policy["duration_minutes"],
                "sla_started_at": created_at,
                "sla_due_at": due_at,
                "sla_status": "ACTIVE",
                "senior_escalation_created": senior_task is not None,
                "senior_task_id": (
                    senior_task["id"] if senior_task else None
                )
            }

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail="Exception creation failed. The transaction was rolled back."
        ) from error


@app.post("/operations/sla-monitor/run")
def run_sla_monitor():

    breached_slas = []

    with engine.begin() as connection:

        # Find overdue active SLAs and lock them.
        overdue_slas = connection.execute(
            text("""
                SELECT
                    es.id AS sla_id,
                    es.refund_exception_id,
                    es.initial_team_id,
                    re.refund_obligation_id,
                    ro.refund_case_id
                FROM exception_sla es

                JOIN refund_exception re
                    ON re.id = es.refund_exception_id

                JOIN refund_obligation ro
                    ON ro.id = re.refund_obligation_id

                WHERE es.sla_status = 'ACTIVE'
                  AND es.due_at < NOW()

                ORDER BY es.due_at ASC

                FOR UPDATE OF es SKIP LOCKED
            """)
        ).mappings().all()

        for sla in overdue_slas:

            # Mark SLA as breached.
            updated = connection.execute(
                text("""
                    UPDATE exception_sla
                    SET sla_status = 'BREACHED',
                        updated_at = NOW()
                    WHERE id = :sla_id
                      AND sla_status = 'ACTIVE'
                    RETURNING id
                """),
                {"sla_id": sla["sla_id"]}
            ).first()

            if not updated:
                continue

            # Create an escalation task.
            task = connection.execute(
                text("""
                    INSERT INTO workflow_task (
                        refund_case_id,
                        refund_obligation_id,
                        task_type,
                        status,
                        assigned_team_id,
                        due_at
                    )
                    VALUES (
                        :case_id,
                        :obligation_id,
                        'SLA_BREACH_ESCALATION',
                        'OPEN',
                        :team_id,
                        NOW()
                    )
                    RETURNING id, created_at
                """),
                {
                    "case_id": sla["refund_case_id"],
                    "obligation_id": sla["refund_obligation_id"],
                    "team_id": sla["initial_team_id"]
                }
            ).mappings().one()

            # Write audit record.
            audit_values = {
                "sla_id": str(sla["sla_id"]),
                "exception_id": str(sla["refund_exception_id"]),
                "task_id": str(task["id"]),
                "sla_status": "BREACHED"
            }

            connection.execute(
                text("""
                    INSERT INTO audit_log (
                        actor_type,
                        actor_id,
                        entity_type,
                        entity_id,
                        action,
                        new_values,
                        outcome
                    )
                    VALUES (
                        'SYSTEM',
                        NULL,
                        'EXCEPTION_SLA',
                        :entity_id,
                        'SLA_BREACHED',
                        CAST(:new_values AS JSONB),
                        'SUCCESS'
                    )
                """),
                {
                    "entity_id": sla["sla_id"],
                    "new_values": json.dumps(audit_values)
                }
            )

            breached_slas.append({
                "sla_id": str(sla["sla_id"]),
                "exception_id": str(sla["refund_exception_id"]),
                "task_id": str(task["id"]),
                "sla_status": "BREACHED"
            })

    return {
        "message": "SLA monitoring completed.",
        "breached_count": len(breached_slas),
        "breached_slas": breached_slas
    }

def run_sla_monitor_scheduled():
    print("\n[SLA Scheduler] Automatic check started.")

    try:
        result = run_sla_monitor()

        print(
            f"[SLA Scheduler] Completed successfully. "
            f"Breached SLAs: {result.get('breached_count', 0)}"
        )

    except Exception as exc:
        print(
            f"[SLA Scheduler] Execution failed: "
            f"{type(exc).__name__}: {exc}"
        )

# ---------------------------------------------------------
# Automatic SLA Monitoring Scheduler
# ---------------------------------------------------------

scheduler = BackgroundScheduler(timezone="Asia/Kolkata")


@app.on_event("startup")
def start_sla_scheduler():
    scheduler.add_job(
        run_sla_monitor_scheduled,
        trigger=IntervalTrigger(minutes=5),
        id="sla_monitor",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
        misfire_grace_time=60
    )

    scheduler.start()
    print("SLA monitoring scheduler started. Interval: 5 minutes.")


@app.on_event("shutdown")
def stop_sla_scheduler():
    if scheduler.running:
        scheduler.shutdown(wait=False)
        print("SLA monitoring scheduler stopped.")


# ---------------------------------------------------------
# Customer Authentication: Request OTP
# ---------------------------------------------------------

@app.post("/customer/auth/request-otp")
def request_customer_otp(request: CustomerOTPRequest):

    contact = request.contact.strip()

    if "@" in contact:
        verification_method = "EMAIL"

        customer_query = text("""
            SELECT c.id
            FROM customer c
            JOIN booking b ON b.customer_id = c.id
            WHERE b.external_booking_id = :booking_reference
            AND LOWER(TRIM(c.email)) = LOWER(:contact)
            LIMIT 1
        """)

    else:
        verification_method = "SMS"

        customer_query = text("""
            SELECT c.id
            FROM customer c
            JOIN booking b ON b.customer_id = c.id
            WHERE b.external_booking_id = :booking_reference
            AND regexp_replace(
                COALESCE(c.phone, ''),
                '[^0-9]', '', 'g'
            ) = regexp_replace(
                :contact, '[^0-9]', '', 'g'
            )
            LIMIT 1
        """)

    with engine.begin() as connection:

        customer = connection.execute(
            customer_query,
            {
                "booking_reference": request.booking_reference.strip(),
                "contact": contact
            }
        ).mappings().first()

        if not customer:
            raise HTTPException(
                status_code=404,
                detail="Booking reference or registered contact is invalid"
            )

        customer_id = customer["id"]

        # Invalidate previously pending OTPs.
        connection.execute(
            text("""
                UPDATE customer_verification
                SET
                    verification_status = 'SUPERSEDED',
                    otp_hash = NULL,
                    expires_at = created_at
                WHERE customer_id = :customer_id
                AND verification_status = 'PENDING'
                AND verified_at IS NULL
            """),
            {"customer_id": customer_id}
        )

        otp = f"{secrets.randbelow(1000000):06d}"
        otp_hash = hash_customer_otp(otp)

        result = connection.execute(
            text("""
                INSERT INTO customer_verification (
                    customer_id,
                    verification_method,
                    verification_status,
                    attempt_count,
                    otp_hash,
                    expires_at
                )
                VALUES (
                    :customer_id,
                    :method,
                    'PENDING',
                    1,
                    :otp_hash,
                    NOW() + INTERVAL '5 minutes'
                )
                RETURNING id, expires_at
            """),
            {
                "customer_id": customer_id,
                "method": verification_method,
                "otp_hash": otp_hash
            }
        ).mappings().one()

    # Local development only. Never log OTPs in production.
    if os.getenv("OTP_DEMO_MODE", "false").lower() == "true":
        print(f"[DEMO OTP] Verification ID: {result['id']}")
        print(f"[DEMO OTP] Code: {otp}")

    return {
        "message": "OTP generated successfully.",
        "verification_id": str(result["id"]),
        "expires_at": result["expires_at"],
        "expires_in_seconds": OTP_TTL_MINUTES * 60,
        "delivery_method": verification_method
    }



# ---------------------------------------------------------
# Customer Authentication: Verify OTP
# ---------------------------------------------------------

@app.post("/customer/auth/verify-otp")
def verify_customer_otp_endpoint(
    request: CustomerOTPVerifyRequest
):

    session_token = secrets.token_urlsafe(32)
    session_token_hash = hash_customer_session_token(
        session_token
    )

    error_message = None
    response_data = None

    with engine.begin() as connection:

        verification = connection.execute(
            text("""
                SELECT
                    id,
                    customer_id,
                    verification_status,
                    otp_hash,
                    attempt_count,
                    expires_at
                FROM customer_verification
                WHERE id = :verification_id
                FOR UPDATE
            """),
            {"verification_id": request.verification_id}
        ).mappings().first()

        if not verification:
            raise HTTPException(
                status_code=404,
                detail="Verification request not found"
            )

        if verification["verification_status"] != "PENDING":
            raise HTTPException(
                status_code=400,
                detail="Verification request is no longer active"
            )

        if verification["expires_at"] <= datetime.now(timezone.utc):

            connection.execute(
                text("""
                    UPDATE customer_verification
                    SET
                        verification_status = 'EXPIRED',
                        otp_hash = NULL
                    WHERE id = :verification_id
                """),
                {"verification_id": request.verification_id}
            )

            error_message = "OTP has expired"

        else:

            is_valid = verify_customer_otp(
                request.otp,
                verification["otp_hash"]
            )

            if not is_valid:

                # Initial attempt_count is 1 at OTP generation.
                # Therefore, five failed guesses take it to 6.
                new_attempt_count = verification["attempt_count"] + 1

                max_attempts_reached = (
                    new_attempt_count >= OTP_MAX_ATTEMPTS + 1
                )

                connection.execute(
                    text("""
                        UPDATE customer_verification
                        SET
                            attempt_count = :attempt_count,
                            verification_status = :status,
                            otp_hash = CASE
                                WHEN :failed THEN NULL
                                ELSE otp_hash
                            END
                        WHERE id = :verification_id
                    """),
                    {
                        "attempt_count": new_attempt_count,
                        "status": (
                            "FAILED"
                            if max_attempts_reached
                            else "PENDING"
                        ),
                        "failed": max_attempts_reached,
                        "verification_id": request.verification_id
                    }
                )

                error_message = (
                    "Maximum OTP attempts exceeded"
                    if max_attempts_reached
                    else "Invalid OTP"
                )

            else:

                customer_id = verification["customer_id"]

                connection.execute(
                    text("""
                        UPDATE customer_verification
                        SET
                            verification_status = 'VERIFIED',
                            verified_at = NOW(),
                            otp_hash = NULL
                        WHERE id = :verification_id
                    """),
                    {"verification_id": request.verification_id}
                )

                session = connection.execute(
                    text("""
                        INSERT INTO customer_session (
                            customer_id,
                            verification_id,
                            session_token_hash,
                            expires_at
                        )
                        VALUES (
                            :customer_id,
                            :verification_id,
                            :token_hash,
                            NOW() + INTERVAL '12 hours'
                        )
                        RETURNING id, expires_at
                    """),
                    {
                        "customer_id": customer_id,
                        "verification_id": request.verification_id,
                        "token_hash": session_token_hash
                    }
                ).mappings().one()

                response_data = {
                    "message": "Customer verified successfully",
                    "session_token": session_token,
                    "token_type": "Bearer",
                    "session_id": str(session["id"]),
                    "expires_at": session["expires_at"]
                }

    if error_message:
        raise HTTPException(
            status_code=400,
            detail=error_message
        )

    return response_data

def get_current_customer(authorization: str = Header(default="")):
    scheme, _, token = authorization.partition(" ")

    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(
            status_code=401,
            detail="Missing or invalid authorization token",
            headers={"WWW-Authenticate": "Bearer"}
        )

    token_hash = hash_customer_session_token(token.strip())

    with engine.begin() as connection:
        session = connection.execute(text("""
            SELECT
                cs.id AS session_id,
                cs.customer_id
            FROM customer_session cs
            JOIN customer_verification cv
                ON cv.id = cs.verification_id
                AND cv.customer_id = cs.customer_id
            WHERE cs.session_token_hash = :token_hash
                AND cs.revoked_at IS NULL
                AND cs.expires_at > NOW()
                AND cv.verification_status = 'VERIFIED'
        """), {
            "token_hash": token_hash
        }).mappings().first()

        if not session:
            raise HTTPException(
                status_code=401,
                detail="Session expired or invalid",
                headers={"WWW-Authenticate": "Bearer"}
            )

        connection.execute(text("""
            UPDATE customer_session
            SET last_used_at = NOW()
            WHERE id = :session_id
        """), {
            "session_id": session["session_id"]
        })

    return {
        "customer_id": session["customer_id"],
        "session_id": session["session_id"]
    }

@app.get("/customer/auth/me")
def get_customer_profile(
    current_customer: dict = Depends(get_current_customer)
):
    return {
        "authenticated": True,
        "message": "Customer session is valid"
    }

@app.get("/customer/refunds")
def get_customer_refunds(
    current_customer: dict = Depends(get_current_customer)
):
    query = text("""
        SELECT
            rc.id AS refund_case_id,
            rc.incident_reference,
            rc.case_status,
            rc.created_at AS case_created_at,
            rc.updated_at AS case_updated_at,

            b.external_booking_id,

            ro.id AS refund_obligation_id,
            ro.obligation_reference,
            ro.obligation_scope,
            ro.lifecycle_status,
            ro.eligibility_status,

            fr.currency,
            fr.eligible_amount,
            fr.outstanding_amount,
        rd.deadline_at AS expected_refund_by,
        rr.reconciliation_status,
        rd.deadline_at AS expected_refund_by,
        rr.reconciliation_status,
        rr.reason_code AS reconciliation_reason_code

        FROM refund_case rc

        JOIN booking b
            ON b.id = rc.booking_id
            AND b.customer_id = rc.customer_id

        LEFT JOIN refund_obligation ro
            ON ro.refund_case_id = rc.id
            AND ro.booking_id = rc.booking_id

        LEFT JOIN refund_financial_record fr
        ON fr.refund_obligation_id = ro.id
            AND fr.is_current = TRUE

    LEFT JOIN refund_deadline rd
        ON rd.refund_obligation_id = ro.id
        AND rd.is_current = TRUE
        AND rd.deadline_status = 'ACTIVE'
    LEFT JOIN refund_reconciliation rr
            ON rr.refund_obligation_id = ro.id
        AND rr.reconciliation_status = 'RECONCILIATION_REQUIRED'

    WHERE rc.customer_id = :customer_id

        ORDER BY rc.created_at DESC, ro.created_at ASC
    """)

    with engine.connect() as connection:
        rows = connection.execute(
            query,
            {"customer_id": current_customer["customer_id"]}
        ).mappings().all()

    cases = {}

    for row in rows:
        case_id = row["refund_case_id"]

        if case_id not in cases:
            cases[case_id] = {
                "refund_case_id": str(case_id),
                "booking_reference": row["external_booking_id"],
                "case_reference": row["incident_reference"],
                "case_status": row["case_status"],
                "created_at": row["case_created_at"],
                "updated_at": row["case_updated_at"],
                "refund_obligations": []
            }

        if row["refund_obligation_id"] is not None:
            cases[case_id]["refund_obligations"].append({
                "obligation_reference": row["obligation_reference"],
                "obligation_scope": row["obligation_scope"],
                "refund_status": row["lifecycle_status"],
                "eligibility_status": row["eligibility_status"],
                "currency": row["currency"],
                "eligible_refund_amount": row["eligible_amount"],
                "outstanding_refund_amount": row["outstanding_amount"],
        "expected_refund_by": row["expected_refund_by"],
        "reconciliation": {
               "required": row["reconciliation_status"] is not None,
               "customer_message": (
                 "We're reviewing a payment adjustment before confirming your refund amount."
                  if row["reconciliation_reason_code"] ==                           "PARTIAL_PAYMENT_REVERSAL"
        else
        "We've received the refund funds and are verifying your payout status."
        if row["reconciliation_reason_code"] == "CUSTOMER_CREDIT_UNVERIFIED"
        else None
    )
}
            })

    return {
        "total_cases": len(cases),
        "refund_cases": list(cases.values())
    }

@app.post("/customer/assistant/ask")
def ask_customer_refund_question(
    request: CustomerAIQuestionRequest,
    current_customer: dict = Depends(get_current_customer)
):
    # Fetch only this authenticated customer's refund records.
    refund_data = get_customer_refunds(current_customer)

    # Retrieve relevant sections from the synthetic demo policy.
    policy_sections = retrieve_policy_sections(
        request.question,
        top_k=3
    )

    if not policy_sections:
        return {
            "answer": (
                "I couldn't find a relevant section in our demonstration "
                "refund policy to answer that confidently. "
                "Please contact our support team for assistance."
            ),
            "policy_sources": [],
            "policy_notice": "This application uses a synthetic demonstration policy."
        }

    policy_context = "\n\n".join(
        section["content"] for section in policy_sections
    )

    # Format refund deadlines in customer-friendly Indian Standard Time.
    for case in refund_data.get("refund_cases", []):
        for obligation in case.get("refund_obligations", []):

            deadline = obligation.get("expected_refund_by")

            if deadline:
                try:
                    deadline_dt = datetime.fromisoformat(
                        str(deadline).replace("Z", "+00:00")
                    )

                    if deadline_dt.tzinfo is None:
                        deadline_dt = deadline_dt.replace(
                            tzinfo=timezone.utc
                        )

                    obligation["expected_refund_by"] = (
                        deadline_dt.astimezone(
                            ZoneInfo("Asia/Kolkata")
                        ).strftime("%d %B %Y, %I:%M %p IST")
                    )

                except (ValueError, TypeError):
                    pass

    refund_context = json.dumps(
        refund_data,
        default=str,
        ensure_ascii=False
    )

    try:
        answer = generate_ai_response(
            question=request.question,
            policy_context=policy_context,
            refund_context=refund_context
        )
    except Exception:
        raise HTTPException(
            status_code=503,
            detail="The AI assistant is temporarily unavailable. Please try again."
        )

    return {
        "answer": answer,
        "policy_sources": [
            section["title"] for section in policy_sections
        ],
        "policy_notice": "This application uses a synthetic demonstration policy."
    }
