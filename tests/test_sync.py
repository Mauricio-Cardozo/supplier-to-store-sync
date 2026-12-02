import json
from pathlib import Path

import pandas as pd
import pytest

import sync

SAMPLE = Path(__file__).resolve().parent.parent / "sample_data" / "supplier_inventory.csv"


@pytest.mark.parametrize("template", ["shopify", "woocommerce"])
def test_template_output_columns(template):
    df = sync.read_input(SAMPLE)
    out = sync.map_columns(df, sync.DEFAULT_MAPPINGS[template])
    assert list(out.columns) == list(sync.DEFAULT_MAPPINGS[template].keys())
    assert len(out) == len(df)


def test_exact_match_beats_substring():
    df = pd.DataFrame({"supplier_name": ["Acme"], "Name": ["Dog Bed"]})
    assert sync.guess_column(df, ["name"]) == "Name"


def test_substring_fallback():
    df = pd.DataFrame({"product name": ["Dog Bed"]})
    assert sync.guess_column(df, ["name"]) == "product name"


def test_non_numeric_stock_becomes_zero(capsys):
    df = pd.DataFrame({"name": ["A", "B"], "price": ["10", "abc"], "stock": ["N/A", "5"]})
    out = sync.map_columns(df, sync.DEFAULT_MAPPINGS["shopify"])
    assert out["Variant Inventory Qty"].tolist() == [0, 5]
    assert out["Variant Price"].iloc[0] == 10
    assert pd.isna(out["Variant Price"].iloc[1])
    printed = capsys.readouterr().out
    assert "1 rows had non-numeric stock, set to 0" in printed
    assert "1 rows had non-numeric price" in printed


def test_custom_mapping(tmp_path):
    src = tmp_path / "supplier.csv"
    src.write_text("nombre,precio_dropshipping,cantidad\nCama,1500,3\n")
    mapping = tmp_path / "mapping.json"
    mapping.write_text(json.dumps({"Title": "nombre", "Variant Price": "precio_dropshipping", "Qty": "cantidad"}))
    out_path = tmp_path / "out.csv"
    sync.main([str(src), "--mapping", str(mapping), "-o", str(out_path)])
    out = pd.read_csv(out_path, dtype=str)
    assert list(out.columns) == ["Title", "Variant Price", "Qty"]
    assert out.iloc[0].tolist() == ["Cama", "1500", "3"]


def test_unsupported_format(tmp_path):
    bad = tmp_path / "supplier.json"
    bad.write_text("{}")
    with pytest.raises(ValueError):
        sync.read_input(bad)
    with pytest.raises(SystemExit):
        sync.main([str(bad), "-t", "shopify"])
