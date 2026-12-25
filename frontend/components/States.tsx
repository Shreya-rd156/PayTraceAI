/** The three states every page needs: loading, error and empty. */

export function Loading({ label = "Loading" }: { label?: string }) {
  return (
    <div role="status" className="space-y-4">
      <span className="sr-only">{label}</span>
      {[24, 40, 64].map((height) => (
        <div
          key={height}
          style={{ height: height * 3 }}
          className="animate-pulse rounded-[10px] bg-line/60 motion-reduce:animate-none"
        />
      ))}
    </div>
  );
}

export function ErrorMessage({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div role="alert" className="card border-problem bg-problem-soft">
      <p className="font-semibold text-problem">{message}</p>
      {onRetry && (
        <button onClick={onRetry} className="button button-reject mt-4">
          Try again
        </button>
      )}
    </div>
  );
}

export function EmptyState({ title, text }: { title: string; text: string }) {
  return (
    <div className="py-10 text-center">
      <p className="text-lg font-semibold">{title}</p>
      <p className="mx-auto mt-1 max-w-md text-muted">{text}</p>
    </div>
  );
}
