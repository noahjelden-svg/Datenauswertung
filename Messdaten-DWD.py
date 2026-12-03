import os
import pandas as pd
from datetime import date, timedelta
from wetterdienst import Options, Settings
from wetterdienst.provider.dwd.observation import DwdObservationRequest
from influxdb_client_3 import InfluxDBClient3, Point

# ==================================================
# KONFIGURATION
# ==================================================

INFLUX_HOST = "http://localhost:8181"
INFLUX_DATABASE = "wetterdaten"
INFLUX_MEASUREMENT = "dwd_stationen"

TOKEN_PFAD = os.path.expanduser("~/Desktop/Token")
with open(TOKEN_PFAD, "r", encoding="utf-8") as f:
    INFLUX_TOKEN = f.read().strip()

# Zeitraum: letztes Jahr
HEUTE = date.today()
START = HEUTE - timedelta(days=365)
ENDE = HEUTE - timedelta(days=1)

# ==================================================
# DWD-DATEN ABRUFEN
# ==================================================

print(f"Rufe DWD-Daten ab: {START} bis {ENDE}")

settings = Settings()
options = Options(shape="long", humanize=True, convert_units=True)

# KORREKTUR: start= und end= statt start_date= und end_date=
request = DwdObservationRequest(
    parameters=[("daily", "climate_summary", "temperature_air_mean_2m")],
    start=START,
    end=ENDE,
    settings=settings,
    options=options,
)

# Stationsfilterung: erst alle Stationen holen, um region-Werte zu prüfen
print("Lade Stationsliste...")
alle_stationen = request.all().df.to_pandas()

# Flexible Spaltenerkennung: 'region' (neu) oder 'state' (alt)
region_spalte = "region" if "region" in alle_stationen.columns else "state"
print(f"Verfügbare Regionen: {alle_stationen[region_spalte].unique()[:10]}")

# Filtere nach Baden-Württemberg
stations_meta = alle_stationen[alle_stationen[region_spalte] == "Baden-Württemberg"]
print(f"Stationen in BW: {len(stations_meta)}")

if len(stations_meta) == 0:
    print("Keine BW-Stationen gefunden – nutze alle Stationen als Fallback.")
    stations = request.all()
else:
    # Request auf die gefundenen Station-IDs einschränken
    station_ids = stations_meta["station_id"].tolist()
    stations = request.filter_by_station_id(station_id=station_ids)

# Werte abrufen
print("Lade Messwerte...")
values = stations.values().all()
df = values.df.to_pandas()
print(f"Erhaltene Datenzeilen: {len(df)}")
print(f"Spalten: {list(df.columns)}")
print(df.head())

# ==================================================
# IN INFLUXDB 3 SCHREIBEN
# ==================================================

if df.empty:
    print("Keine Daten erhalten – Abbruch.")
    exit()

client = InfluxDBClient3(
    host=INFLUX_HOST,
    token=INFLUX_TOKEN,
    database=INFLUX_DATABASE,
)

punkte = []
for _, row in df.iterrows():
    station_id = str(row.get("station_id", "unbekannt"))
    ts = row.get("timestamp")
    wert = row.get("value")

    if pd.isna(wert) or ts is None or pd.isna(ts):
        continue

    point = (
        Point(INFLUX_MEASUREMENT)
        .tag("station_id", station_id)
        .tag("quelle", "dwd")
        .field("temperatur_mean", float(wert))
        .time(ts)
    )
    punkte.append(point)

BATCH = 500
for i in range(0, len(punkte), BATCH):
    batch = punkte[i:i + BATCH]
    client.write(batch)
    print(f"Batch {i//BATCH + 1} geschrieben ({len(batch)} Punkte)")

client.close()
print(f"Fertig: {len(punkte)} Punkte nach InfluxDB geschrieben.")