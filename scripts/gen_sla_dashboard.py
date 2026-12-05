"""Generate argocd/dev/manifests/sla/dashboard-sla.yaml (run from anywhere:
`python3 scripts/gen_sla_dashboard.py`): a ConfigMap holding
the "Uptime & SLA" Grafana dashboard (picked up by the Grafana sidecar via
the grafana_dashboard label)."""
import json
import pathlib

SLA = {"type": "prometheus", "uid": "prometheus-sla"}
MAIN = {"type": "prometheus", "uid": "prometheus"}
F = 'service=~"$service",tier=~"$tier"'
AVAIL = f'avg_over_time(probe_success{{{F}}}[$__range])'
ALLUP = f'avg_over_time(min(probe_success{{{F}}})[$__range:1m])'
TARGET = '($sla_target / 100)'

_id = 0


def pid():
    global _id
    _id += 1
    return _id


def target(expr, ref="A", legend="", instant=False, fmt="time_series"):
    t = {"refId": ref, "expr": expr, "legendFormat": legend, "range": not instant, "instant": instant, "format": fmt}
    return t


def thresholds(*steps):
    return {"mode": "absolute", "steps": [{"color": c, "value": v} for c, v in steps]}


PCT_STEPS = thresholds(("red", None), ("orange", 99), ("green", 99.9))


def stat(title, expr, x, y, w, h=4, unit="percent", decimals=3, steps=PCT_STEPS, mappings=None, ds=SLA, desc=""):
    return {
        "id": pid(), "type": "stat", "title": title, "description": desc, "datasource": ds,
        "gridPos": {"x": x, "y": y, "w": w, "h": h},
        "targets": [target(expr, instant=True)],
        "fieldConfig": {"defaults": {"unit": unit, "decimals": decimals, "thresholds": steps,
                                     "color": {"mode": "thresholds"}, "mappings": mappings or []}, "overrides": []},
        "options": {"reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
                    "colorMode": "background", "graphMode": "none", "textMode": "value", "justifyMode": "center"},
    }


def row(title, y):
    return {"id": pid(), "type": "row", "title": title, "collapsed": False, "gridPos": {"x": 0, "y": y, "w": 24, "h": 1}, "panels": []}


panels = []
y = 0
panels.append(row("Overview - selected time range", y)); y += 1
panels += [
    stat("Availability", f"100 * avg({AVAIL})", 0, y, 5,
         desc="Average availability of the selected services over the dashboard time range."),
    stat("SLA ($sla_target%)", f"avg({AVAIL}) >= bool {TARGET}", 5, y, 4, unit="none", decimals=0,
         steps=thresholds(("red", None), ("green", 1)),
         mappings=[{"type": "value", "options": {"0": {"text": "MISSED", "color": "red"}, "1": {"text": "MET", "color": "green"}}}],
         desc="Whether average availability meets the SLA target (pick the target at the top)."),
    stat("Everything up", f"100 * {ALLUP}", 9, y, 5,
         desc="Total uptime: share of the time range in which every selected service was up at once."),
    stat("Error budget left", f"100 * (1 - (1 - avg({AVAIL})) / (1 - {TARGET}))", 14, y, 5, decimals=1,
         steps=thresholds(("red", None), ("orange", 0), ("yellow", 25), ("green", 50)),
         desc="How much of the downtime the SLA target allows is still unused. Below 0 = SLA breached."),
    stat("Downtime (any service)", f"(1 - {ALLUP}) * $__range_s / 60", 19, y, 5, unit="m", decimals=0,
         steps=thresholds(("green", None), ("orange", 1), ("red", 60)),
         desc="Minutes in which at least one selected service was down."),
]
y += 4
for i, win in enumerate(["24h", "7d", "30d"]):
    panels.append(stat(f"Availability - last {win}", f"100 * avg(avg_over_time(probe_success{{{F}}}[{win}]))", i * 8, y, 8, h=3))
y += 3

panels.append(row("Per service", y)); y += 1
tbl_targets = [
    target(f"100 * avg by (service, tier) ({AVAIL})", "A", instant=True, fmt="table"),
    target(f"100 * avg by (service, tier) (avg_over_time(probe_success{{{F}}}[24h]))", "B", instant=True, fmt="table"),
    target(f"100 * avg by (service, tier) (avg_over_time(probe_success{{{F}}}[7d]))", "C", instant=True, fmt="table"),
    target(f"100 * avg by (service, tier) (avg_over_time(probe_success{{{F}}}[30d]))", "D", instant=True, fmt="table"),
    target(f"(1 - avg by (service, tier) ({AVAIL})) * $__range_s / 60", "E", instant=True, fmt="table"),
    target(f"100 * (1 - (1 - avg by (service, tier) ({AVAIL})) / (1 - {TARGET}))", "F", instant=True, fmt="table"),
    target(f"min by (service, tier) (probe_success{{{F}}})", "G", instant=True, fmt="table"),
]


def ov(name, props):
    return {"matcher": {"id": "byName", "options": name}, "properties": props}


pct_cell = [{"id": "unit", "value": "percent"}, {"id": "decimals", "value": 3},
            {"id": "custom.cellOptions", "value": {"type": "color-text"}}, {"id": "thresholds", "value": PCT_STEPS}]
panels.append({
    "id": pid(), "type": "table", "title": "Availability by service", "datasource": SLA,
    "gridPos": {"x": 0, "y": y, "w": 24, "h": 13}, "targets": tbl_targets,
    "transformations": [
        {"id": "merge", "options": {}},
        {"id": "organize", "options": {
            "excludeByName": {"Time": True},
            "indexByName": {"service": 0, "tier": 1, "Value #G": 2, "Value #A": 3, "Value #B": 4, "Value #C": 5,
                            "Value #D": 6, "Value #E": 7, "Value #F": 8},
            "renameByName": {"service": "Service", "tier": "Tier", "Value #G": "Now", "Value #A": "Range",
                             "Value #B": "24h", "Value #C": "7d", "Value #D": "30d",
                             "Value #E": "Downtime (min)", "Value #F": "Budget left"}}},
        {"id": "sortBy", "options": {"sort": [{"field": "Range", "desc": False}]}},
    ],
    "fieldConfig": {"defaults": {"custom": {"align": "auto"}}, "overrides": [
        ov("Range", pct_cell), ov("24h", pct_cell), ov("7d", pct_cell), ov("30d", pct_cell),
        ov("Downtime (min)", [{"id": "unit", "value": "m"}, {"id": "decimals", "value": 0}]),
        ov("Budget left", [{"id": "unit", "value": "percent"}, {"id": "decimals", "value": 1},
                           {"id": "custom.cellOptions", "value": {"type": "color-background"}},
                           {"id": "thresholds", "value": thresholds(("red", None), ("orange", 0), ("yellow", 25), ("green", 50))}]),
        ov("Now", [{"id": "mappings", "value": [{"type": "value", "options": {
            "0": {"text": "DOWN", "color": "red"}, "1": {"text": "UP", "color": "green"}}}]},
            {"id": "custom.cellOptions", "value": {"type": "color-background"}}]),
    ]},
    "options": {"showHeader": True, "cellHeight": "sm"},
})
y += 13

panels.append({
    "id": pid(), "type": "state-timeline", "title": "Up / down", "datasource": SLA,
    "gridPos": {"x": 0, "y": y, "w": 24, "h": 14},
    "targets": [target(f"min by (service) (probe_success{{{F}}})", legend="{{service}}")],
    "fieldConfig": {"defaults": {"color": {"mode": "thresholds"}, "thresholds": thresholds(("red", None), ("green", 1)),
                                 "mappings": [{"type": "value", "options": {"0": {"text": "down", "color": "red"},
                                                                             "1": {"text": "up", "color": "green"}}}],
                                 "custom": {"fillOpacity": 80, "lineWidth": 0}}, "overrides": []},
    "options": {"showValue": "never", "mergeValues": True, "rowHeight": 0.8, "legend": {"showLegend": False}},
})
y += 14

panels.append({
    "id": pid(), "type": "timeseries", "title": "Probe latency", "datasource": SLA,
    "gridPos": {"x": 0, "y": y, "w": 14, "h": 9},
    "targets": [target(f"max by (service) (probe_duration_seconds{{{F}}})", legend="{{service}}")],
    "fieldConfig": {"defaults": {"unit": "s", "custom": {"lineWidth": 1, "fillOpacity": 0}}, "overrides": []},
    "options": {"legend": {"displayMode": "table", "placement": "right", "calcs": ["mean", "max"]}, "tooltip": {"mode": "multi"}},
})
panels.append({
    "id": pid(), "type": "bargauge", "title": "TLS certificate expiry", "datasource": SLA,
    "description": "Days until the certificate served on the ingress probes expires (cert-manager renews at 30 days).",
    "gridPos": {"x": 14, "y": y, "w": 10, "h": 9},
    "targets": [target(f"(min by (service) (probe_ssl_earliest_cert_expiry{{{F}}}) - time()) / 86400", legend="{{service}}", instant=True)],
    "fieldConfig": {"defaults": {"unit": "d", "decimals": 0, "min": 0, "max": 90,
                                 "thresholds": thresholds(("red", None), ("orange", 14), ("green", 30))}, "overrides": []},
    "options": {"orientation": "horizontal", "displayMode": "gradient", "reduceOptions": {"calcs": ["lastNotNull"]}},
})
y += 9

panels.append(row("Infrastructure uptime (since last boot)", y)); y += 1
panels.append({
    "id": pid(), "type": "bargauge", "title": "Talos nodes", "datasource": MAIN,
    "gridPos": {"x": 0, "y": y, "w": 12, "h": 8},
    "targets": [target("(time() - node_boot_time_seconds) * on (instance) group_left (nodename) node_uname_info",
                       legend="{{nodename}}", instant=True)],
    "fieldConfig": {"defaults": {"unit": "dtdurations", "min": 0, "color": {"mode": "fixed", "fixedColor": "blue"}}, "overrides": []},
    "options": {"orientation": "horizontal", "displayMode": "basic", "reduceOptions": {"calcs": ["lastNotNull"]}},
})
panels.append({
    "id": pid(), "type": "bargauge", "title": "Proxmox hosts", "datasource": MAIN,
    "gridPos": {"x": 12, "y": y, "w": 12, "h": 8},
    "targets": [target('pve_uptime_seconds{id=~"node/.*"}', legend="{{id}}", instant=True)],
    "fieldConfig": {"defaults": {"unit": "dtdurations", "min": 0, "color": {"mode": "fixed", "fixedColor": "blue"}}, "overrides": []},
    "options": {"orientation": "horizontal", "displayMode": "basic", "reduceOptions": {"calcs": ["lastNotNull"]}},
})


def var_query(name, label, query, include_all=True):
    return {"name": name, "label": label, "type": "query", "datasource": SLA,
            "query": {"query": query, "refId": "v"}, "definition": query, "refresh": 2,
            "multi": True, "includeAll": include_all, "allValue": ".*",
            "current": {"selected": True, "text": ["All"], "value": ["$__all"]}, "sort": 1}


dashboard = {
    "uid": "nikflix-sla", "title": "Uptime & SLA", "tags": ["sla", "uptime", "nikflix"],
    "timezone": "browser", "schemaVersion": 39, "version": 1, "editable": True, "graphTooltip": 1,
    "time": {"from": "now-30d", "to": "now"}, "refresh": "1m",
    "description": "Availability and SLA from blackbox probes (one per minute), kept 400 days by the SLA Prometheus.",
    "templating": {"list": [
        {"name": "sla_target", "label": "SLA target (%)", "type": "custom",
         "query": "99,99.5,99.9,99.95,99.99", "current": {"selected": True, "text": "99.9", "value": "99.9"},
         "options": [{"text": v, "value": v, "selected": v == "99.9"} for v in ["99", "99.5", "99.9", "99.95", "99.99"]]},
        var_query("tier", "Tier", "label_values(probe_success, tier)"),
        var_query("service", "Service", 'label_values(probe_success{tier=~"$tier"}, service)'),
    ]},
    "panels": panels,
}

js = json.dumps(dashboard, indent=2)
indented = "\n".join("    " + l for l in js.splitlines())
out = f"""# "Uptime & SLA" Grafana dashboard, generated - edit the generator, not
# the JSON by hand. Loaded by the Grafana sidecar (grafana_dashboard label,
# any namespace). Probe data comes from the SLA Prometheus
# (datasource uid prometheus-sla); infrastructure uptime from the main one.
apiVersion: v1
kind: ConfigMap
metadata:
  name: grafana-dashboard-sla
  namespace: monitoring
  labels:
    grafana_dashboard: "1"
data:
  uptime-sla.json: |
{indented}
"""
(pathlib.Path(__file__).resolve().parent.parent / "argocd/dev/manifests/sla/dashboard-sla.yaml").write_text(out)
print(len(panels), "panels,", len(js), "bytes")
