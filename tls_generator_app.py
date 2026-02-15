import re
import streamlit as st
from dataclasses import dataclass

st.set_page_config(page_title="ICP TLS Package Generator v1.0", layout="wide")

# -----------------------------
# Config
# -----------------------------
RED_FLAG_TERMS = [
    "office", "office space", "modular office", "workstation", "administrative",
    "container", "sustainment container", "accountability", "workflow",
    "personnel tracking", "coordination", "containment", "liner", "barrier",
    "utility", "infrastructure", "facility upgrade", "retrofit", "fixed-position",
    "environmental protection",
]

# Hard stops = do not generate output
HARD_STOP_TERMS = [
    "office", "office space", "modular office", "workstation",
    "container", "sustainment container",
    "accountability", "workflow", "personnel tracking",
    "containment", "liner", "barrier",
    "utility", "infrastructure", "facility upgrade", "retrofit",
    "fixed-position", "environmental protection",
]

HIGH_RISK_CATEGORIES = {
    "office/workspace",
    "container/packaging",
    "admin/workflow/accountability",
    "environmental containment",
    "facility/infrastructure",
    "utility support (generic)",
}

SAFE_LANE_CATEGORIES = {
    "dive",
    "lighting",
    "communications",
    "ruggedized computing",
    "fire training",
    "shelter",
    "equipment staging",
    "maintenance support equipment",
}

# Phrases that are too vague unless paired with a clear operational domain anchor
GENERIC_ANCHOR_PHRASES = [
    "mission readiness", "operational efficiency", "logistics support",
    "sustainment activities", "operational activities", "mission readiness functions",
    "staging and organization", "readiness activities", "support operations",
    "mission execution", "operational efficiency",
]

# Words/phrases that prove a concrete operational domain (safe lanes)
DOMAIN_ANCHOR_WORDS = [
    # Dive / air
    "dive", "diving", "breathing air", "air compression", "compressor", "filtration",
    "high-pressure", "pressure testing",
    # Lighting
    "lighting", "medical lighting", "task lighting",
    # Comms / computing
    "communications", "radio", "comms", "data", "network", "ruggedized", "mobile computing", "laptop",
    # Training
    "fire training", "fire-response", "training",
    # Shelter
    "shelter", "tent",
    # Maintenance / staging
    "maintenance", "repair", "tools", "equipment", "equipment staging", "staging",
]

# Title patterns that are too generic unless anchored to a domain word
GENERIC_TITLE_PATTERNS = [
    "support system", "operational system", "utility", "onsite support", "on-site support",
    "support package", "support suite", "readiness station", "work center",
]

# -----------------------------
# Data model
# -----------------------------
@dataclass
class Inputs:
    manufacturer: str
    part_number: str
    item_title: str
    category: str
    operational_anchor: str
    contains_categories: str
    portable: bool
    non_structural: bool
    needs_installation: bool
    taa: bool
    bom_single: bool

# -----------------------------
# Helpers
# -----------------------------
def normalize(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip())

def contains_any(text: str, terms: list[str]) -> list[str]:
    t = (text or "").lower()
    return sorted(set(term for term in terms if term in t))

def scan_red_flags(text: str):
    t = (text or "").lower()
    return sorted(set(term for term in RED_FLAG_TERMS if term in t))

def hard_stop_check(inp: Inputs):
    """
    Returns (blocked: bool, reasons: list[str])
    If blocked=True, do not generate TLS output (prevents override under pressure).
    """
    reasons = []

    title = (inp.item_title or "").lower()
    anchor = (inp.operational_anchor or "").lower().strip()
    contents = (inp.contains_categories or "").lower()
    category = (inp.category or "").lower()

    combined = " ".join([title, anchor, contents, category])

    # 1) Category is explicitly out-of-scope
    if category in HIGH_RISK_CATEGORIES:
        reasons.append(f"Selected category '{inp.category}' is historically out-of-scope for SOE TLS.")

    # 2) Out-of-scope trigger nouns appear anywhere
    hits = contains_any(combined, HARD_STOP_TERMS)
    if hits:
        reasons.append("Out-of-scope trigger term(s) detected: " + ", ".join(hits))

    # 3) Generic anchor without domain specificity
    generic_hit = contains_any(anchor, GENERIC_ANCHOR_PHRASES)
    has_domain = any(w in anchor for w in DOMAIN_ANCHOR_WORDS)
    if generic_hit and not has_domain:
        reasons.append(
            "Operational anchor is generic (e.g., mission readiness/operational efficiency) without a specific operational equipment/mission domain."
        )

    # 4) Title is generic/system-y without domain specificity
    title_generic = any(p in title for p in GENERIC_TITLE_PATTERNS)
    title_has_domain = any(w in title for w in DOMAIN_ANCHOR_WORDS)
    if title_generic and not title_has_domain:
        reasons.append(
            "Title appears generic (system/support/utility) without a clear operational equipment anchor (e.g., dive/comms/lighting/training/shelter/maintenance)."
        )

    # 5) “Storage only” drift: staging/storage without naming what it supports
    storage_only = any(w in anchor for w in ["storage", "organization", "staging"]) and not any(
        w in anchor for w in ["equipment", "tools", "maintenance", "dive", "communications", "lighting", "training", "shelter"]
    )
    if storage_only:
        reasons.append(
            "Anchor is storage/staging oriented without specifying what equipment it supports (risk of facilities classification)."
        )

    return (len(reasons) > 0), reasons

# -----------------------------
# Generators
# -----------------------------
def generate_column_h(inp: Inputs) -> str:
    # Do NOT sanitize killer words here; hard_stop_check should block instead.
    return normalize(inp.item_title)[:120]

def generate_column_i(inp: Inputs) -> str:
    p1 = f"This item consists of commercial {normalize(inp.category)} equipment used to support {normalize(inp.operational_anchor)}."
    p2 = f"The package contains {normalize(inp.contains_categories)} required to support mission execution and operational efficiency."
    p3 = "All components are commercial"
    if inp.portable:
        p3 += " and portable"
    if inp.taa:
        p3 += ", TAA compliant"
    p3 += ". No installation, construction, facility modification, or permanent structural integration is included."

    parts = [p1, p2, p3]

    if inp.bom_single:
        parts.append("This requirement shall be treated as a single Bill of Materials to ensure operational completeness of the system.")

    return "\n\n".join(parts)

def generate_column_r(inp: Inputs) -> str:
    if inp.bom_single:
        return "Treat as a single Bill of Materials to ensure operational completeness of the system."
    return ""

# -----------------------------
# Risk scoring (non-blocking)
# -----------------------------
def risk_score(inp: Inputs, full_text: str):
    score = 0
    reasons = []

    if inp.category.lower() in HIGH_RISK_CATEGORIES:
        score += 4
        reasons.append("Category historically out-of-scope.")

    if len((inp.operational_anchor or "").split()) < 4:
        score += 2
        reasons.append("Operational anchor too vague.")

    if inp.needs_installation:
        score += 2
        reasons.append("Installation should be separate line item.")

    hits = scan_red_flags(full_text)
    if hits:
        score += min(3, len(hits))
        reasons.append("Red-flag terms detected: " + ", ".join(hits))

    if not inp.portable:
        score += 1
        reasons.append("Not explicitly portable.")

    if not inp.non_structural:
        score += 1
        reasons.append("Not explicitly non-structural.")

    if score <= 2:
        level = "LOW"
    elif score <= 6:
        level = "MEDIUM"
    else:
        level = "HIGH"

    return score, level, reasons

# -----------------------------
# UI
# -----------------------------
st.title("🔒 ICP TLS Package Generator v1.0")

manufacturer = st.text_input("Manufacturer", "ICP")
part_number = st.text_input("Manufacturer Part Number")
item_title = st.text_input("Column H Title")

category = st.selectbox(
    "Category",
    [
        "equipment staging",
        "maintenance support equipment",
        "dive",
        "communications",
        "lighting",
        "ruggedized computing",
        "fire training",
        "shelter",
        "office/workspace",
        "container/packaging",
        "admin/workflow/accountability",
        "environmental containment",
        "facility/infrastructure",
        "utility support (generic)",
    ]
)

operational_anchor = st.text_input("Used to support ______")
contains_categories = st.text_area("General contents (no part numbers)")

portable = st.checkbox("Portable", True)
non_structural = st.checkbox("Non-structural", True)
needs_installation = st.checkbox("Requires installation")
taa = st.checkbox("TAA compliant", True)
bom_single = st.checkbox("Single BOM")

if st.button("Generate TLS Text"):
    inp = Inputs(
        manufacturer, part_number, item_title, category,
        operational_anchor, contains_categories,
        portable, non_structural, needs_installation, taa, bom_single
    )

    blocked, block_reasons = hard_stop_check(inp)

    if blocked:
        st.error("🚫 HARD STOP: Do not submit via SOE TLS based on current inputs.")
        st.markdown("### Why it was blocked")
        for r in block_reasons:
            st.write("- " + r)

        st.markdown("### What to do next")
        st.write("- Replace generic/admin/facilities language with a specific operational equipment anchor, OR")
        st.write("- Route this requirement to a different procurement vehicle (not SOE TLS).")

    else:
        col_h = generate_column_h(inp)
        col_i = generate_column_i(inp)
        col_r = generate_column_r(inp)
        score, level, reasons = risk_score(inp, col_h + col_i + col_r)

        st.subheader("Risk Level: " + level + f" (Score {score})")

        st.markdown("### Column H")
        st.code(col_h)

        st.markdown("### Column I")
        st.code(col_i)

        st.markdown("### Column R")
        st.code(col_r if col_r else "[none]")

        if reasons:
            st.markdown("### Flags")
            for r in reasons:
                st.write("- " + r)
        else:
            st.success("No flags detected.")
