import unittest

from app.reconciliation import load_case, reconcile


class ReconciliationTest(unittest.TestCase):
    def test_case_matches_both_reports(self):
        case = load_case()
        self.assertEqual((case["bruto"], case["neto"], case["diferencia"]), (150000, 84000, 66000))
        self.assertEqual([order["neto"] for order in case["pedidos"]], [66000, 0, 18000])
        self.assertEqual(case["pedidos"][1]["fuentes"], ["devoluciones#devolución-total"])
        self.assertEqual(case["pedidos"][2]["fuentes"], ["devoluciones#devolución-parcial"])

    def test_refund_above_paid_amount_is_rejected(self):
        with self.assertRaises(ValueError):
            reconcile([{"id": "P-104", "bruto": 10000, "descuento": 2000, "devolucion": 9000}])
