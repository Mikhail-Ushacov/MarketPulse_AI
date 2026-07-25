# 0002. SQLite (WAL) locally, PostgreSQL in production

**Status:** accepted

## Context
Zero-setup local runs matter for a demo project, but concurrent web and worker writes need care.

## Decision
Local settings use SQLite with `journal_mode=WAL` and a 20 s busy timeout, applied by a
`connection_created` signal that only acts on the SQLite vendor. `settings/prod.py` requires
`DATABASE_URL` (Postgres). CI runs the whole suite on both.

## Consequences
Code must avoid SQLite-only or Postgres-only SQL. Percentiles are computed in Python on SQLite
and could use `percentile_cont` on Postgres.

---

**Рішення.** Локально SQLite з WAL і таймаутом 20 с, у продакшені Postgres через `DATABASE_URL`;
CI проганяє тести на обох. Код не повинен спиратися на SQL, специфічний для однієї СУБД.
