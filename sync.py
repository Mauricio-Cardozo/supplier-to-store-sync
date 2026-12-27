#!/usr/bin/env python3
import argparse, csv, json, re, sys, unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

# Store column -> supplier field, with the headers each store's importer uses today
DEFAULT_MAPPINGS = {
    "shopify": {
        "Title": "name",
        "SKU": "sku",
        "Price": "price",
        "Inventory quantity": "stock",
        "Type": "category",
        "Weight value (grams)": "weight",
        "Description": "description",
    },
    "woocommerce": {
        "Name": "name",
        "SKU": "sku",
        "Regular price": "price",
        "Stock": "stock",
        "Categories": "category",
        "Description": "description",
    },
}

# Common supplier headers for each field, best match first. A retail price wins over a cost.
ALIASES = {
    "name": ["name", "product name", "product title", "title", "item name", "product", "item",
             "nombre", "producto", "titulo", "articulo", "description", "descripcion"],
    "sku": ["sku", "item code", "product code", "item number", "item no", "part number", "style number",
            "model number", "code", "ref", "reference", "product id", "item id", "codigo", "referencia"],
    "price": ["retail price", "selling price", "sale price", "regular price", "msrp", "rrp", "srp",
              "precio de venta", "price", "unit price", "precio", "wholesale price", "cost price",
              "unit cost", "cost", "costo"],
    "stock": ["stock", "qty available", "quantity available", "available qty", "inventory quantity",
              "in stock", "on hand", "qty", "quantity", "inventory", "available", "units",
              "cantidad", "inventario", "existencias"],
    "description": ["description", "product description", "long description", "details", "descripcion", "detalle"],
    "category": ["category", "product category", "product type", "department", "type", "categoria", "rubro"],
    "weight": ["weight", "peso"],
}
# Words that mean a partial match is about something else ("Supplier name", "Min qty")
NOT_THE_FIELD = {
    "name": {"supplier", "vendor", "brand", "company", "category", "manufacturer", "id", "type", "price",
             "code", "number", "url", "image", "proveedor", "marca"},
    "sku": {"bar", "hs", "tax", "country", "color", "colour", "postal", "zip"},
    "price": {"currency", "shipping", "old", "date", "unit", "units"},
    "stock": {"min", "minimum", "reorder", "location", "date", "status", "price", "cost", "case", "pack"},
    "category": {"id"},
}
COST_WORDS = {"cost", "costo", "wholesale"}
GRAMS = {"kg": 1000, "kgs": 1000, "g": 1, "gr": 1, "grs": 1, "grams": 1, "lb": 453.592, "lbs": 453.592, "oz": 28.3495}
FIELD_LABELS = {"sku": "SKU"}


@dataclass
class Result:
    table: pd.DataFrame  # ready to import; the index is the supplier row
    columns: dict  # store column -> supplier column it came from
    skipped: dict = field(default_factory=dict)  # supplier row -> why it was left out
    stock_set_to_zero: list = field(default_factory=list)  # supplier rows
    warnings: list = field(default_factory=list)


def _plain(text) -> str:
    text = unicodedata.normalize("NFKD", str(text).lower())
    return "".join(c for c in text if not unicodedata.combining(c))


def _normalize(name) -> str:
    """Lowercase words only, without notes in brackets such as "(USD)"."""
    text = _plain(name)
    return " ".join(re.findall(r"[a-z0-9]+", re.sub(r"\(.*?\)", " ", text)) or re.findall(r"[a-z0-9]+", text))


def guess_column(columns, hints: list[str], ignore=frozenset()):
    """Exact header first, then a header that contains the hint as whole words."""
    names = [(c, _normalize(c)) for c in columns]
    hints = [_normalize(h) for h in hints]
    for hint in hints:
        for column, name in names:
            if name == hint:
                return column
    for hint in hints:
        for column, name in names:
            if hint and f" {hint} " in f" {name} " and not ignore & set(name.split()):
                return column
    return None


def match_fields(columns) -> dict:
    """Which supplier column holds each field. A column is never used twice."""
    found = {}
    for name in ("sku", "price", "stock", "weight", "category", "name", "description"):
        free = [c for c in columns if c not in found.values()]
        column = guess_column(free, ALIASES[name], NOT_THE_FIELD.get(name, frozenset()))
        if column is not None:
            found[name] = column
    return found


def _number(text: str) -> float | None:
    """Read 1,250.00, 1.250,00, 8.5 or 8,540. A lone separator before 3 digits marks thousands."""
    if "." in text and "," in text:
        decimal = max(".,", key=text.rfind)
        text = text.replace("," if decimal == "." else ".", "").replace(decimal, ".")
    elif "." in text or "," in text:
        separator = "." if "." in text else ","
        head, tail = text.rsplit(separator, 1)
        text = head.replace(separator, "") + ("" if len(tail) == 3 and head != "0" else ".") + tail
    try:
        return float(text)
    except ValueError:
        return None


def _only_number(value) -> float | None:
    """The number in a cell, or None if there is none, more than one, or it's negative."""
    numbers = re.findall(r"-?\s?\d[\d.,]*", str(value))
    if len(numbers) != 1 or numbers[0].startswith("-"):
        return None
    return _number(numbers[0].rstrip(".,"))


def parse_price(value) -> float | None:
    """A price above zero, or None. Ranges, percentages and text aren't prices."""
    if "%" in str(value):
        return None
    price = _only_number(value)
    return round(price, 2) or None if price else None


def parse_stock(value) -> int | None:
    if _normalize(value) in {"out of stock", "sold out", "agotado", "sin stock"}:
        return 0
    stock = _only_number(value)
    return None if stock is None else int(stock)


def parse_grams(value, header="") -> int | None:
    """Weight in grams. The unit has to be in the cell or in the header."""
    amount = _only_number(value)
    if amount is None:
        return None
    for text in (value, header):
        for word in re.findall(r"[a-z]+", _plain(text)):
            if word in GRAMS:
                return round(amount * GRAMS[word])
    return None


def _handles(names: list[str], skus: list[str]) -> list[str]:
    """Shopify's own default (the title as a slug), plus the SKU when titles repeat."""
    slug = lambda text: "-".join(re.findall(r"[a-z0-9]+", _plain(text)))
    base = [slug(n) for n in names]
    out, used = [], set()
    for title, sku in zip(base, map(slug, skus)):
        handle = title if title and base.count(title) == 1 else f"{title}-{sku}".strip("-") or "product"
        unique, n = handle, 2
        while unique in used:
            unique, n = f"{handle}-{n}", n + 1
        used.add(unique)
        out.append(unique)
    return out


def read_input(path) -> pd.DataFrame:
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix in (".csv", ".tsv"):
        try:
            text = p.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            text = p.read_text(encoding="cp1252", errors="replace")
        rows = list(csv.reader(text.splitlines(keepends=True), delimiter=_delimiter(text, suffix)))
    elif suffix in (".xls", ".xlsx"):
        sheet = pd.read_excel(p, dtype=object, header=None)
        rows = [[_excel_cell(v) for v in row] for row in sheet.itertuples(index=False)]
    else:
        raise ValueError(f"Unsupported format: {p.suffix or '(no extension)'} (use .csv, .tsv, .xls or .xlsx)")

    rows = [[c.strip() for c in row] for row in rows]
    rows = [row for row in rows if any(row)]
    if len(rows) < 2:
        raise ValueError("The file has no products")
    width = max(map(len, rows))
    rows = [row + [""] * (width - len(row)) for row in rows]
    header, seen = [], set()
    for i, name in enumerate(rows[0], 1):
        name = name or f"Column {i}"
        while name in seen:
            name += " (2)"
        seen.add(name)
        header.append(name)
    return pd.DataFrame(rows[1:], columns=header)


def _delimiter(text: str, suffix: str) -> str:
    if suffix == ".tsv":
        return "\t"
    first = next((line for line in text.splitlines() if line.strip()), "")
    return max(",;\t|", key=first.count)


def _excel_cell(value) -> str:
    if value is None or value != value:
        return ""
    if isinstance(value, float):
        # Four decimals, so a numeric 8.125 isn't later read as 8 thousand 125
        return str(int(value)) if value.is_integer() else (f"{value:.2f}" if round(value, 2) == value else f"{value:.4f}")
    return str(value)


def convert(df: pd.DataFrame, template: str) -> Result:
    """Build the import file for a store, leaving out products that would import wrong."""
    found = match_fields(df.columns)
    if "name" not in found:
        raise ValueError("No product name column found")
    values = {name: df[column].tolist() for name, column in found.items()}
    warnings, skipped, zeroed = [], {}, []

    if "price" in values:
        values["price"] = [parse_price(v) for v in values["price"]]
    if "stock" in values:
        values["stock"] = [parse_stock(v) for v in values["stock"]]
    if "weight" in values and template == "shopify":
        values["weight"] = [parse_grams(v, found["weight"]) for v in values["weight"]]
        if not any(w is not None for w in values["weight"]):
            warnings.append(f"No unit found in “{found['weight']}”, so weight was left out")
            del values["weight"], found["weight"]

    first_with_sku = {}
    for i in range(len(df)):
        sku = values["sku"][i] if "sku" in values else ""
        if not values["name"][i]:
            skipped[i] = "no product name"
        elif "price" in values and values["price"][i] is None:
            skipped[i] = "check price"
        elif sku and sku in first_with_sku:
            skipped[i] = f"same SKU as row {first_with_sku[sku] + 1}"
        else:
            if sku:
                first_with_sku[sku] = i
            if "stock" in values and values["stock"][i] is None:
                zeroed.append(i)

    keep = [i for i in range(len(df)) if i not in skipped]
    pick = lambda name: [values[name][i] for i in keep]
    out, columns = {}, {}
    for target, name in DEFAULT_MAPPINGS[template].items():
        if name not in found:
            # Leaving the column out, instead of blank, keeps what the store already has
            continue
        columns[target] = found[name]
        cells = pick(name)
        if name == "price":
            cells = [f"{v:.2f}" for v in cells]
        elif name == "stock":
            cells = [str(v or 0) for v in cells]
        elif name == "weight":
            cells = ["" if v is None else str(v) for v in cells]
        out[target] = cells
    if template == "shopify":
        out["URL handle"] = _handles(out["Title"], pick("sku") if "sku" in found else [""] * len(keep))
        # What Shopify expects for a product without variants, and to track its stock
        fixed = {"Option1 name": "Title", "Option1 value": "Default Title"}
        if "stock" in found:
            fixed |= {"Inventory tracker": "shopify", "Continue selling when out of stock": "DENY",
                      "Fulfillment service": "manual"}
        out |= {column: [value] * len(keep) for column, value in fixed.items()}

    missing = [FIELD_LABELS.get(n, n) for n in ("sku", "price", "stock") if n not in found]
    if missing:
        warnings.append(f"No column found for: {', '.join(missing)}")
    if "price" in found and COST_WORDS & set(_normalize(found["price"]).split()):
        warnings.append(f"“{found['price']}” looks like your cost. It was used as the selling price, with no markup added")
    return Result(pd.DataFrame(out, index=keep, dtype=str), columns, skipped, zeroed, warnings)


def map_columns(df: pd.DataFrame, mapping: dict) -> pd.DataFrame:
    """Apply a custom mapping: every supplier row and every column asked for is kept."""
    out = {}
    for target, source in mapping.items():
        column = source if source in df.columns else guess_column(df.columns, [source])
        if column is None:
            print(f"Warning: no “{source}” column found, {target} left empty")
            out[target] = [""] * len(df)
        elif source == "price":
            prices = [parse_price(v) for v in df[column]]
            if None in prices:
                print(f"Warning: {prices.count(None)} rows had an unreadable price, left empty")
            out[target] = ["" if v is None else f"{v:.2f}" for v in prices]
        elif source == "stock":
            stock = [parse_stock(v) for v in df[column]]
            if None in stock:
                print(f"Warning: {stock.count(None)} rows had unreadable stock, set to 0")
            out[target] = [str(v or 0) for v in stock]
        else:
            out[target] = df[column].tolist()
    return pd.DataFrame(out, index=df.index, dtype=str)


def _report(result: Result) -> None:
    for target, source in result.columns.items():
        print(f"  {source} → {target}")
    for i, reason in result.skipped.items():
        print(f"Left out row {i + 1}: {reason}")
    if result.stock_set_to_zero:
        rows = ", ".join(str(i + 1) for i in result.stock_set_to_zero)
        print(f"Stock wasn't a number, set to 0: row {rows}")
    for warning in result.warnings:
        print(f"Warning: {warning}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Convert supplier data to store format")
    parser.add_argument("input", help="Supplier file (CSV/TSV/Excel)")
    how = parser.add_mutually_exclusive_group(required=True)
    how.add_argument("--template", "-t", choices=list(DEFAULT_MAPPINGS), help="Built-in template")
    how.add_argument("--mapping", "-m", help="Custom mapping JSON file")
    parser.add_argument("--output", "-o", help="Output CSV path (default: output/<input>_for_store.csv)")
    args = parser.parse_args(argv)

    try:
        df = read_input(args.input)
        if args.mapping:
            out = map_columns(df, json.loads(Path(args.mapping).read_text(encoding="utf-8")))
        else:
            result = convert(df, args.template)
            _report(result)
            out = result.table
    except ValueError as e:
        sys.exit(str(e))

    out_path = Path(args.output) if args.output else Path("output") / f"{Path(args.input).stem}_for_store.csv"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(out_path, index=False)
    print(f"✓ {len(out)} of {len(df)} products ready → {out_path}")


if __name__ == "__main__":
    main()
