
import re
from pathlib import Path

POLICY_PATH = (
    Path(__file__).resolve().parents[2]
    / "policy_docs"
    / "Demo_Flight_Refund_Policy_v1.0.md"
)

STOP_WORDS = {
    "the", "is", "a", "an", "and", "or", "to",
    "of", "in", "on", "for", "my", "me", "i",
    "what", "why", "when", "how", "does", "do",
    "can", "will", "has", "have", "been", "it",
    "was", "were", "with", "this", "that",
    "refund", "customer", "flight"
}

SYNONYMS = {
    "reversed": "reversal",
    "reverse": "reversal",
    "reversals": "reversal",
    "delayed": "delay",
    "delays": "delay",
    "credited": "credit",
    "crediting": "credit",
    "receiving": "receive",
    "payments": "payment",
}

# Maps customer intents to relevant policy sections.
INTENT_RULES = {
    "bank_credit": {
        "keywords": [
            "bank", "credit", "credited", "account",
            "deposit", "bank transfer", "reached my bank",
            "bank account"
        ],
        "sections": [
            "2. Refund processing stages",
            "3. Refund timelines"
        ]
    },
    "processing_stage": {
        "keywords": [
            "money received by mmt", "received by mmt",
            "payment processing", "airline approved",
            "refund status", "processing stage",
            "what does", "status mean"
        ],
        "sections": [
            "2. Refund processing stages"
        ]
    },
    "timeline": {
        "keywords": [
            "when", "how long", "deadline", "timeline",
            "expected date", "overdue", "late",
            "delay", "delayed", "waiting"
        ],
        "sections": [
            "3. Refund timelines"
        ]
    },
    "reversal": {
        "keywords": [
            "reversed", "reversal", "reverse",
            "adjustment", "adjusted", "payment adjustment",
            "payment adjusted", "partial payment",
            "deducted", "deduction"
        ],
        "sections": [
            "4. Payment reversals and discrepancies",
            "6. Human escalation"
        ]
    },
    "discrepancy": {
        "keywords": [
            "discrepancy", "mismatch", "incorrect amount",
            "wrong amount", "amount difference",
            "amount different", "refund amount different",
            "different", "difference",
            "adjustment", "does not match"
        ],
        "sections": [
            "4. Payment reversals and discrepancies",
            "6. Human escalation"
        ]
    },
    "human_support": {
        "keywords": [
            "human", "agent", "representative",
            "speak", "talk", "support", "person",
            "contact someone", "escalate",
            "what should i do", "what do i do",
            "next step", "how to resolve",
            "who can help"
        ],
        "sections": [
            "6. Human escalation"
        ]
    },
    "eligibility": {
        "keywords": [
            "eligible", "eligibility", "qualify",
            "entitled", "cancellation", "cancelled",
            "canceled"
        ],
        "sections": [
            "1. Refund eligibility"
        ]
    },
    "communication": {
        "keywords": [
            "update", "updates", "notification",
            "notify", "communication", "inform",
            "message"
        ],
        "sections": [
            "5. Customer communication"
        ]
    }
}


def load_policy_sections():

    if not POLICY_PATH.exists():
        raise FileNotFoundError(
            f"Policy document not found: {POLICY_PATH}"
        )

    content = POLICY_PATH.read_text(encoding="utf-8")

    sections = re.split(
        r"(?=^## )",
        content,
        flags=re.MULTILINE
    )

    policy_sections = []

    for section in sections:

        section = section.strip()

        if not section:
            continue

        lines = section.splitlines()

        heading = next(
            (
                line.strip()
                for line in lines
                if line.strip().startswith("## ")
            ),
            None
        )

        if heading is None:
            continue

        title = heading.replace("## ", "", 1).strip()

        policy_sections.append({
            "title": title,
            "content": section
        })

    return policy_sections


def retrieve_policy_sections(question: str, top_k: int = 3):

    sections = load_policy_sections()
    question_lower = question.lower()

    # First identify the customer's likely intent.
    matched_sections = {}

    for intent in INTENT_RULES.values():

        if any(
            keyword in question_lower
            for keyword in intent["keywords"]
        ):

            for title in intent["sections"]:
                matched_sections[title] = (
                    matched_sections.get(title, 0) + 10
                )

    # If an intent is identified, retrieve only its mapped sections.
    if matched_sections:

        results = []

        for section in sections:

            if section["title"] in matched_sections:
                results.append({
                    "title": section["title"],
                    "content": section["content"],
                    "score": matched_sections[section["title"]]
                })

        results.sort(
            key=lambda item: item["score"],
            reverse=True
        )

        return results[:max(1, top_k)]

    # Fallback: keyword matching for questions without a known intent.
    query_terms = {
        word for word in re.findall(
            r"[a-zA-Z0-9_]+",
            question_lower
        )
        if word not in STOP_WORDS and len(word) > 2
    }

    normalized_terms = {
        SYNONYMS.get(term, term)
        for term in query_terms
    }

    if not normalized_terms:
        return []

    scored_sections = []

    for section in sections:

        title = section["title"].lower()
        content = section["content"].lower()

        score = 0

        for term in normalized_terms:

            if term in title:
                score += 5

            elif term in content:
                score += 2

        if score > 0:
            scored_sections.append({
                "title": section["title"],
                "content": section["content"],
                "score": score
            })

    scored_sections.sort(
        key=lambda item: item["score"],
        reverse=True
    )

    return scored_sections[:max(1, top_k)]
