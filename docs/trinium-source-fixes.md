# Fixes Trinium can make at the source

QuickBooks imports an invoice only when each item, term, and class is an **active** name in the company list (`HIDDEN=N`). The fixer rewrites a value only when Trinium's text is not already one of those names. The examples below are fake. The QuickBooks names are the real list names.

When Trinium exports the names in the right-hand column, this tool has nothing left to change.

## Items

These long charge names are not active items. `Fuel Surcharge`, `Chassis Rental`, `Per Diem Charges`, and `Accessorial Charges:Per Diem Charges` exist on the list and are hidden, so they are not accepted on an invoice.

| Trinium sends | QuickBooks active item |
|---|---|
| Drayage | DR |
| Fuel Surcharge | FS |
| PRE PULL | PRE |
| PER DIEM | PD |
| Chassis Rental | CHR |
| Per Diem Charges | PD |
| Accessorial Charges:Per Diem Charges | PD |

`DR`, `FS`, `PRE`, `PD`, and `CHR` are already active, so they can be exported as themselves. `FSC` is not a list name. Do not send it.

```
SPL	2	INVOICE	03/10/2026	41000	ACME HARBOR SAMPLE	-80		SAMPLE-REF-810	N		DR	N
```

## Class

Trinium puts the charge code in `CLASS`, wrapped in quotes (`"FS"`, `"PRE"`, `"PD"`, `"CHR"`). Those are not classes. QuickBooks error 3140 follows. Leave `CLASS` blank, or send one of the active classes `DR`, `GSL`, or `OAKLAND` without quotes.

`GSE` and `f` are hidden classes, so they are cleared.

`"DR"` is both the drayage charge code and the active class `DR`. The fixer keeps it as `DR` after removing the quotes. If that quoted value is only a charge code, Trinium should stop sending it.

## Terms

There is no active term named `Net 30` or `Net 45`.

| Trinium sends | Written on the invoice | Also on the list |
|---|---|---|
| Net 30 | NET 30 | NET30, NET 30 DAYS, and NET 30  DAYS (two spaces) |
| Net 45 | NET45 | NET 45  DAYS |

`NET 30` is the closest active name to `Net 30`: same words, different case. The other 30-day spellings are flagged because more than one active term is plausible. Hidden terms `30`, `30 DAYS`, and `NET21` are not used. `NET21` is written as the active name `Net 21`.

Active names that already match, including `Net 15`, `NET45`, and `Due on receipt`, are left as exported.

```
TRNS	1	INVOICE	03/10/2026	11000	ACME HARBOR SAMPLE	111	8101	SAMPLE-CONT-810	N	N	04/09/2026	N	ACME HARBOR SAMPLE	100 Sample Pier		Anytown, TX 00000		NET 30
```

## Dates

Send `MM/DD/YYYY`. A due date of `04/09/26` is rewritten to `04/09/2026`. The day is not moved when the only problem is the year. A term rename such as `Net 30` to `NET 30` does not recalculate the due date, because both mean 30 days.
