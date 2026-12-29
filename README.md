# Flight Refund Visibility & AI-Assisted Exception Management

An independent product prototype exploring how flight refund journeys can become more transparent, accountable and easier to manage for both customers and operations teams.

**Repository:** [GitHub](https://github.com/ShivamDewangan162/flight-refund-visibility-platform)

---

## 1. Problem Statement

Flight refunds involve multiple entities, payment flows and operational handoffs. Customers often lack visibility into whether an airline has approved a refund, whether the booking platform has received the funds, and when the money is expected to reach their bank account.

This creates two problems:

- **Customer experience:** Unclear refund statuses, uncertain timelines and repeated support follow-ups.
- **Operations:** Fragmented financial information, payment discrepancies and manual reconciliation.

## 2. Product Vision

Make flight refunds transparent, accountable and proactive so customers do not have to chase their money.

The prototype explores a unified refund visibility and exception-management workflow connecting customer-facing tracking with internal operations.

## 3. Application Walkthrough

### Customer Experience

Customers verify their booking through a demo OTP flow and access passenger-level refund information.

The interface communicates:
- Refund lifecycle status.
- Eligible and outstanding refund amounts.
- Expected processing dates.
- Pending reconciliation messages.
- AI-assisted answers about refund status and policy.

### Operations Experience

The operations dashboard provides a centralized reconciliation queue and an investigation workspace.

It supports:
- Identification of pending reconciliation cases.
- Detection of payment reversals and unverified customer credits.
- Financial revision and payment transaction history.
- Refund event, lifecycle and fund custody history.
- Recording investigation outcomes with mandatory supporting notes.

### Screenshots

**1. Operations Dashboard**

![Refund Operations Dashboard](screenshots/01_operations_dashboard.webp)

**2. Reconciliation Investigation Workspace**

![Investigation Workspace](screenshots/02_investigation_workspace.webp)

**3. Investigation Resolution Workflow**

![Resolution Workflow](screenshots/03_resolution_workflow.webp)

**4. AI-Assisted Customer Support**

![Customer AI Assistant](screenshots/04_customer_ai_assistant.webp)

![Reconciliation Evidence](screenshots/05_reconciliation_evidence.webp)

**5. Investigation workspace showing financial revisions, payment allocations, refund events and fund custody records.**

![Reconciliation Resolved](screenshots/06_reconciliation_resolved.webp)

**6. Operations dashboard after recording the investigation outcome, showing zero pending reconciliations.**

---

## 4. Refund Lifecycle

The platform models refunds through nine deterministic stages:

1. `CANCELLATION_RECEIVED`
2. `ELIGIBILITY_VERIFIED`
3. `REFUND_PENDING_WITH_AIRLINE`
4. `AIRLINE_APPROVED`
5. `REFUND_TRANSFERRED_BY_AIRLINE`
6. `MONEY_RECEIVED_BY_MMT`
7. `PAYMENT_PROCESSING`
8. `PAYMENT_PROCESSED`
9. `BANK_CREDIT_VERIFIED`

Payment reversals are modelled separately as exception events rather than ordinary lifecycle transitions.

## 5. System Architecture

```mermaid
flowchart TD
    A[Customer Streamlit App] --> C[FastAPI Backend]
    B[Operations Streamlit App] --> C
    C --> D[Customer APIs]
    C --> E[Refund & Operations APIs]
    C --> F[AI Assistant]
    D --> G[(PostgreSQL)]
    E --> G
    F --> H[Policy Retrieval]
    F --> I[Gemini API]
    H --> J[Demo Refund Policy]
    K[Flyway Migrations] --> G
```

The architecture separates customer interactions, operational workflows, business logic and persistent refund records.

## 6. Key Product Decisions

**1. Separate refund lifecycle from payment exceptions**

Payment reversals and reconciliation discrepancies are tracked independently rather than being treated as ordinary refund status changes.

**2. Distinguish payment processing from bank credit**

A payment being processed or recorded by the platform does not independently establish that the customer's bank account has been credited.

**3. Preserve financial history**

Financial revisions, payment transactions and their allocations are retained to support reconciliation and investigation.

**4. Require evidence before resolution**

Operations users must provide investigation notes and confirm that supporting evidence has been reviewed before submitting an outcome.

**5. Use AI with defined boundaries**

The customer assistant combines policy retrieval with refund records. It is designed to avoid fabricated deadlines, unsupported payment promises and unauthorized refund approvals.

## 7. Product Success Metric

**North Star Metric: On-Time Zero-Contact Refund Completion Rate**

The percentage of eligible refunds settled before their SLA deadline without inbound customer support contact, supported by a valid payout reference and no subsequent payment reversal.

This metric connects operational reliability with the customer experience rather than measuring refund processing activity alone.

## 8. Technology Stack

| Layer | Technology |
|---|---|
| Frontend | Streamlit |
| Backend | Python, FastAPI |
| Database | PostgreSQL |
| ORM | SQLAlchemy |
| Migrations | Flyway |
| AI | Gemini API |
| Retrieval | Policy-based RAG |
| Testing | Pytest |
| Containerization | Docker Compose |

## 9. Run Locally

### Prerequisites

- Python
- Docker Desktop
- Git
- Gemini API key (for AI assistant functionality)

### Step 1: Clone the repository

```bash
git clone https://github.com/ShivamDewangan162/flight-refund-visibility-platform.git
cd flight-refund-visibility-platform
```

### Step 2: Start PostgreSQL

```bash
docker compose up -d db
```

### Step 3: Run database migrations

```bash
docker compose --profile tools run --rm migrate
```

### Step 4: Configure backend environment

Copy `backend/.env.example` to `backend/.env`.

Configure the database connection and Gemini API key:

```env
DATABASE_URL=postgresql+psycopg://refund_app:YOUR_PASSWORD@localhost:5432/refund_mvp
OTP_DEMO_MODE=true
GEMINI_API_KEY=your_gemini_api_key
```

Use the same database credentials configured for your local PostgreSQL container.

### Step 5: Install dependencies

```bash
pip install -r requirements.txt
```

### Step 6: Start the backend

```bash
cd backend
uvicorn app.main:app --reload
```

API documentation:

`http://127.0.0.1:8000/docs`

### Step 7: Start the customer application

Open another terminal in the repository root:

```bash
streamlit run frontend/customer_app.py
```

### Step 8: Start the operations dashboard

Open another terminal in the repository root:

```bash
streamlit run frontend/app.py
```

The two Streamlit applications will use separate local ports.

---

## 10. Scope & Limitations

This is an independent functional prototype using synthetic booking, refund and payment records.

The following are outside the current implementation:

- Live airline, banking and payment-gateway integrations.
- Real SMS or email OTP delivery.
- Production employee authentication and role-based access control.
- Independent verification of actual customer bank credit.
- Production-scale infrastructure and monitoring.

The operations interface explicitly identifies its use of system-level audit attribution rather than individual employee authentication.

The prototype demonstrates product workflows and system behaviour, not a production-ready refund platform.

---

**Project focus:** Customer transparency, refund lifecycle visibility, financial reconciliation and exception management.
