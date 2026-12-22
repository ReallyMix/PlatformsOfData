"""Независимая сверка с журналом ДЗ №5/6. Только стандартная библиотека."""
import csv
from collections import defaultdict
from datetime import datetime
from decimal import Decimal as D, ROUND_HALF_UP
import hashlib
from pathlib import Path
import sys

SHA256 = "a531b7dbd619605ae9aa298bdc7dc693fb29954f9a32d96b52f26fc3a231967b"
DISTRICTS = {"South": "Юг", "West": "Запад", "East": "Восток",
             "North": "Север", "Center": "Центр"}
DAYS = {  # число поездок, выручка, средняя длина поездки
    "2026-11-03": (101, "62862.15", "12.90"),
    "2026-11-04": (108, "67537.00", "13.06"),
    "2026-11-05": (123, "76506.85", "12.89"),
    "2026-11-06": (112, "68299.93", "12.63"),
    "2026-11-07": (103, "65271.18", "13.00"),
}
AREAS = {"Юг": (119, "74907.70"), "Запад": (115, "71679.86"),
         "Восток": (107, "66350.76"), "Север": (102, "65424.33"),
         "Центр": (104, "62114.46")}
PAY = {"Карта": (368, "222696.83"), "Наличные": (179, "117780.28")}


def require(condition, msg):
    if not condition:
        raise ValueError(msg)


def rounded(x, places="0.01"):
    return D(str(x)).quantize(D(places), rounding=ROUND_HALF_UP)


def cleaned(path):
    ids, trips = set(), []
    with path.open(encoding="utf-8-sig", newline="") as src:
        for record in csv.DictReader(src):
            ident = int(record["trip_id"])
            require(ident not in ids, "Дубликат trip_id %s" % ident)
            ids.add(ident)
            stamp = record["pickup_time"].strip()
            fare = record["fare"].strip().lower()
            km = D(record["distance_km"].strip().replace(",", ".") or "0")
            if not stamp or fare in ("", "n/a") or km <= 0:
                continue
            day = datetime.fromisoformat(stamp).date().isoformat()
            district = DISTRICTS[record["district"].strip().title()]
            payment = {"card": "Карта", "cash": "Наличные"}[record["payment_type"].strip().lower()]
            trips.append((day, district, payment, D(fare), km))
    return len(ids), trips


def stats(group):
    n = len(group)
    total = sum(t[3] for t in group)
    km = sum(t[4] for t in group)
    cards = sum(t[2] == "Карта" for t in group)
    return (n, rounded(total), rounded(total/n), rounded(km/n), rounded(D(100)*cards/n, "0.1"))


def check(path):
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    count, trips = cleaned(path)
    print("# Локальная сверка team24 по trips.csv")
    print("\nSHA-256 `%s`" % digest)
    print("\nРазмер файла %d байт. Уникальных поездок %d. Включено %d, исключено %d."
          % (path.stat().st_size, count, len(trips), count-len(trips)))
    require((count, len(trips)) == (564, 547), "Число строк отличается от ДЗ №6")
    require(stats(trips) == (547, D("340477.11"), D("622.44"), D("12.89"), D("67.3")),
            "Проверьте итоги")
    for idx, (title, reference) in enumerate([("Дата", DAYS), ("Район", AREAS), ("Оплата", PAY)]):
        groups = defaultdict(list)
        for t in trips:
            groups[t[idx]].append(t)
        require(groups.keys() == reference.keys(), "Изменились группы по полю " + title)
        print("\n| %s | Поездки | Выручка | Средний чек | Среднее, км | Картой, %% |" % title)
        print("|---|---:|---:|---:|---:|---:|")
        for key, ref in reference.items():
            n, total, avg, km, card = stats(groups[key])
            require((n, total) == (ref[0], D(ref[1])), "Расхождение для " + key)
            if idx == 0:
                require(km == D(ref[2]), "Расхождение по расстоянию за " + key)
            print("| %s | %s | %s | %s | %s | %s |" % (key, n, total, avg, km, card))
        print("| **Итого** | %s | %s | %s | %s | %s |" % stats(trips))
    print("\nКонтрольные показатели совпали с расчётом по данным ДЗ №6.")
    if digest != SHA256:
        print("\nВнимание! Байты CSV отличаются от исходной версии. Проверьте окончания строк.")


if __name__ == "__main__":
    try:
        check(Path(sys.argv[1]))
    except (OSError, ValueError, KeyError, ArithmeticError, IndexError) as err:
        sys.exit("Не удалось сверить CSV: %s" % err)
