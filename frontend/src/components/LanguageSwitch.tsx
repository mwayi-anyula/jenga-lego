import { Languages } from "lucide-react";
import { useI18n } from "../i18n";

export default function LanguageSwitch({ onChange }: { onChange?: (lang: "en" | "de") => void }) {
  const { lang, setLang } = useI18n();
  return (
    <div className="inline-flex items-center gap-1 rounded-xl bg-neutral-100 p-1 dark:bg-neutral-800">
      <Languages className="ml-2 h-4 w-4 text-neutral-500" aria-hidden />
      {(["de", "en"] as const).map((l) => (
        <button
          key={l}
          onClick={() => {
            setLang(l);
            onChange?.(l);
          }}
          aria-pressed={lang === l}
          className={`min-h-9 rounded-lg px-3 text-xs font-semibold uppercase ${lang === l ? "bg-white shadow-sm dark:bg-neutral-950" : "text-neutral-500"}`}
        >
          {l}
        </button>
      ))}
    </div>
  );
}
