from fpdf import FPDF
import pandas as pd


def _clean_text(val) -> str:
    s = "" if val is None else str(val)
    return s.encode("latin-1", errors="replace").decode("latin-1")


def _estimate_lines(text: str, chars_per_line: int) -> int:
    if not text:
        return 1
    cpl = max(chars_per_line, 8)
    total = 0
    for para in text.split("\n"):
        total += max(1, (len(para) + cpl - 1) // cpl)
    return total


def df_to_pdf_bytes(df: pd.DataFrame, title: str = "Governance Report", max_cols: int = 8) -> bytes:
    """Render a DataFrame as a clean landscape PDF table with wrapped cells."""
    pdf = FPDF(orientation="L", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=12)
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 14)
    pdf.set_text_color(24, 32, 28)
    pdf.cell(0, 8, _clean_text(title), ln=True)
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(92, 102, 96)
    pdf.cell(0, 5.5, _clean_text(f"Total rows: {len(df)}"), ln=True)
    pdf.ln(3)

    if df.empty:
        pdf.set_font("Helvetica", "I", 10)
        pdf.set_text_color(92, 102, 96)
        pdf.cell(0, 8, "No records available for the current filter selection.", ln=True)
        out = pdf.output()
        return bytes(out) if isinstance(out, (bytes, bytearray)) else out.encode("latin-1")

    view_df = df.iloc[:, :max_cols].copy()
    cols = [str(c) for c in view_df.columns]
    usable_w = pdf.w - pdf.l_margin - pdf.r_margin
    col_w = usable_w / max(len(cols), 1)
    chars_per_line = max(10, int((col_w - 2.0) / 1.45))

    def _draw_header():
        pdf.set_fill_color(31, 111, 84)
        pdf.set_text_color(255, 255, 255)
        pdf.set_draw_color(220, 226, 222)
        pdf.set_font("Helvetica", "B", 8)
        for c in cols:
            pdf.cell(col_w, 7.5, _clean_text(c[:28]), border=1, fill=True)
        pdf.ln()

    _draw_header()

    pdf.set_font("Helvetica", "", 7.5)
    line_h = 4.0
    col_values = [[_clean_text(v)[:140] for v in view_df[c].tolist()] for c in view_df.columns]
    num_rows = len(view_df)

    for idx in range(num_rows):
        vals = [col_values[ci][idx] for ci in range(len(cols))]
        line_counts = [_estimate_lines(v, chars_per_line) for v in vals]
        row_h = max(line_counts) * line_h + 2.0

        if pdf.get_y() + row_h > pdf.h - pdf.b_margin:
            pdf.add_page()
            _draw_header()
            pdf.set_font("Helvetica", "", 7.5)

        fill = idx % 2 == 1
        if fill:
            pdf.set_fill_color(246, 247, 245)
        pdf.set_text_color(24, 32, 28)
        pdf.set_draw_color(228, 232, 229)

        x_start = pdf.get_x()
        y_start = pdf.get_y()
        for i, v in enumerate(vals):
            x = x_start + i * col_w
            pdf.rect(x, y_start, col_w, row_h, style="DF" if fill else "D")
            pdf.set_xy(x + 1.0, y_start + 1.0)
            pdf.multi_cell(col_w - 2.0, line_h, v, border=0)
        pdf.set_xy(x_start, y_start + row_h)

    out = pdf.output()
    return bytes(out) if isinstance(out, (bytes, bytearray)) else out.encode("latin-1")


def build_governance_issue_report(enriched_df: pd.DataFrame) -> pd.DataFrame:
    if enriched_df.empty:
        return pd.DataFrame()
    issues = enriched_df[enriched_df["Requires Review"] == "Yes"].copy()
    order = {"High Risk": 1, "Medium Risk": 2, "Low Risk": 3}
    issues["_p"] = issues["Consent Risk Level"].map(order).fillna(4)
    issues = issues.sort_values(by=["_p", "Record ID"]).drop(columns=["_p"])
    cols = [
        "Record ID", "Data Asset Name", "Department", "Data Owner",
        "Consent Status", "Consent Risk Level", "Data Sharing Category",
        "Third-Party Recipient", "Risk Reason",
    ]
    return issues[[c for c in cols if c in issues.columns]]


def build_consent_monitoring_report(enriched_df: pd.DataFrame) -> pd.DataFrame:
    cols = [
        "Record ID", "Data Asset Name", "Data Owner", "Department",
        "Consent Status", "Consent Date", "Consent Expiry Date",
        "Days to Expiry", "Consent Risk Level", "Processing Purpose", "Risk Reason",
    ]
    return enriched_df[[c for c in cols if c in enriched_df.columns]].copy()
