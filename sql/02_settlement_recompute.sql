-- Recompute every settlement batch from its transactions and compare with the gateway's settlement report.
WITH calc AS (
    SELECT settlement_id,
           SUM(CASE WHEN txn_type = 'payment' THEN amount ELSE 0 END)                                    AS gross,
           -SUM(CASE WHEN txn_type = 'refund' THEN amount ELSE 0 END)                                    AS refunds,
           -SUM(CASE WHEN txn_type = 'chargeback' THEN amount ELSE 0 END)                                AS chargebacks,
           SUM(fee) AS fees, SUM(gst_on_fee) AS gst
    FROM gateway_transactions
    WHERE settlement_id IS NOT NULL
    GROUP BY settlement_id
)
SELECT s.settlement_id, s.net_amount,
       ROUND(c.gross - c.refunds - c.chargebacks - c.fees - c.gst, 2)               AS recomputed_net,
       ROUND(s.net_amount - (c.gross - c.refunds - c.chargebacks - c.fees - c.gst), 2) AS difference
FROM gateway_settlements s
LEFT JOIN calc c USING (settlement_id)
ORDER BY s.settlement_id;
