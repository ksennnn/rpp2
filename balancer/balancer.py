"""Балансировщик нагрузки (раздел III): Round Robin + health-check каждые 5 с.

Переменные окружения:
  BALANCER_PORT - порт (по умолчанию 8080)
  INSTANCES     - начальный пул, например "localhost:5001,localhost:5002,localhost:5003"
"""
import logging
import os
import threading
import time

import requests
from flask import Flask, Response, jsonify, request

PORT = int(os.getenv("BALANCER_PORT", "8080"))
CHECK_INTERVAL = 5
HOP_BY_HOP = {"connection", "keep-alive", "transfer-encoding", "te", "trailers",
              "upgrade", "proxy-authorization", "proxy-authenticate",
              "content-length", "content-encoding", "host"}

logging.basicConfig(level=logging.INFO, format="%(asctime)s [balancer] %(message)s")
log = logging.getLogger("balancer")
app = Flask(__name__)

lock = threading.Lock()
instances = []   # [{"host":..., "port":..., "alive": bool}]
rr_counter = 0


def add_instance(host, port):
    with lock:
        if any(i["host"] == host and i["port"] == port for i in instances):
            return False
        instances.append({"host": host, "port": port, "alive": False})
    return True


for item in filter(None, os.getenv("INSTANCES", "localhost:5001,localhost:5002,localhost:5003").split(",")):
    h, p = item.strip().rsplit(":", 1)
    add_instance(h, int(p))


def check_all():
    with lock:
        snapshot = [(i["host"], i["port"]) for i in instances]
    for host, port in snapshot:
        try:
            ok = requests.get(f"http://{host}:{port}/health", timeout=2).status_code == 200
        except requests.RequestException:
            ok = False
        with lock:
            for i in instances:
                if i["host"] == host and i["port"] == port and i["alive"] != ok:
                    i["alive"] = ok
                    log.info("%s:%s -> %s", host, port,
                             "возвращён в пул активных" if ok else "исключён из пула (недоступен)")


def health_loop():
    while True:
        try:
            check_all()
        except Exception as exc:
            log.warning("ошибка проверки: %s", exc)
        time.sleep(CHECK_INTERVAL)


def mark_dead(host, port):
    with lock:
        for i in instances:
            if i["host"] == host and i["port"] == port:
                i["alive"] = False


def next_instance(exclude=()):
    global rr_counter
    with lock:
        active = [i for i in instances if i["alive"] and (i["host"], i["port"]) not in exclude]
        if not active:
            return None
        inst = active[rr_counter % len(active)]
        rr_counter += 1
        return inst["host"], inst["port"]


# ---------- управление пулом ----------
@app.get("/instances")
def list_instances():
    with lock:
        return jsonify([{"host": i["host"], "port": i["port"],
                         "status": "доступен" if i["alive"] else "недоступен"} for i in instances])


@app.post("/instances")
def post_instance():
    data = request.get_json(silent=True) or request.form
    host, port = data.get("host"), data.get("port")
    if not host or not port:
        return jsonify(error="нужны параметры host и port"), 400
    if not add_instance(host, int(port)):
        return jsonify(error="экземпляр уже в пуле"), 409
    check_all()
    return jsonify(status="добавлен", host=host, port=int(port)), 201


@app.delete("/instances/<hostport>")
def delete_instance(hostport):
    host, _, port = hostport.rpartition(":")
    with lock:
        for i in instances:
            if i["host"] == host and str(i["port"]) == port:
                instances.remove(i)
                return jsonify(status="удалён", host=host, port=int(port))
    return jsonify(error="экземпляр не найден"), 404


# ---------- проксирование остальных запросов ----------
@app.route("/", defaults={"path": ""}, methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
@app.route("/<path:path>", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
def proxy(path):
    tried = set()
    while True:
        target = next_instance(exclude=tried)
        if target is None:
            return jsonify(error="нет доступных экземпляров"), 503
        host, port = target
        try:
            resp = requests.request(
                request.method,
                f"http://{host}:{port}/{path}",
                params=request.args,
                data=request.get_data(),
                headers={k: v for k, v in request.headers if k.lower() not in HOP_BY_HOP},
                timeout=10,
            )
        except requests.RequestException:
            mark_dead(host, port)      # не ждём очередной проверки
            tried.add((host, port))
            continue
        headers = [(k, v) for k, v in resp.headers.items() if k.lower() not in HOP_BY_HOP]
        headers.append(("X-Upstream", f"{host}:{port}"))
        return Response(resp.content, status=resp.status_code, headers=headers)


if __name__ == "__main__":
    check_all()
    threading.Thread(target=health_loop, daemon=True).start()
    app.run(host="0.0.0.0", port=PORT, threaded=True)
