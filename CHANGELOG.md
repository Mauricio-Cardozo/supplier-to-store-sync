# Changelog

## [2.0.0] - 2026-12-27

### Changed
- **Breaking:** the Shopify and WooCommerce files use the headers each store documents today (`SKU`, `Price`, `Inventory quantity`, `Regular price`...).
- **Breaking:** fields the supplier doesn't send are left out of the file instead of added blank.
- Products with no name, no readable price or a repeated SKU are left out and listed with the reason.
- The sample list is now in English, and the README images show its real output.

### Added
- Web demo that converts a list in the browser and shows where each column came from.
- Shopify files include the URL handle, inventory tracking and weight in grams.
- Common supplier headers such as "Item Code" or "Qty Available" are recognized.

### Fixed
- Prices and stock written as text (`$1,250.00`, `15 units`) are no longer lost.
- CSV files with semicolons or older encodings, and `.xls` files, can be read.

## [1.1.0] - 2026-12-02

### Fixed
- Column guessing prefers an exact (normalized) name match over a partial match.
- Non-numeric stock becomes 0 and non-numeric prices are left empty, with a warning.

### Added
- `--output/-o` option.
- Tests, CI workflow and MIT license.
