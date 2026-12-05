"""
SalesSense AI – Flask Application
"""
from flask import Flask, render_template, jsonify, request
import mysql.connector
from mysql.connector import pooling
import os, json

app = Flask(__name__)

# ── DB Pool ────────────────────────────────────────────────────────────────────
DB_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": "12345678",
    "database": "salesense_db",
    "charset": "utf8mb4",
}

try:
    _pool = pooling.MySQLConnectionPool(pool_name="salessense", pool_size=5, **DB_CONFIG)
except Exception as e:
    _pool = None
    print(f"[WARN] DB pool init failed: {e}")


def get_db():
    if _pool:
        return _pool.get_connection()
    return mysql.connector.connect(**DB_CONFIG)


def query(sql, params=None, one=False):
    """Execute a SELECT and return list-of-dicts (or single dict)."""
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute(sql, params or ())
        rows = cur.fetchall()
        return rows[0] if (one and rows) else rows
    finally:
        cur.close()
        conn.close()


def scalar(sql, params=None, default=0):
    """Return a single scalar value."""
    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute(sql, params or ())
        row = cur.fetchone()
        return row[0] if row and row[0] is not None else default
    finally:
        cur.close()
        conn.close()


# ── Page Routes ────────────────────────────────────────────────────────────────
@app.route("/")
def dashboard():
    return render_template("dashboard.html")

@app.route("/customers")
def customers_page():
    return render_template("customers.html")

@app.route("/products")
def products_page():
    return render_template("products.html")

@app.route("/orders")
def orders_page():
    return render_template("orders.html")

@app.route("/payments")
def payments_page():
    return render_template("payments.html")

@app.route("/complaints")
def complaints_page():
    return render_template("complaints.html")

@app.route("/predictions")
def predictions_page():
    return render_template("predictions.html")

@app.route("/insights")
def insights_page():
    return render_template("insights.html")

@app.route("/bbd")
def bbd_page():
    return render_template("bbd.html")


# ── SalesSense AI date range: Jan 2025 – Nov 2026 (23 months, full dataset) ───
SS_DATE_FILTER = "order_date >= '2025-01-01' AND order_date <= '2026-11-30'"


# ── KPI API ─────────────────────────────────────────────────────────────────────
@app.route("/api/kpis")
def api_kpis():
    f = SS_DATE_FILTER
    total_orders    = scalar(f"SELECT COUNT(*) FROM bbd_sales WHERE {f}")
    total_revenue   = scalar(
        f"SELECT COALESCE(SUM(recognized_revenue_inr),0) FROM bbd_sales WHERE {f} AND order_status NOT IN ('Cancelled','Returned')"
    )
    successful_pay  = scalar(
        f"SELECT COUNT(*) FROM bbd_sales WHERE {f} AND order_status NOT IN ('Cancelled','Returned')"
    )
    failed_pay      = scalar(
        f"SELECT COUNT(*) FROM bbd_sales WHERE {f} AND order_status='Cancelled'"
    )
    total_complaints = scalar(
        f"SELECT COUNT(*) FROM bbd_sales WHERE {f} AND order_status='Returned'"
    )
    total_products  = scalar(f"SELECT COUNT(DISTINCT product_name) FROM bbd_sales WHERE {f}")
    unique_customers = scalar(f"SELECT COUNT(DISTINCT customer_id) FROM bbd_sales WHERE {f}")
    avg_order_value = scalar(
        f"SELECT COALESCE(AVG(gross_order_value_inr),0) FROM bbd_sales WHERE {f} AND order_status NOT IN ('Cancelled','Returned')"
    )
    return jsonify({
        "total_customers":     int(unique_customers),
        "total_orders":        int(total_orders),
        "total_revenue":       round(float(total_revenue), 2),
        "successful_payments": int(successful_pay),
        "failed_payments":     int(failed_pay),
        "total_complaints":    int(total_complaints),
        "total_products":      int(total_products),
        "avg_order_value":     round(float(avg_order_value), 2),
    })


# ── Chart APIs ──────────────────────────────────────────────────────────────────
@app.route("/api/charts/orders_by_status")
def chart_orders_by_status():
    f = SS_DATE_FILTER
    rows = query(f"""
        SELECT order_status, COUNT(*) AS cnt
        FROM bbd_sales WHERE {f}
        GROUP BY order_status ORDER BY cnt DESC
    """)
    return jsonify({"labels": [r["order_status"] for r in rows],
                    "data":   [r["cnt"] for r in rows]})


@app.route("/api/charts/complaints_by_type")
def chart_complaints_by_type():
    # Derived from return/cancellation reasons via order_status + category
    f = SS_DATE_FILTER
    rows = query(f"""
        SELECT
            CASE order_status
                WHEN 'Cancelled'   THEN 'Order Cancellation'
                WHEN 'Returned'    THEN 'Product Return'
                WHEN 'Processing'  THEN 'Delayed Processing'
                WHEN 'Shipped'     THEN 'Delivery Issue'
                ELSE 'Other'
            END AS complaint_type,
            COUNT(*) AS cnt
        FROM bbd_sales
        WHERE {f} AND order_status IN ('Cancelled','Returned','Processing','Shipped')
        GROUP BY complaint_type ORDER BY cnt DESC
    """)
    return jsonify({"labels": [r["complaint_type"] for r in rows],
                    "data":   [r["cnt"] for r in rows]})


@app.route("/api/charts/complaints_by_severity")
def chart_complaints_by_severity():
    # Map discount brackets to severity: high discount = high complaint potential
    f = SS_DATE_FILTER
    rows = query(f"""
        SELECT
            CASE
                WHEN order_status = 'Cancelled' THEN 'High'
                WHEN order_status = 'Returned'  THEN 'Medium'
                ELSE 'Low'
            END AS severity,
            COUNT(*) AS cnt
        FROM bbd_sales
        WHERE {f}
        GROUP BY severity ORDER BY cnt DESC
    """)
    return jsonify({"labels": [r["severity"] for r in rows],
                    "data":   [r["cnt"] for r in rows]})


@app.route("/api/charts/top_products")
def chart_top_products():
    f = SS_DATE_FILTER
    rows = query(f"""
        SELECT product_name,
               SUM(recognized_revenue_inr) AS revenue
        FROM bbd_sales
        WHERE {f} AND order_status NOT IN ('Cancelled','Returned')
        GROUP BY product_name
        ORDER BY revenue DESC
        LIMIT 5
    """)
    return jsonify({"labels": [r["product_name"] for r in rows],
                    "data":   [round(float(r["revenue"]), 2) for r in rows]})


@app.route("/api/charts/monthly_sales")
def chart_monthly_sales():
    f = SS_DATE_FILTER
    rows = query(f"""
        SELECT DATE_FORMAT(order_date, '%Y-%m') AS month,
               COALESCE(SUM(recognized_revenue_inr), 0) AS revenue
        FROM bbd_sales
        WHERE {f} AND order_status NOT IN ('Cancelled','Returned')
        GROUP BY DATE_FORMAT(order_date, '%Y-%m') ORDER BY month
    """)
    return jsonify({"labels": [r["month"] for r in rows],
                    "data":   [round(float(r["revenue"]), 2) for r in rows]})


@app.route("/api/charts/monthly_orders")
def chart_monthly_orders():
    f = SS_DATE_FILTER
    rows = query(f"""
        SELECT DATE_FORMAT(order_date, '%Y-%m') AS month,
               COUNT(*) AS cnt
        FROM bbd_sales WHERE {f}
        GROUP BY DATE_FORMAT(order_date, '%Y-%m') ORDER BY month
    """)
    return jsonify({"labels": [r["month"] for r in rows],
                    "data":   [r["cnt"] for r in rows]})


@app.route("/api/charts/revenue_by_region")
def chart_revenue_by_region():
    f = SS_DATE_FILTER
    rows = query(f"""
        SELECT city,
               COALESCE(SUM(recognized_revenue_inr), 0) AS revenue
        FROM bbd_sales
        WHERE {f} AND order_status NOT IN ('Cancelled','Returned')
        GROUP BY city ORDER BY revenue DESC
        LIMIT 10
    """)
    return jsonify({"labels": [r["city"] for r in rows],
                    "data":   [round(float(r["revenue"]), 2) for r in rows]})


@app.route("/api/charts/payment_status")
def chart_payment_status():
    # Map to Success (delivered/shipped/processing) vs Cancelled
    f = SS_DATE_FILTER
    rows = query(f"""
        SELECT
            CASE
                WHEN order_status IN ('Delivered','Shipped','Processing') THEN 'Success'
                WHEN order_status = 'Cancelled' THEN 'Failed'
                ELSE 'Pending'
            END AS payment_status,
            COUNT(*) AS cnt
        FROM bbd_sales WHERE {f}
        GROUP BY payment_status ORDER BY cnt DESC
    """)
    return jsonify({"labels": [r["payment_status"] for r in rows],
                    "data":   [r["cnt"] for r in rows]})


@app.route("/api/charts/customer_purchase")
def chart_customer_purchase():
    # Group customers by purchase frequency bracket using bbd_sales
    f = SS_DATE_FILTER
    rows = query(f"""
        SELECT
            CASE
                WHEN order_count >= 5 THEN '5+ Orders'
                WHEN order_count = 4  THEN '4 Orders'
                WHEN order_count = 3  THEN '3 Orders'
                WHEN order_count = 2  THEN '2 Orders'
                ELSE '1 Order'
            END AS age_group,
            COUNT(*) AS orders
        FROM (
            SELECT customer_id, COUNT(*) AS order_count
            FROM bbd_sales WHERE {f}
            GROUP BY customer_id
        ) t
        GROUP BY age_group ORDER BY orders DESC
    """)
    return jsonify({"labels": [r["age_group"] for r in rows],
                    "data":   [r["orders"] for r in rows]})


@app.route("/api/charts/category_performance")
def chart_category_performance():
    f = SS_DATE_FILTER
    rows = query(f"""
        SELECT category,
               COALESCE(SUM(recognized_revenue_inr), 0) AS revenue
        FROM bbd_sales
        WHERE {f} AND order_status NOT IN ('Cancelled','Returned')
        GROUP BY category ORDER BY revenue DESC
    """)
    return jsonify({"labels": [r["category"] for r in rows],
                    "data":   [round(float(r["revenue"]), 2) for r in rows]})


@app.route("/api/charts/delivery_status")
def chart_delivery_status():
    f = SS_DATE_FILTER
    rows = query(f"""
        SELECT order_status AS delivery_status, COUNT(*) AS cnt
        FROM bbd_sales WHERE {f}
        GROUP BY order_status ORDER BY cnt DESC
    """)
    return jsonify({"labels": [r["delivery_status"] for r in rows],
                    "data":   [r["cnt"] for r in rows]})


# ── Table Data APIs ─────────────────────────────────────────────────────────────
@app.route("/api/customers")
def api_customers():
    f = SS_DATE_FILTER
    rows = query(f"""
        SELECT customer_id,
               MAX(city)       AS city,
               MIN(order_date) AS signup_date,
               COUNT(*)        AS total_orders,
               COALESCE(SUM(CASE WHEN order_status NOT IN ('Cancelled','Returned')
                                 THEN recognized_revenue_inr ELSE 0 END), 0) AS total_spent
        FROM bbd_sales WHERE {f}
        GROUP BY customer_id
        ORDER BY total_spent DESC
    """)
    for r in rows:
        r["signup_date"] = str(r["signup_date"]) if r["signup_date"] else ""
        r["total_spent"] = round(float(r["total_spent"]), 2)
        r["age_group"]   = "—"
    return jsonify(rows)


@app.route("/api/products")
def api_products():
    f = SS_DATE_FILTER
    rows = query(f"""
        SELECT product_name,
               category,
               brand,
               ROUND(AVG(mrp_inr), 2)                AS regular_price,
               SUM(quantity)                          AS units_sold,
               COALESCE(SUM(CASE WHEN order_status NOT IN ('Cancelled','Returned')
                                 THEN recognized_revenue_inr ELSE 0 END), 0) AS revenue
        FROM bbd_sales WHERE {f}
        GROUP BY product_name, category, brand
        ORDER BY revenue DESC
    """)
    for r in rows:
        r["product_id"]    = None
        r["regular_price"] = float(r["regular_price"]) if r["regular_price"] else 0.0
        r["revenue"]       = round(float(r["revenue"]), 2)
    return jsonify(rows)


@app.route("/api/orders")
def api_orders():
    f = SS_DATE_FILTER
    rows = query(f"""
        SELECT order_id,
               customer_id,
               order_date          AS order_datetime,
               sale_period,
               order_status,
               gross_order_value_inr AS order_value
        FROM bbd_sales WHERE {f}
        ORDER BY order_date DESC
    """)
    for r in rows:
        r["order_datetime"] = str(r["order_datetime"]) if r["order_datetime"] else ""
        r["order_value"]    = round(float(r["order_value"]), 2)
    return jsonify(rows)


@app.route("/api/payments")
def api_payments():
    f = SS_DATE_FILTER
    rows = query(f"""
        SELECT order_id,
               payment_method,
               CASE WHEN order_status NOT IN ('Cancelled','Returned') THEN 'Success' ELSE 'Failed' END AS payment_status,
               recognized_revenue_inr AS amount,
               order_date             AS payment_datetime
        FROM bbd_sales WHERE {f}
        ORDER BY order_date DESC
    """)
    for r in rows:
        r["payment_id"]       = None
        r["payment_datetime"] = str(r["payment_datetime"]) if r["payment_datetime"] else ""
        r["amount"]           = float(r["amount"])
    return jsonify(rows)


@app.route("/api/complaints")
def api_complaints():
    # Derive complaints from cancelled/returned orders
    f = SS_DATE_FILTER
    rows = query(f"""
        SELECT order_id,
               customer_id,
               CASE order_status
                   WHEN 'Cancelled' THEN 'Order Cancellation'
                   WHEN 'Returned'  THEN 'Product Return'
                   WHEN 'Processing' THEN 'Delayed Processing'
                   ELSE 'Delivery Issue'
               END AS complaint_type,
               CASE order_status
                   WHEN 'Cancelled' THEN 'High'
                   WHEN 'Returned'  THEN 'Medium'
                   ELSE 'Low'
               END AS severity,
               order_date AS complaint_date,
               CASE order_status
                   WHEN 'Delivered' THEN 'Resolved'
                   WHEN 'Cancelled' THEN 'Closed'
                   ELSE 'Open'
               END AS resolution_status
        FROM bbd_sales
        WHERE {f} AND order_status IN ('Cancelled','Returned','Processing','Shipped')
        ORDER BY order_date DESC
    """)
    for r in rows:
        r["complaint_id"]   = None
        r["complaint_date"] = str(r["complaint_date"]) if r["complaint_date"] else ""
    return jsonify(rows)


# ── Predictions API ─────────────────────────────────────────────────────────────
@app.route("/api/predictions/sales")
def api_predictions_sales():
    """Linear-regression forecast using 23-month daily revenue from bbd_sales."""
    import numpy as np
    from sklearn.linear_model import LinearRegression
    from datetime import timedelta

    f = SS_DATE_FILTER
    rows = query(f"""
        SELECT order_date AS day,
               COALESCE(SUM(recognized_revenue_inr), 0) AS revenue
        FROM bbd_sales WHERE {f} AND order_status NOT IN ('Cancelled','Returned')
        GROUP BY order_date ORDER BY order_date
    """)
    if len(rows) < 3:
        return jsonify({"actual_labels": [], "actual_data": [],
                        "predicted_labels": [], "predicted_data": []})

    days  = [r["day"] for r in rows]
    rev   = [float(r["revenue"]) for r in rows]
    X     = np.arange(len(days)).reshape(-1, 1)
    y     = np.array(rev)
    model = LinearRegression().fit(X, y)

    n         = len(days)
    future_X  = np.arange(n, n + 7).reshape(-1, 1)
    future_y  = model.predict(future_X)
    last_day  = days[-1]
    future_days = [(last_day + timedelta(days=i+1)).strftime("%Y-%m-%d") for i in range(7)]

    return jsonify({
        "actual_labels":    [str(d) for d in days],
        "actual_data":      [round(r, 2) for r in rev],
        "predicted_labels": future_days,
        "predicted_data":   [round(max(v, 0), 2) for v in future_y.tolist()],
    })


# ── AI Insights API ─────────────────────────────────────────────────────────────
@app.route("/api/insights")
def api_insights():
    f = SS_DATE_FILTER
    insights = []

    # 1. Best revenue product (Jan 2025 – Nov 2026)
    row = query(f"""
        SELECT product_name, SUM(recognized_revenue_inr) AS rev
        FROM bbd_sales WHERE {f} AND order_status NOT IN ('Cancelled','Returned')
        GROUP BY product_name ORDER BY rev DESC LIMIT 1
    """, one=True)
    if row:
        insights.append({
            "icon": "🏆",
            "title": "Top Revenue Product",
            "text": f"{row['product_name']} generates the highest revenue of ₹{float(row['rev']):,.0f} (Jan 2025–Nov 2026).",
        })

    # 2. Best month
    row = query(f"""
        SELECT DATE_FORMAT(order_date,'%M %Y') AS mo,
               SUM(recognized_revenue_inr) AS rev
        FROM bbd_sales WHERE {f} AND order_status NOT IN ('Cancelled','Returned')
        GROUP BY mo ORDER BY rev DESC LIMIT 1
    """, one=True)
    if row:
        insights.append({
            "icon": "📅",
            "title": "Peak Sales Month",
            "text": f"{row['mo']} recorded the highest monthly revenue of ₹{float(row['rev']):,.0f}.",
        })

    # 3. Most common order issue (cancellations)
    row = query(f"""
        SELECT order_status AS issue, COUNT(*) AS cnt
        FROM bbd_sales WHERE {f} AND order_status IN ('Cancelled','Returned','Processing')
        GROUP BY order_status ORDER BY cnt DESC LIMIT 1
    """, one=True)
    if row:
        insights.append({
            "icon": "⚠️",
            "title": "Most Common Order Issue",
            "text": f"'{row['issue']}' is the most frequent issue ({row['cnt']} cases) in Jan 2025–Nov 2026.",
        })

    # 4. Cancellation rate
    total  = scalar(f"SELECT COUNT(*) FROM bbd_sales WHERE {f}")
    cancel = scalar(f"SELECT COUNT(*) FROM bbd_sales WHERE {f} AND order_status='Cancelled'")
    if total:
        pct = round(cancel / total * 100, 1)
        insights.append({
            "icon": "💳",
            "title": "Cancellation Rate",
            "text": f"{pct}% of orders were cancelled ({cancel:,} of {total:,}) across the 23-month period.",
        })

    # 5. Top city by revenue
    row = query(f"""
        SELECT city, SUM(recognized_revenue_inr) AS rev
        FROM bbd_sales WHERE {f} AND order_status NOT IN ('Cancelled','Returned')
        GROUP BY city ORDER BY rev DESC LIMIT 1
    """, one=True)
    if row:
        insights.append({
            "icon": "🌆",
            "title": "Top City by Revenue",
            "text": f"{row['city']} contributes the most revenue at ₹{float(row['rev']):,.0f} (Jan 2025–Nov 2026).",
        })

    # 6. Best category
    row = query(f"""
        SELECT category, SUM(recognized_revenue_inr) AS rev
        FROM bbd_sales WHERE {f} AND order_status NOT IN ('Cancelled','Returned')
        GROUP BY category ORDER BY rev DESC LIMIT 1
    """, one=True)
    if row:
        insights.append({
            "icon": "📦",
            "title": "Best Performing Category",
            "text": f"'{row['category']}' leads all product categories in revenue across 23 months.",
        })

    # 7. Repeat customers (ordered more than once)
    row = query(f"""
        SELECT COUNT(*) AS cnt FROM (
            SELECT customer_id FROM bbd_sales WHERE {f}
            GROUP BY customer_id HAVING COUNT(*) > 1
        ) t
    """, one=True)
    if row:
        insights.append({
            "icon": "🔄",
            "title": "Repeat Customers",
            "text": f"{row['cnt']:,} customers placed more than one order across Jan 2025–Nov 2026.",
        })

    # 8. Avg discount
    row = query(f"""
        SELECT ROUND(AVG(discount_percent),2) AS avg_d
        FROM bbd_sales WHERE {f}
    """, one=True)
    if row and row["avg_d"]:
        insights.append({
            "icon": "🏷️",
            "title": "Average Discount Offered",
            "text": f"Products were discounted by an average of {row['avg_d']}% across the 23-month period.",
        })

    return jsonify(insights)


# ═══════════════════════════════════════════════════════════════
# BIG BILLION DAYS APIs  (all prefixed /api/bbd/)
# ═══════════════════════════════════════════════════════════════

# ── BBD date filter: latest 2 months (Oct 2026 – Nov 2026) ──────────────────
BBD_DATE_FILTER = "order_date >= '2026-10-01' AND order_date <= '2026-11-30'"


@app.route("/api/bbd/kpis")
def bbd_kpis():
    f = BBD_DATE_FILTER
    total_orders   = scalar(f"SELECT COUNT(*) FROM bbd_sales WHERE {f}")
    total_revenue  = scalar(
        f"SELECT COALESCE(SUM(recognized_revenue_inr),0) FROM bbd_sales WHERE {f}"
    )
    total_delivered = scalar(
        f"SELECT COUNT(*) FROM bbd_sales WHERE {f} AND order_status='Delivered'"
    )
    cancelled      = scalar(
        f"SELECT COUNT(*) FROM bbd_sales WHERE {f} AND order_status='Cancelled'"
    )
    avg_discount   = scalar(
        f"SELECT COALESCE(AVG(discount_percent),0) FROM bbd_sales WHERE {f}"
    )
    avg_order_val  = scalar(
        f"SELECT COALESCE(AVG(gross_order_value_inr),0) FROM bbd_sales WHERE {f} AND order_status NOT IN ('Cancelled','Returned')"
    )
    total_units    = scalar(
        f"SELECT COALESCE(SUM(quantity),0) FROM bbd_sales WHERE {f} AND order_status NOT IN ('Cancelled','Returned')"
    )
    unique_customers = scalar(
        f"SELECT COUNT(DISTINCT customer_id) FROM bbd_sales WHERE {f}"
    )
    return jsonify({
        "total_orders":       int(total_orders),
        "total_revenue":      round(float(total_revenue), 2),
        "total_delivered":    int(total_delivered),
        "cancelled_orders":   int(cancelled),
        "avg_discount":       round(float(avg_discount), 2),
        "avg_order_value":    round(float(avg_order_val), 2),
        "total_units_sold":   int(total_units),
        "unique_customers":   int(unique_customers),
    })


@app.route("/api/bbd/monthly_revenue")
def bbd_monthly_revenue():
    rows = query(f"""
        SELECT year, month_number, month,
               COALESCE(SUM(recognized_revenue_inr), 0) AS revenue,
               COUNT(*) AS orders
        FROM bbd_sales
        WHERE {BBD_DATE_FILTER}
        GROUP BY year, month_number, month
        ORDER BY year, month_number
    """)
    return jsonify([{
        "year":       r["year"],
        "month_num":  r["month_number"],
        "month":      r["month"],
        "label":      f"{r['month'][:3]} {r['year']}",
        "revenue":    round(float(r["revenue"]), 2),
        "orders":     r["orders"],
    } for r in rows])


@app.route("/api/bbd/top_products")
def bbd_top_products():
    rows = query(f"""
        SELECT product_name,
               SUM(recognized_revenue_inr) AS revenue,
               SUM(quantity)               AS units
        FROM bbd_sales
        WHERE {BBD_DATE_FILTER} AND order_status NOT IN ('Cancelled','Returned')
        GROUP BY product_name
        ORDER BY revenue DESC
        LIMIT 10
    """)
    return jsonify({"labels": [r["product_name"] for r in rows],
                    "revenue": [round(float(r["revenue"]), 2) for r in rows],
                    "units":   [int(r["units"]) for r in rows]})


@app.route("/api/bbd/category_sales")
def bbd_category_sales():
    rows = query(f"""
        SELECT category,
               SUM(recognized_revenue_inr) AS revenue,
               COUNT(*) AS orders,
               SUM(quantity) AS units
        FROM bbd_sales
        WHERE {BBD_DATE_FILTER} AND order_status NOT IN ('Cancelled','Returned')
        GROUP BY category
        ORDER BY revenue DESC
    """)
    return jsonify([{
        "category": r["category"],
        "revenue":  round(float(r["revenue"]), 2),
        "orders":   r["orders"],
        "units":    int(r["units"]),
    } for r in rows])


@app.route("/api/bbd/year_comparison")
def bbd_year_comparison():
    rows = query(f"""
        SELECT year,
               month_number,
               month,
               COALESCE(SUM(recognized_revenue_inr), 0) AS revenue,
               COUNT(*) AS orders
        FROM bbd_sales
        WHERE {BBD_DATE_FILTER}
        GROUP BY year, month_number, month
        ORDER BY year, month_number
    """)
    result = {"2026": []}
    for r in rows:
        key = str(r["year"])
        if key in result:
            result[key].append({
                "month":   r["month"][:3],
                "revenue": round(float(r["revenue"]), 2),
                "orders":  r["orders"],
            })
    return jsonify(result)


@app.route("/api/bbd/order_status")
def bbd_order_status():
    rows = query(f"""
        SELECT order_status, COUNT(*) AS cnt
        FROM bbd_sales
        WHERE {BBD_DATE_FILTER}
        GROUP BY order_status
        ORDER BY cnt DESC
    """)
    return jsonify({"labels": [r["order_status"] for r in rows],
                    "data":   [r["cnt"] for r in rows]})


@app.route("/api/bbd/payment_methods")
def bbd_payment_methods():
    rows = query(f"""
        SELECT payment_method,
               COUNT(*) AS cnt,
               COALESCE(SUM(recognized_revenue_inr), 0) AS revenue
        FROM bbd_sales
        WHERE {BBD_DATE_FILTER} AND order_status NOT IN ('Cancelled','Returned')
        GROUP BY payment_method
        ORDER BY revenue DESC
    """)
    return jsonify({"labels":  [r["payment_method"] for r in rows],
                    "counts":  [r["cnt"] for r in rows],
                    "revenue": [round(float(r["revenue"]), 2) for r in rows]})


@app.route("/api/bbd/discount_analysis")
def bbd_discount_analysis():
    rows = query(f"""
        SELECT category,
               ROUND(AVG(discount_percent), 2) AS avg_discount,
               ROUND(MIN(discount_percent), 2) AS min_discount,
               ROUND(MAX(discount_percent), 2) AS max_discount
        FROM bbd_sales
        WHERE {BBD_DATE_FILTER}
        GROUP BY category
        ORDER BY avg_discount DESC
    """)
    return jsonify([{
        "category":    r["category"],
        "avg_discount": float(r["avg_discount"]),
        "min_discount": float(r["min_discount"]),
        "max_discount": float(r["max_discount"]),
    } for r in rows])


@app.route("/api/bbd/top_cities")
def bbd_top_cities():
    rows = query(f"""
        SELECT city, state,
               COALESCE(SUM(recognized_revenue_inr), 0) AS revenue,
               COUNT(*) AS orders
        FROM bbd_sales
        WHERE {BBD_DATE_FILTER} AND order_status NOT IN ('Cancelled','Returned')
        GROUP BY city, state
        ORDER BY revenue DESC
        LIMIT 10
    """)
    return jsonify({"labels":  [r["city"] for r in rows],
                    "revenue": [round(float(r["revenue"]), 2) for r in rows],
                    "orders":  [r["orders"] for r in rows]})


@app.route("/api/bbd/sale_period")
def bbd_sale_period():
    rows = query(f"""
        SELECT sale_period,
               COUNT(*) AS orders,
               COALESCE(SUM(recognized_revenue_inr), 0) AS revenue
        FROM bbd_sales
        WHERE {BBD_DATE_FILTER}
        GROUP BY sale_period
        ORDER BY revenue DESC
    """)
    return jsonify({"labels":  [r["sale_period"] for r in rows],
                    "orders":  [r["orders"] for r in rows],
                    "revenue": [round(float(r["revenue"]), 2) for r in rows]})


@app.route("/api/bbd/brand_performance")
def bbd_brand_performance():
    rows = query(f"""
        SELECT brand,
               COALESCE(SUM(recognized_revenue_inr), 0) AS revenue,
               COUNT(*) AS orders
        FROM bbd_sales
        WHERE {BBD_DATE_FILTER} AND order_status NOT IN ('Cancelled','Returned')
        GROUP BY brand
        ORDER BY revenue DESC
        LIMIT 10
    """)
    return jsonify({"labels":  [r["brand"] for r in rows],
                    "revenue": [round(float(r["revenue"]), 2) for r in rows],
                    "orders":  [r["orders"] for r in rows]})


@app.route("/api/bbd/insights")
def bbd_insights():
    f = BBD_DATE_FILTER
    insights = []

    # 1. Best product
    row = query(f"""
        SELECT product_name, SUM(recognized_revenue_inr) AS rev
        FROM bbd_sales WHERE {f} AND order_status NOT IN ('Cancelled','Returned')
        GROUP BY product_name ORDER BY rev DESC LIMIT 1
    """, one=True)
    if row:
        insights.append({"icon": "🏆", "title": "Top Revenue Product",
            "text": f"{row['product_name']} generated the highest revenue of ₹{float(row['rev']):,.0f} in Oct–Nov 2026."})

    # 2. Best category
    row = query(f"""
        SELECT category, SUM(recognized_revenue_inr) AS rev
        FROM bbd_sales WHERE {f} AND order_status NOT IN ('Cancelled','Returned')
        GROUP BY category ORDER BY rev DESC LIMIT 1
    """, one=True)
    if row:
        insights.append({"icon": "📦", "title": "Top Product Category",
            "text": f"'{row['category']}' leads all categories with ₹{float(row['rev']):,.0f} in revenue (Oct–Nov 2026)."})

    # 3. Oct vs Nov 2026 revenue comparison
    r_oct = scalar(f"SELECT COALESCE(SUM(recognized_revenue_inr),0) FROM bbd_sales WHERE {f} AND month_number=10")
    r_nov = scalar(f"SELECT COALESCE(SUM(recognized_revenue_inr),0) FROM bbd_sales WHERE {f} AND month_number=11")
    if r_oct and r_nov:
        pct  = round((float(r_nov) - float(r_oct)) / float(r_oct) * 100, 1)
        sign = "+" if pct >= 0 else ""
        insights.append({"icon": "📅", "title": "Oct vs Nov 2026 Revenue",
            "text": f"November 2026 revenue changed {sign}{pct}% vs October 2026 (Oct: ₹{float(r_oct):,.0f} → Nov: ₹{float(r_nov):,.0f})."})

    # 4. Best payment method
    row = query(f"""
        SELECT payment_method, COUNT(*) AS cnt
        FROM bbd_sales WHERE {f} AND order_status NOT IN ('Cancelled','Returned')
        GROUP BY payment_method ORDER BY cnt DESC LIMIT 1
    """, one=True)
    if row:
        insights.append({"icon": "💳", "title": "Most Popular Payment Method",
            "text": f"'{row['payment_method']}' is the preferred payment method with {row['cnt']} transactions."})

    # 5. Cancellation rate
    total  = scalar(f"SELECT COUNT(*) FROM bbd_sales WHERE {f}")
    cancel = scalar(f"SELECT COUNT(*) FROM bbd_sales WHERE {f} AND order_status='Cancelled'")
    if total:
        pct = round(cancel / total * 100, 1)
        insights.append({"icon": "⚠️", "title": "Cancellation Rate",
            "text": f"{pct}% of BBD orders were cancelled ({cancel} of {total} orders) in Oct–Nov 2026."})

    # 6. Avg discount during BBD vs Regular (within the 2-month window)
    bbd_disc = scalar(f"""
        SELECT AVG(discount_percent) FROM bbd_sales
        WHERE {f} AND sale_period LIKE '%Big Billion Days%'
    """)
    reg_disc = scalar(f"""
        SELECT AVG(discount_percent) FROM bbd_sales
        WHERE {f} AND sale_period NOT LIKE '%Big Billion Days%'
    """)
    if bbd_disc and reg_disc:
        insights.append({"icon": "🏷️", "title": "BBD vs Regular Discount",
            "text": f"Average discount during Big Billion Days ({round(float(bbd_disc),1)}%) vs Regular Period ({round(float(reg_disc),1)}%) in Oct–Nov 2026."})

    # 7. Top city
    row = query(f"""
        SELECT city, SUM(recognized_revenue_inr) AS rev
        FROM bbd_sales WHERE {f} AND order_status NOT IN ('Cancelled','Returned')
        GROUP BY city ORDER BY rev DESC LIMIT 1
    """, one=True)
    if row:
        insights.append({"icon": "🌆", "title": "Top City by Revenue",
            "text": f"{row['city']} leads all cities with ₹{float(row['rev']):,.0f} in BBD revenue (Oct–Nov 2026)."})

    # 8. Best brand
    row = query(f"""
        SELECT brand, SUM(recognized_revenue_inr) AS rev
        FROM bbd_sales WHERE {f} AND order_status NOT IN ('Cancelled','Returned')
        GROUP BY brand ORDER BY rev DESC LIMIT 1
    """, one=True)
    if row:
        insights.append({"icon": "🥇", "title": "Top Brand",
            "text": f"'{row['brand']}' is the highest-revenue brand in the Oct–Nov 2026 BBD dataset."})

    return jsonify(insights)


if __name__ == "__main__":
    app.run(debug=True, port=5000)
