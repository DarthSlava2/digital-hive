# Sensor simulator

Creates three demo apiaries with 15 hives each and publishes `ReadingIn`
batches to the existing API. Existing records are matched by apiary name and
hive number, so repeated runs do not create duplicates. No credentials or
historical seed data are used.

```powershell
python -m simulator.simulator --dry-run --seed 7
python -m simulator.simulator --url http://127.0.0.1:8000 --duration 300 --interval 30 --seed 7
python -m simulator.simulator --url http://127.0.0.1:8000 --once --seed 7
```

`--dry-run` prints one JSON payload without contacting a server. Scenarios are
assigned deterministically in order across hives: `swarm`, `overheat`, `co2`,
`lid_open`, and `fall`. The seed controls baseline noise and reproducibility.

## Historical demo seed

Stage 1.2 uses a separate command and does not alter the live sensor simulator:

```powershell
python -m simulator.seed_history --dry-run --seed 7
python -m simulator.seed_history --url http://127.0.0.1:8000 --days 60 --step-minutes 360 --seed 7
```

The default window is the 60 days ending at `2026-01-01T00:00:00Z`, with a
six-hour step (10,845 readings for 45 hives). `--end` makes another fixed
window explicit. `--once` is an alias for `--dry-run`; both avoid the server.
The command creates missing demo apiaries/hives by name and number, then reads
the existing raw range for each hive. Repeated runs skip existing `(hive_id,
ts)` pairs and never delete or overwrite data; there is no implicit cleanup
flag. Uploads are grouped into one request per UTC day, so the command does
not emulate a one-second sensor stream. API failures include the method,
endpoint, status, and response body where available.
Network and API failures include the endpoint and response status/body.
