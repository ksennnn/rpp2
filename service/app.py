"""Экземпляр сервиса (разделы II, IV, V).

Переменные окружения:
  INSTANCE_ID   - идентификатор экземпляра
  PORT          - порт
  STORAGE       - memory (счётчик в памяти процесса) | db (счётчик в PostgreSQL + фоновая задача)
  DATABASE_URL  - строка подключения к PostgreSQL
"""
import logging
import os
import threading
import time
from datetime import datetime, timezone

from flask import Flask, jsonify

INSTANCE_ID = os.getenv("INSTANCE_ID", "instance-1")
PORT = int(os.getenv("PORT", "5001"))
STORAGE = os.getenv("STORAGE", "memory")
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/lab7")

JOB_INTERVAL = 10        # секунд
JOB_LOCK_KEY = 7001      # ключ advisory-блокировки, одинаковый для всех экземпляров

logging.basicConfig(level=logging.INFO,
                    format=f"%(asctime)s [{INSTANCE_ID}] %(message)s")
log = logging.getLogger("service")

app = Flask(__name__)

# ---------- счётчик в памяти процесса (раздел II) ----------
_visits = 0
_visits_lock = threading.Lock()


def get_conn():
    import psycopg2
    return psycopg2.connect(DATABASE_URL)


def visits_increment():
    if STORAGE == "db":
        conn = get_conn()
        try:
            with conn, conn.cursor() as cur:
                cur.execute("UPDATE counters SET value = value + 1 WHERE name = 'visits' RETURNING value")
                return cur.fetchone()[0]
        finally:
            conn.close()
    global _visits
    with _visits_lock:
        _visits += 1
        return _visits


def visits_get():
    if STORAGE == "db":
        conn = get_conn()
        try:
            with conn, conn.cursor() as cur:
                cur.execute("SELECT value FROM counters WHERE name = 'visits'")
                return cur.fetchone()[0]
        finally:
            conn.close()
    with _visits_lock:
        return _visits


# ---------- эндпоинты ----------
@app.get("/health")
def health():
    return jsonify(status="ok", instance_id=INSTANCE_ID)


@app.get("/process")
def process():
    return jsonify(instance_id=INSTANCE_ID)


@app.post("/visits")
def visits_post():
    return jsonify(visits=visits_increment(), instance_id=INSTANCE_ID)


@app.get("/visits")
def visits_read():
    return jsonify(visits=visits_get(), instance_id=INSTANCE_ID)


# ---------- периодическая задача (раздел V) ----------
def run_job_once():
    slot_ts = int(time.time() // JOB_INTERVAL * JOB_INTERVAL)
    slot = datetime.fromtimestamp(slot_ts, tz=timezone.utc)
    conn = get_conn()
    try:
        with conn, conn.cursor() as cur:   # одна транзакция; commit при выходе из with
            cur.execute("SELECT pg_try_advisory_xact_lock(%s)", (JOB_LOCK_KEY,))
            if not cur.fetchone()[0]:
                log.info("slot %s: блокировка занята другим экземпляром, запуск пропущен", slot.isoformat())
                return
            cur.execute("SELECT 1 FROM job_runs WHERE slot = %s", (slot,))
            if cur.fetchone():
                log.info("slot %s: задача уже выполнена, запуск пропущен", slot.isoformat())
                return
            # --- полезная работа задачи ---
            log.info("slot %s: ВЫПОЛНЯЮ периодическую задачу", slot.isoformat())
            cur.execute("INSERT INTO job_runs (slot, instance_id, started_at) VALUES (%s, %s, now())",
                        (slot, INSTANCE_ID))
    finally:
        conn.close()


def job_loop():
    while True:
        # просыпаемся сразу после границы 10-секундного интервала
        time.sleep(JOB_INTERVAL - (time.time() % JOB_INTERVAL) + 0.2)
        try:
            run_job_once()
        except Exception as exc:  # БД может быть временно недоступна
            log.warning("ошибка задачи: %s", exc)


if STORAGE == "db":
    threading.Thread(target=job_loop, daemon=True).start()

if __name__ == "__main__":
    log.info("старт, порт %s, хранилище %s", PORT, STORAGE)
    app.run(host="0.0.0.0", port=PORT, threaded=True)
