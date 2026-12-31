import html
import os
from datetime import datetime

import pandas as pd
import plotly.express as px
import streamlit as st

from modules.analytics import compute_kpis, get_sharing_summary, group_counts
from modules.consent_engine import enrich_consent_risk, get_expiring_consent
from modules.data_manager import (
    DATA_PATH,
    VALID_CONSENT_STATUSES,
    VALID_RECORD_STATUSES,
    VALID_SENSITIVITY_LEVELS,
    VALID_SHARING_CATEGORIES,
    add_record,
    load_data,
    update_record,
)
from modules.reporting import (
    build_consent_monitoring_report,
    build_governance_issue_report,
    df_to_pdf_bytes,
)
from modules.validator import run_validation

# ---------------------------------------------------------------------------
# Constants & Semantic Palette
# ---------------------------------------------------------------------------
NAV_PAGES = [
    ("Home", "Overview & Quick Start"),
    ("Dashboard", "Governance Dashboard"),
    ("Assets & CRUD", "Manage Asset Records"),
    ("Consent Monitor", "Expiry & High-Risk Tracking"),
    ("Ownership & Sharing", "Departments, Owners & Vendors"),
    ("Validation & Exports", "Data Checks & PDF Reports"),
    ("Privacy Docs", "Scope & Proposed Controls"),
]
NAV_LABELS = [label for label, _ in NAV_PAGES]
SEARCH_COLS = ["Record ID", "Data Asset Name", "Data Owner", "Department", "Data Category"]

STATUS_COLORS = {
    "Valid": "#1F6F54",
    "Pending": "#D99B26",
    "Missing": "#D64545",
    "Expired": "#B83232",
    "Withdrawn": "#8C2D19",
}
RISK_COLORS = {
    "Low Risk": "#1F6F54",
    "Medium Risk": "#D99B26",
    "High Risk": "#D64545",
}
RISK_ORDER = ["High Risk", "Medium Risk", "Low Risk"]
SHARING_COLORS = {
    "No Sharing": "#94A3B8",
    "Internal Sharing": "#2B6E8C",
    "External Sharing": "#D99B26",
    "Third-Party Sharing": "#D64545",
    "Restricted Sharing": "#1F6F54",
}
PLOTLY_CONFIG = {"displayModeBar": False, "responsive": True}


def _supports_lazy_download() -> bool:
    try:
        parts = st.__version__.split(".")
        major, minor = int(parts[0]), int(parts[1])
        return (major, minor) >= (1, 44)
    except Exception:
        return False


LAZY_DOWNLOAD = _supports_lazy_download()


# ---------------------------------------------------------------------------
# Page Config & Clean Design System CSS
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Data Ownership & Consent Management Intelligence System",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
<style>
:root {
    --bg: #F6F7F5;
    --surface: #FFFFFF;
    --surface-subtle: #F2F4F2;
    --border: #E4E8E5;
    --border-strong: #CFD6D1;
    --text: #15201B;
    --text-muted: #5A6660;
    --text-soft: #7B8781;
    --primary: #1F6F54;
    --primary-hover: #175741;
    --primary-soft: #EBF4F0;
    --danger: #C53030;
    --danger-soft: #FEF2F2;
    --warning: #B45309;
    --warning-soft: #FFFBEB;
    --success: #166534;
    --success-soft: #ECFDF3;
    --shadow-sm: 0 1px 2px rgba(21, 32, 27, 0.04);
    --shadow-md: 0 4px 14px rgba(21, 32, 27, 0.06);
}

.stApp {
    background: var(--bg) !important;
    color: var(--text) !important;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
}

/* Clean minimal chrome */
[data-testid="stToolbar"], [data-testid="stDecoration"],
[data-testid="stDeployButton"], .stDeployButton, #MainMenu, footer {
    display: none !important;
}
header[data-testid="stHeader"] {
    background: transparent !important;
    height: 2.2rem !important;
}

.block-container {
    max-width: 1320px !important;
    padding: 1.1rem 2rem 3rem 2rem !important;
}

/* Sidebar styling */
section[data-testid="stSidebar"] {
    background: var(--surface) !important;
    border-right: 1px solid var(--border) !important;
}
section[data-testid="stSidebar"] > div:first-child {
    padding-top: 1.1rem !important;
}
.sidebar-brand {
    display: flex;
    align-items: center;
    gap: 11px;
    padding: 2px 2px 14px 2px;
    border-bottom: 1px solid var(--border);
    margin-bottom: 14px;
}
.sidebar-logo {
    width: 36px;
    height: 36px;
    border-radius: 10px;
    background: var(--primary);
    color: #FFFFFF;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 17px;
    flex-shrink: 0;
    box-shadow: 0 2px 6px rgba(31, 111, 84, 0.25);
}
.sidebar-brand-title {
    font-size: 0.95rem;
    font-weight: 700;
    color: var(--text);
    line-height: 1.2;
}
.sidebar-brand-sub {
    font-size: 0.74rem;
    color: var(--text-muted);
    line-height: 1.3;
}
.sidebar-section-label {
    font-size: 0.68rem;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: var(--text-soft);
    margin: 2px 0 8px 4px;
}

/* Navigation radio styled as sleek vertical SaaS menu */
section[data-testid="stSidebar"] div[data-testid="stRadio"] > div {
    gap: 4px !important;
}
section[data-testid="stSidebar"] div[data-testid="stRadio"] label {
    width: 100% !important;
    background: transparent !important;
    border: 1px solid transparent !important;
    border-radius: 10px !important;
    padding: 8px 12px !important;
    margin: 0 !important;
    cursor: pointer !important;
    transition: background 0.14s ease, color 0.14s ease, border-color 0.14s ease;
}
section[data-testid="stSidebar"] div[data-testid="stRadio"] label:hover {
    background: var(--surface-subtle) !important;
}
section[data-testid="stSidebar"] div[data-testid="stRadio"] label > div:first-child {
    display: none !important;
}
section[data-testid="stSidebar"] div[data-testid="stRadio"] label p {
    font-size: 0.89rem !important;
    font-weight: 500 !important;
    color: var(--text-muted) !important;
    margin: 0 !important;
}
section[data-testid="stSidebar"] div[data-testid="stRadio"] label:has(input:checked) {
    background: var(--primary-soft) !important;
    border-color: #CFE4D9 !important;
}
section[data-testid="stSidebar"] div[data-testid="stRadio"] label:has(input:checked) p {
    color: var(--primary) !important;
    font-weight: 700 !important;
}

.sidebar-health {
    margin-top: 18px;
    padding: 13px 14px;
    background: var(--bg);
    border: 1px solid var(--border);
    border-radius: 12px;
}
.sidebar-health-title {
    font-size: 0.7rem;
    font-weight: 700;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: var(--text-soft);
    margin-bottom: 10px;
}
.sidebar-health-row {
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-size: 0.82rem;
    color: var(--text-muted);
    padding: 4px 0;
}
.sidebar-health-val {
    font-weight: 700;
    font-variant-numeric: tabular-nums;
    color: var(--text);
}
.sidebar-health-val.danger { color: var(--danger); }
.sidebar-health-val.warning { color: var(--warning); }

/* Page Header */
.page-header {
    display: flex;
    align-items: flex-end;
    justify-content: space-between;
    gap: 16px;
    margin-bottom: 16px;
    padding-bottom: 12px;
    border-bottom: 1px solid var(--border);
}
.page-title {
    font-size: 1.55rem;
    font-weight: 750;
    color: var(--text);
    letter-spacing: -0.025em;
    line-height: 1.2;
    margin: 0;
}
.page-subtitle {
    font-size: 0.9rem;
    color: var(--text-muted);
    margin: 4px 0 0 0;
    line-height: 1.4;
}
.header-badge {
    display: inline-flex;
    align-items: center;
    background: var(--primary-soft);
    color: var(--primary);
    border: 1px solid #CFE4D9;
    font-size: 0.78rem;
    font-weight: 600;
    padding: 5px 12px;
    border-radius: 999px;
    white-space: nowrap;
}

/* Home Hero */
.hero-shell {
    background: linear-gradient(135deg, #FFFFFF 0%, #F4F9F6 100%);
    border: 1px solid var(--border);
    border-top: 3px solid var(--primary);
    border-radius: 18px;
    padding: 36px 40px;
    box-shadow: var(--shadow-sm);
    margin-bottom: 18px;
}
.hero-pill {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    background: var(--primary-soft);
    color: var(--primary);
    border: 1px solid #CFE4D9;
    font-size: 0.78rem;
    font-weight: 650;
    padding: 5px 13px;
    border-radius: 999px;
    margin-bottom: 16px;
}
.hero-title {
    font-size: 2.35rem;
    font-weight: 800;
    color: var(--text);
    line-height: 1.15;
    letter-spacing: -0.03em;
    max-width: 760px;
    margin: 0 0 12px 0;
}
.hero-copy {
    font-size: 1.02rem;
    color: var(--text-muted);
    line-height: 1.62;
    max-width: 720px;
    margin: 0;
}

/* KPI Cards */
.kpi-card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 15px 16px;
    box-shadow: var(--shadow-sm);
    height: 100%;
    position: relative;
    overflow: hidden;
}
.kpi-card::before {
    content: "";
    position: absolute;
    top: 0;
    left: 0;
    right: 0;
    height: 3px;
    background: #CBD5D0;
}
.kpi-card.tone-primary::before { background: var(--primary); }
.kpi-card.tone-success::before { background: #22A06B; }
.kpi-card.tone-warning::before { background: #D99B26; }
.kpi-card.tone-danger::before { background: #D64545; }
.kpi-card.tone-info::before { background: #2B6E8C; }
.kpi-label {
    font-size: 0.76rem;
    font-weight: 600;
    color: var(--text-muted);
    text-transform: uppercase;
    letter-spacing: 0.04em;
    margin-bottom: 6px;
}
.kpi-value {
    font-size: 1.7rem;
    font-weight: 780;
    color: var(--text);
    line-height: 1.15;
    font-variant-numeric: tabular-nums;
    margin-bottom: 4px;
}
.kpi-sub {
    font-size: 0.76rem;
    color: var(--text-soft);
    line-height: 1.3;
}

/* Feature & Info Cards */
.info-card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 20px 22px;
    box-shadow: var(--shadow-sm);
    height: 100%;
}
.info-icon {
    width: 36px;
    height: 36px;
    border-radius: 10px;
    background: var(--primary-soft);
    color: var(--primary);
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 17px;
    margin-bottom: 12px;
}
.info-title {
    font-size: 1rem;
    font-weight: 700;
    color: var(--text);
    margin: 0 0 6px 0;
}
.info-copy {
    font-size: 0.87rem;
    color: var(--text-muted);
    line-height: 1.52;
    margin: 0;
}

.section-label {
    font-size: 0.82rem;
    font-weight: 700;
    color: var(--text-muted);
    text-transform: uppercase;
    letter-spacing: 0.05em;
    margin: 6px 0 10px 0;
}

/* Notice & Empty States */
.notice-banner {
    display: flex;
    align-items: flex-start;
    gap: 12px;
    background: var(--warning-soft);
    border: 1px solid #FDE68A;
    border-left: 4px solid #D99B26;
    border-radius: 12px;
    padding: 14px 16px;
    margin-bottom: 18px;
    font-size: 0.9rem;
    color: #78350F;
    line-height: 1.45;
}
.empty-state {
    background: var(--surface);
    border: 1px dashed var(--border-strong);
    border-radius: 14px;
    padding: 36px 24px;
    text-align: center;
    margin: 12px 0;
}
.empty-state-title {
    font-size: 1.02rem;
    font-weight: 700;
    color: var(--text);
    margin-bottom: 6px;
}
.empty-state-copy {
    font-size: 0.87rem;
    color: var(--text-muted);
}

/* Record preview pill strip in Edit tab */
.record-preview {
    background: var(--surface-subtle);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 12px 16px;
    margin: 8px 0 14px 0;
    display: flex;
    flex-wrap: wrap;
    gap: 18px;
    align-items: center;
}
.preview-item-label {
    font-size: 0.69rem;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: var(--text-soft);
    font-weight: 600;
}
.preview-item-val {
    font-size: 0.88rem;
    font-weight: 650;
    color: var(--text);
}
.badge-pill {
    display: inline-block;
    padding: 3px 10px;
    border-radius: 999px;
    font-size: 0.75rem;
    font-weight: 650;
}
.badge-high { background: #FEE2E2; color: #991B1B; }
.badge-medium { background: #FEF3C7; color: #92400E; }
.badge-low { background: #DCFCE7; color: #166534; }

/* Bordered Streamlit containers (Filter Bar, Chart Cards, Forms) */
div[data-testid="stVerticalBlockBorderWrapper"] {
    background: var(--surface) !important;
    border: 1px solid var(--border) !important;
    border-radius: 14px !important;
    box-shadow: var(--shadow-sm) !important;
}

/* Refined Buttons */
div.stButton > button, div.stDownloadButton > button, div[data-testid="stFormSubmitButton"] > button {
    border-radius: 10px !important;
    font-weight: 600 !important;
    font-size: 0.87rem !important;
    min-height: 40px !important;
    transition: background 0.14s ease, border-color 0.14s ease, transform 0.08s ease;
}
div.stButton > button[kind="primary"],
div.stDownloadButton > button[kind="primary"],
div[data-testid="stFormSubmitButton"] > button[kind="primary"] {
    background: var(--primary) !important;
    color: #FFFFFF !important;
    border: 1px solid var(--primary) !important;
}
div.stButton > button[kind="primary"]:hover,
div.stDownloadButton > button[kind="primary"]:hover,
div[data-testid="stFormSubmitButton"] > button[kind="primary"]:hover {
    background: var(--primary-hover) !important;
    border-color: var(--primary-hover) !important;
}
div.stButton > button[kind="secondary"],
div.stDownloadButton > button[kind="secondary"] {
    background: var(--surface) !important;
    color: var(--text) !important;
    border: 1px solid var(--border-strong) !important;
}
div.stButton > button[kind="secondary"]:hover,
div.stDownloadButton > button[kind="secondary"]:hover {
    background: var(--surface-subtle) !important;
    border-color: #B6C2BC !important;
}

/* Refined Tabs */
button[data-baseweb="tab"] {
    font-weight: 600 !important;
    font-size: 0.88rem !important;
    color: var(--text-muted) !important;
    padding: 8px 14px !important;
}
button[data-baseweb="tab"][aria-selected="true"] {
    color: var(--primary) !important;
}

/* Export card */
.export-meta {
    font-size: 0.82rem;
    color: var(--text-muted);
    margin: 4px 0 12px 0;
}
.filter-meta {
    font-size: 0.8rem;
    color: var(--text-muted);
    margin: 2px 0 0 0;
}
</style>
""",
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------------------
# Fast Caching Layer (invalidates automatically when CSV changes)
# ---------------------------------------------------------------------------
def _data_file_signature() -> tuple[int, int]:
    try:
        st_info = os.stat(DATA_PATH)
        return (st_info.st_mtime_ns, st_info.st_size)
    except OSError:
        return (0, 0)


@st.cache_data(show_spinner=False)
def cached_pipeline(file_sig: tuple[int, int], ref_date_str: str):
    """Load CSV, enrich consent risk, run validation, and precompute search index."""
    raw_df = load_data()
    ref_dt = datetime.strptime(ref_date_str, "%Y-%m-%d")
    enriched_df = enrich_consent_risk(raw_df, reference_date=ref_dt)
    issues_df, val_summary = run_validation(raw_df, reference_date=ref_dt)

    # Precompute lowercase search blob once for instant typing/filtering
    blob = pd.Series("", index=enriched_df.index, dtype="object")
    for col in SEARCH_COLS:
        if col in enriched_df.columns:
            blob = blob + " " + enriched_df[col].fillna("").astype(str).str.lower()
    return raw_df, enriched_df, issues_df, val_summary, blob


@st.cache_data(show_spinner=False, max_entries=24)
def cached_pdf(df: pd.DataFrame, title: str, max_cols: int = 8) -> bytes:
    return df_to_pdf_bytes(df, title, max_cols=max_cols)


@st.cache_data(show_spinner=False, max_entries=12)
def cached_csv(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8")


# ---------------------------------------------------------------------------
# Search & Filtering Helpers (exact original semantics, faster execution)
# ---------------------------------------------------------------------------
def parse_search_terms(raw_query: str) -> list[str]:
    cleaned = raw_query.replace(";", ",").replace("\n", ",")
    parts = []
    for chunk in cleaned.split(","):
        for token in chunk.strip().split():
            t = token.strip().lower()
            if t:
                parts.append(t)
    return list(dict.fromkeys(parts))


def filter_dataframe(
    df: pd.DataFrame,
    search_blob: pd.Series,
    terms: list[str],
    risk_sel: list[str],
    dept_sel: list[str],
    status_sel: list[str],
) -> pd.DataFrame:
    if df.empty:
        return df
    mask = pd.Series(True, index=df.index)
    if terms:
        term_mask = pd.Series(False, index=df.index)
        for t in terms:
            term_mask |= search_blob.str.contains(t, regex=False, na=False)
        mask &= term_mask
    if risk_sel:
        mask &= df["Consent Risk Level"].isin(risk_sel)
    if dept_sel:
        mask &= df["Department"].isin(dept_sel)
    if status_sel:
        mask &= df["Consent Status"].isin(status_sel)
    return df.loc[mask]


# ---------------------------------------------------------------------------
# UI Component Helpers
# ---------------------------------------------------------------------------
def _esc(val) -> str:
    return html.escape("" if val is None else str(val))


def render_page_header(title: str, subtitle: str, badge: str = "") -> None:
    badge_html = f'<div class="header-badge">{_esc(badge)}</div>' if badge else ""
    st.markdown(
        f'<div class="page-header"><div><div class="page-title">{_esc(title)}</div>'
        f'<div class="page-subtitle">{_esc(subtitle)}</div></div>{badge_html}</div>',
        unsafe_allow_html=True,
    )


def render_kpi_card(label: str, value, sub: str = "", tone: str = "neutral") -> None:
    sub_html = f'<div class="kpi-sub">{_esc(sub)}</div>' if sub else ""
    st.markdown(
        f'<div class="kpi-card tone-{_esc(tone)}">'
        f'<div class="kpi-label">{_esc(label)}</div>'
        f'<div class="kpi-value">{_esc(value)}</div>{sub_html}</div>',
        unsafe_allow_html=True,
    )


def render_empty_state(title: str, copy: str) -> None:
    st.markdown(
        f'<div class="empty-state"><div class="empty-state-title">{_esc(title)}</div>'
        f'<div class="empty-state-copy">{_esc(copy)}</div></div>',
        unsafe_allow_html=True,
    )


def risk_badge_html(level: str) -> str:
    cls = "badge-high" if level == "High Risk" else ("badge-medium" if level == "Medium Risk" else "badge-low")
    return f'<span class="badge-pill {cls}">{_esc(level)}</span>'


def style_plotly_fig(fig, title: str = "", height: int = 320, show_legend: bool = True):
    fig.update_layout(
        title=dict(text=title, font=dict(size=14, color="#15201B"), x=0, xanchor="left") if title else None,
        height=height,
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        font=dict(family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif", size=12, color="#4A5650"),
        margin=dict(l=14, r=14, t=42 if title else 16, b=16),
        showlegend=show_legend,
        legend=dict(orientation="h", yanchor="bottom", y=-0.22, xanchor="center", x=0.5, font=dict(size=11)),
        hoverlabel=dict(bgcolor="#15201B", font_size=12, font_color="#FFFFFF"),
    )
    fig.update_xaxes(showgrid=False, linecolor="#E4E8E5", tickfont=dict(size=11))
    fig.update_yaxes(gridcolor="#EEF1EF", zeroline=False, linecolor="#E4E8E5", tickfont=dict(size=11))
    return fig


def _navigate_to(page_name: str) -> None:
    st.session_state["nav_radio"] = page_name


def _reset_filters() -> None:
    st.session_state["f_search"] = ""
    st.session_state["f_risk"] = []
    st.session_state["f_dept"] = []
    st.session_state["f_status"] = []


def _render_pdf_export_card(
    col,
    title: str,
    description: str,
    df: pd.DataFrame,
    report_title: str,
    file_name: str,
    key_prefix: str,
) -> None:
    with col:
        with st.container(border=True):
            st.markdown(f'<div class="info-title">{_esc(title)}</div>', unsafe_allow_html=True)
            st.markdown(f'<div class="export-meta">{_esc(description)} &middot; <b>{len(df)}</b> row(s)</div>', unsafe_allow_html=True)
            if LAZY_DOWNLOAD:
                st.download_button(
                    "Download PDF",
                    data=lambda d=df, t=report_title: cached_pdf(d, t),
                    file_name=file_name,
                    mime="application/pdf",
                    type="primary",
                    use_container_width=True,
                    key=f"dl_{key_prefix}",
                )
            else:
                state_key = f"pdf_ready_{key_prefix}"
                sig = (len(df), tuple(df["Record ID"].head(20).tolist()) if (not df.empty and "Record ID" in df.columns) else ())
                if st.session_state.get(state_key) == sig:
                    pdf_bytes = cached_pdf(df, report_title)
                    st.download_button(
                        "Download Ready PDF",
                        data=pdf_bytes,
                        file_name=file_name,
                        mime="application/pdf",
                        type="primary",
                        use_container_width=True,
                        key=f"dl_{key_prefix}",
                    )
                else:
                    if st.button("Prepare PDF", key=f"prep_{key_prefix}", type="secondary", use_container_width=True):
                        with st.spinner("Generating PDF..."):
                            _ = cached_pdf(df, report_title)
                        st.session_state[state_key] = sig
                        st.rerun()


def _column_config_common() -> dict:
    return {
        "Record ID": st.column_config.TextColumn("Record ID", width="small"),
        "Data Asset Name": st.column_config.TextColumn("Asset Name", width="medium"),
        "Consent Status": st.column_config.TextColumn("Status", width="small"),
        "Consent Risk Level": st.column_config.TextColumn("Risk Level", width="small"),
        "Days to Expiry": st.column_config.NumberColumn("Days Left", format="%d d", width="small"),
        "Risk Reason": st.column_config.TextColumn("Risk Reason", width="large"),
        "Description": st.column_config.TextColumn("Description", width="large"),
    }


# ---------------------------------------------------------------------------
# Main App
# ---------------------------------------------------------------------------
def main():
    if "nav_radio" not in st.session_state:
        st.session_state["nav_radio"] = "Home"

    ref_date_str = datetime.now().strftime("%Y-%m-%d")
    file_sig = _data_file_signature()
    raw_df, enriched_df, issues_df, val_summary, search_blob = cached_pipeline(file_sig, ref_date_str)

    # Sidebar Navigation + Compact Health Summary
    high_risk_total = int((enriched_df["Consent Risk Level"] == "High Risk").sum()) if not enriched_df.empty else 0
    with st.sidebar:
        st.markdown(
            '<div class="sidebar-brand"><div class="sidebar-logo">🛡️</div>'
            '<div><div class="sidebar-brand-title">Consent Intelligence</div>'
            '<div class="sidebar-brand-sub">Data Ownership &amp; Governance</div></div></div>',
            unsafe_allow_html=True,
        )
        st.markdown('<div class="sidebar-section-label">Workspace</div>', unsafe_allow_html=True)
        page = st.radio(
            "Navigation",
            NAV_LABELS,
            key="nav_radio",
            label_visibility="collapsed",
        )
        st.markdown(
            f'<div class="sidebar-health">'
            f'<div class="sidebar-health-title">Dataset Snapshot</div>'
            f'<div class="sidebar-health-row"><span>Total Assets</span><span class="sidebar-health-val">{len(enriched_df)}</span></div>'
            f'<div class="sidebar-health-row"><span>High Risk</span><span class="sidebar-health-val danger">{high_risk_total}</span></div>'
            f'<div class="sidebar-health-row"><span>Validation Issues</span><span class="sidebar-health-val warning">{val_summary["total_issues"]}</span></div>'
            f'</div>',
            unsafe_allow_html=True,
        )

    # Global Filter Toolbar (shown on data/analysis pages)
    filtered = enriched_df
    terms, risk_sel, dept_sel, status_sel = [], [], [], []
    if page not in ("Home", "Privacy Docs"):
        with st.container(border=True):
            fc1, fc2, fc3, fc4, fc5 = st.columns([2.4, 1.15, 1.25, 1.2, 0.55])
            raw_q = fc1.text_input(
                "Search",
                placeholder="Search IDs, assets, owners, depts...",
                key="f_search",
                label_visibility="collapsed",
            )
            risk_sel = fc2.multiselect(
                "Risk Level",
                RISK_ORDER,
                placeholder="Risk level",
                key="f_risk",
                label_visibility="collapsed",
            )
            dept_sel = fc3.multiselect(
                "Department",
                sorted(enriched_df["Department"].unique().tolist()) if not enriched_df.empty else [],
                placeholder="Department",
                key="f_dept",
                label_visibility="collapsed",
            )
            status_sel = fc4.multiselect(
                "Consent Status",
                sorted(enriched_df["Consent Status"].unique().tolist()) if not enriched_df.empty else [],
                placeholder="Consent status",
                key="f_status",
                label_visibility="collapsed",
            )
            fc5.button("Reset", on_click=_reset_filters, use_container_width=True, help="Clear all search & filter selections")

            terms = parse_search_terms(raw_q)
            has_filters = bool(terms or risk_sel or dept_sel or status_sel)
            filtered = filter_dataframe(enriched_df, search_blob, terms, risk_sel, dept_sel, status_sel)
            if has_filters:
                term_note = f" &middot; Search terms: <b>{_esc(', '.join(terms))}</b>" if terms else ""
                st.markdown(
                    f'<div class="filter-meta">Showing <b>{len(filtered)}</b> of <b>{len(enriched_df)}</b> records{term_note}</div>',
                    unsafe_allow_html=True,
                )

    # -----------------------------------------------------------------------
    # HOME
    # -----------------------------------------------------------------------
    if page == "Home":
        st.markdown(
            '<div class="hero-shell">'
            '<div class="hero-pill">✦ Smart Data Governance System</div>'
            '<div class="hero-title">Data Ownership &amp; Consent Intelligence</div>'
            '<div class="hero-copy">'
            'Turn data asset inventories, ownership records, consent expiries, and third-party sharing '
            'logs into clear governance risks, live validation checks, and exportable audit reports.'
            '</div></div>',
            unsafe_allow_html=True,
        )
        c_btn1, c_btn2, _ = st.columns([1.45, 1.05, 3.5])
        with c_btn1:
            st.button(
                "Open Governance Dashboard →",
                type="primary",
                use_container_width=True,
                on_click=_navigate_to,
                args=("Dashboard",),
            )
        with c_btn2:
            st.button(
                "Manage Records",
                type="secondary",
                use_container_width=True,
                on_click=_navigate_to,
                args=("Assets & CRUD",),
            )

        st.markdown('<div class="section-label" style="margin-top:22px;">Live Governance Snapshot</div>', unsafe_allow_html=True)
        hk = compute_kpis(enriched_df)
        hs1, hs2, hs3, hs4 = st.columns(4)
        valid_pct = f"{(hk['valid_consent'] / hk['total_assets'] * 100):.0f}% of inventory" if hk["total_assets"] else "No data"
        with hs1:
            render_kpi_card("Total Data Assets", hk["total_assets"], "Tracked across all departments", "info")
        with hs2:
            render_kpi_card("Valid Consent", hk["valid_consent"], valid_pct, "success")
        with hs3:
            render_kpi_card("High Risk Records", high_risk_total, "Immediate review recommended", "danger")
        with hs4:
            render_kpi_card("Validation Issues", val_summary["total_issues"], f"{val_summary['records_with_issues']} records affected", "warning")

        st.markdown('<div class="section-label" style="margin-top:22px;">Core Capabilities</div>', unsafe_allow_html=True)
        f1, f2, f3 = st.columns(3)
        with f1:
            st.markdown(
                '<div class="info-card"><div class="info-icon">📊</div>'
                '<div class="info-title">Ownership Insights</div>'
                '<div class="info-copy">Track asset counts by department and data owner, surface unassigned records, and inspect processing purposes.</div></div>',
                unsafe_allow_html=True,
            )
        with f2:
            st.markdown(
                '<div class="info-card"><div class="info-icon">⚠️</div>'
                '<div class="info-title">Consent Risk Detection</div>'
                '<div class="info-copy">Flag missing, expired, withdrawn, or soon-to-expire consent while keeping alternative lawful grounds clear.</div></div>',
                unsafe_allow_html=True,
            )
        with f3:
            st.markdown(
                '<div class="info-card"><div class="info-icon">✓</div>'
                '<div class="info-title">Validation &amp; Exports</div>'
                '<div class="info-copy">Run dynamic Pandas checks for missing recipients or invalid dates and download live PDF table reports.</div></div>',
                unsafe_allow_html=True,
            )

    # -----------------------------------------------------------------------
    # DASHBOARD
    # -----------------------------------------------------------------------
    elif page == "Dashboard":
        render_page_header(
            "Governance Dashboard",
            "Overview of consent health, risk distribution, and prioritised governance issues.",
            badge=f"{len(filtered)} / {len(enriched_df)} records",
        )
        k = compute_kpis(filtered)
        total = max(k["total_assets"], 1)
        m1, m2, m3, m4, m5, m6 = st.columns(6)
        with m1:
            render_kpi_card("Total Assets", k["total_assets"], "Current view", "info")
        with m2:
            render_kpi_card("Valid", k["valid_consent"], f"{k['valid_consent'] / total * 100:.0f}%", "success")
        with m3:
            render_kpi_card("Missing", k["missing_consent"], f"{k['missing_consent'] / total * 100:.0f}%", "danger")
        with m4:
            render_kpi_card("Expired", k["expired_consent"], f"{k['expired_consent'] / total * 100:.0f}%", "danger")
        with m5:
            render_kpi_card("Withdrawn", k["withdrawn_consent"], f"{k['withdrawn_consent'] / total * 100:.0f}%", "warning")
        with m6:
            render_kpi_card("Review", k["requires_review"], "Action needed", "warning")

        if filtered.empty:
            render_empty_state("No matching records", "Try clearing your search query or adjusting the active filters above.")
            return

        st.markdown("<div style='height:12px;'></div>", unsafe_allow_html=True)
        ch1, ch2 = st.columns(2)
        with ch1:
            with st.container(border=True):
                status_counts = group_counts(filtered, "Consent Status")
                fig_status = px.pie(
                    status_counts,
                    names="Consent Status",
                    values="Count",
                    hole=0.58,
                    color="Consent Status",
                    color_discrete_map=STATUS_COLORS,
                )
                fig_status.update_traces(textposition="inside", textinfo="percent", marker=dict(line=dict(color="#FFFFFF", width=2)))
                fig_status.add_annotation(text=f"<b>{k['total_assets']}</b><br><span style='font-size:11px;color:#667'>Assets</span>", x=0.5, y=0.5, showarrow=False, font=dict(size=18, color="#15201B"))
                style_plotly_fig(fig_status, "Consent Status Distribution", height=320, show_legend=True)
                st.plotly_chart(fig_status, use_container_width=True, config=PLOTLY_CONFIG)

        with ch2:
            with st.container(border=True):
                risk_counts = group_counts(filtered, "Consent Risk Level")
                risk_counts["Consent Risk Level"] = pd.Categorical(risk_counts["Consent Risk Level"], categories=RISK_ORDER, ordered=True)
                risk_counts = risk_counts.sort_values("Consent Risk Level")
                fig_risk = px.bar(
                    risk_counts,
                    x="Consent Risk Level",
                    y="Count",
                    color="Consent Risk Level",
                    color_discrete_map=RISK_COLORS,
                    text="Count",
                )
                fig_risk.update_traces(textposition="outside", cliponaxis=False, width=0.52)
                style_plotly_fig(fig_risk, "Consent Risk Levels", height=320, show_legend=False)
                risk_max = max(int(risk_counts["Count"].max()), 1) if not risk_counts.empty else 1
                fig_risk.update_yaxes(range=[0, risk_max * 1.18])
                st.plotly_chart(fig_risk, use_container_width=True, config=PLOTLY_CONFIG)

        st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)
        gov_issues = build_governance_issue_report(filtered)
        tab_comp, tab_issues = st.tabs([f"Side-by-Side Record Comparison ({len(filtered)})", f"Prioritised Governance Issues ({len(gov_issues)})"])
        with tab_comp:
            comp_cols = [
                "Record ID", "Data Asset Name", "Department", "Data Owner",
                "Consent Status", "Consent Risk Level", "Consent Expiry Date",
                "Data Sharing Category", "Third-Party Recipient", "Risk Reason",
            ]
            st.dataframe(
                filtered[[c for c in comp_cols if c in filtered.columns]],
                use_container_width=True,
                hide_index=True,
                height=390,
                column_config=_column_config_common(),
            )
        with tab_issues:
            if gov_issues.empty:
                render_empty_state("No governance issues", "All records in the current filter view pass review thresholds.")
            else:
                st.dataframe(
                    gov_issues,
                    use_container_width=True,
                    hide_index=True,
                    height=390,
                    column_config=_column_config_common(),
                )

    # -----------------------------------------------------------------------
    # ASSETS & CRUD
    # -----------------------------------------------------------------------
    elif page == "Assets & CRUD":
        render_page_header(
            "Assets & CRUD",
            "Create new data asset entries, update ownership or consent details, and browse the inventory.",
            badge=f"{len(raw_df)} total records",
        )
        t_add, t_edit, t_list = st.tabs(["Add Record", "Edit Record", f"Records ({len(filtered)})"])

        with t_add:
            with st.container(border=True):
                st.markdown('<div class="info-title" style="margin-bottom:4px;">Register a New Data Asset</div>', unsafe_allow_html=True)
                st.markdown('<div class="export-meta">Record ID is required and must be unique. Saved directly to <code>data/data_assets.csv</code>.</div>', unsafe_allow_html=True)
                with st.form("add_form", clear_on_submit=False):
                    a1, a2 = st.columns(2)
                    rid = a1.text_input("Record ID *", placeholder="DA-0111")
                    name = a2.text_input("Data Asset Name", placeholder="e.g., Customer Feedback Log")
                    owner = a1.text_input("Data Owner", placeholder="e.g., Ananya Sharma")
                    dept = a2.text_input("Department", value="Marketing")
                    purpose = a1.text_input("Processing Purpose", value="Customer Support")
                    category = a2.text_input("Data Category", value="Customer Data")
                    c_status = a1.selectbox("Consent Status", VALID_CONSENT_STATUSES)
                    sharing = a2.selectbox("Data Sharing Category", VALID_SHARING_CATEGORIES)
                    c_date = a1.text_input("Consent Date (YYYY-MM-DD)", placeholder="Optional")
                    exp_date = a2.text_input("Consent Expiry Date (YYYY-MM-DD)", placeholder="Optional")
                    recipient = a1.text_input("Third-Party Recipient", value="None")
                    sensitivity = a2.selectbox("Data Sensitivity Level", VALID_SENSITIVITY_LEVELS, index=1)

                    submitted = st.form_submit_button("Add Record", type="primary")
                    if submitted:
                        today_str = datetime.now().strftime("%Y-%m-%d")
                        ok, msg, _ = add_record(raw_df, {
                            "Record ID": rid,
                            "Data Asset Name": name,
                            "Data Category": category,
                            "Data Owner": owner,
                            "Department": dept,
                            "Data Source": "Portal",
                            "Collection Date": today_str,
                            "Consent Status": c_status,
                            "Consent Date": c_date,
                            "Consent Expiry Date": exp_date,
                            "Processing Purpose": purpose,
                            "Data Sharing Category": sharing,
                            "Third-Party Recipient": recipient,
                            "Retention Period": "3 Years",
                            "Data Sensitivity Level": sensitivity,
                            "Last Reviewed Date": today_str,
                            "Record Status": "Active",
                        })
                        if ok:
                            st.success(msg)
                            st.rerun()
                        else:
                            st.error(msg)

        with t_edit:
            if raw_df.empty:
                render_empty_state("No records available", "Add a record first in the Add Record tab.")
            else:
                with st.container(border=True):
                    sel = st.selectbox("Select Record ID to Edit", raw_df["Record ID"].tolist())
                    rec = raw_df[raw_df["Record ID"] == sel].iloc[0]
                    enr_match = enriched_df[enriched_df["Record ID"] == sel]
                    risk_lvl = enr_match.iloc[0]["Consent Risk Level"] if not enr_match.empty else "Low Risk"
                    st.markdown(
                        f'<div class="record-preview">'
                        f'<div><div class="preview-item-label">Asset</div><div class="preview-item-val">{_esc(rec["Data Asset Name"] or "—")}</div></div>'
                        f'<div><div class="preview-item-label">Department</div><div class="preview-item-val">{_esc(rec["Department"] or "—")}</div></div>'
                        f'<div><div class="preview-item-label">Current Risk</div><div>{risk_badge_html(risk_lvl)}</div></div>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )
                    with st.form("edit_form"):
                        e1, e2 = st.columns(2)
                        new_name = e1.text_input("Data Asset Name", value=rec["Data Asset Name"])
                        new_owner = e2.text_input("Data Owner", value=rec["Data Owner"])
                        new_dept = e1.text_input("Department", value=rec["Department"])
                        new_purpose = e2.text_input("Processing Purpose", value=rec["Processing Purpose"])
                        new_status = e1.selectbox(
                            "Consent Status",
                            VALID_CONSENT_STATUSES,
                            index=VALID_CONSENT_STATUSES.index(rec["Consent Status"]) if rec["Consent Status"] in VALID_CONSENT_STATUSES else 0,
                        )
                        new_sharing = e2.selectbox(
                            "Data Sharing Category",
                            VALID_SHARING_CATEGORIES,
                            index=VALID_SHARING_CATEGORIES.index(rec["Data Sharing Category"]) if rec["Data Sharing Category"] in VALID_SHARING_CATEGORIES else 0,
                        )
                        new_cdate = e1.text_input("Consent Date (YYYY-MM-DD)", value=rec["Consent Date"])
                        new_exp = e2.text_input("Consent Expiry Date (YYYY-MM-DD)", value=rec["Consent Expiry Date"])
                        new_rec = e1.text_input("Third-Party Recipient", value=rec["Third-Party Recipient"])
                        new_sens = e2.selectbox(
                            "Data Sensitivity Level",
                            VALID_SENSITIVITY_LEVELS,
                            index=VALID_SENSITIVITY_LEVELS.index(rec["Data Sensitivity Level"]) if rec["Data Sensitivity Level"] in VALID_SENSITIVITY_LEVELS else 1,
                        )
                        new_rstatus = e1.selectbox(
                            "Record Status",
                            VALID_RECORD_STATUSES,
                            index=VALID_RECORD_STATUSES.index(rec["Record Status"]) if rec["Record Status"] in VALID_RECORD_STATUSES else 0,
                        )
                        if st.form_submit_button("Save Changes", type="primary"):
                            ok, msg, _ = update_record(raw_df, sel, {
                                "Data Asset Name": new_name,
                                "Data Owner": new_owner,
                                "Department": new_dept,
                                "Processing Purpose": new_purpose,
                                "Consent Status": new_status,
                                "Data Sharing Category": new_sharing,
                                "Consent Date": new_cdate,
                                "Consent Expiry Date": new_exp,
                                "Third-Party Recipient": new_rec,
                                "Data Sensitivity Level": new_sens,
                                "Record Status": new_rstatus,
                                "Last Reviewed Date": datetime.now().strftime("%Y-%m-%d"),
                            })
                            if ok:
                                st.success(msg)
                                st.rerun()
                            else:
                                st.error(msg)

        with t_list:
            if filtered.empty:
                render_empty_state("No matching records", "Adjust your search or filters to view asset records.")
            else:
                st.dataframe(filtered, use_container_width=True, hide_index=True, height=440, column_config=_column_config_common())
                st.download_button(
                    "Export Filtered CSV",
                    data=cached_csv(filtered),
                    file_name="data_assets_filtered.csv",
                    mime="text/csv",
                )

    # -----------------------------------------------------------------------
    # CONSENT MONITOR
    # -----------------------------------------------------------------------
    elif page == "Consent Monitor":
        expiring_df = get_expiring_consent(filtered)
        high_risk_df = filtered[filtered["Consent Risk Level"] == "High Risk"]
        miss_pend = int(filtered["Consent Status"].isin(["Missing", "Pending"]).sum()) if not filtered.empty else 0
        exp_with = int(filtered["Consent Status"].isin(["Expired", "Withdrawn"]).sum()) if not filtered.empty else 0

        render_page_header(
            "Consent Monitor",
            "Track upcoming consent expiries within 30 days and review high-risk lawful basis gaps.",
            badge=f"{len(high_risk_df)} high risk",
        )
        cm1, cm2, cm3, cm4 = st.columns(4)
        with cm1:
            render_kpi_card("Expiring ≤ 30 Days", len(expiring_df), "Valid consent nearing expiry", "warning")
        with cm2:
            render_kpi_card("High Risk Records", len(high_risk_df), "Require prompt review", "danger")
        with cm3:
            render_kpi_card("Missing / Pending", miss_pend, "Consent not confirmed", "warning")
        with cm4:
            render_kpi_card("Expired / Withdrawn", exp_with, "Verify lawful basis", "danger")

        st.markdown("<div style='height:12px;'></div>", unsafe_allow_html=True)
        tab_exp, tab_hr, tab_all = st.tabs([
            f"Expiring Within 30 Days ({len(expiring_df)})",
            f"High Risk Records ({len(high_risk_df)})",
            f"All Consent Details ({len(filtered)})",
        ])
        with tab_exp:
            if expiring_df.empty:
                render_empty_state("No consents expiring soon", "No valid consent records in the current view expire within the next 30 days.")
            else:
                st.dataframe(build_consent_monitoring_report(expiring_df), use_container_width=True, hide_index=True, height=400, column_config=_column_config_common())
        with tab_hr:
            if high_risk_df.empty:
                render_empty_state("No high-risk records", "No records are currently flagged as High Risk in this filter view.")
            else:
                st.dataframe(build_consent_monitoring_report(high_risk_df), use_container_width=True, hide_index=True, height=400, column_config=_column_config_common())
        with tab_all:
            st.dataframe(build_consent_monitoring_report(filtered), use_container_width=True, hide_index=True, height=400, column_config=_column_config_common())

    # -----------------------------------------------------------------------
    # OWNERSHIP & SHARING
    # -----------------------------------------------------------------------
    elif page == "Ownership & Sharing":
        sharing_summary = get_sharing_summary(filtered)
        render_page_header(
            "Ownership & Sharing",
            "Analyze asset ownership across departments and individuals alongside external sharing exposure.",
            badge=f"{sharing_summary['total_shared']} shared assets",
        )
        os1, os2, os3 = st.columns(3)
        with os1:
            render_kpi_card("Total Shared Assets", sharing_summary["total_shared"], "Excluding 'No Sharing'", "info")
        with os2:
            render_kpi_card("External / Third-Party", sharing_summary["external_or_third_party"], "Assets leaving org boundary", "warning")
        with os3:
            render_kpi_card("Missing Recipients", sharing_summary["missing_recipients"], "Vendor / partner not recorded", "danger")

        if filtered.empty:
            render_empty_state("No records in view", "Clear filters to inspect ownership and sharing distributions.")
            return

        st.markdown("<div style='height:12px;'></div>", unsafe_allow_html=True)
        oc1, oc2 = st.columns([1.25, 1])
        with oc1:
            with st.container(border=True):
                dept_df = group_counts(filtered, "Department").sort_values("Count", ascending=True)
                fig_dept = px.bar(
                    dept_df,
                    x="Count",
                    y="Department",
                    orientation="h",
                    text="Count",
                    color_discrete_sequence=["#1F6F54"],
                )
                fig_dept.update_traces(textposition="outside", cliponaxis=False)
                style_plotly_fig(fig_dept, "Assets by Department", height=340, show_legend=False)
                dept_max = max(int(dept_df["Count"].max()), 1) if not dept_df.empty else 1
                fig_dept.update_xaxes(showgrid=True, gridcolor="#EEF1EF", range=[0, dept_max * 1.16])
                fig_dept.update_yaxes(showgrid=False)
                st.plotly_chart(fig_dept, use_container_width=True, config=PLOTLY_CONFIG)

        with oc2:
            with st.container(border=True):
                share_df = group_counts(filtered, "Data Sharing Category")
                fig_share = px.pie(
                    share_df,
                    names="Data Sharing Category",
                    values="Count",
                    hole=0.55,
                    color="Data Sharing Category",
                    color_discrete_map=SHARING_COLORS,
                )
                fig_share.update_traces(textposition="inside", textinfo="percent", marker=dict(line=dict(color="#FFFFFF", width=2)))
                style_plotly_fig(fig_share, "Sharing Categories", height=340, show_legend=True)
                st.plotly_chart(fig_share, use_container_width=True, config=PLOTLY_CONFIG)

        with st.container(border=True):
            owner_df = group_counts(filtered, "Data Owner").sort_values("Count", ascending=True)
            owner_df["Ownership"] = owner_df["Data Owner"].apply(lambda x: "Unassigned" if x == "Unassigned" else "Assigned")
            fig_owner = px.bar(
                owner_df,
                x="Count",
                y="Data Owner",
                orientation="h",
                text="Count",
                color="Ownership",
                color_discrete_map={"Assigned": "#2B6E8C", "Unassigned": "#D64545"},
            )
            fig_owner.update_traces(textposition="outside", cliponaxis=False)
            chart_h = max(320, min(560, len(owner_df) * 28 + 80))
            style_plotly_fig(fig_owner, "Assets by Data Owner", height=chart_h, show_legend=True)
            fig_owner.update_layout(legend_title_text="")
            owner_max = max(int(owner_df["Count"].max()), 1) if not owner_df.empty else 1
            fig_owner.update_xaxes(showgrid=True, gridcolor="#EEF1EF", range=[0, owner_max * 1.16])
            fig_owner.update_yaxes(showgrid=False)
            st.plotly_chart(fig_owner, use_container_width=True, config=PLOTLY_CONFIG)

    # -----------------------------------------------------------------------
    # VALIDATION & EXPORTS
    # -----------------------------------------------------------------------
    elif page == "Validation & Exports":
        matched_ids = set(filtered["Record ID"].astype(str))
        has_active_filter = bool(terms or risk_sel or dept_sel or status_sel)
        filtered_issues = issues_df[issues_df["Record ID"].astype(str).isin(matched_ids)] if has_active_filter else issues_df
        gov_report_df = build_governance_issue_report(filtered)

        render_page_header(
            "Validation & Exports",
            "Inspect automated Pandas data-quality checks and download formatted PDF reports.",
            badge=f"{len(filtered_issues)} issue(s) in view",
        )
        v1, v2, v3, v4, v5, v6 = st.columns(6)
        with v1:
            render_kpi_card("Dataset Records", val_summary["total_records"], "Full CSV inventory", "info")
        with v2:
            render_kpi_card("Filtered Records", len(filtered), "Matching current view", "info")
        with v3:
            render_kpi_card("Total Issues", val_summary["total_issues"], "Across full dataset", "warning")
        with v4:
            render_kpi_card("Filtered Issues", len(filtered_issues), "In current view", "danger" if len(filtered_issues) else "success")
        with v5:
            render_kpi_card("Missing Owners", val_summary["missing_owners"], "Mandatory field blank", "warning")
        with v6:
            render_kpi_card("Missing Recipients", val_summary["missing_recipients"], "External sharing gap", "danger")

        st.markdown(
            f'<div class="filter-meta" style="margin:10px 0 14px 0;">'
            f'Additional checks &middot; Missing Purposes: <b>{val_summary["missing_purposes"]}</b> &middot; '
            f'Duplicate IDs: <b>{val_summary["duplicate_ids"]}</b> &middot; '
            f'Invalid Dates: <b>{val_summary["invalid_dates"]}</b></div>',
            unsafe_allow_html=True,
        )

        st.markdown('<div class="section-label">Export PDF Reports</div>', unsafe_allow_html=True)
        d1, d2, d3 = st.columns(3)
        _render_pdf_export_card(
            d1, "Filtered Data Assets", "Complete inventory for current filter view",
            filtered, "Filtered Data Assets Report", "filtered_report.pdf", "filtered",
        )
        _render_pdf_export_card(
            d2, "Validation Issues", "Automated field, date & recipient checks",
            filtered_issues, "Validation Issues Report", "validation_report.pdf", "validation",
        )
        _render_pdf_export_card(
            d3, "Governance Issues", "Prioritised review queue sorted by risk",
            gov_report_df, "Governance Issues Report", "governance_issues_report.pdf", "governance",
        )

        st.markdown('<div class="section-label" style="margin-top:18px;">Validation Issue Details</div>', unsafe_allow_html=True)
        if filtered_issues.empty:
            render_empty_state("No validation issues found", "All records in the current selection passed automated validation checks.")
        else:
            issue_types = ["All Issue Types"] + sorted(filtered_issues["Issue Type"].unique().tolist())
            sel_type = st.selectbox("Filter by Issue Type", issue_types, label_visibility="collapsed")
            view_issues = filtered_issues if sel_type == "All Issue Types" else filtered_issues[filtered_issues["Issue Type"] == sel_type]
            st.dataframe(view_issues, use_container_width=True, hide_index=True, height=380, column_config=_column_config_common())

    # -----------------------------------------------------------------------
    # PRIVACY DOCS
    # -----------------------------------------------------------------------
    elif page == "Privacy Docs":
        render_page_header(
            "Privacy Docs",
            "Project scope disclaimer, proposed production security controls, and system architecture.",
            badge="Documentation",
        )
        st.markdown(
            '<div class="notice-banner">'
            '<div style="font-size:18px;">⚠️</div>'
            '<div><b>Educational Demo Only</b> — This application is not a legally certified GDPR or DPDP compliance tool. '
            'It demonstrates data ownership tracking, consent risk classification, validation checks, and reporting workflows.</div>'
            '</div>',
            unsafe_allow_html=True,
        )

        st.markdown('<div class="section-label">Proposed Security Controls</div>', unsafe_allow_html=True)
        p1, p2 = st.columns(2)
        with p1:
            st.markdown(
                '<div class="info-card" style="margin-bottom:14px;"><div class="info-icon">🔐</div>'
                '<div class="info-title">RBAC (Role-Based Access Control)</div>'
                '<div class="info-copy">Restrict record creation, edits, and report exports by organizational role such as Data Owner, Compliance Officer, and Viewer.</div></div>',
                unsafe_allow_html=True,
            )
            st.markdown(
                '<div class="info-card"><div class="info-icon">🔒</div>'
                '<div class="info-title">TLS / AES-256 Encryption</div>'
                '<div class="info-copy">Protect data in transit with TLS and encrypt stored asset inventories and exported audit artifacts at rest with AES-256.</div></div>',
                unsafe_allow_html=True,
            )
        with p2:
            st.markdown(
                '<div class="info-card" style="margin-bottom:14px;"><div class="info-icon">🪪</div>'
                '<div class="info-title">SSO / OAuth Authentication</div>'
                '<div class="info-copy">Integrate centralized identity providers so access to governance dashboards aligns with employee lifecycle controls.</div></div>',
                unsafe_allow_html=True,
            )
            st.markdown(
                '<div class="info-card"><div class="info-icon">📜</div>'
                '<div class="info-title">Immutable Audit Logs</div>'
                '<div class="info-copy">Maintain tamper-evident histories of consent updates, ownership transfers, validation runs, and report downloads.</div></div>',
                unsafe_allow_html=True,
            )

        st.markdown('<div class="section-label" style="margin-top:18px;">System Architecture Summary</div>', unsafe_allow_html=True)
        st.markdown(
            '<div class="info-card">'
            '<div class="info-copy">'
            '<b>Frontend:</b> Streamlit &middot; <b>Data Engine:</b> Pandas &middot; <b>Visualizations:</b> Plotly Express &middot; '
            '<b>PDF Reporting:</b> FPDF2 &middot; <b>Storage:</b> Local CSV (<code>data/data_assets.csv</code>) &middot; '
            '<b>Modules:</b> <code>data_manager</code>, <code>consent_engine</code>, <code>validator</code>, <code>analytics</code>, <code>reporting</code>'
            '</div></div>',
            unsafe_allow_html=True,
        )


if __name__ == "__main__":
    main()
