# Trinium AR import: change only what QuickBooks rejects

A value is already valid only when it equals an **active** QuickBooks name (`HIDDEN=N`). Hidden names are not valid and are matched to the closest active name. The fixer does not rewrite an active name. Invoice samples in this repo are fake. `qb_lists.json` holds item, term, and class names plus the hidden flag, and nothing else.

## Lists

`extract_qb_lists.py` reads `!INVITEM`, `!TERMS`, and `!CLASS` from a list export. Every other section is dropped. A short uppercase charge label with no digits is stored as `description` so `DR` can be recognized as drayage. The same JSON is embedded in `web/Trinium-to-GSL-IIF-Fix.html`.

## Items

- An active name stays. `DR`, `FS`, `PRE`, `PD`, and `CHR` stay.
- A hidden name does not stay. `Fuel Surcharge`, `Chassis Rental`, `Per Diem Charges`, and `Accessorial Charges:Per Diem Charges` are hidden, so they are not left as-is.
- Otherwise use a case-insensitive active name, then an active item whose description equals the charge. `Drayage` -> `DR`, `Fuel Surcharge` -> `FS`, `PRE PULL` -> `PRE`, `PER DIEM` -> `PD`, `Chassis Rental` -> `CHR`.
- Ties prefer a visible item, then the closest spelling, then the shorter name, then A to Z. Other plausible active names are flagged.
- `--map` applies only when the exported name is not already active and the target is active.
- No active match is left unchanged. The warning names the line and the item. The field is not blanked. `FSC` is not a list name and is never chosen as a replacement.

## Class

Strip surrounding quotes. Keep `DR`, `GSL`, and `OAKLAND`. Clear every other value, including quoted charge codes and the hidden classes `GSE` and `f`. `--keep-class` adds names to keep. `DR` is both a class and a charge code, so a class of `DR` or `"DR"` is kept as `DR`.

## Terms

Active names stay, including `NET 30`, `NET30`, `NET 30 DAYS`, `NET 30  DAYS` (two spaces), `NET45`, `NET 45  DAYS`, `Net 15`, and `Due on receipt`. There is no active `Net 30` or `Net 45`. Hidden `30`, `30 DAYS`, and `NET21` are not valid.

- `Net 30` -> `NET 30`. Also possible, and flagged: `NET30`, `NET 30 DAYS`, `NET 30  DAYS`.
- `Net 45` -> `NET45`. Also possible, and flagged: `NET 45  DAYS`.
- `NET21` -> `Net 21`, because removing spaces leaves one active name. The `NET 21 DAYS` names are flagged.
- No unique active match stays unchanged and is flagged. Hidden `30` and `30 DAYS` are in that group.
- `--terms` writes the typed name. If it is not active, warn and still write it. The due date becomes the invoice date plus that term's days: `STDDUEDAYS` for an active name (`Due on receipt` is 0, `Consignment` is 90), otherwise the last number in the name. With no number, the due date stays.
- Without `--terms`, renaming a term does not move the due date. `--date` with `--terms-days` still recomputes it.

## Dates

Rewrite a 2-digit year on `DATE` or `DUEDATE` to `MM/DD/YYYY`. Leave a 4-digit year as exported.

## Report

Print `Changes made:` and one line per rewrite: field, exported value, QuickBooks value, count. The web page shows the same lines. No rewrites prints `none`.

## Unchanged

Header-name lookup, blank `CLASS` padding, UTF-8 and Windows-1252 bytes, and CRLF output stay as they are.
