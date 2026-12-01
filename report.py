"""Render an offline benchmark report from an event file."""
import argparse
import html
import json
import math
from pathlib import Path
from statistics import median


def render(source, target):
    events = []
    for line in source.read_text(encoding="utf-8").splitlines():
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            continue  # an in-progress append
    config = next((e for e in events if e["event"] == "run_started"), {})
    rows = [e for e in events if e["event"] == "case_finished"]
    turns = [e for e in events if e["event"] == "turn_scored"]
    responses = [e for e in events if e["event"] == "response"]
    complete = any(e["event"] == "run_finished" for e in events)
    case_ids = config.get("cases", ("C01","C02","I01","I02","U01","U02"))
    total = len(config.get("models", [])) * config.get("repeats", 0) * len(case_ids)
    esc = lambda x: html.escape(str(x))
    axes = {"coding":"写代码","instruction":"指令跟随","understanding":"理解"}
    parts = ['<!doctype html><meta charset="utf-8"><title>LLM Eval Lab</title>',
             '' if complete else '<meta http-equiv="refresh" content="3">',
             """<style>body{font:16px system-ui;margin:2rem auto;padding:0 1rem;max-width:1100px;color:#152641}
             table{border-collapse:collapse;width:100%}th,td{padding:.55rem;border-bottom:1px solid #cbd5e1;text-align:left}
             pre{white-space:pre-wrap;overflow-wrap:anywhere}meter{width:10rem}summary{cursor:pointer}
             .pass{background:#dcfce7}.fail{background:#fee2e2}.other{background:#f1f5f9}</style>""",
             '<h1>LLM Eval Lab</h1>',
             '<p><strong>模拟演示，非实测。</strong></p>' if config.get("demo") else '',
             f'<p>完成 {len(rows)} / {total} 题次 · {"已结束" if complete else "运行中"}</p>',
             '<h2>能力对比</h2><table><tr><th>模型</th><th>能力</th><th>通过 / 可判</th><th>可判 / 已完成</th><th>轮次范围</th><th>请求 P50 / P95</th></tr>']
    for model in config.get("models", []):
        for axis, label in axes.items():
            selected = [r for r in rows if r["model"] == model and r["axis"] == axis]
            judged = [r for r in selected if r["status"] in {"pass", "fail"}]
            p = sum(r["status"] == "pass" for r in judged)
            rates = []
            for i in sorted({r["repeat"] for r in judged}):
                same = [r for r in judged if r["repeat"] == i]
                rates.append(sum(r["status"] == "pass" for r in same)/len(same))
            span = f"{min(rates):.0%}–{max(rates):.0%}" if rates else "—"
            lats = sorted(r["latency_ms"] for r in responses if r["model"] == model and r["axis"] == axis and r["answer"] is not None)
            lat = f"{median(lats):.1f} / {lats[math.ceil(.95*len(lats))-1]:.1f} ms (n={len(lats)})" if lats and not config.get("demo") else "—"
            bar = f' <meter min="0" max="1" value="{p/len(judged)}"></meter>' if judged else ''
            parts.append(f"<tr><td>{esc(model)}</td><td>{label}</td><td>{p}/{len(judged)}{bar}</td><td>{len(judged)}/{len(selected)}</td><td>{span}</td><td>{lat}</td></tr>")
    parts += ['</table><h2>逐题热力表</h2><table><tr><th>模型 / 轮次</th>',
              *[f"<th>{esc(k)}</th>" for k in case_ids], '</tr>']
    for model in config.get("models", []):
        for repeat in range(1, config.get("repeats",0)+1):
            parts.append(f"<tr><td>{esc(model)} / {repeat}</td>")
            seen = {r["case"]:r["status"] for r in rows if r["model"] == model and r["repeat"] == repeat}
            for k in case_ids:
                status = seen.get(k,"pending")
                cls = status if status in ("pass","fail") else "other"
                parts.append(f'<td class="{cls}">{esc(status)}</td>')
            parts.append('</tr>')
    parts.append('</table><h2>逐轮明细</h2>')
    lookup = {(e["model"],e["repeat"],e["case"],e["turn"]):e for e in turns}
    for e in responses:
        k = (e["model"],e["repeat"],e["case"],e["turn"])
        judge = lookup.get(k, {})
        parts.append(f'<details><summary>{esc(" / ".join(map(str,k)))} | {esc(judge.get("status",e["status"]))}</summary>'
                     f'<pre>{esc(json.dumps({"checks":judge.get("checks"),"usage":e["usage"],"answer":e["answer"],"latency_ms":e["latency_ms"]},ensure_ascii=False,indent=2))}</pre></details>')
    tmp = target.with_suffix(".tmp")
    tmp.write_text("".join(parts),encoding="utf-8")
    tmp.replace(target)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("events",type=Path)
    p.add_argument("html",type=Path)
    a = p.parse_args()
    render(a.events,a.html)
