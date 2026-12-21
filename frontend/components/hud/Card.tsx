// The right-hand cards' shell: one raised surface with a hairline, a display-face title, an optional one-line
// description and header actions. Content inside a card is separated by hairlines and spacing, never by nested cards.
export default function Card({
  title,
  subtitle,
  children,
  right,
  urdu = false,
}: {
  title: string;
  subtitle?: string;
  children: React.ReactNode;
  right?: React.ReactNode;
  urdu?: boolean;
}) {
  return (
    <section className="panel p-4">
      <header className={`mb-4 flex flex-wrap items-start justify-between gap-x-4 gap-y-2 ${urdu ? "flex-row-reverse" : ""}`}>
        <div className={`min-w-0 ${urdu ? "text-right" : ""}`}>
          <h2 className={`text-title text-ink ${urdu ? "urdu leading-snug" : ""}`}>{title}</h2>
          {subtitle && <p className={`mt-1 text-caption text-ink-2 ${urdu ? "urdu leading-relaxed" : ""}`}>{subtitle}</p>}
        </div>
        {right}
      </header>
      {children}
    </section>
  );
}
