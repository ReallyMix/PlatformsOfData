"""Декларативное описание восьми графиков и сетки Superset."""
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]
SQL = (ROOT / "sql" / "dataset.sql").read_text(encoding="utf-8").strip().rstrip(";")
TABLE = "team24_taxi_trips"
DEFAULT_TITLE = "team24_taxi_dashboard"
DAY, AREA, PAYMENT = "Дата", "district_ru", "payment_ru"
COUNT, REVENUE, AVG, KM = "Поездки", "Выручка", "Средний чек", "Среднее, км"
EXPRESSIONS = {COUNT: "COUNT(*)", REVENUE: "SUM(fare)",
               AVG: "AVG(fare)", KM: "AVG(distance_km)"}
# Название, тип в Superset, измерение, метрики, ширина из 12 ячеек, высота.
SPECS = [
    (COUNT, "big_number_total", None, [COUNT], 3, 18),
    (REVENUE, "big_number_total", None, [REVENUE], 3, 18),
    (AVG, "big_number_total", None, [AVG], 3, 18),
    ("Средняя дистанция, км", "big_number_total", None, [KM], 3, 18),
    ("Выручка по дням", "echarts_timeseries_line", DAY, [REVENUE], 6, 39),
    ("Выручка по районам", "echarts_timeseries_bar", AREA, [REVENUE], 6, 39),
    ("Поездки по способу оплаты", "pie", PAYMENT, [COUNT], 4, 38),
    ("Итоги по дням", "table", DAY, [COUNT, REVENUE, AVG, KM], 8, 38),
]
ROWS = ((0, 1, 2, 3), (4, 5), (6, 7))


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def metric(label):
    return dict(expressionType="SQL", sqlExpression=EXPRESSIONS[label],
                label=label, hasCustomLabel=True,
                optionName="metric_team24_" + str(list(EXPRESSIONS).index(label)))


def chart(i, dataset_id, dashboard_id=None):
    title, viz, dim, labels, _, _ = SPECS[i]
    metrics = [metric(x) for x in labels]
    first = metrics[0]
    form = dict(datasource="%d__table" % dataset_id, viz_type=viz, adhoc_filters=[],
                time_range="No filter", row_limit=100, color_scheme="supersetColors")
    if viz == "big_number_total":
        form.update(metric=first, y_axis_format=",.0f" if i == 0 else ",.2f",
                    header_font_size=0.46)
    elif viz.startswith("echarts_"):
        line = dim == DAY
        form.update(metrics=metrics, groupby=[], x_axis=dim,
                    x_axis_force_categorical=True, show_legend=False,
                    x_axis_sort=DAY if line else REVENUE,
                    x_axis_sort_asc=True, sort_series_type="sum",
                    show_value=True, markerEnabled=line, markerSize=7,
                    orientation="vertical" if line else "horizontal",
                    y_axis_format=",.2f", rich_tooltip=True, truncateYAxis=line)
    elif viz == "pie":
        form.update(metric=first, groupby=[dim], donut=True, show_labels=True,
                    show_legend=True, legendOrientation="bottom", innerRadius=30,
                    labels_outside=False, outerRadius=86,
                    label_type="percent", percent_format=".1%", sort_by_metric=True)
    else:
        # По умолчанию Superset сортирует строки по первой метрике.
        by_date = dict(expressionType="SQL", sqlExpression="MIN(trip_date)",
                       label="День поездки", hasCustomLabel=True, optionName="metric_trip_day")
        form.update(query_mode="aggregate", metrics=metrics, groupby=[dim],
                    timeseries_limit_metric=by_date,
                    order_desc=False, show_cell_bars=False, page_length=0,
                    column_config={name: {"d3NumberFormat": ",.0f" if name == COUNT else ",.2f"}
                                   for name in labels})
    order = [[dim, True]] if dim == DAY else ([[first, False]] if dim else [])
    query = dict(columns=[dim] if dim else [], metrics=metrics, filters=[],
                 time_range="No filter", row_limit=100, orderby=order,
                 is_timeseries=False, extras={"where": "", "having": ""})
    ctx = dict(datasource={"id": dataset_id, "type": "table"}, queries=[query],
               form_data=form, result_format="json", result_type="full")
    payload = dict(slice_name="team24_%02d · %s" % (i+1, title), viz_type=viz,
                   datasource_id=dataset_id, datasource_type="table",
                   params=dump(form), query_context=dump(ctx))
    if dashboard_id:
        payload["dashboards"] = [dashboard_id]
    return payload


def dashboard(title, dataset_id, ids):
    root, grid, header = "ROOT_ID", "GRID_ID", "HEADER_ID"

    def node(key, kind, parents, meta):
        return dict(id=key, type=kind, parents=parents, children=[], meta=meta)

    pos = {"DASHBOARD_VERSION_KEY": "v2",
           root: node(root, "ROOT", [], {}),
           grid: node(grid, "GRID", [root], {}),
           header: node(header, "HEADER", [root], {"text": title})}
    pos[root]["children"] = [grid]
    for row_index, indexes in enumerate(ROWS):
        row = "ROW-team24-%d" % row_index
        pos[grid]["children"].append(row)
        pos[row] = node(row, "ROW", [root, grid], {"background": "BACKGROUND_TRANSPARENT"})
        for i in indexes:
            key = "CHART-%d" % ids[i]
            name, _, _, _, width, height = SPECS[i]
            short = {3: "В среднем, км", 6: "Способы оплаты"}.get(i, name)
            meta = dict(chartId=ids[i], width=width, height=height, sliceName=name,
                        sliceNameOverride=short)
            pos[row]["children"].append(key)
            pos[key] = node(key, "CHART", [root, grid, row], meta)
    filters = []
    for field, caption in [(AREA, "Район"), (PAYMENT, "Способ оплаты")]:
        filters.append(dict(
            id="NATIVE_FILTER-team24-" + field, name=caption, filterType="filter_select",
            type="NATIVE_FILTER", cascadeParentIds=[], description="",
            targets=[dict(datasetId=dataset_id, column={"name": field})],
            scope={"rootPath": [root], "excluded": []}, chartsInScope=ids, tabsInScope=[],
            controlValues=dict(multiSelect=True, enableEmptyFilter=False,
                               inverseSelection=False, searchAllOptions=False),
            defaultDataMask=dict(extraFormData={}, filterState={}, ownState={})))
    metadata = dict(positions=pos, native_filter_configuration=filters,
                    color_scheme="supersetColors", refresh_frequency=0,
                    cross_filters_enabled=False)
    return dict(dashboard_title=title, published=False,
                position_json=dump(pos), json_metadata=dump(metadata))
