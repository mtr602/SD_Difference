#!/usr/bin/env python3
"""Validate raw files and report observed state-years and remaining gaps."""
import csv
import hashlib
import io
import json
import re
import subprocess
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from zipfile import ZipFile

from openpyxl import load_workbook

from collect import RAW, ROOT, STATES, sequence_lookup

ACS_FIELDS = {
    "B01001": ("female_age_distribution", list(range(26, 50))),
    "B15002": ("female_educational_attainment", list(range(19, 36))),
    "B19013": ("median_household_income", [1]),
    "B23001": ("female_unemployment_rate", [n + offset for n in
                (94, 101, 108, 115, 122, 129, 136, 143, 150, 157, 162, 167, 172)
                for offset in (-2, 0)]),
}
YEARS = range(2015, 2026)
STATE_CODES = dict(zip(STATES, """
01 02 04 05 06 08 09 10 12 13 15 16 17 18 19 20 21 22 23 24 25
26 27 28 29 30 31 32 33 34 35 36 37 38 39 40 41 42 44 45 46 47
48 49 50 51 53 54 55 56
""".split(), strict=True))
NAME_TO_POSTAL = {name: code for code, name in STATES.items()}


def has_values(values):
    try:
        return all(int(value) >= 0 for value in values)
    except (ValueError, TypeError):
        return False


def acs_table_states(path, table, lines):
    if not path.exists():
        return set()
    geography = {f"0400000US{fips}": postal for postal, fips in STATE_CODES.items()}
    states = set()
    seen = set()
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="|")
        for row in reader:
            postal = geography.get(row.get("GEO_ID", row.get("#GEO_ID")))
            if postal is None:
                continue
            assert postal not in seen, (path, postal)
            seen.add(postal)
            values = [row.get(f"{table}_E{line:03}", row.get(f"{table}_{line:03}E")) for line in lines]
            if valid_acs_values(table, values):
                states.add(postal)
    return states


def valid_acs_values(table, values):
    if not has_values(values):
        return False
    values = list(map(int, values))
    if table == "B23001":
        return sum(values[::2]) > 0 and all(
            unemployed <= labor_force for labor_force, unemployed in zip(values[::2], values[1::2])
        )
    return all(value > 0 for value in values[:1])


def legacy_acs_states(year, table, lines):
    folder = RAW / "acs" / str(year)
    lookup = folder / "lookup.txt"
    if not lookup.exists():
        return set()
    sequence, start = sequence_lookup(lookup)[table]
    states = set()
    for postal, fips in STATE_CODES.items():
        suffix = f"{year}1{postal.lower()}"
        geography = folder / postal / f"g{suffix}.csv"
        filename = f"{suffix}{sequence}000"
        archive = folder / postal / f"{filename}.zip"
        extracted = folder / postal / f"e{filename}.txt"
        if not geography.exists() or not (archive.exists() or extracted.exists()):
            continue
        with geography.open(encoding="latin-1", newline="") as handle:
            ids = [row[4] for row in csv.reader(handle) if f"04000US{fips}" in row]
        assert len(ids) == 1, geography
        if archive.exists():
            with ZipFile(archive) as bundle:
                content = bundle.read(f"e{filename}.txt")
        else:
            content = extracted.read_bytes()
        rows = [row for row in csv.reader(io.StringIO(content.decode("latin-1")))
                if row[5] == ids[0]]
        assert len(rows) == 1, archive
        if valid_acs_values(table, [rows[0][start + line - 1] for line in lines]):
            states.add(postal)
    return states


def write_csv(filename, header, rows):
    with (ROOT / "data" / filename).open("w", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def natality(coverage):
    natality_path = RAW / "nchs/fertility-state.json"
    if natality_path.exists():
        for row in json.loads(natality_path.read_text())["data"]:
            year, postal = int(row["YEAR"]), row["STATE"]
            if year not in range(2015, 2025) or postal not in STATES:
                continue
            assert (year, postal, "live_births") not in coverage, row
            assert int(row["BIRTHS"]) > 0 and 0 < float(row["FERTILITY RATE"]) < 200, row
            for variable in ("live_births", "general_fertility_rate"):
                coverage[year, postal, variable] = ("final", "nchs/fertility-state.json")

    guide = RAW / "nchs/2025-natality-user-guide.pdf"
    if not guide.exists():
        return
    text = subprocess.check_output(["pdftotext", "-layout", str(guide), "-"], text=True)
    birth_table = next(page for page in text.split("\f")
                       if page.startswith("Table 2. Births by place of occurrence and residence"))
    after_table = text.split(birth_table, 1)[1].split("Births occurring to US territorial residents", 1)[0]
    population_table = next(page for page in text.split("\f")
                             if page.startswith("Population Table 2. Estimated total population, female population aged"))
    area = "|".join(map(re.escape, [*STATES.values(), "District of Columbia", "United States"]))
    def extract(table, minimum_columns):
        rows = {}
        for match in re.finditer(rf"^ *({area}) +([0-9,]+(?: +[0-9,]+)+) *$", table.replace("\f", "\n"), re.M):
            name, numbers = match.groups()
            values = [int(n.replace(",", "")) for n in numbers.split()]
            if len(values) >= minimum_columns:
                assert name not in rows
                rows[name] = values
        return rows
    births = extract(birth_table + after_table, 2)
    population = extract(population_table, 11)
    assert set(STATES.values()) <= births.keys() & population.keys()
    assert sum(births[name][1] for name in (*STATES.values(), "District of Columbia")) == births["United States"][1]
    assert round(1000 * births["United States"][1] / population["United States"][1], 1) == 53.2
    rates = []
    for postal, name in STATES.items():
        count, denominator = births[name][1], population[name][1]
        assert denominator == sum(population[name][i] for i in (3, 6, 7, 8, 9, 10))
        rates.append((postal, name, 2025, count, denominator, f"{1000 * count / denominator:.1f}"))
        coverage[2025, postal, "live_births"] = ("final", "NCHS User Guide, Table 2")
        coverage[2025, postal, "general_fertility_rate"] = (
            "calculated_from_official_final_inputs", "NCHS User Guide, Tables 2 and Population 2")
    write_csv("natality_2025_check.csv",
              ("state", "state_name", "year", "final_resident_births", "female_population_15_44",
               "calculated_births_per_1000"), rates)


def other_releases(coverage):
    income = RAW / "acs/2020/XK201902.xlsx"
    if income.exists():
        with income.open("rb") as handle:
            workbook = load_workbook(handle, read_only=True, data_only=True)
            rows = list(workbook["Data"].values)
            for name, value in zip(rows[6], rows[8]):
                if name in NAME_TO_POSTAL and has_values([str(value).replace(",", "")]):
                    coverage[2020, NAME_TO_POSTAL[name], "median_household_income"] = (
                        "experimental", "ACS XK201902")
            workbook.close()

    for bls in sorted((RAW / "bls").glob("*/*.xlsx")):
        year = int(bls.parent.name)
        workbook = load_workbook(bls, read_only=True, data_only=True)
        state = None
        for row in workbook[f"gp{year % 100:02}_14"].values:
            if row[0] in NAME_TO_POSTAL:
                state = row[0]
            elif state and row[0] == "Women":
                if isinstance(row[7], (int, float)) and 0 <= row[7] <= 100:
                    coverage.setdefault((year, NAME_TO_POSTAL[state], "female_unemployment_rate"),
                                        ("published_annual_average_cps", "BLS Geographic Profile Table 14"))
                state = None
            elif row[0] == "District of Columbia":
                state = None
        workbook.close()

    for path in sorted((RAW / "saipe").glob("*/*.txt")):
        year = int(path.parent.name)
        fips_to_postal = {fips: code for code, fips in STATE_CODES.items()}
        for line in path.read_text(encoding="latin-1").splitlines():
            fields = line.split()
            if len(fields) > 20 and fields[0] in fips_to_postal and fields[1] == "0" and has_values([fields[20]]):
                postal = fips_to_postal[fields[0]]
                coverage.setdefault((year, postal, "median_household_income"),
                                    ("published_model_based_saipe", path.name))

    for filename, years in [("sc-est2020int-alldata6.csv", range(2015, 2020)),
                            ("sc-est2025-alldata6.csv", range(2020, 2026))]:
        path = RAW / "population" / filename
        if not path.exists():
            continue
        cells = defaultdict(set)
        with path.open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                state = NAME_TO_POSTAL.get(row["NAME"])
                if state and row["SEX"] == "2" and row["ORIGIN"] == "0" and row["AGE"].isdigit():
                    key = (int(row["AGE"]), row["RACE"])
                    if 0 <= key[0] <= 85 and key[1] in set("123456"):
                        for year in years:
                            if has_values([row[f"POPESTIMATE{year}"]]):
                                cells[year, state].add(key)
        for (year, state), found in cells.items():
            if len(found) == 86 * 6:
                coverage.setdefault((year, state, "female_age_distribution"),
                                    ("published_population_estimates", path.name))


def validate_experimental_education(coverage):
    rows = []
    for state, fips in STATE_CODES.items():
        source = RAW / "acs/2020/pums" / f"csv_p{state.lower()}.zip"
        if not source.exists():
            continue
        weighted = Counter()
        unweighted = Counter()
        with ZipFile(source) as bundle, bundle.open(f"psam_p{fips}.csv") as member:
            reader = csv.reader(io.TextIOWrapper(member, encoding="utf-8-sig", newline=""))
            headers = next(reader)
            state_index, age, sex, education, weight = (
                headers.index(name) for name in ("ST", "AGEP", "SEX", "SCHL", "PWGTP")
            )
            for record in reader:
                assert record[state_index] == fips, source
                if record[sex] == "2" and int(record[age]) >= 25:
                    code, person_weight = int(record[education]), int(record[weight])
                    assert 1 <= code <= 24 and person_weight >= 0, source
                    weighted[code] += person_weight
                    unweighted[code] += 1
        assert sum(weighted.values()) > 0, source
        rows.extend((state, 2020, code, unweighted[code], weighted[code]) for code in range(1, 25))
        coverage[2020, state, "female_educational_attainment"] = (
            "calculated_from_experimental_pums", "2020 ACS 1-year experimental PUMS")
    write_csv("female_education_2020_check.csv",
              ("state", "year", "schl_code", "sample_count", "weighted_population"), rows)


def check_manifest():
    path = ROOT / "data/manifest.json"
    manifest = json.loads(path.read_text())
    paths = [item["path"] for item in manifest if "error" not in item]
    assert len(paths) == len(set(paths)), "Duplicate paths in manifest"
    assert set(paths) == {p.relative_to(RAW).as_posix() for p in RAW.rglob("*") if p.is_file()}, "Manifest and raw directory differ"
    for item in manifest:
        if "error" in item:
            continue
        content = (RAW / item["path"]).read_bytes()
        assert len(content) == item["bytes"], item["path"]
        assert hashlib.sha256(content).hexdigest() == item["sha256"], item["path"]


def main():
    check_manifest()
    coverage = {}
    natality(coverage)
    for year in YEARS:
        if year == 2020:
            continue
        for table, (variable, lines) in ACS_FIELDS.items():
            path = RAW / "acs" / str(year) / f"acsdt1y{year}-{table.lower()}.dat"
            states = acs_table_states(path, table, lines)
            if year < 2020 and len(states) != 50:
                states |= legacy_acs_states(year, table, lines)
            for state in states:
                coverage[year, state, variable] = ("published_acs_1_year", table)
    other_releases(coverage)
    validate_experimental_education(coverage)
    events_path = ROOT / "data/policy_events.csv"
    with events_path.open(newline="") as handle:
        events = Counter()
        seen = set()
        for row in csv.DictReader(handle):
            year = date.fromisoformat(row["date"]).year
            key = (row["state"], row["date"], row["event_type"], row["provision"])
            assert key not in seen and row["state"] in STATES and year in YEARS and row["source"], row
            seen.add(key)
            events[year, row["state"]] += 1
    variables = [v for v, _ in ACS_FIELDS.values()] + ["live_births", "general_fertility_rate", "abortion_ban_effective_dates"]
    rows = []
    for year in YEARS:
        for state in STATES:
            for variable in variables:
                key = year, state, variable
                if variable == "abortion_ban_effective_dates":
                    status = "partial_policy_evidence" if events[year, state] else "policy_chronology_unverified"
                    source = "Policy inventory and cited event sources"
                else:
                    status, source = coverage.get(key, ("missing", ""))
                    if year == 2020 and variable == "female_educational_attainment" and status == "missing":
                        status, source = "no_standard_acs_1_year_release", "XK201501 is all sexes"
                rows.append((*key, status, source))
    write_csv("coverage.csv", ("year", "state", "variable", "status", "source"), rows)
    totals = Counter((variable, status) for _, _, variable, status, _ in rows)
    for (variable, status), amount in sorted(totals.items()):
        print(f"{variable}: {status} = {amount}")
    print(f"Validated {len(rows)} variable-by-state-year coverage records.")

if __name__ == "__main__":
    main()
