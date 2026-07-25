# 0001. Huey instead of Celery

**Status:** accepted

## Context
Tasks here are scrapes, notifications and a few periodic jobs. The project must run on a
developer's Windows laptop without Redis or Docker.

## Decision
Use Huey. `SqliteHuey` needs no broker, has thread workers that work on Windows, and the same
task code runs on `RedisHuey` in production by changing one setting.

## Consequences
No Celery canvas or advanced routing. Delayed tasks do not run in immediate mode, so tests that
need them call the function directly.

---

**Контекст.** Завдання — скрейпи, сповіщення й кілька періодичних задач; проєкт має працювати
на Windows без Redis і Docker. **Рішення.** Huey: `SqliteHuey` не потребує брокера, має
потокових воркерів, а в продакшені той самий код працює на `RedisHuey`.
