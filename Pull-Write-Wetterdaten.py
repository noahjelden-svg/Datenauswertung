import os
import asyncio
from datetime import date, timedelta
import random

from influxdb_client_3 import InfluxDBClient3, Point
from openmeteo import OpenMeteoClient, TimeStep
from openmeteo.dataframe import to_dataframe


# ==================================================
# KONFIGURATION
# ==================================================

# --- InfluxDB 3 ---
INFLUX_HOST     = "http://localhost:8181"
INFLUX_DATABASE = "wetterdaten"
INFLUX_MEASUREMENT = "wetter"

TOKEN_PFAD = os.path.expanduser("~/Desktop/Token")
with open(TOKEN_PFAD, "r", encoding="utf-8") as f:
    INFLUX_TOKEN = f.read().strip()

# --- Zeitraum ---
HEUTE      = date.today()
START_DATUM = HEUTE - timedelta(days=365)
END_DATUM   = HEUTE - timedelta(days=1)

# --- Orte: Name -> (Breitengrad, Längengrad) ---
ORTE = {
    # Zentrum
    "Weinheim":         (49.54,  8.66),

    # Umgebung Weinheim
    "Heddesheim":       (49.51,  8.58),
    "Viernheim":        (49.54,  8.58),
    "Ladenburg":        (49.47,  8.61),
    "Schriesheim":      (49.47,  8.66),
    "Hemsbach":         (49.59,  8.65),
    "Birkenau":         (49.56,  8.71),
    "Mörlenbach":       (49.54,  8.73),
    "Gorxheimertal":    (49.53,  8.72),
    "Laudenbach":       (49.56,  8.62),

    # Deutschland
    "Frankfurt":        (50.11,  8.68),
    "Stuttgart":        (48.78,  9.18),
    "München":          (48.14, 11.58),
    "Berlin":           (52.52, 13.41),
    "Hamburg":          (53.55,  9.99),
    "Köln":             (50.94,  6.96),

    # Frankreich
    "Straßburg":        (48.58,  7.75),
    "Metz":             (49.12,  6.18),
    "Paris":            (48.86,  2.35),
    "Lyon":             (45.76,  4.84),
    "Marseille":        (43.30,  5.37),

    # Dänemark
    "Kopenhagen":       (55.68, 12.57),
    "Aarhus":           (56.16, 10.20),

    # Osteuropa
    "Warschau":         (52.23, 21.01),
    "Prag":             (50.08, 14.44),
    "Budapest":         (47.50, 19.04),
    "Kiew":             (50.45, 30.52),
    "Bukarest":         (44.43, 26.10),

    # Russland
    "Moskau":           (55.75, 37.62),
    "Sankt Petersburg": (59.93, 30.32),
    "Kasan":            (55.79, 49.12),

    # Afrika
    "Casablanca":       (33.57, -7.59),
    "Tunis":            (36.81, 10.18),
    "Kairo":            (30.06, 31.25),
    "Nairobi":          (-1.29, 36.82),

    # Südeuropa / Atlantik
    "Madrid":           (40.42, -3.70),
    "Rom":              (41.90, 12.50),
    "London":           (51.51, -0.13),
    "Dublin":           (53.35, -6.26),
}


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
# WETTERDATEN VON OPEN-METEO ABRUFEN (MULTI-LOCATION)
# ==================================================

async def hole_wetterdaten_multi():
    alle_dfs = []
    
    async with OpenMeteoClient() as client:
        for idx, (ort, (lat, lon)) in enumerate(ORTE.items()):
            print(f"[{idx+1}/{len(ORTE)}] Rufe {ort} ab ...")
            
            max_versuche = 5
            for versuch in range(max_versuche):
                try:
                    data = await client.get_historical(
                        latitude=lat,
                        longitude=lon,
                        start_date=START_DATUM,
                        end_date=END_DATUM,
                        step=TimeStep.DAILY,
                    )
                    df = to_dataframe(data)
                    df["ort"] = ort
                    alle_dfs.append(df)
                    print(f"  -> {len(df)} Tage erhalten")
                    break  # Erfolg, raus aus dem Retry-Loop
                    
                except Exception as e:
                    fehler_text = str(e)
                    if "429" in fehler_text or "Too Many" in fehler_text:
                        # Exponentielles Backoff: 5s, 10s, 20s, 40s...
                        wartezeit = 5 * (2 ** versuch) + random.uniform(0, 2)
                        print(f"  429 Rate-Limit! Warte {wartezeit:.0f}s (Versuch {versuch+1}/{max_versuche})")
                        await asyncio.sleep(wartezeit)
                    else:
                        print(f"  FEHLER bei {ort}: {repr(e)}")
                        break  # Anderer Fehler, nicht retryen
            
            # WICHTIG: Feste Pause zwischen JEDEM Ort (auch nach Erfolg)
            # 2-3 Sekunden reichen, um das Minutenlimit nicht zu sprengen
            if idx < len(ORTE) - 1:
                await asyncio.sleep(2.5)
    
    import pandas as pd
    df_gesamt = pd.concat(alle_dfs, ignore_index=True) if alle_dfs else pd.DataFrame()
    print(f"\nGesamt: {len(df_gesamt)} Zeilen für {len(alle_dfs)} Orte")
    return df_gesamt


# ==================================================
# IN INFLUXDB 3 SCHREIBEN
# ==================================================
def schreibe_in_influx(df):
    client = InfluxDBClient3(
        host=INFLUX_HOST,
        token=INFLUX_TOKEN,
        database=INFLUX_DATABASE,
    )

    punkte = []
    for _, row in df.iterrows():
        ort = row["ort"]
        ts = row["time"]

        point = (
            Point(INFLUX_MEASUREMENT)
            .tag("ort", ort)
            .tag("quelle", "open-meteo")
        )

        felder = {
            "temperatur_max":     ("float", row.get("temperature_2m_max")),
            "temperatur_min":     ("float", row.get("temperature_2m_min")),
            "temperatur_mean":    ("float", row.get("temperature_2m_mean")),
            "gefuellt_max":       ("float", row.get("apparent_temperature_max")),
            "gefuellt_min":       ("float", row.get("apparent_temperature_min")),
            "gefuellt_mean":      ("float", row.get("apparent_temperature_mean")),
            "niederschlag_sum":   ("float", row.get("precipitation_sum")),
            "regen_sum":          ("float", row.get("rain_sum")),
            "schnee_sum":         ("float", row.get("snowfall_sum")),
            "wetter_code":        ("int",   row.get("weather_code")),
            "wind_max":           ("float", row.get("wind_speed_10m_max")),
            "wind_boeen_max":     ("float", row.get("wind_gusts_10m_max")),
            "wind_richtung":      ("float", row.get("wind_direction_10m_dominant")),
            "strahlung_sum":      ("float", row.get("shortwave_radiation_sum")),
            "evapotranspiration": ("float", row.get("et0_fao_evapotranspiration")),
            "sonnenschein_sek":   ("float", row.get("sunshine_duration")),
            "uv_index_max":       ("float", row.get("uv_index_max")),
        }

        for name, (typ, val) in felder.items():
            v = safe_float(val) if typ == "float" else safe_int(val)
            if v is not None:
                point = point.field(name, v)

        punkte.append(point.time(ts))

    BATCH_SIZE = 500
    for i in range(0, len(punkte), BATCH_SIZE):
        batch = punkte[i:i + BATCH_SIZE]
        try:
            client.write(batch)
            print(f"Batch {i // BATCH_SIZE + 1}: {len(batch)} Punkte geschrieben")
        except Exception as e:
            print(f"FEHLER Batch {i // BATCH_SIZE + 1}: {repr(e)}")

    client.close()
    print(f"Fertig: {len(punkte)} Punkte insgesamt.")


def main():
    teste_influxdb()
    df = asyncio.run(hole_wetterdaten_multi())
    print(df.head())
    schreibe_in_influx(df)

# ==================================================
# VERBINDUNGSTEST
# ==================================================

def teste_influxdb():
    client = InfluxDBClient3(
        host=INFLUX_HOST,
        token=INFLUX_TOKEN,
        database=INFLUX_DATABASE,
    )
    point = Point("wetter_test").tag("ort", "Weinheim").field("temperatur", 20.5)
    try:
        client.write(point)
        print("VERBINDUNGSTEST OK")
    except Exception as e:
        print("VERBINDUNGSTEST FEHLGESCHLAGEN:", repr(e))
    client.close()


# ==================================================
# MAIN
# ==================================================

def main():
    teste_influxdb()
    df = asyncio.run(hole_wetterdaten_multi())
    print(df.head())
    schreibe_in_influx(df)

if __name__ == "__main__":
    main()