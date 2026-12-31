"""Product introduction with a locally drawn freight illustration."""
from base64 import b64encode
import streamlit as st
from src.config import ROOT


def welcome(enter):
    art = b64encode((ROOT / "src/ui/freight.svg").read_bytes()).decode()
    st.html('<div class="identity"><i></i>SwiftShip <span>Control Tower</span></div>')
    with st.container(key="hero"):
        copy, picture = st.columns([1,1.07],gap="medium",vertical_alignment="center")
        with copy:
            st.html("""<div class="intro"><div class="strap">Logistics intelligence</div>
                <h1>Find the cost of<br>every <em>exception.</em></h1>
                <p>Match orders, tracking events and freight invoices. See what went wrong, how much is at risk and where to act first.</p></div>""")
            with st.container(horizontal=True,key="launch"):
                st.button("Explore Interactive Demo",type="primary",icon=":material/arrow_forward:",
                          icon_position="right",on_click=enter,args=("Demo",0))
                st.button("Import Your Data",icon=":material/upload:",on_click=enter,args=("Custom",3))
            st.caption("No setup required  ·  Synthetic data only")
        picture.html(f'<img class="freight" alt="SwiftShip truck following a route on a city map" src="data:image/svg+xml;base64,{art}">')
    with st.container(key="process"):
        for i,(col,(title,note)) in enumerate(zip(st.columns(3),[
            ("Connect records","Match three sources by order and shipment."),
            ("Measure exposure","Check promises and rates, counting each cost once."),
            ("Take action","Review evidence, prepare disputes and track decisions.")]),1):
            col.html(f'<div class="step"><i>0{i}</i><div><strong>{title}</strong><p>{note}</p></div></div>')
