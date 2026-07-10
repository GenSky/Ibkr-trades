# Security & Privacy

This is a **local-first, single-user** tool. The design goal is that your
brokerage data never leaves your machine.

## No exfiltration paths

- No analytics, telemetry, tracking pixels, external fonts or CDNs. The
  frontend bundle is fully self-contained.
- The backend makes **no outbound requests** except the optional IBKR Flex
  Web Service download, which is off unless `IBKR_FLEX_SYNC_ENABLED=true`
  **and** a token is configured.
- The app never places trades and has no order-entry integration of any kind.

## Secrets

- The Flex **token** and query IDs live only in the backend `.env`
  (`.env.example` ships placeholders only). They are:
  - never sent to the frontend or embedded in frontend code,
  - never returned by any API endpoint,
  - never written to logs or to the database (sync history stores only
    status/row counts).
- `.env`, `*.sqlite`, `uploads/`, `private-samples/`, `*.xml`, `*.csv` are
  gitignored. The only committed XML/CSV are the explicitly whitelisted
  **synthetic** fixtures under `backend/tests/fixtures/` (fictional account
  `U7654321`, fictional trades).

## Uploaded files

- Filenames are sanitized (path components and shell-hostile characters
  stripped) before storage or display.
- Uploads are size-capped (100 MB) and parsed fully in memory; nothing is
  executed.
- Each file's **SHA-256** is stored; identical files are rejected as
  duplicates. Row-level duplicates (overlapping report periods) dedupe on
  stable IBKR identifiers.

## XML safety

All XML — uploads *and* Flex Web Service responses — is parsed with
**defusedxml**, which rejects:

- external entity resolution (XXE),
- DTD retrieval,
- entity-expansion bombs (billion laughs).

A malicious "statement" fails the import with a clear error instead of being
processed.

## Data display

- Account numbers are masked in every API response and UI surface
  (`U***4321`); the raw account ID exists only in the database on disk.
- Raw imported rows are preserved verbatim for auditability, but only exposed
  through the local diagnostics endpoints.

## Manual adjustments

Adjustments never modify imported records: they are stored in their own table
with amount, date, category, explanation and timestamp, and every adjusted
total is labeled as adjusted.

## Recommendations

- Keep the SQLite file (`data/journal.sqlite` or the Docker volume) on an
  encrypted disk if the machine is shared.
- Give the Flex token a short expiry and regenerate it periodically; it is
  read-only reporting access, but treat it like a password.
- Don't commit your `.env` or database anywhere.
