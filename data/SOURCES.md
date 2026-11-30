# Data sources and validation

The target is the 50 U.S. states over calendar years 2015–2025, or 550 state-years. Source files often include national totals, the District of Columbia, territories, or substate areas. Those records remain in the original files. State coverage checks use two-digit Census FIPS codes or exact state names and exclude those extra geographies.

`raw/` contains byte-for-byte publisher responses or byte-for-byte members extracted from Census archives. `manifest.json` lists download URLs, source archive members where applicable, sizes and SHA-256 hashes. It also records retrieval failures. The audit outputs and policy event transcriptions are outside `raw/`.

## Live births and fertility

Live births are counted by the mother's state of residence. The general fertility rate (GFR) is all live births per 1,000 females ages 15–44. It differs from the total fertility rate, which aggregates age-specific rates.

- **2015–2024.** `raw/nchs/fertility-state.json` is the published CDC visualization payload containing both final state birth counts and final GFRs. The annual NCHS final reports, collected as PDFs, give release detail and technical notes. [CDC Stats of the States](https://www.cdc.gov/nchs/state-stats/births/fertility-rate.html) · [Raw visualization payload](https://www.cdc.gov/nchs/pressroom/sosmap/fertility_rate/fertility_dfe.json) · [NVSS Birth Data](https://www.cdc.gov/nchs/nvss/births.htm)
- **2025.** Table 2 of the final Natality User Guide has resident live-birth counts. Population Table 2 gives the July 1 female population ages 15–44. The validation script checks all state rows, reconciles the national total including D.C. and reproduces the national published GFR of 53.2. `natality_2025_check.csv` gives state rates calculated from those two final-release tables, rounded to one decimal. The 2025 state rates are flagged as calculated. CDC WONDER offers a published final state export by year and state of residence. The automated export returned an error during collection. [2025 Natality User Guide](https://ftp.cdc.gov/pub/Health_Statistics/NCHS/Dataset_Documentation/DVS/natality/UserGuide2025.pdf) · [Final 2025 highlights](https://www.cdc.gov/nchs/data/databriefs/db571.pdf) · [Final 2016–2025 CDC WONDER query](https://wonder.cdc.gov/natality-expanded-current.html)
- **Provisional releases.** `2025-provisional.pdf` is the earlier VSRR national report. `provisional-national-state.csv` is a separate VSRR provisional download. The retrieved snapshot covers a limited set of months in 2023–2024. Neither file contributes to the annual validation results. [2025 Provisional Report](https://www.cdc.gov/nchs/data/vsrr/vsrr043.pdf) · [State and National Provisional Counts](https://data.cdc.gov/National-Center-for-Health-Statistics/VSRR-State-and-National-Provisional-Counts-for-Liv/hmz2-vwda)

## Income, education, unemployment and age

Regular years use the Census Bureau's published ACS 1-year Detailed Tables. The files contain survey estimates and margins of error. In 2015–2017 the script uses Census sequence lookups and the state-level geography record to locate each table. It retains published individual sequence ZIPs and geography CSVs where available. For other files it retrieves the Census nationwide ZIP in a cache and copies the required original geography, estimate and margin-of-error members into `raw/`. The 2018–2019 table files are Census prototypes of the table-based format. For 2021–2025 the script retrieves the table-based files and checks the state records. [ACS Summary File](https://www.census.gov/programs-surveys/acs/data/summary-file.html) · [Census bulk download directory](https://www2.census.gov/programs-surveys/acs/summary_file/)

| Variable | Official measure |
|---|---|
| Median household income | B19013 line 1. Median household income in the past 12 months, in inflation-adjusted dollars of the survey year. Universe is households. |
| Female educational attainment | B15002 lines 19–35. Total and mutually exclusive educational attainment counts for females age 25 and older. |
| Female unemployment rate | B23001 has female unemployment and civilian labor force counts by age for ages 16 and older. The rate is 100 times the sum of unemployed females divided by the sum of the female civilian labor force. For the first ten female age groups the denominator is the civilian subline. For ages 65 and over the table lists employed and unemployed directly under labor force. |
| Female age distribution | B01001 lines 26–49. Total female population and age-bin counts. The ACS categories include single ages and wider bins. |

The standard 2020 ACS 1-year release was canceled. The available 2020 products use different methods.

- **Income.** XK201902 is the 2020 experimental ACS median household income estimate, in 2020 inflation-adjusted dollars. Retained experimental workbooks XK201501 and XK202301 document that their education and employment tables cover both sexes together.
- **Education.** The 50 state person-file ZIPs are the 2020 ACS 1-year experimental PUMS. The audit totals experimental person weights `PWGTP` by `SCHL` for records with `SEX=2` and `AGEP>=25`. `female_education_2020_check.csv` gives the sample counts and weighted population checks for all 24 PUMS education codes. This estimate uses a public-use subsample and experimental weighting. Census advises against direct comparisons with standard ACS estimates. [Experimental tables](https://www.census.gov/programs-surveys/acs/data/experimental-data/1-year.html) · [Experimental PUMS and documentation](https://www.census.gov/programs-surveys/acs/data/experimental-data/2020-1-year-pums.html)
- **Unemployment.** BLS Geographic Profile Table 14 supplies the annual-average CPS unemployment rate for women age 16 and older. The rate is a percent of the civilian labor force. The denominator population is civilian noninstitutional. BLS workbooks for other collected years are available as independent published estimates. Coverage uses BLS where the ACS counts are unavailable. [2020 Geographic Profile](https://www.bls.gov/opub/geographic-profile/2020/) · [BLS archive](https://www.bls.gov/opub/geographic-profile/archive.htm)
- **Age.** Census Population Estimates Program files provide July 1 resident population estimates by sex and single year of age through age 84, with a top category of 85 and older. Use `SEX=2`, `ORIGIN=0` and sum the six mutually exclusive race groups within each state and age. The intercensal file covers 2015–2019 and Vintage 2025 covers 2020–2025. Coverage uses PEP when an ACS age distribution is unavailable. [2010–2020 intercensal file](https://www2.census.gov/programs-surveys/popest/datasets/2010-2020/intercensal/state/asrh/sc-est2020int-alldata6.csv) · [Vintage 2025 file](https://www2.census.gov/programs-surveys/popest/datasets/2020-2025/state/asrh/sc-est2025-alldata6.csv)

Census SAIPE state and county files are supplementary. They contain model-based median household income in annual dollars. The state-equivalent record uses county code zero. Coverage uses SAIPE where the standard ACS estimate is unavailable. [Census SAIPE releases](https://www.census.gov/programs-surveys/saipe/data/datasets.html) · [SAIPE methodology](https://www.census.gov/programs-surveys/saipe/technical-documentation/methodology.html)

## Abortion policy

The raw policy directory contains official Congressional Research Service reports, statutes, agency notices and court-related sources. R47595.19 is a July 2025 snapshot, and R47595.20 is a September 2026 snapshot used to recover historical facts through December 31, 2025. The Congressional Research Service search window in the later report starts September 1, 2021, and the report inventories overlapping laws, including some repealed or enjoined laws. It does not provide continuous historical enforcement dates across the 50 states.

`policy_events.csv` transcribes a subset of source-supported dates. It distinguishes statutory effective dates, trigger activations, injunction changes, repeals and constitutional amendments. These event types describe different legal facts. An absent row means the state-year chronology is unverified. The audit marks source-supported events as partial evidence because it does not cover the full sequence of relevant orders, stays, certifications and statutory changes. Exact policy timing across all 50 states remains incomplete, especially before September 2021. Some cited official pages were readable through the web index but rejected direct file downloads. Their URLs and transfer errors are recorded in the manifest. [CRS R47595, July 2025](https://www.congress.gov/crs_external_products/R/PDF/R47595/R47595.19.pdf) · [CRS R47595, September 2026](https://www.congress.gov/crs_external_products/R/PDF/R47595/R47595.20.pdf) · [CRS trigger-law overview](https://www.congress.gov/crs_external_products/LSB/PDF/LSB10779/LSB10779.5.pdf)

## Reproduction

Use Python 3.10 or newer and Poppler's `pdftotext`. Install the workbook reader with `python -m pip install -r requirements.txt`.

```bash
python scripts/collect.py --archive-dir /tmp/sd-difference-acs-cache
python scripts/validate.py
```

The Census archive cache can take roughly 1.4 GB on a clean run. The collector reuses raw files already on disk and retries failed transfers. It records unavailable files in the manifest and exits nonzero when a requested download fails. Validation can run against that manifest and report the available coverage. With a complete checkout and no changes to the inputs, run validation alone.

`coverage.csv` is a 3,850-row inventory of seven variables across the 550 state-years. It distinguishes final natality, calculated rates, regular ACS, experimental sources, official alternatives and gaps. The scripts check raw file hashes, state identifiers, required values, natality arithmetic, coverage and basic input plausibility. They do not impute observations or assign treatment and control groups.
