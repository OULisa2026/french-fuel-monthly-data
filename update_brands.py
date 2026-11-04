"""Refresh the separately licensed ODbL station-name table without a model."""
import csv
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parent
DATASET = "https://www.data.gouv.fr/api/1/datasets/6a0f63071a36d728807f9026/"
SOURCE = "https://www.data.gouv.fr/datasets/referentiel-des-noms-et-enseignes-de-stations-service-enrichi-par-openstreetmap"
OUT = ROOT / "data" / "station-names.json"

def main():
    with urllib.request.urlopen(DATASET, timeout=30) as response:
        dataset = json.load(response)
    if dataset.get("license") != "odc-odbl":
        raise ValueError("Source licence changed; review before using")
    resource = next(r for r in dataset["resources"] if r.get("format") == "csv")
    with tempfile.TemporaryDirectory(prefix="brands-") as work:
        csv_path = Path(work) / "stations.csv"
        with urllib.request.urlopen(resource["url"], timeout=120) as response:
            csv_path.write_bytes(response.read())
        stations = {}
        with csv_path.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                raw_id = row.get("id_station_officiel", "").strip()
                name = " ".join(row.get("nom_normalise", "").split())
                if not raw_id.isdigit() or not name:
                    continue
                station_id = str(int(raw_id))
                if station_id in stations and stations[station_id]["name"] != name:
                    raise ValueError(f"Conflicting names for {station_id}")
                entry = {"name": name, "brand": name}
                try:
                    entry.update(lat=float(row["latitude_osm"]), lon=float(row["longitude_osm"]))
                except (KeyError, ValueError):
                    pass
                stations[station_id] = entry
        if len(stations) < 100:
            raise ValueError("Unexpectedly small source; refusing to replace names")
        result = {"sourceUrl": SOURCE, "license": "ODbL-1.0", "licenseUrl": "https://opendatacommons.org/licenses/odbl/1-0/",
                  "attribution": "Enseignes : © contributeurs OpenStreetMap, traitement Chiffrex · ODbL 1.0 · openstreetmap.org/copyright",
                  "updatedAt": resource["last_modified"][:10], "generatedAt": datetime.now(timezone.utc).isoformat(),
                  "sourceSha256": hashlib.sha256(csv_path.read_bytes()).hexdigest(), "stations": stations}
        OUT.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=".station-names-", suffix=".tmp", dir=OUT.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(result, stream, ensure_ascii=False, separators=(",", ":")); stream.write("\n")
            os.replace(temporary, OUT)
        finally:
            if Path(temporary).exists(): Path(temporary).unlink()
    print(json.dumps({"saved": str(OUT), "stations": len(stations), "updatedAt": result["updatedAt"], "modelTokens": 0}))

if __name__ == "__main__":
    main()
