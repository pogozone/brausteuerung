def test_design_form(front, http_backend):
    client = front.test_client()
    path = "/rezepte/admin/role-system/"
    assert client.post(path, data=dict(name="Porter", content="Malz", theme="stout")).status_code == 303
    item = client.get("/rezepte/designs/").json["roles"][0]
    assert item["theme"] == "stout"
    assert "content" not in item
    page = client.get(path, query_string={"edit": item["id"]})
    assert 'name="theme" value="stout" checked' in page.text
    assert client.post(path, data=dict(id=item["id"], name="Porter", content="Malz", theme="")).status_code == 303
    assert client.get("/rezepte/designs/").json["roles"][0]["theme"] is None
