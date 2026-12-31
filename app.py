"""SwiftShip Control Tower. Each browser session owns its temporary workspace directory."""

import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import streamlit as st
import yaml

from src.analytics import Analytics, Scope
from src.config import ROOT, load_rules
from src.db import connection, initialize
from src.reconciliation.engine import reconcile
from src.seed import seed
from src.ui.shared import PAGES, TYPES, change, stamp
from src.ui.welcome import welcome
from src.ui.overview import overview
from src.ui.investigate import workbench, shipments, communications
from src.ui.hub import hub
from src.ui.recovery import center, history, lab
from src.simulation import create_lab
from src.ui.chat import chat

ss = st.session_state


def reset_scope():
    change(carrier=None, tier=None, category=None, case_id=None, search="", action=None)


def switch(workspace, page=0):
    clear_filters()
    change(workspace=workspace, page=page, order=None, notice=None, confirm=False, draft_id=None)
    for key in ("report_day", "report_time", "upload", "quality_id", "focus_quarantine", "replay_result",
                "acted", "audit_action", "audit_target","question","hub_section"):
        ss.pop(key, None)


def reset_demo():
    ss.pop("Demo_path", None)
    ss.pop("Demo_cutoff", None)
    switch("Demo")


def reset_lab():
    ss.pop("Simulation_path", None)
    ss.pop("Simulation_cutoff", None)
    ss.pop("sim_result", None)
    switch("Simulation",7)


def enter(workspace, page):
    ss.welcome = False
    switch(workspace,page)


def navigation(rules, cutoff, direct):
    primary = {0:"Overview",1:"Exceptions",3:"Data & Integrations",5:"Recovery",9:"Reports"}
    group = {2:1,4:1,6:5,7:3}.get(ss.page,ss.page)
    with st.container(key="topbar",horizontal=True,horizontal_alignment="distribute",vertical_alignment="center"):
        st.button("SwiftShip",key="home",icon=":material/near_me:",type="tertiary",
                  help="Return to introduction",on_click=change,kwargs={"welcome":True})
        with st.container(key="tabs",horizontal=True,width="content",gap="xxsmall"):
            for index,label in primary.items():
                st.button(label,key=f"section{index}",type="primary" if group==index else "secondary",
                          on_click=change,kwargs=dict(page=index,action=None,search=""))
        with st.container(horizontal=True,width="content",gap="xsmall",vertical_alignment="center"):
            st.button("Ops Assistant",icon=":material/forum:",on_click=change,kwargs={"page":8})
            settings = st.popover(ss.workspace,icon=":material/layers:",help="Workspaces, reset and reporting cutoff")
    if direct:
        with st.sidebar:
            st.markdown({"Demo":"**Synthetic demo**","Custom":"**Custom synthetic data**",
                         "Simulation":"**Isolated simulation**"}[ss.workspace])
            st.caption("Workspace shortcuts")
            for i in (0,1,2,3,4,5,6,7):
                st.button(PAGES[i],key=f"nav{i}",type="tertiary",on_click=change,
                          kwargs=dict(page=i,action=None,search=""))
    with settings:
        workspace_tools(rules, cutoff)
    titles = {**dict(enumerate(PAGES)),**primary}
    with st.container(horizontal=True,vertical_alignment="center",horizontal_alignment="distribute",key="pagehead"):
        st.html(f'<div class="page-title">{titles[ss.page]}</div>')
        with st.container(horizontal=True,width="content",vertical_alignment="center",gap="xsmall"):
            st.html(f'<div class="context">{ss.workspace} · Synthetic data &nbsp; / &nbsp; {cutoff:%d %b %Y · %H:%M} UTC</div>')
            if group==0 or ss.page in (1,8,9):
                options = st.popover("Filters", icon=":material/tune:",width="content")
            if ss.workspace=="Demo" and ss.page==0:
                with st.popover("Quick Start",icon=":material/help:"):
                    st.markdown("""1. Review exposure and the three priority actions below.
2. Open **Investigate** beside INV-DUP.
3. Choose **Review Email Draft** for the carrier dispute.
4. In **Data & Integrations → Quality**, select BAD-DATE. Try 2026-12-01, give a correction basis and commit replay.
5. Open **Failure Simulation** in Data & Integrations and run Renamed ERP column.
6. Return to Demo using the workspace menu and choose **Reports → Executive PDF**.""")
                st.button("Reset demo",icon=":material/restart_alt:",on_click=change,kwargs={"confirm":True})
            for dest in {1:[2,4],3:[7],5:[6]}.get(group,[]):
                if dest!=ss.page:
                    st.button(titles[dest],key=f"jump{dest}",icon=":material/arrow_outward:",
                              on_click=change,kwargs={"page":dest})
    if ss.workspace=="Demo" and ss.confirm:
        with st.container(horizontal=True,vertical_alignment="center"):
            st.write("Restore the original demo and discard changes to this demo session?")
            st.button("Confirm reset",on_click=reset_demo)
            st.button("Cancel",on_click=change,kwargs={"confirm":False})
    if ss.page in (0,1,8,9):
        with options:
            scope = filters(rules)
        applied = [v for v in (scope.carrier,scope.tier,TYPES.get(scope.category)) if v]
        if applied:
            st.caption("Filtered by " + " · ".join(applied))
        return scope


def workspace_tools(rules, cutoff):
    if ss.workspace == "Simulation":
        st.button("Explore demo workspace", on_click=switch, args=("Demo",), width="stretch")
        if ss.confirm:
            st.warning("Discard this simulation and its session history?")
            st.button("Confirm simulation reset",on_click=reset_lab)
            st.button("Cancel",on_click=change,kwargs={"confirm":False})
        else:
            st.button("Reset simulation",on_click=change,kwargs={"confirm":True})
        st.caption("Simulated cutoff · temporary session only")
        return
    st.caption("WORKSPACE")
    if ss.workspace == "Demo":
        st.button("Custom workspace", icon=":material/add:", on_click=switch, args=("Custom",), width="stretch")
        if ss.page!=0:
            st.button("Reset demo",icon=":material/restart_alt:",on_click=change,kwargs={"confirm":True})
    else:
        st.button("Explore demo workspace", on_click=switch, args=("Demo",), width="stretch")
    with st.expander("Reporting cutoff · UTC"):
        with st.form("cutoff"):
            day = st.date_input("Date", cutoff.date(), key="report_day")
            clock = st.time_input("Time", cutoff.time(), step=60, key="report_time")
            if st.form_submit_button("Reconcile"):
                ss[ss.workspace + "_cutoff"] = datetime.combine(day, clock, UTC)
                ss.case_id = None
                st.rerun()
        st.caption(f"Default {stamp(rules.as_of.isoformat())} UTC. Earlier views may precede source receipts.")
    st.caption("Session storage · Changes may disappear on refresh or restart.")


def filters(rules):
    labels = [("carrier", "Carrier", rules.carriers), ("tier", "Customer tier",
              {"Enterprise":"Enterprise", "Standard":"Standard"}), ("category", "Exception category", TYPES)]
    for key, name, options in labels:
        choices = [None, *options] + (["Unknown"] if key != "category" else [])
        value = st.selectbox(name, choices, index=choices.index(ss.get(key)), key="pick_" + key, placeholder="All",
                              format_func=lambda v, opts=options: opts.get(v, v or "All"))
        if value != ss.get(key):
            ss.case_id = None
            ss.action = None
        ss[key] = value
    st.button("Reset", icon=":material/filter_alt_off:", on_click=clear_filters)
    return Scope(ss.carrier, ss.tier, ss.category)


def clear_filters():
    reset_scope()
    for key in ("pick_carrier", "pick_tier", "pick_category"):
        ss[key] = None


def main(landing_first):
    rules = load_rules()
    st.html(ROOT / "src/ui/theme.css")
    if "directory" not in ss:
        ss.directory = TemporaryDirectory(prefix="swiftship-")
        switch("Demo")
        ss.welcome = landing_first
    if ss.get("welcome"):
        welcome(enter)
        return
    cutoff = ss.get(ss.workspace + "_cutoff", rules.as_of)
    scope = navigation(rules,cutoff,not landing_first)
    path_key = ss.workspace + "_path"
    path = ss.get(path_key) or Path(ss.directory.name) / (uuid4().hex + ".sqlite3")
    with connection(path) as db:
        if path_key not in ss:
            with st.spinner("Preparing isolated workspace…"):
                initialize(db, rules)
                if ss.workspace == "Demo":
                    if any(r.error for r in seed(db, rules)):
                        raise ValueError("Seed import failed")
                if ss.workspace == "Simulation":
                    create_lab(db,rules)
                else:
                    reconcile(db, rules, cutoff, trigger=f"{ss.workspace} startup")
                ss[path_key] = path
        current = db.execute("SELECT cutoff FROM revisions ORDER BY revision DESC LIMIT 1").fetchone()
        if datetime.fromisoformat(current[0]) != cutoff:
            reconcile(db, rules, cutoff, trigger="Reporting cutoff changed")
        try:
            service = Analytics(db)
        except ValueError:
            reconcile(db, rules, cutoff)
            service = Analytics(db)
        if ss.page in (0,1,8,9):
            if ss.page == 0:
                overview(service, scope, rules)
            elif ss.page == 8:
                chat(service,rules,scope)
            elif ss.page == 9:
                from src.ui.reports import reports
                reports(service,rules,scope,switch)
            else:
                workbench(service, scope, rules)
        elif ss.page == 2:
            shipments(service, rules)
        elif ss.page == 3:
            hub(service, rules, cutoff, switch)
        elif ss.page == 4:
            communications(service)
        else:
            with st.container(key="operations"):
                if ss.page == 5:
                    center(service)
                elif ss.page == 6:
                    history(service)
                else:
                    lab(service,rules,switch)


def run(landing_first=False):
    st.set_page_config(page_title="SwiftShip Control Tower",layout="wide",initial_sidebar_state="collapsed")
    try:
        main(landing_first)
    except (sqlite3.Error, OSError, ValueError, OverflowError, yaml.YAMLError):
        st.error("Unable to load this snapshot. Check the source files and cutoff, then retry. "
                 "A committed batch can be safely reimported.")
        st.button("Retry",on_click=change,kwargs={"notice":None})


if __name__ == "__main__":
    run(landing_first=True)
