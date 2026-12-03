import os
from influxdb_client_3 import InfluxDBClient3

# --- Konfiguration ---
host = "http://localhost:8181"   # v3-Port, nicht 8086
database = "wetterdaten"         # In v3 heißt es database, nicht bucket

# Token aus Datei auf dem Desktop lesen
token_pfad = os.path.expanduser("~/Desktop/Token")
with open(token_pfad, "r", encoding="utf-8") as f:
    token = f.read().strip()

# --- v3-Client erstellen ---
client = InfluxDBClient3(
    host=host,
    token=token,
    database=database
)

# --- SQL-Abfrage definieren (v3 unterstützt kein Flux) ---
query = """
SELECT *
FROM sensor
WHERE time >= now() - INTERVAL '30 days'
ORDER BY time
"""

# --- Abfrage ausführen, Ergebnis ist eine pyarrow.Table ---
table = client.query(query=query, language="sql")

# --- Ergebnisse ausgeben (zur besseren Lesbarkeit in pandas umwandeln) ---
df = table.to_pandas()
print(df)

# --- Client schließen ---
client.close()