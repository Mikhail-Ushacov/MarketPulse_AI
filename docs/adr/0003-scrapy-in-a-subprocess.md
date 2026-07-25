# 0003. Scrapy runs in a subprocess

**Status:** accepted

## Context
Scrapy's Twisted reactor cannot be restarted in a process (`ReactorNotRestartable`), and Huey
workers are long-lived threads.

## Decision
`ScrapyRunner` starts `run_spider.py` with `subprocess.run` and exchanges JSON over stdout.
Playwright likewise opens and closes its own `sync_playwright()` per call.

## Consequences
About a second of start-up per discovery run, in exchange for no shared reactor state and a
hard timeout that can kill a stuck crawl.

---

**Рішення.** Scrapy запускається окремим процесом з обміном JSON: реактор Twisted не можна
перезапускати, а воркери Huey живуть довго. Ціна — близько секунди на запуск.
