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

Trinium should leave `CLASS` blank on AR invoices, on both the invoice line and each charge line. The export currently puts the charge code there, wrapped in quotes (`"DR"`, `"FS"`, `"PRE"`, `"PD"`, `"CHR"`). Those values cause QuickBooks error 3140. The fixer clears every class, including a value that matches an active class such as `DR`, `GSL`, or `OAKLAND`. `GSE` and `f` are hidden classes and are cleared too.

## Terms

QuickBooks is assumed to match list names without regard to case. Outer spaces are ignored, and spaces inside the name still have to match. `Net 30` is the same name as the active term `NET 30`, so it is left as `Net 30`. That assumption has not been checked by importing a file into QuickBooks.

`Net 45` does not match `NET45` or `NET 45  DAYS`, so it is still written as `NET45`. Hidden terms `30` and `30 DAYS` are not active names. They are left as exported, and the fixer prints a warning.

| Trinium sends | What happens |
|---|---|
| Net 30 | Left as `Net 30` |
| Net 45 | Written as `NET45` |
| 30, 30 DAYS | Left unchanged and flagged |

`NET21` is hidden. Removing the space leaves the active name `Net 21`, so it is written as `Net 21`.

```
TRNS	1	INVOICE	03/10/2026	11000	ACME HARBOR SAMPLE	111	8101	SAMPLE-CONT-810	N	N	04/09/2026	N	ACME HARBOR SAMPLE	100 Sample Pier		Anytown, TX 00000			Net 30
```

## Dates

Send `MM/DD/YYYY`. A due date of `04/09/26` is rewritten to `04/09/2026`. The day is not moved when the only problem is the year. Leaving `Net 30` as `Net 30` does not recalculate the due date.
