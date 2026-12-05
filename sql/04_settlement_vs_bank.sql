-- Match each settlement to a bank credit on its UTR and classify the month-end status.
WITH gw_bank AS (
    SELECT txn_date, description, amount,
           SUBSTR(description, INSTR(description, 'PNST'), 12) AS utr
    FROM bank_statement
    WHERE UPPER(description) LIKE '%PAYNEST%' AND INSTR(description, 'PNST') > 0
)
SELECT s.settlement_id, s.settlement_date, s.utr, s.net_amount, b.txn_date AS bank_date, b.amount AS bank_amount,
       ROUND(COALESCE(b.amount, 0) - s.net_amount, 2) AS difference,
       CASE WHEN b.amount IS NULL AND s.settlement_date > '2026-11-30' THEN 'In transit at month end'
            WHEN b.amount IS NULL THEN 'Not received - chase gateway'
            WHEN b.amount < s.net_amount - 0.5 THEN 'Short credit - claim from gateway'
            WHEN b.amount > s.net_amount + 0.5 THEN 'Excess credit - confirm with gateway'
            ELSE 'Received in full' END AS status
FROM gateway_settlements s
LEFT JOIN gw_bank b ON b.utr = s.utr
ORDER BY s.settlement_date;
