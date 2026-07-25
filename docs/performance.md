# Performance

No benchmark numbers are published here yet: they depend on the machine, and a figure
copied from one laptop would mislead. The scenario is checked in so anyone can measure
their own deployment.

```bash
docker compose up -d --build
k6 run -e BASE_URL=http://localhost:8080 loadtest/k6.js
```

Two scenarios run for one minute each:

- **polling**: 20 virtual users, each polling metrics, incidents and products every 5 s,
  which is what 20 open browser tabs do. Threshold: p95 under 400 ms, under 1 % failures.
- **operators**: 2 requests per second of search and run-list reads.

Why the polling load stays low: metrics and batch detail return an `ETag`, so an
unchanged poll is answered with `304` and no body. The UI also polls every 15 s normally and
every 2 s only while a batch is running, and pauses while the tab is hidden.
