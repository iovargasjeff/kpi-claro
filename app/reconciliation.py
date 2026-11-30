import json
from pathlib import Path


CASE_PATH = Path(__file__).resolve().parents[1] / "data" / "caso-cierre.json"


def reconcile(orders):
    """Return order details and report totals in integer cents."""
    details = []
    for order in orders:
        gross = order["bruto"]
        discount = order["descuento"]
        refund = order["devolucion"]
        if any(type(amount) is not int or amount < 0 for amount in (gross, discount, refund)):
            raise ValueError(f"Importe inválido para {order['id']}")
        if discount + refund > gross:
            raise ValueError(f"Los ajustes superan el bruto de {order['id']}")

        sources = []
        if discount:
            sources.append("ventas-netas#descuentos-aplicados")
        if refund:
            section = "devolución-total" if refund == gross - discount else "devolución-parcial"
            sources.append(f"devoluciones#{section}")
        details.append({**order, "neto": gross - discount - refund, "fuentes": sources})

    gross_total = sum(order["bruto"] for order in details)
    net_total = sum(order["neto"] for order in details)
    return {"pedidos": details, "bruto": gross_total, "neto": net_total, "diferencia": gross_total - net_total}


def load_case():
    return reconcile(json.loads(CASE_PATH.read_text(encoding="utf-8")))
