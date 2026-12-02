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

Clear `CLASS` on every AR line, on both `TRNS` and `SPL`, including `DR`, `"DR"`, `GSL`, and `OAKLAND`. `--keep-class` is the only way to keep a class, and it keeps that exact name after quotes are removed. The changes report lists each cleared value.

## Terms

Active names stay when they match aside from case, including `Net 30`, `NET 30`, `NET30`, `NET 30 DAYS`, `NET 30  DAYS` (two spaces), `NET45`, `NET 45  DAYS`, `Net 15`, and `Due on receipt`. Outer spaces are trimmed. Spaces inside the name still have to match, so `Net 30` matches `NET 30` and is left as `Net 30`. `Net 45` does not match `NET45` or `NET 45  DAYS`, so it is written as `NET45`. Hidden `30` and `30 DAYS` stay unchanged and are flagged. `NET21` is written as `Net 21`. This assumes QuickBooks matches names without regard to case. That has not been checked by an import.
- `--terms` writes the typed name. If it is not active, warn and still write it. The due date becomes the invoice date plus that term's days: `STDDUEDAYS` for an active name (`Due on receipt` is 0, `Consignment` is 90), otherwise the last number in the name. With no number, the due date stays.
- Without `--terms`, renaming a term does not move the due date. `--date` with `--terms-days` still recomputes it.

## Dates

Rewrite a 2-digit year on `DATE` or `DUEDATE` to `MM/DD/YYYY`. Leave a 4-digit year as exported.

## Report

Print `Changes made:` and one line per rewrite: field, exported value, QuickBooks value, count. The web page shows the same lines. No rewrites prints `none`.

## Unchanged

Header-name lookup, blank `CLASS` padding, UTF-8 and Windows-1252 bytes, and CRLF output stay as they are.
