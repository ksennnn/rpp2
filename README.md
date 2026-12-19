# Система согласования договоров — вариант 6

Учебное приложение на Python 3.12, FastAPI, SQLAlchemy 2.x и PostgreSQL 16.

## Запуск
1. Скопируйте `.env.example` в `.env`.
2. Задайте надёжный `POSTGRES_PASSWORD`.
3. Выполните `docker compose up --build`.
4. Откройте http://localhost:8000/docs и http://localhost:8000/health.

## Роли в заголовке X-Role
`initiator`, `lawyer`, `finance`, `counterparty`, `system`.
Имя исполнителя передаётся через `X-Actor`. Аутентификация в учебной модели не реализована.

## Основной сценарий
Создать договор → `submit` → `start_review` (system) → `legal_approve` → `finance_approve` → `counterparty_accept`.
Возврат на доработку: `request_revision` → `resubmit`.
Терминальные исходы: `approved`, `rejected`, `expired`, `cancelled`.

## Примеры запросов
Создание:
```bash
curl -X POST http://localhost:8000/api/v1/contracts \
 -H 'Content-Type: application/json' -H 'X-Role: initiator' \
 -d '{"number":"Д-001","title":"Договор поставки","counterparty_name":"ООО Ромашка","contract_type":"Поставка","amount":"250000","currency":"RUB"}'
```
Действие:
```bash
curl -X POST http://localhost:8000/api/v1/contracts/ID/actions/submit \
 -H 'Content-Type: application/json' -H 'X-Role: initiator' -d '{"comment":"Передан на согласование"}'
```

## Тестирование
`pip install -r requirements.txt && pytest -q`
Тесты используют SQLite in-memory для изоляции; CI дополнительно поднимает PostgreSQL 16.

## GitHub Actions
Добавьте секрет репозитория `POSTGRES_PASSWORD`. Ветка `main`: запрет прямых изменений, обязательные проверки `lint`, `test`, `build`, запрет force push и удаления ветки.

## Ограничения учебной модели
Не реализованы аутентификация, электронная подпись, внешние интеграции и реальная проверка календарного срока. Действие `expire` выполняется ролью `system` вручную, как требует методическое руководство.
