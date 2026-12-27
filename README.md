![tests](https://github.com/mauricio-cardozo/supplier-to-store-sync/actions/workflows/tests.yml/badge.svg)

# Supplier-to-Store Sync

**Convert supplier price lists into Shopify/WooCommerce import files — automatically.**

Your supplier sends you an Excel with 500 products. Your store needs a specific CSV format to import them. Manually mapping columns and reformatting every time is error-prone and slow.

This tool takes your supplier's file, maps it to your store's format, and generates a ready-to-import CSV — no copy-pasting required.

**[Try it in your browser](https://mauricio-cardozo.github.io/supplier-to-store-sync/)**: no install, and your file is never uploaded.

## Before → After

![Supplier-to-Store Sync](screenshots/before-after.png)

## How it works

```
Supplier Excel/CSV → mapping config → Shopify CSV or WooCommerce CSV
```

## Quick start

```bash
pip install -r requirements.txt

# Use a built-in store format
python sync.py sample_data/supplier_inventory.csv --template shopify

# Or use a custom mapping file
python sync.py sample_data/supplier_inventory.csv --mapping my_mapping.json

# Choose where the output goes (default: output/<input>_for_store.csv)
python sync.py sample_data/supplier_inventory.csv -t woocommerce -o woo_import.csv
```

## Example run

![Terminal output](screenshots/terminal-output.png)

## What it does

- **Finds the columns**: "Item Code", "Qty Available" or "Precio" are recognized without setup. A retail price is preferred over a cost, and if there is only a cost it says so.
- **Reads real prices and stock**: `$1,250.00`, `1.250,50 €`, `15 units`, `100+`. A price range or "ask rep" is never guessed.
- **Leaves out products that would import wrong**: no name, no readable price or a repeated SKU. Each one is listed with its row and reason.
- **Sets unclear stock to 0**, so you never sell what may not be there, and lists those rows.
- **Leaves missing columns out** of the file instead of blank, so an update doesn't erase what the store already has.

## Output

| Supplier field | Shopify | WooCommerce |
| --- | --- | --- |
| Name | `Title`, `URL handle` | `Name` |
| SKU | `SKU` | `SKU` |
| Price | `Price` | `Regular price` |
| Stock | `Inventory quantity` + tracking columns | `Stock` |
| Description | `Description` | `Description` |
| Category | `Type` | `Categories` |
| Weight | `Weight value (grams)` | not included |

The headers follow Shopify's [product CSV format](https://help.shopify.com/en/manual/products/import-export/using-csv) and the names WooCommerce's importer matches by itself.

## Limits

- One row is one product. Variants such as sizes or colors aren't grouped, so don't overwrite Shopify products that have variants.
- Shopify only imports stock from a product CSV in stores with a single location.
- New products arrive as active in Shopify and published in WooCommerce. Try a few rows first.
- Weight needs a unit, in the cell or in the header.
- A lone separator before three digits marks thousands: `1.250` is read as 1250.

## Custom mapping

Store column on the left, supplier column on the right. Every row is kept, and only `price` and `stock` are cleaned.

```json
{
  "Title": "nombre",
  "SKU": "sku",
  "Price": "price",
  "Vendor": "marca"
}
```

## Use case

You get a weekly price list from your supplier. Instead of reformatting it manually, you run one command and get a file ready to import into your store.

---

**Tech stack:** Python · pandas · openpyxl

## Web demo

`web/` runs the same `sync.py` in the browser with [Pyodide](https://pyodide.org), so there is no server. To run it locally:

```bash
mkdir -p _site && cp -r web/. sync.py _site/
python -m http.server -d _site
```

## Running tests

```bash
pip install -r requirements-dev.txt && pytest
```

## License

MIT — see [LICENSE](LICENSE).
