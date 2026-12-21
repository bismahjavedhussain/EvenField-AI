"use client";

// Small primitives: a number that tweens when its value changes, a stat (number, unit, label, comparison), and a
// switch. Numbers never jump when a toggle changes the data; with reduced motion they change instantly.
import { animate, motion, useReducedMotion } from "motion/react";
import { useEffect, useRef, type ReactNode } from "react";
import { DUR, EASE_OUT, T } from "@/lib/motion";

export function Tween({ value, format }: { value: number; format: (x: number) => string }) {
  const ref = useRef<HTMLSpanElement | null>(null);
  const prev = useRef(value);
  const reduced = useReducedMotion();
  useEffect(() => {
    const from = prev.current;
    prev.current = value;
    if (!ref.current) return;
    if (reduced || from === value || !Number.isFinite(from)) {
      ref.current.textContent = format(value);
      return;
    }
    const c = animate(from, value, {
      duration: DUR.data,
      ease: EASE_OUT,
      onUpdate: (v) => {
        if (ref.current) ref.current.textContent = format(v);
      },
    });
    return () => c.stop();
  }, [value, format, reduced]);
  return (
    <span ref={ref} dir="ltr" className="tabular-nums">
      {format(value)}
    </span>
  );
}

/** A number with its unit, a label and the comparison it is made against. */
export function Stat({
  number,
  unit,
  label,
  note,
  size = "stat",
  tone = "ink",
  urdu = false,
}: {
  number: ReactNode;
  unit?: string;
  label: ReactNode;
  note?: ReactNode;
  size?: "numeral" | "stat";
  tone?: "ink" | "water";
  urdu?: boolean;
}) {
  return (
    <div className="min-w-0">
      <div dir="ltr" className={`inline-flex items-baseline gap-2 ${tone === "water" ? "text-water" : "text-ink"}`}>
        <span className={`tabular-nums ${size === "numeral" ? "text-numeral" : "text-stat"}`}>{number}</span>
        {unit && <span className={`${size === "numeral" ? "text-title" : "text-label"} font-semibold text-muted`}>{unit}</span>}
      </div>
      <div className={`mt-2 text-label font-semibold text-ink ${urdu ? "urdu" : ""}`}>{label}</div>
      {note && <div className={`text-label text-muted ${urdu ? "urdu" : ""}`}>{note}</div>}
    </div>
  );
}

export function Toggle({ checked, onChange, label, shot }: { checked: boolean; onChange: (v: boolean) => void; label: string; shot?: string }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      data-shot={shot}
      onClick={() => onChange(!checked)}
      className={`relative h-7 w-12 shrink-0 rounded-pill transition-colors ${checked ? "bg-water" : "bg-fill ring-1 ring-hairline ring-inset"}`}
    >
      <motion.span
        className="absolute top-0.5 size-6 rounded-pill bg-surface shadow-float"
        initial={false}
        animate={{ insetInlineStart: checked ? 22 : 2 }}
        transition={T.pop}
      />
    </button>
  );
}
