// One segmented control for every either/or switch in the interface (language, plan, energy source, week/season,
// camera, usual practice/EvenField, irrigation unit). Each option is a toggle button with aria-pressed.
import type { Lang } from "@/lib/types";

export interface SegOption<T> {
  value: T;
  label: string;
  disabled?: boolean;
  title?: string;
}

export default function Segmented<T extends string | boolean>({
  options,
  value,
  onChange,
  label,
  lang,
  className = "",
}: {
  options: SegOption<T>[];
  value: T;
  onChange: (v: T) => void;
  label: string;
  lang: Lang;
  className?: string;
}) {
  return (
    <div role="group" aria-label={label} className={`seg ${className}`}>
      {options.map((o) => (
        <button
          key={String(o.value)}
          type="button"
          aria-pressed={value === o.value}
          disabled={o.disabled}
          title={o.title}
          onClick={() => onChange(o.value)}
          className={lang === "ur" && /[\u0600-\u06ff]/.test(o.label) ? "urdu leading-none" : ""}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}
