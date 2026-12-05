-- Orders vs gateway: one row per order and issue. Mirrors payrec.recon.order_exceptions.
WITH gw AS (
    SELECT order_id,
           SUM(CASE WHEN txn_type = 'payment' AND status = 'captured' THEN 1 ELSE 0 END)       AS captures,
           SUM(CASE WHEN txn_type = 'payment' AND status = 'captured' THEN amount ELSE 0 END)  AS captured_amount,
           -SUM(CASE WHEN txn_type = 'refund' THEN amount ELSE 0 END)                         AS gateway_refund,
           -SUM(CASE WHEN txn_type = 'chargeback' THEN amount ELSE 0 END)                     AS chargeback
    FROM gateway_transactions
    GROUP BY order_id
),
o AS (
    SELECT o.order_id, o.store_status, o.order_value, o.store_refund_amount,
           COALESCE(g.captures, 0) AS captures, COALESCE(g.captured_amount, 0) AS captured_amount,
           COALESCE(g.gateway_refund, 0) AS gateway_refund, COALESCE(g.chargeback, 0) AS chargeback
    FROM orders o LEFT JOIN gw g USING (order_id)
)
SELECT order_id, 'Marked paid in store, payment never captured' AS issue, order_value AS amount_at_stake
FROM o WHERE store_status IN ('Paid', 'Refunded') AND captures = 0
UNION ALL
SELECT order_id, 'Customer charged more than once', captured_amount - captured_amount / captures FROM o WHERE captures > 1
UNION ALL
SELECT order_id, 'Captured amount differs from order value', captured_amount - order_value
FROM o WHERE captures = 1 AND ABS(captured_amount - order_value) > 0.5
UNION ALL
SELECT order_id, 'Refund in gateway, not recorded in store', gateway_refund FROM o WHERE gateway_refund > 0 AND store_refund_amount = 0
UNION ALL
SELECT order_id, 'Refund recorded in store, never processed', store_refund_amount FROM o WHERE store_refund_amount > 0 AND gateway_refund = 0
UNION ALL
SELECT order_id, 'Chargeback deducted, not known to store', chargeback FROM o WHERE chargeback > 0
UNION ALL
SELECT g.order_id, 'Gateway payment with no order in the store', g.captured_amount
FROM gw g WHERE NOT EXISTS (SELECT 1 FROM orders x WHERE x.order_id = g.order_id)
ORDER BY issue, order_id;
