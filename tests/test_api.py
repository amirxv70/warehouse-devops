"""Автотесты бизнес-логики склада: добавление товаров и изменение остатков."""


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.get_json() == {"status": "ok", "database": "ok"}


def test_add_product(client):
    r = client.post("/api/products", json={"sku": "A-1", "name": "Бумага А4", "unit": "пачка"})
    assert r.status_code == 201
    body = r.get_json()
    assert body["sku"] == "A-1" and body["quantity"] == 0 and body["unit"] == "пачка"


def test_add_product_requires_fields(client):
    assert client.post("/api/products", json={"name": "без артикула"}).status_code == 400


def test_duplicate_sku_rejected(client):
    client.post("/api/products", json={"sku": "A-1", "name": "Бумага"})
    assert client.post("/api/products", json={"sku": "A-1", "name": "Ещё бумага"}).status_code == 409


def test_receipt_increases_stock(client, product):
    r = client.post(f"/api/products/{product['id']}/receipt", json={"quantity": 5, "comment": "накладная 12"})
    assert r.status_code == 200
    assert r.get_json()["quantity"] == 15


def test_writeoff_decreases_stock(client, product):
    r = client.post(f"/api/products/{product['id']}/writeoff", json={"quantity": 4})
    assert r.status_code == 200
    assert r.get_json()["quantity"] == 6


def test_writeoff_whole_stock_allowed(client, product):
    r = client.post(f"/api/products/{product['id']}/writeoff", json={"quantity": 10})
    assert r.status_code == 200 and r.get_json()["quantity"] == 0


def test_writeoff_more_than_stock_rejected(client, product):
    r = client.post(f"/api/products/{product['id']}/writeoff", json={"quantity": 11})
    assert r.status_code == 409
    # остаток не изменился, движение не записано
    assert client.get(f"/api/products/{product['id']}").get_json()["quantity"] == 10
    assert len(client.get(f"/api/products/{product['id']}/movements").get_json()) == 1


def test_invalid_quantity_rejected(client, product):
    for bad in (0, -3, "5", 2.5, None, True):
        r = client.post(f"/api/products/{product['id']}/receipt", json={"quantity": bad})
        assert r.status_code == 400, bad


def test_unknown_product_404(client):
    assert client.get("/api/products/999").status_code == 404
    assert client.post("/api/products/999/writeoff", json={"quantity": 1}).status_code == 404


def test_movements_history(client, product):
    client.post(f"/api/products/{product['id']}/writeoff", json={"quantity": 3, "comment": "в бухгалтерию"})
    moves = client.get(f"/api/products/{product['id']}/movements").get_json()
    assert [(m["type"], m["quantity"]) for m in moves] == [("receipt", 10), ("writeoff", 3)]


def test_search_products(client):
    client.post("/api/products", json={"sku": "PAP-A4", "name": "Бумага А4"})
    client.post("/api/products", json={"sku": "PEN-1", "name": "Ручка"})
    found = client.get("/api/products?q=бумага").get_json()
    assert [p["sku"] for p in found] == ["PAP-A4"]


def test_metrics(client, product):
    text = client.get("/metrics").get_data(as_text=True)
    assert "warehouse_products 1" in text and "warehouse_stock_units 10" in text


def test_index_page(client, product):
    r = client.get("/")
    assert r.status_code == 200 and "Тестовый товар" in r.get_data(as_text=True)
