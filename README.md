# REST API & SQL Server Synchronization

![Benchmark summary](assets/benchmark-summary.svg)

A personal, reproducible ERP/e-commerce product synchronization project using Python, a synthetic REST API and Microsoft SQL Server. No production data or proprietary code is included.

## Results — December 6, 2026

Three end-to-end runs against a real test SQL Server and a local synthetic REST API:

| Metric | Initial | Incremental | No changes |
|---|---:|---:|---:|
| Events | 10,000 | 110 | 0 |
| Pages | 40 | 1 | 0 |
| HTTP requests | 41 | 2 | 1 |
| Inserts | 10,000 | 10 | 0 |
| Updates | 0 | 100 | 0 |
| Retries | 0 | 0 | 0 |
| Final checkpoint | 10,000 | 10,110 | 10,110 |

Final SQL verification: **10,010 products, 20 inactive, 100 updated prices, checkpoint 10,110, zero duplicate ProductIDs.** The incremental run received 98.90% fewer events and made 95.12% fewer HTTP requests than the initial load. This compares different workloads, not runtime or throughput. A no-change run made no product writes; metadata can still be updated.

## Design

The mock API exposes an immutable, contiguous change feed with monotonically increasing revisions. The synchronizer captures a high watermark, retrieves changes up to that boundary using revision-based pagination, validates every event, and stages the latest revision per product. SQL Server applies inserts, updates and the checkpoint in one transaction. A checkpoint lock and recheck protect against overlapping instances applying stale batches. Inactive products are retained with IsActive=0.

Transient HTTP 429/500/502/503/504 and network failures are retried up to three times after the first attempt. Numeric Retry-After values are honored subject to a 30-second cap. Incomplete or unordered feeds fail before changes are applied.

## Run locally (Windows / PowerShell)

1. Execute 01_setup.sql in SSMS on a test SQL Server. Use an empty demo database and a newly started mock API for the initial experiment.
2. Install Python and a Microsoft ODBC driver. In the project folder run:

```powershell
python -m pip install -r requirements.txt
python mock_api.py
```

3. In a second PowerShell window:

```powershell
$env:SQL_CONNECTION_STRING = 'DRIVER={ODBC Driver 17 for SQL Server};SERVER=YOUR_SERVER\INSTANCE;DATABASE=Portfolio_REST_Sync;Trusted_Connection=yes;'
python sync.py
```

Replace the server name and driver with your test environment values. Configure TLS and authentication appropriately; never commit credentials.

4. Apply the mock change batch, synchronize twice:

```powershell
Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8765/demo/advance'
python sync.py
python sync.py
```

5. Run 02_verify.sql and compare with the results above.

## Automated tests

```powershell
python -m unittest -v test_sync
```

Five tests passed using a real local HTTP mock server and an in-memory storage test double: initial/incremental/no-change sync, transient retry, exhausted retries, write failure/recovery, invalid pagination. See test-results.txt and integration-results.csv.

## Limitations

The synthetic API offers a contiguous immutable revision feed; a real API may need a stable cursor, a timestamp-and-ID watermark, overlap handling or a dedicated change feed. The demo buffers a bounded batch in memory before applying it, so production deployments may require chunked staging for larger feeds. It uses standard parameterized ODBC statements, not an optimized bulk-load path. The mock feed is in memory and restarts at revision 10,000; do not restart it after advancing while retaining an advanced SQL checkpoint unless you intentionally reset the separate demo database. Initial, incremental and no-change runs were verified against a real SQL Server test instance. Failure recovery and retry tests used the in-memory storage double; SQL Server failure injection, concurrent execution and production throughput were not tested. Server version and hardware were not recorded. The SVG summarizes recorded results and is not a screenshot.
