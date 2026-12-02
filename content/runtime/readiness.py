"""Wait for initialized dependencies, including the database schema, before serving."""
import json
import os
import sys
import time
from urllib.request import urlopen


def healthy(url):
    with urlopen(url + "/health", timeout=4) as response:
        status = json.load(response)
    return status.get("success") is True and status["data"].get("database") == "connected"


def dependencies_ready(service):
    if service == "backend-web":
        import pymysql
        import redis

        with pymysql.connect(
            host=os.environ["MYSQL_HOST"], user=os.environ["MYSQL_USER"],
            password=os.environ["MYSQL_PASSWORD"], database=os.environ["MYSQL_DATABASE"],
            connect_timeout=3, read_timeout=3, write_timeout=3,
        ) as db:
            db.ping()
        return redis.Redis(
            host=os.environ["REDIS_HOST"], password=os.environ["REDIS_PASSWORD"],
            socket_connect_timeout=3, socket_timeout=3,
        ).ping()
    if not healthy(os.environ["BACKEND_WEB_SERVICE_URL"]):
        return False
    return service == "websocket" or healthy(os.environ["WEBSOCKET_SERVICE_URL"])


if __name__ == "__main__":
    mode, target = sys.argv[1:]
    if mode == "check":
        sys.exit(0 if healthy(target) else 1)
    if mode != "wait":
        sys.exit(2)
    print(f"Waiting for {target} dependencies", flush=True)
    deadline = time.monotonic() + 600
    last_error_type = None
    while time.monotonic() < deadline:
        try:
            if dependencies_ready(target):
                break
        except (ImportError, KeyError):
            raise
        except Exception as error:
            kind = type(error).__name__
            if kind != last_error_type:
                print(f"{target} dependency check: {kind}", flush=True)
                last_error_type = kind
        time.sleep(2)
    else:
        sys.exit(f"{target} dependencies did not become ready")
