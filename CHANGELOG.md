# Changelog

## 0.2.0 (CMeta v1.1)

CMeta v1.1 only adds to v1: text that is valid v1 reads exactly the same, and models that only use
what v1 can express are written byte for byte as before (checked against 0.1.0 on 3,000 random
models).

### Fixed

Each of these used to make `parse_cmeta` raise `CMetaParseError`, or silently return something else.

- Descriptions with a newline or a backslash (`C:\temp`, a regex, a trailing `\`) could not be read
  back. New escapes: `\\`, `\n` and `\r`
- Column names with whitespace, `[`, `<` (`Order Date`, `price[eur]`, `a<b`) and lake or table
  names with `:`, `[` or `]` could not be read back, and `sales[2024]` was silently read as the
  table `sales` with the description `2024`. Such names are now written in double quotes
- Nested types (`list<item: string>`) could not be read back
- A column without a type was written without one and read back as `string`. It is now written as
  `unknown`
- Text was split into lines with `str.splitlines()`, so a description holding a character such as
  U+2028 or `\x0b` was cut in two. Only `\r\n`, `\n` and `\r` end a line now
- Parse errors reported the line number counting only non-blank lines; they now report the real one
- The parser now only ever raises `CMetaParseError`

### Added

- **Joins**: `~ orders.user_id -> users.user_id<many:1>[description]` lines inside a lake, the
  `Join` model, `Lake.joins`, a `"joins"` key in compact JSON and `model_to_join_rows` /
  `extended_json_to_model(rows, join_rows)` for extended JSON
- `normalize_type`: data source type names (`utf8`, `int64`, `timestamp[ns]`) to SQL ones
- `CMetaFormatError`, raised when writing a model that CMeta cannot express
- `py.typed`, so type checkers use the package's annotations

### Changed

- `CMETA_VERSION` is `v1.1`
- `extended_json_to_model` no longer scans every table for every row
- A v1 name that *started* with a `"` used to be read literally and is now read as a quoted name
