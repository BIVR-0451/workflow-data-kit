# Workflow Data Kit

Small Python building blocks for an editor who needs to find records, apply a change to an exact set, and export only the agreed columns. This is an early public release for local experiments. It runs without a server or a paid service.

## Try it in a clean checkout

Use Python 3.11 or later with SQLite support. From the project root run

```sh
python -B example.py
python -B -m unittest discover -v
```

The example imports three synthetic catalogue entries, finds two visible to one reader, saves them in SQLite and exports two titles as JSON. It simulates a failure after writing the second item. The first item stays saved, a repeated confirmation has no additional effect, and a second pass saves only the pending item. The final assertion checks that the other reader's record did not change. Run with assertions enabled.

CSV, JSON, retrieval and batch handling use the standard library. Two spreadsheet tests skip when optional dependencies are absent. For XLSX support, use a separate environment with these tested package versions.

```sh
python -m pip install openpyxl==3.1.5 defusedxml==0.7.1
python -B -m unittest discover -v
```

## Interfaces

| Module | What to provide | What to check |
| --- | --- | --- |
| [retrieval](retrieval.py) | A consistent list, trusted access predicate, safe projection, search fields, filters, order keys and a page limit | Results include a count, page and change token. Only visible projections enter matching and counts. Use a unique string ID for stable ties. |
| [bulk](bulk.py) | A SQLite write transaction, actor, operation, authorized matches, selection and version-aware callback | Preview captures the exact records. Explicit mode takes selected IDs. All mode takes exclusions. Confirm with the returned ticket and generation. Read back before retrying. |
| [tabular](tabular.py) | Bytes, an explicit format, field list and source mapping | Load returns column names and records. Project and dump only fields you authorize. Read the output back and compare values. |

See [example.py](example.py) for the full path and [the tests](test_bulk.py) for expiry, denial, conflicts, rollback and exhausted retries.

## Boundaries for adapters

* Authenticate actors and authorize records, fields, actions and receipt access in the calling application. Never trust a client-supplied actor or treat a result token as permission.
* Build previews from the entire authorized match set. A page alone is incomplete. Renew the preview if the data or query changed. The in-memory search has a default ceiling of 10,000 candidates.
* Use a single SQLite connection and BEGIN IMMEDIATE. Check the version and ownership again inside the write callback. Allow partial success only for independent actions. Roll back the outer transaction on any unexpected error. External effects require separate coordination.
* Use short-lived previews. Set a retention policy for completed receipts. This library supplies no account system or multi-tenant isolation.
* The table adapter is for small trusted text tables. Defaults are 256 KiB, 500 rows, 24 columns and 512 characters per field. JSON uses an array of string-valued records. UTF-8 CSV accepts a BOM. Empty tables, repeated headers, controls and formula-like prefixes including negative numbers are rejected deliberately. Keep identifiers as text.
* XLSX is limited to one visible worksheet with simple data cells. Numeric formatting, formulas, merged ranges, links, macros, and styles do not round-trip. No untrusted upload service or general spreadsheet sanitizer is provided.

## 中文快速说明

在项目目录运行 `python -B example.py`。示例用合成书目演示可见范围、精确选择、单项回滚、有限重试及导出回读。运行 `python -B -m unittest discover -v` 复测。默认使用标准库，读写简单 XLSX 需要上面的可选依赖。接入时由应用负责身份、权限、版本校验和回执清理。只处理小型、可信的本地表格。

## Contributing

Issues with a minimal synthetic example, expected result and Python version are welcome. Keep personal data, access tokens and private files out of reports. For changes, add a regression test that fails before the fix. This alpha has no stability guarantee.

Released under the [MIT license](LICENSE).
