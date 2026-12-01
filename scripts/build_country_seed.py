"""Generate seeds/country.csv (ISO 3166 list + continent). Run once; the CSV is versioned.

    pip install pycountry
    python scripts/build_country_seed.py

pycountry is only needed to (re)generate the seed, not to run the ETL.
"""

import csv
from pathlib import Path

import pycountry

CONTINENTS = {
    "Africa": "DZ AO BJ BW BF BI CV CM CF TD KM CG CD CI DJ EG GQ ER SZ ET GA GM GH GN GW KE LS LR LY MG MW ML MR MU YT "
              "MA MZ NA NE NG RE RW SH ST SN SC SL SO ZA SS SD TZ TG TN UG EH ZM ZW",
    "Asia": "AF AM AZ BH BD BT BN KH CN CY GE HK IN ID IR IQ IL JP JO KZ KW KG LA LB MO MY MV MN MM NP KP OM PK PS PH "
            "QA SA SG KR LK SY TW TJ TH TL TR TM AE UZ VN YE",
    "Europe": "AX AL AD AT BY BE BA BG HR CZ DK EE FO FI FR DE GI GR GG VA HU IS IE IM IT JE XK LV LI LT LU MT MD MC ME "
              "NL MK NO PL PT RO RU SM RS SK SI ES SJ SE CH UA GB",
    "North America": "AI AG AW BS BB BZ BM BQ VG CA KY CR CU CW DM DO SV GL GD GP GT HT HN JM MQ MX MS NI PA PR BL KN LC "
                     "MF PM VC SX TT TC US VI UM",
    "South America": "AR BO BR CL CO EC FK GF GY PY PE SR UY VE",
    "Oceania": "AS AU CC CX CK FJ PF GU KI MH FM NR NC NZ NU NF MP PW PG PN WS SB TK TO TV VU WF",
    "Antarctica": "AQ BV TF HM GS IO",
}
CONTINENT_OF = {code: name for name, codes in CONTINENTS.items() for code in codes.split()}

out = Path(__file__).resolve().parents[1] / "seeds" / "country.csv"
out.parent.mkdir(exist_ok=True)
rows = []
for c in pycountry.countries:
    name = getattr(c, "common_name", None) or c.name
    rows.append((c.alpha_2, c.alpha_3, name, getattr(c, "official_name", "") or "", CONTINENT_OF.get(c.alpha_2, "Unknown")))

with open(out, "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh)
    w.writerow(["iso2", "iso3", "country_name", "official_name", "continent"])
    w.writerows(sorted(rows))

missing = [r[0] for r in rows if r[4] == "Unknown"]
print(f"{len(rows)} countries written to {out}; without continent: {missing or 'none'}")
