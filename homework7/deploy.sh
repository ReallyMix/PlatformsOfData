#!/usr/bin/env bash
# По умолчанию работаем локально. Для записи в Superset нужна явная команда draft.
set -euo pipefail
cd -- "$(dirname -- "$0")"
case "${1:-offline}" in
  offline)
    python3 -B scripts/superset_hw7.py offline
    file=../homework6/trips.csv
    if [[ ! -r "$file" ]]; then file=data/trips.csv; fi
    python3 -B scripts/check_csv.py "${2:-$file}"
    ;;
  local|build-local|restore-local|check-export)
    # Отдельный экземпляр на loopback. Его пароль не связан с учётной записью student.
    interpreter="${LOCAL_PYTHON:-python3}"
    if ! "$interpreter" -c 'from importlib.metadata import version; assert version("apache-superset") == "6.1.0"; import duckdb, duckdb_engine' >/dev/null 2>&1; then
      echo "Нужна отдельная среда из scripts/local-requirements.txt. См. раздел «Локальная сборка» в README.md." >&2
      exit 2
    fi
    case "$1" in
      local) exec "$interpreter" -B -u scripts/local.py --serve ;;
      build-local) exec "$interpreter" -B -u scripts/local.py ;;
      restore-local) exec "$interpreter" -B -u scripts/local.py --restore --serve ;;
      check-export) exec "$interpreter" -B -u scripts/local.py --restore ;;
    esac
    ;;
  check-db)
    # Файлы SQL передаются на стандартный ввод psql, на SSH-сервере не сохраняются.
    mkdir -p results
    report=$(mktemp results/cluster-XXXXXXXX)
    echo "Локальный протокол: $report"
    {
      date -u '+%Y-%m-%d %H:%M:%S UTC'
      cat sql/check.sql sql/storage.sql | ssh -T team24@171.22.73.82 '
        set -e
        if ! command -v psql >/dev/null; then
          . /usr/cloudberry-db/cloudberry-env.sh
        fi
        export PGOPTIONS="-c default_transaction_read_only=on"
        if ! psql -X -w -U team24 -d idp -Atqc "SELECT 1" >/dev/null 2>&1; then
          export PGHOST=team-05-nn
        fi
        exec psql -X -w -U team24 -d idp -v ON_ERROR_STOP=1 -P pager=off -f -
      '
    } 2>&1 | tee "$report"
    ;;
  list|datasets|draft|verify|--help|-h)
    exec python3 -B scripts/superset_hw7.py "$@"
    ;;
  *) echo "Команды: offline [CSV], local, build-local, restore-local, check-export, check-db, list, datasets, draft [ID_БД], verify ID_ДАШБОРДА" >&2; exit 2 ;;
esac
