"""09 成本和 10 影子回放。额度、价格、用量、用户及延迟均为虚构。"""
import csv
import hashlib
import json
import math
from pathlib import Path
from statistics import mean
import foundation as f

# 每百万 token 的假设价格，单位元。各行依次为解析器、固定输入预算、输出预算、启动延迟。
PRICES = {"S": (1, 3), "M": (3, 9), "L": (8, 24)}
PLANS = {"S-short": ("S", "regression", 150, 42, 230),
         "S-guide": ("S", "baseline", 330, 55, 300),
         "M-guide": ("M", "boundary", 300, 60, 380),
         "L-full": ("L", "fixed", 660, 120, 680)}
NAMES = [*PLANS, "Router"]


def trial(case, oracle, name):
    question = case["input"]["question"]
    # 路由只见用户问题，不读参考标签和评分结果。
    selected = ("L-full" if "WO/" in question else "S-short") if name == "Router" else name
    model, parser, prompt, output, startup = PLANS[selected]
    trace = f.agent(case["input"], oracle, parser)
    ok = f.grade(case, trace)["success"]
    calls = len(trace["calls"])
    tokens_in = prompt + len(question) + 60*calls + (20 if name == "Router" else 0)
    tokens_out = output + 8*calls
    micros = tokens_in*PRICES[model][0] + tokens_out*PRICES[model][1]
    latency = startup + 3*tokens_out + 70*calls + (25 if name == "Router" else 0)
    return dict(id=case["id"], plan=name, actual=selected, passed=ok,
                input_tokens=tokens_in, output_tokens=tokens_out, micro_yuan=micros,
                ms=latency, calls=calls)


def same_size(points):
    if points and (len({v["n"] for v in points}) != 1 or points[0]["n"] <= 0):
        raise ValueError("仅比较同一批任务，请先按题号对齐且保留失败样本")


def pareto(points):
    same_size(points)
    def better(a, b):
        return (a["micro_yuan"] <= b["micro_yuan"] and a["success"] >= b["success"]
                and (a["micro_yuan"] < b["micro_yuan"] or a["success"] > b["success"]))
    return [p for p in points if not any(better(q, p) for q in points)]


def eligible(points, goal=0.95):
    same_size(points)
    valid = [p for p in points if p["success"] / p["n"] >= goal]
    return min(valid, key=lambda p: p["micro_yuan"], default=None)


def chart(points):
    # 对数轴上的浮点尾数因系统数学库而异。只对 SVG 坐标保留三位小数，原始指标不变。
    def xy(p):
        return (90 + math.log10(p["micro_yuan"] / 100000)*310, 325-(p["success"]/p["n"]-.88)*2180)
    s = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 760 410" role="img" aria-label="五种模拟方案的成本与成功率">',
         '<rect width="760" height="410" rx="15" fill="#f3f7f7"/>',
         '<g font-family="system-ui, sans-serif" fill="#183742" font-size="14">',
         '<text x="30" y="30" font-size="17" font-weight="bold">500 题总费用与成功率 · 绿色为非支配方案</text>']
    for pct in [90, 92, 94, 95, 96, 98, 100]:
        y = 325-(pct/100-.88)*2180
        color = "#c16a27" if pct == 95 else "#cfdbde"
        s += [f'<path d="M80,{y:.3f} H725" stroke="{color}" stroke-dasharray="4 3"/>',
              f'<text x="33" y="{y+5:.3f}">{pct}%</text>']
    for yuan in [.1, .2, .4, 1, 2, 4, 10]:
        x = 90 + math.log10(yuan*10)*310
        s.append(f'<text x="{x:.3f}" y="331" text-anchor="middle">{yuan}</text>')
    s += ['<text x="400" y="361" text-anchor="middle">费用（元，对数刻度）</text>',
          '<text x="400" y="391" text-anchor="middle" fill="#677b83">虚构价格与用量 · 橙色虚线为预设的 95% 目标</text>']
    line = " ".join(f"{x:.3f},{y:.3f}" for x,y in map(xy, sorted(pareto(points), key=lambda p:p["micro_yuan"])))
    s.append(f'<polyline points="{line}" fill="none" stroke="#148374" stroke-width="2.5"/>')
    for p in points:
        x, y = xy(p)
        color = "#10796b" if p in pareto(points) else "#8498a3"
        d = -72 if p["plan"] == "S-guide" else (-60 if x > 635 else 11)
        s += [f'<circle cx="{x:.3f}" cy="{y:.3f}" r="6" fill="{color}"/>',
              f'<text x="{x+d:.3f}" y="{y+18 if x>635 else y-6:.3f}" font-weight="bold">{p["plan"]}</text>']
    return "".join(s) + "</g></svg>"


def finance(out):
    _, oracle, _, gold, _ = f.build()
    rows = [trial(c, oracle, v) for v in NAMES for c in gold]
    points = []
    for name in NAMES:
        seq = [r for r in rows if r["plan"] == name]
        passed = sum(r["passed"] for r in seq)
        cost = sum(r["micro_yuan"] for r in seq)
        n = len(seq)
        points.append(dict(plan=name, n=n, success=passed, micro_yuan=cost,
                           yuan_per_success=round(cost/1e6/passed, 7) if passed else None,
                           tokens=sum(r["input_tokens"]+r["output_tokens"] for r in seq),
                           p95_ms=sorted(r["ms"] for r in seq)[math.ceil(n*.95)-1]))
    with (out/"09_trials.csv").open("w", encoding="utf-8", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    best = eligible(points)
    result = dict(simulated=True, points=points, pareto=[v["plan"] for v in pareto(points)],
                  min_cost_at_95=best["plan"] if best else None,
                  min_tokens_at_95=min((v for v in points if v["success"] >= .95*v["n"]),
                                       key=lambda v:v["tokens"])["plan"] if best else None)
    f.write(out, "09_cost.json", result)
    (out/"09_frontier.svg").write_text(chart(points), encoding="utf-8")
    return result


def sampled(user, percent=5):
    bucket = int(hashlib.sha256(("exp-read-v1/"+user).encode()).hexdigest(),16) % 10000
    return bucket < percent*100


def monitor(pairs, minimum=150):
    """单次预设窗口。独立单位为模拟用户，每人一个请求，正态区间仅用于示例。"""
    n = len(pairs)
    if n < minimum:
        return dict(n=n, alert=False, decision="insufficient")
    diff = [int(p["shadow_ok"])-int(p["base_ok"]) for p in pairs]
    delta = mean(diff)
    se = math.sqrt(sum((x-delta)**2 for x in diff)/(n*(n-1)))
    low, high = delta-1.96*se, delta+1.96*se
    # 配对全相同时常规近似区间会退化，暂停基于区间的判断。
    if se == 0:
        return dict(n=n, delta_pp=round(delta*100,3), alert=delta < -.02, decision="constant-review")
    alert = high < -.02
    return dict(n=n, base_pass=sum(p["base_ok"] for p in pairs), shadow_pass=sum(p["shadow_ok"] for p in pairs),
                delta_pp=round(delta*100,3), ci95_pp=[round(low*100,3),round(high*100,3)],
                alert=alert, decision="freeze" if alert else "observe")


def shadow(out):
    _, oracle, _, gold, _ = f.build()
    pairs = []
    for i in range(20000):
        user = f"sim-{i:05d}"
        if not sampled(user):
            continue
        case = gold[int(f.digest(["request", user]),16) % len(gold)]
        def invoke(version):
            trace = f.agent(case["input"], oracle, version)
            grade = f.grade(case, trace)
            return grade["tool_ok"], grade["reasons"], [c["name"] for c in trace["calls"]]
        old, _, old_calls = invoke("baseline")
        new, reasons, new_calls = invoke("regression")
        pairs.append(dict(unit=user, case=case["id"], served_by="baseline", base_ok=old,
                          shadow_ok=new, base_tools=old_calls, shadow_tools=new_calls, reasons=reasons))
    report = dict(simulated=True, total=20000, target_percent=5, **monitor(pairs))
    f.write(out,"10_shadow.jsonl",pairs)
    f.write(out,"10_decision.json",report)
    return report


def run(out: Path, stage: int):
    return {9:finance,10:shadow}[stage](out)
