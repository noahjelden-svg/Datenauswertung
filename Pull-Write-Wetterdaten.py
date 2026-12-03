import os
import asyncio
from datetime import date, timedelta
from influxdb_client_3 import InfluxDBClient3, Point
from openmeteo import OpenMeteoClient, TimeStep
from openmeteo.dataframe import to_dataframe

# ==================================================
# KONFIGURATION
# ==================================================

# Weinheim Koordinaten
LATITUDE = 49.55
LONGITUDE = 8.67
ORT = "Weinheim"

# InfluxDB 3 Konfiguration
INFLUX_HOST = "http://localhost:8181"   # v3-Port
INFLUX_DATABASE = "wetterdaten"         # v3: database statt bucket
INFLUX_MEASUREMENT = "wetter"           # Tabellenname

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
# HILFSFUNKTIONEN
# ==================================================

def safe_float(val, default=None):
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


# ==================================================
# VERBINDUNGSTEST
# ==================================================

def teste_influxdb():
    client = InfluxDBClient3(
        host=INFLUX_HOST,
        token=INFLUX_TOKEN,
        database=INFLUX_DATABASE
    )

    # Testpunkt schreiben
    point = (
        Point("wetter_test")
        .tag("ort", ORT)
        .field("temperatur", 20.5)
    )

    try:
        client.write(point)
        print("TESTDATENSATZ ERFOLGREICH GESCHRIEBEN!")
    except Exception as e:
        print("SCHREIBFEHLER:", repr(e))

    client.close()


# ==================================================
# IN INFLUXDB 3 SCHREIBEN
# ==================================================

def schreibe_in_influx(df):
    client = InfluxDBClient3(
        host=INFLUX_HOST,
        token=INFLUX_TOKEN,
        database=INFLUX_DATABASE
    )

    punkte = []
    for _, row in df.iterrows():
        ts = row["time"]

        point = Point(INFLUX_MEASUREMENT).tag("ort", ORT).tag("quelle", "open-meteo")

        felder = {
            "temperatur_max":     ("float", row["temperature_2m_max"]),
            "temperatur_min":     ("float", row["temperature_2m_min"]),
            "temperatur_mean":    ("float", row["temperature_2m_mean"]),
            "gefuellt_max":       ("float", row["apparent_temperature_max"]),
            "gefuellt_min":       ("float", row["apparent_temperature_min"]),
            "gefuellt_mean":      ("float", row["apparent_temperature_mean"]),
            "niederschlag_sum":   ("float", row["precipitation_sum"]),
            "regen_sum":          ("float", row["rain_sum"]),
            "schnee_sum":         ("float", row["snowfall_sum"]),
            "wetter_code":        ("int",   row["weather_code"]),
            "wind_max":           ("float", row["wind_speed_10m_max"]),
            "wind_boeen_max":     ("float", row["wind_gusts_10m_max"]),
            "wind_richtung":      ("float", row["wind_direction_10m_dominant"]),
            "strahlung_sum":      ("float", row["shortwave_radiation_sum"]),
            "evapotranspiration": ("float", row["et0_fao_evapotranspiration"]),
            "sonnenschein_sek":   ("float", row["sunshine_duration"]),
            "uv_index_max":       ("float", row["uv_index_max"]),
        }

        for name, (typ, val) in felder.items():
            v = safe_float(val) if typ == "float" else safe_int(val)
            if v is not None:
                point = point.field(name, v)

        point = point.time(ts)
        punkte.append(point)

    # In Batches schreiben
    BATCH_SIZE = 500
    for i in range(0, len(punkte), BATCH_SIZE):
        batch = punkte[i:i + BATCH_SIZE]
        client.write(batch)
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