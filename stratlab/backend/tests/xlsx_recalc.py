"""feat207xls: a test helper that has LibreOffice (headless) open a workbook, work every formula out again and save it, so a test can read
the answers another spreadsheet program gives (openpyxl data_only). LibreOffice keeps a file's stored results unless told to recalculate:
a profile of its own for each run sets "recalculate on load" for Excel files (OOXMLRecalcMode 0). `available()` says whether soffice is
installed; where it is not (the CI runner), the tests check the formulas with app.xlsx_book's own evaluator instead."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

PROFILE = """<?xml version="1.0" encoding="UTF-8"?>
<oor:items xmlns:oor="http://openoffice.org/2001/registry" xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
<item oor:path="/org.openoffice.Office.Calc/Formula/Load"><prop oor:name="OOXMLRecalcMode" oor:op="fuse"><value>0</value></prop></item>
<item oor:path="/org.openoffice.Office.Calc/Formula/Load"><prop oor:name="ODFRecalcMode" oor:op="fuse"><value>0</value></prop></item>
</oor:items>
"""


def soffice() -> str | None:
    return shutil.which("soffice") or shutil.which("libreoffice")


def available() -> bool:
    return soffice() is not None


def recalculated(data: bytes, timeout: float = 180.0) -> bytes:
    """The workbook as LibreOffice saves it after working every formula out (its cached values are LibreOffice's)."""
    exe = soffice()
    if exe is None:
        raise RuntimeError("LibreOffice is not installed")
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        prof = root / "profile" / "user"
        prof.mkdir(parents=True)
        (prof / "registrymodifications.xcu").write_text(PROFILE)
        src = root / "in" / "book.xlsx"
        src.parent.mkdir()
        src.write_bytes(data)
        out = root / "out"
        out.mkdir()
        subprocess.run([exe, f"-env:UserInstallation=file://{root / 'profile'}", "--headless", "--norestore", "--convert-to",
                        "xlsx:Calc MS Excel 2007 XML", "--outdir", str(out), str(src)], check=True, timeout=timeout,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return (out / "book.xlsx").read_bytes()
