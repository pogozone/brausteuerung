"""Offline-Integrationstests: keine Anbieteranfragen, keine echten Kosten."""
import json
import base64
import os
import tempfile
import unittest
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from io import BytesIO
from unittest.mock import patch
from uuid import uuid4

import requests
from PIL import Image
from flask import Flask
from backend.app import create_app
from backend.database import db
from backend.app.core.ai_http import post_ai
from backend.app.modules.auswertungen.models import AIUsage
from backend.app.modules.auswertungen.recording import UsageRecorder
from backend.app.modules.rezepte.application.brauknecht_client import BrauknechtClient
from backend.app.modules.rezepte.application.brauknecht_controller import BrauknechtController
from backend.app.modules.rezepte.application.recipe_conversion import RecipeConversion


class FakeResponse:
    """Simuliert requests.Response und einen Anbieterstream."""
    def __init__(self, chunks=(), body=None, status=200):
        self.chunks, self.body, self.status_code = chunks, body, status
        self.content = b"test"
        self.closed = False

    def raise_for_status(self):
        """Simuliert HTTP-Fehler mit zugänglicher Fehlerantwort."""
        if self.status_code >= 400:
            raise requests.HTTPError(response=self)

    @property
    def ok(self):
        """Spiegelt den HTTP-Erfolg für die Bild-API wider."""
        return self.status_code < 400

    def iter_lines(self, *args, **kwargs):
        """Liefert echte SSE-Zeilen einschließlich Leerzeilen."""
        for chunk in self.chunks:
            yield ("data: " + (chunk if isinstance(chunk, str) else json.dumps(chunk))).encode()
            yield b""

    def json(self):
        """Liefert eine normale JSON-Antwort."""
        return self.body

    def close(self):
        """Markiert die geschlossene Verbindung."""
        self.closed = True

    def __enter__(self):
        """Unterstützt with-Anweisungen des Frontend-Proxys."""
        return self

    def __exit__(self, *args):
        """Schließt beim Verlassen eines with-Blocks."""
        self.close()


def usage_chunk(cost="0.002"):
    """Erstellt eine typische abschließende OpenRouter-Verbrauchsmeldung."""
    return {"id": "gen-test", "model": "openai/test", "choices": [], "usage": {
        "prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150,
        "cost": cost, "prompt_tokens_details": {"cached_tokens": 0},
    }}


class AnalyticsTests(unittest.TestCase):
    """Prüft Erfassung, Isolation, Auswertung und Frontend gegen temporäres SQLite."""
    def setUp(self):
        """Erstellt eine unabhängige Datenbank und Testkonfiguration."""
        self.temp = tempfile.TemporaryDirectory()
        self.environment = patch.dict(os.environ, {
            "SQLALCHEMY_DATABASE_URI": "sqlite:///" + str(Path(self.temp.name) / "test.db"),
            "BACKEND_API_URL": "http://backend.test/api/v1",
            "AI_USD_TO_EUR": "0.90", "AI_PROVIDER": "openrouter",
            "AI_MODEL": "openai/test", "OPEN_ROUTER_API_KEY": "test-only",
            "AI_OPENROUTER_CHAT_URL": "https://provider.test/chat",
            "AI_OPENROUTER_IMAGE_URL": "https://provider.test/image",
            "AI_OPENROUTER_GENERATION_URL": "https://provider.test/generation",
            "AI_OPENAI_CHAT_URL": "https://provider.test/openai",
            "AI_IMAGE_PROVIDER": "openrouter", "AI_IMAGE_MODEL": "test-image",
        })
        self.environment.start()
        self.app = create_app()
        self.app.testing = True
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        self.client = self.app.test_client()

    def tearDown(self):
        """Entfernt ausschließlich die temporären Testdaten."""
        db.session.remove()
        db.engine.dispose()
        self.context.pop()
        self.environment.stop()
        self.temp.cleanup()

    def rows(self):
        """Liest die erfassten Anbieteranfragen frisch aus der Datenbank."""
        db.session.expire_all()
        return db.session.scalars(db.select(AIUsage).order_by(AIUsage.id)).all()

    def test_stream_usage_and_idempotent_close(self):
        """Speichert kumulative Chunks einmalig und rechnet mit dem Kurs beim Start."""
        fake = FakeResponse([usage_chunk(), usage_chunk(), "[DONE]"])
        with patch("backend.app.core.ai_http.requests.post", return_value=fake):
            response = BrauknechtClient().open_stream([])
            list(response.iter_lines())
            response.close()
            response.close()
        row, = self.rows()
        self.assertEqual(row.total_tokens, 150)
        self.assertEqual(row.cost_eur, Decimal("0.0018"))
        self.assertEqual(row.status, "success")
        self.assertEqual(row.cost_source, "provider")
        self.assertTrue(fake.closed)

    def test_stream_without_usage_stays_unknown(self):
        """Behandelt fehlende Anbieterwerte nicht als null Tokens oder null Euro."""
        with patch("backend.app.core.ai_http.requests.post", return_value=FakeResponse(["[DONE]"])):
            response = BrauknechtClient().open_stream([])
            list(response.iter_lines())
        row, = self.rows()
        self.assertIsNone(row.total_tokens)
        self.assertIsNone(row.cost_eur)

    def test_abort_and_never_consumed_stream(self):
        """Erfasst vorzeitiges Schließen ohne Verbrauchsmeldung als Abbruch."""
        with patch("backend.app.core.ai_http.requests.post", return_value=FakeResponse([usage_chunk()])):
            response = BrauknechtClient().open_stream([])
            response.close()
        self.assertEqual(self.rows()[0].status, "aborted")
        self.assertIsNone(self.rows()[0].total_tokens)

    def test_network_and_http_failures(self):
        """Erfasst Fehler bereits beim Öffnen des Anbieteraufrufs."""
        with patch("backend.app.core.ai_http.requests.post", side_effect=requests.Timeout()):
            with self.assertRaises(requests.Timeout):
                BrauknechtClient().open_stream([])
        with patch("backend.app.core.ai_http.requests.post", return_value=FakeResponse(status=429)):
            with self.assertRaises(requests.HTTPError):
                BrauknechtClient().open_stream([])
        self.assertEqual([row.status for row in self.rows()], ["failed", "failed", "failed"])

    def test_provider_stream_error(self):
        """Verhindert einen Erfolgsstatus nach einem Anbieterfehler im Stream."""
        fake = FakeResponse([{"error": {"message": "failed"}}, "[DONE]"])
        with patch("backend.app.core.ai_http.requests.post", return_value=fake):
            list(BrauknechtClient().open_stream([]).iter_lines())
        self.assertEqual(self.rows()[0].status, "failed")

    def test_zero_cost_and_missing_exchange_rate(self):
        """Unterscheidet kostenlose Anfragen von unbekannten Kosten."""
        with patch.dict(os.environ, {"AI_USD_TO_EUR": ""}):
            with patch("backend.app.core.ai_http.requests.post", return_value=FakeResponse([usage_chunk("0"), "[DONE]"])):
                list(BrauknechtClient().open_stream([]).iter_lines())
        row, = self.rows()
        self.assertEqual(row.cost_original, 0)
        self.assertIsNone(row.cost_eur)

    def test_openai_stream_usage_requested(self):
        """Fordert bei direktem OpenAI-Streaming ausdrücklich Usage an."""
        with patch.dict(os.environ, {"AI_PROVIDER": "openai", "OPENAI_API_KEY": "test"}):
            with patch("backend.app.core.ai_http.requests.post", return_value=FakeResponse(["[DONE]"])) as post:
                list(BrauknechtClient().open_stream([]).iter_lines())
                self.assertEqual(post.call_args.kwargs["json"]["stream_options"], {"include_usage": True})

    def test_cached_token_estimate(self):
        """Verwendet Cache- und Normaltarif getrennt und markiert die Schätzung."""
        self.app.config["SHARED_DIR"] = self.temp.name
        prices = Path(self.temp.name) / "auswertungen" / "prices.yaml"
        prices.parent.mkdir()
        prices.write_text('openai:\n  test:\n    input: 2\n    output: 8\n    cached_input: 1\n')
        recorder = UsageRecorder("rezepte", "chat", "openai", "test")
        recorder.observe({"usage": {"prompt_tokens": 100, "completion_tokens": 20,
                                    "prompt_tokens_details": {"cached_tokens": 40}}})
        recorder.finish("success")
        row, = self.rows()
        self.assertEqual(row.cost_original, Decimal("0.00032"))
        self.assertEqual(row.cost_source, "estimate")
        self.assertEqual(row.total_tokens, 120)

    def test_chat_id_and_independent_transaction(self):
        """Ordnet dem Chat zu und erhält Verbrauch trotz fachlichem Rollback."""
        identifier = str(uuid4())
        with self.app.test_request_context(json={"conversation_id": identifier}):
            recorder = UsageRecorder("rezepte", "chat", "openrouter", "test")
            recorder.observe(usage_chunk())
            recorder.finish("success")
        db.session.rollback()
        self.assertEqual(self.rows()[0].conversation_id, identifier)

    def test_chat_route(self):
        """Prüft die echte Chatroute einschließlich Streaming und Chatzuordnung."""
        from backend.app.modules.rezepte.infrastructure.persistence.models import SystemRole
        db.session.add(SystemRole(name="Testrolle", content="Antworte kurz.", active=True, active_slot=1))
        db.session.commit()
        identifier = str(uuid4())
        fake = FakeResponse([{"choices": [{"delta": {"content": "Hallo"}, "finish_reason": "stop"}]}, usage_chunk(), "[DONE]"])
        with patch("backend.app.core.ai_http.requests.post", return_value=fake):
            response = self.client.post("/api/v1/rezepte/brauknecht", json={
                "conversation_id": identifier, "messages": [{"role": "user", "content": "Hallo"}],
            })
            self.assertIn(b"[DONE]", response.data)
            response.close()
        self.assertEqual(self.rows()[0].conversation_id, identifier)
        self.assertEqual(self.rows()[0].status, "success")

    def test_tool_rounds_count_each_provider_request(self):
        """Erfasst beide Modellaufrufe einer Tool-Runde im selben Chat."""
        call = {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "call-1", "function": {"name": "validate_recipe", "arguments": '{"recipe":{}}'}}]}, "finish_reason": "tool_calls"}]}
        fake = [FakeResponse([call, usage_chunk(), "[DONE]"]),
                FakeResponse([usage_chunk(), "[DONE]"])]
        identifier = str(uuid4())
        with self.app.test_request_context(json={"conversation_id": identifier}):
            with patch("backend.app.core.ai_http.requests.post", side_effect=fake):
                with patch("backend.app.modules.rezepte.application.brauknecht_controller.ToolDispatcher.execute", return_value={"valid": True}):
                    controller = BrauknechtController([], tools_enabled=True)
                    list(controller.generate(controller.open_stream()))
        self.assertEqual(len(self.rows()), 2)
        self.assertTrue(all(row.conversation_id == identifier for row in self.rows()))
        self.assertTrue(all(row.status == "success" for row in self.rows()))

    def test_recipe_conversion_usage(self):
        """Erfasst die existierende Sammelfunktion unter eigenem Vorgang."""
        fake = FakeResponse([{"choices": [{"delta": {"content": "{}"}}]}, usage_chunk(), "[DONE]"])
        with patch("backend.app.core.ai_http.requests.post", return_value=fake):
            self.assertEqual(RecipeConversion._collect_response([]), "{}")
        self.assertEqual(self.rows()[0].operation, "recipe_conversion")

    def test_hardware_usage(self):
        """Prüft die echte Hardware-Recherche mit gemockten Quellen und Anbieter."""
        from backend.app.modules.hardware.application.research import research
        body = dict(usage_chunk(), choices=[{"message": {"content": '{"name":"Testanlage","components":[]}'}}])
        with patch("backend.app.modules.hardware.application.research.fetch_source", return_value={"url": "https://example.org", "text": "Test"}):
            with patch("backend.app.core.ai_http.requests.post", return_value=FakeResponse(body=body)):
                self.assertEqual(research({"name": "Testanlage", "sources": ["https://example.org"]})["name"], "Testanlage")
        row, = self.rows()
        self.assertEqual((row.module, row.operation, row.total_tokens), ("hardware", "research", 150))

    def test_hardware_image_usage_and_api_error(self):
        """Erfasst Bildanfragen einschließlich Fehlern ohne eine echte Anbieteranfrage."""
        from backend.app.modules.hardware.application.component_images import generate_image
        image = BytesIO()
        Image.new("RGB", (2, 2), "red").save(image, format="PNG")
        success = dict(usage_chunk(), data=[{"b64_json": base64.b64encode(image.getvalue()).decode()}])
        with patch("backend.app.core.ai_http.requests.post", return_value=FakeResponse(body=success)):
            self.assertTrue(generate_image({"name": "Pumpe"}, "openrouter").startswith(b"\x89PNG"))
        with patch("backend.app.core.ai_http.requests.post", return_value=FakeResponse(body={"error": {"message": "Modell gesperrt"}}, status=404)):
            with self.assertRaisesRegex(ValueError, "Modell gesperrt"):
                generate_image({"name": "Pumpe"}, "openrouter")
        rows = self.rows()
        self.assertEqual([(row.module, row.operation, row.status) for row in rows],
                         [("hardware", "component_image", "success"), ("hardware", "component_image", "failed")])
        self.assertEqual(rows[0].total_tokens, 150)

    def test_hardware_unicode_repair_and_new_input(self):
        """Korrigiert alte Escape-Texte und normalisiert neue Komponentendaten."""
        from backend.normalize_hardware_unicode import normalize
        from backend.app.modules.hardware.api.routes import validate
        from backend.app.modules.hardware.infrastructure.persistence.models import BrewingSystem, HardwareComponent
        system = BrewingSystem(name="Anlage", specifications={}, sources=[])
        system.components.append(HardwareComponent(name=r"R\u00fchrwerk", kind=r"Maischebottich",
                                                   specifications={"Material": r"Kupfer\u00e4hnlich"}, sources=[]))
        system.components.append(HardwareComponent(name="Kühlmäntel", specifications={"Typ": "Kühlmäntel"}, sources=[]))
        db.session.add(system)
        db.session.commit()
        second = system.components[1]
        db.session.execute(db.text("UPDATE hardware_components SET specifications=:value WHERE id=:id"),
                           {"value": json.dumps({"Typ": "Kühlmäntel"}), "id": second.id})
        db.session.commit()
        self.assertEqual(normalize(), 2)
        db.session.expire_all()
        component = db.session.scalar(db.select(HardwareComponent))
        self.assertEqual(component.name, "Rührwerk")
        self.assertEqual(component.specifications["Material"], "Kupferähnlich")
        raw = db.session.execute(db.text("SELECT specifications FROM hardware_components WHERE id=:id"), {"id": component.id}).scalar_one()
        self.assertIn("Kupferähnlich", raw)
        second_raw = db.session.execute(db.text("SELECT specifications FROM hardware_components WHERE id=:id"), {"id": second.id}).scalar_one()
        self.assertIn("Kühlmäntel", second_raw)
        self.assertEqual(normalize(), 0)
        self.assertEqual(validate({"name": r"R\u00fchrwerk", "specifications": {}}, True)["name"], "Rührwerk")

    def test_aggregations_filters_and_pagination(self):
        """Prüft Monatsgrenzen, unbekannte Werte, Filter und Gruppenseiten."""
        db.session.add_all([
            AIUsage(module="rezepte", operation="chat", provider="openrouter", model="test", status="success", created_at=datetime(2026, 1, 31, 23, 59), total_tokens=150, cost_eur=Decimal("0.01")),
            AIUsage(module="hardware", operation="research", provider="openrouter", model="test", status="aborted", created_at=datetime(2026, 2, 1)),
        ])
        db.session.commit()
        data = self.client.get("/api/v1/auswertungen/usage?group_by=month&limit=1").json
        self.assertEqual(data["groups"], 2)
        self.assertEqual(data["items"][0]["key"], "2026-02")
        self.assertEqual(data["totals"]["unknown_tokens"], 1)
        self.assertEqual(data["totals"]["total_tokens"], 150)
        data = self.client.get("/api/v1/auswertungen/usage?from=2026-01-01&to=2026-02-01").json
        self.assertEqual(data["totals"]["requests"], 1)
        for group in ("chat", "model", "module", "operation"):
            self.assertEqual(self.client.get(f"/api/v1/auswertungen/usage?group_by={group}").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/auswertungen/usage?module=hardware").json["totals"]["aborted"], 1)
        for query in ("group_by=invalid", "from=wrong", "limit=-1", "offset=x", "from=2026-02-01&to=2026-01-01"):
            self.assertEqual(self.client.get("/api/v1/auswertungen/usage?" + query).status_code, 400)

    def test_overview_and_safe_table_creation(self):
        """Zählt echte Bestände und legt die neue Tabelle ohne Datenverlust an."""
        from backend.app.modules.rezepte.infrastructure.persistence.models import Recipe, RecipeVersion
        recipe = Recipe(name="Test")
        recipe.versions.append(RecipeVersion(name="Test.1", version_number=1, status="draft"))
        db.session.add(recipe)
        db.session.commit()
        AIUsage.__table__.create(db.engine, checkfirst=True)
        response = self.client.get("/api/v1/auswertungen/overview")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["statistics"]["rezepte"]["recipes"], 1)
        self.assertEqual(response.json["statistics"]["rezepte"]["versions"], 1)
        self.assertEqual(response.json["modules_with_api"], 4)

    def test_frontend_render_and_api_error(self):
        """Rendert die Auswertungsseite über gemockte Backend-HTTP-Antworten."""
        from frontend.app import create_app as frontend_app
        overview = self.client.get("/api/v1/auswertungen/overview").json
        usage = self.client.get("/api/v1/auswertungen/usage").json
        client = frontend_app().test_client()
        with patch("frontend.app.modules.auswertungen.routes.requests.get", side_effect=[FakeResponse(body=overview), FakeResponse(body=usage)]):
            response = client.get("/auswertungen/berichte/")
            self.assertEqual(response.status_code, 200)
            self.assertIn("KI-Verbrauch", response.text)
        with patch("frontend.app.modules.auswertungen.routes.requests.get", side_effect=requests.Timeout()):
            response = client.get("/auswertungen/berichte/")
            self.assertEqual(response.status_code, 502)
            self.assertIn('role="alert"', response.text)

    def test_dashboard_records_all_call_metadata(self):
        """Liefert neue Metadaten vollständig und alte NULL-Werte verständlich aus."""
        with patch.dict(os.environ, {"APP_ENV": "test", "AI_PROMPT_VERSION": ""}):
            with patch("backend.app.core.ai_http.requests.post",
                       return_value=FakeResponse(body=usage_chunk())):
                post_ai("https://provider.test", provider="openrouter", module="test",
                        operation="dashboard", json={"model": "test"})
            with patch("backend.app.core.ai_http.requests.post",
                       return_value=FakeResponse(status=503)):
                with self.assertRaises(requests.HTTPError):
                    post_ai("https://provider.test", provider="openrouter", module="test",
                            operation="failed", json={"model": "test"})

        db.session.add(AIUsage(module="test", operation="legacy", provider="openrouter",
                               model="test", status="success"))
        db.session.commit()
        recent = self.client.get("/api/v1/auswertungen/dashboard").json["recent"]
        current = next(item for item in recent if item["feature"] == "test/dashboard")
        failed = next(item for item in recent if item["feature"] == "test/failed")
        legacy = next(item for item in recent if item["feature"] == "test/legacy")

        self.assertRegex(current["request_id"], r"^[0-9a-f]{32}$")
        self.assertEqual(current["environment"], "test")
        self.assertEqual(current["prompt_version"], "unversioned")
        self.assertEqual(current["error_type"], "none")
        self.assertEqual(current["attempts"], 1)
        self.assertIsInstance(current["latency_ms"], int)
        self.assertEqual(failed["error_type"], "HTTPError")
        self.assertIsInstance(failed["latency_ms"], int)
        self.assertTrue(legacy["request_id"].startswith("legacy-"))
        self.assertEqual(legacy["environment"], "unbekannt")
        self.assertEqual(legacy["prompt_version"], "unversioned")
        self.assertEqual(legacy["error_type"], "none")
        self.assertEqual(legacy["attempts"], 1)
        self.assertIsNone(legacy["latency_ms"])


    def test_openrouter_explicit_usage_request(self):
        """Fordert Usage auch bei OpenRouter-kompatiblen Anbietern ausdrücklich an."""
        with patch("backend.app.core.ai_http.requests.post", return_value=FakeResponse(["[DONE]"])) as post:
            list(BrauknechtClient().open_stream([]).iter_lines())
            payload = post.call_args.kwargs["json"]
            self.assertTrue(payload["stream_options"]["include_usage"])
            self.assertTrue(payload["usage"]["include"])

    def test_missing_stream_usage_recovered_from_generation(self):
        """Prüft die Nachabfrage, Speicherung und Euro-Auswertung ohne Stream-Usage."""
        fake = FakeResponse([{"id": "gen-test", "choices": [{"delta": {"content": "Hallo"}}]}, "[DONE]"])
        generation = {"data": {"id": "gen-test", "native_tokens_prompt": 120,
                               "native_tokens_completion": 30, "total_cost": 0.004}}
        with patch("backend.app.core.ai_http.requests.post", return_value=fake):
            with patch("backend.app.modules.auswertungen.recording.requests.get", return_value=FakeResponse(body=generation)) as get:
                response = BrauknechtClient().open_stream([])
                list(response.iter_lines())
                response.close()
                get.assert_called_once()
        rows = self.rows()
        self.assertEqual(sum(r.operation == "generation" for r in rows), 1)
        row, = [r for r in rows if r.operation != "generation"]
        self.assertEqual((row.input_tokens, row.output_tokens, row.total_tokens), (120, 30, 150))
        self.assertEqual(row.cost_eur, Decimal("0.0036"))
        data = self.client.get("/api/v1/auswertungen/usage").json
        self.assertEqual(data["totals"]["total_tokens"], 150)
        self.assertEqual(Decimal(data["totals"]["cost_usd"]), Decimal("0.004"))

    def test_usage_chunks_merge_instead_of_losing_tokens(self):
        """Behält Tokenzahlen, wenn ein späterer Chunk nur noch Kosten enthält."""
        chunks = [{"usage": {"prompt_tokens": 100, "completion_tokens": 50}},
                  {"usage": {"cost": "0.002"}}, "[DONE]"]
        with patch("backend.app.core.ai_http.requests.post", return_value=FakeResponse(chunks)):
            list(BrauknechtClient().open_stream([]).iter_lines())
        row, = self.rows()
        self.assertEqual(row.total_tokens, 150)
        self.assertEqual(row.cost_original, Decimal("0.002"))

    def test_generation_access_denied_preserves_unknown_values(self):
        """Erfindet bei fehlender Berechtigung weder Verbrauch noch Kosten."""
        fake = FakeResponse([{"id": "gen-denied"}, "[DONE]"])
        with patch("backend.app.core.ai_http.requests.post", return_value=fake):
            with patch("backend.app.modules.auswertungen.recording.requests.get", return_value=FakeResponse(status=403)):
                list(BrauknechtClient().open_stream([]).iter_lines())
        rows = self.rows()
        self.assertEqual(sum(r.operation == "generation" for r in rows), 1)
        row, = [r for r in rows if r.operation != "generation"]
        self.assertEqual(row.status, "success")
        self.assertIsNone(row.total_tokens)
        self.assertIsNone(row.cost_original)

    def test_repair_completes_existing_rows_without_overwriting_known_values(self):
        """Ergänzt Daten in vorhandenen Zeilen ohne zusätzliche Modellanfrage."""
        from backend.repair_ai_usage import repair
        db.session.add(AIUsage(module="rezepte", operation="chat", provider="openrouter",
                               model="test", status="aborted", request_id="gen-old",
                               input_tokens=90, exchange_rate=Decimal("0.8")))
        db.session.commit()
        generation = {"data": {"id": "gen-old", "native_tokens_prompt": 999,
                               "native_tokens_completion": 10, "total_cost": 0.01}}
        with patch("backend.repair_ai_usage.requests.get", return_value=FakeResponse(body=generation)):
            with patch("backend.app.core.ai_http.requests.post") as post:
                self.assertEqual(repair()["changed"], 1)
                post.assert_not_called()
        rows = self.rows()
        self.assertEqual(sum(r.operation == "generation" for r in rows), 1)
        row, = [r for r in rows if r.operation != "generation"]
        self.assertEqual(row.input_tokens, 90)
        self.assertEqual(row.total_tokens, 100)
        self.assertEqual(row.cost_eur, Decimal("0.008"))
        self.assertEqual(row.status, "aborted")

    def test_generation_token_fallback_and_automatic_repair_trigger(self):
        """Übernimmt dokumentierte Tokenfelder und stößt Nachprüfung beim Abruf an."""
        from backend.repair_ai_usage import repair
        db.session.add(AIUsage(module="rezepte", operation="chat", provider="openrouter",
                               model="test", status="success", request_id="gen-fallback"))
        db.session.commit()
        generation = {"data": {"id": "gen-fallback", "tokens_prompt": 12,
                               "tokens_completion": 8, "total_cost": 0.001}}
        with patch("backend.app.modules.auswertungen.routes.schedule", return_value=True) as scheduled:
            self.assertTrue(self.client.get("/api/v1/auswertungen/usage").json["repair_started"])
            scheduled.assert_called_once()
        with patch("backend.repair_ai_usage.requests.get", return_value=FakeResponse(body=generation)):
            self.assertEqual(repair()["changed"], 1)
        rows = self.rows()
        self.assertEqual(sum(r.operation == "generation" for r in rows), 1)
        row, = [r for r in rows if r.operation != "generation"]
        self.assertEqual(row.total_tokens, 20)
        self.assertEqual(row.cost_original, Decimal("0.001"))

    def test_missing_rate_is_reported_without_inventing_euros(self):
        """Erklärt fehlende Eurobeträge bei ansonsten vollständigen Anbieterwerten."""
        from backend.repair_ai_usage import repair
        db.session.add(AIUsage(module="rezepte", operation="chat", provider="openrouter",
                               model="test", status="success", input_tokens=2,
                               output_tokens=3, total_tokens=5, cost_original=Decimal("0.01"),
                               currency="USD"))
        db.session.commit()
        with patch.dict(os.environ, {"AI_USD_TO_EUR": ""}):
            result = repair()
        self.assertEqual(result["changed"], 0)
        self.assertEqual(result["without_exchange_rate"], 1)

    def test_frontend_shows_usd_without_exchange_rate(self):
        """Zeigt vorhandene Kosten auch bei fehlender Euro-Umrechnung an."""
        from frontend.app import create_app as frontend_app
        db.session.add(AIUsage(module="hardware", operation="research", provider="openrouter",
                               model="test", status="success", input_tokens=100, output_tokens=50,
                               total_tokens=150, cost_original=Decimal("0.002"), currency="USD"))
        db.session.commit()
        overview = self.client.get("/api/v1/auswertungen/overview").json
        usage = self.client.get("/api/v1/auswertungen/usage").json
        with patch("frontend.app.modules.auswertungen.routes.requests.get", side_effect=[FakeResponse(body=overview), FakeResponse(body=usage)]):
            response = frontend_app().test_client().get("/auswertungen/berichte/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("0,002000 USD", response.text)
        self.assertIn("150", response.text)


if __name__ == "__main__":
    unittest.main()
