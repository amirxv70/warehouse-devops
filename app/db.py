"""Работа с базой данных: PostgreSQL в Docker, SQLite в автотестах.

Адрес базы задаётся переменной окружения DATABASE_URL:
  postgresql://user:password@db:5432/warehouse  - рабочий режим (Docker Compose)
  sqlite:///путь/к/файлу.db                     - тесты и локальный запуск
SQL-запросы пишутся с плейсхолдером %s; для SQLite он заменяется на ?.
"""
import sqlite3


class Database:
    def __init__(self, url):
        self.url = url
        self.kind = "sqlite" if url.startswith("sqlite:///") else "postgres"

    def connect(self):
        if self.kind == "sqlite":
            conn = sqlite3.connect(self.url[len("sqlite:///"):])
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            return conn
        import psycopg2  # импорт здесь: в тестах драйвер PostgreSQL не нужен
        return psycopg2.connect(self.url, connect_timeout=3)

    def _sql(self, sql):
        return sql.replace("%s", "?") if self.kind == "sqlite" else sql

    def _rows(self, cur):
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]

    def query(self, conn, sql, params=()):
        cur = conn.cursor()
        cur.execute(self._sql(sql), params)
        return self._rows(cur)

    def execute(self, conn, sql, params=()):
        """Выполняет изменение данных и возвращает число затронутых строк."""
        cur = conn.cursor()
        cur.execute(self._sql(sql), params)
        return cur.rowcount

    def insert(self, conn, sql, params=()):
        """INSERT ... RETURNING id (поддерживается и PostgreSQL, и SQLite 3.35+)."""
        cur = conn.cursor()
        cur.execute(self._sql(sql + " RETURNING id"), params)
        return cur.fetchone()[0]

    def init_schema(self, conn):
        id_col = "INTEGER PRIMARY KEY AUTOINCREMENT" if self.kind == "sqlite" else "SERIAL PRIMARY KEY"
        cur = conn.cursor()
        cur.execute(f"""
            CREATE TABLE IF NOT EXISTS products (
                id {id_col},
                sku VARCHAR(32) NOT NULL UNIQUE,
                name VARCHAR(200) NOT NULL,
                unit VARCHAR(16) NOT NULL DEFAULT 'шт',
                quantity INTEGER NOT NULL DEFAULT 0 CHECK (quantity >= 0),
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            )""")
        cur.execute(f"""
            CREATE TABLE IF NOT EXISTS movements (
                id {id_col},
                product_id INTEGER NOT NULL REFERENCES products(id),
                type VARCHAR(16) NOT NULL CHECK (type IN ('receipt', 'writeoff')),
                quantity INTEGER NOT NULL CHECK (quantity > 0),
                comment VARCHAR(255) NOT NULL DEFAULT '',
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            )""")
        conn.commit()
