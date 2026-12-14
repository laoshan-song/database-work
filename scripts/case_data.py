"""Generate the teaching example only from the disposable Pages database."""
from psycopg.rows import dict_row

QUERIES = [
    """SELECT person_name, current_state
FROM v_confirmation_detail
WHERE batch_id = 2
ORDER BY author_order""",
    """SELECT b.round_no, b.status, r.comment
FROM submission_batch b
JOIN admin_review r USING (batch_id)
WHERE b.paper_id = 1 AND r.action IN ('RETURN', 'APPROVE')
ORDER BY b.round_no""",
    """SELECT r.run_label, e.metric_summary, r.parameters->>'seed' AS seed,
       r.software_env, f.storage_key, r.data_version_id, r.code_version_id
FROM experiment_result e
JOIN experiment_run r USING (run_id)
JOIN material_version m ON m.material_version_id = r.log_version_id
JOIN file_object f USING (file_id)
WHERE e.result_id IN (1, 2)
ORDER BY r.run_id""",
    """SELECT p.name, m.name AS filename, v.version_no, g.download_count,
       g.max_downloads, g.valid_to::date - g.valid_from::date AS days
FROM v_access_grant_status g
JOIN account a USING (account_id)
JOIN person p USING (person_id)
JOIN material_version v USING (material_version_id)
JOIN material m USING (material_id)
WHERE g.grant_id = 1"""
]


def sample(db):
    with db.cursor(row_factory=dict_row) as cur:
        data = [cur.execute(q).fetchall() for q in QUERIES]
        changed = cur.execute("""
            SELECT b.material_name_snapshot AS name, a.version_no_snapshot AS old,
                   b.version_no_snapshot AS new
            FROM batch_material a JOIN batch_material b USING (material_name_snapshot)
            WHERE a.batch_id=1 AND b.batch_id=2
              AND a.material_version_id <> b.material_version_id
            ORDER BY b.material_version_id
        """).fetchall()
    authors, reviews, runs, grants = data
    assert len(authors) == 4 and all(a["current_state"] == "CONFIRM" for a in authors)
    assert [r["status"] for r in reviews] == ["RETURNED", "ARCHIVED"]
    assert len(changed) == 3 and len(grants) == 1 and len(runs) == 2
    assert all(r["data_version_id"] == 2 and r["code_version_id"] == 1 for r in runs)
    # Exercise the real function in a rolled-back transaction on the disposable database.
    grant = grants[0]
    attempts = []
    with db.transaction(force_rollback=True):
        for n in range(grant["download_count"] + 1, grant["max_downloads"] + 2):
            ok, code, message = db.execute("SELECT * FROM sp_register_download(1)").fetchone()
            count = db.execute("SELECT download_count FROM access_grant WHERE grant_id=1").fetchone()[0]
            assert ok == (n <= grant["max_downloads"]) and count == min(n, grant["max_downloads"])
            attempts.append(dict(n=n, message=message, count=count, code=code))
    assert attempts[-1]["code"] == "EXHAUSTED"
    assert db.execute("SELECT download_count FROM access_grant WHERE grant_id=1").fetchone()[0] == grant["download_count"]
    return dict(attempts=attempts, authors=authors, reviews=reviews, runs=runs, grant=grants[0],
                changed=changed, queries=QUERIES)
