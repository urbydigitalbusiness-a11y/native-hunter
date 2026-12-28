# Publisher inventory importer

The curated source list is bundled at `app/data/publisher-reference.json`.

From the backend container (working directory `/app`):

```bash
python -m app.scripts.import_publishers
```

The default command is a read-only validation. It reports the number of reference
URLs and the recurring pages eligible for import. Apps, login pages, individual
article URLs, and research-only domains stay in the JSON reference list but are
not inserted into the recurring capture queue.

To insert missing records after an operator explicitly authorizes a production
database write:

```bash
python -m app.scripts.import_publishers --apply
```

The importer targets the existing `native_hunter` schema and does not run
migrations or create tables. It is idempotent: existing publishers are matched
by domain and existing pages by URL. It does not overwrite existing rows.
New publishers are inserted with `status='paused'`; new pages use
`status='pending'`. No publisher is activated and no capture is scheduled by
this command.

Run unit tests from `backend/`:

```bash
python -m unittest discover -s tests
```
