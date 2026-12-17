import os, csv, io, random
from datetime import datetime, timedelta
from fastapi import FastAPI, Depends, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, Boolean, func, desc
from sqlalchemy.orm import declarative_base, sessionmaker, Session

URL = os.getenv("DATABASE_URL", "sqlite:///./operations.db")
engine = create_engine(URL, connect_args={"check_same_thread": False} if URL.startswith("sqlite") else {}, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()

class Ticket(Base):
    __tablename__ = "tickets"
    id = Column(Integer, primary_key=True)
    ticket_id = Column(String(80), unique=True, index=True, nullable=False)
    customer_id = Column(String(80), default="CUST-DEMO")
    created_at = Column(DateTime, index=True, nullable=False)
    priority = Column(String(20), index=True, nullable=False)
    category = Column(String(80), nullable=False)
    channel = Column(String(40), nullable=False)
    status = Column(String(20), index=True, nullable=False)
    team = Column(String(80), index=True, nullable=False)
    agent = Column(String(80), default="Unassigned")
    resolution_hours = Column(Float, default=0)
    sla_hours = Column(Float, default=24)
    sentiment = Column(String(20), default="neutral")
    sla_breached = Column(Boolean, default=False)

class ImportLog(Base):
    __tablename__ = "import_logs"
    id = Column(Integer, primary_key=True)
    filename = Column(String(255))
    imported_at = Column(DateTime, default=datetime.utcnow)
    total_rows = Column(Integer, default=0)
    inserted_rows = Column(Integer, default=0)
    rejected_rows = Column(Integer, default=0)

Base.metadata.create_all(engine)
app = FastAPI(title="Operations Intelligence Platform", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173").split(","),
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

def get_db():
    db = SessionLocal()
    try: yield db
    finally: db.close()

def as_dict(t):
    return {"ticket_id":t.ticket_id,"customer_id":t.customer_id,"created_at":t.created_at.isoformat(),
            "priority":t.priority,"category":t.category,"channel":t.channel,"status":t.status,
            "team":t.team,"agent":t.agent,"resolution_hours":t.resolution_hours,
            "sla_hours":t.sla_hours,"sla_breached":t.sla_breached,"sentiment":t.sentiment}

@app.get("/api/v1/health")
def health(): return {"status":"healthy"}

@app.get("/api/v1/dashboard/summary")
def summary(db:Session=Depends(get_db)):
    total=db.query(func.count(Ticket.id)).scalar() or 0
    resolved=db.query(func.count(Ticket.id)).filter(Ticket.status.in_(["resolved","closed"])).scalar() or 0
    opened=db.query(func.count(Ticket.id)).filter(Ticket.status.in_(["open","pending"])).scalar() or 0
    breached=db.query(func.count(Ticket.id)).filter(Ticket.status.in_(["resolved","closed"]),Ticket.sla_breached.is_(True)).scalar() or 0
    avg=db.query(func.avg(Ticket.resolution_hours)).filter(Ticket.status.in_(["resolved","closed"])).scalar()
    return {"total_tickets":total,"resolved_tickets":resolved,"open_tickets":opened,
            "sla_compliance":round((resolved-breached)*100/resolved,1) if resolved else 0,
            "sla_breaches":breached,"avg_resolution_hours":round(float(avg or 0),2)}

@app.get("/api/v1/dashboard/trends")
def trends(db:Session=Depends(get_db)):
    rows=db.query(func.date(Ticket.created_at),func.count(Ticket.id)).group_by(func.date(Ticket.created_at)).order_by(func.date(Ticket.created_at)).all()
    return [{"date":str(d),"tickets":n} for d,n in rows]

@app.get("/api/v1/tickets")
def tickets(q:str="",status:str="",priority:str="",limit:int=100,offset:int=0,db:Session=Depends(get_db)):
    query=db.query(Ticket)
    if q: query=query.filter((Ticket.ticket_id.ilike(f"%{q}%"))|(Ticket.category.ilike(f"%{q}%"))|(Ticket.team.ilike(f"%{q}%")))
    if status: query=query.filter(Ticket.status==status.lower())
    if priority: query=query.filter(Ticket.priority==priority.lower())
    rows=query.order_by(desc(Ticket.created_at)).offset(max(offset,0)).limit(min(max(limit,1),500)).all()
    return {"items":[as_dict(x) for x in rows],"limit":limit,"offset":offset}

@app.post("/api/v1/data/import")
async def import_csv(file:UploadFile=File(...),db:Session=Depends(get_db)):
    if not file.filename.lower().endswith(".csv"): raise HTTPException(400,"Upload a CSV file")
    raw=await file.read()
    if len(raw)>10*1024*1024: raise HTTPException(413,"File exceeds 10 MB")
    try: reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    except UnicodeDecodeError: raise HTTPException(400,"CSV must be UTF-8")
    required={"ticket_id","created_at","priority","category","channel","status","team","resolution_hours","sla_hours"}
    missing=required-set(reader.fieldnames or [])
    if missing: raise HTTPException(400,"Missing columns: "+", ".join(sorted(missing)))
    rows=list(reader); inserted=0; rejected=0; errors=[]
    for line,row in enumerate(rows,start=2):
        try:
            tid=(row.get("ticket_id") or "").strip()
            if not tid or db.query(Ticket).filter_by(ticket_id=tid).first(): raise ValueError("empty or duplicate ticket_id")
            dt=datetime.fromisoformat(row["created_at"].replace("Z","+00:00")).replace(tzinfo=None)
            priority=row["priority"].strip().lower(); status=row["status"].strip().lower()
            if priority not in {"low","medium","high","critical"}: raise ValueError("invalid priority")
            if status not in {"open","pending","resolved","closed"}: raise ValueError("invalid status")
            resolution=float(row["resolution_hours"] or 0); sla=float(row["sla_hours"])
            if resolution<0 or sla<=0: raise ValueError("invalid time values")
            db.add(Ticket(ticket_id=tid,customer_id=row.get("customer_id") or "CUST-IMPORT",created_at=dt,
                priority=priority,category=(row["category"] or "Uncategorized").strip(),channel=row["channel"].strip().lower(),
                status=status,team=(row["team"] or "General").strip(),agent=row.get("agent") or "Unassigned",
                resolution_hours=resolution,sla_hours=sla,sentiment=row.get("sentiment") or "neutral",
                sla_breached=status in {"resolved","closed"} and resolution>sla))
            db.flush(); inserted+=1
        except Exception as exc:
            db.rollback(); rejected+=1
            if len(errors)<10: errors.append(f"Row {line}: {exc}")
    db.commit()
    log=ImportLog(filename=file.filename,total_rows=len(rows),inserted_rows=inserted,rejected_rows=rejected)
    db.add(log); db.commit()
    return {"import_id":log.id,"total_rows":len(rows),"inserted_rows":inserted,"rejected_rows":rejected,"errors":errors}

@app.get("/api/v1/data/imports")
def imports(db:Session=Depends(get_db)):
    return [{"id":x.id,"filename":x.filename,"total_rows":x.total_rows,"inserted_rows":x.inserted_rows,
             "rejected_rows":x.rejected_rows,"imported_at":x.imported_at.isoformat()} for x in db.query(ImportLog).order_by(desc(ImportLog.id)).limit(50)]

@app.get("/api/v1/data-quality/summary")
def quality(db:Session=Depends(get_db)):
    total=db.query(Ticket).count()
    missing=db.query(Ticket).filter((Ticket.ticket_id=="")|(Ticket.category=="")).count()
    duplicates=total-db.query(Ticket.ticket_id).distinct().count()
    return {"total_records":total,"valid_records":max(total-missing-duplicates,0),"missing_or_invalid":missing,
            "duplicate_ids":duplicates,"quality_score":round(max(total-missing-duplicates,0)*100/total,1) if total else 0}

@app.post("/api/v1/predictions/sla")
def predict(payload:dict,db:Session=Depends(get_db)):
    priority=str(payload.get("priority","medium")).lower()
    if priority not in {"low","medium","high","critical"}: raise HTTPException(422,"Invalid priority")
    backlog=max(0,int(payload.get("team_backlog",0)))
    risk={"low":.08,"medium":.18,"high":.32,"critical":.42}[priority]+min(backlog/500,.30)
    if str(payload.get("channel","")).lower()=="email": risk+=.08
    hour=int(payload.get("hour_created",12))
    if hour>=18 or hour<=6: risk+=.06
    risk=min(max(risk,.02),.98)
    return {"risk_probability":round(risk,3),"risk_level":"HIGH" if risk>=.65 else "MEDIUM" if risk>=.35 else "LOW",
            "model_version":"baseline-heuristic-1.0","note":"Rule-based demo score, not a trained or calibrated ML probability."}

@app.get("/api/v1/forecast/volume")
def volume(db:Session=Depends(get_db)):
    rows=db.query(func.date(Ticket.created_at),func.count(Ticket.id)).group_by(func.date(Ticket.created_at)).order_by(func.date(Ticket.created_at).desc()).limit(14).all()
    vals=[n for _,n in reversed(rows)]; avg=sum(vals[-7:])/len(vals[-7:]) if vals else 0
    return {"method":"7-day moving-average baseline","items":[{"date":(datetime.utcnow().date()+timedelta(days=i)).isoformat(),
            "forecast_tickets":round(avg*(1+.025*((i%3)-1)))} for i in range(1,8)],
            "note":"Validate with a chronological holdout before operational use."}

@app.get("/api/v1/analytics/teams")
def teams(db:Session=Depends(get_db)):
    rows=db.query(Ticket.team,func.count(Ticket.id),func.sum(Ticket.sla_breached.cast(Integer))).group_by(Ticket.team).all()
    return [{"team":team,"tickets":count,"sla_breaches":int(breaches or 0)} for team,count,breaches in rows]
