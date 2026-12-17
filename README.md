# Operations Intelligence Platform (Portfolio MVP)

An end-to-end data analytics and operations intelligence platform built using Python, SQL, FastAPI, React and data analytics techniques. Features include ticket management, KPI dashboards, data quality monitoring, SLA risk analysis and ticket volume forecasting.

A runnable full-stack demo for a fictional customer-support operation:
- FastAPI + SQLAlchemy backend
- React + Vite frontend
- SQLite locally; PostgreSQL using Docker Compose
- CSV import with row validation and duplicate checks
- Operations KPIs, ticket register, data quality summary
- SLA risk baseline and seven-day ticket-volume forecast
- Synthetic demo data generator

## Option A — Run locally

Requirements: Python 3.10+, Node.js 18+, npm.

Terminal 1:
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python seed_demo.py
uvicorn main:app --reload
```
API docs: http://localhost:8000/docs

Terminal 2:
```bash
cd frontend
npm install
npm run dev
```
Open http://localhost:5173

## Option B — Docker + PostgreSQL
From the project root:
```bash
docker compose up --build
```
Frontend: http://localhost:5173  
API docs: http://localhost:8000/docs  
PostgreSQL: localhost:5432 (ops / ops_password / operations)

## Import CSV
Use the Data Import tab or:
```bash
curl -X POST http://localhost:8000/api/v1/data/import -F "file=@sample_tickets.csv"
```
Required columns: `ticket_id,created_at,priority,category,channel,status,team,resolution_hours,sla_hours`. Optional: `customer_id,agent,sentiment`.
Dates must be ISO 8601. Allowed priorities: low, medium, high, critical. Allowed statuses: open, pending, resolved, closed. Maximum upload size: 10 MB.

## Important
The SLA score is a transparent rule-based baseline, not a trained/calibrated model. The forecast is a simple moving-average baseline. The included records are synthetic. For real business use, add authentication/RBAC, Alembic migrations, background jobs, monitoring, backups, privacy controls, security review and proper chronological model validation.
