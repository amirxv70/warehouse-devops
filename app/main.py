"""Веб-приложение «Склад»: учёт товаров, поступлений и списаний.

REST API:
  GET  /health                              состояние сервиса и базы данных
  GET  /metrics                             метрики в формате Prometheus
  GET  /api/products?q=текст                список товаров (поиск по названию или артикулу)
  POST /api/products                        добавить товар {sku, name, unit}
  GET  /api/products/<id>                   карточка товара
  POST /api/products/<id>/receipt           поступление {quantity, comment}
  POST /api/products/<id>/writeoff          списание {quantity, comment}
  GET  /api/products/<id>/movements         история движений товара
  GET  /api/movements                       журнал всех движений
  GET  /                                    веб-страница с остатками
"""
import logging
import os
import sys
import time

from flask import Flask, g, jsonify, render_template, request

from app.db import Database

DEMO_PRODUCTS = [
    ("PAP-A4", "Бумага офисная А4, 500 листов", "пачка", 120),
    ("CRT-HP85", "Картридж HP 85A", "шт", 15),
    ("PEN-BL", "Ручка шариковая синяя", "шт", 300),
    ("FLD-A4", "Папка-скоросшиватель А4", "шт", 80),
    ("USB-32", "Флеш-накопитель 32 ГБ", "шт", 25),
]

METRICS = {"requests": 0, "errors": 0, "receipts": 0, "writeoffs": 0, "writeoff_rejected": 0}


def setup_logging():
    level = os.getenv("LOG_LEVEL", "INFO").upper()
    logging.basicConfig(stream=sys.stdout, level=level,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    return logging.getLogger("warehouse")


log = setup_logging()


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status, self.message = status, message


def positive_int(data, field):
    value = data.get(field)
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ApiError(400, f"Поле {field} должно быть целым числом больше 0")
    return value


def create_app(database_url=None):
    app = Flask(__name__)
    app.config["JSON_AS_ASCII"] = False
    app.json.ensure_ascii = False
    db = Database(database_url or os.getenv("DATABASE_URL", "sqlite:///warehouse.db"))
    app.config["DB"] = db

    # создание таблиц при старте (с повторными попытками, пока база поднимается)
    for attempt in range(1, 11):
        try:
            conn = db.connect()
            db.init_schema(conn)
            if os.getenv("SEED_DEMO", "false").lower() == "true":
                if db.query(conn, "SELECT COUNT(*) AS n FROM products")[0]["n"] == 0:
                    for sku, name, unit, qty in DEMO_PRODUCTS:
                        db.execute(conn, "INSERT INTO products (sku, name, unit, quantity) VALUES (%s, %s, %s, %s)",
                                   (sku, name, unit, qty))
                    conn.commit()
                    log.info("Добавлены демонстрационные товары: %d", len(DEMO_PRODUCTS))
            conn.close()
            log.info("База данных готова (%s)", db.kind)
            break
        except Exception as exc:  # noqa: BLE001 - база может быть ещё не готова
            log.warning("База данных недоступна, попытка %d/10: %s", attempt, exc)
            time.sleep(2)

    def get_conn():
        if "conn" not in g:
            g.conn = db.connect()
        return g.conn

    @app.before_request
    def start_timer():
        g.started = time.perf_counter()

    @app.after_request
    def access_log(response):
        METRICS["requests"] += 1
        if response.status_code >= 500:
            METRICS["errors"] += 1
        ms = (time.perf_counter() - g.get("started", time.perf_counter())) * 1000
        log.info("%s %s -> %d (%.1f мс)", request.method, request.path, response.status_code, ms)
        return response

    @app.teardown_appcontext
    def close_conn(exc):
        conn = g.pop("conn", None)
        if conn is not None:
            if exc is not None:
                conn.rollback()
            conn.close()

    @app.errorhandler(ApiError)
    def api_error(err):
        level = logging.WARNING if err.status in (404, 409) else logging.INFO
        log.log(level, "Отказ %d: %s", err.status, err.message)
        return jsonify(error=err.message), err.status

    @app.errorhandler(Exception)
    def internal_error(err):
        log.error("Ошибка при обработке %s %s: %s", request.method, request.path, err)
        METRICS["errors"] += 1
        return jsonify(error="Внутренняя ошибка сервера", detail=str(err)), 500

    def product_or_404(conn, pid):
        rows = db.query(conn, "SELECT id, sku, name, unit, quantity FROM products WHERE id = %s", (pid,))
        if not rows:
            raise ApiError(404, f"Товар {pid} не найден")
        return rows[0]

    @app.get("/health")
    def health():
        try:
            conn = db.connect()
            db.query(conn, "SELECT 1 AS ok")
            conn.close()
            return jsonify(status="ok", database="ok")
        except Exception as exc:  # noqa: BLE001
            log.error("Проверка здоровья: база данных недоступна: %s", exc)
            return jsonify(status="degraded", database="unavailable", error=str(exc)), 503

    @app.get("/metrics")
    def metrics():
        lines = [f"warehouse_{k}_total {v}" for k, v in METRICS.items()]
        try:
            row = db.query(get_conn(), "SELECT COUNT(*) AS n, COALESCE(SUM(quantity), 0) AS s FROM products")[0]
            lines += [f"warehouse_products {row['n']}", f"warehouse_stock_units {row['s']}", "warehouse_db_up 1"]
        except Exception:  # noqa: BLE001
            lines.append("warehouse_db_up 0")
        return "\n".join(lines) + "\n", 200, {"Content-Type": "text/plain; charset=utf-8"}

    @app.get("/api/products")
    def list_products():
        q = request.args.get("q", "").strip().casefold()
        rows = db.query(get_conn(), "SELECT id, sku, name, unit, quantity FROM products ORDER BY id")
        if q:
            # поиск без учёта регистра (SQLite не умеет LOWER() для кириллицы, поэтому фильтр в Python)
            rows = [r for r in rows if q in r["name"].casefold() or q in r["sku"].casefold()]
        return jsonify(rows)

    @app.post("/api/products")
    def add_product():
        data = request.get_json(silent=True) or {}
        sku, name = str(data.get("sku", "")).strip(), str(data.get("name", "")).strip()
        unit = str(data.get("unit", "шт")).strip() or "шт"
        if not sku or not name:
            raise ApiError(400, "Поля sku и name обязательны")
        conn = get_conn()
        if db.query(conn, "SELECT id FROM products WHERE sku = %s", (sku,)):
            raise ApiError(409, f"Товар с артикулом {sku} уже существует")
        pid = db.insert(conn, "INSERT INTO products (sku, name, unit) VALUES (%s, %s, %s)", (sku, name, unit))
        conn.commit()
        log.info("Добавлен товар %s (id=%d)", sku, pid)
        return jsonify(product_or_404(conn, pid)), 201

    @app.get("/api/products/<int:pid>")
    def get_product(pid):
        return jsonify(product_or_404(get_conn(), pid))

    @app.post("/api/products/<int:pid>/receipt")
    def receipt(pid):
        data = request.get_json(silent=True) or {}
        qty = positive_int(data, "quantity")
        conn = get_conn()
        product_or_404(conn, pid)
        db.execute(conn, "UPDATE products SET quantity = quantity + %s WHERE id = %s", (qty, pid))
        db.execute(conn, "INSERT INTO movements (product_id, type, quantity, comment) VALUES (%s, 'receipt', %s, %s)",
                   (pid, qty, str(data.get("comment", ""))[:255]))
        conn.commit()
        METRICS["receipts"] += 1
        product = product_or_404(conn, pid)
        log.info("Поступление: товар %d +%d, остаток %d", pid, qty, product["quantity"])
        return jsonify(product)

    @app.post("/api/products/<int:pid>/writeoff")
    def writeoff(pid):
        data = request.get_json(silent=True) or {}
        qty = positive_int(data, "quantity")
        conn = get_conn()
        product = product_or_404(conn, pid)
        # атомарное списание: остаток уменьшается, только если его хватает
        changed = db.execute(conn, "UPDATE products SET quantity = quantity - %s WHERE id = %s AND quantity >= %s",
                             (qty, pid, qty))
        if changed == 0:
            conn.rollback()
            METRICS["writeoff_rejected"] += 1
            raise ApiError(409, f"Недостаточно товара {product['sku']}: остаток {product['quantity']}, "
                                f"запрошено {qty}")
        db.execute(conn, "INSERT INTO movements (product_id, type, quantity, comment) VALUES (%s, 'writeoff', %s, %s)",
                   (pid, qty, str(data.get("comment", ""))[:255]))
        conn.commit()
        METRICS["writeoffs"] += 1
        product = product_or_404(conn, pid)
        log.info("Списание: товар %d -%d, остаток %d", pid, qty, product["quantity"])
        return jsonify(product)

    @app.get("/api/products/<int:pid>/movements")
    def product_movements(pid):
        conn = get_conn()
        product_or_404(conn, pid)
        return jsonify(db.query(conn, "SELECT id, type, quantity, comment, created_at FROM movements "
                                      "WHERE product_id = %s ORDER BY id", (pid,)))

    @app.get("/api/movements")
    def all_movements():
        return jsonify(db.query(get_conn(), "SELECT m.id, p.sku, m.type, m.quantity, m.comment, m.created_at "
                                            "FROM movements m JOIN products p ON p.id = m.product_id ORDER BY m.id"))

    @app.get("/")
    def index():
        conn = get_conn()
        products = db.query(conn, "SELECT id, sku, name, unit, quantity FROM products ORDER BY id")
        movements = db.query(conn, "SELECT p.sku, m.type, m.quantity, m.comment, m.created_at FROM movements m "
                                   "JOIN products p ON p.id = m.product_id ORDER BY m.id DESC LIMIT 10")
        return render_template("index.html", products=products, movements=movements)

    return app
