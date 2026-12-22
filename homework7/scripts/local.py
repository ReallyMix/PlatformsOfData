"""Полностью автономная сборка черновика в новом экземпляре Superset 6.1.

На сервер курса запросы не отправляются. Режим --serve запускает веб-интерфейс
только на loopback. Метаданные и пароль существуют только до остановки сервера.
"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import zipfile

from charts import ROOT, SQL, TABLE, DEFAULT_TITLE, AREA, PAYMENT, chart, dump
from check_csv import require, SHA256, rounded, D
from superset_hw7 import Api, create, query, verify, same_sql

OUT = ROOT / "results"
CSV = ROOT / "data" / "trips.csv"
ARCHIVE = OUT / (DEFAULT_TITLE + ".zip")


class LocalApi(Api):
    """Те же маршруты Superset через встроенный HTTP-клиент Flask, без сети."""
    base = ""
    environment = "Локальный Apache Superset 6.1.0, DuckDB, журнал из ДЗ №6. ID локальные."
    protocol = "superset-local.md"

    def __init__(self, app, password):
        self.client = app.test_client()
        self.headers = {"Referer": "http://localhost/"}
        auth = self.call("POST", "security/login", dict(
            username="team24", password=password, provider="db", refresh=False))
        self.headers["Authorization"] = "Bearer " + auth["access_token"]

    def call(self, method, path, body=None):
        if method != "GET" and path != "security/login":
            self.prepare_post()
        response = self.client.open("/api/v1/" + path, method=method, headers=self.headers,
                                    json=body)
        if response.status_code not in (200, 201):
            detail = response.get_data(as_text=True)[:1100] if "security/" not in path else ""
            raise ValueError(f"{method} {path} • HTTP {response.status_code} {detail}")
        if path.startswith("dashboard/export/"):
            return response.data
        return response.get_json()


def load():
    import duckdb
    require(hashlib.sha256(CSV.read_bytes()).hexdigest() == SHA256, "Изменился исходный журнал")
    with duckdb.connect("trips.duckdb") as db:
        db.read_csv(str(CSV), header=True, all_varchar=True).create_view("journal")
        db.execute((ROOT / "sql/local.sql").read_text(encoding="utf-8"))
        totals = db.execute("SELECT COUNT(*), COUNT(DISTINCT trip_id), SUM(fare) FROM (" +
                            SQL + ") AS trips").fetchone()
        require(totals == (547, 547, D("340477.11")), "Ошибка локальной витрины")


def init_superset(folder):
    # Не используем конфигурацию, пароль или базу метаданных существующего Superset.
    config = folder / "local_config.py"
    config.write_text(
        'import os\n'
        'SQLALCHEMY_DATABASE_URI = "sqlite:///" + os.path.join(os.environ["SUPERSET_HOME"], "meta.db")\n'
        'SESSION_COOKIE_NAME = "team24_local_session"\n'
        'SESSION_COOKIE_SAMESITE = "Strict"\n'
        'FILTER_STATE_CACHE_CONFIG = {"CACHE_TYPE":"SimpleCache", "CACHE_DEFAULT_TIMEOUT":86400}\n'
        'EXPLORE_FORM_DATA_CACHE_CONFIG = {"CACHE_TYPE":"SimpleCache", "CACHE_DEFAULT_TIMEOUT":86400}\n'
        'LOG_LEVEL = "WARNING"\n'
        'WTF_CSRF_ENABLED = True\n', encoding="utf-8")
    os.environ.update(SUPERSET_HOME=str(folder), SUPERSET_CONFIG_PATH=str(config),
                      SUPERSET_SECRET_KEY=secrets.token_urlsafe(64),
                      FLASK_APP="superset", FLASK_DEBUG="0", FLASK_SKIP_DOTENV="1")
    for args in (["db", "upgrade"], ["init"]):
        print("superset", *args, flush=True)
        result = subprocess.run([str(Path(sys.executable).parent / "superset"), *args],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if result.returncode:
            raise RuntimeError(result.stdout[-3500:])
    from superset.app import create_app
    from superset import security_manager
    app = create_app()
    password = secrets.token_urlsafe(18)
    with app.app_context():
        user = security_manager.add_user("team24", "Team", "24", "team24@example.invalid",
                                         security_manager.find_role("Admin"), password)
        require(bool(user), "Не удалось создать временного пользователя")
    return app, password


def check_filters(api, ds):
    controls = [
        ("Юг", None, (119, "74907.70", "629.48", "13.12")),
        ("Юг", "Карта", (80, "47752.46", "596.91", "12.45")),
        (None, None, (547, "340477.11", "622.44", "12.89")),
    ]
    report = ["", "## Проверка значений фильтров через chart/data", "",
              "| Район | Оплата | Поездки | Выручка | Средний чек | Среднее, км |",
              "|---|---|---:|---:|---:|---:|"]
    for area, payment, expected in controls:
        ctx = json.loads(chart(7, ds)["query_context"])
        q = ctx["queries"][0]
        q.update(columns=[], orderby=[], filters=[
            {"col": field, "op": "IN", "val": [value]}
            for field, value in [(AREA, area), (PAYMENT, payment)] if value])
        row = query(api, ctx)[0]
        actual = tuple(rounded(row[m["label"]]) for m in q["metrics"])
        require(actual == tuple(map(D, expected)), "Не совпали показатели после фильтра")
        report.append("| %s | %s | %d | %s | %s | %s |" %
                      (area or "Все", payment or "Все", *actual))
        print(report[-1])
    with (OUT / api.protocol).open("a", encoding="utf-8") as file:
        file.write("\n".join(report) + "\n")


def check_bundle(data):
    import yaml
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        require(archive.testzip() is None, "Ошибка чтения экспорта")
        contents = [n for n in archive.namelist() if n.endswith(".yaml")]
        for kind, count in (("charts", 8), ("dashboards", 1), ("datasets", 1), ("databases", 1)):
            require(sum(("/" + kind + "/") in n for n in contents) == count,
                    "Проверьте экспорт " + kind)
        def part(name):
            return yaml.safe_load(archive.read(next(n for n in contents if "/" + name + "/" in n)))
        db, ds, board = part("databases"), part("datasets"), part("dashboards")
        require(db["sqlalchemy_uri"] == "duckdb:///trips.duckdb", "Проверьте подключение в ZIP")
        require(ds["database_uuid"] == db["uuid"] and ds["table_name"] == TABLE
                and same_sql(ds["sql"]), "В архиве другой датасет")
        require(board["dashboard_title"] == DEFAULT_TITLE and board["published"] is False,
                "Ожидался черновик команды")
        refs = {v["meta"]["uuid"] for v in board["position"].values()
                if isinstance(v, dict) and v.get("type") == "CHART"}
        charts = [yaml.safe_load(archive.read(n)) for n in contents if "/charts/" in n]
        require(len(refs) == 8 and refs == {c["uuid"] for c in charts}
                and all(c["dataset_uuid"] == ds["uuid"] for c in charts), "Проверьте связи графиков")


def export(api, did):
    data = api.call("GET", "dashboard/export/?q=!(%d)" % did)
    check_bundle(data)
    ARCHIVE.write_bytes(data)
    print("Экспорт локального дашборда", ARCHIVE)


def restore(api):
    data = ARCHIVE.read_bytes()
    check_bundle(data)
    api.prepare_post()
    response = api.client.post("/api/v1/dashboard/import/", headers=api.headers,
                               data={"formData": (io.BytesIO(data), ARCHIVE.name),
                                     "overwrite": "false"}, content_type="multipart/form-data")
    require(response.status_code in (200, 201), f"Ошибка импорта HTTP {response.status_code}")
    boards = api.search("dashboard", "dashboard_title", DEFAULT_TITLE)
    datasets = api.search("dataset", "table_name", TABLE)
    require(len(boards) == len(datasets) == 1, "Не найдены объекты team24 после импорта")
    did, ds = int(boards[0]["id"]), int(datasets[0]["id"])
    api.protocol = "restore-local.md"
    api.environment += f" Импорт из {ARCHIVE.name} в новый экземпляр. HTTP {response.status_code}."
    verify(api, did)
    check_filters(api, ds)
    return did


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", action="store_true")
    parser.add_argument("--restore", action="store_true")
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    origin = Path.cwd()
    with tempfile.TemporaryDirectory(prefix="team24-superset-") as tmp:
        folder = Path(tmp).resolve()
        os.chdir(folder)
        try:
            load()
            app, password = init_superset(folder)
            api = LocalApi(app, password)
            if args.restore:
                did = restore(api)
            else:
                db = api.call("POST", "database/", {
                    "database_name": "team24_local", "sqlalchemy_uri": "duckdb:///trips.duckdb",
                    "expose_in_sqllab": True, "allow_dml": False,
                    "extra": dump({"engine_params": {"connect_args": {
                        "read_only": True, "config": {"enable_external_access": "false"}}}})})
                did, ds = create(api, DEFAULT_TITLE, db["id"], confirm=False)
                check_filters(api, ds)
                export(api, did)
            if args.serve:
                from werkzeug.serving import make_server
                with make_server("127.0.0.1", 0, app, threaded=True) as server:
                    print(f"\nhttp://127.0.0.1:{server.server_port}/superset/dashboard/{did}/")
                    print("Временная учётная запись team24. Пароль на этот запуск", password)
                    print("Остановка сервера — Ctrl+C", flush=True)
                    server.serve_forever()
        finally:
            os.chdir(origin)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Локальный Superset остановлен.")
