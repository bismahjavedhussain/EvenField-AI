"use client";

import dynamic from "next/dynamic";
import { useEffect, useMemo, useState } from "react";
import TimeScrubber from "./TimeScrubber";
import PrescriptionCard from "./hud/PrescriptionCard";
import WaterBalanceCard from "./hud/WaterBalanceCard";
import SarCard from "./hud/SarCard";
import ConfidenceCard from "./hud/ConfidenceCard";
import RoiCard from "./hud/RoiCard";
import WhatsAppPreview from "./WhatsAppPreview";
import { rgb, stressColor, STRESS_CLASSES } from "@/lib/colors";
import { isLive, loadSnapshot } from "@/lib/data";
import { dayLabel } from "@/lib/format";
import type { Energy, Lang, Scenario, Snapshot } from "@/lib/types";

const FieldMap = dynamic(() => import("./FieldMap"), {
  ssr: false,
  loading: () => <div className="absolute inset-0 grid place-items-center text-ink2">loading map…</div>,
});

function Legend({ lang }: { lang: Lang }) {
  const stops = [0.25, 0.65, 0.9, 1.12, 1.4];
  return (
    <div className="pointer-events-auto rounded-xl border border-white/10 bg-page/75 p-3 backdrop-blur-md">
      <p className={`mb-2 text-[11px] text-ink2 ${lang === "ur" ? "urdu text-right" : ""}`}>
        {lang === "ur" ? "جڑوں میں پانی کی کمی ÷ RAW (ستون کی اونچائی)" : "depletion / RAW (column height)"}
      </p>
      <ul className="space-y-1">
        {STRESS_CLASSES.map((c, i) => (
          <li key={c.en} className="flex items-center gap-2 text-[11px]">
            <span className="h-3 w-3 rounded-sm" style={{ background: rgb(stressColor(stops[i])) }} />
            <span className={lang === "ur" ? "urdu leading-tight" : ""}>{lang === "ur" ? c.ur : c.en}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export default function CommandCenter() {
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [lead, setLead] = useState(3);
  const [scenario, setScenario] = useState<Scenario>("no_irrigation");
  const [energy, setEnergy] = useState<Energy>("diesel");
  const [lang, setLang] = useState<Lang>("en");
  const [playing, setPlaying] = useState(false);

  // shareable / reproducible views: ?lang=ur&lead=5&scenario=prescription&energy=solar
  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    const l = q.get("lang");
    if (l === "ur" || l === "en") setLang(l);
    const ld = Number(q.get("lead"));
    if (Number.isInteger(ld) && ld >= 0 && ld <= 7) setLead(ld);
    const sc = q.get("scenario");
    if (sc === "prescription" || sc === "no_irrigation") setScenario(sc);
    const en = q.get("energy");
    if (en === "diesel" || en === "grid" || en === "solar") setEnergy(en);
  }, []);

  useEffect(() => {
    const ctrl = new AbortController();
    loadSnapshot(ctrl.signal)
      .then(setSnap)
      .catch((e: unknown) => {
        if (!ctrl.signal.aborted) setError(e instanceof Error ? e.message : String(e));
      });
    return () => ctrl.abort();
  }, []);

  useEffect(() => {
    if (!playing || !snap) return;
    const n = snap.field.lead_dates.length;
    const id = window.setInterval(() => setLead((l) => (l >= n ? 0 : l + 1)), 1300);
    return () => window.clearInterval(id);
  }, [playing, snap]);

  const hasPrescription = useMemo(() => Boolean(snap?.patches.some((p) => p.scen.prescription)), [snap]);
  const risk = useMemo(() => {
    if (!snap) return [];
    const n = snap.field.lead_dates.length;
    const out = [NaN];
    for (let i = 0; i < n; i++) {
      const vals = snap.patches.map((p) => (p.scen[scenario] ?? p.scen.no_irrigation)?.p[i]).filter((v): v is number => Number.isFinite(v));
      out.push(vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : NaN);
    }
    return out;
  }, [snap, scenario]);

  if (error) {
    return (
      <main className="grid min-h-screen place-items-center p-8 text-center">
        <div>
          <p className="text-lg font-semibold">Could not load the field snapshot</p>
          <p className="mt-2 max-w-xl text-sm text-ink2">{error}</p>
          <p className="mt-4 text-xs text-ink2">
            Run <code>python scripts/verify_phase4.py</code> to export the demo snapshot, or set NEXT_PUBLIC_EVENFIELD_API and
            NEXT_PUBLIC_EVENFIELD_FIELD for the live API.
          </p>
        </div>
      </main>
    );
  }
  if (!snap) return <main className="grid min-h-screen place-items-center text-ink2">loading field intelligence…</main>;

  const f = snap.field;
  const when = lead === 0 ? f.t0 : f.lead_dates[lead - 1];
  return (
    <main className="flex min-h-screen flex-col">
      <header className="flex flex-wrap items-center gap-x-5 gap-y-2 border-b border-white/10 px-5 py-3">
        <div className="flex items-baseline gap-3">
          <span className="text-[19px] font-bold tracking-tight">EvenField AI</span>
          <span className="text-[12px] text-ink2">spatial intelligence command centre</span>
        </div>
        <div className="text-[12.5px]">
          <span className="font-semibold">{f.name}</span>
          <span className="text-ink2"> · {f.district} · {f.crop} · {f.area_acres} ac · issued {dayLabel(f.t0)} ({f.t0})</span>
        </div>
        <div className="ml-auto flex items-center gap-2 text-[11px]">
          <span className="rounded-full border border-white/10 px-2.5 py-1 text-ink2">Sentinel-2 · Sentinel-1 · ECMWF</span>
          <span className={`rounded-full px-2.5 py-1 ${isLive ? "bg-accent text-page" : "border border-white/10 text-ink2"}`}>
            {isLive ? "live API" : "pilot snapshot"}
          </span>
          <div className="flex rounded-full border border-white/10 bg-surface p-0.5">
            {(["en", "ur"] as Lang[]).map((l) => (
              <button
                key={l}
                type="button"
                onClick={() => setLang(l)}
                className={`rounded-full px-2.5 py-0.5 ${lang === l ? "bg-ink text-page" : "text-ink2 hover:text-ink"} ${l === "ur" ? "urdu leading-normal" : ""}`}
              >
                {l === "en" ? "EN" : "اردو"}
              </button>
            ))}
          </div>
        </div>
      </header>

      <div className="grid flex-1 grid-cols-1 items-start gap-4 p-4 xl:grid-cols-[minmax(0,1fr)_400px]">
        <section className="relative h-[78vh] min-h-[560px] overflow-hidden rounded-2xl border border-white/10 bg-surface xl:sticky xl:top-4 xl:h-[calc(100vh-6.5rem)]">
          <FieldMap snap={snap} lead={lead} scenario={scenario} lang={lang} />
          <div className="pointer-events-none absolute left-4 top-4 flex flex-col gap-3">
            <div className="pointer-events-auto rounded-xl border border-white/10 bg-page/75 px-3 py-2 backdrop-blur-md">
              <p className="text-[11px] text-ink2">{lead === 0 ? (lang === "ur" ? "آج کی حالت" : "current state") : lang === "ur" ? "پیشگوئی" : "forecast"}</p>
              <p className={`text-[15px] font-semibold ${lang === "ur" ? "urdu" : ""}`}>{dayLabel(when, lang)} · {when}</p>
              <p className={`text-[11px] text-ink2 ${lang === "ur" ? "urdu" : ""}`}>
                {scenario === "no_irrigation" ? (lang === "ur" ? "اگر پانی نہ دیا" : "if un-irrigated") : lang === "ur" ? "مشورے پر عمل کے بعد" : "following EvenField"}
              </p>
            </div>
            <Legend lang={lang} />
          </div>
          <div className="pointer-events-none absolute inset-x-4 bottom-4">
            <TimeScrubber
              lead={lead}
              setLead={setLead}
              scenario={scenario}
              setScenario={setScenario}
              playing={playing}
              setPlaying={setPlaying}
              t0={f.t0}
              dates={f.lead_dates}
              risk={risk}
              hasPrescription={hasPrescription}
              lang={lang}
            />
          </div>
        </section>

        <aside className="flex flex-col gap-4">
          <PrescriptionCard plans={snap.plans} energy={energy} setEnergy={setEnergy} lang={lang} />
          <WaterBalanceCard snap={snap} lead={lead} scenario={scenario} lang={lang} />
          <SarCard snap={snap} lead={lead} lang={lang} />
          <ConfidenceCard snap={snap} lead={lead} scenario={scenario} lang={lang} />
          <RoiCard plans={snap.plans} energy={energy} lang={lang} />
          <WhatsAppPreview snap={snap} lang={lang} />
        </aside>
      </div>
      <footer className="border-t border-white/10 px-5 py-2.5 text-[10.5px] text-ink2">
        {snap.attribution} · {snap.imagery?.attribution ?? ""} · basemap: {snap.basemap.attribution} · FAO-56 (Allen et al. 1998)
      </footer>
    </main>
  );
}
