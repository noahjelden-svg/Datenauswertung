import os
from influxdb_client_3 import InfluxDBClient3, Point

# Konfiguration
host = "http://localhost:8181"
database = "wetterdaten"  # In v3 heißt es database, nicht bucket

# Token aus Datei lesen
with open(os.path.expanduser("~/Desktop/Token"), "r", encoding="utf-8") as f:
    token = f.read().strip()

# v3-Client erstellen
client = InfluxDBClient3(
    host=host,
    token=token,
    database=database
)

# Testdaten schreiben
point = (
    Point("sensor")
    .tag("location", "Heidelberg")
    .field("temperature", 22.5)
    .field("humidity", 65.0)
)

client.write(point)
print("Erfolgreich geschrieben")
client.close()