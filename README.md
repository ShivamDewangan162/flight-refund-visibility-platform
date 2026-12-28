# \# Flight Refund Visibility \& AI-Assisted Exception Management Platform

#

# An end-to-end product prototype for improving flight refund transparency, customer self-service and operational exception management.

#

# \## Overview

#

# Flight refunds often involve multiple parties, fragmented payment information and uncertain timelines. Customers may not know whether an airline has approved a refund, whether the travel platform has received the funds, or whether a payout has actually been processed.

#

# This creates repeated customer follow-ups, operational workload and difficulty identifying cases that need intervention.

#

# This project explores how a flight-booking platform can provide a more transparent refund journey through verified status tracking, financial reconciliation, deadline monitoring and AI-assisted customer support.

#

# \*\*Product vision:\*\* Make flight refunds transparent, accountable and proactive, so customers don't have to chase their money.

#

# \## Product capabilities

#

# \### 1. Customer refund tracking

#

# \- Passenger-level refund visibility within a booking.

# \- Refund lifecycle and eligible refund amount.

# \- Recorded outstanding amount and expected processing deadline.

# \- Customer authentication through an OTP-based demo flow.

# \- Clear messaging when payment or reconciliation evidence is incomplete.

#

# \### 2. Operations and exception management

#

# \- Centralised reconciliation queue for cases requiring investigation.

# \- Financial investigation across airline inflows, customer payouts and payment reversals.

# \- Visibility into refund events, status history and fund custody.

# \- Exception creation, assignment and resolution workflows.

# \- SLA-based monitoring and escalation task generation.

#

# \### 3. Refund lifecycle and deadline monitoring

#

# The prototype defines a nine-stage refund lifecycle:

#

# 1\. CANCELLATION\_RECEIVED

# 2\. ELIGIBILITY\_VERIFIED

# 3\. REFUND\_PENDING\_WITH\_AIRLINE

# 4\. AIRLINE\_APPROVED

# 5\. REFUND\_TRANSFERRED\_BY\_AIRLINE

# 6\. MONEY\_RECEIVED\_BY\_MMT

# 7\. PAYMENT\_PROCESSING

# 8\. PAYMENT\_PROCESSED

# 9\. BANK\_CREDIT\_VERIFIED

#

# Payment reversals are handled as exception events rather than as a normal lifecycle stage.

#

# The backend includes working-hours-aware SLA calculation, scheduled monitoring and escalation task creation.

#

# \### 4. AI-assisted customer support

#

# \- Gemini-powered conversational assistant.

# \- Intent-first retrieval from a demonstration refund policy.

# \- Customer-specific refund context supplied to the model.

# \- Responses grounded in available refund and policy information.

# \- Guardrails against unsupported payment claims, invented deadlines and unauthorised refund actions.

#

# The assistant is designed to explain verified information, not independently approve or process refunds.

#

# \## Product metric

#

# \*\*North Star: On-Time Zero-Contact Refund Completion Rate\*\*

#

# Measures the percentage of eligible refund cases completed by their deadline without inbound refund-related customer contact.

#

# A case counts as completed only when payment processing is authoritatively confirmed with a valid transaction reference, it is completed by the deadline, there has been no inbound refund-related contact, and no subsequent payment reversal invalidates the completion.

#

# This metric connects operational performance with customer experience rather than measuring chatbot usage alone.

#

# \## System architecture

#

# ```text

# &#x20;                 CUSTOMER

# &#x20;                    |

# &#x20;         Customer Streamlit App

# &#x20;                    |

# &#x20;             FastAPI Backend

# &#x20;                    |

# &#x20;       +------------+-------------+

# &#x20;       |            |             |

# &#x20;  Customer       Refund \&       AI Assistant

# &#x20;  Authentication Operations     Gemini API

# &#x20;       |            |             |

# &#x20;       |       Reconciliation   Policy Retrieval

# &#x20;       |       Exception        Demo Policy

# &#x20;       |       SLA Monitoring

# &#x20;       |            |

# &#x20;       +------------+-------------+

# &#x20;                    |

# &#x20;                PostgreSQL

# &#x20;                    |

# &#x20;            Flyway Migrations
