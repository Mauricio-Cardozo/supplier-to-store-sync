![tests](https://github.com/mauricio-cardozo/supplier-to-store-sync/actions/workflows/tests.yml/badge.svg)

# Supplier-to-Store Sync

**Convert supplier price lists into Shopify/WooCommerce import files — automatically.**

Your supplier sends you an Excel with 500 products. Your store needs a specific CSV format to import them. Manually mapping columns and reformatting every time is error-prone and slow.

This tool takes your supplier's file, maps it to your store's format, and generates a ready-to-import CSV — no copy-pasting required.

## Before → After

![Supplier-to-Store Sync](screenshots/before-after.png)

## How it works

```
Supplier Excel/CSV → mapping config → Shopify CSV or WooCommerce CSV
```

## Quick start

```bash
pip install -r requirements.txt

# Use the built-in mapping template
python sync.py sample_data/supplier_inventory.csv --template shopify

# Or use a custom mapping file
python sync.py sample_data/supplier_inventory.csv --mapping my_mapping.json

# Choose where the output goes (default: output/<input>_for_store.csv)
python sync.py sample_data/supplier_inventory.csv -t woocommerce -o woo_import.csv
```

## Output

A CSV ready to import via Shopify's admin panel or WooCommerce's CSV import tool.

Price and stock columns are cleaned so the import doesn't fail: non-numeric stock (e.g. `N/A`) becomes `0`, non-numeric prices are left empty, and the tool prints a warning with the number of affected rows.

## Example run

![Terminal output](screenshots/terminal-output.png)

## Example mapping

The tool comes with default mappings for:
- **Shopify** → `Title`, `Body (HTML)`, `Variant SKU`, `Variant Price`, `Variant Inventory Qty`, `Variant Weight`, `Status`
- **WooCommerce** → `Name`, `SKU`, `Price`, `Stock`, `Description`, `Categories`

Supplier columns are matched by exact name first (case-insensitive, spaces and dashes treated as `_`), then by partial match.

Add your own mapping with a simple JSON file:

```json
{
  "Title": "nombre",
  "Variant SKU": "sku",
  "Variant Price": "precio_dropshipping",
  "Variant Inventory Qty": "stock"
}
```

## Use case

You get a weekly price list from your supplier. Instead of reformatting it manually, you run one command and get a file ready to import into your store.

---

**Tech stack:** Python · pandas · openpyxl

## Running tests

```bash
pip install -r requirements-dev.txt && pytest
```

## License

MIT — see [LICENSE](LICENSE).
