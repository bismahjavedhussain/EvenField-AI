"use client";

// The side sheets: the farmer's WhatsApp message, the full results table for every plan, a chart's data table,
// adding a farm (live mode), what the data are, and the farm's printable report.
import { MessageCircle } from "lucide-react";
import { About, Report } from "./AboutReport";
import AddFarm from "./AddFarm";
import FarmPanel from "./FarmPanel";
import { Sheet } from "./ui/Overlay";
import { useOptionalData } from "@/lib/data-context";
import { assetUrl } from "@/lib/data";
import { cropWords } from "@/lib/crop";
import { fmt } from "@/lib/format";
import { POLICY_NAME, localName, t } from "@/lib/i18n";
import { useUi } from "@/lib/store";

const PLANS = ["B5", "B2", "F", "B3", "B4", "B1", "oracle", "B0"] as const;

export default function Sheets() {
  const { sheet, setSheet, lang } = useUi();
  const close = () => setSheet(null);
  return (
    <>
      <Sheet open={sheet === "message"} onClose={close} title={t("message_title", lang)} width={440}>
        <Message />
      </Sheet>
      <Sheet open={sheet === "results"} onClose={close} title={t("results_title", lang)} width={980}>
        <Results />
      </Sheet>
      <Sheet open={sheet === "farms"} onClose={close} title={t("farms_title", lang)} width={520}>
        {sheet === "farms" && <FarmPanel />}
      </Sheet>
      <Sheet open={sheet === "add-farm"} onClose={close} title={t("add_farm", lang)} width={480}>
        {sheet === "add-farm" && <AddFarm />}
      </Sheet>
      <Sheet open={sheet === "about"} onClose={close} title={t("about_button", lang)} width={560}>
        {sheet === "about" && <About />}
      </Sheet>
      <Sheet open={sheet === "report"} onClose={close} title={t("report_button", lang)} width={720}>
        {sheet === "report" && <Report />}
      </Sheet>
      <Sheet open={typeof sheet === "object" && sheet != null} onClose={close} title={typeof sheet === "object" && sheet ? sheet.title : ""} width={640}>
        {typeof sheet === "object" && sheet && (
          <table className="w-full text-label">
            <thead className="sticky top-0 bg-surface text-muted">
              <tr>
                {sheet.columns.map((c, j) => (
                  <th key={c} className={`py-2 font-semibold ${j ? "text-end" : "text-start"}`}>
                    {c}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {sheet.rows.map((r, i) => (
                <tr key={i} className="border-t border-hairline">
                  {r.map((v, j) => (
                    <td key={j} className={`py-2 ${j ? "text-end tabular-nums" : "text-start"}`}>
                      <span dir={typeof v === "number" ? "ltr" : undefined}>{typeof v === "number" ? (Number.isInteger(v) ? fmt.int(v) : fmt.num(v, Math.abs(v) < 1 ? 3 : 1)) : v}</span>
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Sheet>
    </>
  );
}

function Message() {
  const data = useOptionalData();
  const { lang, setSheet, setTab, setFocusUnit } = useUi();
  if (!data) return null;
  const { snap } = data;
  const ur = lang === "ur";
  const lines = snap.advisory[lang].split("\n");
  const plan = snap.plans[snap.farm.energy ?? "diesel"] ?? snap.plans.diesel;
  const first = [...plan.actions].sort((a, b) => Date.parse(a.start) - Date.parse(b.start))[0];
  return (
    <div className="flex flex-col gap-4" dir={ur ? "rtl" : "ltr"}>
      <div className="rounded-panel bg-fill p-3">
        {/* the cards are 1080 x 1350 (WhatsApp portrait); the size reserves the space */}
        {snap.cards[lang] && <img src={assetUrl(snap.cards[lang])} alt={t("message_title", lang)} width={1080} height={1350} className="h-auto w-full rounded-group" />}
        <div className={`mt-3 flex flex-col gap-1 px-1 text-body text-ink ${ur ? "urdu" : ""}`}>
          {lines.map((ln, i) => (
            <p key={i} className={i === 0 ? "font-semibold" : ""}>
              {ln}
            </p>
          ))}
        </div>
      </div>
      {/* the message, ready to send from WhatsApp (wa.me opens the app on a phone, WhatsApp Web elsewhere) */}
      <a
        href={`https://wa.me/?text=${encodeURIComponent(snap.advisory[lang])}`}
        target="_blank"
        rel="noopener noreferrer"
        className="flex h-9 items-center justify-center gap-2 rounded-pill bg-water-soft px-4 text-label font-semibold text-water-text transition-opacity hover:opacity-90"
      >
        <MessageCircle size={14} strokeWidth={2.25} aria-hidden />
        <span className={ur ? "urdu leading-none" : ""}>{t("share_whatsapp", lang)}</span>
      </a>
      <div className="grid grid-cols-3 gap-2">
        {t("replies", lang)
          .split("|")
          .map((r) => (
            <span key={r} className={`rounded-control bg-fill py-2 text-center text-label font-semibold text-ink ${ur ? "urdu" : ""}`}>
              {r}
            </span>
          ))}
      </div>
      {first && (
        <button
          type="button"
          onClick={() => {
            setSheet(null);
            setTab("week");
            setFocusUnit(first.unit_id);
          }}
          className="h-9 self-start rounded-pill bg-ink px-4 text-label font-semibold text-page transition-opacity hover:opacity-90"
        >
          <span className={ur ? "urdu leading-none" : ""}>{t("focus_hint", lang, { unit: first.unit_id })}</span>
        </button>
      )}
    </div>
  );
}

function Results() {
  const data = useOptionalData();
  const { lang } = useUi();
  if (!data) return null;
  const { snap } = data;
  const tot = snap.season.totals;
  const ys = snap.derived.yield_secured;
  const cols: [string, (p: string) => string][] = [
    [t("col_water", lang), (p) => fmt.int(tot[p].water_m3.value)],
    [t("col_diesel", lang), (p) => fmt.int(tot[p].fuel_l.value)],
    [t("col_cost", lang), (p) => fmt.int(tot[p].energy_cost_pkr.value)],
    [t("col_co2", lang), (p) => fmt.int(tot[p].co2_kg.value)],
    [t("col_risk", lang, cropWords(snap, lang)), (p) => fmt.num(tot[p].wheat_loss_maunds_per_acre.value, 3)],
    [t("yield_secured", lang), (p) => fmt.pct(ys[p].value, 2)],
    [t("col_stress", lang), (p) => fmt.two(tot[p].stress_days.value)],
    [t("col_unstressed", lang), (p) => fmt.pct(tot[p].days_all_units_served.value, 1)],
  ];
  return (
    <div className="flex flex-col gap-4">
      <p className={`text-label text-muted ${lang === "ur" ? "urdu" : ""}`}>{t("results_note", lang, { season: localName(snap.farm.season, lang) })}</p>
      <table className="w-full text-label">
        <thead className="text-muted">
          <tr>
            <th className="py-2 text-start font-semibold" />
            {cols.map(([c]) => (
              <th key={c} className="py-2 ps-3 text-end align-bottom font-semibold">
                {c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {PLANS.filter((p) => tot[p]).map((p) => (
            <tr key={p} className={`border-t border-hairline ${p === "B5" ? "font-semibold text-ink" : "text-ink"}`}>
              <td className="py-2 text-start">
                <span className="flex items-center gap-2">
                  {p === "B5" && <span className="size-2 rounded-pill bg-water" />}
                  {POLICY_NAME[p][lang]}
                </span>
              </td>
              {cols.map(([c, f]) => (
                <td key={c} className="py-2 ps-3 text-end tabular-nums">
                  <span dir="ltr">{f(p)}</span>
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
