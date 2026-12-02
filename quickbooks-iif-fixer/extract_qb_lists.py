#!/usr/bin/env python3
"""Build qb_lists.json from a QuickBooks list export.

Reads only !INVITEM, !TERMS, and !CLASS. Customers, vendors, employees, and
every other section are ignored, so those names never land in the JSON or
the offline web page.
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_JSON = HERE / "qb_lists.json"
DEFAULT_HTML = HERE / "web" / "Trinium-to-GSL-IIF-Fix.html"
_START = "/* QB_LISTS_START */"
_END = "/* QB_LISTS_END */"


def unwrap_field(field):
    if len(field) >= 2 and field.startswith('"') and field.endswith('"'):
        return field[1:-1].replace('""', '"')
    return field


def stored_description(desc):
    """Keep a short uppercase charge label. Drop sentences and asset notes."""
    desc = (desc or "").strip()
    letters = [ch for ch in desc if ch.isalpha()]
    if not letters or any(ch.islower() for ch in letters):
        return ""
    if any(ch.isdigit() for ch in desc) or len(desc) > 80:
        return ""
    return desc


def _rows(text, marker):
    header = None
    for raw in text.splitlines():
        if raw.startswith("!"):
            tag = raw.split("\t", 1)[0]
            header = raw.split("\t") if tag == marker else None
            if header is not None:
                header = [unwrap_field(col) for col in header]
            continue
        if header is None:
            continue
        cols = [unwrap_field(col) for col in raw.split("\t")]
        yield {header[i]: cols[i] if i < len(cols) else "" for i in range(len(header))}


def _hidden(value):
    return (value or "").strip().upper() == "Y"


def _prefer(old, new):
    old_rank = (bool(old.get("description")), not old.get("hidden"))
    new_rank = (bool(new.get("description")), not new.get("hidden"))
    return new if new_rank > old_rank else old


def extract_text(text):
    items = {}
    for row in _rows(text, "!INVITEM"):
        name = (row.get("NAME") or "").strip()
        if not name:
            continue
        item = {
            "name": name,
            "hidden": _hidden(row.get("HIDDEN")),
        }
        description = stored_description(row.get("DESC"))
        if description:
            item["description"] = description
        items[name] = _prefer(items[name], item) if name in items else item

    terms = {}
    for row in _rows(text, "!TERMS"):
        name = row.get("NAME") or ""
        if not name.strip():
            continue
        days_text = (row.get("STDDUEDAYS") or "").strip()
        try:
            days = int(days_text)
        except ValueError:
            days = int(float(days_text)) if days_text else None
        term = {"name": name, "hidden": _hidden(row.get("HIDDEN"))}
        if days is not None:
            term["days"] = days
        terms[name] = term

    classes = {}
    for row in _rows(text, "!CLASS"):
        name = row.get("NAME") or ""
        if not name.strip():
            continue
        classes[name] = {"name": name, "hidden": _hidden(row.get("HIDDEN"))}

    return {
        "classes": [classes[name] for name in sorted(classes)],
        "invitems": [items[name] for name in sorted(items)],
        "terms": [terms[name] for name in sorted(terms)],
    }


def dumps(data):
    return json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def embed_html(html, payload):
    safe = payload.strip().replace("<", "\\u003c")
    block = f"{_START}\n  var QB_LISTS = {safe};\n  {_END}"
    pattern = re.compile(re.escape(_START) + r".*?" + re.escape(_END), re.DOTALL)
    if not pattern.search(html):
        raise SystemExit("The HTML file is missing the QB list markers.")
    return pattern.sub(lambda _match: block, html, count=1)


def read_export(path):
    raw = Path(path).read_bytes()
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iif", help="QuickBooks list export (.iif)")
    parser.add_argument("-o", "--output", type=Path, default=DEFAULT_JSON)
    parser.add_argument("--html", type=Path, default=DEFAULT_HTML)
    parser.add_argument("--no-html", action="store_true")
    args = parser.parse_args(argv)
    data = extract_text(read_export(args.iif))
    payload = dumps(data)
    args.output.write_text(payload, encoding="utf-8")
    if not args.no_html:
        html_path = args.html
        html_path.write_text(embed_html(html_path.read_text(encoding="utf-8"), payload), encoding="utf-8")
    print(
        f"Wrote {args.output} ({len(data['invitems'])} items, "
        f"{len(data['terms'])} terms, {len(data['classes'])} classes)",
        file=sys.stderr,
    )
    print("Ignored customers, vendors, and every section other than items, terms, and classes.", file=sys.stderr)


if __name__ == "__main__":
    main()
