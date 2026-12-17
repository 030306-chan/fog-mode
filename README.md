# Fog Mode 🚆🌫️

Winter train connection risk & alert engine built on AWS for **Winter Hacks 2026** (Bharat Builds Tour by WeMakeDevs & AWS Builder Center).

**Live App:** [https://fog-mode-p4gs7f.amplify.app](https://fog-mode-p4gs7f.amplify.app)  
**API Endpoint:** `https://jqfk6vwdy6.execute-api.ap-southeast-2.amazonaws.com/Prod`  
**Region:** `ap-southeast-2` (Sydney)

---

## The Problem
During Indian winters, dense fog frequently delays connecting trains while live tracking updates turn patchy. Travellers often discover they've missed a connection only after arriving at the transfer station.

## What Fog Mode Does
Fog Mode continuously evaluates connecting train trips using a **Fog Uncertainty Buffer** formula:

`effective_buffer = scheduled_layover - leg1_delay - platform_change_time - fog_uncertainty`

- **Patchy Data Penalty:** Adds `+2 mins` of uncertainty buffer for every `10 mins` of stale tracking data (capped at `30 mins`).
- **Risk Classification:**
  - `SAFE`: effective buffer ≥ 20 mins
  - `AT_RISK`: effective buffer 0–19 mins
  - `CRITICAL`: effective buffer < 0 mins
- **Proactive Alerts:** Automatically sends an **Amazon SNS** alert with backup train suggestions whenever a trip escalates to `AT_RISK` or `CRITICAL`.

---

## AWS Architecture
- **AWS Amplify:** Hosts the live single-page frontend dashboard (`frontend/index.html`).
- **Amazon API Gateway:** Exposes REST endpoints (`GET /trips`, `POST /trips`, `POST /simulate`).
- **AWS Lambda (Python 3.13):**
  - `TripApiFunction`: Handles trip creation, listing, and live fog-delay simulations.
  - `RiskEngineFunction`: Scheduled evaluator that updates trip statuses and publishes alerts.
- **Amazon DynamoDB:** Serverless table (`fog-mode-trips`) storing trip records and computed risk metrics.
- **Amazon EventBridge:** Triggers `RiskEngineFunction` every 5 minutes.
- **Amazon SNS:** Topic (`fog-mode-alerts`) for proactive connection-risk notifications.
- **AWS SAM CLI:** Infrastructure as Code (`template.yaml`) for repeatable deployment.

---

## Project Structure
```text
fog-mode/
├── template.yaml            # AWS SAM infrastructure template
├── src/
│   ├── risk_engine/
│   │   └── app.py           # Scheduled risk evaluation & SNS alerting
│   └── trip_api/
│       └── app.py           # REST API & live fog-delay simulator
├── frontend/
│   └── index.html           # Live dashboard hosted on AWS Amplify
└── README.md
```

---

## Local / Deploy Instructions
```bash
sam build
sam deploy --stack-name fog-mode --region ap-southeast-2 --s3-bucket <your-s3-bucket> --capabilities CAPABILITY_IAM
```
