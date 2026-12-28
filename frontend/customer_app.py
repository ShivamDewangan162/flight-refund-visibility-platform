
import requests
import streamlit as st
from datetime import datetime
from zoneinfo import ZoneInfo

API_BASE_URL = "http://127.0.0.1:8000"

st.set_page_config(
    page_title="Flight Refund Tracker",
    page_icon="✈️",
    layout="centered"
)

if "customer_token" not in st.session_state:
    st.session_state.customer_token = None

if "verification_id" not in st.session_state:
    st.session_state.verification_id = None

if "otp_requested" not in st.session_state:
    st.session_state.otp_requested = False


def api_post(path, payload):
    response = requests.post(
        f"{API_BASE_URL}{path}",
        json=payload,
        timeout=15
    )
    response.raise_for_status()
    return response.json()


def api_get(path, token):
    response = requests.get(
        f"{API_BASE_URL}{path}",
        headers={"Authorization": f"Bearer {token}"},
        timeout=15
    )
    response.raise_for_status()
    return response.json()

def api_post_authenticated(path, payload, token):
    response = requests.post(
        f"{API_BASE_URL}{path}",
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
        timeout=60
    )
    response.raise_for_status()
    return response.json()

def format_amount(amount, currency):
    if amount is None:
        return "Not available"
    return f"{currency} {amount:,.2f}"


def format_date(value):
    if not value:
        return "Not available"

    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return dt.astimezone(
        ZoneInfo("Asia/Kolkata")
    ).strftime("%d %B %Y")


st.title("✈️ Flight Refund Tracker")
st.caption("Track your refund without having to chase it.")

# STEP 1: Booking verification
if not st.session_state.customer_token:

    st.subheader("Verify your booking")

    st.write(
        "Enter your booking reference and the registered email "
        "address or mobile number."
    )

    with st.form("otp_request_form"):

        booking_reference = st.text_input(
            "Booking reference",
            placeholder="Enter your booking reference"
        )

        contact = st.text_input(
            "Registered email or mobile number",
            placeholder="Enter registered contact"
        )

        submitted = st.form_submit_button(
            "Send verification code",
            type="primary"
        )

        if submitted:

            if not booking_reference.strip() or not contact.strip():
                st.error("Please enter both fields.")

            else:
                try:
                    result = api_post(
                        "/customer/auth/request-otp",
                        {
                            "booking_reference": booking_reference.strip(),
                            "contact": contact.strip()
                        }
                    )

                    st.session_state.verification_id = result[
                        "verification_id"
                    ]

                    st.session_state.otp_requested = True

                    st.success(
                        "Verification code generated. "
                        "Check your registered contact."
                    )

                    if result.get("delivery_method") == "DEMO_CONSOLE":
                        st.info(
                            "Demo mode: the OTP is printed in the "
                            "FastAPI terminal. It is not sent by SMS/email."
                        )

                except requests.HTTPError as exc:
                    st.error(
                        f"Verification request failed: {exc.response.text}"
                    )

                except requests.RequestException as exc:
                    st.error(f"Unable to contact server: {exc}")

    # STEP 2: OTP verification
    if st.session_state.otp_requested:

        st.divider()
        st.subheader("Enter verification code")

        with st.form("otp_verify_form"):

            otp = st.text_input(
                "Six-digit OTP",
                max_chars=6,
                type="password"
            )

            verify_submitted = st.form_submit_button(
                "Verify and continue",
                type="primary"
            )

            if verify_submitted:

                try:
                    result = api_post(
                        "/customer/auth/verify-otp",
                        {
                            "verification_id": st.session_state.verification_id,
                            "otp": otp.strip()
                        }
                    )

                    st.session_state.customer_token = result[
                        "session_token"
                    ]

                    st.session_state.otp_requested = False
                    st.session_state.verification_id = None

                    st.rerun()

                except requests.HTTPError as exc:
                    st.error(
                        f"OTP verification failed: {exc.response.text}"
                    )

                except requests.RequestException as exc:
                    st.error(f"Unable to contact server: {exc}")


# STEP 3: Customer refund dashboard
else:

    st.success("Your booking is verified.")

    try:
        refund_data = api_get(
            "/customer/refunds",
            st.session_state.customer_token
        )

    except requests.HTTPError as exc:

        if exc.response.status_code == 401:
            st.session_state.customer_token = None
            st.error("Your session has expired. Please verify again.")
            st.rerun()

        st.error(f"Unable to retrieve refunds: {exc.response.text}")
        st.stop()

    except requests.RequestException as exc:
        st.error(f"Unable to contact server: {exc}")
        st.stop()

    st.subheader("Your refund summary")

    st.metric(
        "Refund cases",
        refund_data.get("total_cases", 0)
    )

    refund_cases = refund_data.get("refund_cases", [])

    if not refund_cases:
        st.info("No refund cases were found for this booking.")

    for case in refund_cases:

        with st.container(border=True):

            st.markdown(
                f"### Booking {case.get('booking_reference')}"
            )

            st.caption(
                f"Case reference: {case.get('case_reference')}"
            )

            st.write(
                f"Case status: **{case.get('case_status')}**"
            )

            for obligation in case.get("refund_obligations", []):

                st.divider()

                st.markdown(
                    f"#### Passenger refund: "
                    f"{obligation.get('obligation_reference')}"
                )

                status = obligation.get("refund_status", "UNKNOWN")

                st.write(f"**Refund status:** {status}")

                st.write(
                    "**Eligible refund amount:** "
                    + format_amount(
                        obligation.get("eligible_refund_amount"),
                        obligation.get("currency", "INR")
                    )
                )

                st.write(
                    "**Recorded outstanding amount:** "
                    + format_amount(
                        obligation.get("outstanding_refund_amount"),
                        obligation.get("currency", "INR")
                    )
                )

                expected_date = obligation.get("expected_refund_by")

                if expected_date:
                    st.info(
                        "Expected refund processing by "
                        + format_date(expected_date)
                        + ". This is not a guarantee of bank credit."
                    )

                reconciliation = obligation.get("reconciliation", {})

                if reconciliation.get("required"):
                    st.warning(
                        reconciliation.get(
                            "customer_message",
                            "We are reviewing your refund."
                        )
                    )

                else:
                    st.success(
                        "No pending reconciliation has been reported."
                    )

    st.divider()

    st.subheader("Ask about your refund")

    st.caption(
        "Ask questions about your refund status, processing stages, "
        "or the refund policy. Answers use a synthetic demonstration policy."
    )

    customer_question = st.text_input(
        "Your question",
        placeholder="Why has my refund not reached my bank account?",
        key="customer_ai_question"
    )

    if st.button("Ask assistant", type="primary"):

        if not customer_question.strip():
            st.warning("Please enter a question.")

        else:
            with st.spinner("Checking your refund information..."):

                try:
                    ai_result = api_post_authenticated(
                        "/customer/assistant/ask",
                        {"question": customer_question.strip()},
                        st.session_state.customer_token
                    )

                    st.markdown("**Assistant's response**")
                    st.write(ai_result.get("answer", ""))

                    sources = ai_result.get("policy_sources", [])

                    if sources:
                        st.caption(
                            "Policy sections referenced: "
                            + ", ".join(sources)
                        )

                    st.caption(ai_result.get("policy_notice", ""))

                except requests.HTTPError as exc:
                    st.error(
                        f"Assistant request failed: {exc.response.text}"
                    )

                except requests.RequestException as exc:
                    st.error(
                        f"Unable to contact the assistant: {exc}"
                    )

    st.divider()

    if st.button("Refresh refund status"):
        st.rerun()

    if st.button("Sign out"):
        st.session_state.customer_token = None
        st.session_state.verification_id = None
        st.session_state.otp_requested = False
        st.rerun()
