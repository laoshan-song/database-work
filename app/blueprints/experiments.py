import json
from pathlib import Path
from datetime import datetime

import psycopg
from flask import current_app, Blueprint, abort, flash, g, redirect, render_template, request, url_for

from ..db import execute, query, query_one
from ..security import login_required, paper_permissions, require_paper_view
from ..utils import as_int

bp = Blueprint("experiments", __name__)


def _paper(paper_id):
    paper = query_one("SELECT * FROM paper WHERE paper_id = %s", (paper_id,))
    if not paper:
        abort(404)
    return paper


def _parse_dt(value):
    if not value:
        return None
    value = value.replace("T", " ")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    raise ValueError(f"无法解析时间：{value}")


@bp.route("/papers/<int:paper_id>/experiments/new", methods=("GET", "POST"))
@login_required
def task_new(paper_id):
    paper = _paper(paper_id)
    if not paper_permissions(paper)["experiment"]:
        abort(403)
    if request.method == "POST":
        task_id = query_one(
            """
            INSERT INTO experiment_task (paper_id, title, purpose, scheme, metrics, created_by)
            VALUES (%s, %s, %s, %s, %s, %s) RETURNING task_id
            """,
            (paper_id, request.form["title"].strip(), request.form.get("purpose") or None,
             request.form.get("scheme") or None, request.form.get("metrics") or None,
             g.user["person_id"]),
        )["task_id"]
        flash("实验任务已创建", "success")
        return redirect(url_for("experiments.task_detail", task_id=task_id))
    return render_template("experiments/task_form.html", paper=paper, task=None)


@bp.route("/experiments/<int:task_id>")
@login_required
def task_detail(task_id):
    task = query_one(
        """
        SELECT t.*, p.title AS paper_title, p.paper_id, p.institute_id, per.name AS creator
          FROM experiment_task t
          JOIN paper p ON p.paper_id = t.paper_id
          JOIN person per ON per.person_id = t.created_by
         WHERE t.task_id = %s
        """,
        (task_id,),
    )
    if not task:
        abort(404)
    paper = _paper(task["paper_id"])
    require_paper_view(paper)
    perms = paper_permissions(paper)

    runs = query(
        """
        SELECT r.*,
               mc.name AS code_name, vc.version_no AS code_version,
               md.name AS data_name, vd.version_no AS data_version,
               mf.name AS config_name, vf.version_no AS config_version,
               ml.name AS log_name, vl.version_no AS log_version,
               (SELECT count(*) FROM experiment_result x WHERE x.run_id = r.run_id) AS result_count
          FROM experiment_run r
          JOIN material_version vc ON vc.material_version_id = r.code_version_id
          JOIN material mc ON mc.material_id = vc.material_id
          JOIN material_version vd ON vd.material_version_id = r.data_version_id
          JOIN material md ON md.material_id = vd.material_id
          LEFT JOIN material_version vf ON vf.material_version_id = r.config_version_id
          LEFT JOIN material mf ON mf.material_id = vf.material_id
          LEFT JOIN material_version vl ON vl.material_version_id = r.log_version_id
          LEFT JOIN material ml ON ml.material_id = vl.material_id
         WHERE r.task_id = %s
         ORDER BY r.started_at DESC, r.run_id DESC
        """,
        (task_id,),
    )
    results = query(
        """
        SELECT r.*, run.run_label, m.name AS result_name, mv.version_no,
               f.original_name
          FROM experiment_result r
          JOIN experiment_run run ON run.run_id = r.run_id
          JOIN material_version mv ON mv.material_version_id = r.result_version_id
          JOIN material m ON m.material_id = mv.material_id
          JOIN file_object f ON f.file_id = mv.file_id
         WHERE run.task_id = %s
         ORDER BY r.result_id DESC
        """,
        (task_id,),
    )
    versions = query(
        """
        SELECT mv.material_version_id, mv.version_no, m.name, m.material_type
          FROM material_version mv
          JOIN material m ON m.material_id = mv.material_id
         WHERE m.paper_id = %s
         ORDER BY m.material_type, m.name, mv.version_no DESC
        """,
        (paper["paper_id"],),
    )
    return render_template(
        "experiments/task_detail.html",
        task=task,
        paper=paper,
        perms=perms,
        runs=runs,
        results=results,
        versions=versions,
    )


@bp.route("/experiments/<int:task_id>/runs", methods=("POST",))
@login_required
def run_new(task_id):
    task = query_one("SELECT * FROM experiment_task WHERE task_id = %s", (task_id,))
    if not task:
        abort(404)
    paper = _paper(task["paper_id"])
    if not paper_permissions(paper)["experiment"]:
        abort(403)
    try:
        params = json.loads(request.form.get("parameters") or "{}")
        if not isinstance(params, dict):
            raise ValueError("参数必须是 JSON 对象")
    except (ValueError, json.JSONDecodeError) as exc:
        flash(f"参数格式错误：{exc}", "danger")
        return redirect(url_for("experiments.task_detail", task_id=task_id))
    if request.form.get("status", "SUCCESS") == "SUCCESS" and (not params or any(
        not request.form.get(k, "").strip() for k in ("started_at", "ended_at", "hardware_env",
                                                      "software_env", "config_version_id", "log_version_id")
    )):
        flash("成功运行需要起止时间、参数、软硬件环境、配置和日志版本。请补齐后再登记。", "warning")
        return redirect(url_for("experiments.task_detail", task_id=task_id))
    try:
        execute(
            """
            INSERT INTO experiment_run (task_id, run_label, code_version_id, data_version_id,
                                        config_version_id, log_version_id, parameters,
                                        hardware_env, software_env, started_at, ended_at,
                                        status, created_by)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                task_id,
                request.form["run_label"].strip(),
                as_int(request.form["code_version_id"]),
                as_int(request.form["data_version_id"]),
                as_int(request.form.get("config_version_id")),
                as_int(request.form.get("log_version_id")),
                json.dumps(params, ensure_ascii=False),
                request.form.get("hardware_env") or None,
                request.form.get("software_env") or None,
                _parse_dt(request.form.get("started_at")),
                _parse_dt(request.form.get("ended_at")),
                request.form.get("status") or "SUCCESS",
                g.user["person_id"],
            ),
        )
        flash("实验运行已登记（引用的版本已固定，不随材料更新变化）", "success")
    except (psycopg.errors.UniqueViolation, psycopg.errors.RaiseException,
            psycopg.errors.CheckViolation) as exc:
        flash(str(exc).splitlines()[0], "danger")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("experiments.task_detail", task_id=task_id))


@bp.route("/runs/<int:run_id>/results", methods=("POST",))
@login_required
def result_new(run_id):
    run = query_one(
        """
        SELECT r.*, t.paper_id FROM experiment_run r
          JOIN experiment_task t ON t.task_id = r.task_id
         WHERE r.run_id = %s
        """,
        (run_id,),
    )
    if not run:
        abort(404)
    paper = _paper(run["paper_id"])
    if not paper_permissions(paper)["experiment"]:
        abort(403)
    try:
        execute(
            """
            INSERT INTO experiment_result (run_id, result_version_id, metric_summary,
                                           paper_figure_no, conclusion)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (run_id, as_int(request.form["result_version_id"]),
             request.form.get("metric_summary") or None,
             request.form.get("paper_figure_no") or None,
             request.form.get("conclusion") or None),
        )
        flash("实验结果已登记并关联到具体运行", "success")
    except (psycopg.errors.UniqueViolation, psycopg.errors.RaiseException,
            psycopg.errors.CheckViolation) as exc:
        flash(str(exc).splitlines()[0], "danger")
    return redirect(url_for("experiments.task_detail", task_id=run["task_id"]))


@bp.route("/trace")
@login_required
def trace():
    figure = (request.args.get("figure") or "").strip()
    keyword = (request.args.get("keyword") or "").strip()
    sql = ["SELECT * FROM v_result_trace WHERE fn_can_view_material(%s,result_version_id)"]
    params = [g.user["account_id"]]
    if figure:
        sql.append(" AND regexp_replace(paper_figure_no, '[[:space:]　]+', '', 'g') ILIKE %s")
        params.append("%" + "".join(figure.split()) + "%")
    if keyword:
        sql.append(" AND (paper_title ILIKE %s OR result_name ILIKE %s OR conclusion ILIKE %s OR metric_summary ILIKE %s)")
        params += [f"%{keyword}%"] * 4
    sql.append(" ORDER BY started_at DESC")
    rows = query("".join(sql), params)
    return render_template("experiments/trace.html", rows=rows,
                           figure=figure, keyword=keyword)


@bp.route("/trace/<int:result_id>")
@login_required
def trace_detail(result_id):
    row = query_one("SELECT * FROM v_result_trace WHERE result_id = %s AND fn_can_view_material(%s,result_version_id)", (result_id, g.user["account_id"]))
    if not row:
        abort(404)
    alternatives = query("""
        SELECT result_id, run_label, result_version_no, metric_summary,
               software_env, hardware_env, parameters FROM v_result_trace
         WHERE task_id=%s AND paper_figure_no = %s
           AND fn_can_view_material(%s,result_version_id) ORDER BY started_at,result_id
    """, (row["task_id"], row["paper_figure_no"], g.user["account_id"]))
    files = query("""
        SELECT mv.material_version_id AS id, mv.version_no, f.original_name, f.sha256,
               f.storage_key, f.size_bytes, m.material_type, fn_access_mode(%s,mv.material_version_id) AS mode
          FROM material_version mv JOIN material m USING(material_id) JOIN file_object f USING(file_id)
         WHERE mv.material_version_id=ANY(%s)
    """, (g.user["account_id"], [row[k+"_version_id"] for k in ("code","data","config","log","result")]))
    files = {f["id"]: f for f in files if f["mode"]}
    result = files.get(row["result_version_id"])
    curve = []
    # 只为有直接访问权的用户预览小型 JSON，限次授权必须通过下载接口。
    if result and result["mode"] in ("AUTHOR","PUBLIC","INSTITUTE") and result["size_bytes"]<=65536:
        try:
            data = json.loads((current_app.config["UPLOAD_DIR"] / result["storage_key"]).read_bytes())
            epochs, values = data["epochs"], data["validation_accuracy"]
            if (isinstance(epochs,list) and isinstance(values,list) and 2<=len(epochs)==len(values)<=100
                    and all(type(e) is int and 0<=e<=1000000 for e in epochs)
                    and all(isinstance(v,(int,float)) and 0<=v<=1 for v in values)
                    and all(x<y for x,y in zip(epochs,epochs[1:]))):
                curve = [(48+464*(e-epochs[0])/(epochs[-1]-epochs[0]), 178-150*v, e, round(100*v,1))
                         for e,v in zip(epochs,values)]
        except (OSError, ValueError, TypeError, KeyError, RecursionError):
            pass
    comparison = []
    if len(alternatives) > 1 and row["paper_figure_no"]:
        for key, label in [("metric_summary", "实验指标"), ("software_env", "软件环境"),
                           ("hardware_env", "硬件环境")]:
            values = [item[key] or "—" for item in alternatives]
            comparison.append((label, values, len(set(values)) > 1))
        keys = sorted({k for item in alternatives for k in item["parameters"]})
        labels = {"seed": "随机种子", "lr": "学习率", "epochs": "训练轮数", "batch_size": "批大小"}
        for key in keys:
            values = [json.dumps(item["parameters"][key], ensure_ascii=False, sort_keys=True)
                      if key in item["parameters"] else "—" for item in alternatives]
            comparison.append((labels.get(key, key), values, len(set(values)) > 1))
        comparison.sort(key=lambda field: not field[2])
    return render_template("experiments/trace_detail.html", r=row, files=files, curve=curve,
                           alternatives=alternatives, comparison=comparison)
