Flight Refund Visibility & AI-Assisted Exception Management Platform

An end-to-end product prototype designed to bring transparency, self-service tracking, and operational exception handling to airline refund journeys.

Overview

Airline refunds span multiple entities, fragmented payment rails, and unclear timelines. Travelers often struggle to verify whether the airline approved a payout, whether the booking platform received the funds, or when money will reach their bank—driving repeat support contacts and manual ops workload.
Product Vision: Make flight refunds transparent, accountable, and proactive so customers never have to chase their money.

Core Capabilities


1. Customer Refund Tracking

• Passenger-level refund status and eligible payout breakdown per booking.
• Outstanding balance visibility and expected credit deadlines.
• Demo customer login via OTP verification flow.
• Clear fallback messaging whenever payment or reconciliation proof is pending.

2. Operations & Exception Management

• Centralized reconciliation queue for flagged refund cases.
• Financial tracking across airline inflows, traveler payouts, and payment reversals.
• Full audit log of refund events, state transitions, and fund custody.
• Exception creation, routing, and resolution workflows with working-hours SLA alerts.

3. Nine-Stage Refund Lifecycle & SLA Monitoring

The platform tracks refunds across nine deterministic stages (with payment reversals modeled separately as exception events):
1. CANCELLATION_RECEIVED
2. ELIGIBILITY_VERIFIED
3. REFUND_PENDING_WITH_AIRLINE
4. AIRLINE_APPROVED
5. REFUND_TRANSFERRED_BY_AIRLINE
6. MONEY_RECEIVED_BY_MMT
7. PAYMENT_PROCESSING
8. PAYMENT_PROCESSED
9. BANK_CREDIT_VERIFIED

4. AI-Assisted Customer Support

• Gemini-powered assistant combining policy retrieval with live, verified customer refund records.
• Strict guardrails preventing fabricated deadlines, unsupported payment promises, or unauthorized refund approvals.

North Star Metric

On-Time Zero-Contact Refund Completion Rate: Percentage of eligible refunds settled before their SLA deadline without any inbound customer support contact, confirmed via a valid payout reference and zero subsequent payment reversals.

System Architecture

text
                  CUSTOMER
                     |
          Customer Streamlit App
                     |
              FastAPI Backend
                     |
        +------------+-------------+

        |            |             |
   Customer       Refund &       AI Assistant
   Authentication Operations     Gemini API

        |            |             |
        |       Reconciliation   Policy Retrieval
        |       Exception        Demo Policy
        |       SLA Monitoring

        |            |
        +------------+-------------+
                     |
                 PostgreSQL
                     |
             Flyway Migrations
Use code with caution.
