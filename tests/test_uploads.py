from io import BytesIO

def test_duplicate_material_upload_removes_unregistered_file(app, client, login, make_paper):
    login("lina")
    paper_id = make_paper()
    upload_dir = app.config["UPLOAD_DIR"]

    def upload():
        return client.post(
            f"/papers/{paper_id}/materials",
            data={"name": "重复上传回归", "file": (BytesIO(b"new source"), "source.txt")},
            content_type="multipart/form-data",
        )

    assert upload().status_code == 302
    assert any(p.name.endswith("_source.txt") for p in upload_dir.rglob("*"))
    stored = {p for p in upload_dir.rglob("*") if p.is_file()}
    assert upload().status_code == 302
    assert {p for p in upload_dir.rglob("*") if p.is_file()} == stored
