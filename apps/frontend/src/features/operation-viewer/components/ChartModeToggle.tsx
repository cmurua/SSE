// "Variable vs. tiempo" / "Variable vs. variable", como en el prototipo.
// Compartido entre Tiempo Real y el historico (tarea 5.3). Recibe el modo ya
// resuelto con displayedChartMode (services/chartMode.ts).
//
// ChartModeToggle es el selector en su propia tarjeta (Historicos).
// ChartModeGroup es solo el selector, para meterlo en una tarjeta con otros
// controles: Tiempo Real lo pone junto a la ventana visible (tarea 8.1).
import { useId } from "react";
import { useTranslation } from "react-i18next";
import type { ChartMode } from "@/components/charts/types";

export interface ChartModeGroupProps {
  mode: ChartMode;
  /** false = hay menos de 2 variables: el X·Y se deshabilita. */
  xyAvailable: boolean;
  onChange: (mode: ChartMode) => void;
  /** false = el aviso de que el X·Y pide 2 variables no se escribe al lado:
   *  queda como tooltip del boton y para lectores de pantalla. */
  inlineHint?: boolean;
  /** En pantallas chicas, ocupar todo el ancho con los dos botones parejos. */
  stretch?: boolean;
}

export type ChartModeToggleProps = Omit<ChartModeGroupProps, "stretch">;

export function ChartModeToggle(props: ChartModeToggleProps) {
  return (
    <div className="card flex flex-wrap items-center gap-3 px-4 py-3">
      <ChartModeGroup {...props} />
    </div>
  );
}

export function ChartModeGroup({
  mode,
  xyAvailable,
  onChange,
  inlineHint = true,
  stretch = false,
}: ChartModeGroupProps) {
  const { t } = useTranslation("common");
  const hintId = useId();
  const hint = t("viewer.mode.xyNeedsTwo");
  const fill = stretch ? " flex-1 sm:flex-none" : "";
  const option = (value: ChartMode, disabled = false) => (
    <button
      type="button"
      onClick={() => onChange(value)}
      disabled={disabled}
      aria-pressed={mode === value}
      aria-describedby={disabled ? hintId : undefined}
      data-mode={value}
      className={
        "px-3 py-1 text-[12px] rounded-full font-medium whitespace-nowrap " +
        (stretch ? "w-full " : "") +
        (mode === value ? "bg-surface shadow-sm" : "text-muted") +
        (disabled ? " opacity-40 cursor-not-allowed" : "")
      }
    >
      {t(`viewer.mode.${value}`)}
    </button>
  );

  return (
    <>
      <div
        role="group"
        aria-label={t("viewer.mode.label")}
        className={"flex items-center gap-1 bg-app rounded-full p-1" + (stretch ? " w-full sm:w-auto" : "")}
      >
        <span className={"flex" + fill}>{option("time")}</span>
        {/* El tooltip va en el span: algunos navegadores no lo muestran sobre
            un boton deshabilitado. */}
        <span className={"flex" + fill} title={xyAvailable ? undefined : hint}>
          {option("xy", !xyAvailable)}
        </span>
      </div>
      {!xyAvailable && (
        <span id={hintId} className={inlineHint ? "text-[11px] text-muted" : "sr-only"}>
          {hint}
        </span>
      )}
    </>
  );
}
