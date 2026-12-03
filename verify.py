"""Verify KT4 in a separate Compose project and save the actual command output."""

import json
import os
from pathlib import Path
import secrets
import subprocess
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parent
EVIDENCE = ROOT / "evidence"
PROJECT = "devops-kt4-check-" + secrets.token_hex(4)
ENV = {**os.environ, "POSTGRES_PASSWORD": secrets.token_hex(24)}
BASE_URL = f"http://127.0.0.1:{ENV.get('API_PORT', '8080')}"


def command(*args):
    line = "$ " + subprocess.list2cmdline(args)
    print(line, flush=True)
    result = subprocess.run(
        args, cwd=ROOT, env=ENV, check=False,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        encoding="utf-8", errors="replace",
    )
    print(result.stdout, end="", flush=True)
    result.check_returncode()
    return line + "\n" + result.stdout


def compose(*args):
    return command("docker", "compose", "-p", PROJECT, *args)


def request(method, path, status, payload=None):
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {} if data is None else {"Content-Type": "application/json"}
    req = Request(BASE_URL + path, data=data, headers=headers, method=method)
    try:
        response = urlopen(req, timeout=5)
    except HTTPError as error:
        response = error
    with response:
        body = response.read().decode("utf-8")
        trace = f"{method} {path}\nHTTP {response.status}\n{body}\n"
        print(trace, flush=True)
        if response.status != status:
            raise RuntimeError(f"Expected HTTP {status}, got {response.status}")
        return (json.loads(body) if body else None), trace


def wait_for_health():
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        try:
            health, trace = request("GET", "/health", 200)
            if health == {"status": "ok"}:
                return trace
        except (URLError, ConnectionError, TimeoutError, RuntimeError):
            pass
        time.sleep(2)
    raise RuntimeError("API did not become ready")


def save(name, contents):
    (EVIDENCE / name).write_text(contents, encoding="utf-8")


def main():
    EVIDENCE.mkdir(exist_ok=True)
    save("00-docker.txt", command("docker", "--version")
         + command("docker", "compose", "version") + command("docker", "run", "--rm", "hello-world"))
    compose("config", "--quiet")
    try:
        compose("up", "-d", "--build")
        health = wait_for_health()
        save("01-ps.txt", compose("ps"))
        save("04-logs.txt", compose("logs", "--no-color", "api", "db"))

        payload = {"applicant_id": 1, "item": "Ключи", "place": "Библиотека", "days_ago": 2, "found": False}
        first, created = request("POST", "/lost-items", 201, payload)
        second, created_second = request("POST", "/lost-items", 201, {**payload, "item": "Зонт"})
        first_path = f"/lost-items/{first['id']}"
        second_path = f"/lost-items/{second['id']}"
        items, listed = request("GET", "/lost-items", 200)
        single, read = request("GET", first_path, 200)
        updated, changed = request("PUT", first_path, 200, {**payload, "found": True})
        _, deleted = request("DELETE", second_path, 204)
        _, missing = request("GET", second_path, 404)
        remaining, listed_again = request("GET", "/lost-items", 200)
        if items != [first, second] or single != first or updated != {**first, "found": True} or remaining != [updated]:
            raise RuntimeError("CRUD response content differs from the expected records")
        save("02-crud.txt", health + created + created_second + listed + read + changed + deleted + missing + listed_again)

        stopped = compose("down")
        empty = compose("ps")
        volume = command("docker", "volume", "ls", "--filter", f"name={PROJECT}_db_data")
        started = compose("up", "-d")
        health_after = wait_for_health()
        after, persisted = request("GET", "/lost-items", 200)
        sql = compose("exec", "-T", "db", "psql", "-U", "postgres", "-d", "app", "-c",
                      "SELECT id, applicant_id, item, place, days_ago, found FROM lost_items ORDER BY id;")
        if after != [updated] or f"{PROJECT}_db_data" not in volume:
            raise RuntimeError("The updated record and named volume must survive Compose down/up")
        save("03-restart.txt", stopped + empty + volume + started + health_after + persisted + sql)
        print("PASS: CRUD and persistence after Docker Compose down/up")
    finally:
        compose("down", "--volumes")


if __name__ == "__main__":
    main()
