# CSSD Risk Forecaster

CSSD-to-OR Scheduling Risk Forecaster — a queueing-theory-based simulation system for predicting surgical instrument package arrival risks.

## Product Description

This system is designed for **operating room head nurses** and **CSSD (Central Sterile Supply Department) administrators** to address the core pain point of unpredictable instrument package arrival times.

### Core Features

- **Queueing Theory Simulation Engine**: SimPy discrete-event simulation modeling CSSD sterilizer queue + surgical time window constraints
- **Risk Assessment Rule Engine**: Multi-constraint risk level calculation (High/Medium/Low) + recommended handling measures
- **FastAPI REST API**: Accepts surgical schedule and package status inputs, returns risk warning list
- **Node.js/TypeScript Frontend Dashboard**: Lightweight web interface displaying risk status
- **Enterprise WeChat Push**: High-risk packages automatically pushed to CSSD administrators

### Tech Stack

- **Backend**: Python (SimPy + FastAPI)
- **Frontend**: Node.js / TypeScript (Vite + React)
- **Simulation**: SimPy discrete-event simulation (Monte Carlo method)

## Quick Start

### Install Dependencies

```bash
pip install -r requirements.txt
cd frontend && npm install
```

### Run Demo

```bash
# Start backend service
python -m uvicorn src.api_server:app --reload --port 8000

# Start frontend (another terminal)
cd frontend && npm run dev

# Or use CLI for batch evaluation
python src/cli.py risk-assessment --input data/mock_surgeries.csv --packages data/mock_packages.csv --output report.json
```

### API Endpoints

- `POST /api/risk-assessment` — Batch risk assessment
- `GET /api/surgeries/{surgery_id}/risk` — Query individual surgery risk
- `GET /api/health` — Health check

## Data Format

### Surgical Schedule CSV

| Field | Type | Description |
|------|------|-------------|
| surgery_id | string | Unique surgery identifier |
| surgery_room | string | Operating room number |
| scheduled_time | datetime | Scheduled start time |
| priority | int | Priority (1=Emergency, 2=High, 3=Normal) |

### Instrument Package Status CSV

| Field | Type | Description |
|------|------|-------------|
| package_id | string | Unique package identifier |
| surgery_id | string | Associated surgery ID |
| submitted_time | datetime | Time submitted to CSSD |
| estimated_processing_time | float | Estimated processing time (minutes) |

## How It Works

1. **Data Loading**: Parse surgical schedule and instrument package status CSV
2. **Queueing Theory Simulation**: SimPy simulates sterilizer queue, calculates package arrival probability
3. **Risk Assessment**: Calculate risk level based on timeout probability, buffer time, and surgery priority
4. **Result Output**: JSON/CSV report + optional Enterprise WeChat push

---

## Support the Author

If you find this project helpful, feel free to buy me a coffee! ☕

![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Chain | Address |
|-------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
