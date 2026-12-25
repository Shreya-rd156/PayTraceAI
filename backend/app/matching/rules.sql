-- Finds every order reference whose three records disagree, and explains the
-- easy ones. A rule is used only when the evidence is complete. Anything else,
-- including every case with a customer note, is left as 'unknown' for the agent.

WITH refs AS (
    SELECT id AS order_ref FROM orders
    UNION
    SELECT order_ref FROM gateway_transactions
),

-- One row per order reference: what the payment gateway recorded.
gateway AS (
    SELECT
        order_ref,
        min(customer_id) AS customer_id,
        count(*) AS transactions,
        count(*) FILTER (WHERE kind = 'payment' AND status = 'captured') AS payments,
        coalesce(sum(amount_paise) FILTER (
            WHERE kind = 'payment' AND status = 'captured'), 0) AS paid,
        coalesce(sum(amount_paise) FILTER (
            WHERE kind = 'refund' AND status = 'captured'), 0) AS refunded,
        coalesce(sum(amount_paise) FILTER (
            WHERE kind = 'refund' AND status = 'pending'), 0) AS refund_pending,
        min(created_at) FILTER (
            WHERE kind = 'payment' AND status = 'captured') AS first_paid_at,
        max(created_at) FILTER (
            WHERE kind = 'payment' AND status = 'captured') AS last_paid_at,
        -- The newest captured payment is the one to refund or wait for.
        (array_agg(id ORDER BY created_at DESC, id) FILTER (
            WHERE kind = 'payment' AND status = 'captured'))[1] AS last_payment_id,
        array_agg(id ORDER BY created_at, id) AS transaction_ids
    FROM gateway_transactions
    GROUP BY order_ref
),

-- One row per order reference: what reached the bank.
bank AS (
    SELECT
        t.order_ref,
        sum(s.amount_paise) AS settled,
        max(s.settled_at) FILTER (WHERE s.amount_paise > 0) AS last_settled_at,
        array_agg(s.id ORDER BY s.settled_at, s.id) AS settlement_ids
    FROM bank_settlements s
    JOIN gateway_transactions t ON t.id = s.gateway_ref
    GROUP BY t.order_ref
),

facts AS (
    SELECT
        refs.order_ref,
        o.id IS NOT NULL AS order_exists,
        o.status,
        o.amount_paise AS order_amount,
        o.customer_note,
        coalesce(g.transactions, 0) AS transactions,
        coalesce(g.payments, 0) AS payments,
        coalesce(g.paid, 0) AS paid,
        coalesce(g.refunded, 0) AS refunded,
        coalesce(g.refund_pending, 0) AS refund_pending,
        coalesce(b.settled, 0) AS settled,
        g.first_paid_at,
        g.last_paid_at,
        g.last_payment_id,
        b.last_settled_at,
        -- What the shop believes it earned from this order.
        CASE WHEN o.status IN ('paid', 'refunded')
             THEN o.amount_paise - o.refunded_paise ELSE 0 END AS shop_net,
        o.refunded_paise AS shop_refunded,
        EXISTS (
            SELECT 1 FROM orders other WHERE other.customer_id = g.customer_id
        ) AS customer_has_orders,
        array_remove(
            array_cat(array_cat(ARRAY[o.id], g.transaction_ids), b.settlement_ids),
            NULL
        ) AS record_ids
    FROM refs
    LEFT JOIN orders o ON o.id = refs.order_ref
    LEFT JOIN gateway g ON g.order_ref = refs.order_ref
    LEFT JOIN bank b ON b.order_ref = refs.order_ref
),

mismatches AS (
    SELECT * FROM facts
    WHERE shop_net <> paid - refunded                -- shop and gateway disagree
       OR refund_pending > 0                         -- a refund is stuck
       OR payments > 1                               -- paid more than once
       -- The bank has not paid the right amount within three days.
       OR (settled <> paid - refunded AND last_paid_at < now() - interval '3 days')
       OR last_settled_at > last_paid_at + interval '3 days'
),

explained AS (
    SELECT *,
        CASE
            -- A note may change the meaning, and SQL cannot read it.
            WHEN customer_note IS NOT NULL THEN 'unknown'

            WHEN NOT order_exists AND transactions = 1 AND payments = 1
                 AND settled = paid AND NOT customer_has_orders
                THEN 'missing_order'

            WHEN status = 'paid' AND transactions = 2 AND payments = 2
                 AND paid = 2 * order_amount AND settled = paid
                 AND last_paid_at - first_paid_at <= interval '10 minutes'
                THEN 'duplicate_payment'

            WHEN status = 'pending' AND transactions = 1 AND paid = order_amount
                 AND settled = paid
                THEN 'missing_confirmation'

            WHEN status = 'paid' AND transactions = 1 AND paid > order_amount
                 AND settled = paid
                THEN 'wrong_amount'

            WHEN status = 'paid' AND transactions = 1 AND paid = order_amount
                 AND settled = 0
                THEN 'late_settlement'

            WHEN status = 'paid' AND transactions = 2 AND payments = 1
                 AND paid = order_amount AND shop_refunded = 0
                 AND refunded > 0 AND refunded < order_amount
                 AND settled = paid - refunded
                THEN 'partial_refund'

            ELSE 'unknown'
        END AS cause
    FROM mismatches
)

SELECT
    order_ref,
    last_payment_id AS gateway_ref,
    cause,
    CASE
        WHEN cause IN ('duplicate_payment', 'wrong_amount', 'late_settlement')
            THEN last_payment_id
        WHEN cause <> 'unknown' THEN order_ref
    END AS target_id,
    -- The biggest disagreement between any two of the three records.
    greatest(
        abs(shop_net - (paid - refunded)),
        abs(paid - refunded - settled),
        refund_pending
    ) AS amount_at_risk_paise,
    record_ids
FROM explained
WHERE CAST(:order_ref AS text) IS NULL OR order_ref = :order_ref
ORDER BY order_ref
