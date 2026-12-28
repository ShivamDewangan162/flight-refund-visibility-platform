

# Demo Flight Refund Policy

Version: 1.0

Effective date: 28 December 2026



IMPORTANT:

This is a synthetic policy document created exclusively for

demonstration and testing of the Flight Refund Visibility MVP.



It is NOT an official MakeMyTrip policy, airline policy, or

representation of any real company's contractual obligations.



## 1. Refund eligibility



1. Refund eligibility must be established using the applicable

   booking, cancellation and fare-rule records.

2. The AI assistant must not independently determine eligibility.

3. If the available records do not establish eligibility, the

   case must be referred to a human operations employee.

4. Refund amounts must come from verified financial records.

   The AI must not calculate or promise a different amount.



## 2. Refund processing stages



The following stages describe the demonstration system:



- CANCELLATION_RECEIVED:

  Cancellation information has been received.



- ELIGIBILITY_VERIFIED:

  Refund eligibility has been checked and recorded.



- REFUND_PENDING_WITH_AIRLINE:

  The refund is awaiting action from the airline.



- AIRLINE_APPROVED:

  The airline has approved the refund.



- REFUND_TRANSFERRED_BY_AIRLINE:

  The airline has confirmed the transfer.



- MONEY_RECEIVED_BY_MMT:

  The refund funds have been recorded as received by MMT.



- PAYMENT_PROCESSING:

  The customer payout is being processed.



- PAYMENT_PROCESSED:

  The payment system has recorded successful processing.



- BANK_CREDIT_VERIFIED:

  Authoritative evidence confirms that the customer's

  bank account has been credited.



A payment processing status or transaction reference alone

must not be described as confirmed bank credit.



## 3. Refund timelines



1. The expected refund processing deadline must be obtained

   from the current verified refund deadline record.

2. The displayed deadline is an expected processing deadline.

   It is not a guarantee of the date on which the customer's

   bank account will be credited.

3. The AI must not invent processing timelines.

4. If no verified deadline is available, the AI must say so.



## 4. Payment reversals and discrepancies



1. A payment reversal requires reconciliation against the

   original payment transaction and its allocation.

2. A reversal must not automatically be treated as proof

   that the customer received or did not receive the remaining

   amount.

3. Recorded outstanding amounts must be distinguished from

   independently verified customer bank credit.

4. If payment records conflict or evidence is incomplete,

   the case must remain under investigation.

5. The AI must not independently resolve financial discrepancies.



## 5. Customer communication



1. Explain the current verified refund status in simple language.

2. Distinguish airline transfer, MMT fund receipt, customer

   payout processing and bank credit verification.

3. Communicate known delays transparently.

4. Do not promise a payment date without authoritative evidence.

5. Do not expose internal employee notes, transaction credentials

   or sensitive operational information.



## 6. Human escalation



Human intervention is required when:



- Refund eligibility cannot be established.

- Payment transactions conflict.

- A reversal requires financial reconciliation.

- Bank credit cannot be verified.

- The expected deadline has passed without confirmed completion.

- The customer requests an action that the system cannot verify

  or safely perform.



When escalating, provide the employee with the verified

booking information, refund status, relevant transaction

references, event history and reason for escalation.



## 7. AI assistant restrictions



The AI assistant may explain documented policy and verified

refund information.



It must not:



- Approve or reject refund eligibility.

- Change refund amounts.

- Initiate or reverse payments.

- Modify refund lifecycle status.

- Invent policy clauses or processing deadlines.

- Claim that bank credit occurred without authoritative evidence.



If the policy document does not contain sufficient evidence,

the assistant must explicitly state that the information is

not available and offer human assistance.
