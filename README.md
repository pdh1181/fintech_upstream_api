# 📤 FinTech Upstream API

A FastAPI service that reads from the fintech data lakehouse (curated & analytics tables
produced by `fintech-pyspark-repo`), applies business-layer transformations, and exposes
clean, versioned REST + streaming endpoints consumed by downstream systems.

---

## Architecture

```
fintech-pyspark-repo  ──writes──►  Lakehouse Tables
                                         │
                              fintech-upstream-api
                                    (this repo)
                              reads ◄──┘  └──► publishes REST / SSE
                                                      │
                                         fintech-downstream-api
```

---

## 📁 Structure

```
fintech-upstream-api/
├── src/
│   ├── api/
│   │   ├── main.py               # FastAPI app factory
│   │   ├── dependencies.py       # DI: DB session, auth, rate-limit
│   │   ├── middleware.py         # Logging, CORS, request-id
│   │   └── routers/
│   │       ├── transactions.py   # /v1/transactions endpoints
│   │       ├── customers.py      # /v1/customers endpoints
│   │       ├── risk.py           # /v1/risk endpoints
│   │       ├── compliance.py     # /v1/compliance endpoints
│   │       └── health.py         # /health, /ready
│   ├── services/
│   │   ├── transaction_service.py
│   │   ├── customer_service.py
│   │   ├── risk_service.py
│   │   └── compliance_service.py
│   ├── transformers/
│   │   ├── transaction_transformer.py
│   │   ├── customer_transformer.py
│   │   └── risk_transformer.py
│   ├── models/
│   │   ├── request_models.py     # Pydantic request schemas
│   │   └── response_models.py    # Pydantic response schemas
│   ├── config/
│   │   └── settings.py
│   └── utils/
│       ├── db.py                 # SQLAlchemy / lakehouse connector
│       ├── auth.py               # API key & JWT validation
│       ├── cache.py              # Redis cache helpers
│       └── logging.py
├── tests/
├── scripts/
├── .github/workflows/ci.yml
├── Dockerfile
├── docker-compose.yml
├── pyproject.toml
└── .env.example
```

---

## 🚀 Quick Start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # fill in DB / lake credentials
uvicorn src.api.main:app --reload --port 8000
```

API docs: http://localhost:8000/docs

---

## 🔑 Authentication

All endpoints (except `/health`) require an `X-API-Key` header or a Bearer JWT.

---

## 📡 Key Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/v1/transactions` | Paginated settled transactions |
| GET | `/v1/transactions/{id}` | Single transaction detail |
| GET | `/v1/transactions/summary/daily` | Daily aggregated summary |
| POST | `/v1/transactions/batch` | Batch transaction lookup |
| GET | `/v1/customers/{token}/profile` | Customer 360 profile |
| GET | `/v1/customers/{token}/behaviour` | Behavioural analytics |
| GET | `/v1/risk/scores` | Paginated risk scores |
| GET | `/v1/risk/alerts/aml` | Open AML alerts |
| GET | `/v1/compliance/ctr` | CTR filings |
| GET | `/v1/compliance/sar` | SAR candidates |
| GET | `/v1/stream/transactions` | SSE live transaction stream |
