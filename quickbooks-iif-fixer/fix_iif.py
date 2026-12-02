#!/usr/bin/env python3
"""Clean a Trinium QuickBooks IIF invoice so Desktop will import it.

An item, term, or class is already valid only when it equals an active
QuickBooks name (HIDDEN=N). Hidden names are matched to the closest active
name. Dates change only when the year has two digits, plus the closed-period
options. The list names live in qb_lists.json.
"""
import argparse
import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

VERSION = "1.2.0"
_TERMS_COLUMNS = ("DATE", "DUEDATE", "TERMS")
_CHANGE_FIELDS = ("INVITEM", "TERMS", "CLASS", "DATE", "DUEDATE")
_GENERIC_WORDS = {"charge", "charges", "fee", "fees"}


def lists_path():
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "qb_lists.json"
    return Path(__file__).resolve().parent / "qb_lists.json"


def load_qb_lists(path=None):
    path = Path(path) if path else lists_path()
    with path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    items = [_item_row(row) for row in data["invitems"]]
    terms = [_term_row(row) for row in data["terms"]]
    classes = [_class_row(row) for row in data["classes"]]
    active_items = [row for row in items if not row["hidden"]]
    active_terms = [row for row in terms if not row["hidden"]]
    return {
        "items": items,
        "terms": terms,
        "classes": classes,
        "active_items": active_items,
        "active_terms": active_terms,
        "active_item_names": {row["name"] for row in active_items},
        "active_term_names": {row["name"] for row in active_terms},
        "active_classes": {row["name"] for row in classes if not row["hidden"]},
        "hidden_classes": {row["name"] for row in classes if row["hidden"]},
        "hidden_term_names": {row["name"] for row in terms if row["hidden"]},
        "term_days": {
            row["name"]: row["days"]
            for row in active_terms
            if row["days"] is not None
        },
    }


def _item_row(row):
    return {
        "name": row["name"],
        "hidden": bool(row.get("hidden")),
        "description": row.get("description") or "",
    }


def _term_row(row):
    days = row.get("days")
    return {
        "name": row["name"],
        "hidden": bool(row.get("hidden")),
        "days": None if days is None else int(days),
    }


def _class_row(row):
    return {"name": row["name"], "hidden": bool(row.get("hidden"))}


QB = load_qb_lists()


def four_digit_year(value):
    text = value.strip()
    if not text:
        return text
    for fmt in ("%m/%d/%Y", "%m/%d/%y"):
        try:
            return datetime.strptime(text, fmt).strftime("%m/%d/%Y")
        except ValueError:
            pass
    return text


def days_in_terms(terms):
    """Return the last number in a term name such as 'Net 30'."""
    numbers = re.findall(r"\d+", terms or "")
    if not numbers:
        return None
    return int(numbers[-1])


def _words(value):
    return re.sub(r"[^a-z0-9]+", " ", (value or "").casefold()).split()


def _squash(value):
    return re.sub(r"[^a-z0-9]+", "", (value or "").casefold())


def _phrase_at(words, phrase, start):
    size = len(phrase)
    return words[start:start + size] == phrase


def _contains_phrase(words, phrase):
    if not phrase or len(words) < len(phrase):
        return False
    last = len(words) - len(phrase)
    return any(_phrase_at(words, phrase, index) for index in range(last + 1))


def _distance(left, right):
    if left == right:
        return 0
    if not left:
        return len(right)
    if not right:
        return len(left)
    previous = list(range(len(right) + 1))
    for i, ca in enumerate(left, 1):
        current = [i]
        for j, cb in enumerate(right, 1):
            current.append(min(
                current[j - 1] + 1,
                previous[j] + 1,
                previous[j - 1] + (ca != cb),
            ))
        previous = current
    return previous[-1]


def _pick(candidates, value):
    folded = value.casefold()
    return min(candidates, key=lambda row: (
        _distance(folded, row["name"].casefold()),
        len(row["name"]),
        row["name"],
    ))


def _finish(candidates, value):
    winner = _pick(candidates, value)
    alts = sorted({row["name"] for row in candidates if row["name"] != winner["name"]})
    return winner["name"], alts


def _contained_descriptions(value, min_words):
    words = _words(value)
    found = []
    for row in QB["active_items"]:
        described = _words(row["description"])
        if len(described) >= min_words and _contains_phrase(words, described):
            found.append(row)
    if not found:
        return []
    longest = max(len(_words(row["description"])) for row in found)
    return [row for row in found if len(_words(row["description"])) == longest]


def _case_hits(value, rows):
    """Active rows whose names match value, ignoring case and outer space only."""
    folded = value.casefold()
    return [row for row in rows if row["name"].casefold() == folded]


def _days_for_hits(value, hits):
    for row in hits:
        if row["name"] == value and row.get("days") is not None:
            return row["days"]
    for row in sorted(hits, key=lambda row: row["name"]):
        if row.get("days") is not None:
            return row["days"]
    return days_in_terms(value)


def _hidden_case_match(value, rows):
    folded = value.casefold()
    return any(row["hidden"] and row["name"].casefold() == folded for row in rows)


def _match_item(value):
    """Return (active name, other plausible names) or (None, [])."""
    folded = value.casefold()
    words = _words(value)
    if not words:
        return None, []
    exact = [
        row for row in QB["active_items"]
        if row["description"] and _words(row["description"]) == words
    ]
    if exact:
        return _finish(exact, value)
    prefixed = []
    for row in QB["active_items"]:
        described = _words(row["description"])
        if not described or len(described) >= len(words):
            continue
        if words[:len(described)] == described and all(word in _GENERIC_WORDS for word in words[len(described):]):
            prefixed.append(row)
    if prefixed:
        return _finish(prefixed, value)
    hidden_name = any(row["hidden"] and row["name"].casefold() == folded for row in QB["items"])
    if hidden_name:
        contained = _contained_descriptions(value, 2)
        if contained:
            return _finish(contained, value)
    return None, []


def _term_alternatives(value, winner):
    base = _squash(value)
    days = winner.get("days")
    names = []
    for row in QB["active_terms"]:
        if row["name"] == winner["name"] or row.get("days") != days:
            continue
        squashed = _squash(row["name"])
        if squashed == base or squashed == base + "days":
            names.append(row["name"])
    return names


def _match_term(value):
    squashed = _squash(value)
    pool = []
    if squashed:
        pool = [row for row in QB["active_terms"] if _squash(row["name"]) == squashed]
    if not pool:
        return None, []
    winner = _pick(pool, value)
    alts = set(_term_alternatives(value, winner))
    alts.update(row["name"] for row in pool if row["name"] != winner["name"])
    return winner["name"], sorted(alts)


def _warn(warnings, message):
    if message not in warnings:
        warnings.append(message)
        print(message, file=sys.stderr)


def _map_target(raw, stripped, item_map):
    if not item_map:
        return None, None
    if raw in item_map:
        return raw, item_map[raw]
    if stripped in item_map:
        return stripped, item_map[stripped]
    return None, None


def _resolve_item(raw, line_no, item_map, warnings):
    stripped = raw.strip()
    if not stripped:
        return raw
    active = QB["active_item_names"]
    if _case_hits(stripped, QB["active_items"]):
        # QuickBooks is assumed to match item names without regard to case.
        chosen = stripped
        key, target = _map_target(raw, stripped, item_map)
        if key is not None and target != chosen:
            _warn(
                warnings,
                f"warning: INVITEM {chosen!r} already matches an active QuickBooks item; "
                "the item map entry was not applied",
            )
        return chosen
    key, target = _map_target(raw, stripped, item_map)
    if key is not None:
        if target in active or _case_hits(target, QB["active_items"]):
            return target
        _warn(
            warnings,
            f"warning: item map target {target!r} for {key!r} is not an active QuickBooks item; "
            "the map entry was ignored",
        )
    match, alts = _match_item(stripped)
    if match is None:
        if _hidden_case_match(stripped, QB["items"]):
            _warn(
                warnings,
                f"warning: line {line_no} INVITEM {raw!r} matches a hidden QuickBooks item "
                "and has no single active match; left unchanged",
            )
        else:
            _warn(
                warnings,
                f"warning: line {line_no} INVITEM {raw!r} is not an active QuickBooks item; left unchanged",
            )
        return raw
    if alts:
        shown = ", ".join(repr(name) for name in alts)
        _warn(
            warnings,
            f"warning: INVITEM {stripped!r} has more than one possible QuickBooks item; "
            f"using {match!r}. Also possible: {shown}",
        )
    return match


def _resolve_term(raw, line_no, warnings):
    stripped = raw.strip()
    if not stripped:
        return raw
    if _case_hits(stripped, QB["active_terms"]):
        # Keep Trinium's casing. "Net 30" matches active "NET 30".
        return stripped
    match, alts = _match_term(stripped)
    if match is None:
        if _hidden_case_match(stripped, QB["terms"]):
            _warn(
                warnings,
                f"warning: line {line_no} TERMS {raw!r} matches a hidden QuickBooks term "
                "and has no single active match; left unchanged",
            )
        else:
            _warn(
                warnings,
                f"warning: line {line_no} TERMS {raw!r} is not an active QuickBooks term; left unchanged",
            )
        return raw
    if alts:
        shown = ", ".join(repr(name) for name in alts)
        _warn(
            warnings,
            f"warning: TERMS {stripped!r} has more than one possible QuickBooks term; "
            f"using {match!r}. Also possible: {shown}",
        )
    return match


def _override_term(terms, warnings):
    """Return (name or None, day count or None) for an explicit --terms value."""
    if terms is None:
        return None, None
    terms = str(terms).strip()
    if not terms:
        return None, None
    hits = _case_hits(terms, QB["active_terms"])
    if hits:
        return terms, _days_for_hits(terms, hits)
    if _hidden_case_match(terms, QB["terms"]):
        _warn(
            warnings,
            f"warning: terms {terms!r} matches a hidden QuickBooks term; it was still written",
        )
    else:
        _warn(
            warnings,
            f"warning: terms {terms!r} is not an active QuickBooks term; it was still written",
        )
    return terms, days_in_terms(terms)


def _shift_date(invoice, days):
    try:
        parsed = datetime.strptime(four_digit_year(invoice.strip()), "%m/%d/%Y")
        shifted = parsed + timedelta(days=int(days))
    except (OverflowError, OSError, ValueError):
        return None
    if shifted.year < 1 or shifted.year > 9999:
        return None
    return shifted.strftime("%m/%d/%Y")


def _format_changes(counts):
    if not counts:
        return ["none"]

    def sort_key(item):
        field, before, after = item
        try:
            order = _CHANGE_FIELDS.index(field)
        except ValueError:
            order = len(_CHANGE_FIELDS)
        return (order, before, after)

    lines = []
    for field, before, after in sorted(counts, key=sort_key):
        lines.append(f"{field}: {before!r} -> {after!r} ({counts[(field, before, after)]})")
    return lines


def fix_lines(lines, item_map=None, keep_class=None, date=None, terms_days=None, terms=None, warnings=None, changes=None):
    if warnings is None:
        warnings = []
    counts = {}
    headers = {}
    warned_headers = set()
    # AR lines do not carry a class. --keep-class is the only way to retain one.
    keep = set(keep_class or [])
    terms_override, override_days = _override_term(terms, warnings)
    if terms_override is not None and override_days is None and not (date and terms_days is not None):
        _warn(
            warnings,
            f"warning: terms {terms_override!r} does not name a number of days; "
            "TRNS due dates were left unchanged",
        )
    closed_period = bool(date) and terms_days is not None

    def note(field, before, after):
        if before == after:
            return
        key = (field, before, after)
        counts[key] = counts.get(key, 0) + 1

    out = []
    for line_no, raw in enumerate(lines, start=1):
        line = raw.rstrip("\r\n")
        cols = line.split("\t")
        tag = cols[0]
        if tag.startswith("!"):
            headers[tag[1:]] = cols
            out.append(line)
            continue
        hdr = headers.get(tag)
        if not hdr:
            if tag == "TRNS":
                _warn(warnings, "warning: missing !TRNS header; the terms fix was not applied")
            out.append(line)
            continue
        cols += [""] * (len(hdr) - len(cols))
        idx = {name: i for i, name in enumerate(hdr)}

        if "DATE" in idx:
            original = cols[idx["DATE"]]
            updated = date if date else four_digit_year(original)
            note("DATE", original, updated)
            cols[idx["DATE"]] = updated
        if "CLASS" in idx:
            original = cols[idx["CLASS"]]
            cleaned = original.strip().strip('"')
            if cleaned in keep:
                updated = cleaned
            else:
                updated = ""
                if cleaned in QB["hidden_classes"]:
                    _warn(
                        warnings,
                        f"warning: CLASS {cleaned!r} matches a hidden QuickBooks class; cleared",
                    )
            note("CLASS", original, updated)
            cols[idx["CLASS"]] = updated
        if "INVITEM" in idx:
            original = cols[idx["INVITEM"]]
            updated = _resolve_item(original, line_no, item_map, warnings)
            note("INVITEM", original, updated)
            cols[idx["INVITEM"]] = updated

        due_idx = idx.get("DUEDATE")
        original_due = cols[due_idx] if due_idx is not None else None
        final_due = original_due
        if due_idx is not None and closed_period:
            shifted = _shift_date(date, terms_days)
            if shifted is None:
                _warn(
                    warnings,
                    f"warning: could not recompute DUEDATE from {date!r} plus {terms_days} days; "
                    "DUEDATE was left unchanged",
                )
                final_due = four_digit_year(original_due)
            else:
                final_due = shifted
        elif due_idx is not None:
            final_due = four_digit_year(original_due)

        if tag == "TRNS":
            missing = [name for name in _TERMS_COLUMNS if name not in idx]
            if missing:
                if id(hdr) not in warned_headers:
                    warned_headers.add(id(hdr))
                    label = "column" if len(missing) == 1 else "columns"
                    _warn(
                        warnings,
                        f"warning: missing {label} {', '.join(missing)}; the terms fix was not applied",
                    )
            elif terms_override is not None:
                original_terms = cols[idx["TERMS"]]
                cols[idx["TERMS"]] = terms_override
                note("TERMS", original_terms, terms_override)
                if not closed_period and override_days is not None and due_idx is not None:
                    shifted = _shift_date(cols[idx["DATE"]], override_days)
                    if shifted is None:
                        shown = cols[idx["DATE"]]
                        _warn(
                            warnings,
                            f"warning: could not read TRNS DATE {shown!r}; DUEDATE was left unchanged",
                        )
                    else:
                        final_due = shifted
            else:
                original_terms = cols[idx["TERMS"]]
                updated = _resolve_term(original_terms, line_no, warnings)
                note("TERMS", original_terms, updated)
                cols[idx["TERMS"]] = updated

        if due_idx is not None:
            note("DUEDATE", original_due, final_due)
            cols[due_idx] = final_due

        if tag == "TRNS":
            rendered = "\t".join(cols)
        elif tag == "SPL" and "CLASS" in idx:
            end = len(cols)
            keep_through = idx["CLASS"] + 1
            while end > keep_through and cols[end - 1] == "":
                end -= 1
            rendered = "\t".join(cols[:end])
        else:
            rendered = "\t".join(cols).rstrip("\t")
        out.append(rendered)

    formatted = _format_changes(counts)
    if changes is not None:
        changes[:] = formatted
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("input")
    parser.add_argument("output")
    parser.add_argument("--map", help="JSON object of extra {exported item: active QuickBooks item} overrides")
    parser.add_argument("--keep-class", action="append", default=[],
                        help="class value to keep (repeatable). Every class is cleared unless it is named here")
    parser.add_argument("--date", help="rewrite invoice and line dates to this MM/DD/YYYY")
    parser.add_argument("--terms-days", type=int,
                        help="with --date, recompute the due date as that date plus N days")
    parser.add_argument("--terms", default=None,
                        help="write this terms name on every invoice instead of matching the export")
    args = parser.parse_args(argv)
    if args.date:
        datetime.strptime(args.date, "%m/%d/%Y")
    item_map = None
    if args.map:
        with open(args.map, encoding="utf-8") as handle:
            item_map = json.load(handle)
        if not isinstance(item_map, dict) or any(
            not isinstance(key, str) or not isinstance(value, str) for key, value in item_map.items()
        ):
            parser.error('the item map must be a JSON object of strings, for example {"Drayage": "DR"}')
    with open(args.input, newline="") as handle:
        lines = handle.readlines()
    found = []
    out = fix_lines(
        lines,
        item_map,
        args.keep_class,
        args.date,
        args.terms_days,
        terms=args.terms,
        changes=found,
    )
    with open(args.output, "w", newline="") as handle:
        handle.write("\r\n".join(out) + "\r\n")
    print("Changes made:", file=sys.stderr)
    for line in found:
        print(line, file=sys.stderr)
    print(f"Wrote {args.output} ({len(out)} lines)", file=sys.stderr)


if __name__ == "__main__":
    main()
