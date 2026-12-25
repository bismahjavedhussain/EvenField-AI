"use client";

// An Apple-style segmented control: one track, a raised selection that slides to the chosen segment. As a tab bar
// (role "tablist") the arrow keys move and select; as an option picker (role "radiogroup") it behaves the same way.
import { motion } from "motion/react";
import { useId, useRef, type KeyboardEvent } from "react";
import { T } from "@/lib/motion";

export interface SegOption<V extends string> {
  value: V;
  label: string;
  urdu?: boolean;
  shot?: string; // a data-shot hook for the screenshot script
  dot?: string; // a colour (CSS) shown as a small dot before the label, e.g. each energy source's
}

export default function Segmented<V extends string>({
  options,
  value,
  onChange,
  label,
  role = "radiogroup",
  size = "md",
  controls,
  accent = false,
  fill = false,
  compact = false,
}: {
  options: SegOption<V>[];
  value: V;
  onChange: (v: V) => void;
  label: string;
  role?: "radiogroup" | "tablist";
  size?: "md" | "sm";
  controls?: (v: V) => string; // the id of the panel a tab controls
  accent?: boolean; // the chosen segment in soft water with water text (the tab bar), instead of raised white
  fill?: boolean; // under 1024 px: the segments share the full width, and scroll sideways only when they do not fit
  compact?: boolean; // on a phone: narrower segments, where the top bar's first row is short of room
}) {
  const pill = useId();
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const i = Math.max(0, options.findIndex((o) => o.value === value));
  const key = (e: KeyboardEvent) => {
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
    if (!step) return;
    e.preventDefault();
    const rtl = getComputedStyle(e.currentTarget).direction === "rtl" && (e.key === "ArrowLeft" || e.key === "ArrowRight");
    const next = (i + (rtl ? -step : step) + options.length) % options.length;
    onChange(options[next].value);
    refs.current[next]?.focus();
  };
  const h = `${size === "sm" ? "h-7 px-3" : "h-8 px-4"} ${fill ? "max-lg:flex-1 max-lg:px-2" : ""} ${compact ? "max-md:px-2" : ""}`;
  return (
    <div role={role} aria-label={label} onKeyDown={key} className={`relative inline-flex rounded-control bg-fill p-0.5 ${fill ? "max-lg:flex max-lg:w-max max-lg:min-w-full" : ""}`}>
      {options.map((o, k) => {
        const on = o.value === value;
        return (
          <button
            key={o.value}
            ref={(el) => {
              refs.current[k] = el;
            }}
            type="button"
            role={role === "tablist" ? "tab" : "radio"}
            aria-selected={role === "tablist" ? on : undefined}
            aria-checked={role === "radiogroup" ? on : undefined}
            aria-controls={role === "tablist" && controls ? controls(o.value) : undefined}
            tabIndex={on ? 0 : -1}
            data-shot={o.shot}
            onClick={() => onChange(o.value)}
            className={`relative ${h} whitespace-nowrap rounded-chip text-label transition-colors ${on ? `font-semibold ${accent ? "text-water-text" : "text-ink"}` : "text-muted hover:text-ink"} ${o.urdu ? "urdu leading-none" : ""}`}
          >
            {on && <motion.span layoutId={pill} transition={T.tab} className={`absolute inset-0 rounded-chip ${accent ? "bg-water-soft" : "bg-surface shadow-float"}`} />}
            <span className="relative flex items-center gap-2">
              {o.dot && <span className="size-2 shrink-0 rounded-pill" style={{ background: o.dot }} aria-hidden />}
              {o.label}
            </span>
          </button>
        );
      })}
    </div>
  );
}
