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


PRICE_FIELD = "price"
STOCK_FIELD = "stock"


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


def main():
    parser = argparse.ArgumentParser(description="Convert supplier data to store format")
    parser.add_argument("input", help="Supplier file (CSV/Excel)")
    parser.add_argument("--template", "-t", choices=["shopify", "woocommerce"], help="Built-in template")
    parser.add_argument("--mapping", "-m", help="Custom mapping JSON file")
    args = parser.parse_args()

    if not args.template and not args.mapping:
        sys.exit("Specify --template or --mapping")

    p = Path(args.input)
    if p.suffix in (".csv", ".tsv"):
        sep = "\t" if p.suffix == ".tsv" else ","
        df = pd.read_csv(p, sep=sep, dtype=str)
    elif p.suffix in (".xls", ".xlsx"):
        df = pd.read_excel(p, dtype=str)
    else:
        sys.exit("Unsupported format")

    if args.mapping:
        with open(args.mapping) as f:
            mapping = json.load(f)
    else:
        mapping = DEFAULT_MAPPINGS[args.template]

    out = map_columns(df, mapping)

    output_dir = Path("output")
    output_dir.mkdir(exist_ok=True)
    out_path = output_dir / f"{p.stem}_for_store.csv"
    out.to_csv(out_path, index=False)
    print(f"{len(out)} rows mapped → {out_path}")


if __name__ == "__main__":
    main()
