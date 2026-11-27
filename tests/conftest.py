import pytest

from app.main import create_app


@pytest.fixture
def client(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'test.db'}")
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


@pytest.fixture
def product(client):
    """Товар с остатком 10 единиц."""
    p = client.post("/api/products", json={"sku": "TST-1", "name": "Тестовый товар"}).get_json()
    client.post(f"/api/products/{p['id']}/receipt", json={"quantity": 10})
    return p
