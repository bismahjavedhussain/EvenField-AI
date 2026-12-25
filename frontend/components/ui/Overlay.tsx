"use client";

// Floating surfaces: a popover anchored to its trigger, a side sheet, and a term whose explanation opens from a
// dotted underline. They scale from their origin with a fade (--dur-pop), close on Escape or an outside click, return
// focus to their trigger, and follow the document's direction (the sheet comes from the inline end).
import { AnimatePresence, motion } from "motion/react";
import { X } from "lucide-react";
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode, type RefObject } from "react";
import { createPortal } from "react-dom";
import { T } from "@/lib/motion";

const rtl = () => typeof document !== "undefined" && document.documentElement.dir === "rtl";

export function Popover({
  open,
  onClose,
  anchor,
  label,
  children,
  width = 320,
  align = "start",
}: {
  open: boolean;
  onClose: () => void;
  anchor: RefObject<HTMLElement | null>;
  label: string;
  children: ReactNode;
  width?: number;
  align?: "start" | "end" | "center";
}) {
  const panel = useRef<HTMLDivElement | null>(null);
  const [pos, setPos] = useState<{ top: number; left: number; origin: string } | null>(null);
  useLayoutEffect(() => {
    if (!open) return;
    const place = () => {
      const r = anchor.current?.getBoundingClientRect();
      if (!r) return;
      const h = panel.current?.offsetHeight ?? 160;
      const below = r.bottom + 8 + h < window.innerHeight - 8;
      const top = below ? r.bottom + 8 : Math.max(8, r.top - 8 - h);
      const startEdge = rtl() ? r.right - width : r.left;
      const endEdge = rtl() ? r.left : r.right - width;
      let left = align === "center" ? r.left + r.width / 2 - width / 2 : align === "end" ? endEdge : startEdge;
      left = Math.max(8, Math.min(left, window.innerWidth - width - 8));
      const ox = Math.max(0, Math.min(width, r.left + r.width / 2 - left));
      setPos({ top, left, origin: `${ox}px ${below ? "0%" : "100%"}` });
    };
    place();
    const id = requestAnimationFrame(place); // again once the panel has its height
    window.addEventListener("resize", place);
    return () => {
      cancelAnimationFrame(id);
      window.removeEventListener("resize", place);
    };
  }, [open, anchor, width, align]);
  useEffect(() => {
    if (!open) return;
    const down = (e: PointerEvent) => {
      const t = e.target as Node;
      if (!panel.current?.contains(t) && !anchor.current?.contains(t)) onClose();
    };
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
        anchor.current?.focus();
      }
    };
    document.addEventListener("pointerdown", down);
    document.addEventListener("keydown", key);
    return () => {
      document.removeEventListener("pointerdown", down);
      document.removeEventListener("keydown", key);
    };
  }, [open, onClose, anchor]);
  if (typeof document === "undefined") return null;
  return createPortal(
    <AnimatePresence>
      {open && (
        <motion.div
          ref={panel}
          role="dialog"
          aria-label={label}
          initial={{ opacity: 0, scale: 0.96 }}
          animate={{ opacity: 1, scale: 1 }}
          exit={{ opacity: 0, scale: 0.98 }}
          transition={T.pop}
          style={{ position: "fixed", top: pos?.top ?? -9999, left: pos?.left ?? -9999, width, transformOrigin: pos?.origin }}
          className="z-50 rounded-group bg-surface p-4 shadow-float ring-1 ring-hairline"
        >
          {children}
        </motion.div>
      )}
    </AnimatePresence>,
    document.body,
  );
}

export function Sheet({ open, onClose, title, children, width = 560 }: { open: boolean; onClose: () => void; title: string; children: ReactNode; width?: number }) {
  const panel = useRef<HTMLDivElement | null>(null);
  const opener = useRef<HTMLElement | null>(null);
  useEffect(() => {
    if (!open) return;
    opener.current = document.activeElement as HTMLElement | null;
    const id = requestAnimationFrame(() => panel.current?.querySelector<HTMLElement>("button, [href], [tabindex]")?.focus());
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      if (e.key !== "Tab" || !panel.current) return;
      const f = [...panel.current.querySelectorAll<HTMLElement>("button, [href], [tabindex]:not([tabindex='-1'])")];
      if (!f.length) return;
      if (e.shiftKey && document.activeElement === f[0]) {
        e.preventDefault();
        f[f.length - 1].focus();
      } else if (!e.shiftKey && document.activeElement === f[f.length - 1]) {
        e.preventDefault();
        f[0].focus();
      }
    };
    document.addEventListener("keydown", key);
    return () => {
      cancelAnimationFrame(id);
      document.removeEventListener("keydown", key);
      opener.current?.focus?.();
    };
  }, [open, onClose]);
  if (typeof document === "undefined") return null;
  const end = rtl() ? "left-0" : "right-0";
  return createPortal(
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-50">
          <motion.div className="absolute inset-0 bg-[var(--scrim)]" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={T.pop} onClick={onClose} />
          <motion.div
            ref={panel}
            role="dialog"
            aria-modal="true"
            aria-label={title}
            initial={{ opacity: 0, scale: 0.97, x: rtl() ? -24 : 24 }}
            animate={{ opacity: 1, scale: 1, x: 0 }}
            exit={{ opacity: 0, scale: 0.98, x: rtl() ? -16 : 16 }}
            transition={T.pop}
            style={{ width, transformOrigin: rtl() ? "0% 50%" : "100% 50%" }}
            className={`absolute ${end} top-2 bottom-2 m-2 flex max-w-[calc(100vw-2rem)] flex-col overflow-hidden rounded-sheet bg-surface shadow-sheet`}
          >
            <header className="flex items-center justify-between gap-4 px-6 pt-6 pb-4">
              <h2 className="text-title">{title}</h2>
              <button type="button" onClick={onClose} aria-label="Close" className="grid size-8 place-items-center rounded-pill bg-fill text-muted transition-colors hover:text-ink">
                <X size={16} strokeWidth={2} />
              </button>
            </header>
            <div className="min-h-0 flex-1 overflow-auto px-6 pb-6">{children}</div>
          </motion.div>
        </div>
      )}
    </AnimatePresence>,
    document.body,
  );
}

/** A short fact about the farm or its figures (a replay, a simulated farm, rain-fed) as a pill that opens its
 * explanation: the page says what kind of result it is before it shows one (QA of 25 Dec 2026). */
export function PillTerm({ children, about, label, warn = false, urdu = false }: { children: ReactNode; about: ReactNode; label: string; warn?: boolean; urdu?: boolean }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLButtonElement | null>(null);
  return (
    <>
      <button
        ref={ref}
        type="button"
        aria-expanded={open}
        aria-label={label}
        onClick={() => setOpen((v) => !v)}
        className={`h-7 rounded-pill px-3 text-caption font-semibold transition-colors ${warn ? "bg-badge-warn-bg text-badge-warn-text" : "bg-fill text-ink hover:bg-hairline"} ${urdu ? "urdu leading-none" : ""}`}
      >
        {children}
      </button>
      <Popover open={open} onClose={() => setOpen(false)} anchor={ref} label={label}>
        <div className={`text-label text-ink ${urdu ? "urdu" : ""}`}>{about}</div>
      </Popover>
    </>
  );
}

/** A term with an explanation: a dotted underline that opens a popover, never an icon. */
export function Term({ children, about, label }: { children: ReactNode; about: ReactNode; label: string }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLButtonElement | null>(null);
  return (
    <>
      <button ref={ref} type="button" className="term text-start" aria-expanded={open} aria-label={label} onClick={() => setOpen((v) => !v)}>
        {children}
      </button>
      <Popover open={open} onClose={() => setOpen(false)} anchor={ref} label={label}>
        <div className="text-label text-ink">{about}</div>
      </Popover>
    </>
  );
}
