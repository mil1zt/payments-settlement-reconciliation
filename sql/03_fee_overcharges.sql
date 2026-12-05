-- Captured payments charged more than the contracted MDR for their method (one paisa allowed for rounding).
SELECT t.txn_id, t.order_id, t.created_at, t.method, t.amount,
       r.mdr_rate                                  AS contract_rate,
       ROUND(t.fee / t.amount, 4)                  AS charged_rate,
       t.fee,
       ROUND(t.amount * r.mdr_rate, 2)             AS expected_fee,
       ROUND(t.fee - t.amount * r.mdr_rate, 2)     AS excess_fee
FROM gateway_transactions t
JOIN contract_rates r ON r.method = t.method
WHERE t.txn_type = 'payment' AND t.status = 'captured'
  AND t.fee - ROUND(t.amount * r.mdr_rate, 2) > 0.011
ORDER BY t.created_at;
