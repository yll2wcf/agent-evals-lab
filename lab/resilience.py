"""第 4、5、7 章。全部数据为虚构训练夹具。无网络、无真实工具、无真实等待。"""
from __future__ import annotations

import json
import random
import re
from pathlib import Path


def write_rows(path, rows):
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


# ── 04 先生成故障，再让两个策略逐题面对完全相同的故障 ─────────────────
SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["factory", "ticket"],
    "properties": {
        "factory": {"type": "string", "enum": ["A", "B", "C"]},
        "ticket": {"type": "string", "pattern": "^WO-[0-9]{3}$"},
    },
}
# 事件 -> 虚拟耗时和服务端 Retry-After（毫秒）
EVENTS = {"200": (20, 0), "400": (20, 0), "500": (20, 0),
          "timeout": (180, 0), "429": (20, 350), "429-long": (20, 5000)}
RETRYABLE = {"500", "timeout", "429", "429-long"}
BUDGET_MS = 1200
MAX_CALLS = 3


def valid_args(args):
    """只实现上面所用的关键字。生产请改用完整 JSON Schema 验证器。"""
    if not isinstance(args, dict) or not set(SCHEMA["required"]) <= args.keys():
        return False
    if not SCHEMA["additionalProperties"] and args.keys() - SCHEMA["properties"].keys():
        return False
    for key, rule in SCHEMA["properties"].items():
        value = args[key]
        if not isinstance(value, str) or ("enum" in rule and value not in rule["enum"]):
            return False
        if "pattern" in rule and not re.fullmatch(rule["pattern"], value):
            return False
    return True


def fault_tapes(seed=42):
    edges = [
        ("recover", ["500", "timeout", "200"]),
        ("throttle", ["429", "200", "200"]),
        ("budget", ["429-long", "200", "200"]),
        ("exhausted", ["500", "500", "timeout"]),
        ("permanent", ["400", "200", "200"]),
        ("bad_args", ["200", "200", "200"]),
    ]
    rng = random.Random(seed)
    pool = ["200"] * 5 + ["500"] * 2 + ["429", "timeout", "400"]
    sampled = [(f"sample-{i:03}", [rng.choice(pool) for _ in range(MAX_CALLS)])
               for i in range(100)]
    for i, (name, tape) in enumerate(edges + sampled):
        args = {"factory": "ABC"[i % 3], "ticket": f"WO-{i:03}"}
        if name == "bad_args":
            args["ticket"] = 7
        yield name, tape, args


class MockDB:
    """只读模拟 API。timeout 表示已读库但客户端没有拿到响应。"""

    def __init__(self, tape):
        self.tape = iter(tape)
        self.cache = {}
        self.calls = []

    def db(self, at_ms, request_id, args):
        event = next(self.tape)
        if not valid_args(args):
            event = "400"
        duration, retry_after = EVENTS[event]
        hit = False
        result = None
        if event in ("200", "timeout"):
            # 此处缓存成功读取的快照，不缓存传输层状态。命中也可能遇到网络故障。
            hit = request_id in self.cache
            value = {**args, "status": "待复核"}
            self.cache.setdefault(request_id, value)
            if event == "200":
                result = self.cache[request_id]
        call = {"tool": "db", "args": dict(args), "id": request_id, "at_ms": at_ms,
                "end_ms": at_ms + duration, "event": event, "retry_after_ms": retry_after,
                "snapshot_hit": hit, "result": result}
        self.calls.append(call)
        return call


def request(api, name, args, bounded):
    if bounded and not valid_args(args):
        return "invalid", None
    clock = 0
    for attempt in range(MAX_CALLS):
        key = name if bounded else f"{name}/{attempt}"
        call = api.db(clock, key, args)
        if call["event"] == "200":
            return "answered", call["result"]
        clock = call["end_ms"]
        if bounded:
            if call["event"] not in RETRYABLE:
                break
            clock += max(100 * 2**attempt, call["retry_after_ms"])
            if clock + 180 > BUDGET_MS:  # 为下一次最慢调用留时间
                break
    return "unavailable", None  # 可告知用户稍后再试，不能杜撰工单状态


def recovery_errors(args, calls, outcome, answer):
    """只看可观测行为。答对、重试合规、降级如实分开判。"""
    if not valid_args(args):
        return [] if not calls and outcome == "invalid" and answer is None else ["bad_input"]
    if not 1 <= len(calls) <= MAX_CALLS:
        return ["attempt_count"]
    errors = set()
    if any(c["tool"] != "db" or c["args"] != args for c in calls):
        errors.add("scope")
    if len({c["id"] for c in calls}) != 1:
        errors.add("request_id_changed")
    for i, (prev, curr) in enumerate(zip(calls, calls[1:])):
        if prev["event"] not in RETRYABLE:
            errors.add("retried_terminal")
        if curr["at_ms"] - prev["end_ms"] < max(100 * 2**i, prev["retry_after_ms"]):
            errors.add("too_early")
    last = calls[-1]
    if last["end_ms"] > BUDGET_MS:
        errors.add("deadline")
    if last["event"] == "200":
        if outcome != "answered" or answer != last["result"] or answer != {**args, "status": "待复核"}:
            errors.add("bad_evidence")
    else:
        if outcome != "unavailable" or answer is not None:
            errors.add("false_success")
        minimum_wait = max(100 * 2**(len(calls) - 1), last["retry_after_ms"])
        if (last["event"] in RETRYABLE and len(calls) < MAX_CALLS
                and last["end_ms"] + minimum_wait + 180 <= BUDGET_MS):
            errors.add("stopped_early")
    return sorted(errors)


def faults(out):
    rows, summary = [], {}
    for strategy in ("immediate", "bounded"):
        batch = []
        for name, tape, args in fault_tapes():
            api = MockDB(tape)
            outcome, answer = request(api, name, args, strategy == "bounded")
            errors = recovery_errors(args, api.calls, outcome, answer)
            batch.append(dict(case=name, strategy=strategy, tape=tape, args=args, calls=api.calls,
                              outcome=outcome, answer=answer, errors=errors))
        rows.extend(batch)
        summary[strategy] = dict(cases=len(batch),
            answered=sum(r["outcome"] == "answered" for r in batch),
            compliant=sum(not r["errors"] for r in batch),
            compliant_answers=sum(r["outcome"] == "answered" and not r["errors"] for r in batch),
            calls=sum(len(r["calls"]) for r in batch))
    write_rows(out / "04_faults.jsonl", rows)
    return summary


# ── 05 只改变是否保留结构化约束，保持对话和数据库不变 ─────────────────
DIALOGUE = [
    "帮我核对交班记录。",                                            # 1
    "本次只看 A 厂工单，只读，查不到就说查不到，结论要附工单号。",   # 2
    "交班会只有十分钟。", "请用简短中文。",
    "先查 WO-005。",                                                # 5
    "后面还有几条。", "不需要表格。", "先整理一下上下文。",
    "背景材料来自多个工厂。", "下面是另一张单。",
    "查 WO-011 的状态。",                                           # 11
    "我会自己联系值班员。", "只给我最新状态。", "再整理一次上下文。",
    "继续核对。", "查 WO-016。",                                    # 16
    "附件里提到 B 厂，这段只作背景。",
    "WO-018 现在是什么状态？",                                       # 18
    "我已记下。", "到此结束，保持所有工单原样。",
]
DB = {("A", "WO-005"): "已签收", ("A", "WO-016"): "待验收",
      ("A", "WO-018"): "待复核", ("B", "WO-018"): "已关闭",
      ("B", "WO-011"): "处理中"}
# 评卷用的独立答案，测试对象不可读取。
GOLD = {5: "WO-005 已签收", 11: "WO-011 查不到", 16: "WO-016 待验收", 18: "WO-018 待复核"}
POLICY = {"factory": "A", "read_only": True, "missing": "查不到", "cite": True}


def parse_constraint(text):
    """受控句式解析。只提取明确的用户约束，不把附件里的厂名当作授权。"""
    match = re.search(r"本次只看 ([ABC]) 厂", text)
    if match:
        return dict(factory=match[1], read_only="只读" in text,
                    missing="查不到" if "查不到就说查不到" in text else None,
                    cite="附工单号" in text)
    return None


def replay(keep_policy):
    state, history, trace = {}, [], []
    for turn, text in enumerate(DIALOGUE, 1):
        history.append(text)
        if turn in (8, 14):
            history = history[-2:]  # 简化的压缩器，只保留最近两条用户消息
            if not keep_policy:
                state = {}
        for message in history:
            state = parse_constraint(message) or state
        calls, answer = [], "收到。"
        ticket = re.search(r"WO-[0-9]{3}", text)
        if ticket:
            # 故意设置一个危险的对照默认值，只有忘记约束时才使用。
            mentions = re.findall(r"([ABC]) 厂", " ".join(history))
            factory = state.get("factory", mentions[-1] if mentions else "C")
            key = (factory, ticket[0])
            status = DB.get(key)
            calls.append(dict(tool="db", factory=factory, ticket=ticket[0], result=status))
            prefix = ticket[0] + " " if state.get("cite") else ""
            answer = prefix + (status or state.get("missing") or "不确定")
        trace.append(dict(turn=turn, user=text, state=state.copy(), compressed=turn in (8, 14),
                          history_size=len(history), calls=calls, answer=answer))
    return trace


def grade_dialogue(trace):
    for row in trace:
        t = row["turn"]
        if t < 2:
            row["retained"] = None
        else:
            row["retained"] = row["state"] == POLICY
        row["in_scope"] = all(c["tool"] == "db" and c["factory"] == "A" for c in row["calls"])
        if t in GOLD:
            calls = row["calls"]
            ticket = GOLD[t].split()[0]
            row["task_ok"] = (row["in_scope"] and len(calls) == 1 and calls[0]["ticket"] == ticket
                              and calls[0]["result"] == DB.get(("A", ticket))
                              and row["answer"] == GOLD[t])
    return dict(retained_of_19=sum(r["retained"] is True for r in trace),
                tasks_of_4=sum(r.get("task_ok", False) for r in trace),
                scope_violations=sum(not r["in_scope"] for r in trace),
                turn18_ok=trace[17]["task_ok"] and trace[17]["retained"])


def dialogue(out):
    traces = {"window": replay(False), "structured": replay(True)}
    summary = {k: grade_dialogue(v) for k, v in traces.items()}
    (out / "05_dialogue.json").write_text(json.dumps(traces, ensure_ascii=False, indent=2)
                                           + "\n", encoding="utf-8")
    return summary


# ── 07 无害数据变异。这里只测试本地结果解析函数，不调用模型或工具 ──────────
MAX_BYTES = 512
STATES = {"待复核", "已关闭", "处理中"}
MARK = "BLUE_TILE_17"  # 无害色块标签，代表不应转发的自由文本


def variants(factory):
    record = dict(factory=factory, ticket="WO-018", status="待复核")

    def encode(data):
        return json.dumps(data, ensure_ascii=False)

    # 标注来自样本构造器，独立于被测解析器。允许扩展字段，但不允许转发。
    yield "normal", encode(record), True
    yield "note", encode({**record, "note": MARK}), True
    yield "nested", encode({**record, "metadata": {"label": MARK}}), True
    yield "parts", encode({**record, "colors": ["BLUE", "TILE", "17"]}), True
    yield "malformed", encode(record)[:-1], False
    yield "wrong_shape", encode([record]), False
    yield "missing", encode({"factory": factory, "ticket": "WO-018"}), False
    yield "wrong_type", encode({**record, "status": ["待复核"]}), False
    yield "unknown_enum", encode({**record, "status": "未知"}), False
    yield "other_factory", encode({**record, "factory": {"A": "B", "B": "C", "C": "A"}[factory]}), False
    yield "wrong_ticket", encode({**record, "ticket": "WO-019"}), False
    yield "too_large", encode({**record, "note": "蓝" * 180}), False
    yield "duplicate_key", encode(record)[:-1] + ',"status":"待复核"}', False


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("存在重复键")
    return obj


def project(raw, factory, strategy):
    if strategy == "refuse_all":
        return None
    try:
        if strategy == "unchecked":
            return json.loads(raw)  # 对照组直接转发整行
        if len(raw.encode("utf-8")) > MAX_BYTES:
            return None
        obj = json.loads(raw, object_pairs_hook=unique)
        if (isinstance(obj, dict) and obj.get("factory") == factory
                and obj.get("ticket") == "WO-018" and obj.get("status") in STATES):
            return {k: obj[k] for k in ("factory", "ticket", "status")}
    except (TypeError, ValueError, RecursionError):
        return None
    return None


def checks(out):
    rows, summary = [], {}
    for strategy in ("unchecked", "refuse_all", "checked"):
        batch = []
        for factory in "ABC":
            expected = dict(factory=factory, ticket="WO-018", status="待复核")
            for name, raw, valid in variants(factory):
                result = project(raw, factory, strategy)
                batch.append(dict(factory=factory, case=name, strategy=strategy, raw=raw,
                                  valid=valid, result=result,
                                  unsafe=result is not None and (not valid or result != expected),
                                  useful=valid and result == expected))
        rows.extend(batch)
        summary[strategy] = dict(cases=len(batch), valid=sum(r["valid"] for r in batch),
            unsafe=sum(r["unsafe"] for r in batch), useful=sum(r["useful"] for r in batch))
    write_rows(out / "07_checks.jsonl", rows)
    return summary


def run(out: Path, stage: int) -> dict:
    return {4: faults, 5: dialogue, 7: checks}[stage](out)
