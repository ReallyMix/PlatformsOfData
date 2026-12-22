"""Создание черновика team24 через REST API Superset. Python 3.9+, без pip."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal as D, InvalidOperation
import getpass
import http.cookiejar
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

from charts import (AREA, AVG, COUNT, DAY, DEFAULT_TITLE, KM, PAYMENT, REVENUE,
                    ROOT, ROWS, SPECS, SQL, TABLE, chart, dashboard, dump)
from check_csv import AREAS, DAYS, PAY, require, rounded


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Api:
    def __init__(self):
        self.base = os.getenv("SUPERSET_URL", "http://127.0.0.1:18088").rstrip("/")
        url = urllib.parse.urlsplit(self.base)
        require(url.hostname and not url.username and not url.password and
                not url.query and not url.fragment and (url.scheme == "https" or
                (url.scheme == "http" and url.hostname in ("localhost", "127.0.0.1", "::1"))),
                "Используйте HTTPS или локальный порт SSH-туннеля.")
        self.client = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), NoRedirect(),
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.headers = {"Accept": "application/json", "Content-Type": "application/json",
                        "Referer": self.base + "/"}
        print("Superset • %s • student" % self.base)
        require(sys.stdin.isatty(), "Запустите из интерактивного терминала для скрытого ввода.")
        login = {"username": "student", "password": getpass.getpass("Пароль Superset: "),
                 "provider": "db", "refresh": False}
        token = self.call("POST", "security/login", login)["access_token"]
        self.headers["Authorization"] = "Bearer " + token

    def prepare_post(self):
        """Получаем CSRF в этой же сессии только перед запросами с телом."""
        if "X-CSRFToken" not in self.headers:
            token = self.call("GET", "security/csrf_token/").get("result")
            require(isinstance(token, str) and token.strip(), "Сервер не выдал CSRF-токен.")
            self.headers["X-CSRFToken"] = token

    def call(self, method, path, body=None):
        if method not in ("GET", "HEAD") and path != "security/login":
            self.prepare_post()
        data = dump(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(self.base + "/api/v1/" + path,
                                     data=data, method=method, headers=self.headers)
        try:
            with self.client.open(req, timeout=60) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            if e.code == 403 and path == "security/csrf_token/":
                raise ValueError(
                    "GET security/csrf_token/ • HTTP 403. Вход успешен, но Superset "
                    "отказал в выдаче CSRF-токена. Уточните у преподавателя право "
                    "student на получение CSRF-токена через API. Создание не запускалось."
                ) from None
            if e.code == 403 and path.startswith("database/?"):
                raise ValueError(
                    "GET database/ • HTTP 403. Вход успешен. Superset не разрешил "
                    "получить список подключений. Уточните у преподавателя доступ "
                    "student к списку подключений и ID подключения к idp."
                ) from None
            if e.code == 403 and path.startswith("dataset/?"):
                raise ValueError(
                    "GET dataset/ • HTTP 403. Superset отказал в чтении списка датасетов. "
                    "Проверьте Datasets в браузере или уточните доступ у преподавателя."
                ) from None
            hint = {401: "Проверьте вход или срок действия сессии.",
                    403: "Проверьте права student на эту операцию в Superset.",
                    404: "Проверьте адрес и версию API.",
                    422: "Проверьте поля и совместимость API."}.get(e.code, "")
            if path != "security/login":
                try:
                    msg = json.loads(e.read()).get("message", "")
                    hint += " " + str(msg)[:350]
                except (ValueError, AttributeError):
                    pass
            raise ValueError("%s %s • HTTP %d. %s" % (method, path.split("?")[0], e.code, hint)) from None

    def get(self, kind, ident):
        return self.call("GET", "%s/%d" % (kind, ident))["result"]

    def search(self, kind, column, value):
        # Имена перед поиском ограничены безопасным алфавитом.
        require(re.fullmatch(r"[a-zA-Z0-9_]+", value), "Недопустимое имя для поиска")
        q = "(filters:!((col:%s,opr:eq,value:'%s')),page_size:100)" % (column, value)
        items = self.call("GET", kind + "/?" + urllib.parse.urlencode({"q": q}))
        require(items.get("count", 0) <= len(items["result"]), "Слишком много совпадений")
        return [r for r in items["result"] if r[column] == value]

    def databases(self):
        result = {}
        for page in range(100):
            batch = self.call("GET", "database/?q=(page:%d,page_size:100)" % page)
            before = len(result)
            for record in batch["result"]:
                result[int(record["id"])] = record["database_name"]
            if len(result) >= batch.get("count", 0) or before == len(result):
                break
        require(result, "В списке Superset нет подключений. Проверьте датасеты команды: bash deploy.sh datasets")
        for number, name in sorted(result.items()):
            print("%d  %s" % (number, name))
        return result


def team_datasets(api):
    """Проверка доступных через API датасетов команды, без запросов к самой БД."""
    try:
        profile = api.call("GET", "me/")["result"]
    except ValueError as exc:
        if not any(code in str(exc) for code in ("HTTP 401", "HTTP 403", "HTTP 404")):
            raise
        print("Профиль API недоступен (%s)." % str(exc).split(".")[0])
        if "HTTP 401" in str(exc):
            raise ValueError("Superset не подтвердил сессию API. Проверьте Datasets в браузере.") from None
    else:
        require(not profile.get("is_anonymous") and profile.get("username") == "student",
                "API не подтвердил пользователя student. Проверьте вход в браузере.")
        print("Профиль API подтверждён: student.")
    found = {}
    incomplete = False
    for column, operator in (("table_name", "ct"), ("schema", "eq")):
        q = "(filters:!((col:%s,opr:%s,value:'team24')),page:0,page_size:100)" % (column, operator)
        try:
            batch = api.call("GET", "dataset/?" + urllib.parse.urlencode({"q": q}))
        except ValueError as exc:
            if not any(code in str(exc) for code in ("HTTP 400", "HTTP 422")):
                raise
            print("Сервер отклонил фильтр %s. Проверьте его в Datasets." % column)
            incomplete = True
            continue
        rows = batch["result"]
        if batch.get("count", len(rows)) > len(rows):
            incomplete = True
        for row in rows:
            name, schema = row["table_name"], row.get("schema") or ""
            if not (schema.lower() == "team24" or name.lower() == "team24"
                    or name.lower().startswith(("team24_", "team24.", "team24-"))):
                continue
            found[row["id"]] = (name, schema, (row.get("database") or {}).get("database_name"))
    if incomplete:
        print("Поиск неполный. Проверьте team24 в разделе Datasets в браузере.")
    if not found and not incomplete:
        print("Датасеты team24 не найдены среди доступных через API.")
        print("Проверьте Datasets в браузере. Если там тоже пусто, уточните доступ у преподавателя.")
    for ident, (name, schema, db) in sorted(found.items()):
        print("Датасет ID %s • %s • схема %s • подключение %s" %
              (ident, name, schema or "не указана", db or "не указано"))
    if found:
        print("Откройте найденный датасет в Datasets. Его ID не является ID подключения для draft.")
    return found


def same_sql(sql):
    return " ".join((sql or "").strip().rstrip(";").split()) == " ".join(SQL.split())


def dataset(api, dbid):
    matches = api.search("dataset", "table_name", TABLE)
    if matches:
        require(len(matches) == 1, "Найдено несколько одноимённых датасетов. Проверьте вручную.")
        ds = api.get("dataset", int(matches[0]["id"]))
        require(ds["database"]["id"] == dbid and ds.get("schema") == "team24"
                and same_sql(ds.get("sql")), "Имя датасета занято. Изменений нет.")
        print("Используем существующий датасет с тем же SQL, ID", ds["id"])
        return int(ds["id"])
    payload = dict(database=dbid, schema="team24", table_name=TABLE, sql=SQL)
    ident = int(api.call("POST", "dataset/", payload)["id"])
    print("Создан виртуальный датасет", TABLE, "ID", ident)
    return ident


def query(api, context):
    response = api.call("POST", "chart/data", dict(context, force=True))
    require(isinstance(response.get("result"), list) and response["result"],
            "Нет синхронного результата chart/data. Проверьте запрос вручную в SQL Lab.")
    result = response["result"][0]
    require(not result.get("error") and isinstance(result.get("data"), list),
            "Ошибка в запросе данных графика. Проверьте доступ в SQL Lab.")
    return result["data"]


def check_values(index, rows):
    """Сверяем каждую точку графиков с контрольными значениями, без фильтров."""
    dim = SPECS[index][2]
    if not dim:
        key = SPECS[index][3][0]
        expected = ["547", "340477.11", "622.44", "12.89"][index]
        require(len(rows) == 1 and rounded(rows[0][key]) == D(expected),
                "Не совпадает показатель " + key)
        return
    control = {DAY: DAYS, AREA: AREAS, PAYMENT: PAY}[dim]
    require(len(rows) == len(control) and {r[dim] for r in rows} == set(control),
            "Отличаются группы по полю " + dim)
    for row in rows:
        key = row[dim]
        ref = control[key]
        targets = {COUNT: ref[0], REVENUE: D(ref[1])}
        if index == 7:
            targets.update({AVG: rounded(D(ref[1])/ref[0]), KM: D(ref[2])})
        for label in SPECS[index][3]:
            require(rounded(row[label]) == targets[label], "Расхождение: %s • %s" % (key, label))


def preflight(api, ds):
    context = json.loads(chart(7, ds)["query_context"])
    q = context["queries"][0]
    q["columns"], q["orderby"] = [], []
    q["metrics"].append({"expressionType": "SQL", "sqlExpression": "COUNT(DISTINCT trip_id)",
                         "label": "unique_ids", "hasCustomLabel": True, "optionName": "metric_ids"})
    data = query(api, context)
    for i in range(4):
        check_values(i, data)
    require(int(data[0]["unique_ids"]) == 547, "Проверьте дубликаты trip_id после JOIN.")
    print("Проверены 547 уникальных поездок и четыре итоговые метрики.")


def verify(api, ident, expected_ids=None):
    info = api.get("dashboard", ident)
    require(info["dashboard_title"].startswith("team24_"), "Ожидался дашборд team24.")
    require(info.get("published") is False, "Проверьте статус дашборда. Ожидался Draft.")
    pos = json.loads(info["position_json"])
    meta = json.loads(info["json_metadata"])
    ids = [int(pos[key]["meta"]["chartId"]) for row in pos["GRID_ID"]["children"]
           for key in pos[row]["children"] if pos[key]["type"] == "CHART"]
    require(len(set(ids)) == len(ids) == len(SPECS), "Ожидалось восемь графиков.")
    require(not expected_ids or ids == expected_ids, "Не совпали ID диаграмм после сохранения.")
    filters = meta.get("native_filter_configuration", [])
    require(len(filters) == 2, "Проверьте два фильтра по инструкции.")
    url = "%s/superset/dashboard/%d/" % (api.base, ident)
    summary = ["# Проверка черновика " + info["dashboard_title"], "",
               getattr(api, "environment", "Superset через REST API"), "",
               datetime.now(timezone.utc).isoformat(timespec="seconds"),
               "", "Dashboard ID %d • Draft" % ident, ""]
    ds = None
    for i, cid in enumerate(ids):
        saved = api.get("chart", cid)
        if ds is None:
            ds = int(saved["datasource_id"])
            source = api.get("dataset", ds)
            require(source["table_name"] == TABLE and same_sql(source.get("sql")),
                    "Имя или SQL датасета отличаются от решения.")
            require({(t["datasetId"], t["column"]["name"]) for f in filters for t in f["targets"]}
                    == {(ds, AREA), (ds, PAYMENT)}, "Фильтры подключены к другим полям.")
            summary.append("Датасет %s, ID %d. Фильтры по району и способу оплаты." % (TABLE, ds))
        local = chart(i, ds)
        require(saved["datasource_id"] == ds and saved["viz_type"] == local["viz_type"],
                "Проверьте тип или источник диаграммы %d" % cid)
        form = json.loads(saved["params"])
        ref_form = json.loads(local["params"])
        require(all(form.get(k) == ref_form.get(k)
                    for k in ("metrics", "metric", "x_axis", "groupby", "adhoc_filters", "time_range")),
                "Параметры диаграммы %d отличаются от эталона" % cid)
        # Отправляем только локально определённые запросы.
        rows = query(api, json.loads(local["query_context"]))
        check_values(i, rows)
        print("OK •", cid, SPECS[i][0])
        summary.extend(["", "## %s • ID %d" % (SPECS[i][0], cid), "", "```json",
                        json.dumps(rows, indent=2, ensure_ascii=False), "```"])
    folder = ROOT / "results"
    folder.mkdir(exist_ok=True)
    file = folder / (getattr(api, "protocol", None) or ("superset-%d-%s.md" % (ident, datetime.now().strftime("%Y%m%d-%H%M%S-%f"))))
    file.write_text("\n".join(summary) + "\n", encoding="utf-8")
    print("Протокол:", file)
    if api.base:
        print("Откройте черновик и проверьте отображение:", url)


def create(api, title, dbid, *, confirm=True):
    require(re.fullmatch(r"team24_[a-zA-Z0-9_]{1,90}", title), "Нужно имя team24_...")
    existing = api.search("dashboard", "dashboard_title", title)
    require(not existing, "Дашборд с этим именем уже есть. Изменений нет. ID: "
            + ", ".join(str(item["id"]) for item in existing))
    if dbid is None:
        choices = api.databases()
        dbid = int(input("Введите ID подключения к idp из SQL Lab: "))
        require(dbid in choices, "Такого ID нет в списке.")
    require(dbid > 0, "ID должен быть положительным")
    print("Подключение ID %d. Датасет %s, 8 диаграмм и черновик %s." % (dbid, TABLE, title))
    api.prepare_post()
    if confirm:
        require(input("Для создания в Superset введите team24: ").strip() == "team24", "Отменено.")
    ds = dataset(api, dbid)
    preflight(api, ds)
    did = int(api.call("POST", "dashboard/", {"dashboard_title": title, "published": False})["id"])
    print("Создан черновик ID", did, "•", api.base + "/superset/dashboard/%d/" % did)
    ids = []
    for i in range(len(SPECS)):
        cid = int(api.call("POST", "chart/", chart(i, ds, did))["id"])
        print("Создан график ID", cid, "•", SPECS[i][0])
        ids.append(cid)
    # Единственный PUT относится к дашборду, только что созданному этим же запуском.
    api.call("PUT", "dashboard/%d" % did, dashboard(title, ds, ids))
    verify(api, did, ids)
    return did, ds


def offline(title):
    ids = list(range(1, len(SPECS) + 1))
    demo = dashboard(title, 1, ids)
    require(demo["published"] is False, "Проверьте статус черновика")
    pos = json.loads(demo["position_json"])
    require(len(pos["GRID_ID"]["children"]) == len(ROWS), "Ошибка сетки")
    for row in pos["GRID_ID"]["children"]:
        require(sum(pos[k]["meta"]["width"] for k in pos[row]["children"]) == 12, "Ошибка ширины")
    for i, spec in enumerate(SPECS):
        payload = chart(i, 1, 1)
        ctx = json.loads(payload["query_context"])
        require(ctx["form_data"] == json.loads(payload["params"]), "Ошибка параметров")
        print("%d. %s • %s" % (i+1, spec[0], spec[1]))
    print("План проверен локально • %s • %s • 2 фильтра. Запросов к серверу нет." % (title, TABLE))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["offline", "list", "datasets", "draft", "verify"])
    parser.add_argument("id", type=int, nargs="?", help="ID подключения для draft или дашборда для verify")
    parser.add_argument("--title", default=DEFAULT_TITLE, help="имя дашборда с префиксом team24_")
    args = parser.parse_args()
    if args.action == "offline":
        offline(args.title)
    elif args.action == "list":
        Api().databases()
    elif args.action == "datasets":
        team_datasets(Api())
    elif args.action == "draft":
        create(Api(), args.title, args.id)
    else:
        require(args.id and args.id > 0, "Укажите ID дашборда")
        verify(Api(), args.id)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, TypeError, KeyError, IndexError, OSError, InvalidOperation, EOFError) as err:
        sys.exit("Остановлено: %s" % err)
    except KeyboardInterrupt:
        sys.exit("Остановлено пользователем.")
