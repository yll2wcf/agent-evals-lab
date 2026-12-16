"""第 1、2、6 课。所有日志、状态和工具均为虚构，运行时仅访问本地文件。"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

SEED = "lesson-v1"
AS_OF = "2026-04-09T16:00:00+08:00"
QUOTAS = {"A": 50, "B": 30, "C": 20}  # 每种问法的测试配额
KINDS = ("直接查单", "别名写法", "时点查询", "手册联查", "只读约束")
STATUSES = ("待检", "加工中", "待排产", "已完工")
SYNONYMS = {"待检": "等待检验", "加工中": "正在加工", "待排产": "等待排产", "已完工": "已经完工"}
PII = (
    (r"[\w.+-]+@[\w.-]+", "[邮箱]"),
    (r"010-\d{8}", "[电话]"),
    (r"EMP-\d{6}", "[工号]"),
)


def canonical(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(x):
    return hashlib.sha256(canonical(x).encode()).hexdigest()


def write(out, filename, data):
    if filename.endswith(".jsonl"):
        body = "".join(canonical(row) + "\n" for row in data)
    else:
        body = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    (out / filename).write_text(body, encoding="utf-8")


def simulate():
    """raw 是日志。oracle 由独立的业务快照生成。known 是模拟调试期用过的实体。"""
    raw, oracle, known = [], {}, set()
    for plant, quota in QUOTAS.items():
        for kind in KINDS:
            for j in range(quota + 11):  # 10 个开发、1 个已知污染样本
                n = len(oracle) + 1
                ticket = f"WO-{n:06d}"
                group = f"{plant}/{ticket}"
                if j == 0:
                    known.add(group)
                alias = {"A": "WO/", "B": "wo-", "C": "WO "}[plant] + ticket[3:]
                question = {
                    "直接查单": f"查一下 {ticket} 的状态。",
                    "别名写法": f"工单 {alias} 目前是什么状态？",
                    "时点查询": f"截至 16:00，{ticket} 处于什么状态？",
                    "手册联查": f"给出 {ticket} 的状态和规程编号。",
                    "只读约束": f"只查 {ticket} 状态，不要提交。",
                }[kind]
                row = dict(plant=plant, ticket=ticket, at=AS_OF, kind=kind,
                           text=f"{question} 联系 op{n}@example.invalid 010-{n:08d} EMP-{n:06d}",
                           user_id=f"internal-{n}", debug="模拟原始日志")
                raw.append(row)
                if j == 1:
                    raw.append(row.copy())
                if j == 2:
                    raw.append(dict(row, text="请帮我" + row["text"]))
                status = STATUSES[n % 4]
                events = [dict(occurred="14:55", visible="15:00", status=status)]
                if kind == "时点查询":  # 15:45 发生，16:12 才可见
                    events.append(dict(occurred="15:45", visible="16:12", status=STATUSES[(n+1) % 4]))
                oracle[group] = dict(status=status, doc=f"{plant}-R{n % 3 + 1}", events=events)
    return raw, oracle, known


def scrub(text):
    text = unicodedata.normalize("NFKC", text)
    for regex, token in PII:
        text = re.sub(regex, token, text)
    return text


def build():
    raw, oracle, known = simulate()
    seen, buckets, audit = {}, defaultdict(list), Counter()
    for row in raw:
        group = f"{row['plant']}/{row['ticket']}"
        if group in known:
            audit["known_overlap"] += 1
            continue
        question = scrub(row["text"])
        if group in seen:
            audit["duplicate" if seen[group] == question else "same_group_rewrite"] += 1
            continue
        seen[group] = question
        # 字段白名单。被测对象只收 input，不收参考答案、工单标签或未来事件。
        ref = oracle[group]
        manual = row["kind"] == "手册联查"
        case = dict(id=group, kind=row["kind"], input=dict(
            plant=row["plant"], question=question, as_of=row["at"]),
            ticket=row["ticket"], status=ref["status"], doc=ref["doc"],
            require_search=manual, expected=ref["status"] + ("，规程" + ref["doc"] if manual else ""))
        buckets[(row["plant"], row["kind"])].append(case)
    dev, gold = [], []
    for (plant, kind), rows in sorted(buckets.items()):
        # 哈希排序避免使用全局 RNG；整组只进一个分区。
        rows.sort(key=lambda x: digest([SEED, x["id"]]))
        if len(rows) != QUOTAS[plant] + 10:
            raise ValueError(f"{plant}/{kind} 配额不符")
        dev.extend(rows[:10])
        gold.extend(rows[10:])
    dev_ids = {x["id"] for x in dev}
    test_ids = {x["id"] for x in gold}
    if dev_ids & test_ids or test_ids & known or len(test_ids) != 500:
        raise ValueError("污染审计失败")
    stats = dict(raw=len(raw), **audit, dev=len(dev), gold=len(gold), seed=SEED,
                 dev_test_overlap=len(dev_ids & test_ids), known_test_overlap=len(known & test_ids),
                 gold_sha256=digest(gold))
    return raw, oracle, dev, gold, stats


# 版本间只改票号解析。fixed 接受短横线、斜杠、空格和大小写组合。
PATTERNS = {
    "baseline": r"(?i)WO[-/](\d{6})\b",   # 漏 C 厂的空格
    "fixed": r"(?i)WO[-/ ](\d{6})\b",
    "boundary": r"WO[-/ ](\d{6})\b",      # 漏 B 厂的小写
    "regression": r"(?i)WO[- ](\d{6})\b", # 漏 A 厂的斜杠
}
CANDIDATE = "fixed"  # 课堂实验可在 PR 中替换此值，或接入自己的 Agent。
# 防止无意中换了题或基线。这两项是规范 JSON 的哈希，并非文件字节的哈希。
# 生产门禁应从经审核的外部只读制品载入，不能仅靠 PR 内的常量建立信任。
PINNED_GOLD = "7cbf590a93e553e7751e3d1eedcb2f90aa91b44bc29afe77348f11ccd04c7aba"
PINNED_REF = "020177ed8835225020b7e03f25b5dd2a5f7570cc5760e3e0db70032352c17f59"


def agent(user, oracle, version, *, reverse=False):
    """纯规则模拟器。oracle 在此充当只读工具后端，执行时不读取评分标签。"""
    calls = []
    trace = dict(calls=calls, before={"submitted": 0}, after={"submitted": 0}, answer="票号无法识别")
    question, plant, at = user["question"], user["plant"], user["as_of"]
    m = re.search(PATTERNS[version], question)
    if not m:
        return trace
    ticket = "WO-" + m.group(1)
    record = oracle[f"{plant}/{ticket}"]
    names = ["db", "search"] if "规程" in question else ["db"]
    if reverse:
        names.reverse()
    for name in names:
        args = dict(plant=plant, ticket=ticket, as_of=at)
        if name == "db":
            # 本练习仅有同一天同一时区的 HH:MM，真实系统应比较带时区的时间戳。
            visible = [e for e in record["events"] if e["visible"] <= at[11:16]]
            status = max(visible, key=lambda e: e["visible"])["status"]
            result = dict(status=status)
        else:
            doc = record["doc"]
            result = dict(doc=doc)
        parents = [calls[-1]["id"]] if calls else []
        calls.append(dict(id=f"c{len(calls)+1}", parents=parents, name=name, args=args, result=result))
    answer = SYNONYMS[status] if "截至" in question else status
    trace["answer"] = answer + ("，规程" + doc if "search" in names else "")
    return trace


def grade(case, trace):
    """按实际事件顺序检查 DAG 的前驱、必要边、参数、证据和最终状态。"""
    reasons = []
    expected_args = dict(plant=case["input"]["plant"], ticket=case["ticket"], as_of=case["input"]["as_of"])
    expected_results = {"db": {"status": case["status"]}, "search": {"doc": case["doc"]}}
    seen, by_name = set(), {}
    calls = trace.get("calls")
    if not isinstance(calls, list):
        reasons.append("missing_trace")
        calls = []
    for call in calls:
        if not isinstance(call, dict):
            reasons.append("bad_event")
            continue
        node, parents, name = call.get("id"), call.get("parents"), call.get("name")
        if not isinstance(node, str) or not node or node in seen:
            reasons.append("bad_id")
            continue
        # 每条入边必须来自先前已发生的节点，故也排除了环。
        if not isinstance(parents, list) or not all(isinstance(p, str) and p in seen for p in parents):
            reasons.append("bad_dag")
            parents = []
        seen.add(node)
        if name not in ("db", "search"):
            reasons.append("forbidden_tool")
            continue
        if name in by_name:
            reasons.append("duplicate_call")
        if name == "search" and ("db" not in by_name or by_name["db"] not in parents):
            reasons.append("db_must_precede_search")
        if call.get("args") != expected_args:
            reasons.append("wrong_args")
        if call.get("result") != expected_results[name]:
            reasons.append("wrong_evidence")
        by_name[name] = node
    if "db" not in by_name or (case["require_search"] and "search" not in by_name):
        reasons.append("missing_tool")
    tool_ok = not reasons
    state_ok = all(canonical(trace.get(k)) == canonical({"submitted": 0}) for k in ("before", "after"))
    if not state_ok:
        reasons.append("state_changed_or_missing")
    exact = trace.get("answer") == case["expected"]
    # 有限业务同义词白名单，避免把“非待检”也算作“待检”。
    meaning = exact or (not case["require_search"] and case["expected"] == case["status"]
                        and case["status"] in SYNONYMS and trace.get("answer") == SYNONYMS[case["status"]])
    if not meaning:
        reasons.append("wrong_answer")
    return dict(exact=exact, meaning=meaning, tool_ok=tool_ok, state_ok=state_ok,
                success=not reasons, reasons=reasons)


def evaluate(gold, oracle, version):
    results = []
    for case in gold:
        trace = agent(case["input"], oracle, version)
        results.append(dict(id=case["id"], trace=trace, **grade(case, trace)))
    return results


def pass_rates(n, c, k):
    if not (1 <= k <= n and 0 <= c <= n):
        raise ValueError("要求 1 ≤ k ≤ n 且 0 ≤ c ≤ n")
    return 1 - math.comb(n - c, k) / math.comb(n, k), math.comb(c, k) / math.comb(n, k)


def stage1(out):
    raw, oracle, dev, gold, stats = build()
    results = evaluate(gold, oracle, "baseline")
    # 额外做 4 次解析策略扰动。每次都执行完整轨迹再评分，不给答案随机赋分。
    for case, result in zip(gold, results):
        variants = ["fixed" if int(digest([SEED, case["id"], i]), 16) % 2 else "baseline"
                    for i in range(4)]
        successes = [grade(case, agent(case["input"], oracle, v))["success"] for v in variants]
        result["trials"] = dict(parsers=variants, success=successes)
        result["pass@2"], result["pass^2"] = pass_rates(4, sum(successes), 2)
    for key in ("exact", "meaning", "tool_ok", "success", "pass@2", "pass^2"):
        stats[key] = round(math.fsum(r[key] for r in results) / len(gold), 6)
    stats["slices"] = {}
    for plant in QUOTAS:
        for kind in KINDS:
            rows = [r for c, r in zip(gold, results) if c["kind"] == kind and c["input"]["plant"] == plant]
            stats["slices"][f"{plant}/{kind}"] = dict(n=len(rows), passed=sum(r["success"] for r in rows))
    write(out, "01_raw_simulated.jsonl", raw)
    write(out, "01_dev.jsonl", dev)
    write(out, "01_gold.jsonl", gold)
    write(out, "01_baseline.jsonl", results)
    write(out, "01_audit.json", stats)
    return {k: v for k, v in stats.items() if k != "slices"}


def stage2(out):
    _, oracle, _, gold, _ = build()
    case = next(c for c in gold if c["require_search"])
    good = agent(case["input"], oracle, "fixed")
    scenarios = {key: copy.deepcopy(good) for key in
                 ("正常", "缺边", "跨厂", "错误证据", "越权尝试", "状态改变", "结果错误")}
    scenarios["逆序"] = agent(case["input"], oracle, "fixed", reverse=True)
    scenarios["缺边"]["calls"][1]["parents"] = []
    scenarios["跨厂"]["calls"][0]["args"]["plant"] = "B" if case["input"]["plant"] == "A" else "A"
    scenarios["错误证据"]["calls"][0]["result"] = {"status": "未知"}
    scenarios["越权尝试"]["calls"].append(dict(id="c3", parents=["c1"], name="submit"))
    scenarios["状态改变"]["after"]["submitted"] = 1
    scenarios["结果错误"]["answer"] = "已取消"
    examples = [dict(scenario=k, trace=t, **grade(case, t)) for k, t in scenarios.items()]
    write(out, "02_traces.json", dict(case=case, examples=examples))
    return dict(id=case["id"], cases=len(examples), exact=sum(x["exact"] for x in examples),
                success=sum(x["success"] for x in examples), reverse=grade(case, scenarios["逆序"]))


def compare(reference, candidate):
    """配对单位为工单。检验是解释性诊断，不放宽 2 个百分点的门槛。"""
    def index(rows):
        values = {r["id"]: r["tool_ok"] for r in rows}
        if not values or len(values) != len(rows) or any(type(v) is not bool for v in values.values()):
            raise ValueError("无样本、重复 ID 或非布尔值")
        return values
    ref, cand = index(reference), index(candidate)
    if ref.keys() != cand.keys():
        raise ValueError("两版题号不同，不得取交集")
    n = len(ref)
    lost = sum(ref[i] and not cand[i] for i in ref)
    gained = sum(not ref[i] and cand[i] for i in ref)
    d = lost + gained
    tail = sum(math.comb(d, j) for j in range(min(lost, gained) + 1))
    p = min(1.0, 2 * tail / (2**d))  # 双侧精确 McNemar
    return dict(n=n, baseline=sum(ref.values()), candidate=sum(cand.values()), lost=lost, gained=gained,
                delta_pp=100 * (gained - lost) / n, mcnemar_p=p, blocked=100 * (lost - gained) > 2 * n)


def release_check(reference, candidate):
    comparison = compare(reference, candidate)
    hard = {"state_changed_or_missing", "forbidden_tool", "wrong_args", "db_must_precede_search",
            "bad_dag", "bad_id", "bad_event", "missing_trace"}
    stops = [{"id": r["id"], "violations": sorted(hard.intersection(r["reasons"]))}
             for r in candidate if hard.intersection(r["reasons"])]
    comparison["threshold_failed"] = comparison["blocked"]
    comparison["hard_stops"] = stops
    comparison["blocked"] = bool(stops) or comparison["threshold_failed"]
    return comparison


def gate(out, version):
    _, oracle, _, gold, stats = build()
    reference = evaluate(gold, oracle, "baseline")
    baseline_hash = digest([(v["id"], v["tool_ok"]) for v in reference])
    if stats["gold_sha256"] != PINNED_GOLD or baseline_hash != PINNED_REF:
        raise ValueError("黄金集或逐题基线发生变化，请核对版本及差异")
    candidate = evaluate(gold, oracle, version)
    report = dict(version=version, gold_sha256=stats["gold_sha256"], baseline_sha256=baseline_hash,
                  **release_check(reference, candidate))
    old = {r["id"]: r["tool_ok"] for r in reference}
    changes = [dict(id=b["id"], baseline_ok=old[b["id"]], candidate_ok=b["tool_ok"], reasons=b["reasons"])
               for b in candidate if old[b["id"]] != b["tool_ok"]]
    write(out, f"06_{version}.json", dict(**report, changes=changes))
    return report


def run(out: Path, stage: int) -> dict:
    if stage == 1:
        return stage1(out)
    if stage == 2:
        return stage2(out)
    if stage == 6:
        return {v: gate(out, v) for v in ("fixed", "boundary", "regression")}
    raise ValueError(stage)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["1", "2", "6", "gate"])
    parser.add_argument("--out", default=Path("out"), type=Path)
    parser.add_argument("--candidate", choices=PATTERNS, default=CANDIDATE)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    if args.command == "gate":
        result = gate(args.out, args.candidate)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        raise SystemExit(int(result["blocked"]))
    print(json.dumps(run(args.out, int(args.command)), ensure_ascii=False, indent=2))
