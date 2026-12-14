"""任务书第七节的补充验收。所有写操作仅使用 pytest 独立库。"""
import psycopg
import pytest


def op(db, sql, *args):
    return db.execute("SELECT * FROM " + sql, args).fetchone()


def confirm_all(db, bid):
    assert op(db, "sp_start_confirmation(%s,2)", bid)["ok"]
    for pid in (2, 3, 4, 5):
        assert op(db, "sp_record_confirmation(%s,%s,'CONFIRM','已核对')", bid, pid)["ok"]


def test_missing_run(db, draft_batch):
    _, bid = draft_batch()
    db.execute("DELETE FROM batch_experiment WHERE batch_id=%s", (bid,))
    confirm_all(db, bid)
    assert op(db, "sp_submit_batch(%s,2)", bid)["code"] == "INCOMPLETE_RUN"


def test_submit_failure_rolls_back(db, ready_batch):
    _, bid = ready_batch()
    with pytest.raises(psycopg.errors.RaiseException, match="模拟通知失败"):
        with db.transaction():
            db.execute("""
                CREATE FUNCTION pg_temp.fail_notice() RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN RAISE EXCEPTION '模拟通知失败'; END; $$;
                CREATE TRIGGER fail_notice BEFORE INSERT ON notification
                FOR EACH ROW EXECUTE FUNCTION pg_temp.fail_notice()
            """)
            db.execute("CALL submit_for_review(%s,2,NULL,NULL,NULL)", (bid,))
    row = db.execute("SELECT status, submitted_at FROM submission_batch WHERE batch_id=%s", (bid,)).fetchone()
    assert row == {"status": "READY_TO_SUBMIT", "submitted_at": None}
    assert not db.execute("SELECT FROM audit_log WHERE object_type='submission_batch' AND object_id=%s AND action='SUBMIT'", (str(bid),)).fetchone()


def test_another_round(db, ready_batch, login, client):
    paper, first = ready_batch()
    assert op(db, "sp_submit_batch(%s,2)", first)["ok"]
    assert op(db, "sp_accept_batch(%s,7)", first)["code"] == "FORBIDDEN"
    assert op(db, "sp_accept_batch(%s,1)", first)["ok"]
    assert op(db, "sp_review_batch(%s,1,'RETURN','补充软件版本')", first)["ok"]
    db.execute("UPDATE paper SET title='修订版本' WHERE paper_id=%s", (paper,))
    db.execute("DELETE FROM paper_author WHERE paper_id=%s AND person_id=5", (paper,))
    assert op(db, "sp_create_batch(%s,2,NULL)", paper)["ok"]
    second = db.execute("SELECT batch_id FROM submission_batch WHERE paper_id=%s AND round_no=2",(paper,)).fetchone()["batch_id"]
    assert op(db,"sp_start_confirmation(%s,2)",second)["ok"]
    states = db.execute("SELECT author_count,confirmed_count FROM v_batch_progress WHERE paper_id=%s ORDER BY round_no",(paper,)).fetchall()
    assert [(r["author_count"], r["confirmed_count"]) for r in states] == [(4,4),(3,0)]
    login("zhaolei")
    assert "补充软件版本" in client.get(f"/batches/{first}").get_data(as_text=True)
    assert client.get(f"/batches/{second}").status_code == 403


def test_grant_is_version_specific(db, ready_batch, client, login):
    paper, bid = ready_batch(visibility="RESTRICTED")
    for sql in ["sp_submit_batch(%s,2)", "sp_accept_batch(%s,1)", "sp_review_batch(%s,1,'APPROVE','通过')"]:
        assert op(db,sql,bid)["ok"]
    v1 = db.execute("SELECT material_version_id FROM batch_material WHERE batch_id=%s AND material_type='RAW_DATA'",(bid,)).fetchone()["material_version_id"]
    login("sunhao")
    assert client.get(f"/materials/{v1}/download").status_code == 403
    client.post(f"/access/apply/{v1}",data={"reason":"验证复现"})
    req = db.execute("SELECT request_id FROM access_request WHERE material_version_id=%s",(v1,)).fetchone()["request_id"]
    login("admin")
    client.post(f"/admin/access/{req}/decide",data={"decision":"approve","days":7,"max_downloads":3})
    v2 = db.execute("""INSERT INTO material_version(material_id,version_no,file_id,created_by)
                       SELECT material_id,2,file_id,2 FROM material_version WHERE material_version_id=%s
                       RETURNING material_version_id""",(v1,)).fetchone()["material_version_id"]
    login("sunhao")
    assert client.get(f"/materials/{v1}/download").status_code == 200
    assert client.get(f"/materials/{v2}/download").status_code == 403
    assert f"/access/apply/{v2}\"" not in client.get("/access/browse").get_data(as_text=True)


def test_admin_early_review_and_author_todo(db, draft_batch, login, client):
    _, bid = draft_batch()
    assert op(db,"sp_start_confirmation(%s,2)",bid)["ok"]
    for pid in (2,3,4):
        assert op(db,"sp_record_confirmation(%s,%s,'CONFIRM','')",bid,pid)["ok"]
    assert not op(db,"sp_accept_batch(%s,1)",bid)["ok"]
    assert not op(db,"sp_review_batch(%s,1,'APPROVE','')",bid)["ok"]
    login("admin")
    assert "未确认：赵磊" in client.get("/admin?status=PENDING_AUTHORS").get_data(as_text=True)
    login("zhaolei")
    assert f"/batches/{bid}#actions" in client.get("/").get_data(as_text=True)
    client.post(f"/batches/{bid}/confirm",data={"action":"DISPUTE","comment":"数据缺失"})
    login("admin")
    assert "异议：赵磊" in client.get("/admin?status=DISPUTED").get_data(as_text=True)


def test_org_profile(client, login):
    login("ops")
    response = client.post("/institutes/new",data={"name":"验收研究所","code":"QA-01"},follow_redirects=True)
    assert "研究所资料已保存" in response.get_data(as_text=True)
    login("admin")
    assert client.post("/institutes/2/edit",data={"name":"其他所","code":"QA-02"}).status_code == 403


@pytest.mark.parametrize("username,paths", [
    ("lina", ["/papers?q=赵磊","/papers/1","/trace","/trace/2","/batches/1/compare/2","/manuscripts/1/download"]),
    ("admin", ["/admin","/admin/access","/institutes/1","/admin/access?status=APPROVED"]),
    ("sunhao", ["/access","/access/browse"]),
])
def test_workspaces(client, login, username, paths):
    login(username)
    home = client.get("/").get_data(as_text=True)
    assert "我的论文" in home and "课堂演示" not in home
    for path in paths:
        assert client.get(path).status_code == 200, path


def test_empty_and_duplicate(db, make_paper, ready_batch):
    paper = make_paper(authors=())
    assert op(db, "sp_create_batch(%s,2,NULL)",paper)["code"] == "NO_AUTHOR"
    _, bid = ready_batch()
    assert op(db, "sp_record_confirmation(%s,2,'CONFIRM','重复')",bid)["code"] == "NOOP"
    assert db.execute("SELECT count(*) AS n FROM confirmation WHERE batch_id=%s",(bid,)).fetchone()["n"] == 4


def test_new_project_through_forms(client, login, db):
    from io import BytesIO

    login("admin")
    response = client.post("/persons/new", data=dict(home_institute_id=1, employee_no="QA2026",
        name="测试研究员", email="qa2026@example.org"))
    assert response.status_code == 302
    person_url = response.location
    client.post(person_url+"/accounts", data=dict(username="qa2026", password="Demo@2026"))
    login("qa2026")
    response = client.post("/papers/new", data=dict(institute_id=1, title="复现实验验收项目"))
    paper_url = response.location
    assert paper_url.startswith("/papers/")
    for author in (3,4,5):
        client.post(paper_url+"/authors",data={"person_id":author})
    client.post(paper_url+"/versions", data={"file":(BytesIO(b"paper"),"paper.txt")})
    for kind in ("RAW_DATA","CODE","CONFIG","LOG","RESULT"):
        client.post(paper_url+"/materials", data={"file":(BytesIO(kind.encode()),kind+".txt"),
            "material_type":kind,"name":kind})
    pid = int(paper_url.split("/")[-1])
    ids = {r["material_type"]:r["material_version_id"] for r in db.execute(
        "SELECT * FROM v_material_version WHERE paper_id=%s",(pid,))}
    task = client.post(paper_url+"/experiments/new", data=dict(title="基线",purpose="复现",scheme="固定种子",metrics="准确率"))
    client.post(task.location+"/runs",data=dict(run_label="R1",code_version_id=ids["CODE"],
        data_version_id=ids["RAW_DATA"],config_version_id=ids["CONFIG"],log_version_id=ids["LOG"],
        parameters='{"seed":42}',hardware_env="CPU",software_env="Python 3.12",status="SUCCESS",
        started_at="2026-11-19T12:00",ended_at="2026-11-19T12:30"))
    run = db.execute("SELECT run_id FROM experiment_run WHERE task_id=%s",(int(task.location.split("/")[-1]),)).fetchone()
    client.post(f"/runs/{run['run_id']}/results",data={"result_version_id":ids["RESULT"], "paper_figure_no":"图1"})
    batch = client.post(paper_url+"/batches")
    bid = int(batch.location.split("/")[-1])
    assert db.execute("SELECT author_count,fn_complete_run(batch_id) AS ready FROM submission_batch WHERE batch_id=%s",(bid,)).fetchone() == {"author_count":4,"ready":True}
    assert "发起作者确认" in client.get(batch.location).get_data(as_text=True)


def test_revision_to_trace(client, login):
    login("lina")
    assert "对比两次提交" in client.get("/").get_data(as_text=True)
    diff = client.get("/batches/2/compare/1").get_data(as_text=True)
    assert "缺少关键软件版本" in diff and "CUDA 12.4" in diff and "/trace/2" in diff
    for result, metric, log in [(1, "92.3%", "run_r1.log"), (2, "92.6%", "run_r2.log")]:
        page = client.get(f"/trace/{result}").get_data(as_text=True)
        assert metric in page and log in page and "/trace/1" in page and "/trace/2" in page
    login("sunhao")
    assert client.get("/trace/2").status_code == 404


def test_portal_and_guide(client, login):
    for path in ("/", "/home"):
        page = client.get(path).get_data(as_text=True)
        assert 'href="/login"' in page and 'href="/guide"' not in page
    guide = client.get("/guide").get_data(as_text=True)
    assert "lina" in guide and 'href="/trace/2"' in guide
    assert guide.count("<figure>") == 12
    assert client.get("/static/manual/desk.webp").status_code == 200
    signin = client.get("/login").get_data(as_text=True)
    assert "课程账号" not in signin and "/guide" not in signin and "/demo" not in signin
    case = client.get("/demo").get_data(as_text=True)
    assert "<iframe" in case and "操作" in case and "讲解" in case
    login("lina")
    assert "我的工作台" in client.get("/home").get_data(as_text=True)
    dashboard = client.get("/").get_data(as_text=True)
    assert "我的论文" in dashboard and "查图表来源" in dashboard and "找文件" in dashboard
    assert 'href="/demo"' not in dashboard and 'href="/guide"' not in dashboard


def test_figure_search_and_comparison(client, login):
    login("lina")
    matches = client.get("/trace", query_string={"figure": "图 3"}).get_data(as_text=True)
    assert '/trace/2' in matches and '/trace/1' in matches and '/trace/3' not in matches
    detail = client.get("/trace/2").get_data(as_text=True)
    assert "对比 2 次实验" in detail and "随机种子" in detail
    assert "<td>42</td>" in detail and "<td>2026</td>" in detail
    assert "没有匹配" in client.get("/trace?figure=999999").get_data(as_text=True)
