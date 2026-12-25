import type { ReactNode } from "react";

export function PageHeader({
  title,
  text,
  children,
}: {
  title: ReactNode;
  text: string;
  children?: ReactNode;
}) {
  return (
    <div className="mb-5 flex flex-wrap items-center justify-between gap-4">
      <div>
        <h1 className="text-[28px] leading-tight font-bold tracking-tight">
          {title}
        </h1>
        <p className="text-muted">{text}</p>
      </div>
      {children}
    </div>
  );
}
