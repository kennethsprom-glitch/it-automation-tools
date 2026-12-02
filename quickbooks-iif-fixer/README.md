# Trinium to GSL IIF Fix

Cleans up invoice exports from Trinium so QuickBooks Desktop will import them (File > Utilities > Import > IIF Files).

## Windows app

The app is named **Trinium to GSL IIF Fix**. The file to download is `Trinium-to-GSL-IIF-Fix.exe`.

1. Open the [Releases](https://github.com/kennethsprom-glitch/it-automation-tools/releases) page for this repository.
2. On the release named **Trinium to GSL IIF Fix**, download `Trinium-to-GSL-IIF-Fix.exe`.
3. Double-click the file. If Windows says it protected your PC, choose **More info**, then **Run anyway**. The file is not code-signed.
4. Click **Choose file** and pick the `.iif` export.
5. The box labeled **Fixed file to save** fills in next to the original, with `_fixed` added to the name. The original file is not changed.
6. Leave the other boxes as they are unless QuickBooks rejected the file:
   - **Terms name**: leave blank. A term that matches an active name aside from case, such as `Net 30`, is kept. `Net 45` is written as `NET45`. Type a name only when every invoice should use that term.
   - **New invoice date**: only if QuickBooks says the accounting period is closed. Use `MM/DD/YYYY`.
   - **Terms days**: usually `30`. This is used only together with a new invoice date, to set the due date.
   - **Item list file**: leave empty to match names against the active QuickBooks items. A JSON file adds overrides such as `{"Drayage": "DR"}`. A target that is not an active item is ignored.
   - **Classes to keep**: leave empty. Every class is cleared, including `DR`. Type a name only to keep that exact class.
7. Click **Fix file**. The notes list each rewrite: field, exported value, QuickBooks value, and how many lines. A value that is already an active list name is left alone.
8. In QuickBooks, import the `_fixed` file. Try that import on a backup company file first.

GitHub Actions builds this exe on `windows-latest` after the tests pass. Pushing a tag such as `v1.1.0` publishes `Trinium-to-GSL-IIF-Fix.exe` on a public release named **Trinium to GSL IIF Fix**. The same workflow can be started by hand from the Actions tab; that builds the exe and does not publish a release.

To open the same window from source on a machine that has Python and Tkinter:

```bash
python3 fix_iif_gui.py
```

## Web page

`web/Trinium-to-GSL-IIF-Fix.html` is the same cleanup in one file. Open it in a browser, including from the download folder. It works offline. Files are processed only in your browser and are not uploaded. The download is named like the original with `_IMPORT-READY` added. The original file is not changed.

The terms box starts empty. A term that matches an active QuickBooks name aside from case, such as `Net 30`, is kept with Trinium's spelling. `Net 45` is written as `NET45`. Typing a name is the same as `--terms`. The optional new invoice date and terms days are the closed-period options (`--date` and `--terms-days`). Invoice dates earlier than that new date are marked in the preview. The page shows the same changes list and warnings as the command line. The saved file matches `fix_iif.py` byte for byte.

The release tagged `web-v1.0.0` is titled **Trinium to GSL IIF Fix (Web) 1.0.0** and attaches that HTML file. It does not replace the Windows `.exe` release.

```bash
cd web
npm ci
npx playwright install --with-deps chromium
npm test
```

Those tests run the page's script and `fix_iif.py` on the same fake samples and require byte-identical output, including a custom terms value and the closed-period options. They also open the HTML file from disk in headless Chromium, load a sample, and compare the download with Python.

## Errors it fixes

| QuickBooks error | Cause | Fix |
|---|---|---|
| **11710 – Terms does not exist** | The export uses a term that does not match an active QuickBooks term, such as `Net 45`. | `Net 30` is kept because it matches `NET 30` aside from case. `Net 45` is written as `NET45`. `--terms` can force another name. The due date moves only for `--terms`, or for `--date` together with `--terms-days`. |
| **11585 – Item does not exist** | The TMS writes long charge names. Some of those names exist in QuickBooks and are hidden. | Active names stay. Hidden and unknown names map to the closest active item: Drayage to `DR`, Fuel Surcharge to `FS`, PRE PULL to `PRE`, PER DIEM to `PD`, Chassis Rental to `CHR`. A name with no active match is left unchanged and listed in a warning. `--map` adds overrides whose targets are active items. |
| **3140 – Invalid Class reference** | The TMS puts charge codes in `CLASS`, wrapped in quotes (`"DR"`, `"FS"`). | Every class is cleared on AR lines, including `DR`. `--keep-class` keeps a named class. |
| **Closed-period date** | Invoice dates fall in a period that's already closed in QuickBooks. | `--date MM/DD/YYYY` rewrites invoice and line dates. Together with `--terms-days N`, it recomputes the due date. |
| Two-digit years | `DATE` or `DUEDATE` is `MM/DD/YY`. | Converted to `MM/DD/YYYY`. A four-digit year is not rewritten. |

## Active names

A value is kept only when it equals an active QuickBooks name (`HIDDEN=N` on the list export). Hidden names are matched as if they were unknown. `qb_lists.json` is that list: item, term, and class names, the hidden flag, and a short uppercase charge label where the item has one. `extract_qb_lists.py` rebuilds it from a new list export and refreshes the copy inside the web page. Customers and vendors are not written.

`Fuel Surcharge` and `Chassis Rental` are hidden, so they are written as `FS` and `CHR`. Every `CLASS` on an AR line is cleared. The full set of rewrites Trinium could make upstream is in [docs/trinium-source-fixes.md](../docs/trinium-source-fixes.md).

| Trinium charge name | Active QuickBooks item |
|---|---|
| Drayage | DR |
| Fuel Surcharge | FS |
| PRE PULL | PRE |
| PER DIEM | PD |
| Chassis Rental | CHR |

## Usage

```bash
python3 fix_iif.py samples/sample_ar.iif fixed.iif
python3 fix_iif.py samples/sample_net45.iif fixed.iif
python3 fix_iif.py export.iif fixed.iif --map item_map.example.json --keep-class OPS
python3 fix_iif.py export.iif fixed.iif --terms "NET 30"
python3 fix_iif.py export.iif fixed.iif --date 03/02/2026 --terms-days 30
python3 extract_qb_lists.py "Lists.iif"
```

With no `--terms`, a term that matches an active name aside from case stays, so `Net 30` stays `Net 30`. `Net 45` becomes `NET45`. This assumes QuickBooks matches names without regard to case, which has not been checked by an import. The due date is not recalculated for a term that is left as exported. `--terms` writes the name you give. When that name matches an active term aside from case, the due date uses that term's day count (`Due on receipt` is 0, `Consignment` is 90). When `--date` and `--terms-days` are both set, the due date follows `--terms-days`.

The command prints `Changes made:` and one line per rewrite. A name that cannot be matched is left as exported and printed as a warning with the line number.

`samples/` holds made-up exports (fictional customers "Acme Imports", "Acme Harbor Sample", "Example Freight Co", and "Café Sample Co") and the expected outputs. `sample_ar.iif` follows the column layout of a Trinium AR export: long item names, quoted class codes, `Net 30`, a four-digit invoice date, and a two-digit due date. `sample_net45.iif` uses `Net 45`. `sample_reordered.iif` puts the same kind of columns in a different order. `sample_encoding.iif` and `sample_cp1252.iif` are that fictional invoice saved as UTF-8 and Windows-1252. Always test an import on a backup company file first.

## Changelog

### 1.2.0

A name is already valid when it matches an active QuickBooks list entry, ignoring case but not spaces inside the name. `Net 30` stays `Net 30`. `Net 45` maps to `NET45`. Hidden items such as `Fuel Surcharge` map to the active code (`FS`). Every class on an AR line is cleared, including `DR`. `--keep-class` is the only way to keep one. Only a two-digit year is rewritten, unless a new invoice date or `--terms` asks for a new due date. The command and the web page list every rewrite. The list names are in `qb_lists.json`. The case-insensitive assumption has not been checked by a QuickBooks import.

### 1.1.0

GSL QuickBooks has no `Net 45` term, so those imports failed with error 11710. Every TRNS line now gets `TERMS` set to `Net 30` (or the name passed with `--terms`). `DUEDATE` is recalculated as `DATE` plus the number of days in that term and written as `MM/DD/YYYY`. `DATE`, `DUEDATE`, and `TERMS` are found by name on the `!TRNS` header. If one of those columns is missing, that terms fix is skipped and a warning is logged. Item mapping, class cleanup, closed-period dating, tabs, and CRLF line endings are unchanged.

## Tests

```bash
pip install pytest
pytest -q
```
