# Real Pakistani data: what exists, what is used, how to add more

## Honest status
| Need | Real Pakistani source found | Used now? |
|---|---|---|
| **Hourly** traffic by time of day / weekday / weather | None openly downloadable. (IEEE DataPort "counting-station-1471" is hourly but its location is unstated and needs an IEEE login.) | **No** - still the I-94 (USA) stand-in |
| **Daily** counts per road, by vehicle class (incl. motorcycles/rickshaws, cars, buses, trucks) | Punjab Communication & Works Dept, *Traffic Summary* books 2019-2025 (free PDFs, https://cnw.punjab.gov.pk) | **Yes, once you import them** (see below) |
| Road network | OpenStreetMap / HOT Pakistan roads export (https://data.humdata.org/dataset/hotosm_pak_roads) | No - network is hand-built (55 cities, 77 links) |
| Older national study | JICA Pakistan Transport Plan Study (https://openjicareport.jica.go.jp/pdf/11821907_05.pdf) | No |

Limits of the Punjab books: Punjab roads only (no Sindh/KP/Balochistan), annual-average **daily** totals, manual
counts covering a minority of the network (the 2025 book says ~24%), some stations "not conducted". Motorcycles and
rickshaws are one combined column (no separate rickshaw / loader class).

## Add the Punjab counts (5 minutes)
1. Download one or more "Traffic Summary" PDFs from cnw.punjab.gov.pk and put them in `data/pakistan/raw/`.
2. `python tools/import_punjab_aadt.py data/pakistan/raw/*.pdf`  (needs `pdftotext` from poppler, or `pip install pdfplumber`)
3. It prints, per file, how many station rows were found and how many pass the self-check (the 12 vehicle columns
   must add up to the printed total). Tell me the pass rate - if it is low the book's layout differs and I'll adapt it.
4. Restart the site: the Overview tab shows a "Real Pakistani traffic counts" card (vehicle mix + busiest stations).
5. Commit `data/pakistan/punjab_aadt.csv` and push - Render redeploys.

The importer was tested on four real rows copied from the 2025 book (all four passed the sum check). It has NOT yet
been run on a whole book.

## Getting the missing piece: hourly Pakistani counts
No dataset to download, so it has to be measured or requested:
* Film a road for 24 h (or sample 1 h per time band) and count by hour with the detector -> a real local hourly profile.
* Ask NHA / Motorway Police / Punjab Highways Planning & Design / city traffic police for hourly ATC (automatic
  traffic counter) data; request it as CSV by letter or RTI.
* Put the result in `data/traffic.csv` with the same columns as now and run `python run_all.py`; everything retrains.
