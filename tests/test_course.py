"""任务书第七节。独立库内从录入到归档，所有业务写入均使用真实 Flask 路由。"""
import io
import json
import os
from pathlib import Path


def test_course_sequence(client, login, db):
    assets = Path(__file__).resolve().parents[1] / "db" / "demo" / "p1"
    output = os.getenv("SRDP_EVIDENCE")
    events = []

    def check(label, actual, expected):
        assert actual == expected, (label, actual, expected)
        events.append([label, str(actual)])

    def capture(name, url):
        response = client.get(url)
        assert response.status_code == 200, (name, response.status_code)
        if output:
            target = Path(output)
            target.mkdir(parents=True, exist_ok=True)
            (target / (name + ".html")).write_bytes(response.data)
        return response.get_data(as_text=True)

    def post(url, **data):
        response = client.post(url, data=data)
        assert response.status_code == 302, (url, response.status_code)
        return response.location

    def one(sql, *args):
        return db.execute(sql, args).fetchone()

    def file(name):
        source = (assets.parent / "acceptance" if name.startswith("manuscript") else assets) / name
        return io.BytesIO(source.read_bytes()), name

    def state(b, status, count):
        row = one("""SELECT status, author_count,
                 (SELECT count(*) FROM confirmation WHERE batch_id=b.batch_id
                  AND is_current AND action='CONFIRM') AS n
                 FROM submission_batch b WHERE batch_id=%s""", int(b.split("/")[-1]))
        check(b + " 状态与有效确认", (row["status"], row["n"], row["author_count"]),
              (status, count, 4))

    login("admin")
    post("/institutes/1/edit", name="智能计算研究所", code="INST-01", head_person_id=1,
         intro="开展模型评估与数据复现实验", contact_email="office@example.org")
    check("研究所负责人", one("SELECT head_person_id AS id FROM institute WHERE institute_id=1")["id"], 1)
    capture("org", "/institutes/1")
    person = post("/persons/new", home_institute_id=1, employee_no="S2612", name="林珊",
                  email="linshan@example.org", person_category="STUDENT", title_grade="硕士二年级",
                  join_date="2025-09-01")
    post(person + "/accounts", username="linshan", password="Demo@2026")
    assert "linshan" in capture("person", person)
    login("linshan")
    paper = post("/papers/new", title="分类模型验证集准确率的复现实验", institute_id=1,
                 visibility_level="RESTRICTED", abstract="比较两次训练的验证准确率，保留图3的输入和环境。",
                 keywords="数据版本，实验复现", research_field="机器学习")
    pid = int(paper.split("/")[-1])
    for author in (3, 4, 5):
        post(paper + "/authors", person_id=author,
             affiliation_text="华东数据科技有限公司" if author == 5 else "智能计算研究所")
    capture("team", paper)
    check("作者数、外部人数、通讯作者数", tuple(one("""SELECT count(*),sum(is_external::int) ext,
          sum(is_corresponding::int) cor FROM paper_author WHERE paper_id=%s""", pid).values()), (4, 1, 1))
    post(paper + "/versions", file=file("manuscript_v1.pdf"), change_note="首次提交")
    capture("paper", paper)
    for kind, label, path in [
        ("CODE", "分析代码", "analysis.py"), ("RAW_DATA", "实验原始数据", "raw_data.csv"),
        ("CONFIG", "训练配置", "config.yaml"), ("LOG", "运行日志", "run_r1.log"),
        ("RESULT", "验证指标", "metrics_v1.json"), ("NOTES", "运行环境说明", "env_v1.md")]:
        post(paper + "/materials", name=label, material_type=kind, file=file(path))
    capture("materials", paper)

    def latest():
        return {r["material_type"]: r for r in db.execute(
            "SELECT * FROM v_material_version WHERE paper_id=%s AND is_latest", (pid,))}

    versions = latest()
    check("首轮材料类别数", len(versions), 6)
    task = post(paper + "/experiments/new", title="验证集分类实验", purpose="重现图3",
                scheme="固定训练轮数，记录随机种子", metrics="验证准确率与 F1")

    def run(n):
        ids = {k: v["material_version_id"] for k, v in latest().items()}
        label = f"R{n}"
        post(task + "/runs", run_label=label, code_version_id=ids["CODE"],
             data_version_id=ids["RAW_DATA"], config_version_id=ids["CONFIG"],
             log_version_id=ids["LOG"], hardware_env="NVIDIA A100 40GB",
             software_env="Python 3.12.4 / PyTorch 2.4.1" + (" / CUDA 12.4 / Driver 550.54" if n == 2 else ""),
             status="SUCCESS", started_at=f"2026-11-1{n}T09:00", ended_at=f"2026-11-1{n}T11:" + ("35" if n == 1 else "48"),
             parameters=json.dumps(dict(seed=42 if n == 1 else 2026, lr=0.001, epochs=50, batch_size=32)))
        rid = one("SELECT run_id FROM experiment_run WHERE task_id=%s AND run_label=%s",
                  int(task.split("/")[-1]), label)["run_id"]
        post(f"/runs/{rid}/results", result_version_id=ids["RESULT"], paper_figure_no="图3",
             metric_summary="准确率 0.923" if n == 1 else "准确率 0.926")
        return one("SELECT result_id FROM experiment_result WHERE run_id=%s", rid)["result_id"]

    first_result = run(1)
    capture("task", task)
    capture("trace1", "/trace/" + str(first_result))
    first = post(paper + "/batches")
    post(first + "/start")
    state(first, "PENDING_AUTHORS", 0)
    capture("start", first)
    people = ("linshan", "wangqiang", "chenjing", "zhaolei")

    def confirm(b, i):
        login(people[i])
        post(b + "/confirm", action="CONFIRM", comment="已核对本轮名单及文件")
        state(b, "READY_TO_SUBMIT" if i == 3 else "PENDING_AUTHORS", i + 1)

    for i in range(3):
        confirm(first, i)
        capture("vote" + str(i), first)
    login("linshan")
    post(first + "/submit")
    assert "仍有作者未确认" in capture("deny1", first)
    login("admin")
    capture("progress", "/admin?status=PENDING_AUTHORS")
    post(first + "/accept")
    assert "不能受理" in capture("deny2", first)
    post(first + "/review", decision="APPROVE", comment="提前审核测试")
    assert "尚未受理" in capture("deny3", first)
    post(first + "/review", decision="RETURN", comment="提前退回测试")
    assert "尚未受理" in capture("deny4", first)
    state(first, "PENDING_AUTHORS", 3)
    bid = int(first.split("/")[-1])
    check("提前操作后的审核记录数", one("SELECT count(*) n FROM admin_review WHERE batch_id=%s", bid)["n"], 0)
    confirm(first, 3)
    login("linshan")
    capture("ready", first)
    post(first + "/submit")
    state(first, "PENDING_ADMIN", 4)
    login("admin")
    capture("submitted", first)
    post(first + "/accept")
    state(first, "UNDER_REVIEW", 4)
    capture("accepted", first)
    reason = "缺少 CUDA 和显卡驱动版本，请补全运行环境说明。"
    post(first + "/review", decision="RETURN", comment=reason)
    state(first, "RETURNED", 4)
    login("linshan")
    assert reason in capture("returned", first)

    def update(kind, name, note):
        mid = versions[kind]["material_id"]
        post(f"{paper}/materials/{mid}/versions", file=file(name), change_note=note)

    update("NOTES", "env_v2.md", "补齐 CUDA 12.4 和驱动 550.54")
    update("LOG", "run_r2.log", "记录第二次运行")
    update("RESULT", "metrics_v2.json", "补充第二次验证指标")
    post(paper + "/versions", file=file("manuscript_v2.pdf"), stage="REVISION", change_note="更新图3")
    result = run(2)
    capture("amended", paper)
    second = post(paper + "/batches")
    post(second + "/start")
    state(second, "PENDING_AUTHORS", 0)
    capture("reset", second)
    capture("newtrace", f"/trace/{result}")
    for i in range(4):
        confirm(second, i)
        capture("again" + str(i), second)
    login("linshan")
    post(second + "/submit")
    capture("pending2", second)
    state(second, "PENDING_ADMIN", 4)
    login("admin")
    post(second + "/accept")
    state(second, "UNDER_REVIEW", 4)
    capture("review2", second)
    post(second + "/review", decision="APPROVE", comment="关键版本齐全，同意归档")
    state(second, "ARCHIVED", 4)
    capture("archived", second)
    login("linshan")
    state(first, "RETURNED", 4)
    old = capture("old", first)
    assert reason in old and "CUDA 12.4" not in old and "Python 3.12.4" in old
    check("旧批次环境说明版本", one("SELECT version_no_snapshot AS v FROM batch_material WHERE batch_id=%s AND material_type='NOTES'", bid)["v"], 1)
    capture("compare", first + "/compare/" + second.split("/")[-1])
    raw = versions["RAW_DATA"]["material_version_id"]
    url = f"/materials/{raw}/download"
    login("sunhao")
    check("原始数据 V1 授权前", client.get(url).status_code, 403)
    post(f"/access/apply/{raw}", reason="复现图3，仅用于课程验证")
    capture("applied", "/access")
    request_id = one("SELECT request_id FROM access_request WHERE material_version_id=%s", raw)["request_id"]
    login("admin")
    capture("inbox", "/admin/access")
    post(f"/admin/access/{request_id}/decide", decision="approve", days=7, max_downloads=3, comment="仅批准该版本，七天内限三次")
    login("sunhao")
    response = client.get(url)
    check("批准后原始数据 V1", response.status_code, 200)
    assert response.data == (assets / "raw_data.csv").read_bytes()
    code = versions["CODE"]["material_version_id"]
    check("未授权代码", client.get(f"/materials/{code}/download").status_code, 403)
    capture("granted", "/access")
    login("linshan")
    update("RAW_DATA", "raw_data.csv", "授权隔离对照版本，不改变已归档内容")
    v2 = latest()["RAW_DATA"]["material_version_id"]
    assert v2 != raw
    login("sunhao")
    check("未授权原始数据 V2", client.get(f"/materials/{v2}/download").status_code, 403)
    login("linshan")
    trace = capture("trace", f"/trace/{result}")
    for token in ["R2", "CUDA 12.4", "2026", "analysis.py", "config.yaml", "run_r2.log", "raw_data.csv", "metrics_v2.json"]:
        assert token in trace, token
    check("更新后图3仍指向原始数据 V1", one("SELECT data_version_id FROM v_result_trace WHERE result_id=%s", result)["data_version_id"], raw)
    if output:
        (Path(output) / "checks.json").write_text(json.dumps(events, ensure_ascii=False, indent=2), encoding="utf8")


def test_only_self_and_external_scope(client, login, db, draft_batch):
    _, bid = draft_batch()
    assert db.execute("SELECT * FROM sp_start_confirmation(%s,2)", (bid,)).fetchone()["ok"]
    login("zhaolei")
    client.post(f"/batches/{bid}/confirm", data={"action": "CONFIRM", "person_id": 2})
    assert db.execute("SELECT person_id FROM confirmation WHERE batch_id=%s AND is_current",
                      (bid,)).fetchall() == [{"person_id": 5}]
    other = db.execute("SELECT material_version_id FROM v_material_version WHERE paper_id=2 AND material_type='RAW_DATA'").fetchone()
    assert client.get(f"/materials/{other['material_version_id']}/download").status_code == 403


def test_confirm_withdraw_and_reconfirm(db, ready_batch):
    _, bid = ready_batch()
    for action, expected in [("WITHDRAW", "PENDING_AUTHORS"), ("CONFIRM", "READY_TO_SUBMIT")]:
        assert db.execute("SELECT * FROM sp_record_confirmation(%s,5,%s,NULL)",
                          (bid, action)).fetchone()["ok"]
        assert db.execute("SELECT status FROM submission_batch WHERE batch_id=%s",
                          (bid,)).fetchone()["status"] == expected
    assert db.execute("""SELECT count(*) AS history, count(*) FILTER (WHERE is_current) AS active
                         FROM confirmation WHERE batch_id=%s AND person_id=5""",
                      (bid,)).fetchone() == {"history": 3, "active": 1}


def test_withdraw_cutoff(db, ready_batch):
    for accepted in (False, True):
        _, bid = ready_batch()
        assert db.execute("SELECT * FROM sp_submit_batch(%s,2)", (bid,)).fetchone()["ok"]
        if accepted:
            assert db.execute("SELECT * FROM sp_accept_batch(%s,1)", (bid,)).fetchone()["ok"]
        assert db.execute("SELECT * FROM sp_withdraw_batch(%s,2)", (bid,)).fetchone()["ok"] is not accepted
        assert db.execute("SELECT status FROM submission_batch WHERE batch_id=%s", (bid,)).fetchone()["status"] == (
            "UNDER_REVIEW" if accepted else "WITHDRAWN")
