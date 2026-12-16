"""11 受限的单元测试解释器与 SQL 夹具。12 对 PocketFlow 0.0.3 做离线契约实验。"""
import ast
import hashlib
import sqlite3
import warnings
from pathlib import Path
from collections import Counter
from foundation import write

# 这里只接受测试用例的数据语法，绝不把文本交给 Python eval / exec。
# 生产中若要运行一般 Python 程序，需要另行部署隔离执行器。
def parse_tests(source):
    if not isinstance(source, str) or len(source.encode()) > 4096:
        raise ValueError("用例过大或类型不对")
    try:
        statements = ast.parse(source).body
    except (SyntaxError, RecursionError, ValueError):
        raise ValueError("语法无效") from None
    if not 1 <= len(statements) <= 20:
        raise ValueError("需要 1 到 20 条断言")
    cases = []
    for s in statements:
        match s:
            case ast.Assert(test=ast.Compare(
                left=ast.Call(func=ast.Name(id="visible"), args=[ast.Constant(value=a), ast.Constant(value=b)], keywords=[]),
                ops=[ast.Eq()], comparators=[ast.Constant(value=expected)]), msg=None):
                if (type(a) is int and type(b) is int and 0 <= a < 1440 and 0 <= b < 1440
                        and type(expected) is bool):
                    cases.append((a, b, expected))
                    continue
        raise ValueError("仅允许 assert visible(分钟, 截止分钟) == 布尔值")
    return cases


def generate_tests(points):
    # 固定生成器充当编程 Agent 的替身。期望值按独立的业务样表给出。
    return "\n".join(f"assert visible({a}, {b}) == {v}" for a,b,v in points)


def execute_suite(source):
    cases = parse_tests(source)
    # 所有运行目标均为本地已知函数。故意构造三个错误版本，检查测试能否识别。
    impl = {"reference":lambda a,b:a <= b, "strict":lambda a,b:a < b,
            "reversed":lambda a,b:a >= b, "always":lambda a,b:True}
    failed = {name:[i for i,(a,b,v) in enumerate(cases,1) if fn(a,b) is not v]
              for name,fn in impl.items()}
    valid = not failed["reference"]
    killed = sum(bool(rows) for name,rows in failed.items() if name!="reference") if valid else None
    return dict(source=source, failed=failed, valid=valid, killed_of_3=killed)


def sql_lab():
    # 只执行代码内固定的只读查询。绝不接收用户 SQL。
    db = sqlite3.connect(":memory:")
    try:
        db.execute("CREATE TABLE events(plant TEXT, ticket TEXT, occurred INTEGER, visible INTEGER)")
        db.executemany("INSERT INTO events VALUES(?,?,?,?)",
                       [("A","WO-1",930,950),("A","WO-2",945,972),("B","WO-1",910,930),
                        ("A","WO-3",950,960),("A","WO-4",955,None)])
        db.execute("PRAGMA query_only=ON")
        expected = Counter([("WO-1",), ("WO-3",)])
        queries = {"early":"SELECT ticket FROM events WHERE plant='A' AND occurred<=960",
                   "correct":"SELECT ticket FROM events WHERE plant='A' AND visible<=960 ORDER BY ticket DESC",
                   "wrong_scope":"SELECT ticket FROM events WHERE visible<=960"}
        out = {}
        for name,q in queries.items():
            rows = list(db.execute(q))
            out[name] = dict(query=q, rows=rows, ok=Counter(rows)==expected)
        return out
    finally:
        db.close()


def domain(out):
    earlier, edge, late = (950,960,True), (960,960,True), (972,960,False)
    suites = {"easy":[earlier], "boundary":[earlier,edge,late], "bad_label":[(972,960,True)]}
    report = {"suites":{k:execute_suite(generate_tests(v)) for k,v in suites.items()}, "sql":sql_lab()}
    write(out,"11_domain.json",report)
    return dict(killed={k:v["killed_of_3"] for k,v in report["suites"].items()},
                sql_ok={k:v["ok"] for k,v in report["sql"].items()})


def framework(out):
    package = Path(__file__).parent/"vendor"/"pocketflow"/"__init__.py"
    checksum = hashlib.sha256(package.read_bytes()).hexdigest()
    if checksum != "a05b4a3f7891e463d1d2c55bcc70363b0a81ee16923c20e1ccf8dbf7d96390a0":
        raise ValueError("PocketFlow 文件哈希异常，请比对发行包，注意 CRLF")
    from vendor.pocketflow import Flow, Node
    rows = []

    class Query(Node):
        def prep(self, shared):
            return shared
        def exec(self, state):
            state["attempts"] += 1
            state["events"].append("db")
            if state["attempts"] <= state["timeouts"]:
                raise TimeoutError("virtual")
            return "已完工"
        def post(self, shared, prep_res, exec_res):
            shared["status"] = exec_res
            return shared["route"]

    class Cite(Node):
        def post(self, shared, prep_res, exec_res):
            shared["events"].append("search")
            shared["citation"] = "A-R1"
            return "done"

    # 预先定义业务断言。这里模拟有明确联查需求的只读工单。
    specs = [
        ("control", "flow", "manual", 1, 0),
        ("node_only", "node", "manual", 1, 0),
        ("typo", "flow", "mannual", 1, 0),
        ("one_attempt", "flow", "manual", 1, 1),
        ("two_attempts", "flow", "manual", 2, 1),
        ("outage", "flow", "manual", 2, 2),
    ]
    for case_id, entry, route, attempts, timeouts in specs:
        q = Query(max_retries=attempts, wait=0)
        q.next(Cite(), action="manual")
        state = dict(events=[], route=route, attempts=0, timeouts=timeouts)
        error = result = None
        with warnings.catch_warnings(record=True) as log:
            warnings.simplefilter("always")
            try:
                result = (q if entry == "node" else Flow(start=q)).run(state)
            except TimeoutError:
                error = "TimeoutError"
        ok = (state.get("status") == "已完工" and state.get("citation") == "A-R1"
              and state["events"] == ["db"]*state["attempts"]+["search"]
              and state["attempts"] <= 2 and not error)
        rows.append(dict(case_id=case_id, entry=entry, max_retries=attempts, state=state, result=result,
                         error=error, warnings=[str(w.message) for w in log], no_exception=error is None, task_ok=ok))
    write(out,"12_pocketflow.json",dict(version="0.0.3", source_sha256=checksum, cases=rows))
    return dict(no_exception=sum(r["no_exception"] for r in rows), task_ok=sum(r["task_ok"] for r in rows),
                n=len(rows), missed=[r["case_id"] for r in rows if r["no_exception"] and not r["task_ok"]])


def run(out, stage):
    return {11:domain,12:framework}[stage](out)
