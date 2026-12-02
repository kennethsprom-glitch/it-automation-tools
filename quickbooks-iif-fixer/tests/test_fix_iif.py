import pathlib, sys
HERE = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
import fix_iif

SAMPLE = HERE / "samples" / "sample_export.iif"
SAMPLE_NET45 = HERE / "samples" / "sample_net45.iif"
EXPECTED_NET45 = HERE / "samples" / "expected_output_net45.iif"


def rows(out, tag):
    return [l.split("\t") for l in out if l.split("\t")[0] == tag]


def run(**kw):
    return fix_iif.fix_lines(SAMPLE.read_text().splitlines(), **kw)


def test_long_names_map_to_active_codes_and_active_codes_stay():
    assert fix_iif.QB["active_classes"] == {"DR", "GSL", "OAKLAND"}
    assert fix_iif.QB["hidden_classes"] == {"GSE", "f"}
    lines = [
        "!SPL\tINVITEM",
        "SPL\tDrayage",
        "SPL\tFuel Surcharge",
        "SPL\tPRE PULL",
        "SPL\tPER DIEM",
        "SPL\tChassis Rental",
        "SPL\tPer Diem Charges",
        "SPL\tAccessorial Charges:Per Diem Charges",
        "SPL\tDR",
        "SPL\tFS",
        "SPL\tNET45",
    ]
    out = fix_iif.fix_lines(lines)
    assert [row[1] for row in rows(out, "SPL")] == [
        "DR", "FS", "PRE", "PD", "CHR", "PD", "PD", "DR", "FS", "NET45",
    ]


def test_all_five_items_map_and_class_stays_blank():
    header = "!SPL\tSPLID\tTRNSTYPE\tDATE\tACCNT\tNAME\tAMOUNT\tDOCNUM\tMEMO\tCLEAR\tPRICE\tINVITEM\tTAXABLE\tCLASS\tEXTRA"
    names = ["Drayage", "Fuel Surcharge", "PRE PULL", "PER DIEM", "Chassis Rental"]
    lines = [header]
    for index, name in enumerate(names, start=1):
        lines.append(
            f'SPL\t{index}\tINVOICE\t01/05/2026\t41000\tACME IMPORTS\t-10\t\tREF\tN\t\t{name}\tN\t"FS"'
        )
    out = fix_iif.fix_lines(lines)
    spl = rows(out, "SPL")
    assert [row[11] for row in spl] == ["DR", "FS", "PRE", "PD", "CHR"]
    assert all(row[13] == "" for row in spl)
    assert all(line.endswith("\t") and not line.endswith("\t\t") for line in out if line.startswith("SPL\t"))


def test_items_mapped():
    items = [r[11] for r in rows(run(), "SPL")]
    assert items == ["DR", "FS", "PD"]


def test_class_cleared_and_unquoted():
    out = run(keep_class=["OPS"])
    assert rows(out, "TRNS")[0][17] == "OPS"
    assert all(r[13] == "" for r in rows(out, "SPL"))
    assert all(line.endswith("\t") and not line.endswith("\t\t") for line in out if line.startswith("SPL\t"))
    assert '"' not in "\n".join(run())


def test_due_date_four_digit_year():
    row = rows(run(), "TRNS")[0]
    assert row[11] == "02/04/2026"
    assert row[19] == "Net 30"


def test_redate_and_terms():
    out = run(date="03/02/2026", terms_days=30)
    t = rows(out, "TRNS")[0]
    assert t[3] == "03/02/2026" and t[11] == "04/01/2026"
    assert all(r[3] == "03/02/2026" for r in rows(out, "SPL"))


def test_matches_expected_files(tmp_path):
    o = tmp_path / "o.iif"
    fix_iif.main([str(SAMPLE), str(o)])
    assert o.read_bytes() == (HERE / "samples" / "expected_output.iif").read_bytes()
    fix_iif.main([str(SAMPLE), str(o), "--date", "03/02/2026", "--terms-days", "30"])
    assert o.read_bytes() == (HERE / "samples" / "expected_output_redated.iif").read_bytes()


def _indexed(lines, tag):
    headers = {}
    found = []
    for line in lines:
        cols = line.split("\t")
        name = cols[0]
        if name.startswith("!"):
            headers[name[1:]] = cols
            continue
        header = headers.get(name)
        if name == tag and header:
            found.append({column: cols[i] if i < len(cols) else "" for i, column in enumerate(header)})
    return found


def test_net45_terms_and_due_dates_and_crlf(tmp_path, capsys):
    target = tmp_path / "fixed.iif"
    fix_iif.main([str(SAMPLE_NET45), str(target)])
    data = target.read_bytes()
    assert data == EXPECTED_NET45.read_bytes()
    assert data.endswith(b"\r\n")
    assert b"\n" not in data.replace(b"\r\n", b"")
    assert "NET45" in capsys.readouterr().err

    original = _indexed(SAMPLE_NET45.read_text().splitlines(), "TRNS")
    fixed = _indexed(data.decode().splitlines(), "TRNS")
    assert [row["TERMS"] for row in fixed] == ["NET45", "NET45"]
    # Renaming Net 45 does not move a due date that is already four digits.
    assert [row["DUEDATE"] for row in fixed] == ["12/13/2026", "01/29/2027"]
    assert [row["DATE"] for row in fixed] == ["10/29/2026", "12/15/2026"]
    for before, after in zip(original, fixed):
        for column, value in before.items():
            if column in ("TERMS", "DUEDATE", "CLASS"):
                continue
            assert after[column] == value
        assert before["CLASS"] == '"OPS"' or before["CLASS"] == '"FS"'
        assert after["CLASS"] == ""

    spl = _indexed(data.decode().splitlines(), "SPL")
    assert [row["INVITEM"] for row in spl] == ["DR", "FS", "PRE", "PD", "CHR", "DR"]
    assert all(row["CLASS"] == "" for row in spl)
    assert all(line.endswith("\t") and not line.endswith("\t\t") for line in data.decode().splitlines() if line.startswith("SPL\t"))


def test_terms_columns_are_found_by_header_name():
    # DATE, DUEDATE, and TERMS are not in the positions used by the sample export.
    lines = [
        "!TRNS\tTERMS\tMEMO\tDUEDATE\tCLASS\tDATE",
        'TRNS\tNet 45\tSAMPLE-NOTE\t12/13/2026\t"OPS"\t10/29/2026',
    ]
    out = fix_iif.fix_lines(lines)
    assert out[0] == lines[0]
    assert out[1].split("\t") == ["TRNS", "NET45", "SAMPLE-NOTE", "12/13/2026", "", "10/29/2026"]


def test_due_date_year_rollover_uses_header_names():
    lines = [
        "!TRNS\tNAME\tDATE\tTERMS\tDUEDATE",
        "TRNS\tEXAMPLE FREIGHT CO\t12/15/2026\tNet 45\t01/29/2027",
    ]
    out = fix_iif.fix_lines(lines)
    assert out[1].split("\t") == ["TRNS", "EXAMPLE FREIGHT CO", "12/15/2026", "NET45", "01/29/2027"]


def test_terms_flag_uses_the_day_count_in_the_name(tmp_path):
    target = tmp_path / "fixed.iif"
    fix_iif.main([str(SAMPLE_NET45), str(target), "--terms", "Net 15"])
    fixed = _indexed(target.read_text().splitlines(), "TRNS")
    assert [row["TERMS"] for row in fixed] == ["Net 15", "Net 15"]
    assert [row["DUEDATE"] for row in fixed] == ["11/13/2026", "12/30/2026"]
    assert [row["DATE"] for row in fixed] == ["10/29/2026", "12/15/2026"]


def test_closed_period_terms_days_still_sets_the_due_date():
    out = run(date="03/02/2026", terms_days=15, terms="Net 30")
    row = rows(out, "TRNS")[0]
    assert row[3] == "03/02/2026"
    assert row[11] == "03/17/2026"
    assert row[19] == "Net 30"
    assert all(line.split("\t")[3] == "03/02/2026" for line in out if line.startswith("SPL\t"))


def test_missing_terms_column_leaves_the_line_and_warns(capsys):
    lines = [
        "!TRNS\tDATE\tDUEDATE\tNAME",
        "TRNS\t10/29/2026\t12/13/2026\tACME HARBOR SAMPLE",
        "TRNS\t12/15/2026\t01/29/2027\tEXAMPLE FREIGHT CO",
    ]
    out = fix_iif.fix_lines(lines)
    assert out == lines
    err = capsys.readouterr().err
    assert err.count("warning:") == 1
    assert "TERMS" in err


def test_missing_date_or_duedate_skips_the_terms_fix(capsys):
    missing_date = [
        "!TRNS\tDUEDATE\tTERMS\tNAME",
        "TRNS\t12/13/2026\tNet 45\tACME HARBOR SAMPLE",
    ]
    assert fix_iif.fix_lines(missing_date) == missing_date
    missing_due = [
        "!TRNS\tDATE\tTERMS\tNAME",
        "TRNS\t10/29/2026\tNet 45\tEXAMPLE FREIGHT CO",
    ]
    assert fix_iif.fix_lines(missing_due) == missing_due
    err = capsys.readouterr().err
    assert "DATE" in err and "DUEDATE" in err
    assert err.count("warning:") == 2


def test_due_on_receipt_is_active_and_uses_zero_days(capsys):
    lines = [
        "!TRNS\tDATE\tDUEDATE\tTERMS",
        "TRNS\t10/29/2026\t12/13/2026\tNet 45",
    ]
    out = fix_iif.fix_lines(lines, terms="Due on receipt")
    assert out[1].split("\t") == ["TRNS", "10/29/2026", "10/29/2026", "Due on receipt"]
    assert "warning:" not in capsys.readouterr().err


def test_trns_without_a_header_is_unchanged(capsys):
    lines = ["TRNS\t10/29/2026\tNet 45\t12/13/2026"]
    assert fix_iif.fix_lines(lines) == lines
    assert "warning:" in capsys.readouterr().err


def test_net_30_keeps_trinium_casing_and_net_45_maps(capsys):
    kept = [
        "!TRNS\tDATE\tDUEDATE\tTERMS",
        "TRNS\t10/29/2026\t11/28/2026\tNet 30",
        "TRNS\t10/29/2026\t11/28/2026\tnet 30",
        "TRNS\t10/29/2026\t11/28/2026\t  Net 30  ",
    ]
    out = fix_iif.fix_lines(kept)
    assert [line.split("\t")[3] for line in out[1:]] == ["Net 30", "net 30", "Net 30"]
    assert "warning:" not in capsys.readouterr().err
    mapped = [
        "!TRNS\tDATE\tDUEDATE\tTERMS",
        "TRNS\t10/29/2026\t12/13/2026\tNet 45",
    ]
    warnings = []
    changed = fix_iif.fix_lines(mapped, warnings=warnings)
    assert changed[1].split("\t")[3] == "NET45"
    assert "using 'NET45'" in "\n".join(warnings)
    spaced = [
        "!TRNS\tDATE\tDUEDATE\tTERMS",
        "TRNS\t10/29/2026\t11/28/2026\tNET  30",
    ]
    spaced_out = fix_iif.fix_lines(spaced)
    assert spaced_out[1].split("\t")[3] != "NET  30"
    items = ["!SPL\tINVITEM", "SPL\tfs", "SPL\tFuel Surcharge", "SPL\t  DR  "]
    item_out = fix_iif.fix_lines(items)
    assert [row[1] for row in rows(item_out, "SPL")] == ["fs", "FS", "DR"]
    err = capsys.readouterr().err
    assert "using 'NET45'" in err


def test_keep_class_is_the_only_way_to_retain_dr():
    lines = [
        "!TRNS\tCLASS",
        'TRNS\t"DR"',
        "!SPL\tINVITEM\tCLASS",
        "SPL\tDR\tDR",
        "SPL\tFS\tGSL",
    ]
    cleared = fix_iif.fix_lines(lines)
    assert cleared[1].split("\t") == ["TRNS", ""]
    assert [row[2] for row in rows(cleared, "SPL")] == ["", ""]
    kept = fix_iif.fix_lines(lines, keep_class=["DR"])
    assert kept[1].split("\t") == ["TRNS", "DR"]
    assert [row[2] for row in rows(kept, "SPL")] == ["DR", ""]


def test_default_run_does_not_warn_about_net_30(capsys):
    run()
    err = capsys.readouterr().err
    assert "using 'NET 30'" not in err
    assert "warning:" not in err


def test_sample_ar_clears_every_class_and_keeps_net_30(tmp_path, capsys):
    sample = HERE / "samples" / "sample_ar.iif"
    expected = HERE / "samples" / "expected_output_ar.iif"
    target = tmp_path / "fixed.iif"
    fix_iif.main([str(sample), str(target)])
    data = target.read_bytes()
    assert data == expected.read_bytes()
    err = capsys.readouterr().err
    assert "using 'NET 30'" not in err
    assert "warning:" not in err
    fixed = _indexed(data.decode().splitlines(), "TRNS")
    spl = _indexed(data.decode().splitlines(), "SPL")
    assert fixed[0]["TERMS"] == "Net 30"
    assert fixed[0]["DUEDATE"] == "04/09/2026"
    assert fixed[0]["DATE"] == "03/10/2026"
    assert fixed[0]["CLASS"] == ""
    assert [row["INVITEM"] for row in spl] == ["DR", "FS", "PRE", "PD", "CHR"]
    assert [row["CLASS"] for row in spl] == ["", "", "", "", ""]
    active_items = fix_iif.QB["active_item_names"]
    active_terms = fix_iif.QB["active_term_names"]
    for row in spl:
        assert row["INVITEM"] in active_items
        assert row["CLASS"] == ""
    assert fixed[0]["TERMS"] == "Net 30"
    assert "Net 30".casefold() == "NET 30".casefold()
    assert any(name.casefold() == fixed[0]["TERMS"].casefold() for name in active_terms)
    again = fix_iif.fix_lines(data.decode().splitlines(), warnings=[], changes=[])
    assert again == data.decode().splitlines()


def test_hidden_terms_and_unknown_items(capsys):
    lines = [
        "!TRNS\tDATE\tDUEDATE\tTERMS\tCLASS",
        "TRNS\t10/29/2026\t11/28/2026\tNET21\tGSE",
        "TRNS\t12/15/2026\t01/14/2027\t30\tf",
        "!SPL\tINVITEM\tCLASS",
        "SPL\tFSC\t\"FS\"",
        "SPL\tStorage\tGSL",
    ]
    warnings = []
    changes = []
    out = fix_iif.fix_lines(lines, warnings=warnings, changes=changes)
    assert out[1].split("\t") == ["TRNS", "10/29/2026", "11/28/2026", "Net 21", ""]
    assert out[2].split("\t") == ["TRNS", "12/15/2026", "01/14/2027", "30", ""]
    assert out[4].split("\t") == ["SPL", "FSC", ""]
    assert out[5].split("\t") == ["SPL", "Storage", ""]
    text = "\n".join(warnings)
    assert "hidden QuickBooks term" in text and "'30'" in text
    assert "INVITEM 'FSC'" in text and "left unchanged" in text
    assert "INVITEM 'Storage'" in text
    assert "CLASS 'GSE'" in text and "CLASS 'f'" in text
    assert "using 'Net 21'" in text
    assert not any(line.startswith("INVITEM:") and "FSC" in line for line in changes)


def test_terms_override_validates_and_uses_list_days(capsys):
    lines = [
        "!TRNS\tDATE\tDUEDATE\tTERMS",
        "TRNS\t10/29/2026\t01/01/2026\tNet 45",
    ]
    consignment = fix_iif.fix_lines(lines, terms="Consignment")
    assert consignment[1].split("\t")[2] == "01/27/2027"
    discount = fix_iif.fix_lines(lines, terms="1% 10 Net 30")
    assert discount[1].split("\t") == ["TRNS", "10/29/2026", "11/28/2026", "1% 10 Net 30"]
    spaced = fix_iif.fix_lines(lines, terms="NET 30  DAYS")
    assert spaced[1].split("\t")[3] == "NET 30  DAYS"
    assert spaced[1].split("\t")[2] == "11/28/2026"
    literal = fix_iif.fix_lines(lines, terms="Net 30")
    assert literal[1].split("\t") == ["TRNS", "10/29/2026", "11/28/2026", "Net 30"]
    err = capsys.readouterr().err
    assert "not an active QuickBooks term" not in err
    mystery = [
        "!TRNS\tDATE\tDUEDATE\tTERMS",
        "TRNS\t10/29/2026\t12/13/2026\tNet 45",
    ]
    left = fix_iif.fix_lines(mystery, terms="Prepaid")
    assert left[1].split("\t") == ["TRNS", "10/29/2026", "12/13/2026", "Prepaid"]


def test_exact_active_term_is_not_rewritten(capsys):
    lines = [
        "!TRNS\tDATE\tDUEDATE\tTERMS\tCLASS",
        "TRNS\t03/10/2026\t04/09/2026\tNET 30\tDR",
        "!SPL\tINVITEM\tCLASS",
        "SPL\tFS\tOAKLAND",
    ]
    warnings = []
    changes = []
    out = fix_iif.fix_lines(lines, warnings=warnings, changes=changes)
    assert out[1].split("\t")[3] == "NET 30"
    assert out[3].split("\t") == ["SPL", "FS", ""]
    assert changes == ["CLASS: 'DR' -> '' (1)", "CLASS: 'OAKLAND' -> '' (1)"]
    assert warnings == []
    assert "warning:" not in capsys.readouterr().err


def test_map_cannot_target_a_hidden_or_missing_item(capsys):
    lines = ["!SPL\tINVITEM", "SPL\tDrayage", "SPL\tStorage", "SPL\tDR"]
    out = fix_iif.fix_lines(lines, item_map={"Drayage": "FS", "Storage": "FSC", "DR": "CHR"})
    assert [row[1] for row in rows(out, "SPL")] == ["FS", "Storage", "DR"]
    err = capsys.readouterr().err
    assert "FSC" in err and "not an active" in err
    assert "already matches an active" in err


def test_terms_override_uses_the_new_invoice_date():
    out = run(date="03/02/2026", terms="Net 15")
    row = rows(out, "TRNS")[0]
    assert row[3] == "03/02/2026"
    assert row[11] == "03/17/2026"
    assert row[19] == "Net 15"
    assert all(line.split("\t")[3] == "03/02/2026" for line in out if line.startswith("SPL\t"))


def test_two_digit_invoice_date_is_expanded_without_moving_the_day():
    lines = [
        "!TRNS\tDATE\tDUEDATE\tTERMS",
        "TRNS\t03/10/26\t04/09/26\tNet 30",
    ]
    out = fix_iif.fix_lines(lines)
    assert out[1].split("\t") == ["TRNS", "03/10/2026", "04/09/2026", "Net 30"]
