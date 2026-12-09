// Selector de la ventana visible del grafico en vivo (tarea 8.1): los ultimos
// 10 s, 30 s, 1 min, 2 min o 5 min. Va en la misma tarjeta que el modo
// (ChartModeGroup), con su mismo estilo. La ventana elegida la guarda
// RealtimePage.
//
// En pantallas chicas ocupa todo el ancho, con los botones parejos.
import { useTranslation } from "react-i18next";
import { LIVE_WINDOWS_MS, liveWindowText, type LiveWindowMs } from "../services/liveViewport";

export interface LiveWindowSelectorProps {
  windowMs: LiveWindowMs;
  onChange: (windowMs: LiveWindowMs) => void;
}

export function LiveWindowSelector({ windowMs, onChange }: LiveWindowSelectorProps) {
  const { t } = useTranslation("realtime");
  return (
    <div className="flex items-center gap-3 w-full sm:w-auto">
      <span aria-hidden="true" className="text-[12px] text-muted">
        {t("window.label")}
      </span>
      <div
        role="group"
        aria-label={t("window.aria")}
        className="flex flex-1 sm:flex-none items-center gap-1 bg-app rounded-full p-1"
      >
        {LIVE_WINDOWS_MS.map((option) => (
          <button
            key={option}
            type="button"
            onClick={() => onChange(option)}
            aria-pressed={option === windowMs}
            data-window={option}
            className={
              "flex-1 sm:flex-none px-2 sm:px-3 py-1 text-[12px] rounded-full font-medium tabular-nums whitespace-nowrap " +
              (option === windowMs ? "bg-surface shadow-sm" : "text-muted")
            }
          >
            {liveWindowText(t, option)}
          </button>
        ))}
      </div>
    </div>
  );
}
