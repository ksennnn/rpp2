# Отчёт по лабораторной работе №7 «Масштабирование ПО»

Студент: ____________  Группа: ФБИ–__  Шифр: ______

Подготовка: `pip install flask psycopg2-binary requests`
Файлы: `docker-compose.db.yml` (раздел I), `docker-compose.yml` (раздел VI), `sql/init.sql`,
`service/app.py`, `balancer/balancer.py`, `tools/check.py`, Dockerfile в `service/` и `balancer/`.

## Раздел I. PostgreSQL
```
docker compose -f docker-compose.db.yml up -d
docker compose -f docker-compose.db.yml ps
```
> Скриншот: контейнер db running. (init.sql создаёт counters и job_runs при первом старте.)

## Раздел II. Сервис (счётчик в памяти, STORAGE=memory)
Три терминала (Linux/macOS):
```
INSTANCE_ID=inst-1 PORT=5001 python service/app.py
INSTANCE_ID=inst-2 PORT=5002 python service/app.py
INSTANCE_ID=inst-3 PORT=5003 python service/app.py
```
PowerShell: `$env:INSTANCE_ID="inst-1"; $env:PORT="5001"; python service/app.py`
Проверка: `curl localhost:5001/health`, `/process`, `POST /visits`, `GET /visits`. > вывод.

## Раздел III. Балансировщик (`python balancer/balancer.py`, порт 8080)
1. 9 запросов: `python tools/check.py process 9` — ожидается inst-1, inst-2, inst-3, inst-1, … > вывод.
2. Пул: `python tools/check.py instances`.
3. Остановить экземпляр 5002, подождать ≥5 с, `python tools/check.py process 6` — inst-2 нет, в /instances «недоступен».
   Запустить снова, подождать ≥5 с — вернулся в ротацию. > вывод + лог балансировщика.
4. Динамика пула:
   `curl -X POST localhost:8080/instances -H "Content-Type: application/json" -d '{"host":"localhost","port":5004}'`
   `curl -X DELETE localhost:8080/instances/localhost:5004`

## Раздел IV. Сервис без состояния в процессе
1. Память процесса: `python tools/check.py post 30`, затем `python tools/check.py get 3`.
   Ожидается: у каждого экземпляра свой счётчик (≈10), GET возвращает 10, а не 30 — экземпляры не разделяют состояние. > вывод.
2. Перенос в PostgreSQL: таблица `counters(name, value)` (sql/init.sql); инкремент в app.py —
   `UPDATE counters SET value = value + 1 WHERE name = 'visits' RETURNING value` (атомарно, один запрос).
   Запуск экземпляров с `STORAGE=db` и `DATABASE_URL=postgresql://postgres:postgres@localhost:5432/lab7`.
3. Обнуление:
   `docker compose -f docker-compose.db.yml exec db psql -U postgres -d lab7 -c "UPDATE counters SET value=0 WHERE name='visits'"`
   Повтор п. 1 — все экземпляры возвращают 30. > вывод.
4. Перезапустить все экземпляры, `python tools/check.py get 3` — по-прежнему 30 (состояние в БД).

## Раздел V. Периодическая задача
Реализация: `run_job_once()` в `service/app.py` — в одной транзакции `pg_try_advisory_xact_lock(7001)`;
нет блокировки → лог о пропуске; есть → проверка `job_runs` по slot → выполнение и INSERT (slot, instance_id, started_at).
1. Запустить 3 экземпляра (STORAGE=db) на 2 минуты.
2. `... exec db psql -U postgres -d lab7 -c "SELECT * FROM job_runs ORDER BY slot"` — ≈12 записей, по одной на интервал;
   `... -c "SELECT slot, count(*) FROM job_runs GROUP BY slot HAVING count(*)>1"` — 0 строк. > вывод + логи.
3. `SELECT instance_id FROM job_runs ORDER BY slot DESC LIMIT 1` → остановить этот экземпляр, подождать 30–40 с,
   повторить SELECT: новые записи от другого экземпляра. > вывод.

## Раздел VI. Docker
Dockerfile (python:3.12-slim) для сервиса и балансировщика; в docker-compose.yml: app1–app3 из одного образа с разными
INSTANCE_ID, healthcheck у db (`pg_isready`) + `depends_on: condition: service_healthy`, наружу только порт 8080.
Запуск: `docker compose down -v && docker compose up --build`
Проверки через localhost:8080:
- III: `python tools/check.py process 9`; `docker compose stop app2` → через ≥5 с исключён; `docker compose start app2` → вернулся.
- IV: `post 30`, `get 3` → 30; `docker compose restart app1 app2 app3` → 30 сохранилось.
- V: `docker compose exec db psql -U postgres -d lab7 -c "SELECT * FROM job_runs ORDER BY slot"`;
  `docker compose logs app1 app2 app3`; остановить исполнителя последнего запуска — запуски переходят к другому.
> Вывод/скриншоты.

