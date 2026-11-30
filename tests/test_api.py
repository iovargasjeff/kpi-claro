import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import NO_EVIDENCE, app


class ApiTest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_case_exposes_sources_for_each_adjustment(self):
        self.assertIn("Investiga los retrasos de entrega", self.client.get("/").text)
        self.assertIn("Investigar diferencia", self.client.get("/caso-original").text)
        case = self.client.get("/api/case").json()
        self.assertEqual(case["diferencia"], 66000)
        sources = {source["id"] for source in case["fuentes"]}
        self.assertEqual(sources, {source for order in case["pedidos"] for source in order["fuentes"]})

    def test_question_outside_corpus_abstains(self):
        response = self.client.post("/api/ask", json={"question": "¿Cuál fue el presupuesto publicitario de abril?"})
        self.assertEqual(response.json(), {"answer": NO_EVIDENCE, "sources": []})

    def test_generated_citation_is_resolved_to_document(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test", "GEMINI_MODEL": "test"}):
            with patch("app.main.genai.Client") as client_factory:
                generator = client_factory.return_value.__enter__.return_value.models
                generator.generate_content.return_value = SimpleNamespace(
                    text='{"answer":"El saldo sigue computando.","supported":true,"citations":[1]}'
                )
                response = self.client.post("/api/ask", json={"question": "¿Por qué P-103 todavía aporta a ventas netas?"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["sources"][0]["id"], "devoluciones#devolución-parcial")

    def test_rate_limit_blocks_even_configured_generator(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test"}):
            with patch("app.main.MAX_PER_MINUTE", 0), patch("app.main.genai.Client") as client_factory:
                response = self.client.post("/api/ask", json={"question": "¿Cómo se calculan las ventas netas?"})
        self.assertEqual(response.status_code, 429)
        client_factory.assert_not_called()
