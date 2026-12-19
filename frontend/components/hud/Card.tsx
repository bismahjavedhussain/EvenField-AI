export default function Card({
  title,
  subtitle,
  children,
  right,
}: {
  title: string;
  subtitle?: string;
  children: React.ReactNode;
  right?: React.ReactNode;
}) {
  return (
    <section className="rounded-2xl border border-white/10 bg-card/95 p-4 shadow-[0_1px_0_rgba(255,255,255,0.04)_inset]">
      <header className="mb-3 flex items-start justify-between gap-3">
        <div>
          <h2 className="text-[13px] font-semibold tracking-wide text-ink">{title}</h2>
          {subtitle && <p className="mt-0.5 text-[11px] leading-snug text-ink2">{subtitle}</p>}
        </div>
        {right}
      </header>
      {children}
    </section>
  );
}
