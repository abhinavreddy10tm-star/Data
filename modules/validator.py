from datetime import datetime
import pandas as pd
from modules.data_manager import VALID_CONSENT_STATUSES, VALID_SHARING_CATEGORIES

MANDATORY_FIELDS = [
    "Record ID", "Data Asset Name", "Data Category", "Data Owner", "Department",
    "Collection Date", "Consent Status", "Processing Purpose", "Data Sharing Category",
]
DATE_FIELDS = ["Collection Date", "Consent Date", "Consent Expiry Date", "Last Reviewed Date"]

_HIGH_SEVERITY_MANDATORY = {"Record ID", "Data Owner", "Processing Purpose", "Consent Status"}
_VALID_CONSENT_SET = set(VALID_CONSENT_STATUSES)
_VALID_SHARING_SET = set(VALID_SHARING_CATEGORIES)
_EXTERNAL_SHARING_SET = {"External Sharing", "Third-Party Sharing"}
_BLANK_RECIPIENT_SET = {"", "None", "N/A"}


def _valid_date(val: str) -> bool:
    if not val or not str(val).strip():
        return True
    try:
        datetime.strptime(str(val).strip(), "%Y-%m-%d")
        return True
    except ValueError:
        return False


def run_validation(df: pd.DataFrame, reference_date: datetime | None = None) -> tuple[pd.DataFrame, dict]:
    ref = reference_date or datetime.now()
    empty_cols = ["Record ID", "Issue Type", "Severity", "Field", "Description"]
    if df.empty:
        return pd.DataFrame(columns=empty_cols), {
            "total_records": 0, "total_issues": 0, "records_with_issues": 0,
            "duplicate_ids": 0, "missing_owners": 0, "missing_purposes": 0,
            "invalid_dates": 0, "missing_recipients": 0,
        }

    issues = []
    rid_series = df["Record ID"].fillna("").astype(str)
    dup_mask = rid_series.duplicated(keep=False) & (rid_series.str.strip() != "")
    dup_ids = rid_series.loc[dup_mask].unique().tolist()
    for rid in dup_ids:
        issues.append({
            "Record ID": rid, "Issue Type": "Duplicate Record ID",
            "Severity": "High", "Field": "Record ID",
            "Description": f"Duplicate ID '{rid}'.",
        })

    def _col(name: str) -> list[str]:
        if name in df.columns:
            return df[name].fillna("").astype(str).str.strip().tolist()
        return [""] * len(df)

    # Pre-parse all date fields in bulk for fast validation
    parsed_dates = {}
    date_raw_cols = {}
    for dfield in DATE_FIELDS:
        raw_list = _col(dfield)
        date_raw_cols[dfield] = raw_list
        parsed_dates[dfield] = pd.to_datetime(raw_list, format="%Y-%m-%d", errors="coerce")

    rids = rid_series.tolist()
    mandatory_cols = [(field, _col(field), "High" if field in _HIGH_SEVERITY_MANDATORY else "Medium") for field in MANDATORY_FIELDS]
    c_statuses = _col("Consent Status")
    sharings = _col("Data Sharing Category")
    recipients = _col("Third-Party Recipient")
    exp_raws = date_raw_cols["Consent Expiry Date"]
    exp_parsed = parsed_dates["Consent Expiry Date"]
    ref_ts = pd.Timestamp(ref)

    for idx in range(len(df)):
        rid = rids[idx] or "UNKNOWN"
        for field, values, sev in mandatory_cols:
            if not values[idx]:
                issues.append({
                    "Record ID": rid, "Issue Type": "Missing Mandatory Field",
                    "Severity": sev, "Field": field,
                    "Description": f"Blank '{field}'.",
                })
        for dfield in DATE_FIELDS:
            val = date_raw_cols[dfield][idx]
            if val and pd.isna(parsed_dates[dfield][idx]):
                issues.append({
                    "Record ID": rid, "Issue Type": "Invalid Date Format",
                    "Severity": "Medium", "Field": dfield,
                    "Description": f"Invalid date '{val}'.",
                })
        c_status = c_statuses[idx]
        if c_status and c_status not in _VALID_CONSENT_SET:
            issues.append({
                "Record ID": rid, "Issue Type": "Invalid Consent Status",
                "Severity": "High", "Field": "Consent Status",
                "Description": f"Unknown status '{c_status}'.",
            })
        exp_ts = exp_parsed[idx]
        if c_status == "Valid" and exp_raws[idx] and not pd.isna(exp_ts) and exp_ts < ref_ts:
            issues.append({
                "Record ID": rid, "Issue Type": "Expired Consent Marked Valid",
                "Severity": "High", "Field": "Consent Expiry Date",
                "Description": f"Expiry {exp_raws[idx]} passed.",
            })
        sharing = sharings[idx]
        rec = recipients[idx]
        if sharing in _EXTERNAL_SHARING_SET and rec in _BLANK_RECIPIENT_SET:
            issues.append({
                "Record ID": rid, "Issue Type": "Missing Third-Party Recipient",
                "Severity": "High", "Field": "Third-Party Recipient",
                "Description": "Missing recipient for external/third-party sharing.",
            })
        if sharing and sharing not in _VALID_SHARING_SET:
            issues.append({
                "Record ID": rid, "Issue Type": "Invalid Sharing Category",
                "Severity": "Medium", "Field": "Data Sharing Category",
                "Description": f"Unknown sharing '{sharing}'.",
            })

    issues_df = pd.DataFrame(issues) if issues else pd.DataFrame(columns=empty_cols)
    summary = {
        "total_records": len(df),
        "total_issues": len(issues_df),
        "records_with_issues": int(issues_df["Record ID"].nunique()) if not issues_df.empty else 0,
        "duplicate_ids": len(dup_ids),
        "missing_owners": int((df["Data Owner"].fillna("").astype(str).str.strip() == "").sum()),
        "missing_purposes": int((df["Processing Purpose"].fillna("").astype(str).str.strip() == "").sum()),
        "invalid_dates": int((issues_df["Issue Type"] == "Invalid Date Format").sum()) if not issues_df.empty else 0,
        "missing_recipients": int((issues_df["Issue Type"] == "Missing Third-Party Recipient").sum()) if not issues_df.empty else 0,
    }
    return issues_df, summary
