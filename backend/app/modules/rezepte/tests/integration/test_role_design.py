import pytest
from sqlalchemy import create_engine, inspect
from backend.app.modules.rezepte.infrastructure.persistence.migrations.role_theme import migrate

URL = "/api/v1/rezepte/role-system"


def test_theme_upgrade():
    engine = create_engine("sqlite://")
    migrate(engine)
    with engine.begin() as conn:
        conn.exec_driver_sql("CREATE TABLE recipe_system_roles (id INTEGER PRIMARY KEY)")
        conn.exec_driver_sql("INSERT INTO recipe_system_roles VALUES (1)")
    migrate(engine)
    migrate(engine)
    assert [c["name"] for c in inspect(engine).get_columns("recipe_system_roles")] == ["id", "theme"]
    with engine.connect() as conn:
        assert conn.exec_driver_sql("SELECT theme FROM recipe_system_roles").one() == (None,)


@pytest.mark.parametrize("theme", ["bernstein", "hopfen", "kupfer", "dunkelbier", "stout"])
def test_design_lifecycle(client, theme):
    payload = {"name": "Brauerei", "content": "Ein Rezept"}
    assert client.post(URL, json=dict(payload, theme=theme)).status_code == 200
    role = client.get(URL).json["roles"][0]
    assert role["theme"] == theme
    payload["id"] = role["id"]
    assert client.post(URL, json=payload).status_code == 200
    assert client.post(URL, json={"id": role["id"], "action": "activate"}).status_code == 200
    assert client.get(URL + "/themes").json["roles"] == [dict(id=role["id"], active=True, theme=theme)]
    assert client.get(URL + "/active").json == {"role": "system", "content": "Ein Rezept"}
    assert client.post(URL, json=dict(payload, theme=None)).status_code == 200
    assert client.get(URL).json["roles"][0]["theme"] is None


@pytest.mark.parametrize("theme", ["unknown", {}, 123])
def test_bad_design(client, theme):
    assert client.post(URL, json=dict(name="X", content="Y", theme=theme)).status_code == 400
