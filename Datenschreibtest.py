import os
from influxdb_client import InfluxDBClient, Point
from influxdb_client.client.write_api import SYNCHRONOUS

# --- Konfiguration ---
url    = "http://localhost:8086"
org    = "meine_org"
bucket = "wetterdaten"

# Token aus Datei auf dem Desktop lesen
token_pfad = os.path.expanduser("~/Desktop/Token")
with open(token_pfad, "r", encoding="utf-8") as f:
    token = f.read().strip()

# --- Client erstellen ---
client = InfluxDBClient(url=url, token=token, org=org)
write_api = client.write_api(write_options=SYNCHRONOUS)

# --- Testdaten schreiben ---
point = (
    Point("sensor")
    .tag("location", "Heidelberg")
    .field("temperature", 22.5)
    .field("humidity", 65.0)
)
write_api.write(bucket=bucket, org=org, record=point)

print("Geschrieben")
client.close()