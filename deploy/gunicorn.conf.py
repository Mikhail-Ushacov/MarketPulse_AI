"""Gunicorn settings for the web container."""

import multiprocessing
import os

bind = "0.0.0.0:8000"
# WHY: gthread keeps memory low and lets one worker serve several slow requests
# (playground fetches, XLSX exports) without blocking the others.
# ЧОМУ: gthread економить пам'ять і дозволяє одному воркеру обслуговувати кілька повільних запитів.
worker_class = "gthread"
workers = int(os.environ.get("WEB_CONCURRENCY", max(2, multiprocessing.cpu_count())))
threads = int(os.environ.get("WEB_THREADS", "4"))
timeout = 60
graceful_timeout = 30
keepalive = 5
accesslog = "-"
errorlog = "-"
forwarded_allow_ips = "*"
