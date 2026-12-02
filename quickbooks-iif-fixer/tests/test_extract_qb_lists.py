import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
import extract_qb_lists

LISTS = HERE / "qb_lists.json"
SENTINEL_CUSTOMER = "SENTINEL-CUSTOMER-ZZZ"
SENTINEL_VENDOR = "SENTINEL-VENDOR-ZZZ"


def test_committed_lists_are_names_with_hidden_flags():
    data = json.loads(LISTS.read_text(encoding="utf-8"))
    assert set(data) == {"classes", "invitems", "terms"}
    assert len(data["invitems"]) == 344
    assert len(data["terms"]) == 27
    items = {row["name"]: row for row in data["invitems"]}
    terms = {row["name"]: row for row in data["terms"]}
    classes = {row["name"]: row for row in data["classes"]}
    assert items["DR"] == {"description": "DRAYAGE", "hidden": False, "name": "DR"}
    assert items["FS"]["hidden"] is False
    assert items["Fuel Surcharge"]["hidden"] is True
    assert items["Chassis Rental"]["hidden"] is True
    assert items["Per Diem Charges"]["hidden"] is True
    assert items["Accessorial Charges:Per Diem Charges"]["hidden"] is True
    assert "FSC" not in items
    assert terms["NET 30"]["hidden"] is False and terms["NET 30"]["days"] == 30
    assert terms["NET30"]["hidden"] is False
    assert terms["NET 30 DAYS"]["hidden"] is False
    assert terms["NET 30  DAYS"]["days"] == 30 and terms["NET 30  DAYS"]["hidden"] is False
    assert terms["NET45"]["days"] == 45 and terms["NET45"]["hidden"] is False
    assert terms["NET 45  DAYS"]["hidden"] is False
    assert terms["30"]["hidden"] is True
    assert terms["30 DAYS"]["hidden"] is True
    assert terms["NET21"]["hidden"] is True
    assert "Net 30" not in terms and "Net 45" not in terms
    assert classes["DR"]["hidden"] is False
    assert classes["GSL"]["hidden"] is False
    assert classes["OAKLAND"]["hidden"] is False
    assert classes["GSE"]["hidden"] is True
    assert classes["f"]["hidden"] is True
    blob = LISTS.read_text(encoding="utf-8")
    assert "Wehaco" not in blob and "@" not in blob
    assert "<" not in blob


def test_extractor_drops_customers_and_keeps_hidden_flags(tmp_path):
    export = tmp_path / "lists.iif"
    export.write_bytes(
        "\r\n".join([
            "!CUST\tNAME\tEMAIL",
            f"CUST\t{SENTINEL_CUSTOMER}\tsentinel@example.test",
            "!VEND\tNAME",
            f"VEND\t{SENTINEL_VENDOR}",
            "!INVITEM\tNAME\tINVITEMTYPE\tDESC\tHIDDEN",
            "INVITEM\tDR\tSERV\tDRAYAGE\tN",
            "INVITEM\tFuel Surcharge\tSERV\t\tY",
            "INVITEM\tNote Item\tSERV\tto apply a balance from Sentinel Partner\tN",
            'INVITEM\tQuoted\tSERV\t"TRIAXLE FEE, LONG HAUL"\tN',
            "!TERMS\tNAME\tSTDDUEDAYS\tHIDDEN",
            "TERMS\tNET 30  DAYS\t30\tN",
            "TERMS\t30\t30\tY",
            "!CLASS\tNAME\tHIDDEN",
            "CLASS\tGSL\tN",
            "CLASS\tf\tY",
            "",
        ]).encode("cp1252")
    )
    data = extract_qb_lists.extract_text(export.read_bytes().decode("cp1252"))
    blob = json.dumps(data)
    assert SENTINEL_CUSTOMER not in blob
    assert SENTINEL_VENDOR not in blob
    assert "sentinel@example.test" not in blob
    assert "Sentinel Partner" not in blob
    items = {row["name"]: row for row in data["invitems"]}
    assert items["DR"]["description"] == "DRAYAGE" and items["DR"]["hidden"] is False
    assert items["Fuel Surcharge"]["hidden"] is True
    assert "description" not in items["Fuel Surcharge"]
    assert "description" not in items["Note Item"]
    assert items["Quoted"]["description"] == "TRIAXLE FEE, LONG HAUL"
    terms = {row["name"]: row for row in data["terms"]}
    assert terms["NET 30  DAYS"]["days"] == 30 and terms["NET 30  DAYS"]["hidden"] is False
    assert terms["30"]["hidden"] is True
    classes = {row["name"]: row for row in data["classes"]}
    assert classes["GSL"]["hidden"] is False and classes["f"]["hidden"] is True

    out = tmp_path / "out.json"
    html = tmp_path / "page.html"
    html.write_text(
        "<script>\n/* QB_LISTS_START */\n  var QB_LISTS = null;\n  /* QB_LISTS_END */\n</script>\n",
        encoding="utf-8",
    )
    subprocess.run(
        [sys.executable, str(HERE / "extract_qb_lists.py"), str(export), "-o", str(out), "--html", str(html)],
        check=True,
    )
    written = json.loads(out.read_text(encoding="utf-8"))
    assert written == data
    page = html.read_text(encoding="utf-8")
    assert SENTINEL_CUSTOMER not in page
    assert "var QB_LISTS = " in page
    assert page.count("/* QB_LISTS_START */") == 1
