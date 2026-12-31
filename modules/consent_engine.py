from datetime import datetime
import pandas as pd

EXPIRY_WARNING_DAYS = 30


def _compute_days_left(exp_series: pd.Series, ref: datetime) -> list[int | None]:
    """Parse YYYY-MM-DD expiry strings in bulk and compute exact integer day deltas."""
    cleaned = exp_series.astype(str).str.strip()
    parsed = pd.to_datetime(cleaned, format="%Y-%m-%d", errors="coerce")
    ref_ts = pd.Timestamp(ref)
    delta_days = (parsed - ref_ts).dt.days
    return [None if pd.isna(d) else int(d) for d in delta_days]


def enrich_consent_risk(df: pd.DataFrame, reference_date: datetime | None = None) -> pd.DataFrame:
    ref = reference_date or datetime.now()
    out = df.copy()
    if out.empty:
        out["Consent Risk Level"] = pd.Series(dtype="object")
        out["Days to Expiry"] = pd.Series(dtype="float64")
        out["Requires Review"] = pd.Series(dtype="object")
        out["Risk Reason"] = pd.Series(dtype="object")
        return out

    def _col(name: str) -> list[str]:
        if name in out.columns:
            return out[name].fillna("").astype(str).str.strip().tolist()
        return [""] * len(out)

    statuses = _col("Consent Status")
    c_dates = _col("Consent Date")
    owners = _col("Data Owner")
    purposes = _col("Processing Purpose")
    sharings = _col("Data Sharing Category")
    recipients = _col("Third-Party Recipient")
    rec_statuses = _col("Record Status")
    days_list = _compute_days_left(
        out["Consent Expiry Date"] if "Consent Expiry Date" in out.columns else pd.Series([""] * len(out)),
        ref,
    )

    risks, flags, reasons = [], [], []
    invalid_statuses = {"Missing", "Expired", "Withdrawn"}
    external_sharings = {"External Sharing", "Third-Party Sharing"}
    blank_recipients = {"", "None", "N/A"}

    for status, c_date, days_left, owner, purpose, sharing, rec, rec_status in zip(
        statuses, c_dates, days_list, owners, purposes, sharings, recipients, rec_statuses
    ):
        r_list = []
        risk = "Low Risk"
        if status in invalid_statuses:
            risk = "High Risk"
            r_list.append(f"Consent is {status} (review lawful basis)")
        elif status == "Pending":
            risk = "Medium Risk"
            r_list.append("Consent pending")
        elif status == "Valid":
            if days_left is not None and days_left < 0:
                risk = "High Risk"
                r_list.append("Marked Valid but expired")
            elif days_left is not None and days_left <= EXPIRY_WARNING_DAYS:
                risk = "Medium Risk"
                r_list.append(f"Expires in {days_left} days")
            elif not c_date:
                risk = "Medium Risk"
                r_list.append("Missing Consent Date")
        if not owner:
            if risk == "Low Risk":
                risk = "Medium Risk"
            r_list.append("Missing Data Owner")
        if not purpose:
            if risk == "Low Risk":
                risk = "Medium Risk"
            r_list.append("Missing Processing Purpose")
        if sharing in external_sharings and rec in blank_recipients:
            risk = "High Risk"
            r_list.append("Missing Third-Party Recipient")

        needs_review = "Yes" if (risk in ("Medium Risk", "High Risk") or rec_status == "Under Review") else "No"
        risks.append(risk)
        flags.append(needs_review)
        reasons.append("; ".join(r_list) if r_list else "OK")

    out["Consent Risk Level"] = risks
    out["Days to Expiry"] = days_list
    out["Requires Review"] = flags
    out["Risk Reason"] = reasons
    return out


def get_expiring_consent(df: pd.DataFrame, warning_days: int = EXPIRY_WARNING_DAYS) -> pd.DataFrame:
    if df.empty or "Days to Expiry" not in df.columns:
        return df.iloc[0:0]
    m = (
        (df["Consent Status"] == "Valid")
        & df["Days to Expiry"].notna()
        & (df["Days to Expiry"] >= 0)
        & (df["Days to Expiry"] <= warning_days)
    )
    return df.loc[m].sort_values(by="Days to Expiry")
