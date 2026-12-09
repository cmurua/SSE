// Puerto de Realtime.jsx. Depende de useReactorState (gating por SERMO,
// RF04) y useRealtimeSocket (stream de muestras). El grafico se renderiza
// SIEMPRE via components/charts/ChartRenderer, nunca importando una
// libreria de graficos directamente (ver ADR 0002).
//
// RF04: el modulo solo esta disponible en modo OPERACION. La pantalla sigue
// a useReactorState en vivo, sin recargar: si el reactor se detiene estando
// aca, pasa a "no disponible", y vuelve sola cuando arranca. El backend
// aplica la misma regla por su lado: realtime.samples rechaza con 4409 si el
// reactor no opera.
//
// Exportar PNG (tarea 5.8): la imagen del grafico en vivo tal como se ve, con
// la ventana medida desde el inicio de la operacion.
//
// Ventana visible (tarea 8.1): el grafico muestra los ultimos 10 s a 5 min,
// segun se elija. El buffer guarda siempre 5 min; la ventana es solo de
// presentacion, igual que el modo.
//
// Mirar el grafico en vivo cuenta como actividad del usuario (ADR 0007, D1):
// con cada muestra que llega, si la pestana esta visible, la pantalla avisa
// markActivity() y la sesion no se cierra por inactividad.
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { ChartRenderer } from "@/components/charts/ChartRenderer";
import type { ChartHandle, ChartMode, ChartVariable } from "@/components/charts/types";
import { IAlert } from "@/components/icons";
import { useVariableCatalog } from "@/hooks/useVariableCatalog";
import type { RealtimeError } from "@/types/realtime";
import { ChartModeGroup } from "@/features/operation-viewer/components/ChartModeToggle";
import { ControlBarsPanel } from "@/features/operation-viewer/components/ControlBarsPanel";
import { ExportButtons } from "@/features/operation-viewer/components/ExportButtons";
import { InstantValuePanel } from "@/features/operation-viewer/components/InstantValuePanel";
import { VariableSelector } from "@/features/operation-viewer/components/VariableSelector";
import { displayedChartMode } from "@/features/operation-viewer/services/chartMode";
import { latestSnapshot, panelVariableIds } from "@/features/operation-viewer/services/controlBars";
import { exportFileName } from "@/features/operation-viewer/services/exportFileName";
import { exportChartImage, hasPoints } from "@/features/operation-viewer/services/exportImage";
import {
  formatTime,
  latestValue,
  type InstantValue,
} from "@/features/operation-viewer/services/instantValues";
import { DEFAULT_SELECTION } from "@/features/operation-viewer/services/variableSelection";
import { markActivity } from "@/features/auth/services/activity";
import { LiveOperationStrip } from "../components/LiveOperationStrip";
import { LiveWindowSelector } from "../components/LiveWindowSelector";
import { useLatencyProbe } from "../hooks/useLatencyProbe";
import { useReactorState } from "../hooks/useReactorState";
import { useRealtimeSocket, type RealtimeSnapshot } from "../hooks/useRealtimeSocket";
import { dataFreshness } from "../services/dataFreshness";
import {
  DEFAULT_LIVE_WINDOW_MS,
  liveWindowText,
  type LiveWindowMs,
} from "../services/liveViewport";
import {
  countsAsLiveViewing,
  liveExportWindow,
  operationStartedAt,
  realtimeScreen,
  streamOperationId,
} from "../services/realtimePage";

export function RealtimePage() {
  const { t } = useTranslation("realtime");
  const { view, connection, state } = useReactorState();
  const screen = realtimeScreen(view);

  // La seleccion y el stream viven aca y no en RealtimeAvailable, para que
  // sobrevivan a que esa pantalla se desmonte por un corte de reactor.state.
  const [selection, setSelection] = useState<string[]>(() => [...DEFAULT_SELECTION]);
  // El modo es solo de presentacion: no se le pasa al hook, asi que
  // cambiarlo no toca la conexion ni el buffer.
  const [preferredMode, setPreferredMode] = useState<ChartMode>("time");
  // La ventana tambien: el buffer guarda 5 min sea cual sea.
  const [windowMs, setWindowMs] = useState<LiveWindowMs>(DEFAULT_LIVE_WINDOW_MS);
  const realtime = useRealtimeSocket({
    operationId: streamOperationId(state),
    variables: selection,
  });
  // Con el panel del nucleo llegan muestras aunque no haya nada elegido.
  const hasSelection = selection.length > 0 || realtime.always.length > 0;

  // D1: se mira con cada muestra que llega (`receivedAt`). Sin muestras no
  // corre, y no cuenta: es lo que se busca.
  const { connection: liveConnection, receivedAt } = realtime;
  useEffect(() => {
    const live = countsAsLiveViewing({
      visibility: document.visibilityState,
      screen,
      freshness: dataFreshness({
        connection: liveConnection,
        hasSelection,
        receivedAt,
        now: Date.now(),
      }),
    });
    if (live) markActivity();
  }, [screen, liveConnection, hasSelection, receivedAt]);

  return (
    <div className="space-y-5">
      <div className="banner">{t("title")}</div>
      {screen === "available" && (
        <RealtimeAvailable
          selection={selection}
          onSelectionChange={setSelection}
          preferredMode={preferredMode}
          onModeChange={setPreferredMode}
          windowMs={windowMs}
          onWindowChange={setWindowMs}
          realtime={realtime}
          hasSelection={hasSelection}
          // La operacion la informa el servidor del stream; mientras no
          // llegue, la de reactor.state.
          operationId={realtime.operationId ?? state?.operation_id ?? null}
          startedAt={operationStartedAt(state)}
        />
      )}
      {screen === "unavailable" && <RealtimeUnavailable />}
      {/* Con el WebSocket abierto, lo que falta es la senal del reactor
          (source_connected: false); si no, es el servidor. */}
      {screen === "unknown" && <RealtimeUnknown signalLost={connection === "open"} />}
      {screen === "loading" && <RealtimeLoading />}
    </div>
  );
}

function RealtimeAvailable({
  selection,
  onSelectionChange,
  preferredMode,
  onModeChange,
  windowMs,
  onWindowChange,
  realtime,
  hasSelection,
  operationId,
  startedAt,
}: {
  selection: string[];
  onSelectionChange: (selection: string[]) => void;
  preferredMode: ChartMode;
  onModeChange: (mode: ChartMode) => void;
  windowMs: LiveWindowMs;
  onWindowChange: (windowMs: LiveWindowMs) => void;
  realtime: RealtimeSnapshot;
  hasSelection: boolean;
  operationId: string | null;
  startedAt: string | null;
}) {
  const { t } = useTranslation(["realtime", "common"]);
  const catalog = useVariableCatalog();
  // Solo con /realtime?latencia (tarea 3.8): mide de la muestra a la pantalla.
  useLatencyProbe(realtime.lastSampleAt);

  // Variables elegidas con sus datos del catalogo (unidad, rango), en orden.
  const selectedVariables = useMemo(() => {
    const byId = new Map((catalog.data ?? []).map((v) => [v.id, v]));
    return selection.map((id) => byId.get(id)).filter((v) => v !== undefined);
  }, [catalog.data, selection]);
  const chartVariables = useMemo(
    () => selectedVariables.map(({ id, name, unit }): ChartVariable => ({ id, name, unit })),
    [selectedVariables],
  );
  const mode = displayedChartMode(preferredMode, chartVariables.length);
  // En vivo se muestra el ultimo valor de cada variable.
  const instantValues = useMemo(() => {
    const values: Record<string, InstantValue | null> = {};
    for (const { id } of selectedVariables) {
      values[id] = latestValue(realtime.series[id], realtime.lastSampleAt);
    }
    return values;
  }, [selectedVariables, realtime.series, realtime.lastSampleAt]);
  // Las barras de control y el nivel de moderador no se piden: el servidor
  // los manda en todas las muestras, aparte de las 2 elegidas para el
  // grafico (tarea 5.4). El panel muestra la ultima muestra.
  const controlBarsSnapshot = useMemo(
    () => latestSnapshot(panelVariableIds(catalog.data), realtime.series, realtime.lastSampleAt),
    [catalog.data, realtime.series, realtime.lastSampleAt],
  );

  const chartRef = useRef<ChartHandle>(null);
  const chartVariableIds = chartVariables.map(({ id }) => id);
  const exportPng = () => {
    // Se fija al hacer click: el grafico sigue avanzando mientras se genera.
    const liveWindow = liveExportWindow(startedAt, realtime.lastSampleAt, windowMs);
    return exportChartImage({
      chart: chartRef.current,
      image: {
        title: t("common:viewer.export.image.titleLive", { id: operationId ?? "—" }),
        subtitle: t("common:viewer.export.image.liveWindow", {
          variables: chartVariableIds.join(", "),
          window: liveWindowText(t, windowMs),
          until: realtime.lastSampleAt === null ? "—" : formatTime(realtime.lastSampleAt),
        }),
      },
      fileName: exportFileName({
        operationId,
        variableIds: chartVariableIds,
        window: liveWindow,
        extension: "png",
      }),
      log: {
        source: "realtime",
        operation_id: operationId,
        variables: chartVariableIds,
        start: liveWindow?.start ?? null,
        end: liveWindow?.end ?? null,
      },
    });
  };

  return (
    <div className="grid grid-cols-12 gap-5">
      <aside className="col-span-12 lg:col-span-4 xl:col-span-3 self-start">
        <VariableSelector
          catalog={catalog.data}
          loading={catalog.isPending}
          failed={catalog.isError}
          onRetry={() => void catalog.refetch()}
          selection={selection}
          onChange={onSelectionChange}
        />
      </aside>
      <section className="col-span-12 lg:col-span-8 xl:col-span-9 space-y-4">
        <LiveOperationStrip
          operationId={operationId}
          startedAt={startedAt}
          connection={realtime.connection}
          hasSelection={hasSelection}
          lastSampleAt={realtime.lastSampleAt}
          receivedAt={realtime.receivedAt}
        />
        {realtime.error && <SubscribeError error={realtime.error} />}
        <ControlBarsPanel catalog={catalog.data} snapshot={controlBarsSnapshot} />
        {/* Modo y ventana en una tarjeta, y el PNG a la derecha. En pantallas
            chicas cada cosa ocupa todo el ancho, una debajo de la otra. El
            aviso del X·Y va como tooltip para que todo entre en una linea. */}
        <div className="flex flex-wrap items-center gap-3">
          <div
            data-panel="chart-toolbar"
            className="card flex flex-wrap items-center gap-x-6 gap-y-3 px-4 py-3 w-full sm:w-auto"
          >
            <ChartModeGroup
              mode={mode}
              xyAvailable={chartVariables.length >= 2}
              onChange={onModeChange}
              inlineHint={false}
              stretch
            />
            <LiveWindowSelector windowMs={windowMs} onChange={onWindowChange} />
          </div>
          <div className="w-full sm:w-auto sm:ml-auto">
            <ExportButtons
              onExportPng={exportPng}
              pngAvailable={hasPoints(chartVariableIds, realtime.series)}
              stretch
            />
          </div>
        </div>
        <ChartRenderer
          ref={chartRef}
          variables={chartVariables}
          data={realtime.series}
          mode={mode}
          title={t(`common:viewer.mode.${mode}`)}
          height={360}
          timeWindowMs={windowMs}
        />
        <InstantValuePanel
          variables={selectedVariables}
          values={instantValues}
          series={realtime.series}
          statsCaption={t("statsWindow")}
        />
      </section>
    </div>
  );
}

const SUBSCRIBE_ERROR_CODES = ["invalid_message", "unknown_variable", "too_many_variables"];

/** Un `subscribe` rechazado. El servidor conserva la seleccion anterior, asi
 *  que lo que se ve puede no coincidir con lo elegido: hay que decirlo. */
function SubscribeError({ error }: { error: RealtimeError }) {
  const { t } = useTranslation("realtime");
  const code = SUBSCRIBE_ERROR_CODES.includes(error.code) ? error.code : "generic";
  return (
    <div role="alert" className="card card-pad flex items-start gap-3 text-[13px]">
      <IAlert size={18} className="text-warn shrink-0 mt-0.5" />
      <span>{t(`subscribeErrors.${code}`)}</span>
    </div>
  );
}

function RealtimeUnavailable() {
  const { t } = useTranslation(["realtime", "common"]);
  return (
    <StatusCard
      icon={<IAlert size={28} />}
      iconClassName="bg-bad-soft text-bad"
      eyebrow={`${t("common:sermo.reactor")} · ${t("common:sermo.status.stopped")}`}
      title={t("unavailable.title")}
    >
      {/* RF04 deja solo los historicos al terminar la operacion: la que
          acaba de cerrar ya aparece en el listado (Milestone 5). */}
      <Link to="/historicals" className="btn-dark mt-6">
        {t("unavailable.goHistoricals")}
      </Link>
    </StatusCard>
  );
}

function RealtimeUnknown({ signalLost }: { signalLost: boolean }) {
  const { t } = useTranslation(["realtime", "common"]);
  return (
    <StatusCard
      icon={<IAlert size={28} />}
      iconClassName="bg-warn-soft text-warn"
      eyebrow={`${t("common:sermo.reactor")} · ${t("common:sermo.status.disconnected")}`}
      title={t("unknown.title")}
      lead={t(signalLost ? "unknown.signalLost" : "unknown.serverLost")}
    />
  );
}

function RealtimeLoading() {
  const { t } = useTranslation("realtime");
  return (
    <div className="card card-pad !py-16 text-center text-[14px] text-muted">
      {t("loading")}
    </div>
  );
}

interface StatusCardProps {
  icon: ReactNode;
  iconClassName: string;
  eyebrow: string;
  title: string;
  /** Opcional: sin texto, la tarjeta queda con el titulo y lo que venga abajo. */
  lead?: string;
  children?: ReactNode;
}

// Estado vacio del prototipo (Realtime.jsx, "OFF state"), reutilizado por
// las pantallas habilitado, no disponible y sin conexion. `!py-16`:
// .card-pad se declara despues de las utilidades y les gana (ver globals.css).
function StatusCard({ icon, iconClassName, eyebrow, title, lead, children }: StatusCardProps) {
  return (
    <div className="card card-pad !py-16 flex flex-col items-center text-center" data-panel="status">
      <div
        className={"w-16 h-16 rounded-full flex items-center justify-center mb-4 " + iconClassName}
      >
        {icon}
      </div>
      <div className="font-mono text-[11px] uppercase tracking-widest text-muted mb-2">
        {eyebrow}
      </div>
      <h2 className="text-[22px] font-semibold mb-2">{title}</h2>
      {lead && <p className="text-[14px] text-muted max-w-md">{lead}</p>}
      {children}
    </div>
  );
}
