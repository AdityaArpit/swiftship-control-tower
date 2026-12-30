"""One-page report from the same public snapshot as the JSON download."""

from io import BytesIO
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.pagesizes import A4
from src.diagnosis import usd


def executive_pdf(report: dict) -> bytes:
    stream = BytesIO()
    page = Canvas(stream,pagesize=A4)
    page.setTitle("SwiftShip | Executive snapshot")
    page.setAuthor("SwiftShip Control Tower")
    navy, teal, slate = "#0F172A","#08786F","#475569"

    def line(x,y,value,size=10,color=navy,bold=False,width=510):
        font = "Helvetica-Bold" if bold else "Helvetica"
        size = min(size,size*width/max(1,page.stringWidth(value,font,size)))
        page.setFillColor(color)
        page.setFont(font,size)
        page.drawString(x,y,value)

    def section(y,title):
        line(40,y,title,14,teal,True)
        page.setStrokeColor("#D5DEE8")
        page.line(40,y-9,554,y-9)

    s,r = report["summary"],report["recovery"]
    page.setFillColor(navy)
    page.rect(0,715,A4[0],130,fill=1,stroke=0)
    line(40,808,"SWIFTSHIP    /    CONTROL TOWER                                      SYNTHETIC DATA",10,"#67E8DB",True)
    line(40,775,"Executive snapshot",25,"white",True)
    line(40,749,f"{report['workspace']} workspace   /   Revision {report['revision']}   /   {s['cutoff']}",10,"white")
    line(40,731,"   ·   ".join(k.title()+" = "+(v or "All") for k,v in report["scope"].items()),10,"white")
    detected = usd(s["total_risk_cents"]) if s["has_quantified"] or (
        report["visible_batches"] and not s["unknown_count"]) else "Unavailable"
    for x,title,value in [(40,"DETECTED USD",detected),
                          (238,"EXCEPTIONS",str(s["exception_count"])),(408,"UNQUANTIFIED",str(s["unknown_count"]))]:
        line(x,684,title,9,slate,True)
        line(x,655,value,20,navy,True,178)
    section(614,"Financial exposure and follow-up")
    for i,(title,cents) in enumerate([("Disputable charges",s["disputable_charge_cents"]),
            ("Assumed incurred penalties",s["incurred_penalty_cents"]),("Potential exposure",s["potential_cents"]),
            ("Approved for dispute",r["approved"]),("Submission recorded",r["submitted"])]):
        line(40,583-i*21,title,11)
        line(375,583-i*21,usd(cents),11,navy,True,175)
    line(40,472,"Approval and submission can overlap. Verified recovery is unavailable.",10,slate)
    section(432,"Service and data quality")
    sla = s["sla"]
    rate = f"{sla['numerator']} of {sla['denominator']} eligible orders ({sla['percent']}%)" if sla["denominator"] else "Unavailable"
    line(40,400,"SLA breaches    /    "+rate,11,navy,True)
    line(40,377,f"Stalled cases   {s['stalled_count']}       Open cases   {s['open_count']}       Escalated   {len(r['escalated'])}")
    line(40,354,f"Quarantined rows   {s['quarantine_open_count']}       Failed files   {s['failed_files']}       Workspace incidents   {len(report['incidents'])}")
    section(310,"Priority actions")
    if not report["actions"]:
        line(40,277,"No matching actions.")
    for i,item in enumerate(report["actions"]):
        y = 277-i*54
        impact = usd(item["total_risk_cents"]) if item["has_quantified"] else "Unknown"
        line(40,y,f"{i+1}.  {item['title']}   /   {item['owner']}   /   {impact}",11,navy,True)
        line(55,y-18,item["next_step"],10,slate)
    section(110,"Scope notes")
    line(40,80,"SLA uses carrier and tier. Quality uses carrier only. Incidents cover the workspace.",10,slate)
    line(40,62,"Detected amounts exclude unquantified risks. Review supporting evidence before acting.",10,slate)
    page.save()
    return stream.getvalue()
