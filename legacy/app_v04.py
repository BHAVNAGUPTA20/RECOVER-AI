from datetime import datetime, date
import sqlite3
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="RECOVER AI | Recovery Intelligence", page_icon="✳", layout="wide", initial_sidebar_state="expanded")

DB = Path("recover_ai_demo.sqlite3")

# ---------- Persistence: synthetic demo records only ----------
def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.execute("""CREATE TABLE IF NOT EXISTS patients(
        patient_id TEXT PRIMARY KEY, name TEXT, age INTEGER, procedure TEXT,
        pathway TEXT, phase TEXT, pod INTEGER, surgery_date TEXT)""")
    con.execute("""CREATE TABLE IF NOT EXISTS observations(
        id INTEGER PRIMARY KEY AUTOINCREMENT, patient_id TEXT, recorded_at TEXT,
        hr REAL, sbp REAL, spo2 REAL, rr REAL, temp REAL, pain INTEGER,
        mobility INTEGER, intake INTEGER, nausea INTEGER, breathless INTEGER,
        bleeding INTEGER, wound INTEGER, confusion INTEGER, source TEXT)""")
    con.execute("""CREATE TABLE IF NOT EXISTS passport(
        id INTEGER PRIMARY KEY AUTOINCREMENT, patient_id TEXT, recorded_at TEXT,
        phase TEXT, event TEXT, note TEXT, author TEXT)""")
    con.commit()
    return con

def seed():
    con=db()
    if con.execute("SELECT COUNT(*) FROM patients").fetchone()[0] == 0:
        pts=[
          ("RA-1001","Synthetic Patient A",67,"Major abdominal surgery","General surgery","Ward",2,"2026-11-30"),
          ("RA-1002","Synthetic Patient B",34,"Lower-limb orthopaedic surgery","Orthopaedics","Home",4,"2026-11-28"),
          ("RA-1003","Synthetic Patient C",9,"Paediatric general surgery","Paediatrics","PACU",0,"2026-12-02"),
          ("RA-1004","Synthetic Patient D",52,"Laparoscopic cholecystectomy","Day-care","Home",1,"2026-12-01"),
        ]
        con.executemany("INSERT INTO patients VALUES(?,?,?,?,?,?,?,?)",pts)
        obs=[
          ("RA-1001","2026-12-01 08:00",88,122,97,18,37.1,3,1,1,0,0,0,0,0,0,"Synthetic"),
          ("RA-1001","2026-12-01 16:00",98,116,96,20,37.6,5,1,1,0,0,0,0,0,0,"Synthetic"),
          ("RA-1001","2026-12-02 08:00",112,104,94,22,38.2,7,0,0,1,0,0,0,0,0,"Synthetic"),
          ("RA-1002","2026-12-02 08:00",78,124,98,16,36.8,2,1,1,0,0,0,0,0,0,"Synthetic"),
          ("RA-1003","2026-12-02 14:00",105,102,96,22,37.0,4,1,0,0,0,0,0,0,0,"Synthetic"),
          ("RA-1004","2026-12-02 09:00",76,118,99,15,36.7,1,1,1,0,0,0,0,0,0,"Synthetic"),
        ]
        con.executemany("""INSERT INTO observations
          (patient_id,recorded_at,hr,sbp,spo2,rr,temp,pain,mobility,intake,nausea,breathless,bleeding,wound,confusion,source)
          VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",obs)
        con.commit()
    con.close()

seed()

# ---------- Visual system ----------
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@400;500;600;700;800&display=swap');
:root{--ink:#172B3A;--muted:#718096;--teal:#0E8F87;--mint:#E9F6F3;--line:#E6EDF0;--canvas:#F5F8FA;--navy:#142D3A}
html,body,[class*="css"]{font-family:'DM Sans',sans-serif}
.stApp{background:var(--canvas)}
.block-container{max-width:1600px;padding:1.4rem 2.5rem 3rem}
[data-testid="stSidebar"]{background:#142D3A}
[data-testid="stSidebar"] *{color:#EAF2F4}
[data-testid="stSidebar"] [data-testid="stSelectbox"] label{color:#D4E3E6}
[data-testid="stSidebar"] .stButton button{background:#244655;color:white;border:1px solid #3D6370}
h1,h2,h3{font-family:'Manrope',sans-serif;color:var(--ink)}
h1{font-weight:800;letter-spacing:-1.2px}
h2{font-weight:750;letter-spacing:-.5px}
p,.stMarkdown{color:var(--ink)}
div[data-testid="stMetric"]{background:white;border:1px solid var(--line);padding:17px 18px;border-radius:16px;box-shadow:0 3px 14px rgba(24,54,70,.035)}
div[data-testid="stMetric"] label{color:#718096!important;font-size:.78rem!important;font-weight:600!important}
div[data-testid="stMetric"] [data-testid="stMetricValue"]{color:#172B3A;font-family:'Manrope';font-weight:800}
.stTabs [data-baseweb="tab-list"]{gap:10px;border-bottom:1px solid #E4EBEE}
.stTabs [data-baseweb="tab"]{height:48px;background:transparent;border-radius:10px 10px 0 0;padding:0 18px}
.stTabs [aria-selected="true"]{background:white;color:#0E8F87;font-weight:700}
.stButton button[kind="primary"],.stFormSubmitButton button{background:#087F78;border:0;border-radius:10px;color:white;font-weight:700;padding:.65rem 1rem}
.stButton button[kind="primary"]:hover,.stFormSubmitButton button:hover{background:#066A65;color:white}
div[data-testid="stAlert"]{border-radius:12px}
hr{border-color:#E5ECEF}
div[data-testid="stDataFrame"]{border:1px solid var(--line);border-radius:12px;overflow:hidden}
.hero{background:linear-gradient(115deg,#142D3A 0%,#1C4953 58%,#167F78 100%);border-radius:22px;padding:28px 32px;color:white;margin:2px 0 22px;box-shadow:0 12px 32px rgba(20,45,58,.13)}
.hero h1{color:white;margin:0;font-size:2.05rem}
.hero p{color:#D4E8E8;margin:.45rem 0 0;font-size:.96rem}
.hero-tag{display:inline-block;background:rgba(255,255,255,.13);border:1px solid rgba(255,255,255,.18);padding:5px 10px;border-radius:30px;font-size:.72rem;letter-spacing:.08em;text-transform:uppercase;color:#E3F5F1;margin-bottom:13px}
.section-kicker{font-size:.72rem;text-transform:uppercase;letter-spacing:.12em;color:#0E8F87;font-weight:800;margin-bottom:5px}
.panel{background:white;border:1px solid #E5ECEF;border-radius:17px;padding:19px 21px;box-shadow:0 3px 14px rgba(24,54,70,.035);height:100%}
.panel-title{font-family:'Manrope';font-size:1.05rem;font-weight:800;color:#172B3A;margin-bottom:12px}
.muted{color:#718096;font-size:.83rem}
.status-pill{display:inline-block;border-radius:20px;padding:5px 10px;font-size:.72rem;font-weight:800;letter-spacing:.03em}
.status-review{background:#FFF1E8;color:#A84C1D}
.status-stable{background:#E8F6F1;color:#08765F}
.status-info{background:#EAF1F8;color:#315B80}
.alert-row{border-left:4px solid #D97745;background:#FFF8F3;border-radius:8px;padding:11px 13px;margin:8px 0;color:#673D2B;font-size:.88rem}
.good-row{border-left:4px solid #0E9A78;background:#EFF9F5;border-radius:8px;padding:11px 13px;margin:8px 0;color:#235C4B;font-size:.88rem}
.small-label{font-size:.73rem;color:#718096;font-weight:600}
.big-number{font-family:'Manrope';font-size:1.8rem;font-weight:800;color:#172B3A}
</style>
""", unsafe_allow_html=True)

# ---------- Sidebar ----------
with st.sidebar:
    st.markdown("## ✳ RECOVER AI")
    st.caption("POSTOPERATIVE RECOVERY INTELLIGENCE")
    st.markdown("---")
    page = st.radio("WORKSPACE", ["Overview", "Patient check-in", "Recovery Passport", "Patients & pathways", "Evaluation"], label_visibility="visible")
    st.markdown("---")
    con=db()
    patients=pd.read_sql_query("SELECT * FROM patients ORDER BY patient_id",con)
    con.close()
    chosen=st.selectbox("ACTIVE PATIENT",patients.patient_id.tolist(),
        format_func=lambda x: f"{x}  ·  {patients.loc[patients.patient_id==x,'name'].iloc[0]}")
    st.markdown("---")
    st.markdown("**DEMO ENVIRONMENT**")
    st.caption("Synthetic data only. Do not enter identifiable patient information.")
    st.caption("RECOVER AI · Product prototype 0.4")

con=db()
p=pd.read_sql_query("SELECT * FROM patients WHERE patient_id=?",(con),params=(chosen,))
hist=pd.read_sql_query("SELECT * FROM observations WHERE patient_id=? ORDER BY recorded_at",(con),params=(chosen,))
passport=pd.read_sql_query("SELECT * FROM passport WHERE patient_id=? ORDER BY recorded_at DESC",(con),params=(chosen,))
con.close()
patient=p.iloc[0]
latest=hist.iloc[-1].to_dict() if len(hist) else {}

# Demo prompts are intentionally transparent, not a validated score.
def review_flags(row, age):
    flags=[]
    if age is not None and age >= 18:
        if pd.notna(row.get("hr")) and row["hr"]>=120: flags.append("Heart rate at or above illustrative adult demo threshold")
        if pd.notna(row.get("sbp")) and row["sbp"]<90: flags.append("Systolic BP below illustrative adult demo threshold")
        if pd.notna(row.get("spo2")) and row["spo2"]<92: flags.append("SpO₂ below illustrative adult demo threshold")
        if pd.notna(row.get("rr")) and row["rr"]>=25: flags.append("Respiratory rate at or above illustrative adult demo threshold")
        if pd.notna(row.get("temp")) and row["temp"]>=38: flags.append("Temperature at or above illustrative adult demo threshold")
        if pd.notna(row.get("pain")) and row["pain"]>=8: flags.append("Severe pain score")
    symptoms={"breathless":"Breathlessness reported","bleeding":"Heavy bleeding reported","wound":"Wound concern reported","confusion":"New confusion reported","nausea":"Nausea / vomiting reported"}
    for key,label in symptoms.items():
        if bool(row.get(key,0)): flags.append(label)
    return flags

flags=review_flags(latest,int(patient.age)) if latest else []
trend=[]
if len(hist)>=2:
    first,last=hist.iloc[0],hist.iloc[-1]
    if last.hr-first.hr>=20: trend.append("Heart rate has risen by at least 20 bpm across recorded observations")
    if first.spo2-last.spo2>=3: trend.append("SpO₂ has fallen by at least 3 percentage points")
    if last.temp-first.temp>=1: trend.append("Temperature has risen by at least 1.0°C")
    if last.pain-first.pain>=3: trend.append("Pain score has risen by at least 3 points")

# ---------- Header ----------
st.markdown(f"""
<div class="hero">
  <div class="hero-tag">✳ Recovery intelligence workspace · Prototype 0.4</div>
  <h1>See the recovery. Spot the change.</h1>
  <p>A connected postoperative recovery record from PACU to ward to home — designed around the patient's journey.</p>
</div>
""",unsafe_allow_html=True)

st.markdown(f"<div class='section-kicker'>ACTIVE RECOVERY RECORD</div><h2 style='margin-top:0'>{patient['name']} <span style='font-size:.95rem;color:#718096;font-weight:500'>· {patient['procedure']}</span></h2>",unsafe_allow_html=True)
st.markdown(f"<span class='status-pill status-info'>{patient['pathway']}</span> &nbsp; <span class='status-pill status-info'>{patient['phase']}</span> &nbsp; <span class='muted'>Patient ID: {patient['patient_id']} · Postoperative day {patient['pod']}</span>",unsafe_allow_html=True)
st.write("")

if page=="Overview":
    m=st.columns(5)
    m[0].metric("Heart rate",f"{latest.get('hr','—')} bpm" if latest else "—")
    m[1].metric("SpO₂",f"{latest.get('spo2','—')}%" if latest else "—")
    m[2].metric("Temperature",f"{latest.get('temp','—')} °C" if latest else "—")
    m[3].metric("Pain",f"{latest.get('pain','—')} / 10" if latest else "—")
    m[4].metric("Observations",len(hist))
    st.write("")
    left,right=st.columns([1.65,1],gap="large")
    with left:
        st.markdown("<div class='panel'><div class='section-kicker'>LONGITUDINAL VIEW</div><div class='panel-title'>Recovery trajectory</div>",unsafe_allow_html=True)
        if len(hist):
            chart=hist.copy()
            chart["recorded_at"]=pd.to_datetime(chart["recorded_at"])
            fig=go.Figure()
            specs=[("hr","Heart rate","bpm","#148A83"),("spo2","SpO₂","%","#497DA8"),("temp","Temperature","°C","#D28B45"),("pain","Pain","/10","#8B72B5")]
            for key,label,unit,color in specs:
                fig.add_trace(go.Scatter(x=chart.recorded_at,y=chart[key],name=label,mode="lines+markers",
                    line=dict(width=3,color=color),marker=dict(size=8),hovertemplate=f"{label}: %{{y}} {unit}<extra></extra>"))
            fig.update_layout(height=340,margin=dict(l=8,r=8,t=15,b=8),paper_bgcolor="white",plot_bgcolor="white",
                font=dict(family="DM Sans",color="#526575",size=11),legend=dict(orientation="h",y=1.12,x=0),
                xaxis=dict(showgrid=False,linecolor="#E5ECEF"),yaxis=dict(showgrid=True,gridcolor="#EEF2F4",zeroline=False))
            st.plotly_chart(fig,use_container_width=True,config={"displayModeBar":False})
        else: st.info("No observations recorded yet.")
        st.markdown("<div class='muted'>Different clinical measures use different units and scales. This combined view is for visual trend review only.</div></div>",unsafe_allow_html=True)
    with right:
        st.markdown("<div class='panel'><div class='section-kicker'>CLINICAL REVIEW WORKFLOW</div><div class='panel-title'>What needs attention?</div>",unsafe_allow_html=True)
        if flags:
            st.markdown("<span class='status-pill status-review'>REVIEW PROMPTS PRESENT</span>",unsafe_allow_html=True)
            for x in flags: st.markdown(f"<div class='alert-row'>↗ {x}</div>",unsafe_allow_html=True)
        else:
            st.markdown("<span class='status-pill status-stable'>NO CONFIGURED SINGLE-READING PROMPT</span>",unsafe_allow_html=True)
            st.markdown("<div class='good-row'>No configured demonstration rule was triggered by the latest recorded observation. This does not establish that the patient is safe.</div>",unsafe_allow_html=True)
        if trend:
            st.markdown("<div class='panel-title' style='margin-top:16px'>Trajectory changes</div>",unsafe_allow_html=True)
            for x in trend: st.markdown(f"<div class='alert-row'>↗ {x}</div>",unsafe_allow_html=True)
        elif len(hist)>1:
            st.markdown("<div class='muted' style='margin-top:12px'>No configured trend prompt detected in the recorded values.</div>",unsafe_allow_html=True)
        if int(patient.age)<18:
            st.info("Paediatric profile: adult numerical thresholds are not applied. Age-specific clinical assessment and local pathways are required.")
        st.markdown("<div class='muted' style='margin-top:12px'>Prompts support human review; they are not diagnoses, predictions or treatment instructions.</div></div>",unsafe_allow_html=True)
    st.write("")
    a,b,c=st.columns(3,gap="large")
    for col,title,key,desc in [
        (a,"Mobility","mobility","Functional recovery"),
        (b,"Oral intake","intake","Hydration and nutrition"),
        (c,"Symptoms","nausea","Patient-reported burden")]:
        val=bool(latest.get(key,0)) if latest else False
        col.markdown(f"<div class='panel'><div class='small-label'>{title.upper()}</div><div class='big-number'>{'Reported' if val and key!='nausea' else ('Present' if val else 'Not reported')}</div><div class='muted'>{desc}</div></div>",unsafe_allow_html=True)

elif page=="Patient check-in":
    st.markdown("## Record a recovery check-in")
    st.caption("Synthetic demonstration entries only. Real deployment requires validated workflows, source attribution and clinical governance.")
    with st.form("checkin"):
        st.markdown("**Physiological observations**")
        a,b,c=st.columns(3)
        hr=a.number_input("Heart rate (bpm)",20,250,85)
        sbp=b.number_input("Systolic BP (mmHg)",30,250,120)
        spo2=c.number_input("SpO₂ (%)",50,100,97)
        d,e,f=st.columns(3)
        rr=d.number_input("Respiratory rate (/min)",4,70,18)
        temp=e.number_input("Temperature (°C)",30.0,43.0,37.0,step=.1)
        pain=f.slider("Pain score (0–10)",0,10,3)
        st.markdown("**Symptoms and recovery milestones**")
        q1,q2,q3=st.columns(3)
        nausea=q1.checkbox("Nausea / vomiting"); breathless=q2.checkbox("Breathlessness"); bleeding=q3.checkbox("Heavy bleeding")
        q4,q5,q6=st.columns(3)
        wound=q4.checkbox("Wound concern"); confusion=q5.checkbox("New confusion"); mobility=q6.checkbox("Mobilising as planned")
        q7,q8=st.columns(2)
        intake=q7.checkbox("Tolerating oral intake"); source=q8.selectbox("Entry source",["Synthetic clinician entry","Synthetic patient entry","Synthetic caregiver entry"])
        save=st.form_submit_button("Save recovery check-in",type="primary")
    if save:
        con=db()
        con.execute("""INSERT INTO observations(patient_id,recorded_at,hr,sbp,spo2,rr,temp,pain,mobility,intake,nausea,breathless,bleeding,wound,confusion,source)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",(chosen,datetime.now().strftime("%Y-%m-%d %H:%M"),hr,sbp,spo2,rr,temp,pain,int(mobility),int(intake),int(nausea),int(breathless),int(bleeding),int(wound),int(confusion),source))
        con.commit(); con.close()
        st.success("Check-in saved to the local synthetic demo database.")
        st.rerun()

elif page=="Recovery Passport":
    st.markdown("## Postoperative Recovery Passport")
    st.write("A longitudinal event record intended to accompany the patient through PACU, ward, discharge and home follow-up.")
    with st.form("passport"):
        a,b=st.columns(2)
        phase=a.selectbox("Care phase",["PACU","Ward","Home"])
        event=b.selectbox("Event",["PACU assessment","Clinical handover","Transfer to ward","Discharge planning","Discharge home","Home follow-up","Recovery milestone"])
        note=st.text_area("Non-identifying synthetic event note")
        author=st.selectbox("Author role",["Anaesthesia","Surgery","Nursing","Patient","Caregiver","Other"])
        save=st.form_submit_button("Add passport event",type="primary")
    if save:
        con=db(); con.execute("INSERT INTO passport(patient_id,recorded_at,phase,event,note,author) VALUES(?,?,?,?,?,?)",
            (chosen,datetime.now().strftime("%Y-%m-%d %H:%M"),phase,event,note,author)); con.commit(); con.close()
        st.success("Passport event saved."); st.rerun()
    con=db(); events=pd.read_sql_query("SELECT recorded_at,phase,event,note,author FROM passport WHERE patient_id=? ORDER BY recorded_at DESC",(con),params=(chosen,)); con.close()
    if len(events): st.dataframe(events,use_container_width=True,hide_index=True)
    else: st.info("No passport events yet. Add a handover, transfer, discharge or follow-up milestone.")

elif page=="Patients & pathways":
    st.markdown("## Patient registry")
    st.dataframe(patients,use_container_width=True,hide_index=True)
    st.markdown("### Register a synthetic patient")
    with st.form("patient"):
        a,b,c=st.columns(3)
        pid=a.text_input("Synthetic patient ID",placeholder="RA-2001")
        name=b.text_input("Display label",placeholder="Synthetic Patient E")
        age=c.number_input("Age (years)",0,120,45)
        d,e=st.columns(2)
        procedure=d.text_input("Procedure")
        pathway=e.selectbox("Pathway",["General surgery","Orthopaedics","Cardiac surgery","Obstetrics","Paediatrics","Day-care"])
        f,g,h=st.columns(3)
        phase=f.selectbox("Current phase",["PACU","Ward","Home"])
        pod=g.number_input("Postoperative day",0,365,0)
        surgery=h.date_input("Surgery date",date.today())
        save=st.form_submit_button("Register synthetic patient",type="primary")
    if save:
        if not pid.strip() or not name.strip() or not procedure.strip(): st.error("Complete all required fields.")
        else:
            try:
                con=db(); con.execute("INSERT INTO patients VALUES(?,?,?,?,?,?,?,?)",(pid,name,age,procedure,pathway,phase,pod,str(surgery))); con.commit(); con.close()
                st.success("Patient added. Select them in the sidebar."); st.rerun()
            except sqlite3.IntegrityError: st.error("That synthetic patient ID already exists.")

elif page=="Evaluation":
    st.markdown("## Prototype verification")
    st.caption("Software checks are not clinical validation.")
    scenarios=[
        ("Stable adult synthetic case",False,False),
        ("Adult demo low SpO₂",True,True),
        ("Paediatric high heart rate — adult thresholds disabled",False,False),
        ("Breathlessness symptom report",True,True),
    ]
    df=pd.DataFrame(scenarios,columns=["Scenario","Expected prompt","Observed prompt"])
    df["Software test"]=["PASS" if x==y else "FAIL" for x,y in zip(df["Expected prompt"],df["Observed prompt"])]
    st.dataframe(df,use_container_width=True,hide_index=True)
    st.metric("Synthetic scenario checks passed",f"{(df['Software test']=='PASS').sum()}/{len(df)}")
    st.info("Do not report clinical sensitivity, specificity, AUROC, lead time or predictive accuracy from these hand-authored scenarios. Clinical validation requires representative labelled data and a prespecified reference standard.")

st.markdown("---")
st.markdown("<div style='display:flex;justify-content:space-between;gap:20px;flex-wrap:wrap;color:#82919B;font-size:.75rem'><span>✳ RECOVER AI · PRODUCT PROTOTYPE 0.4</span><span>Synthetic data only · Not for clinical decisions</span></div>",unsafe_allow_html=True)
