"""Runs sync.py for the web demo, once per store, and returns what the page shows."""
import json

import sync


def _store(df, template: str) -> dict:
    result = sync.convert(df, template)
    table = result.table
    return {
        "columns": [{"name": c, "from": result.columns.get(c)} for c in table.columns],
        "rows": table.values.tolist(),
        "row_numbers": [int(i) + 1 for i in table.index],
        "skipped": result.skipped,
        "stock_set_to_zero": [i + 1 for i in result.stock_set_to_zero],
        "warnings": result.warnings,
        "csv": table.to_csv(index=False),
    }


def process(path: str, limit: int = 300) -> dict:
    """Convert a file. Raises ValueError with a readable message if it can't be read."""
    df = sync.read_input(path)
    total = len(df)
    df = df.head(limit)
    return {
        "raw": {"columns": list(df.columns), "rows": df.values.tolist()},
        "stores": {template: _store(df, template) for template in sync.DEFAULT_MAPPINGS},
        "total": total,
    }


def process_json(path: str) -> str:
    return json.dumps(process(path), ensure_ascii=False)
