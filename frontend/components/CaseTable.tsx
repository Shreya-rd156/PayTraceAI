import Link from "next/link";
import { money, TYPE_LABELS } from "@/lib/format";
import type { Case } from "@/lib/types";
import { StatusTag } from "./StatusTag";

export function CaseTable({ cases }: { cases: Case[] }) {
  return (
    <table className="w-full text-left">
      <thead className="hidden text-sm text-muted sm:table-header-group">
        <tr>
          <th className="pr-4 pb-2 font-medium">Order</th>
          <th className="pr-4 pb-2 font-medium">Type</th>
          <th className="pr-6 pb-2 text-right font-medium">At risk</th>
          <th className="pb-2 font-medium">Status</th>
        </tr>
      </thead>
      <tbody>
        {cases.map((item) => (
          // On a phone, each row becomes a small two-column block.
          <tr
            key={item.id}
            className="relative grid grid-cols-2 gap-1 border-t border-line py-3 hover:bg-page sm:table-row"
          >
            <td className="sm:py-3.5 sm:pr-4">
              <Link
                href={`/cases/${item.id}`}
                // The link covers the whole row, so it is easy to press.
                className="font-mono text-sm font-semibold text-link after:absolute after:inset-0"
              >
                {item.order_ref}
              </Link>
            </td>
            <td className="text-right sm:pr-4 sm:text-left">
              {TYPE_LABELS[item.case_type]}
            </td>
            <td className="sm:pr-6 sm:text-right">
              {money(item.amount_at_risk_paise)}
            </td>
            <td className="text-right sm:text-left">
              <StatusTag status={item.status} />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
