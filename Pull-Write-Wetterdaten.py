import os
import asyncio
from datetime import date, timedelta
from influxdb_client import InfluxDBClient, Point
from influxdb_client.client.write_api import SYNCHRONOUS
from openmeteo import OpenMeteoClient, TimeStep
from openmeteo.dataframe import to_dataframe

# ==================================================
# KONFIGURATION
# ==================================================

# Weinheim Koordinaten
LATITUDE = 49.55
LONGITUDE = 8.67
ORT = "Weinheim"

# InfluxDB Konfiguration
INFLUX_URL = "http://localhost:8086"
INFLUX_ORG = "meine_org"
INFLUX_BUCKET = "wetterdaten"

# Token aus Datei lesen
TOKEN_PFAD = os.path.expanduser("~/Desktop/Token")
with open(TOKEN_PFAD, "r", encoding="utf-8") as f:
    INFLUX_TOKEN = f.read().strip()

# Zeitraum: letztes Jahr (365 Tage zurück bis gestern)
HEUTE = date.today()
START_DATUM = HEUTE - timedelta(days=365)
END_DATUM = HEUTE - timedelta(days=1)

# ==================================================
# WETTERDATEN VON OPEN-METEO ABRUFEN
# ==================================================

async def hole_wetterdaten():
    async with OpenMeteoClient() as client:
        data = await client.get_historical(
            latitude=LATITUDE,
            longitude=LONGITUDE,
            start_date=START_DATUM,
            end_date=END_DATUM,
            step=TimeStep.DAILY
        )
        df = to_dataframe(data)
        return df


# ==================================================
# IN INFLUXDB SCHREIBEN
# ==================================================

def safe_float(val, default=None):
    """Wandelt einen Wert in float um, gibt default zurück, wenn nicht möglich."""
    try:
        if val is None:
            return default
        return float(val)
    except (TypeError, ValueError):
        return default


def safe_int(val, default=None):
    try:
        if val is None:
            return default
        return int(val)
    except (TypeError, ValueError):
        return default
def teste_influxdb():
    with InfluxDBClient(
        url=INFLUX_URL,
        token=INFLUX_TOKEN,
        org=INFLUX_ORG
    ) as client:

        print("Verbindung:", client.ping())

        bucket = client.buckets_api().find_bucket_by_name(INFLUX_BUCKET)

        if bucket is None:
            print("FEHLER: Bucket existiert nicht!")
            return

        print("Bucket gefunden:", bucket.name)

        write_api = client.write_api(write_options=SYNCHRONOUS)

        point = (
            Point("wetter_test")
            .tag("ort", ORT)
            .field("temperatur", 20.5)
        )

        try:
            write_api.write(
                bucket=INFLUX_BUCKET,
                org=INFLUX_ORG,
                record=point
            )
            print("TESTDATENSATZ ERFOLGREICH GESCHRIEBEN!")

        except Exception as e:
            print("SCHREIBFEHLER:", repr(e))

def schreibe_in_influx(df):
    client = InfluxDBClient(url=INFLUX_URL, token=INFLUX_TOKEN, org=INFLUX_ORG)
    write_api = client.write_api(write_options=SYNCHRONOUS)

    punkte = []
    for _, row in df.iterrows():
        # Zeitstempel: bei openmeteo-py-df steht 'time' als Spalte
        ts = row["time"]

        point = Point("wetter").tag("ort", ORT).tag("quelle", "open-meteo")

        # Für jedes Feld: nur hinzufügen, wenn Wert vorhanden ist
        felder = {
            "temperatur_max":        ("float", row["temperature_2m_max"]),
            "temperatur_min":        ("float", row["temperature_2m_min"]),
            "temperatur_mean":       ("float", row["temperature_2m_mean"]),
            "gefuellt_max":          ("float", row["apparent_temperature_max"]),
            "gefuellt_min":          ("float", row["apparent_temperature_min"]),
            "gefuellt_mean":         ("float", row["apparent_temperature_mean"]),
            "niederschlag_sum":      ("float", row["precipitation_sum"]),
            "regen_sum":             ("float", row["rain_sum"]),
            "schnee_sum":            ("float", row["snowfall_sum"]),
            "wetter_code":           ("int",   row["weather_code"]),
            "wind_max":              ("float", row["wind_speed_10m_max"]),
            "wind_boeen_max":        ("float", row["wind_gusts_10m_max"]),
            "wind_richtung":         ("float", row["wind_direction_10m_dominant"]),
            "strahlung_sum":         ("float", row["shortwave_radiation_sum"]),
            "evapotranspiration":    ("float", row["et0_fao_evapotranspiration"]),
            "sonnenschein_sek":      ("float", row["sunshine_duration"]),
            "uv_index_max":          ("float", row["uv_index_max"]),
        }

        for name, (typ, val) in felder.items():
            if typ == "float":
                v = safe_float(val)
            else:
                v = safe_int(val)
            if v is not None:
                point = point.field(name, v)

        point = point.time(ts)
        punkte.append(point)

    BATCH_SIZE = 500
    for i in range(0, len(punkte), BATCH_SIZE):
        batch = punkte[i:i + BATCH_SIZE]
        write_api.write(bucket=INFLUX_BUCKET, org=INFLUX_ORG, record=batch)
        print(f"Batch {i // BATCH_SIZE + 1} geschrieben ({len(batch)} Punkte)")

    client.close()
    print(f"Fertig: {len(punkte)} Tagesdatensätze für {ORT} geschrieben.")

# ==================================================
# MAIN
# ==================================================

def main():
    print(f"Rufe Wetterdaten für {ORT} ab: {START_DATUM} bis {END_DATUM}")
    df = asyncio.run(hole_wetterdaten())
    print(f"Erhalten: {len(df)} Tage, Spalten: {list(df.columns)}")
    print(df.head())
    teste_influxdb()
    schreibe_in_influx(df)


if __name__ == "__main__":
    main()