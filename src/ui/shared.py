"""Safe presentation primitives and navigation callbacks."""

from html import escape
from datetime import datetime
import streamlit as st

from src.diagnosis import usd

PAGES = ["Command Center", "Exception Workbench", "Shipment Explorer", "Data Hub", "Communications",
         "Recovery Center", "Audit History", "Failure Simulation", "Ops Assistant", "Reports"]
TYPES = {"SLA_BREACH": "SLA breach", "STALLED_SHIPMENT": "Stalled shipment",
         "BILLING_OVERCHARGE": "Billing overcharge", "ORPHAN_CONFLICT": "Orphan or conflict"}
SOURCES = {"orders": "ERP orders", "tracking": "Carrier tracking", "invoices": "Billing ledger"}


def stamp(value):
    return datetime.fromisoformat(value).strftime("%d %b %Y · %H:%M:%S") if value else "Unavailable"


def header(title, note=""):
    st.html(f'<div class="section">{escape(title)}</div><div class="note">{escape(note)}</div>')


def change(**values):
    st.session_state.update(values)


def link(label, page, key, **values):
    st.button(label, key=key, type="tertiary", icon=":material/arrow_forward:",
              on_click=change, kwargs=dict(page=page, **values))


def amount(summary):
    return usd(summary["total_risk_cents"]) if summary["has_quantified"] else (
        "Unknown" if summary["unknown_count"] else "$0.00")


def table(rows, height="auto"):
    if rows:
        st.dataframe(rows, hide_index=True, width="stretch", height=height, row_height=34)
    else:
        st.caption("No records in this view.")


def queue(rows, key):
    """Select a row to open the same case under the current investigation scope."""
    st.caption("Select a row to investigate its evidence and review an email draft.")
    items = [{"Order / case": c["order_id"], "Issue": c["subtype"].replace("_"," ").title(),
              "Carrier": c["carrier_code"], "Exposure": usd(c["allocated_cents"]),
              "Severity": c["severity"], "Workflow": c["workflow_state"].replace("_"," ").title()}
             for c in rows]
    if not items:
        st.info("No matching exceptions. Check the active filters or search term.")
        return

    def pick():
        selection = st.session_state[key].selection.rows
        if selection and selection[0] < len(rows):
            change(page=1, case_id=rows[selection[0]]["exception_id"])

    st.dataframe(items, hide_index=True, width="stretch", row_height=34, height=min(246, 40 + 34 * len(items)),
                 key=key, on_select=pick, selection_mode="single-row")
