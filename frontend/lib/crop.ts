// The farm's crop in words. Result keys keep their wheat names (docs/crops/DECISIONS.md C04): on a cotton farm,
// wheat_loss_maunds_per_acre is seed cotton lost. Strings take {crop} (the plant) and {harvest} (what is weighed in
// maunds), and {Harvest} at the start of a sentence.
import type { Lang, SnapshotV2 } from "./types";

export type CropId = "wheat" | "cotton" | "maize" | "rice";

const WORDS: Record<CropId, { crop: Record<Lang, string>; harvest: Record<Lang, string> }> = {
  wheat: { crop: { en: "wheat", ur: "گندم" }, harvest: { en: "wheat", ur: "گندم" } },
  cotton: { crop: { en: "cotton", ur: "کپاس" }, harvest: { en: "seed cotton", ur: "پھٹی" } },
  maize: { crop: { en: "maize", ur: "مکئی" }, harvest: { en: "maize", ur: "مکئی" } },
  rice: { crop: { en: "rice", ur: "دھان" }, harvest: { en: "paddy", ur: "دھان" } },
};

export function cropId(snap: SnapshotV2): CropId {
  const c = (snap.farm.crop ?? "wheat").toLowerCase();
  return c in WORDS ? (c as CropId) : "wheat";
}

/** {crop}, {Crop}, {harvest} and {Harvest} for t(). */
export function cropWords(snap: SnapshotV2, lang: Lang): Record<string, string> {
  const w = WORDS[cropId(snap)];
  const cap = (s: string) => (lang === "en" ? s[0].toUpperCase() + s.slice(1) : s);
  return { crop: w.crop[lang], Crop: cap(w.crop[lang]), harvest: w.harvest[lang], Harvest: cap(w.harvest[lang]) };
}
