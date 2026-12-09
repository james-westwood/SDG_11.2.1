"""Generates tiny real BIFF .xls fixtures (xlrd 2 cannot read xlsx) for the streaming tests.

Run (xlwt is not a project dependency, so use a throwaway env):
    uv run --no-project --with xlwt python tests/fixtures/make_xls_fixtures.py

Writes tests/fixtures/xls_inputs/:
  SAPE10DT1-OA-syoa-sex-unformatted-London-mid2002-mid2012.xls       sheets London_2002..London_2012
  SAPE10DT4-OA-syoa-sex-unformatted-North-East-mid2002-mid2012.xls   sheets north_east_2002..north_east_2012
                                                                      (lowercase, written newest year first)
Same shape as the real ONS files: header on row 1: OA11CD, Sex, LAD11CD, All Ages, 0..89, 90+;
two rows (Sex 1, 2) per OA. value(oa_index, sex, age, year) = (oa_index+1)*sex + (age % 4)
+ (year-2011)*1000, with 90+ as age 90 (identical to pop_estimates_fixture.value).
OAs: London E00000001 (index 0), E00000002 (1); North East E00000003 (2).
"""
from pathlib import Path

import xlwt

AGES = [str(a) for a in range(90)] + ["90+"]
FILES = [
    ("SAPE10DT1-OA-syoa-sex-unformatted-London-mid2002-mid2012.xls", "London", "E09000001",
     ["E00000001", "E00000002"], 0, False),
    ("SAPE10DT4-OA-syoa-sex-unformatted-North-East-mid2002-mid2012.xls", "north_east", "E12000001",
     ["E00000003"], 2, True),
]


def value(i, sex, age, year):
    a = 90 if age == "90+" else int(age)
    return (i + 1) * sex + (a % 4) + (year - 2011) * 1000


def main():
    out = Path(__file__).parent / "xls_inputs"
    out.mkdir(exist_ok=True)
    for fname, prefix, lad, oas, offset, reverse in FILES:
        wb = xlwt.Workbook()
        years = list(range(2002, 2013))
        for year in (years[::-1] if reverse else years):
            ws = wb.add_sheet(f"{prefix}_{year}")
            header = ["OA11CD", "Sex", "LAD11CD", "All Ages"] + [
                float(a) if a != "90+" else a for a in AGES]
            for c, h in enumerate(header):
                ws.write(0, c, h)
            r = 1
            for k, oa in enumerate(oas):
                for sex in (1, 2):
                    vals = [value(offset + k, sex, a, year) for a in AGES]
                    for c, v in enumerate([oa, sex, lad, sum(vals)] + vals):
                        ws.write(r, c, v)
                    r += 1
        wb.save(str(out / fname))


if __name__ == "__main__":
    main()
