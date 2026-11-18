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
Network and API failures include the endpoint and response status/body.
