import random
from datetime import datetime,timedelta
from main import Base,engine,SessionLocal,Ticket
Base.metadata.create_all(engine)
random.seed(42); db=SessionLocal()
if db.query(Ticket).count()==0:
    now=datetime.utcnow(); batch=[]
    for i in range(1,501):
        priority=random.choices(["low","medium","high","critical"],[20,45,27,8])[0]
        sla={"low":72,"medium":48,"high":24,"critical":8}[priority]
        resolution=max(.2,random.gauss(sla*.62,sla*.35))
        status=random.choices(["resolved","open","pending","closed"],[62,18,12,8])[0]
        batch.append(Ticket(ticket_id=f"TKT-{i:05d}",customer_id=f"CUST-{random.randint(1,150):04d}",
          created_at=now-timedelta(days=random.randint(0,29),hours=random.randint(0,23)),
          priority=priority,category=random.choice(["Billing","Technical","Account","Delivery","Refund"]),
          channel=random.choice(["email","web","phone","chat"]),status=status,
          team=random.choice(["North","South","Enterprise","General"]),agent=f"Agent-{random.randint(1,20):02d}",
          resolution_hours=round(resolution,2),sla_hours=sla,sentiment=random.choice(["positive","neutral","negative"]),
          sla_breached=status in ["resolved","closed"] and resolution>sla))
    db.add_all(batch);db.commit();print("Seeded 500 synthetic tickets.")
else: print("Demo seed skipped; records already exist.")
db.close()
