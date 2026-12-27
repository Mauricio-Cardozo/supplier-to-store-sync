import csv
import json
from pathlib import Path

import pandas as pd
import pytest

import sync

SAMPLE = Path(__file__).resolve().parent.parent / "sample_data" / "supplier_inventory.csv"


def frame(**columns):
    return pd.DataFrame({k.replace("_", " "): v for k, v in columns.items()}, dtype=str)


@pytest.mark.parametrize("value, expected", [
    ("$8.50", 8.5), ("$1,250.00", 1250), ("1.250,50 €", 1250.5), ("USD 12", 12), ("8,540", 8540),
    ("0.129", 0.13), ("12,5", 12.5), ("1,234,567", 1234567), ("8.50/ea.", 8.5),
    ("", None), ("ask rep", None), ("10-12", None), ("3 for 10", None), ("0.00", None), ("-5", None), ("20%", None),
])
def test_parse_price(value, expected):
    assert sync.parse_price(value) == expected


@pytest.mark.parametrize("value, expected", [
    ("15 units", 15), ("1,200", 1200), ("100+", 100), ("8.0", 8), ("0", 0), ("Out of stock", 0),
    ("N/A", None), ("", None), ("-3", None), ("10-20", None),
])
def test_parse_stock(value, expected):
    assert sync.parse_stock(value) == expected


def test_parse_grams_needs_a_unit():
    assert sync.parse_grams("1.5 kg") == 1500
    assert sync.parse_grams("180g") == 180
    assert sync.parse_grams("2", "Weight (lb)") == 907
    assert sync.parse_grams("2", "Weight") is None


@pytest.mark.parametrize("columns, expected", [
    (["Item Code", "Product Name", "Cost Price", "Qty Available"],
     {"sku": "Item Code", "name": "Product Name", "price": "Cost Price", "stock": "Qty Available"}),
    (["Supplier Name", "Brand", "Item", "Wholesale Price", "Retail Price (USD)", "Min Qty", "Qty", "Bar Code"],
     {"name": "Item", "price": "Retail Price (USD)", "stock": "Qty"}),
    (["Código", "Descripción", "Precio", "Cantidad"],
     {"sku": "Código", "name": "Descripción", "price": "Precio", "stock": "Cantidad"}),
    (["Product Code", "Product Type", "Title"],
     {"sku": "Product Code", "category": "Product Type", "name": "Title"}),
])
def test_match_fields(columns, expected):
    assert sync.match_fields(columns) == expected


def test_shopify_file():
    result = sync.convert(sync.read_input(SAMPLE), "shopify")
    first = result.table.iloc[0].to_dict()
    assert first == {
        "Title": "Steam Grooming Brush", "URL handle": "steam-grooming-brush", "Type": "Grooming", "SKU": "BR001",
        "Price": "8.50", "Inventory quantity": "24", "Inventory tracker": "shopify",
        "Continue selling when out of stock": "DENY", "Fulfillment service": "manual",
        "Weight value (grams)": "180", "Option1 name": "Title", "Option1 value": "Default Title",
    }
    assert result.table.loc[2, "Price"] == "1250.00"
    assert result.skipped == {4: "check price", 6: "same SKU as row 4"}
    assert result.stock_set_to_zero == [2]
    assert "Cost Price" in result.warnings[0]


def test_woocommerce_file():
    result = sync.convert(sync.read_input(SAMPLE), "woocommerce")
    assert result.table.iloc[1].to_dict() == {
        "SKU": "MK00135", "Name": "Pet Hair Glove", "Regular price": "6.20", "Stock": "15", "Categories": "Grooming",
    }


def test_missing_columns_are_left_out_and_reported():
    result = sync.convert(frame(Name=["Dog Bed"]), "shopify")
    assert "Price" not in result.table and "Inventory tracker" not in result.table
    assert result.warnings == ["No column found for: SKU, price, stock"]
    with pytest.raises(ValueError, match="No product name column"):
        sync.convert(frame(Price=["10"]), "shopify")


def test_repeated_titles_get_their_own_handle():
    result = sync.convert(frame(Name=["Dog Bed", "Dog Bed", "Cat Bed", "犬"], SKU=["A 1", "", "C3", "D4"]), "shopify")
    assert result.table["URL handle"].tolist() == ["dog-bed-a-1", "dog-bed", "cat-bed", "d4"]


def test_reads_semicolons_old_encodings_and_uneven_rows(tmp_path):
    src = tmp_path / "list.csv"
    src.write_bytes("Código;Producto;Precio\n00135;Cama pequeña;1.250,50;\n\n".encode("cp1252"))
    row = sync.convert(sync.read_input(src), "woocommerce").table.iloc[0]
    assert row.to_dict() == {"SKU": "00135", "Name": "Cama pequeña", "Regular price": "1250.50"}


def test_excel_numbers_keep_their_decimals(tmp_path):
    src = tmp_path / "list.xlsx"
    pd.DataFrame({"Name": ["A", "B"], "SKU": ["00135", 77], "Price": [8.125, 1250], "Qty": [3, None]}).to_excel(src, index=False)
    table = sync.convert(sync.read_input(src), "shopify").table
    assert table["Price"].tolist() == ["8.12", "1250.00"]
    assert table["SKU"].tolist() == ["00135", "77"]
    assert table["Inventory quantity"].tolist() == ["3", "0"]


def test_custom_mapping_keeps_every_row(tmp_path, capsys):
    src = tmp_path / "supplier.csv"
    src.write_text("nombre,precio_dropshipping,price,cantidad\nCama,1500,abc,3\n")
    mapping = tmp_path / "mapping.json"
    mapping.write_text(json.dumps({"Title": "nombre", "Cost": "precio_dropshipping", "Price": "price", "Color": "color"}))
    out_path = tmp_path / "out.csv"
    sync.main([str(src), "--mapping", str(mapping), "-o", str(out_path)])
    with out_path.open() as f:
        assert list(csv.DictReader(f)) == [{"Title": "Cama", "Cost": "1500", "Price": "", "Color": ""}]
    printed = capsys.readouterr().out
    assert "unreadable price" in printed and "no “color” column" in printed


@pytest.mark.parametrize("name, content, message", [
    ("supplier.json", "{}", "Unsupported format"), ("empty.csv", "", "no products"), ("header.csv", "name,price\n", "no products"),
])
def test_unusable_files(tmp_path, name, content, message):
    bad = tmp_path / name
    bad.write_text(content)
    with pytest.raises(SystemExit, match=message):
        sync.main([str(bad), "-t", "shopify"])
