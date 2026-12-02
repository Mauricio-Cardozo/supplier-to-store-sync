#!/usr/bin/env python3
import argparse, json, sys
from pathlib import Path

import pandas as pd

DEFAULT_MAPPINGS = {
    "shopify": {
        "Title": "name",
        "Body (HTML)": "description",
        "Variant SKU": "sku",
        "Variant Price": "price",
        "Variant Inventory Qty": "stock",
        "Variant Weight": "weight",
        "Status": "status",
    },
    "woocommerce": {
        "Name": "name",
        "SKU": "sku",
        "Price": "price",
        "Stock": "stock",
        "Description": "description",
        "Categories": "category",
    },
}

PRICE_FIELD = "price"
STOCK_FIELD = "stock"


def _normalize(name: str) -> str:
    return str(name).strip().lower().replace(" ", "_").replace("-", "_")


def guess_column(df: pd.DataFrame, hints: list[str]) -> str | None:
    norm_hints = [_normalize(h) for h in hints]
    # Exact match on the normalized name wins over substring matches
    for hint in norm_hints:
        for col in df.columns:
            if _normalize(col) == hint:
                return col
    for hint in norm_hints:
        for col in df.columns:
            if hint in _normalize(col):
                return col
    return None


def read_input(path) -> pd.DataFrame:
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix in (".csv", ".tsv"):
        sep = "\t" if suffix == ".tsv" else ","
        return pd.read_csv(p, sep=sep, dtype=str)
    if suffix in (".xls", ".xlsx"):
        return pd.read_excel(p, dtype=str)
    raise ValueError(f"Unsupported format: {p.suffix or '(no extension)'} (use .csv, .tsv, .xls or .xlsx)")


def _coerce_numeric(out: pd.DataFrame, mapping: dict) -> pd.DataFrame:
    for target, source_field in mapping.items():
        if target not in out.columns or not isinstance(out[target], pd.Series):
            continue
        if source_field == STOCK_FIELD:
            values = pd.to_numeric(out[target], errors="coerce")
            bad = int(values.isna().sum())
            if bad:
                print(f"Warning: {bad} rows had non-numeric stock, set to 0")
            out[target] = values.fillna(0).astype(int)
        elif source_field == PRICE_FIELD:
            values = pd.to_numeric(out[target], errors="coerce")
            bad = int(values.isna().sum())
            if bad:
                print(f"Warning: {bad} rows had non-numeric price, left empty")
            out[target] = values
    return out


def map_columns(df: pd.DataFrame, mapping: dict) -> pd.DataFrame:
    result = {}
    for target, source_field in mapping.items():
        if source_field in df.columns:
            result[target] = df[source_field]
        else:
            # Try fuzzy match
            hints = [source_field, source_field.replace("_", " ")]
            guessed = guess_column(df, hints)
            if guessed:
                result[target] = df[guessed]
            else:
                result[target] = ""
    out = pd.DataFrame(result, index=df.index)
    return _coerce_numeric(out, mapping)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Convert supplier data to store format")
    parser.add_argument("input", help="Supplier file (CSV/TSV/Excel)")
    parser.add_argument("--template", "-t", choices=["shopify", "woocommerce"], help="Built-in template")
    parser.add_argument("--mapping", "-m", help="Custom mapping JSON file")
    parser.add_argument("--output", "-o", help="Output CSV path (default: output/<input>_for_store.csv)")
    args = parser.parse_args(argv)

    if not args.template and not args.mapping:
        sys.exit("Specify --template or --mapping")

    try:
        df = read_input(args.input)
    except ValueError as e:
        sys.exit(str(e))

    if args.mapping:
        with open(args.mapping) as f:
            mapping = json.load(f)
    else:
        mapping = DEFAULT_MAPPINGS[args.template]

    out = map_columns(df, mapping)

    if args.output:
        out_path = Path(args.output)
    else:
        out_path = Path("output") / f"{Path(args.input).stem}_for_store.csv"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(out_path, index=False)
    print(f"{len(out)} rows mapped → {out_path}")


if __name__ == "__main__":
    main()
