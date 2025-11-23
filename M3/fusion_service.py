import os
import re
import json
import shutil
from datetime import datetime
import psycopg2
from neo4j import GraphDatabase

# -------------------------------------
# 1) CONFIG
# -------------------------------------
STAGING_DIR = "staging_db"
PROCESSED_DIR = "staging_db/processed"
os.makedirs(PROCESSED_DIR, exist_ok=True)

POSTGRES_CONFIG = {
    "host": "localhost",
    "dbname": "aegis_db",
    "user": "postgres",
    "password": "your_password"   # <<< CHANGE THIS
}

NEO4J_CONFIG = {
    "uri": "bolt://localhost:7687",
    "user": "neo4j",
    "password": "your_password"   # <<< CHANGE THIS
}

# -------------------------------------
# 2) CONNECT TO DATABASES
# -------------------------------------
pg_conn = psycopg2.connect(**POSTGRES_CONFIG)
pg_cursor = pg_conn.cursor()

neo_driver = GraphDatabase.driver(
    NEO4J_CONFIG["uri"],
    auth=(NEO4J_CONFIG["user"], NEO4J_CONFIG["password"])
)

# -------------------------------------
# 3) FUSION LOGIC (extract using RegEx)
# -------------------------------------
def parse_raw_text(text):

    # Extract asset tag
    tag_match = re.search(r"Asset\s*Tag[:\-]?\s*(\S+)", text, re.IGNORECASE)
    asset_tag = tag_match.group(1) if tag_match else "UNKNOWN"

    # Extract T-min
    tmin_match = re.search(r"T[\-\s]?min[:\-]?\s*([0-9.]+)", text, re.IGNORECASE)
    t_min = float(tmin_match.group(1)) if tmin_match else None

    # Extract thickness readings
    readings = []
    table_matches = re.findall(r"(\d{4}-\d{2}-\d{2}).*?([0-9.]+)", text)
    for date_str, thickness in table_matches:
        readings.append({
            "date": date_str,
            "thickness_mm": float(thickness)
        })

    return {
        "asset_tag": asset_tag,
        "t_min_mm": t_min,
        "readings": readings
    }


# -------------------------------------
# 4) LOAD INTO POSTGRES
# -------------------------------------
def load_into_postgres(data):
    asset_tag = data["asset_tag"]
    t_min = data["t_min_mm"]

    if t_min is not None:
        pg_cursor.execute(
            "INSERT INTO assets (asset_tag, t_min_mm) VALUES (%s, %s) "
            "ON CONFLICT (asset_tag) DO UPDATE SET t_min_mm = EXCLUDED.t_min_mm;",
            (asset_tag, t_min)
        )

    for r in data["readings"]:
        pg_cursor.execute(
            "INSERT INTO thickness_readings (asset_tag, reading_date, thickness_mm) "
            "VALUES (%s, %s, %s);",
            (asset_tag, r["date"], r["thickness_mm"])
        )

    pg_conn.commit()


# -------------------------------------
# 5) LOAD INTO NEO4J
# -------------------------------------
def load_into_neo4j(data, report_id):

    with neo_driver.session() as session:
        session.run(
            """
            MERGE (a:Asset {tag: $tag})
            MERGE (r:Report {id: $report_id})
            CREATE (a)-[:HAS_REPORT]->(r)
            """,
            tag=data["asset_tag"],
            report_id=report_id
        )


# -------------------------------------
# 6) MAIN LOOP
# -------------------------------------
def run_fusion():

    for filename in os.listdir(STAGING_DIR):

        if not filename.endswith("_raw.txt"):
            continue

        filepath = os.path.join(STAGING_DIR, filename)

        # 1. Read raw text
        with open(filepath, "r", encoding="utf-8") as f:
            raw_text = f.read()

        # 2. Parse
        clean_data = parse_raw_text(raw_text)

        # 3. Load to DBs
        report_id = filename.replace("_raw.txt", "")
        load_into_postgres(clean_data)
        load_into_neo4j(clean_data, report_id)

        # 4. Move to processed
        shutil.move(filepath, os.path.join(PROCESSED_DIR, filename))

        print(f"Processed: {filename}")


if __name__ == "__main__":
    print("🚀 Starting M3 Fusion Engine...")
    run_fusion()
    print("✅ All files processed!")
