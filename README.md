# Freshdesk to PostgreSQL Real-Time Sync & Analytics Pipeline

A robust, containerized ETL (Extract, Transform, Load) data pipeline that automatically synchronizes ticket data and agent time entries from the Freshdesk API into a PostgreSQL database, visualized in real-time using Grafana.

This project is designed to handle API polling efficiently by separating real-time operational sync from heavy historical data processing.

## 🚀 Features

* **Dual-Engine Synchronization:**
  * **Real-time Sync:** Runs every 1 minute to fetch updated/new tickets from the current and previous day.
  * **Historical Sync:** Runs every 2 hours to backfill and repair data up to 30 days backward, ensuring data consistency.
* **Idempotent Upserts:** Utilizes PostgreSQL `ON CONFLICT DO UPDATE` to prevent duplicate records.
* **Database Resiliency:** Implements automatic connection retry handling during startup if the database container isn't fully ready.
* **Standardized Logging:** Uses Python's native `logging` module for structured and trackable container logs.
* **Production-Ready Security:** Zero hardcoded credentials; fully driven by environment variables.

## 🛠️ Tech Stack

* **Language:** Python 3.11+ (Libraries: `requests`, `psycopg2-binary`, `schedule`)
* **Database:** PostgreSQL 15 (Alpine-based)
* **Visualization:** Grafana OSS
* **Containerization:** Docker & Docker Compose

## 📁 Project Structure

```text
├── sync/
│   ├── Dockerfile
│   ├── requirements.txt
│   └── sync.py
├── grafana/
│   └── provisioning/
│       └── datasources/
│           └── datasource.yml
├── .env.example
├── .gitignore
└── README.md
⚙️ Prerequisites & Setup
Ensure you have Docker and Docker Compose installed on your machine.

1. Clone the Repository
Bash
git clone [https://github.com/username_kamu/freshdesk-postgres-sync.git](https://github.com/username_kamu/freshdesk-postgres-sync.git)
cd freshdesk-postgres-sync
2. Configure Environment Variables
Copy the .env.example file to .env and fill in your actual credentials:

Bash
cp .env.example .env
Open .env and adjust the variables:

Ini, TOML
FRESHDESK_DOMAIN=yourdomain.freshdesk.com
FRESHDESK_API_KEY=your_actual_api_key
FRESHDESK_AGENT_ID=43246943631
...
3. Run with Docker Compose
Spin up the entire stack (PostgreSQL, Python Sync Service, and Grafana) with a single command:

Bash
docker compose up -d --build
To monitor the data synchronization process, check the logs of the sync service:

Bash
docker logs -f freshdesk_sync
📊 Analytics Dashboard
Once the containers are up and running:

Open your browser and navigate to http://localhost:3000.

Log in using the default Grafana credentials (admin / admin).

The PostgreSQL data source is automatically provisioned via datasource.yml, so you can immediately start creating dashboards.

Sample SQL Query for Grafana Panel:
To track the total time spent per ticket by agents:

SQL
SELECT 
    t.id AS ticket_id,
    t.subject,
    SUM(te.time_spent_mins) AS total_minutes
FROM tickets t
JOIN time_entries te ON t.id = te.ticket_id
GROUP BY t.id, t.subject
ORDER BY total_minutes DESC;