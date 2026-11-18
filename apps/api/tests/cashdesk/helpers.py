def deposit(c, customer, **kw):
    return c.post("/api/deposits", json={"customer_id": str(customer.id), "method": "cash", "amount": "15000.00"} | kw)


def cancel(c, d, reason="Mauvais client"):
    return c.post(f"/api/deposits/{d['id']}/cancel", json={"reason": reason})
