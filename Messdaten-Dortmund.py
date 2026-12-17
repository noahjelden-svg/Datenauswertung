
import os
import requests
import pandas as pd
from datetime import datetime, timezone
from influxdb_client_3 import InfluxDBClient3

# ==================================================
# KONFIGURATION
# ==================================================

INFLUX_HOST = "http://localhost:8181"
INFLUX_DATABASE = "wetterdaten"
INFLUX_MEASUREMENT = "klimasensoren_dortmund"

TOKEN_PFAD = os.paINFLUX_MEASUREMENTINFLUX_MEASUREMENTth.expanduser("~/Desktop/Token")
with open(TOKEN_PFAD, "r", encoding="utf-8") as f:
    INFLUX_TOKEN = f.read().strip()

DORTMUND_URL = "https://open-data.dortmund.de/api/v2/catalog/datasets/klimasensoren-aktuelle-messungen/exports/json"

# ==================================================
# DATEN ABRUFEN
# ==================================================

def hole_dortmund_daten():
    print("Rufe aktuelle Dortmunder Klimasensordaten ab ...")
    resp = requests.get(DORTMUND_URL, timeout=30)
    resp.raise_for_status()
    daten = resp.json()
    print(f"Erhalten: {len(daten)} Sensor-Messungen")
    return daten

# ==================================================
# IN INFLUXDB 3 SCHREIBEN
# ==================================================

def schreibe_nach_influx(daten):
    client = InfluxDBClient3(
        host=INFLUX_HOST,
        token=INFLUX_TOKEN,
        database=INFLUX_DATABASE,
    )

    # Zeitstempel: Der Datensatz liefert kein explizites Messzeit-Feld im Roh-JSON.
    # Wir verwenden den Abrufzeitpunkt als Näherung.
    jetzt = datetime.now(timezone.utc)

    zeilen = []
    for eintrag in daten:
        # Die JSON-Struktur enthält typischerweise ein Feld "fields" oder ähnlich.
        # Da das genaue Schema variiert, müssen wir defensiv parsen.
        # Fallback: alle flachen numerischen Felder direkt übernehmen.
        zeile = {"time": jetzt}

        # Sensor-Identifikation (z. B. "name", "slug", "sensor_id")
        for key in ("name", "slug", "sensor_id", "id"):
            if key in eintrag and eintrag[key] is not None:
                zeile["sensor"] = str(eintrag[key])
                break
        else:
            zeile["sensor"] = "unbekannt"

        # Messwerte: typische Felder wie "temperatur", "luftfeuchtigkeit", "wind", ...
        # Wir übernehmen alle skalaren Werte, die keine offensichtlichen Metadaten sind.
        meta_keys = {"name", "slug", "id", "sensor_id", "geometry", "fields", "icon", "status"}
        for k, v in eintrag.items():
            if k in meta_keys:
                continue
            if isinstance(v, (int, float)) and v is not None:
                zeile[k] = float(v)

        # Falls die Werte verschachtelt unter "fields" liegen
        if "fields" in eintrag and isinstance(eintrag["fields"], dict):
            for k, v in eintrag["fields"].items():
                if isinstance(v, (int, float)) and v is not None:
                    zeile[k] = float(v)

        zeilen.append(zeile)

    if not zeilen:
        print("Keine verwertbaren Daten gefunden.")
        return

    df = pd.DataFrame(zeilen)
    df["time"] = pd.to_datetime(df["time"])

    # InfluxDB 3: DataFrame direkt schreiben
    # data_frame_tag_columns: welche Spalten als Tags (Index) dienen sollen
    # Alle anderen Spalten werden als Felder geschrieben.
    try:
        client.write(
            record=df,
            data_frame_measurement_name=INFLUX_MEASUREMENT,
            data_frame_tag_columns=["sensor"],
            data_frame_timestamp_column="time",
        )
        print(f"Erfolgreich {len(df)} Zeilen nach InfluxDB geschrieben.")
    except Exception as e:
        print(f"Schreibfehler: {repr(e)}")
    finally:
        client.close()

# ==================================================
# MAIN
# ==================================================

def main():
    daten = hole_dortmund_daten()
    schreibe_nach_influx(daten)

if __name__ == "__main__":
    main()