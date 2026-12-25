import { STATUS_LABELS, TYPE_LABELS } from "@/lib/format";

export type Filters = { search: string; status: string; case_type: string };

export const NO_FILTERS: Filters = { search: "", status: "", case_type: "" };

export function CaseFilters({
  filters,
  onChange,
}: {
  filters: Filters;
  onChange: (filters: Filters) => void;
}) {
  return (
    <div className="mb-5 grid gap-3 sm:grid-cols-[2fr_1fr_1fr]">
      <label className="text-sm font-medium">
        Search
        <input
          type="search"
          value={filters.search}
          maxLength={60}
          placeholder="Order or payment ID"
          onChange={(event) =>
            onChange({ ...filters, search: event.target.value })
          }
          className="field mt-1 font-normal"
        />
      </label>
      <Select
        label="Status"
        value={filters.status}
        options={STATUS_LABELS}
        onChange={(status) => onChange({ ...filters, status })}
      />
      <Select
        label="Type"
        value={filters.case_type}
        options={TYPE_LABELS}
        onChange={(case_type) => onChange({ ...filters, case_type })}
      />
    </div>
  );
}

function Select({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: Record<string, string>;
  onChange: (value: string) => void;
}) {
  return (
    <label className="text-sm font-medium">
      {label}
      <select
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className="field mt-1 font-normal"
      >
        <option value="">All</option>
        {Object.entries(options).map(([key, text]) => (
          <option key={key} value={key}>
            {text}
          </option>
        ))}
      </select>
    </label>
  );
}
