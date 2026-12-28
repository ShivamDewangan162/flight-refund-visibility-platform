
import os
import requests
import pandas as pd
import streamlit as st

API_BASE_URL = os.getenv(
    "REFUND_API_URL",
    "http://127.0.0.1:8000"
).rstrip("/")

st.set_page_config(
    page_title="Refund Operations",
    page_icon="💳",
    layout="wide"
)


def api_get(path):
    response = requests.get(
        f"{API_BASE_URL}{path}",
        timeout=15
    )
    response.raise_for_status()
    return response.json()


def api_patch(path, payload):
    response = requests.patch(
        f"{API_BASE_URL}{path}",
        json=payload,
        timeout=15
    )
    response.raise_for_status()
    return response.json()


def show_table(data, columns=None):
    if not data:
        st.info("No records available.")
        return

    df = pd.DataFrame(data)

    if columns:
        available = [c for c in columns if c in df.columns]
        df = df[available]

    st.dataframe(
        df,
        use_container_width=True,
        hide_index=True
    )


st.title("Refund Operations Dashboard")
st.caption("Flight refund visibility and reconciliation workspace")

st.warning(
    "Prototype environment: operations endpoints currently use "
    "SYSTEM audit attribution and do not authenticate individual employees."
)

if st.button("Refresh dashboard"):
    st.rerun()

# Load reconciliation queue
try:
    queue_data = api_get("/operations/reconciliation")
    reconciliations = queue_data.get("reconciliations", [])

except requests.RequestException as exc:
    st.error(f"Unable to connect to the refund API: {exc}")
    st.stop()

# Queue summary
total = len(reconciliations)
reversal_count = sum(
    1 for item in reconciliations
    if item.get("reason_code") == "PARTIAL_PAYMENT_REVERSAL"
)
credit_count = sum(
    1 for item in reconciliations
    if item.get("reason_code") == "CUSTOMER_CREDIT_UNVERIFIED"
)

col1, col2, col3 = st.columns(3)

col1.metric("Pending reconciliations", total)
col2.metric("Payment reversals", reversal_count)
col3.metric("Unverified customer credits", credit_count)

st.divider()

st.subheader("Pending reconciliation queue")

if not reconciliations:
    st.success("There are no pending reconciliations.")

else:
    queue_rows = []

    for item in reconciliations:
        queue_rows.append({
            "Booking": item.get("booking_reference"),
            "Passenger obligation": item.get("obligation_reference"),
            "Reason": item.get("reason_code"),
            "Refund status": item.get("refund_status"),
            "Eligible amount": (
                f'{item.get("currency")} '
                f'{item.get("eligible_amount"):,.2f}'
                if item.get("eligible_amount") is not None
                else "Not available"
            ),
            "Expected by": item.get("expected_refund_by"),
        })

    show_table(queue_rows)

    options = {
        (
            f'{item["obligation_reference"]} | '
            f'{item["reason_code"]} | '
            f'{item["booking_reference"]}'
        ): item["reconciliation_id"]
        for item in reconciliations
    }

    selected_label = st.selectbox(
        "Select a reconciliation to investigate",
        list(options.keys())
    )

    selected_id = options[selected_label]

    st.divider()
    st.subheader("Investigation workspace")

    try:
        investigation = api_get(
            f"/operations/reconciliation/{selected_id}"
        )

    except requests.RequestException as exc:
        st.error(f"Unable to load investigation: {exc}")
        st.stop()

    reconciliation = investigation["reconciliation"]

    # Reconciliation overview
    st.markdown("#### Case overview")

    c1, c2, c3 = st.columns(3)

    c1.metric(
        "Booking reference",
        reconciliation.get("booking_reference", "N/A")
    )
    c2.metric(
        "Obligation",
        reconciliation.get("obligation_reference", "N/A")
    )
    c3.metric(
        "Refund lifecycle",
        reconciliation.get("lifecycle_status", "N/A")
    )

    st.write("**Reason:**", reconciliation.get("reason_code"))
    st.write("**Description:**", reconciliation.get("description"))
    st.write("**Reconciliation status:**", reconciliation.get("reconciliation_status"))

    # Financial history
    with st.expander("Financial revision history", expanded=True):
        financial_records = investigation.get("financial_history", [])

        financial_rows = []

        for record in financial_records:
            financial_rows.append({
                "Revision": record.get("revision_number"),
                "Currency": record.get("currency"),
                "Original amount": record.get("original_amount"),
                "Deductions": record.get("deduction_amount"),
                "Eligible amount": record.get("eligible_amount"),
                "Recorded outstanding": record.get("outstanding_amount"),
                "Current revision": record.get("is_current"),
                "Reason": record.get("revision_reason"),
            })

        show_table(financial_rows)

        st.caption(
            "Recorded outstanding amounts are financial-record values, "
            "not independent confirmation of customer bank credit."
        )

    # Payment transactions
    with st.expander("Payment transactions and allocations", expanded=True):
        transaction_rows = []

        for transaction in investigation.get("payment_transactions", []):
            transaction_rows.append({
                "Reference": transaction.get("transaction_reference"),
                "Type": transaction.get("transaction_type"),
                "Status": transaction.get("transaction_status"),
                "Transaction amount": transaction.get("transaction_amount"),
                "Allocated amount": transaction.get("allocated_amount"),
                "Original transaction": transaction.get(
                    "original_transaction_reference"
                ),
                "Original allocation reference": transaction.get(
                    "original_allocation_transaction_reference"
                ),
                "Original allocation ID": transaction.get(
                    "original_allocation_id"
                ),
            })

        show_table(transaction_rows)

    # Refund events
    with st.expander("Refund event history"):
        event_rows = []

        for event in investigation.get("refund_events", []):
            event_rows.append({
                "Event type": event.get("event_type"),
                "Source": event.get("source_system"),
                "Event time": event.get("event_timestamp"),
                "Received at": event.get("received_at"),
                "Processing status": event.get("processing_status"),
                "Processing error": event.get("processing_error"),
            })

        show_table(event_rows)

    # Lifecycle status history
    with st.expander("Refund lifecycle history"):
        status_rows = []

        for event in investigation.get("status_history", []):
            status_rows.append({
                "Previous status": event.get("previous_status"),
                "New status": event.get("new_status"),
                "Source": event.get("source"),
                "Reason": event.get("reason"),
                "Event time": event.get("event_timestamp"),
                "Recorded at": event.get("recorded_at"),
            })

        show_table(status_rows)

    # Fund custody
    with st.expander("Fund custody history"):
        custody_rows = []

        for record in investigation.get("fund_custody_history", []):
            custody_rows.append({
                "Fund holder": record.get("fund_holder"),
                "Source system": record.get("source_system"),
                "Verified at": record.get("verified_at"),
                "Current record": record.get("is_current"),
            })

        show_table(custody_rows)

    # Resolution form
    st.divider()
    st.subheader("Record investigation outcome")

    st.info(
        "Only resolve a discrepancy after reviewing authoritative "
        "supporting evidence. A resolution does not itself prove bank credit."
    )

    with st.form("reconciliation_resolution_form"):

        resolution_status = st.selectbox(
            "Investigation outcome",
            ["RECONCILED", "RECONCILIATION_FAILED"],
            format_func=lambda value: (
                "Reconciled — evidence confirms consistency"
                if value == "RECONCILED"
                else "Reconciliation failed — discrepancy remains unresolved"
            )
        )

        resolution_note = st.text_area(
            "Investigation notes",
            placeholder=(
                "Describe the evidence reviewed, findings and "
                "reason for this outcome."
            ),
            max_chars=2000
        )

        evidence_confirmed = st.checkbox(
            "I have reviewed the supporting evidence and confirm this outcome."
        )

        submitted = st.form_submit_button(
            "Submit reconciliation outcome",
            type="primary"
        )

        if submitted:

            if len(resolution_note.strip()) < 20:
                st.error("Please enter at least 20 characters in the investigation notes.")

            elif not evidence_confirmed:
                st.error("Please confirm that you have reviewed the supporting evidence.")

            else:
                try:
                    result = api_patch(
                        f"/operations/reconciliation/{selected_id}/resolve",
                        {
                            "resolution_status": resolution_status,
                            "resolution_note": resolution_note.strip()
                        }
                    )

                    st.success(result.get("message", "Outcome recorded."))
                    st.rerun()

                except requests.HTTPError as exc:
                    st.error(
                        f"Resolution request failed: {exc.response.text}"
                    )

                except requests.RequestException as exc:
                    st.error(f"Unable to submit resolution: {exc}")
