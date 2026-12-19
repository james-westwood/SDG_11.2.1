"""Download the DfT NPTDR October 2011 snapshot and unpack the parts the 2011 run needs.

The snapshot (Open Government Licence) is 1,272,022,135 bytes. It is saved to
data/nptdr_2011/raw/October-2011.zip and the `Single Zips` and `National Files` folders are unpacked to
data/nptdr_2011/extracted/, the layout described in data_sources.md. Nothing under data/ is committed.
Run from the repository root:  python scripts/fetch_nptdr_2011.py
"""
import argparse
import os
import sys
import urllib.request
import zipfile

URL = ("https://webarchive.nationalarchives.gov.uk/ukgwa/20200811183150if_/"
       "http://data.dft.gov.uk.s3.amazonaws.com/nptdr/October-2011.zip")
EXPECTED_BYTES = 1_272_022_135
RAW = os.path.join("data", "nptdr_2011", "raw", "October-2011.zip")
EXTRACTED = os.path.join("data", "nptdr_2011", "extracted")
WANTED = ("/Single Zips/", "/National Files/")


def download(url=URL, dest=RAW, expected=EXPECTED_BYTES):
    """Download to dest (via dest.part), unless a file of the expected size is already there."""
    if os.path.exists(dest) and os.path.getsize(dest) == expected:
        print(f"{dest} already present")
        return dest
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    part = dest + ".part"
    with urllib.request.urlopen(url) as resp, open(part, "wb") as out:
        while chunk := resp.read(1 << 20):
            out.write(chunk)
    size = os.path.getsize(part)
    if size != expected:
        raise ValueError(f"{url} gave {size} bytes, expected {expected}")
    os.replace(part, dest)
    return dest


def extract(zip_path=RAW, out_dir=EXTRACTED, wanted=WANTED):
    """Unpack the members whose path contains one of `wanted`; return the number unpacked."""
    n = 0
    with zipfile.ZipFile(zip_path) as z:
        for name in z.namelist():
            if name.endswith("/") or name.startswith("__MACOSX") or not any(w in name for w in wanted):
                continue
            z.extract(name, out_dir)
            n += 1
    if n == 0:
        raise ValueError(f"no Single Zips or National Files members found in {zip_path}")
    return n


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--url", default=URL)
    ap.add_argument("--raw", default=RAW)
    ap.add_argument("--out", default=EXTRACTED)
    args = ap.parse_args(argv)
    path = download(args.url, args.raw)
    print(f"unpacked {extract(path, args.out)} files to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
