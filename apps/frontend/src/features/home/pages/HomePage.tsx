// Pantalla de Inicio. Puerto de Home.jsx del prototipo, con tres cambios:
//   - Sin la tarjeta de Sugerencias (modulo fuera de alcance, tarea 6.1).
//   - El estado de SERMO sale de useReactorState, con los mismos cuatro
//     estados que el indicador del encabezado (incluidos "sin conexion" y
//     "conectando"), no con el si/no del prototipo.
//   - Los recuadros muestran datos reales: el catalogo de variables y el
//     total de operaciones del listado de historicos.
// La foto espera permiso para publicarse (ver content/photos).
import type { ComponentType } from "react";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { describeSermo, type SermoTone } from "@/app/sermoIndicatorModel";
import { IActivity, IAtom, IChevronR, IHelp, IHistory, type IconProps } from "@/components/icons";
import { Photo } from "@/components/ui/Photo";
import { RA0_PHOTOS } from "@/content/photos";
import { useReactorState } from "@/features/realtime/hooks/useReactorState";
import { useVariableCatalog } from "@/hooks/useVariableCatalog";
import { formatNumber } from "@/i18n/format";
import { useOperationsTotal } from "../hooks/useOperationsTotal";

interface HomeCard {
  id: "realtime" | "historicals" | "help" | "about";
  to: string;
  icon: ComponentType<IconProps>;
  /** Fondo del icono, con los tokens de styles/tokens.css. */
  color: string;
}

const CARDS: readonly HomeCard[] = [
  { id: "realtime", to: "/realtime", icon: IActivity, color: "bg-[var(--accent)]" },
  { id: "historicals", to: "/historicals", icon: IHistory, color: "bg-[var(--green-700)]" },
  { id: "help", to: "/help", icon: IHelp, color: "bg-[var(--muted)]" },
  { id: "about", to: "/about", icon: IAtom, color: "bg-[var(--ink-2)]" },
];

/** Frecuencia de adquisicion del backend (acquisition_interval_seconds = 1 s). */
const SAMPLING_RATE = "1 Hz";

// Punto del chip de SERMO sobre tarjeta blanca. El prototipo usaba verde y
// rojo; se suman ambar (sin conexion) y gris (conectando), como en el header.
const SERMO_DOT: Record<SermoTone, string> = {
  on: "bg-good",
  off: "bg-[var(--bad)]",
  lost: "bg-warn",
  pending: "bg-[var(--line-2)]",
};

export function HomePage() {
  const { t } = useTranslation("home");

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-12 gap-5 items-stretch">
        <div className="col-span-12 md:col-span-7 card card-pad flex flex-col justify-center">
          <div className="font-mono text-[11px] tracking-widest uppercase text-muted mb-2">
            {t("hero.kicker")}
          </div>
          <h1 className="text-[26px] font-semibold leading-tight text-[var(--ink)]">
            {t("hero.title")}
          </h1>
          <h2 className="text-[18px] font-medium leading-tight text-muted mt-0.5">
            {t("hero.subtitle")}
          </h2>
          <p className="mt-2.5 text-[13px] text-[var(--label)] leading-relaxed max-w-xl">
            {t("hero.lead")}
          </p>
          <div className="mt-4">
            <SermoChip />
          </div>
        </div>
        <Photo
          src={RA0_PHOTOS.controlRoom}
          alt={t("common:photos.controlRoom.alt")}
          caption={t("common:photos.controlRoom.caption")}
          className="col-span-12 md:col-span-5 min-h-[180px]"
        />
      </div>

      <nav
        aria-label={t("cards.label")}
        className="grid grid-cols-2 md:grid-cols-4 gap-4"
      >
        {CARDS.map((card) => (
          <Link
            key={card.id}
            to={card.to}
            data-card={card.id}
            className="card card-pad text-left flex flex-col gap-3 hover:shadow-md hover:border-line-2 transition-all group min-h-[160px]"
          >
            <div
              className={
                "w-10 h-10 rounded-lg flex items-center justify-center text-white " + card.color
              }
            >
              <card.icon size={20} />
            </div>
            <div>
              <div className="font-semibold text-[14px] mb-1 group-hover:text-green-header">
                {t(`cards.${card.id}.title`)}
              </div>
              <div className="text-[12px] text-muted leading-snug">
                {t(`cards.${card.id}.description`)}
              </div>
            </div>
            <div className="mt-auto flex items-center gap-1 text-[11px] text-muted group-hover:text-[var(--ink)]">
              <span>{t("cards.open")}</span>
              <IChevronR size={12} />
            </div>
          </Link>
        ))}
      </nav>

      <HomeStats />
    </div>
  );
}

/** Estado del reactor, con los mismos textos que el indicador del header. */
function SermoChip() {
  const { t } = useTranslation("common");
  const model = describeSermo(useReactorState());

  return (
    <span className="chip" title={t(model.hintKey)} data-sermo={model.tone}>
      <span className={"w-2 h-2 rounded-full " + SERMO_DOT[model.tone]} aria-hidden="true" />
      <span className="font-mono text-[11px] uppercase tracking-wider">
        {t("sermo.reactor")} · {t(model.statusKey)}
      </span>
    </span>
  );
}

function HomeStats() {
  const { t, i18n } = useTranslation("home");
  const catalog = useVariableCatalog();
  const operations = useOperationsTotal();

  const count = (query: { status: string; data?: number }): InfoTileValue =>
    query.status === "success" && query.data !== undefined
      ? { status: "ready", value: formatNumber(query.data, i18n.language) }
      : { status: query.status === "error" ? "error" : "loading" };

  return (
    <section aria-label={t("stats.label")} className="grid grid-cols-1 md:grid-cols-3 gap-4">
      <InfoTile
        id="variables"
        title={t("stats.variables.title")}
        hint={t("stats.variables.hint")}
        value={count({ status: catalog.status, data: catalog.data?.length })}
      />
      <InfoTile
        id="operations"
        title={t("stats.operations.title")}
        hint={t("stats.operations.hint")}
        value={count(operations)}
      />
      <InfoTile
        id="sampling"
        title={t("stats.sampling.title")}
        hint={t("stats.sampling.hint")}
        value={{ status: "ready", value: SAMPLING_RATE }}
        mono
      />
    </section>
  );
}

export type InfoTileValue =
  | { status: "ready"; value: string }
  | { status: "loading" }
  | { status: "error" };

export interface InfoTileProps {
  id: string;
  title: string;
  hint: string;
  value: InfoTileValue;
  mono?: boolean;
}

/** Recuadro de dato. Cargando o con error muestra una raya en lugar del
 *  numero; con error, el aviso reemplaza a la aclaracion. */
export function InfoTile({ id, title, hint, value, mono = false }: InfoTileProps) {
  const { t } = useTranslation("home");

  return (
    <div className="card card-pad" data-stat={id} data-state={value.status}>
      <div className="text-[11px] uppercase tracking-wider text-muted font-mono">{title}</div>
      <div
        className={"mt-2 text-[28px] leading-none font-semibold " + (mono ? "font-mono" : "")}
        aria-busy={value.status === "loading" || undefined}
      >
        {value.status === "ready" ? (
          value.value
        ) : (
          <>
            <span aria-hidden="true">—</span>
            {value.status === "loading" && <span className="sr-only">{t("stats.loading")}</span>}
          </>
        )}
      </div>
      <div className={"mt-2 text-[12px] " + (value.status === "error" ? "text-bad" : "text-muted")}>
        {value.status === "error" ? t("stats.error") : hint}
      </div>
    </div>
  );
}
