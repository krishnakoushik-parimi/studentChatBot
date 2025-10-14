"""
load_csvs.py
- Reads sql/ddl.sql and executes it to create tables.
- Loads CSV files from ../data into the created Postgres tables using pandas + SQLAlchemy.
"""

import os
from dotenv import load_dotenv
import psycopg2
from sqlalchemy import create_engine
import pandas as pd
import time

load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), ".env"))

PG_HOST = os.getenv("POSTGRES_HOST", "localhost")
PG_PORT = os.getenv("POSTGRES_PORT", "5432")
PG_DB = os.getenv("POSTGRES_DB", "studentdb")
PG_USER = os.getenv("POSTGRES_USER", "postgres")
PG_PASS = os.getenv("POSTGRES_PASSWORD", "1234")

ROOT = os.path.dirname(os.path.dirname(__file__))  # project root /student-chatbot-poc
DATA_DIR = os.path.join(ROOT, "data")
SQL_DIR = os.path.join(ROOT, "sql")
DDL_FILE = os.path.join(SQL_DIR, "ddl.sql")

def wait_for_postgres(host, port, timeout=30):
    import socket
    start = time.time()
    while time.time() - start < timeout:
        try:
            s = socket.create_connection((host, int(port)), timeout=2)
            s.close()
            return True
        except Exception:
            time.sleep(1)
    return False

if __name__ == "__main__":
    print("Waiting for Postgres to be available...")
    ok = wait_for_postgres(PG_HOST, PG_PORT, timeout=60)
    if not ok:
        print("Postgres is not reachable. Make sure docker-compose is up and ports are correct.")
        exit(1)

    # 1) Run DDL
    conn = psycopg2.connect(host=PG_HOST, port=PG_PORT, dbname=PG_DB, user=PG_USER, password=PG_PASS)
    cur = conn.cursor()
    with open(DDL_FILE, "r", encoding="utf-8") as f:
        ddl = f.read()
    print("Executing DDL...")
    cur.execute(ddl)
    conn.commit()
    print("DDL executed.")

    # 2) Create SQLAlchemy engine for bulk inserts
    engine_url = f"postgresql://{PG_USER}:{PG_PASS}@{PG_HOST}:{PG_PORT}/{PG_DB}"
    engine = create_engine(engine_url)

    # 3) Load CSVs
    csv_files = [f for f in os.listdir(DATA_DIR) if f.lower().endswith(".csv")]
    if not csv_files:
        print("No CSV files found in", DATA_DIR)
    for fname in csv_files:
        table_name = os.path.splitext(fname)[0]
        csv_path = os.path.join(DATA_DIR, fname)
        print(f"Loading {csv_path} -> table {table_name} ...")
        try:
            df = pd.read_csv(csv_path)
            # quick attempt to convert obvious date columns
            for col in df.columns:
                if 'date' in col.lower() or 'dob' in col.lower():
                    try:
                        df[col] = pd.to_datetime(df[col], errors='coerce').dt.date
                    except Exception:
                        pass
            df.to_sql(table_name, engine, if_exists='append', index=False, method='multi')
            print(f"Loaded {len(df)} rows into {table_name}.")
        except Exception as e:
            print(f"Error loading {fname}: {e}")

    cur.close()
    conn.close()
    print("Done.")