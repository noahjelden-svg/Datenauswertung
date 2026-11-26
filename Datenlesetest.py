import os
from influxdb_client import InfluxDBClient

# --- Konfiguration ---
url    = "http://localhost:8086"
org    = "meine_org"
bucket = "wetterdaten"

# Token aus Datei auf dem Desktop lesen
token_pfad = os.path.expanduser("~/Desktop/Token")
with open(token_pfad, "r", encoding="utf-8") as f:
    token = f.read().strip()

# --- 1. Client erstellen (MUSS vor query_api kommen) ---
client = InfluxDBClient(url=url, token=token, org=org)

# --- 2. Query-API holen ---
query_api = client.query_api()

# --- 3. Flux-Query definieren ---
query = f'''
from(bucket: "{bucket}")
  |> range(start: -30d)
  |> filter(fn: (r) => r._measurement == "sensor")
'''

# --- 4. Abfrage ausführen ---
tables = query_api.query(query, org=org)

# --- 5. Ergebnisse ausgeben ---
for table in tables:
    for record in table.records:
        print(record.get_time(), record.get_measurement(),
              record.get_field(), record.get_value())

# --- 6. Client schließen ---
client.close()