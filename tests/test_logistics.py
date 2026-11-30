import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app


class LogisticsTest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_national_change_reconciles_with_destinations(self):
        data = self.client.get("/api/logistics").json()
        self.assertEqual((data["baseline"]["late"], data["current"]["late"]), (926, 1328))
        self.assertEqual((data["baseline"]["orders"], data["current"]["orders"]), (6555, 7003))
        self.assertEqual(sum(row["delta"] for row in data["destinations"]), 402)
        rio = next(row for row in data["destinations"] if row["state"] == "RJ")
        self.assertEqual((rio["before_late"], rio["after_late"], rio["delta"]), (299, 298, -1))

    def test_state_filter_and_missing_reviews_use_correct_denominators(self):
        data = self.client.get("/api/logistics", params={"state": "RJ"}).json()
        self.assertEqual((data["current"]["late"], data["current"]["orders"]), (298, 864))
        data = self.client.get("/api/logistics").json()
        punctual, late = data["groups"]
        self.assertEqual((punctual["reviews"], punctual["low_reviews"]), (5652, 593))
        self.assertEqual((late["reviews"], late["low_reviews"]), (1296, 878))
        self.assertAlmostEqual(late["transit"], 28.0, places=1)

    def test_invalid_period_and_unsupported_question(self):
        response = self.client.get("/api/logistics", params={"baseline":"2018-04", "current":"2018-03"})
        self.assertEqual(response.status_code, 422)
        response = self.client.post("/api/logistics/ask", json={"question": "¿La lluvia provocó los retrasos?"})
        self.assertEqual(response.json()["mode"], "insufficient")

    def test_api_uses_live_filters_and_labels_only_calculated_result(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
            response = self.client.post("/api/logistics/ask", json={"question":"¿Cambió la tasa de retrasos?", "current":"2018-04"})
        data = response.json()
        self.assertEqual(data["mode"], "calculated")
        self.assertIn("306 de 6798", data["answer"])
        self.assertEqual(data["sources"][0]["id"], "puntualidad")

    def test_model_receives_data_and_must_cite_it(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test", "SOURCE_BASE_URL": "https://github.com/demo/kpi/blob/main"}):
            with patch("app.main.genai.Client") as factory:
                call = factory.return_value.__enter__.return_value.models.generate_content
                call.return_value = SimpleNamespace(text='{"answer":"Aumentó en 402.", "supported":true, "citations":[1,2]}')
                response = self.client.post("/api/logistics/ask", json={"question":"¿Qué estados aportaron al cambio?"})
        data = response.json()
        self.assertEqual(data["mode"], "rag")
        self.assertEqual(data["sources"][0]["id"], "destinos")
        self.assertIn("/docs/logistica/retrasos.md#", data["sources"][1]["url"])
        self.assertIn('402', call.call_args.kwargs["contents"])
