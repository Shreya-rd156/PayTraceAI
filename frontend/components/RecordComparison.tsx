import type { ReactNode } from "react";
import { dateTime, money, sentence } from "@/lib/format";
import type { CaseDetail } from "@/lib/types";

type Totals = { paid: number; refunded: number };
type Line = { id: string; text: string; time: string };

const sum = (values: number[]) => values.reduce((a, b) => a + b, 0);

/** The shop, gateway and bank side by side, with disagreements highlighted. */
export function RecordComparison({ detail }: { detail: CaseDetail }) {
  const { order, transactions, settlements } = detail;
  const captured = transactions.filter((item) => item.status === "captured");
  const amounts = (kind: string) =>
    captured
      .filter((item) => item.kind === kind)
      .map((item) => item.amount_paise);

  const gateway: Totals = {
    paid: sum(amounts("payment")),
    refunded: sum(amounts("refund")),
  };
  const counted = order?.status === "paid" || order?.status === "refunded";
  const shop: Totals = {
    paid: counted ? order.amount_paise : 0,
    refunded: order?.refunded_paise ?? 0,
  };
  const settled = settlements.map((item) => item.amount_paise);
  const bank: Totals = {
    paid: sum(settled.filter((value) => value > 0)),
    refunded: Math.abs(sum(settled.filter((value) => value < 0))),
  };

  return (
    <section aria-label="Record comparison">
      <div className="grid gap-4 lg:grid-cols-3">
        <RecordCard
          title="Shop order"
          totals={shop}
          reference={gateway}
          empty={order ? null : "The shop has no order with this reference."}
          lines={
            order
              ? [
                  {
                    id: order.id,
                    text: `${money(order.amount_paise)}, ${order.status}`,
                    time: order.created_at,
                  },
                ]
              : []
          }
        />
        <RecordCard
          title="Payment gateway"
          totals={gateway}
          reference={gateway}
          empty={transactions.length ? null : "No gateway transactions."}
          lines={transactions.map((item) => ({
            id: item.id,
            text: `${sentence(item.kind)} ${money(item.amount_paise)}, ${item.status}`,
            time: item.created_at,
          }))}
        />
        <RecordCard
          title="Bank settlement"
          totals={bank}
          reference={gateway}
          empty={settlements.length ? null : "The bank has paid nothing yet."}
          lines={settlements.map((item) => ({
            id: item.id,
            text: money(item.amount_paise),
            time: item.settled_at,
          }))}
        />
      </div>
      <p className="mt-2 text-sm text-muted">
        Burgundy rows differ from the payment gateway.
      </p>
      {order?.customer_note && (
        <figure className="card mt-4">
          <figcaption className="text-sm text-muted">
            Customer note. Typed by the customer, so do not trust it blindly.
          </figcaption>
          <blockquote className="mt-1">{order.customer_note}</blockquote>
        </figure>
      )}
    </section>
  );
}

function RecordCard({
  title,
  totals,
  reference,
  empty,
  lines,
}: {
  title: string;
  totals: Totals;
  reference: Totals;
  empty: string | null;
  lines: Line[];
}) {
  const net = totals.paid - totals.refunded;
  return (
    <div className="card">
      <h2 className="mb-2 text-lg font-bold">{title}</h2>
      {empty && (
        <p className="mb-2 rounded-md bg-problem-soft px-2.5 py-2 font-semibold text-problem">
          {empty}
        </p>
      )}
      <Row label="Paid" different={totals.paid !== reference.paid}>
        {money(totals.paid)}
      </Row>
      <Row label="Refunded" different={totals.refunded !== reference.refunded}>
        {money(totals.refunded)}
      </Row>
      <Row
        label="Net amount"
        different={net !== reference.paid - reference.refunded}
      >
        {money(net)}
      </Row>
      <ul className="mt-3 space-y-2 border-t border-line pt-3 text-sm">
        {lines.map((line) => (
          <li key={line.id}>
            <span className="font-mono text-[13px] break-all text-link">
              {line.id}
            </span>
            <br />
            {line.text}
            <span className="text-muted"> on {dateTime(line.time)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Row({
  label,
  different,
  children,
}: {
  label: string;
  different: boolean;
  children: ReactNode;
}) {
  return (
    <p
      className={`-mx-2.5 flex justify-between gap-3 rounded-md px-2.5 py-2 ${
        different ? "bg-problem-soft text-problem" : ""
      }`}
    >
      <span className={different ? "" : "text-muted"}>
        {label}
        {different && <span className="sr-only"> (different)</span>}
      </span>
      <strong>{children}</strong>
    </p>
  );
}
