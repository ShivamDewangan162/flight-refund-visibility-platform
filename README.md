# Flight Refund Visibility & AI-Assisted Exception Management Platform

[🚀 Live Demo]( [ADD LIVE DEMO URL] )

An end-to-end product prototype designed to bring transparency, self-service tracking and operational accountability to airline refund journeys.

## Problem

Airline refunds involve multiple entities, fragmented payment flows and unclear timelines. Customers often cannot determine whether an airline has approved a refund, whether the booking platform has received the funds, or when the money will reach their bank.

**Product Vision:** Make flight refunds transparent, accountable and proactive so customers never have to chase their money.

## Core Capabilities

**1. Customer Refund Tracking**
- Passenger-level refund status and payout breakdown.
- Outstanding balance and expected credit deadlines.
- Demo customer login through OTP verification.
- Clear messaging when payment or reconciliation proof is pending.

**2. Operations & Exception Management**
- Centralized reconciliation and exception queue.
- Financial tracking across airline inflows, customer payouts and payment reversals.
- Refund event audit trail and fund custody visibility.
- Exception resolution workflows and working-hours SLA monitoring.

**3. Nine-Stage Refund Lifecycle**

Tracks refunds through nine deterministic stages:

1. `CANCELLATION_RECEIVED`
2. `ELIGIBILITY_VERIFIED`
3. `REFUND_PENDING_WITH_AIRLINE`
4. `AIRLINE_APPROVED`
5. `REFUND_TRANSFERRED_BY_AIRLINE`
6. `MONEY_RECEIVED_BY_MMT`
7. `PAYMENT_PROCESSING`
8. `PAYMENT_PROCESSED`
9. `BANK_CREDIT_VERIFIED`

Payment reversals are modelled separately as exception events.

**4. AI-Assisted Customer Support**
- Gemini-powered assistant using policy retrieval and customer refund records.
- Guardrails against fabricated deadlines, unsupported payment promises and unauthorized refund approvals.

## North Star Metric

**On-Time Zero-Contact Refund Completion Rate**

Percentage of eligible refunds settled before their SLA deadline without inbound customer support contact, supported by a valid payout reference and no subsequent payment reversal.

## System Architecture

```mermaid
flowchart TD
    A[Customer] --> B[Streamlit Customer App]
    B --> C[FastAPI Backend]
    C --> D[Authentication]
    C --> E[Refund & Operations Engine]
    C --> F[AI Assistant - Gemini]
    E --> G[Reconciliation & Exception Management]
    E --> H[SLA Monitoring]
    F --> I[Policy Retrieval]
    D --> J[(PostgreSQL)]
    E --> J
    F --> J
    K[Flyway Migrations] --> J
```

## Tech Stack

Python · Streamlit · FastAPI · PostgreSQL · Gemini API · RAG · Flyway

## Scope & Limitations

Independent functional prototype using simulated booking, payment and refund records. Airline, banking and payment-gateway integrations are not live.
