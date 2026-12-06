"""读取本机忽略配置启动；跨机器请优先按 README 配置环境变量。"""

import json
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def start_local_database(config):
    """仅重启本机已经初始化的独立实例，绝不创建或清空数据库。"""
    runtime_path = ROOT / ".local/runtime.json"
    if not runtime_path.exists():
        return
    runtime = json.loads(runtime_path.read_text(encoding="utf-8"))
    if (
        config.get("DB_HOST") != "127.0.0.1"
        or int(config["DB_PORT"]) != runtime["port"]
    ):
        return

    def available():
        try:
            with socket.create_connection(("127.0.0.1", runtime["port"]), timeout=1):
                return True
        except OSError:
            return False

    if available():
        return
    datadir = Path(runtime["datadir"])
    if not (datadir / "mysql.ibd").exists():
        raise RuntimeError(
            "本机临时数据库目录已不存在，请按 README 在新空库重新初始化。"
        )
    with (ROOT / ".local/mysql-server.log").open("ab") as log:
        subprocess.Popen(
            [
                runtime["binary"],
                "--no-defaults",
                "--console",
                "--basedir=" + runtime["basedir"],
                "--datadir=" + str(datadir),
                "--port=" + str(runtime["port"]),
                "--bind-address=127.0.0.1",
                "--mysqlx=OFF",
                "--skip-log-bin",
            ],
            stdout=log,
            stderr=log,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    for _ in range(30):
        if available():
            return
        time.sleep(0.3)
    raise RuntimeError("本机数据库启动超时，请检查 .local/mysql-server.log。")


if __name__ == "__main__":
    from waitress import serve

    from app import create_app

    path = ROOT / ".local/demo.json"
    config = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    if config:
        start_local_database(config)
    app = create_app(config)
    print("书序图书馆：http://127.0.0.1:5000", flush=True)
    serve(app, host="127.0.0.1", port=5000, threads=4)
