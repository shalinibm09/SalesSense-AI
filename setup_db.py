# -*- coding: utf-8 -*-
"""
SalesSense AI - Database Setup Script
Run this once to create tables and import all CSV data into MySQL.
Usage: python setup_db.py
"""
import mysql.connector
import pandas as pd
import os

# ── Configuration ──────────────────────────────────────────────────────────────
DB_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": "12345678",
    "database": "salesense_db",
    "charset": "utf8mb4",
}
DATA_DIR = os.path.join(os.path.dirname(__file__), "data")


def get_connection(with_db=True):
    cfg = dict(DB_CONFIG)
    if not with_db:
        cfg.pop("database", None)
    return mysql.connector.connect(**cfg)


def run_sql(cursor, sql_text):
    for stmt in sql_text.split(";"):
        stmt = stmt.strip()
        if stmt:
            cursor.execute(stmt)


def setup():
    # Create database if it doesn't exist
    conn = get_connection(with_db=False)
    cur = conn.cursor()
    cur.execute("CREATE DATABASE IF NOT EXISTS salesense_db CHARACTER SET utf8mb4")
    conn.commit()
    cur.close()
    conn.close()

    conn = get_connection()
    cur = conn.cursor()

    schema = """
    CREATE TABLE IF NOT EXISTS customers (
      customer_id INT PRIMARY KEY,
      age_group VARCHAR(10),
      city VARCHAR(60),
      signup_date DATE
    );
    CREATE TABLE IF NOT EXISTS products (
      product_id INT PRIMARY KEY,
      product_name VARCHAR(150),
      category VARCHAR(50),
      brand VARCHAR(50),
      regular_price DECIMAL(12,2)
    );
    CREATE TABLE IF NOT EXISTS orders (
      order_id INT PRIMARY KEY,
      customer_id INT NOT NULL,
      order_datetime DATETIME,
      sale_period VARCHAR(40),
      order_status VARCHAR(30),
      FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
    );
    CREATE TABLE IF NOT EXISTS order_items (
      order_item_id INT PRIMARY KEY,
      order_id INT NOT NULL,
      product_id INT NOT NULL,
      quantity INT,
      unit_price DECIMAL(12,2),
      discount_percent DECIMAL(5,2),
      FOREIGN KEY (order_id) REFERENCES orders(order_id),
      FOREIGN KEY (product_id) REFERENCES products(product_id)
    );
    CREATE TABLE IF NOT EXISTS payments (
      payment_id INT PRIMARY KEY,
      order_id INT NOT NULL,
      payment_method VARCHAR(30),
      payment_status VARCHAR(20),
      amount DECIMAL(12,2),
      payment_datetime DATETIME,
      FOREIGN KEY (order_id) REFERENCES orders(order_id)
    );
    CREATE TABLE IF NOT EXISTS deliveries (
      delivery_id INT PRIMARY KEY,
      order_id INT NOT NULL,
      expected_delivery_date DATE,
      actual_delivery_date DATE NULL,
      delivery_status VARCHAR(30),
      FOREIGN KEY (order_id) REFERENCES orders(order_id)
    );
    CREATE TABLE IF NOT EXISTS complaints (
      complaint_id INT PRIMARY KEY,
      order_id INT NOT NULL,
      customer_id INT NOT NULL,
      complaint_type VARCHAR(60),
      description TEXT,
      severity VARCHAR(15),
      complaint_date DATE,
      resolution_status VARCHAR(20),
      FOREIGN KEY (order_id) REFERENCES orders(order_id),
      FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
    );
    CREATE TABLE IF NOT EXISTS reviews (
      review_id INT PRIMARY KEY,
      customer_id INT NOT NULL,
      product_id INT NOT NULL,
      order_id INT NOT NULL,
      rating TINYINT,
      review_text TEXT,
      sentiment_label VARCHAR(15),
      review_date DATE,
      FOREIGN KEY (customer_id) REFERENCES customers(customer_id),
      FOREIGN KEY (product_id) REFERENCES products(product_id),
      FOREIGN KEY (order_id) REFERENCES orders(order_id)
    );
    CREATE TABLE IF NOT EXISTS price_history (
      price_record_id INT PRIMARY KEY,
      product_id INT NOT NULL,
      recorded_date DATE,
      listed_price DECIMAL(12,2),
      selling_price DECIMAL(12,2),
      FOREIGN KEY (product_id) REFERENCES products(product_id)
    )
    """
    run_sql(cur, schema)
    conn.commit()
    print("[OK] Tables created.")

    # Import CSVs in dependency order
    tables = [
        ("customers",     "customers.csv"),
        ("products",      "products.csv"),
        ("orders",        "orders.csv"),
        ("order_items",   "order_items.csv"),
        ("payments",      "payments.csv"),
        ("deliveries",    "deliveries.csv"),
        ("complaints",    "complaints.csv"),
        ("reviews",       "reviews.csv"),
        ("price_history", "price_history.csv"),
    ]

    for table, filename in tables:
        filepath = os.path.join(DATA_DIR, filename)
        if not os.path.exists(filepath):
            print(f"  [SKIP] {filename} not found.")
            continue
        cur.execute(f"SELECT COUNT(*) FROM {table}")
        (count,) = cur.fetchone()
        if count > 0:
            print(f"  [SKIP] {table} already has {count} rows.")
            continue
        df = pd.read_csv(filepath)
        # Replace every NaN/NaT with Python None so MySQL sees NULL
        df = df.astype(object).where(df.notna(), other=None)
        cols = ", ".join(df.columns)
        placeholders = ", ".join(["%s"] * len(df.columns))
        sql = f"INSERT IGNORE INTO {table} ({cols}) VALUES ({placeholders})"
        rows = [tuple(None if (v != v) else v for v in r)
                for r in df.itertuples(index=False, name=None)]
        cur.executemany(sql, rows)
        conn.commit()
        print(f"  [OK]   {table}: {len(rows)} rows imported.")

    # ── Big Billion Days table ─────────────────────────────────
    # NOTE: app.py filters bbd_sales queries to Oct–Nov 2026 (latest 2 months)
    # via BBD_DATE_FILTER = "order_date >= '2026-10-01' AND order_date <= '2026-11-30'"
    # The full dataset (Jan 2025 – Nov 2026, 5000 rows) remains stored in the DB;
    # only the 470 rows in Oct–Nov 2026 are exposed through the /api/bbd/* endpoints.
    bbd_schema = """
    CREATE TABLE IF NOT EXISTS bbd_sales (
      order_id              VARCHAR(20)    PRIMARY KEY,
      order_date            DATE,
      year                  SMALLINT,
      month                 VARCHAR(15),
      month_number          TINYINT,
      sale_period           VARCHAR(60),
      customer_id           VARCHAR(20),
      product_name          VARCHAR(120),
      category              VARCHAR(50),
      brand                 VARCHAR(60),
      city                  VARCHAR(60),
      state                 VARCHAR(60),
      payment_method        VARCHAR(30),
      order_status          VARCHAR(20),
      quantity              INT,
      mrp_inr               DECIMAL(14,2),
      selling_price_inr     DECIMAL(14,2),
      discount_percent      DECIMAL(6,2),
      gross_order_value_inr DECIMAL(14,2),
      recognized_revenue_inr DECIMAL(14,2)
    )
    """
    run_sql(cur, bbd_schema)
    conn.commit()
    print("[OK] bbd_sales table ready.")

    bbd_path = os.path.join(DATA_DIR, "bbd_sales.csv")
    if os.path.exists(bbd_path):
        cur.execute("SELECT COUNT(*) FROM bbd_sales")
        (bbd_count,) = cur.fetchone()
        if bbd_count > 0:
            print(f"  [SKIP] bbd_sales already has {bbd_count} rows.")
        else:
            df = pd.read_csv(bbd_path)
            df = df.astype(object).where(df.notna(), other=None)
            cols = ", ".join(df.columns)
            placeholders = ", ".join(["%s"] * len(df.columns))
            sql = f"INSERT IGNORE INTO bbd_sales ({cols}) VALUES ({placeholders})"
            rows = [tuple(None if (v != v) else v for v in r)
                    for r in df.itertuples(index=False, name=None)]
            cur.executemany(sql, rows)
            conn.commit()
            print(f"  [OK]   bbd_sales: {len(rows)} rows imported.")
    else:
        print("  [SKIP] bbd_sales.csv not found.")

    cur.close()
    conn.close()
    print("\nDatabase setup complete!")


if __name__ == "__main__":
    setup()
