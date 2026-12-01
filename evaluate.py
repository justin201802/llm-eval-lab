"""Repeatable local benchmark runner. No model calls unless an endpoint is supplied."""
import argparse
import json
import os
import subprocess
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
AXES = ("coding", "instruction", "understanding")

DEMO = {
    "I01": ['{"title":"发布检查","steps":["检查测试","确认版本"]}'],
    "I02": ["需检查测试\n需确认发布版本\n需准备回滚", "需检查测试\n需准备回滚"],
    "U01": ['{"day":"周四","time":"15:00","evidence":[1,2]}'],
    "U02": ['{"approval":"pending","forwarded":"unknown","evidence":[2,3]}',
            '{"approval":"approved","forwarded":"unknown","evidence":[4]}'],
}

def emit(path, event):
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps({"time_utc":datetime.now(timezone.utc).isoformat()} | event, ensure_ascii=False) + "\n")

def score(case, turn, answer):
    kind = case["checker"]
    if kind == "lines":
        lines = answer.strip().splitlines()
        return {"count": len(lines) == (3 if turn == 1 else 2),
                "prefix": bool(lines) and all(x.startswith("需") and len(x) > 1 for x in lines),
                "chinese": bool(lines) and all(any("\u4e00" <= c <= "\u9fff" for c in x[1:]) for x in lines)}
    try:
        obj = json.loads(answer)
        if not isinstance(obj, dict):
            return {"json_object": False}
    except ValueError:
        return {"json_object": False}
    if kind == "json":
        steps = obj.get("steps")
        return {"keys": set(obj) == {"title", "steps"}, "title": obj.get("title") == "发布检查",
                "steps": isinstance(steps, list) and len(steps) == 2 and all(isinstance(x, str) and x.strip() for x in steps)}
    expected = {"schedule": [1, 2], "poster": [2, 3] if turn == 1 else [4]}[kind]
    evidence = obj.get("evidence")
    required = {"evidence", "day", "time"} if kind == "schedule" else {"evidence", "approval", "forwarded"}
    checks = {"keys": set(obj) == required, "evidence": isinstance(evidence, list) and
              all(type(x) is int for x in evidence) and sorted(evidence) == expected}
    if kind == "schedule":
        return checks | {"day": obj.get("day") == "周四", "time": obj.get("time") == "15:00"}
    return checks | {"approval": obj.get("approval") == ("pending" if turn == 1 else "approved"),
                     "forwarded": obj.get("forwarded") == "unknown"}

def run_code(case, answer, allow):
    if not allow:
        return "skipped_code", {}
    if not answer.strip() or len(answer.encode()) > 65536:
        return "fail", {"source": False}
    image = {"monthly": "python:3.12-alpine", "merge": "node:22-alpine"}[case["checker"]]
    command = ["python", "/judge.py"] if case["checker"] == "monthly" else ["node", "/judge.cjs"]
    import tempfile
    with tempfile.TemporaryDirectory(prefix="llm-eval-") as d:
        source = Path(d) / ("submission.py" if case["checker"] == "monthly" else "submission.cjs")
        source.write_text(answer, encoding="utf-8")
        source.chmod(0o644)
        Path(d).chmod(0o755)
        import uuid
        name = "llm-eval-" + uuid.uuid4().hex
        flags = ["docker", "run", "--rm", "--name", name, "--pull=never", "--network=none", "--read-only",
                 "--cap-drop=ALL", "--security-opt=no-new-privileges", "--pids-limit=32", "--memory=128m",
                 "--cpus=1", "--user=65534:65534", "--log-driver=none", "-e", "PYTHONDONTWRITEBYTECODE=1",
                 "-v", f"{source}:/submission/{source.name}:ro",
                 "-v", (f"{HERE / 'judge_monthly.py'}:/judge.py:ro" if case["checker"] == "monthly" else f"{HERE / 'judge_merge.cjs'}:/judge.cjs:ro"), image]
        try:
            proc = subprocess.run(flags + command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
        except FileNotFoundError:
            return "judge_error", {}
        except subprocess.TimeoutExpired:
            subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=10, check=False)
            return "candidate_timeout", {}
        if proc.returncode in (125, 126, 127):
            return "judge_error", {}
        return ("pass" if proc.returncode == 0 else "fail"), {"execution_cases": proc.returncode == 0}

def ask(endpoint, key, model, messages, cap, timeout):
    request = urllib.request.Request(endpoint.rstrip("/") + "/chat/completions",
        data=json.dumps({"model": model, "messages": messages, "max_tokens": cap}).encode(),
        headers={"Content-Type":"application/json"} | ({"Authorization":"Bearer " + key} if key else {}))
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = json.load(response)
    choice = data["choices"][0]
    content = choice["message"]["content"]
    if content is not None and not isinstance(content, str):
        raise ValueError("invalid content")
    return (content or "", data.get("usage") or {}, data.get("model"), choice.get("finish_reason"))

def main():
    from report import render
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--endpoint", help="OpenAI-compatible API base including /v1")
    p.add_argument("--model", action="append", help="Repeat to compare models at the same endpoint")
    p.add_argument("--demo", action="store_true")
    p.add_argument("--run-code", action="store_true", help="Opt-in to Docker code execution; see trust limits in README")
    p.add_argument("--repeats", type=int, default=1)
    p.add_argument("--max-tokens", type=int, default=2048)
    p.add_argument("--timeout", type=float, default=90)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.repeats < 1 or args.max_tokens < 1 or args.timeout <= 0:
        p.error("positive repeats, max-tokens and timeout required")
    if args.demo and args.endpoint or not args.demo and not (args.endpoint and args.model):
        p.error("choose --demo or provide --endpoint and --model")
    args.out.mkdir(parents=True, exist_ok=False)
    path = args.out / "events.jsonl"
    raw = (HERE / "smoke.json").read_bytes()
    cases = json.loads(raw)
    import hashlib
    emit(path, {"event":"run_started","dataset_sha256":hashlib.sha256(raw).hexdigest(), "demo":args.demo,
                "models":args.model or ["demo"],"cases":[c["id"] for c in cases],"repeats":args.repeats, "max_tokens":args.max_tokens,
                "request_timeout_seconds":args.timeout, "code_enabled":args.run_code})
    render(path,args.out/"report.html")
    rows = []
    for model in (args.model or ["demo"]):
        for repeat in range(1, args.repeats + 1):
            for case in cases:
                base = {"model":model,"repeat":repeat,"case":case["id"],"axis":case["axis"]}
                emit(path, base | {"event":"case_started"})
                messages, states = [], []
                for turn, prompt in enumerate(filter(None,[case["prompt"],case.get("turn2")]),1):
                    messages.append({"role":"user","content":prompt})
                    start = time.monotonic()
                    status, usage, answer, actual, finish = "pending", {}, None, None, None
                    try:
                        if args.demo:
                            answer = DEMO.get(case["id"], [""])[turn-1]
                        else:
                            answer, usage, actual, finish = ask(args.endpoint, os.getenv("LLM_API_KEY"), model, messages,
                                                               args.max_tokens,args.timeout)
                    except urllib.error.HTTPError as error:
                        status = "rate_limited" if error.code == 429 else f"http_{error.code}"
                    except (TimeoutError, urllib.error.URLError) as error:
                        status = "request_timeout" if isinstance(getattr(error,"reason",error), TimeoutError) else "network_error"
                    except (KeyError, ValueError, TypeError, IndexError):
                        status = "response_error"
                    latency = round((time.monotonic()-start)*1000,2)
                    emit(path, base | {"event":"response","turn":turn,"status":status,"latency_ms":latency,
                                      "usage":usage,"actual_model":actual,"finish_reason":finish,"answer":answer})
                    judge_start = time.monotonic()
                    checks = {}
                    if status == "pending":
                        if finish == "length":
                            status = "output_limit"
                        elif case["axis"] == "coding":
                            try:
                                status,checks = ("skipped_code",{}) if args.demo else run_code(case,answer,args.run_code)
                            except (OSError, subprocess.SubprocessError):
                                status = "judge_error"
                        else:
                            checks = score(case,turn,answer)
                            status = "pass" if all(checks.values()) else "fail"
                        messages.append({"role":"assistant","content":answer})
                    emit(path,base | {"event":"turn_scored","turn":turn,"status":status,"checks":checks,
                                      "judge_latency_ms":round((time.monotonic()-judge_start)*1000,2)})
                    states.append(status)
                    if status not in ("pass","fail"):
                        break
                final = next((s for s in states if s not in ("pass","fail")), None) or ("pass" if all(s=="pass" for s in states) else "fail")
                row = base | {"event":"case_finished","status":final}
                rows.append(row)
                emit(path,row)
                render(path,args.out/"report.html")
                print(f"[{len(rows)}/{len(cases)*args.repeats*len(args.model or ['demo'])}] {model} {case['id']} {final}",flush=True)
    emit(path,{"event":"run_finished","cases":len(rows)})
    render(path,args.out/"report.html")

if __name__ == "__main__":
    main()
