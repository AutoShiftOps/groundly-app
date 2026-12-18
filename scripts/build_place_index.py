#!/usr/bin/env python3
"""Build the compact, deterministic place index used by Tekharyn.

Coverage: Canadian populated places at >=1,000 population and worldwide
populated places at >=15,000, plus GeoNames country and admin1 records.
GeoNames data is CC BY 4.0; see the generated metadata and docs/place-index.md.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import unicodedata
import zipfile
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = REPO_ROOT / "data" / "place_index.json.gz"
ATTRIBUTION_URL = "https://www.geonames.org/"
README_URL = "https://download.geonames.org/export/dump/readme.txt"
EXPORT_URL = "https://www.geonames.org/export/"


def fold(value: str) -> str:
    value = unicodedata.normalize("NFKD", value)
    return " ".join("".join(ch for ch in value if not unicodedata.combining(ch)).casefold().split())


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def rows_in_zip(path: Path):
    with zipfile.ZipFile(path) as archive:
        member = next((name for name in archive.namelist() if name.endswith(".txt")), None)
        if not member:
            raise ValueError(f"No .txt member in {path}")
        with archive.open(member) as raw:
            for line in raw:
                row = line.decode("utf-8").rstrip("\n\r").split("\t")
                if row and row[0] and not row[0].startswith("#"):
                    yield row


def read_tsv(path: Path):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            row = line.rstrip("\n\r").split("\t")
            if row and row[0] and not row[0].startswith("#"):
                yield row


def load_countries(path: Path) -> dict[str, dict]:
    countries: dict[str, dict] = {}
    for row in read_tsv(path):
        if len(row) < 17:
            continue
        code = row[0].upper()
        countries[code] = {
            "id": row[16],
            "name": row[4],
            "iso2": code,
            "iso3": row[1].upper(),
            "aliases": [row[4], code, row[1].upper()],
        }
        if code == "GB":
            countries[code]["aliases"].extend(["UK", "Great Britain", "United Kingdom of Great Britain and Northern Ireland"])
        elif code == "US":
            countries[code]["aliases"].extend(["USA", "United States of America"])
    countries.setdefault("GB", {"id": "", "name": "United Kingdom", "iso2": "GB", "iso3": "GBR", "aliases": ["United Kingdom", "UK", "Great Britain", "GB", "GBR"]})
    countries.setdefault("US", {"id": "", "name": "United States", "iso2": "US", "iso3": "USA", "aliases": ["United States", "United States of America", "USA", "US", "US.A."]})
    return countries


def load_admin1(path: Path, countries: dict[str, dict]) -> dict[str, dict]:
    result: dict[str, dict] = {}
    for row in read_tsv(path):
        if len(row) < 4:
            continue
        key, name, ascii_name, geoname_id = row[:4]
        if "." not in key:
            continue
        country_code, raw_code = key.split(".", 1)
        country_code = country_code.upper()
        country = countries.get(country_code)
        if not country:
            continue
        iso_code = raw_code
        try:
            import pycountry
            wanted = {fold(name), fold(ascii_name)}
            matches = [sub for sub in pycountry.subdivisions if sub.country_code == country_code and fold(sub.name) in wanted]
            if matches:
                iso_code = matches[0].code.split("-", 1)[-1]
        except (ImportError, AttributeError):
            pass
        aliases = list(dict.fromkeys([name, ascii_name, raw_code, iso_code]))
        result[key] = {
            "id": geoname_id,
            "name": name,
            "ascii_name": ascii_name,
            "country": country["name"],
            "country_code": country_code,
            "admin1_code": iso_code,
            "aliases": aliases,
        }
    return result


def read_places(city_files: dict[str, Path], countries: dict[str, dict], admin1: dict[str, dict]) -> list[dict]:
    by_id: dict[str, dict] = {}
    for source_kind, path in city_files.items():
        for row in rows_in_zip(path):
            if len(row) < 15 or row[6] != "P":
                continue
            country_code = row[8].upper()
            try:
                population = int(row[14] or 0)
            except ValueError:
                population = 0
            if country_code == "CA":
                if population < 1000:
                    continue
            elif population < 15000:
                continue
            country = countries.get(country_code)
            if not country:
                continue
            admin_key = f"{country_code}.{row[10]}" if row[10] else ""
            region = admin1.get(admin_key)
            name, ascii_name = row[1], row[2]
            admin_name = region["name"] if region else None
            label_parts = [name]
            if admin_name and fold(admin_name) != fold(name):
                label_parts.append(admin_name)
            label_parts.append(country["name"])
            alternate_names = []
            for item in row[3].split(","):
                item = item.strip()
                if (item and item.isascii() and len(item) <= 80 and any(ch.isalpha() for ch in item)
                        and fold(item) not in {fold(name), fold(ascii_name)}):
                    if item not in alternate_names:
                        alternate_names.append(item)
                if len(alternate_names) >= 5:
                    break
            by_id[row[0]] = {
                "id": row[0],
                "name": name,
                "ascii_name": ascii_name,
                "label": ", ".join(label_parts),
                "type": "city",
                "country": country["name"],
                "country_code": country_code,
                "admin1_name": admin_name,
                "admin1_code": region["admin1_code"] if region else (row[10] or None),
                "population": population,
                "alternates": alternate_names,
                "source": "GeoNames",
            }
    return sorted(by_id.values(), key=lambda p: (fold(p["name"]), p["country_code"], p["admin1_code"] or "", p["id"]))


def make_index(raw_dir: Path, retrieved_date: str) -> dict:
    countries = load_countries(raw_dir / "countryInfo.txt")
    admin1 = load_admin1(raw_dir / "admin1CodesASCII.txt", countries)
    cities = read_places({
        "world": raw_dir / "cities15000.zip",
        "canada": raw_dir / "cities1000.zip",
    }, countries, admin1)
    places: list[dict] = list(cities)
    for key, region in sorted(admin1.items(), key=lambda item: (fold(item[1]["name"]), item[1]["country_code"], item[1]["admin1_code"])):
        label = f"{region['name']}, {region['country']}"
        places.append({
            "id": region["id"], "name": region["name"], "ascii_name": region["ascii_name"],
            "label": label, "type": "region", "country": region["country"],
            "country_code": region["country_code"], "admin1_name": region["name"],
            "admin1_code": region["admin1_code"], "population": 0,
            "alternates": [], "source": "GeoNames", "aliases": region["aliases"],
        })
    for code, country in sorted(countries.items(), key=lambda item: fold(item[1]["name"])):
        places.append({
            "id": country["id"] or f"country-{code.lower()}", "name": country["name"],
            "ascii_name": country["name"], "label": country["name"], "type": "country",
            "country": country["name"], "country_code": code, "admin1_name": None,
            "admin1_code": None, "population": 0, "alternates": [],
            "source": "GeoNames", "aliases": country["aliases"],
        })
    places.append({
        "id": "global", "name": "Global", "ascii_name": "Global", "label": "Global",
        "type": "global", "country": None, "country_code": None, "admin1_name": None,
        "admin1_code": None, "population": 0, "alternates": [], "source": "Tekharyn",
        "aliases": ["Global", "Global market", "Global (global default)", "Worldwide", "World"],
    })
    source_files = ["cities15000.zip", "cities1000.zip", "admin1CodesASCII.txt", "countryInfo.txt"]
    missing = [name for name in source_files if not (raw_dir / name).is_file()]
    if missing:
        raise FileNotFoundError(f"Missing GeoNames files: {', '.join(missing)}")
    return {
        "metadata": {
            "generator": "scripts/build_place_index.py",
            "retrieved_date": retrieved_date,
            "attribution": "GeoNames geographical database, CC BY 4.0",
            "attribution_url": ATTRIBUTION_URL,
            "license": "CC BY 4.0",
            "license_url": EXPORT_URL,
            "terms_url": README_URL,
            "city_coverage": "Canadian populated places with population >= 1000 and worldwide populated places with population >= 15000; countries and GeoNames admin1 regions included.",
            "coverage_note": "GeoNames data is provided as-is without guarantees of accuracy, timeliness, or completeness. Smaller non-Canadian localities may be absent. Bare-name matching is unique only within this index.",
            "source_sha256": {name: sha256(raw_dir / name) for name in source_files},
            "record_counts": {
                "city": len(cities),
                "region": sum(1 for p in places if p["type"] == "region"),
                "country": sum(1 for p in places if p["type"] == "country"),
            },
        },
        "places": places,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--retrieved-date", default=date.today().isoformat())
    args = parser.parse_args()
    data = make_index(args.source_dir, args.retrieved_date)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    with args.output.open("wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0, compresslevel=9) as compressed:
            compressed.write(payload)
    print(f"Wrote {args.output}: {len(data['places']):,} records, {args.output.stat().st_size:,} bytes")
    print(f"GeoNames retrieval date: {data['metadata']['retrieved_date']}")


if __name__ == "__main__":
    main()
