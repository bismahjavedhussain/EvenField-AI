// Loading placeholders that keep the final layout's shape, so nothing jumps when the data arrives.
export function Bar({ className = "" }: { className?: string }) {
  return <div className={`skeleton ${className}`} aria-hidden="true" />;
}

/** The whole command centre while the snapshot loads: header, KPI band, map stage and the first cards. */
export function DashboardSkeleton({ label }: { label: string }) {
  return (
    <main className="flex min-h-screen flex-col" aria-busy="true">
      <p className="sr-only" role="status">
        {label}
      </p>
      <div className="flex h-14 items-center gap-4 border-b border-line px-4 md:px-6">
        <Bar className="h-6 w-28" />
        <Bar className="hidden h-4 w-80 md:block" />
        <span className="flex-1" />
        <Bar className="h-7 w-24" />
      </div>
      <div className="px-4 pt-4 md:px-6">
        <Bar className="mb-2 h-4 w-72" />
        <div className="grid grid-cols-2 gap-px overflow-hidden rounded-panel border border-line bg-line md:grid-cols-3 xl:grid-cols-6">
          {Array.from({ length: 6 }, (_, i) => (
            <div key={i} className="flex flex-col gap-2 bg-surface-1 p-4">
              <Bar className="h-3 w-24" />
              <Bar className="h-7 w-28" />
              <Bar className="h-3 w-20" />
            </div>
          ))}
        </div>
      </div>
      <div className="grid grid-cols-1 gap-4 p-4 md:px-6 xl:grid-cols-[minmax(0,1fr)_420px]">
        <div className="panel h-[70vh] min-h-[420px] p-4">
          <Bar className="h-full w-full" />
        </div>
        <div className="flex flex-col gap-4">
          {[260, 200, 240].map((h) => (
            <div key={h} className="panel flex flex-col gap-2 p-4" style={{ height: h }}>
              <Bar className="h-4 w-40" />
              <Bar className="h-3 w-56" />
              <Bar className="mt-2 flex-1" />
            </div>
          ))}
        </div>
      </div>
    </main>
  );
}
