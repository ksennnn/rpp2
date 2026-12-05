# Лабораторная работа №6 — Реализация GraphQL-интерфейса

Реализация сервиса доставки еды по методическим указаниям НГТУ. Стек: Python 3.12, FastAPI, Strawberry GraphQL, SQLAlchemy 2.0 async, asyncpg, PostgreSQL 16, Docker Compose.

## Структура

```text
app/
  db.py        модели SQLAlchemy и функции чтения/пакетного чтения
  services.py  бизнес-операции и проверки переходов
  events.py    внутрипроцессная публикация событий
  schema.py    GraphQL-типы, Query, Mutation, Subscription, DataLoader
  main.py      FastAPI и GraphQLRouter
  seed.py      наполнение тестовыми данными
Dockerfile
docker-compose.yml
requirements.txt
```

## Запуск

Требуется Docker с Compose plugin.

```bash
docker compose up --build -d
docker compose run --rm api python -m app.seed
```

Открыть GraphiQL: <http://localhost:8000/graphql>.

Остановка:

```bash
docker compose down
```

Удаление БД вместе с томом (осторожно, данные будут удалены):

```bash
docker compose down -v
```

## Данные

Команда `python -m app.seed` создаёт 5 ресторанов, по 10 блюд (50 всего) и 100 заказов: по 20 заказов каждого статуса CREATED, ACCEPTED, READY, DELIVERED, CANCELLED. У отменённых заказов заполнена причина.

## Проверочные запросы GraphQL

### 1. Список ресторанов и меню

```graphql
query {
  restaurants {
    id name address
    dishes { id name price }
  }
}
```

### 2. Заказ со всеми связанными данными

```graphql
query {
  order(id: "1") {
    id status total createdAt customerName deliveryAddress cancelReason
    restaurant { id name address dishes { id name price } }
    items { quantity price amount dish { id name price } }
  }
}
```

### 3. Заказы в статусе ACCEPTED

```graphql
query {
  orders(status: ACCEPTED) { id status total customerName }
}
```

### 4. Запрос A из методички

```graphql
query QueryA($status: OrderStatus) {
  orders(status: $status) {
    id status total customerName
    restaurant { name }
    items { quantity price dish { name } }
  }
}
```

Variables для разных запусков:

```json
{"status":"CANCELLED"}
```

```json
{"status":"READY"}
```

```json
{}
```

### 5. Создание заказа

Идентификаторы блюда должны принадлежать ресторану с `restaurantId`. В демонстрационной БД блюда 1–10 относятся к ресторану 1.

```graphql
mutation {
  createOrder(input: {
    restaurantId: "1"
    customerName: "Иван Иванов"
    deliveryAddress: "г. Новосибирск, ул. Ленина, 10"
    items: [{dishId: "1", quantity: 2}, {dishId: "2", quantity: 1}]
  }) {
    id status total createdAt
  }
}
```

### 6. Основной путь заказа

Подставляйте `id`, полученный из `createOrder`, последовательно выполняя:

```graphql
mutation { acceptOrder(id: "101") { id status } }
```

```graphql
mutation { markOrderReady(id: "101") { id status } }
```

```graphql
mutation { markOrderDelivered(id: "101") { id status } }
```

### 7. Отмена

```graphql
mutation { cancelOrder(id: "101", reason: "Клиент изменил планы") { id status cancelReason } }
```

### 8. Подписка

В GraphiQL откройте вкладку Subscription и выполните:

```graphql
subscription {
  orderStatusChanged(orderId: "101") { id status total customerName }
}
```

Подписка сначала выдаёт текущее состояние, затем обновления. После DELIVERED или CANCELLED завершается. Для проверки откройте вторую вкладку GraphiQL и выполняйте мутации переходов.

## Проверка ошибок

* Неизвестный заказ: `acceptOrder(id: "999999")` — `NOT_FOUND`.
* Неверный переход: повторный `acceptOrder` или `acceptOrder` для отменённого заказа — `TRANSITION_NOT_ALLOWED`.
* Блюдо из другого ресторана, повтор блюда в позициях, количество вне 1–20, число позиций вне 1–10, неверная причина отмены — `VALIDATION_ERROR`.

GraphQL-ошибки содержат `extensions.code` согласно таблице 5 методички.

## DataLoader и подсчёт SQL

В запросе A базовый запрос заказов выполняется одним SQL. Затем DataLoader пакетно загружает рестораны, позиции заказов и блюда — ещё по одному SQL на каждый тип связанных данных. Итого для непустого результата ожидается 4 SQL-запроса независимо от числа заказов (не считая служебных операций подключения).

Без DataLoader при N заказах и M позициях ориентировочно выполняется `1 + N + N + M` SQL-запросов: выборка заказов, ресторан для каждого заказа, позиции для каждого заказа и блюдо для каждой позиции. Фактическое число фиксируется по SQL-логу `echo=True` и зависит от количества позиций.

Таблица для заполнения по фактическому запуску:

| Состояние | Заказов в ответе | Без DataLoader | С DataLoader |
|---|---:|---:|---:|
| CANCELLED | 20 | 1 + 20 + 20 + 20 = 61 | 4 |
| READY | 20 | 1 + 20 + 20 + 20 = 61 | 4 |
| не указано | 100 | 1 + 100 + 100 + 100 = 301 | 4 |

Для тестового seed каждый заказ содержит ровно одну позицию. При другом количестве позиций формула без загрузчиков: `1 + 2N + M`, где M — общее число позиций в ответе.

## Соответствие требованиям

* `db` и `services` не импортируют Strawberry.
* Таблицы создаются при запуске FastAPI.
* Денежные значения хранятся как `NUMERIC(10,2)` и `Decimal`.
* Все пять бизнес-операций проверяют допустимость перехода.
* События публикуются после фиксации транзакции.
* DataLoader создаются в `context_getter` на каждый GraphQL-запрос.
* SQL-запросы выполняются только в `db`, а бизнес-операции находятся в `services`.
* Docker Compose ждёт `service_healthy` для PostgreSQL и запускает API с одним worker.

## Важное замечание для сдачи

В этой среде исходники подготовлены, но реальный запуск контейнеров и проверка WebSocket требуют Docker и доступного Docker daemon. Перед сдачей выполните команды запуска, сохраните ответы GraphiQL и снимки двух вкладок для подписки. Число SQL-запросов в таблице 6 следует сверить с логом конкретного запуска.
