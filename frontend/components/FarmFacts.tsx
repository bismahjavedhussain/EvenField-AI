"use client";

// What kind of result the page shows, before it shows one (QA of 25 Dec 2026): every farm is a replay of a past season;
// a demonstration farm is simulated (placed on the crop, or on real field outlines, some of them on a field the crop
// survey visited); a barani farm has no well; a farm
// outside the ten districts of the data sites is where the model's accuracy is unmeasured. Each pill opens its reason.
import { PillTerm } from "./ui/Overlay";
import { cropId, cropWords } from "@/lib/crop";
import { monthLabel } from "@/lib/format";
import { localName, t } from "@/lib/i18n";
import type { Lang, SnapshotV2 } from "@/lib/types";

export function isFieldOutlineFarm(snap: SnapshotV2): boolean {
  return Boolean(snap.farm.note && snap.farm.note.includes("Fields of The World"));
}

export default function FarmFacts({ snap, lang, className = "" }: { snap: SnapshotV2; lang: Lang; className?: string }) {
  const ur = lang === "ur";
  const f = snap.farm;
  const demo = f.kind === "demo" || f.kind === "user";
  const pilot = f.kind === "pilot" || !f.kind;
  return (
    <div className={`flex flex-wrap items-center gap-2 ${className}`}>
      <PillTerm label={t("replay_pill", lang, { season: localName(f.season, lang) })} about={t("replay_about", lang)} urdu={ur}>
        {t("replay_pill", lang, { season: localName(f.season, lang) })}
      </PillTerm>
      {pilot && (
        <PillTerm label={t("pilot_pill", lang)} about={t("pilot_about", lang)} urdu={ur}>
          {t("pilot_pill", lang)}
        </PillTerm>
      )}
      {demo && (
        <PillTerm label={t("sim_pill", lang)} about={t(isFieldOutlineFarm(snap) ? "sim_about_fields" : "sim_about", lang)} urdu={ur}>
          {t("sim_pill", lang)}
        </PillTerm>
      )}
      {f.survey?.season && (
        <PillTerm
          label={t("survey_pill", lang)}
          about={t("survey_about", lang, { month: `${monthLabel(f.survey.month, lang)} ${f.survey.month.slice(0, 4)}`, crop: cropWords(snap, lang).crop })}
          urdu={ur}
        >
          {t("survey_pill", lang)}
        </PillTerm>
      )}
      {cropId(snap) === "rice" && (
        <PillTerm label={t("awd_pill", lang)} about={t("awd_about", lang)} urdu={ur}>
          {t("awd_pill", lang)}
        </PillTerm>
      )}
      {f.water === "rain-fed" && (
        <PillTerm label={t("rainfed_pill", lang)} about={t("rainfed_about", lang)} warn urdu={ur}>
          {t("rainfed_pill", lang)}
        </PillTerm>
      )}
      {f.outside && (
        <PillTerm label={t("outside_pill", lang)} about={t("outside_about", lang)} warn urdu={ur}>
          {t("outside_pill", lang)}
        </PillTerm>
      )}
    </div>
  );
}
