"""Кросс-платформенные проверки через балансировщик.
  python tools/check.py process 9
  python tools/check.py post 30
  python tools/check.py get 3
  python tools/check.py instances
Адрес балансировщика: переменная BALANCER (по умолчанию http://localhost:8080)
"""
import json, os, sys, urllib.request

BASE = os.getenv("BALANCER", "http://localhost:8080")

def call(method, path):
    req = urllib.request.Request(BASE + path, method=method, data=b"" if method == "POST" else None)
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())

cmd = sys.argv[1]
n = int(sys.argv[2]) if len(sys.argv) > 2 else 1
if cmd == "process":
    for i in range(1, n + 1): print(i, call("GET", "/process"))
elif cmd == "post":
    for i in range(1, n + 1): print(i, call("POST", "/visits"))
elif cmd == "get":
    for i in range(1, n + 1): print(i, call("GET", "/visits"))
elif cmd == "instances":
    print(json.dumps(call("GET", "/instances"), ensure_ascii=False, indent=2))
