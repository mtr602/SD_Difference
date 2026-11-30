#!/usr/bin/env python3
"""Retrieve publisher files byte for byte and record their provenance."""
import argparse
import csv
import hashlib
import json
import os
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw"
ACS = "https://www2.census.gov/programs-surveys/acs"
TABLES = ("B01001", "B15002", "B19013", "B23001")
STATES = dict(line.split(" ", 1) for line in """AL Alabama
AK Alaska
AZ Arizona
AR Arkansas
CA California
CO Colorado
CT Connecticut
DE Delaware
FL Florida
GA Georgia
HI Hawaii
ID Idaho
IL Illinois
IN Indiana
IA Iowa
KS Kansas
KY Kentucky
LA Louisiana
ME Maine
MD Maryland
MA Massachusetts
MI Michigan
MN Minnesota
MS Mississippi
MO Missouri
MT Montana
NE Nebraska
NV Nevada
NH New Hampshire
NJ New Jersey
NM New Mexico
NY New York
NC North Carolina
ND North Dakota
OH Ohio
OK Oklahoma
OR Oregon
PA Pennsylvania
RI Rhode Island
SC South Carolina
SD South Dakota
TN Tennessee
TX Texas
UT Utah
VT Vermont
VA Virginia
WA Washington
WV West Virginia
WI Wisconsin
WY Wyoming""".splitlines())

def retrieve(job):
    name, url = job
    path = RAW / name
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        if not path.exists():
            for attempt in range(3):
                try:
                    request_url = url if attempt == 0 or "www2.census.gov" not in url else url + ("&" if "?" in url else "?") + "download=1"
                    with urlopen(request_url, timeout=22) as response:
                        content = response.read()
                        if not content or (path.suffix != ".html" and content.lstrip().lower().startswith((b"<!doctype html", b"<html"))):
                            raise ValueError("Expected a data file, received an empty body or HTML")
                    temporary = path.with_suffix(path.suffix + ".part")
                    temporary.write_bytes(content)
                    os.replace(temporary, path)
                    break
                except (OSError, ValueError):
                    if attempt == 2:
                        raise
                    time.sleep(attempt + 1)
        content = path.read_bytes()
        return dict(path=name, url=url, bytes=len(content), sha256=hashlib.sha256(content).hexdigest())
    except (OSError, ValueError) as error:
        return dict(path=name, url=url, error=str(error))

def sequence_lookup(path):
    with path.open(encoding="latin-1", newline="") as handle:
        return {
            row["Table ID"]: (row["Sequence Number"].zfill(4), int(row["Start Position"]) - 1)
            for row in csv.DictReader(handle)
            if row["Table ID"] in TABLES and row["Start Position"].strip()
        }

def archive_members(year, locations, cache, previous):
    """Copy original files out of Census's nationwide archive without changing bytes."""
    url = f"{ACS}/summary_file/{year}/data/1_year_entire_sf/All_Geographies.zip"
    cache.mkdir(parents=True, exist_ok=True)
    archive = cache / f"{year}.zip"
    if not archive.exists():
        temporary = archive.with_suffix(".part")
        with urlopen(url, timeout=90) as response, temporary.open("wb") as output:
            shutil.copyfileobj(response, output)
        temporary.replace(archive)
    with ZipFile(archive) as bundle:
        for postal in STATES:
            suffix = f"{year}1{postal.lower()}"
            prefix = f"acs/{year}/{postal}"
            geo = f"g{suffix}.csv"
            members = [geo] if not (RAW / prefix / geo).exists() or f"{prefix}/{geo}" in previous else []
            for sequence in sorted({value[0] for value in locations.values()}):
                name = f"{suffix}{sequence}000"
                if not (RAW / prefix / f"{name}.zip").exists():
                    members.extend((f"e{name}.txt", f"m{name}.txt"))
            for name in members:
                dest = RAW / prefix / name
                if not dest.exists():
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    with bundle.open(name) as source, dest.with_suffix(".part").open("wb") as output:
                        shutil.copyfileobj(source, output)
                    dest.with_suffix(".part").replace(dest)
                content = dest.read_bytes()
                yield dict(path=f"{prefix}/{name}", url=url, archive_member=name,
                           bytes=len(content), sha256=hashlib.sha256(content).hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive-dir", type=Path,
                        help="Cache nationwide legacy ACS archives outside data/raw")
    args = parser.parse_args()
    lookups = [
        (f"acs/{year}/lookup.txt", f"{ACS}/summary_file/{year}/documentation/user_tools/ACS_1yr_Seq_Table_Number_Lookup.txt")
        for year in range(2015, 2018)
    ]
    previous_path = ROOT / "data/manifest.json"
    previous = json.loads(previous_path.read_text()) if previous_path.exists() else []
    archive_paths = {item["path"] for item in previous if "archive_member" in item}
    jobs = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        manifest = list(pool.map(retrieve, lookups))
        for entry in manifest.copy():
            path = RAW / entry["path"]
            if "error" in entry:
                continue
            year = path.parent.name
            locations = sequence_lookup(path)
            if args.archive_dir:
                manifest.extend(archive_members(year, locations, args.archive_dir, archive_paths))
            if not args.archive_dir:
                archive_url = f"{ACS}/summary_file/{year}/data/1_year_entire_sf/All_Geographies.zip"
                manifest.extend(item for item in previous
                                if item.get("url") == archive_url and "archive_member" in item
                                and (RAW / item["path"]).exists())
            indexed = {item["path"] for item in manifest}
            for postal, state in STATES.items():
                base = f"{ACS}/summary_file/{year}/data/1_year_seq_by_state/{state.replace(' ', '')}"
                filenames = [f"g{year}1{postal.lower()}.csv"]
                filenames.extend(f"{year}1{postal.lower()}{seq}000.zip" for seq in sorted({v[0] for v in locations.values()}))
                for filename in filenames:
                    name = f"acs/{year}/{postal}/{filename}"
                    original = f"acs/{year}/{postal}/e{Path(filename).stem}.txt"
                    if name not in indexed and original not in indexed:
                        jobs.append((name, f"{base}/{filename}"))
        for year in range(2021, 2026):
            for table in TABLES:
                filename = f"acsdt1y{year}-{table.lower()}.dat"
                jobs.append((f"acs/{year}/{filename}", f"{ACS}/summary_file/{year}/table-based-SF/data/1YRData/{filename}"))
        with (ROOT / "scripts/sources.csv").open(newline="") as handle:
            jobs.extend((row["path"], row["url"]) for row in csv.DictReader(handle))
        manifest.extend(pool.map(retrieve, jobs))
    (ROOT / "data/manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    failures = [item for item in manifest if "error" in item]
    print(f"{len(manifest) - len(failures)} files present, {len(failures)} download failures")
    for item in failures:
        print(item["path"], item["error"])
    return bool(failures)

if __name__ == "__main__":
    raise SystemExit(main())
