#!/usr/bin/env bash
set -eo pipefail
cd -- "$(dirname -- "$0")"

die() { echo "$*" >&2; exit 1; }
[[ $(id -un) == team24 ]] || die "Подключитесь к учебному серверу под именем team24."
if ! command -v psql >/dev/null; then
    source /usr/cloudberry-db/cloudberry-env.sh
fi
set -u

prefix=team24
if [[ -n ${MAIL_LOCAL:-} ]]; then
    [[ $MAIL_LOCAL =~ ^[a-z0-9][a-z0-9._+-]*$ ]] || die "Проверьте часть университетской почты до @."
    prefix="team24_${MAIL_LOCAL}"
fi
(( ${#prefix} + 10 <= 63 )) || die "Имя таблицы превысит лимит в 63 байта."

src=${TRIPS_CSV:-../homework5/data/trips.csv}
[[ -r "$src" ]] || die "Не найден CSV из ДЗ №5: $src"
gpdir=/srv/gpfdist/team24
[[ -d "$gpdir" && -w "$gpdir" ]] || die "Нет доступа на запись в $gpdir."
host=${GPFDIST_HOST:-$(hostname -f)}
[[ $host =~ ^[a-zA-Z0-9][a-zA-Z0-9.-]*$ ]] || die "Укажите имя или IPv4-адрес gpfdist в GPFDIST_HOST."

# При одновременном старте из двух каталогов таблицы с одним префиксом общие.
exec 9>"$HOME/.hw6-${prefix}.lock"
flock -n 9 || die "Уже идёт загрузка с префиксом $prefix."

db=(psql -X -w -U team24 -d idp -v ON_ERROR_STOP=1 -P pager=off)
if ! "${db[@]}" -qAtc 'SELECT 1' >/dev/null 2>&1; then
    # Имя координатора из условия, доступно после входа по SSH.
    export PGHOST=team-05-nn
fi
identity=$("${db[@]}" -Atc "SELECT current_user || '/' || current_database()")
[[ $identity == team24/idp ]] || die "Ожидалось team24/idp, получено $identity."

mkdir -p results
csv=$(mktemp --suffix=.csv "$gpdir/${prefix}_hw6_XXXXXXXX")
trap 'rm -f -- "$csv"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
cp -- "$src" "$csv"
chmod a+r "$csv"
# В опубликованном trips.csv одна запись занимает одну физическую строку.
header=$(head -n 1 "$csv")
[[ ${header%$'\r'} == 'trip_id,pickup_time,district,distance_km,fare,payment_type,rating' ]] || die "Неожиданный заголовок trips.csv."
rows=$(awk 'END {print NR-1}' "$csv")
bytes=$(stat -c %s "$csv")
uri="gpfdist://$host:8081/team24/${csv##*/}"
log=$(mktemp "results/${prefix}.XXXXXXXX")
echo "Журнал запуска: $log" >&2

{
    echo "# ДЗ №6 · отчёт $prefix"
    echo
    date -u '+Дата запуска: %Y-%m-%d %H:%M:%S UTC'
    echo
    echo '~~~text'
    echo "SSH: ssh team24@171.22.73.82"
    echo "CSV: $src ($bytes байт, $rows записей)"
    echo "LOCATION: $uri"
    "${db[@]}" -v prefix="$prefix" -v uri="$uri" -v file_rows="$rows" -f sql/homework6.sql || exit $?
    rm -- "$csv" || exit $?
    [[ ! -e "$csv" ]] || die "Файл остался в каталоге gpfdist."
    echo "Временный CSV удалён: $csv"
    echo '~~~'
} 2>&1 | tee "$log"
mv -- "$log" "results/${prefix}.md"
echo "Отчёт: results/${prefix}.md"
