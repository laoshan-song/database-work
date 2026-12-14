from flask import Blueprint, current_app, g, redirect, render_template, request, url_for

from ..db import execute, query, query_one, scalar
from ..security import login_required

bp = Blueprint("main", __name__)


@bp.get("/demo")
def example():
    # Keep the public example separate from real submissions and permissions.
    return redirect("https://laoshan-song.github.io/database-work/demo.html")


@bp.get("/home")
def home():
    return render_template("portal.html", guide=False, **portal_options())


@bp.get("/guide")
def guide():
    return render_template("portal.html", guide=True, **portal_options())


def portal_options():
    return {"static_site": current_app.config.get("PAGES_EXPORT", False),
            "platform_url": current_app.config.get("PLATFORM_URL", "")}


@bp.route("/")
def dashboard():
    if not g.user:
        return home()
    person_id = g.user["person_id"]
    account_id = g.user["account_id"]

    todos = query(
        "SELECT * FROM v_author_todo WHERE person_id = %s ORDER BY frozen_at DESC",
        (person_id,),
    )
    projects = query("""
        SELECT v.*, (SELECT b.batch_id FROM submission_batch b
                       WHERE b.paper_id=v.paper_id AND b.round_no=v.current_round-1
                         AND (v.owner_person_id=%s OR EXISTS (SELECT FROM batch_author ba
                              WHERE ba.batch_id=b.batch_id AND ba.person_id=%s))) AS previous_id,
                       (SELECT string_agg(d.person_name,'、' ORDER BY d.author_order)
                       FROM v_confirmation_detail d WHERE d.batch_id=v.current_batch_id
                        AND d.current_state IN ('PENDING','WITHDRAW')) AS waiting
          FROM v_submission_overview v
         WHERE v.owner_person_id=%s
            OR EXISTS (SELECT FROM paper_author WHERE person_id=%s AND paper_id=v.paper_id)
            OR EXISTS (SELECT FROM paper_maintainer WHERE person_id=%s AND paper_id=v.paper_id AND revoked_at IS NULL)
         ORDER BY v.last_updated_at DESC NULLS LAST, v.paper_id
    """, (person_id, person_id, person_id, person_id, person_id))
    owned = [p for p in projects if p["owner_person_id"] == person_id]
    notifications = query(
        "SELECT * FROM notification WHERE account_id = %s ORDER BY created_at DESC LIMIT 12",
        (account_id,),
    )
    unread = scalar(
        "SELECT count(*) FROM notification WHERE account_id = %s AND read_at IS NULL",
        (account_id,),
    )
    my_requests = query(
        """
        SELECT ar.*, m.name AS material_name, mv.version_no, p.title,
               s.grant_status, s.scope
          FROM access_request ar
          JOIN material_version mv ON mv.material_version_id = ar.material_version_id
          JOIN material m ON m.material_id = mv.material_id
          JOIN paper p ON p.paper_id = m.paper_id
          LEFT JOIN v_access_grant_status s ON s.request_id = ar.request_id
         WHERE ar.requester_account_id = %s
         ORDER BY ar.created_at DESC
         LIMIT 8
        """,
        (account_id,),
    )

    admin_batches = []
    pending_access = []
    scopes = g.user["admin_institutes"]
    if scopes:
        admin_batches = query("""
            SELECT b.*, b.title_snapshot AS title, v.confirmed_count AS confirmed
              FROM submission_batch b JOIN v_batch_progress v USING(batch_id)
             WHERE b.institute_id=ANY(%s) AND b.status IN ('PENDING_ADMIN','UNDER_REVIEW')
             ORDER BY b.submitted_at
        """, (scopes,))
        pending_access = query("""
            SELECT ar.*, per.name AS requester, m.name AS material_name, p.title
              FROM access_request ar JOIN account a ON a.account_id=ar.requester_account_id
              JOIN person per USING(person_id) JOIN material_version mv USING(material_version_id)
              JOIN material m USING(material_id) JOIN paper p USING(paper_id)
             WHERE ar.status='PENDING' AND p.institute_id=ANY(%s) ORDER BY ar.created_at
        """, (scopes,))

    return render_template(
        "dashboard.html",
        todos=todos,
        projects=projects,
        owned=owned,
        notifications=notifications,
        unread=unread,
        my_requests=my_requests,
        admin_batches=admin_batches,
        pending_access=pending_access,
    )


@bp.route("/notifications/read", methods=("POST",))
@login_required
def read_notifications():
    execute(
        "UPDATE notification SET read_at = now() WHERE account_id = %s AND read_at IS NULL",
        (g.user["account_id"],),
    )
    return redirect(request.referrer or url_for("main.dashboard"))


@bp.route("/notifications/<int:notification_id>/open")
@login_required
def open_notification(notification_id):
    row = query_one(
        "SELECT * FROM notification WHERE notification_id = %s AND account_id = %s",
        (notification_id, g.user["account_id"]),
    )
    if row:
        execute("UPDATE notification SET read_at = COALESCE(read_at, now()) WHERE notification_id = %s",
                (notification_id,))
        if row["link_url"]:
            return redirect(row["link_url"])
    return redirect(url_for("main.dashboard"))
