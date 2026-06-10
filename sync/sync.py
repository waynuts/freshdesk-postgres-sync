import os
import time
import logging
import requests
from requests.auth import HTTPBasicAuth
import psycopg2
import schedule
from datetime import datetime, timedelta

# Setup logging agar output rapi di docker logs
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

# Load Environment Variables
DOMAIN = os.getenv("FRESHDESK_DOMAIN")
API_KEY = os.getenv("FRESHDESK_API_KEY")
AGENT_ID = os.getenv("FRESHDESK_AGENT_ID")
TICKET_STATUS = os.getenv("FRESHDESK_TICKET_STATUS", "5") # Default 5 jika tidak diatur

DB_HOST = os.getenv("DB_HOST")
DB_NAME = os.getenv("DB_NAME")
DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")

BASE_URL = f"https://{DOMAIN}/api/v2"
AUTH = HTTPBasicAuth(API_KEY, "X")

def get_db_conn():
    return psycopg2.connect(host=DB_HOST, database=DB_NAME, user=DB_USER, password=DB_PASSWORD)

def init_db() -> None:
    logging.info("Connecting to database...")
    retries = 10
    conn = None
    while retries > 0:
        try:
            conn = get_db_conn()
            logging.info("Successfully connected to PostgreSQL!")
            break
        except psycopg2.OperationalError as e:
            logging.warning(f"Database not ready yet. Retrying in 5 seconds... (Retries left: {retries})")
            retries -= 1
            time.sleep(5)
            
    if not conn:
        raise Exception("Could not connect to database after several retries.")

    try:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS groups ( id BIGINT PRIMARY KEY, name VARCHAR(255) );
                CREATE TABLE IF NOT EXISTS agents ( id BIGINT PRIMARY KEY, name VARCHAR(255), email VARCHAR(255) );
                CREATE TABLE IF NOT EXISTS tickets (
                    id BIGINT PRIMARY KEY,
                    subject TEXT,
                    status INT,
                    responder_id BIGINT,
                    company_id BIGINT,
                    group_id BIGINT,
                    created_at TIMESTAMP,
                    updated_at TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS time_entries (
                    id BIGINT PRIMARY KEY,
                    ticket_id BIGINT,
                    agent_id BIGINT,
                    time_spent_mins INT,
                    created_at TIMESTAMP
                );
            """)
            conn.commit()
        logging.info("Database tables initialized successfully.")
    finally:
        conn.close()

def sync_tickets(days_to_sync: int) -> None:
    logging.info(f"🚀 STARTING SYNC (Range: {days_to_sync} days backward)...")
    
    conn = get_db_conn()
    try:
        with conn.cursor() as cur:
            for i in range(0, days_to_sync + 1):
                check_date = (datetime.now() - timedelta(days=i)).strftime('%Y-%m-%d')
                logging.info(f"📅 Checking date: {check_date}")
                
                page = 1
                while page <= 10:
                    # Query menggunakan Agent ID dinamis dari .env
                    query_str = f'"agent_id:{AGENT_ID} AND status:{TICKET_STATUS} AND updated_at:\'{check_date}\'"'
                    api_params = {
                        "query": query_str,
                        "page": page
                    }
                    
                    res = requests.get(f"{BASE_URL}/search/tickets", auth=AUTH, params=api_params)
                    if res.status_code != 200:
                        logging.error(f"❌ Error on date {check_date} page {page}: {res.text}")
                        break
                        
                    data = res.json()
                    tickets = data.get('results', [])
                    
                    if not tickets:
                        break 
                        
                    for t in tickets:
                        cur.execute("""
                            INSERT INTO tickets (id, subject, status, responder_id, company_id, group_id, created_at, updated_at)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (id) DO UPDATE SET 
                                status = EXCLUDED.status, 
                                responder_id = EXCLUDED.responder_id, 
                                group_id = EXCLUDED.group_id,
                                updated_at = EXCLUDED.updated_at;
                        """, (
                            t.get('id'), t.get('subject'), t.get('status'), t.get('responder_id'), 
                            t.get('company_id'), t.get('group_id'), t.get('created_at'), t.get('updated_at')
                        ))
                        sync_time_entries(t.get('id'), cur)
                        
                    conn.commit()
                    page += 1
                    time.sleep(0.2) 
    finally:
        conn.close()
    logging.info("✅ Sync process completed.")

def sync_time_entries(ticket_id: int, cur) -> None:
    res = requests.get(f"{BASE_URL}/tickets/{ticket_id}/time_entries", auth=AUTH)
    if res.status_code == 200:
        entries = res.json()
        for entry in entries:
            time_str = entry.get('time_spent', '00:00')
            parts = time_str.split(':')
            mins = int(parts[0]) * 60 + int(parts[1]) if len(parts) == 2 else 0
            
            cur.execute("""
                INSERT INTO time_entries (id, ticket_id, agent_id, time_spent_mins, created_at)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (id) DO UPDATE SET time_spent_mins = EXCLUDED.time_spent_mins;
            """, (entry['id'], ticket_id, entry['agent_id'], mins, entry['created_at']))

def job_realtime():
    try:
        sync_tickets(days_to_sync=1)
    except Exception as e:
        logging.error(f"Error during real-time sync: {e}")

def job_historical():
    try:
        logging.info("🔄 Running scheduled background historical sync...")
        sync_tickets(days_to_sync=30)
    except Exception as e:
        logging.error(f"Error during historical sync: {e}")

if __name__ == "__main__":
    init_db()
    
    # Startup sync
    logging.info("📥 [Startup] Fetching historical data (30 days)...")
    try:
        sync_tickets(days_to_sync=30)
    except Exception as e:
        logging.error(f"Initial startup sync failed: {e}")
    
    # Scheduling
    schedule.every(1).minutes.do(job_realtime)
    schedule.every(2).hours.do(job_historical)
    
    logging.info("⚡ Real-time Engine Active. Monitoring Freshdesk every 1 minute.")
    while True:
        schedule.run_pending()
        time.sleep(1)