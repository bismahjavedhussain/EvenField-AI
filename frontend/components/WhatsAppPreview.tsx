"use client";

import { assetUrl } from "@/lib/data";
import type { Lang, Snapshot } from "@/lib/types";

export default function WhatsAppPreview({ snap, lang }: { snap: Snapshot; lang: Lang }) {
  const text = snap.advisory[lang] ?? "";
  const card = snap.cards?.[lang];
  const ur = lang === "ur";
  const buttons = ur ? ["پانی دے دیا", "یاد دہانی", "مدد"] : ["Irrigated", "Remind me", "Help"];
  return (
    <section className="rounded-2xl border border-white/10 bg-card/95 p-4">
      <header className="mb-3">
        <h2 className="text-[13px] font-semibold text-ink">{ur ? "کسان کو واٹس ایپ پیغام" : "Farmer's WhatsApp advisory"}</h2>
        <p className="mt-0.5 text-[11px] text-ink2">
          {ur ? "اردو مشورہ، کھیت کا نقشہ اور جواب کے بٹن" : "live preview · Cloud API text + map card + reply buttons (SSML audio script available)"}
        </p>
      </header>
      <div className="mx-auto w-full max-w-[330px] rounded-[34px] border-[6px] border-[#2a2a2a] bg-[#0b141a] p-2 shadow-2xl">
        <div className="flex items-center gap-2 rounded-t-[26px] bg-[#1f2c34] px-3 py-2.5">
          <div className="grid h-8 w-8 place-items-center rounded-full bg-accent text-[12px] font-bold text-page">EF</div>
          <div>
            <p className="text-[12.5px] font-semibold text-ink">EvenField AI</p>
            <p className="text-[10px] text-[#8696a0]">{ur ? "آبپاشی مشورہ" : "irrigation advice"}</p>
          </div>
        </div>
        <div className="max-h-[520px] space-y-2 overflow-y-auto px-2 py-3" style={{ background: "#0b141a" }}>
          <div className={`ml-auto max-w-[92%] whitespace-pre-line rounded-xl rounded-tr-sm bg-[#005c4b] px-3 py-2 text-[12.5px] text-[#e9edef] ${ur ? "urdu text-right text-[13px]" : ""}`}>
            {text}
          </div>
          {card && (
            <div className="ml-auto max-w-[92%] overflow-hidden rounded-xl rounded-tr-sm bg-[#005c4b] p-1">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={assetUrl(card)} alt="EvenField field map card" className="w-full rounded-lg" />
            </div>
          )}
          <div className="ml-auto max-w-[92%] rounded-xl bg-[#005c4b] px-3 py-2 text-[12.5px] text-[#e9edef]">
            <p className={ur ? "urdu text-right" : ""}>{ur ? "کیا آپ نے پانی دے دیا؟" : "Did you irrigate?"}</p>
          </div>
          <div className="ml-auto grid max-w-[92%] grid-cols-3 gap-1">
            {buttons.map((b) => (
              <span key={b} className={`rounded-lg bg-[#1f2c34] py-1.5 text-center text-[11.5px] text-[#53bdeb] ${ur ? "urdu leading-snug" : ""}`}>
                {b}
              </span>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
