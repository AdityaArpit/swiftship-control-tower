"""Gate 0 shell. No shared runtime database or placeholder business figures."""

import streamlit as st
import yaml
from pydantic import ValidationError

from src.config import load_rules


def overview() -> None:
    st.title("Operations overview")
    try:
        rules = load_rules()
    except (OSError, yaml.YAMLError, ValidationError):
        st.error("Reporting is unavailable. Check the business rules file and restart the app.")
        return

    st.caption(f"Reporting period  ·  {rules.cohort_start:%d %b} – {rules.cohort_end:%d %b %Y}"
               f"   |   As of {rules.as_of:%d %b %Y, %H:%M UTC}")
    with st.container(border=True):
        st.subheader("No shipment data loaded")
        st.write("Financial exposure and delivery performance are unavailable until the "
                 "first import. This preview has no connected feeds.")
        st.divider()
        for column, title, detail in zip(
            st.columns(3),
            ("ERP orders", "Carrier tracking", "Billing ledger"),
            ("Promises and rates", "Shipment events", "Invoices and claims"),
            strict=True,
        ):
            column.markdown(f"**{title}**")
            column.caption(detail)


st.set_page_config(page_title="SwiftShip | Control Tower", layout="wide",
                   initial_sidebar_state="expanded")
with st.sidebar:
    st.header("SwiftShip")
    st.caption("CONTROL TOWER")
    st.markdown("**Synthetic demo**")
    st.divider()
page = st.navigation([st.Page(overview, title="Overview")], position="hidden")
with st.sidebar:
    st.page_link(page, label="Overview", icon=":material/dashboard:")
page.run()
