interface Metric {
  label: string
  value: string | number
  hint?: string
}

interface MetricsGridProps {
  metrics: Metric[]
}

export function MetricsGrid({ metrics }: MetricsGridProps) {
  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
      {metrics.map((m) => (
        <div
          key={m.label}
          className="rounded-xl border border-[#334155] bg-[#1E293B] px-5 py-4"
          title={m.hint}
        >
          <p className="text-xs font-semibold uppercase tracking-widest text-[#64748B]">
            {m.label}
          </p>
          <p className="mt-1 text-2xl font-bold text-[#F1F5F9]">{m.value}</p>
        </div>
      ))}
    </div>
  )
}
