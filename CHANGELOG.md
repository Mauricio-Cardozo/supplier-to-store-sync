# Changelog

## [1.1.0] - 2026-12-02

### Fixed
- Column guessing prefers an exact (normalized) name match over a partial match.
- Non-numeric stock becomes 0 and non-numeric prices are left empty, with a warning.

### Added
- `--output/-o` option.
- Tests, CI workflow and MIT license.
