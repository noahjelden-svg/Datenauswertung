import os
import json
import pandas as pd
from influxdb_client_3 import InfluxDBClient3, Point

# ==================================================
# KONFIGURATION
# ==================================================

INFLUX_HOST = "http://localhost:8181"
INFLUX_DATABASE = "wetterdaten"
INFLUX_MEASUREMENT = "heidelberg_sensoren"

TOKEN_PFAD = os.path.expanduser("~/Desktop/Token")
with open(TOKEN_PFAD, "r", encoding="utf-8") as f:
    INFLUX_TOKEN = f.read().strip()

# ==================================================
# JSON-DATEI EINLESEN
# ==================================================

def lade_json(pfad):
    with open(pfad, "r", encoding="utf-8") as f:
        return json.load(f)

# ==================================================
# DATEN IN INFLUXDB 3 SCHREIBEN
# ==================================================

def schreibe_in_influx(daten):
    client = InfluxDBClient3(
        host=INFLUX_HOST,
        token=INFLUX_TOKEN,
        database=INFLUX_DATABASE,
    )

    punkte = []
    for eintrag in daten:
        # Sensor-Name als eindeutige ID
        sensor_name = eintrag.get("name", "unbekannt")
        
        # Zeitstempel (ISO-Format)
        ts = eintrag.get("timestamp")
        if ts is None:
            continue

        # Geodaten aus meta.geolocation
        geo = eintrag.get("meta", {}).get("geolocation", {})
        lat = geo.get("latitude")
        lon = geo.get("longitude")
        adresse = geo.get("address", "")

        # Punkt erstellen: Sensor-Name als Tag
        point = (
            Point(INFLUX_MEASUREMENT)
            .tag("sensor", sensor_name)
            .tag("adresse", adresse)
        )

        # Messwerte als Felder (nur wenn vorhanden und numerisch)
        felder = {
            "battery": eintrag.get("battery"),
            "temperature": eintrag.get("temperature"),
            "t_min": eintrag.get("t_min"),
            "t_max": eintrag.get("t_max"),
            "relativeHumidity": eintrag.get("relativeHumidity"),
            "atmosphericPressure": eintrag.get("atmosphericPressure"),
            "solarRadiation": eintrag.get("solarRadiation"),
            "irr_max": eintrag.get("irr_max"),
            "rain": eintrag.get("rain"),
            "rain_min_time": eintrag.get("rain_min_time"),
            # Geodaten als Felder (falls du sie auch als Werte willst)
            "latitude": lat,
            "longitude": lon,
        }

        for name, wert in felder.items():
            if wert is not None and not pd.isna(wert):
                try:
                    point = point.field(name, float(wert))
                except (ValueError, TypeError):
                    pass  # Nicht-numerische Werte ignorieren

        point = point.time(ts)
        punkte.append(point)

    # In Batches schreiben
    BATCH_SIZE = 500
    for i in range(0, len(punkte), BATCH_SIZE):
        batch = punkte[i:i + BATCH_SIZE]
        try:
            client.write(batch)
            print(f"Batch {i // BATCH_SIZE + 1}: {len(batch)} Punkte geschrieben")
        except Exception as e:
            print(f"FEHLER Batch {i // BATCH_SIZE + 1}: {repr(e)}")

    client.close()
    print(f"Fertig: {len(punkte)} Punkte insgesamt geschrieben.")

# ==================================================
# MAIN
# ==================================================

def main():
    # Pfad zur JSON-Datei abfragen
    pfad = input("Pfad zur JSON-Datei: ").strip()
    
    # Tilde (~) auflösen
    pfad = os.path.expanduser(pfad)
    
    if not os.path.exists(pfad):
        print(f"Datei nicht gefunden: {pfad}")
        return
    
    print(f"Lade Datei: {pfad}")
    daten = lade_json(pfad)
    print(f"Erhalten: {len(daten)} Einträge")
    
    if not daten:
        print("Keine Daten in der Datei.")
        return
    
    # Vorschau
    print(f"Beispiel-Eintrag: {json.dumps(daten[0], indent=2)[:500]}")
    
    # In InfluxDB schreiben
    schreibe_in_influx(daten)

if __name__ == "__main__":
    main()
