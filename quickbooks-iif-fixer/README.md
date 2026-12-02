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
   - **New invoice date**: only if QuickBooks says the accounting period is closed. Use `MM/DD/YYYY`.
   - **Terms days**: usually `30`. This is used only together with a new invoice date, to set the due date.
   - **Item list file**: leave empty to use the built-in item names. Choose a JSON file only when accounting supplies a different list.
   - **Classes to keep**: leave empty, or type class names that already exist in QuickBooks, separated by commas (for example `OPS`). Every other class is cleared.
7. Click **Fix file**. The notes at the bottom list item names that were mapped, classes that were cleared, dates that changed, and terms that were rewritten. Each invoice's terms are set to **Net 30**, and the due date is the invoice date plus 30 days.
8. In QuickBooks, import the `_fixed` file. Try that import on a backup company file first.

GitHub Actions builds this exe on `windows-latest` after the tests pass. Pushing a tag such as `v1.1.0` publishes `Trinium-to-GSL-IIF-Fix.exe` on a public release named **Trinium to GSL IIF Fix**. The same workflow can be started by hand from the Actions tab; that builds the exe and does not publish a release.

To open the same window from source on a machine that has Python and Tkinter:

```bash
python3 fix_iif_gui.py
```

## Web page

`web/Trinium-to-GSL-IIF-Fix.html` is the same cleanup in one file. Open it in a browser, including from the download folder. It works offline. Files are processed only in your browser and are not uploaded. The original file is not changed.

Download opens a save dialog when the browser provides one (Chrome and Edge, on a top-level https page or a local `file://` open). The suggested name is the original file name with `_IMPORT-READY` added before the extension, so `invoices.iif` is offered as `invoices_IMPORT-READY.iif`, and the dialog lists an `.iif` file type. You choose the folder and the file name. Cancelling the dialog does not download a file and does not show an error. A second click while that dialog is open does not start another save. Firefox and Safari do not have the dialog, so they use the ordinary download with that same default name and the same bytes. That ordinary download is also used when the browser blocks the dialog or the write, including a cross-origin iframe, a not-allowed error, or a file name the dialog rejects. Any other save failure, such as a full disk, shows an error and does not download a second file.

Terms default to Net 30 and can be changed. The optional new invoice date and terms days are the closed-period options (`--date` and `--terms-days`). Invoice dates earlier than that new date are marked in the preview. The saved file still follows the Python rules, including rewriting every invoice and line date when a new date is set.

The release tagged `web-v1.0.0` is titled **Trinium to GSL IIF Fix (Web) 1.0.0** and attaches that HTML file. It does not replace the Windows `.exe` release.

```bash
cd web
npm ci
npx playwright install --with-deps chromium
npm test
```

Those tests run the page's script and `fix_iif.py` on the same fake samples and require byte-identical output, including a custom terms value and the closed-period options. They also open the HTML file from disk in headless Chromium, load a sample, and compare the saved bytes with Python. That covers the save dialog (suggested name and written bytes), cancelling it, and the ordinary download used when the dialog is unavailable.

## Errors it fixes

| QuickBooks error | Cause | Fix |
|---|---|---|
| **11710 – Terms does not exist** | The export uses a term QuickBooks does not have, such as `Net 45`. | Writes `Net 30` in `TERMS` on every TRNS line (or the name given with `--terms`) and sets `DUEDATE` to `DATE` plus the number of days in that name, as `MM/DD/YYYY`. The columns are found by name on the `!TRNS` header. |
| **11585 – Item does not exist** | The TMS writes long charge names (`Fuel Surcharge`, `PER DIEM`) in `INVITEM`, which don't match QuickBooks item names. | Maps each name to a QuickBooks item code. The built-in codes are below. A JSON file passed with `--map` replaces that list. |
| **3140 – Invalid Class reference** | The TMS puts charge codes in the `CLASS` column, wrapped in quotes (`"FS"`), which aren't classes in QuickBooks. | Strips quotes and blanks any class not passed with `--keep-class`. |
| **Closed-period date** | Invoice dates fall in a period that's already closed in QuickBooks. | `--date MM/DD/YYYY` rewrites invoice and line dates; `--terms-days N` recomputes the due date. |
| Ambiguous due dates | Due dates exported as `MM/DD/YY`. | Converted to `MM/DD/YYYY`. |

## Built-in item codes

These five codes are the QuickBooks items the built-in list writes. Fuel Surcharge is `FSC`. Trinium's class value `FS` is not that item; it is cleared with the other classes. A class on the same line is still cleared, so the fixed file has no class value unless you pass `--keep-class` for a class that already exists in QuickBooks.

| Trinium charge name | QuickBooks item |
|---|---|
| Drayage | DR |
| Fuel Surcharge | FSC |
| PRE PULL | PRE |
| PER DIEM | PD |
| Chassis Rental | CHR |

## Usage

```bash
python3 fix_iif.py samples/sample_export.iif fixed.iif
python3 fix_iif.py samples/sample_net45.iif fixed.iif
python3 fix_iif.py export.iif fixed.iif --map item_map.example.json --keep-class OPS
python3 fix_iif.py export.iif fixed.iif --terms "Net 30"
python3 fix_iif.py export.iif fixed.iif --date 03/02/2026 --terms-days 30
```

`--terms` defaults to `Net 30`. The number of days is taken from that name, so `Net 30` means the due date is the invoice date plus 30 days. When `--date` and `--terms-days` are both set, the due date follows `--terms-days`, which is the existing closed-period behavior. The terms name is still written.

`samples/` holds made-up exports (fictional customers "Acme Imports", "Acme Harbor Sample", "Example Freight Co", and "Café Sample Co") and the expected outputs. `sample_net45.iif` is an export whose terms are `Net 45`. `sample_reordered.iif` puts the same kind of columns in a different order. `sample_encoding.iif` and `sample_cp1252.iif` are that fictional invoice saved as UTF-8 and Windows-1252. Always test an import on a backup company file first.

## Changelog

### 1.1.0

GSL QuickBooks has no `Net 45` term, so those imports failed with error 11710. Every TRNS line now gets `TERMS` set to `Net 30` (or the name passed with `--terms`). `DUEDATE` is recalculated as `DATE` plus the number of days in that term and written as `MM/DD/YYYY`. `DATE`, `DUEDATE`, and `TERMS` are found by name on the `!TRNS` header. If one of those columns is missing, that terms fix is skipped and a warning is logged. Item mapping, class cleanup, closed-period dating, tabs, and CRLF line endings are unchanged.

## Tests

```bash
pip install pytest
pytest -q
```
