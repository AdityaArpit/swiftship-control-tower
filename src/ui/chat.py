"""Workspace-local conversational view."""

import streamlit as st

from src.assistant import ask
from .shared import header, link, change
from .recovery import go_case

ss = st.session_state
PROMPTS = ["How much money is at risk?", "Which carrier has the highest exposure?",
           "What should we fix first?", "Why was INV-DUP flagged?", "Are any feeds stale?",
           "Which disputes have been approved?"]


def chat(a, rules, scope):
    header("Operations desk","Read-only data assistant · supported questions only · no external model or sending")
    key = "chat_" + ss[ss.workspace+"_path"].stem
    messages = ss.setdefault(key,[])
    with st.container(key="suggestions"):
        header("What would you like to investigate?" if not messages else "Suggested questions",
               f"{ss.workspace} · Revision {a.revision['revision']} · {scope.carrier or 'All carriers'} · "
               f"{scope.tier or 'All tiers'} · {(scope.category or 'All categories').replace('_',' ').title()}")
        with st.container(horizontal=True):
            for i,label in enumerate(PROMPTS):
                if "INV-DUP" in label and not any(c["facts"]["record"]=="INV-DUP" for c in a.exceptions(scope)):
                    continue
                st.button(label,key="prompt"+str(i),on_click=change,kwargs={"question":label})
    with st.expander("What can I ask?"):
        st.button("Exposure",on_click=change,kwargs={"question":PROMPTS[0]})
        st.caption("Try an order, invoice or exception ID, an SLA rate, rejected record, workflow state, "
                   "latest revision or draft request. An explicit carrier or tier overrides its filter. "
                   "Quality uses carrier only. Feed status and revisions use their own stated scopes.")
        st.button("Clear conversation",on_click=change,kwargs={key:[]})
    typed = st.chat_input("Ask about risk, a shipment, invoice or feed…",max_chars=400)
    query = ss.pop("question",None) or typed
    if query:
        previous = messages[-1][1].record if messages else ""
        result = ask(a,rules,query,scope,previous)
        messages.append((query,result))
        del messages[:-12]
    for index,(question,response) in enumerate(messages):
        with st.chat_message("user"):
            st.text(question)
        with st.chat_message("assistant",avatar=":material/route:"):
            s = response.scope
            header(response.intent.value,f"{ss.workspace} · Revision {response.revision} · {response.cutoff} · "
                   f"{s.carrier or 'All carriers'} / {s.tier or 'All tiers'} / {s.category or 'All categories'}")
            st.text(response.text)
            if index != len(messages)-1 or response.revision != a.revision["revision"]:
                st.caption("Historical answer · ask again for current evidence.")
                continue
            if response.message:
                st.code(response.message,language=None,wrap_lines=True)
                st.download_button("Download draft",response.message,"review.txt",key=f"chatfile{index}")
            if response.cases:
                selected = st.selectbox("Supporting cases",response.cases)
                with st.container(horizontal=True):
                    st.button("Investigate case",on_click=go_case,args=(selected,))
                    link("Review draft",4,"chatdraft",draft_id=selected)
            if response.destination:
                name = response.destination
                if name in ("Incidents","Quality"):
                    link("Inspect "+name,3,"chatlink",hub_section=name)
                else:
                    link("Open "+name,6 if name=="Audit" else 5,"chatlink")
            elif response.record and a.shipment(response.record) and a.shipment(response.record)["order"]:
                link("Open shipment",2,"chatship",order=response.record)
    if messages:
        st.space("large")
