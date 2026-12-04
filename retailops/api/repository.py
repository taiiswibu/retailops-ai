"""Parameterized queries over the active historical snapshot."""

from psycopg import sql
from psycopg.rows import dict_row

SOURCE = sql.SQL("FROM historical.active_transaction_lines")
FILTER = sql.SQL("""
    WHERE invoice_date >= %(start)s AND invoice_date < %(end)s
      AND (%(country)s::text IS NULL OR country = %(country)s)
      AND (%(stock_code)s::text IS NULL OR stock_code = %(stock_code)s)
""")
AGGREGATES = sql.SQL("""
    count(*) AS lines,
    count(DISTINCT invoice_date::date) AS observed_days,
    count(*) FILTER (WHERE event_kind = 'sale') AS sale_lines,
    count(DISTINCT invoice_no) FILTER (WHERE event_kind = 'sale') AS sale_invoices,
    count(DISTINCT invoice_no) FILTER (WHERE event_kind = 'cancellation') AS cancellation_invoices,
    coalesce(sum(line_value_gbp) FILTER (WHERE event_kind = 'sale'), 0) AS gross_gbp,
    -coalesce(sum(line_value_gbp) FILTER (WHERE event_kind = 'cancellation'), 0) AS cancellation_gbp,
    coalesce(sum(line_value_gbp) FILTER (WHERE event_kind = 'adjustment'), 0) AS adjustment_gbp
""")
METRICS = sql.SQL("""
    *, gross_gbp - cancellation_gbp AS net_gbp, gross_gbp / nullif(sale_invoices, 0) AS aov_gbp
""")
CUSTOMER_SALES = sql.SQL("""
    SELECT customer_id, count(DISTINCT invoice_no) AS invoices,
           sum(line_value_gbp) AS gbp, max(invoice_date)::date AS last_purchase
    {source} {filter}
      AND event_kind = 'sale' AND nullif(customer_id, '') IS NOT NULL
    GROUP BY customer_id
""").format(source=SOURCE, filter=FILTER)


def fetch(connection, query, params=None):
    with connection.cursor(row_factory=dict_row) as cursor:
        return cursor.execute(query, params).fetchall()


def snapshot(connection):
    rows = fetch(connection, """
        SELECT source_sha256, processed_at, loaded_at,
               (SELECT invoice_date FROM historical.active_transaction_lines
                ORDER BY invoice_date ASC LIMIT 1) AS first_seen,
               (SELECT invoice_date FROM historical.active_transaction_lines
                ORDER BY invoice_date DESC LIMIT 1) AS last_seen
        FROM historical.snapshots JOIN historical.active_snapshot USING (source_sha256)
    """)
    return rows[0] if rows else None


def kpis(connection, params):
    return fetch(connection, sql.SQL("""
        SELECT {metrics} FROM (SELECT {aggregates} {source} {filter}) AS totals
    """).format(metrics=METRICS, aggregates=AGGREGATES, source=SOURCE, filter=FILTER), params)[0]


def trends(connection, params):
    return fetch(connection, sql.SQL("""
        SELECT {metrics} FROM (
            SELECT date_trunc(%(grain)s, invoice_date)::date AS bucket, {aggregates}
            {source} {filter} GROUP BY 1
        ) AS totals ORDER BY bucket
    """).format(metrics=METRICS, aggregates=AGGREGATES, source=SOURCE, filter=FILTER), params)


def ranked(connection, params, group, order):
    eligibility = {
        "gross_gbp": sql.SQL("gross_gbp > 0"),
        "cancellation_gbp": sql.SQL("cancellation_gbp > 0"),
        "market": sql.SQL("true"),
    }
    return fetch(connection, sql.SQL("""
        SELECT * FROM (
            SELECT {metrics}, gross_gbp / nullif(sum(gross_gbp) OVER (), 0) AS gross_share
            FROM (
                SELECT {group} AS key, {aggregates}
                {source} {filter} GROUP BY 1
            ) AS totals
        ) AS ranking
        WHERE {eligibility}
        ORDER BY {order} DESC, key COLLATE "C" LIMIT %(limit)s OFFSET %(offset)s
    """).format(metrics=METRICS, group=sql.Identifier(group), aggregates=AGGREGATES,
                source=SOURCE, filter=FILTER, eligibility=eligibility[order],
                order=sql.Identifier("gross_gbp" if order == "market" else order)), params)


def customer_summary(connection, params):
    return fetch(connection, sql.SQL("""
        WITH customers AS ({customer_sales}),
        coverage AS (
            SELECT count(*) AS sale_lines,
                   count(*) FILTER (WHERE nullif(customer_id, '') IS NOT NULL) AS known_sale_lines
            {source} {filter} AND event_kind = 'sale'
        ),
        summary AS (
            SELECT count(*) AS known_customers, count(*) FILTER (WHERE invoices > 1) AS repeat_customers,
                   avg(invoices) AS average_invoices, coalesce(sum(gbp), 0) AS known_gross_gbp
            FROM customers
        )
        SELECT *, known_sale_lines::numeric / nullif(sale_lines, 0) AS coverage_ratio,
                  repeat_customers::numeric / nullif(known_customers, 0) AS repeat_ratio
        FROM summary CROSS JOIN coverage
    """).format(customer_sales=CUSTOMER_SALES, source=SOURCE, filter=FILTER), params)[0]


def segments(connection, params):
    return fetch(connection, sql.SQL("""
        WITH customers AS ({customer_sales}), scored AS (
            SELECT *, %(end)s::date - 1 - last_purchase AS recency_days,
                   CASE WHEN %(end)s::date - 1 - last_purchase <= 30 THEN 3
                        WHEN %(end)s::date - 1 - last_purchase <= 90 THEN 2 ELSE 1 END AS r,
                   CASE WHEN invoices >= 5 THEN 3 WHEN invoices >= 2 THEN 2 ELSE 1 END AS f,
                   CASE WHEN gbp >= 500 THEN 3 WHEN gbp >= 100 THEN 2 ELSE 1 END AS m
            FROM customers
        ), labeled AS (
            SELECT *, CASE WHEN r = 3 AND f >= 2 AND m = 3 THEN 'active_high_value'
                           WHEN r = 3 AND f = 1 THEN 'recent_single'
                           WHEN r = 1 AND (f >= 2 OR m = 3) THEN 'lapsed_priority'
                           ELSE 'monitor' END AS segment
            FROM scored
        )
        SELECT segment, count(*) AS customers, avg(recency_days) AS avg_recency_days,
               avg(invoices) AS avg_frequency, sum(gbp) AS gross_gbp,
               avg(r) AS avg_r, avg(f) AS avg_f, avg(m) AS avg_m
        FROM labeled GROUP BY segment ORDER BY customers DESC, segment
    """).format(customer_sales=CUSTOMER_SALES), params)
