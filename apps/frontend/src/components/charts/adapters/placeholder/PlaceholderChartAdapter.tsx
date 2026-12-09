// Puerto de ChartPlaceholder.jsx (SVG a mano, sin dependencias). Sirve
// como implementacion por defecto y como referencia de contrato para
// cualquier adapter futuro (mismas props: ChartRendererProps).
//
// Los calculos (escalas, marcas, trazados) estan en geometry.ts; aca solo se
// dibuja. Los colores salen de clases de globals.css (chart-*, series-*), que
// usan los tokens: no hay colores en este archivo.
//
// Punto marcado (tarea 8.4): con `onMarkerChange`, un clic en el area de
// dibujo marca la muestra mas cercana; las flechas lo mueven y Esc lo borra.
// Se dibuja dentro del <svg>, asi el PNG lo incluye sin tocar svgImage.ts. El
// valor se anuncia en una region aria-live, fuera del <svg>.
import {
  forwardRef,
  useEffect,
  type ForwardedRef,
  type KeyboardEvent,
  type MouseEvent,
  useId,
  useImperativeHandle,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { useTranslation } from "react-i18next";
import { formatTime, formatValue } from "../../format";
import { seriesAt } from "../../series";
import { svgChartToPng, type ImageLegendItem, type ImagePalette } from "../../svgImage";
import {
  ChartImageUnavailableError,
  isTimeMarker,
  type ChartHandle,
  type ChartMarker,
  type ChartRendererProps,
  type ChartVariable,
} from "../../types";
import {
  computeTimeChart,
  computeXYChart,
  hitsMarker,
  MARKER_LABEL,
  markerLabelPosition,
  markerLabelSize,
  nearestTimeSample,
  nearestXYPair,
  placeTimeMarker,
  placeXYMarker,
  stepTimeMarker,
  stepXYMarker,
  type TimeChartLayout,
  type XYChartLayout,
  type YAxisLayout,
} from "./geometry";

const DEFAULT_HEIGHT = 360;
/** Ancho antes de medir el contenedor (y en tests, donde no se mide). */
const DEFAULT_WIDTH = 800;
const MIN_WIDTH = 320;

/** Ancho del elemento, actualizado con ResizeObserver. */
function useElementWidth() {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(DEFAULT_WIDTH);

  useEffect(() => {
    const element = ref.current;
    if (element === null || typeof ResizeObserver === "undefined") return;
    const update = (next: number) => setWidth(Math.max(MIN_WIDTH, Math.floor(next)));
    update(element.getBoundingClientRect().width);
    const observer = new ResizeObserver((entries) => {
      for (const entry of entries) update(entry.contentRect.width);
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  return [ref, width] as const;
}

function PlaceholderChart(
  {
    variables,
    data,
    mode,
    title,
    height = DEFAULT_HEIGHT,
    timeWindowMs,
    timeDomain,
    marker = null,
    onMarkerChange,
  }: ChartRendererProps,
  handleRef: ForwardedRef<ChartHandle>,
) {
  const { t } = useTranslation("common");
  const [ref, width] = useElementWidth();
  // Si el ultimo cambio del punto fue borrarlo desde el grafico (clic o
  // Esc): se anuncia, para que con lector de pantalla se sepa que paso.
  const [cleared, setCleared] = useState(false);
  const shown = variables.slice(0, 2);

  // `chart` es el SVG, o null si hay que mostrar un mensaje en su lugar.
  let chart: ReactNode = null;
  let message: ReactNode = null;
  let axisLabels: string[] = [];
  // Lo que se anuncia del punto marcado (region aria-live).
  let announcement = "";

  /** Cambia el punto desde el grafico. */
  const changeMarker = (next: ChartMarker | null) => {
    setCleared(next === null);
    onMarkerChange?.(next);
  };

  if (shown.length === 0) {
    message = <Message title={t("chart.empty.title")} lead={t("chart.empty.lead")} />;
  } else if (mode === "xy") {
    const layout =
      shown.length < 2 ? null : computeXYChart({ variables: shown, data, width, height, timeWindowMs });
    if (shown.length < 2) {
      message = <Message title={t("chart.xyNeedsTwo")} />;
    } else if (layout === null) {
      message = <Message title={t("chart.waiting")} />;
    } else {
      axisLabels = [t("chart.axisX"), t("chart.axisY")];
      const [a, b] = shown;
      const current = marker !== null && !isTimeMarker(marker) ? marker : null;
      const placed = current === null ? null : placeXYMarker(layout, current);
      let label: MarkerLabel | null = null;
      if (placed !== null) {
        const time = formatTime(placed.t);
        const xValue = `${formatValue(placed.a)} ${a.unit}`;
        const yValue = `${formatValue(placed.b)} ${b.unit}`;
        label = {
          x: placed.x,
          y: placed.y,
          lines: [
            t("chart.marker.xyTitle", { x: a.name, y: b.name }),
            t("chart.marker.x", { value: xValue }),
            t("chart.marker.y", { value: yValue }),
            t("chart.marker.time", { time }),
          ],
        };
        announcement = t("chart.marker.announceXY", { x: a.name, xValue, y: b.name, yValue, time });
      }
      const interaction = onMarkerChange
        ? markerInteraction({
            width,
            hasMarker: marker !== null,
            placed,
            nearest: (x, y) => nearestXYPair(layout, x, y),
            step: (direction) => stepXYMarker(layout, placed ? current : null, direction),
            change: changeMarker,
          })
        : undefined;
      chart = (
        <XYChart
          layout={layout}
          width={width}
          height={height}
          label={withHint(t("chart.ariaXY", { x: a.name, y: b.name }), interaction, t("chart.marker.hint"))}
          marker={label}
          interaction={interaction}
        />
      );
    }
  } else {
    const layout = computeTimeChart({ variables: shown, data, width, height, timeWindowMs, timeDomain });
    if (layout === null) {
      message = <Message title={t("chart.waiting")} />;
    } else {
      if (layout.yAxes.length === 2) axisLabels = [t("chart.axisLeft"), t("chart.axisRight")];
      const current = marker !== null && isTimeMarker(marker) ? marker : null;
      const placed = current === null ? null : placeTimeMarker(layout, current);
      let label: TimeMarkerLabel | null = null;
      if (placed !== null) {
        const time = formatTime(placed.t);
        const value = `${formatValue(placed.v)} ${placed.unit}`;
        label = {
          x: placed.x,
          y: placed.y,
          seriesIndex: placed.seriesIndex,
          lines: [placed.name, t("chart.marker.x", { value: time }), t("chart.marker.y", { value })],
        };
        announcement = t("chart.marker.announceTime", { name: placed.name, value, time });
      }
      const interaction = onMarkerChange
        ? markerInteraction({
            width,
            hasMarker: marker !== null,
            placed,
            nearest: (x, y) => nearestTimeSample(layout, x, y),
            step: (direction) => stepTimeMarker(layout, placed ? current : null, direction),
            change: changeMarker,
          })
        : undefined;
      chart = (
        <TimeChart
          layout={layout}
          width={width}
          height={height}
          label={withHint(
            t("chart.ariaTime", { names: shown.map((v) => v.name).join(", ") }),
            interaction,
            t("chart.marker.hint"),
          )}
          timeTitle={t("chart.timeAxis")}
          marker={label}
          interaction={interaction}
        />
      );
    }
  }
  if (announcement === "" && cleared && onMarkerChange) announcement = t("chart.marker.cleared");

  // Exportar PNG (tarea 5.8): el <svg> que se ve, con la leyenda y el titulo
  // que pide la pagina. Si en lugar del grafico hay un mensaje, no hay <svg>.
  // Sin lista de dependencias: el handle se rehace en cada render y siempre
  // ve el ancho, la leyenda y los ejes actuales.
  useImperativeHandle(handleRef, () => ({
    toImage: async (options) => {
      const container = ref.current;
      const svg = container?.querySelector<SVGSVGElement>(":scope > svg");
      if (!container || !svg) throw new ChartImageUnavailableError();
      return svgChartToPng(
        svg,
        { width, height },
        {
          title: options.title,
          subtitle: options.subtitle,
          legend: imageLegend(container, shown, axisLabels),
          palette: imagePalette(container),
        },
      );
    },
  }));

  return (
    <div ref={ref} className="card overflow-hidden" data-panel="chart">
      {(title || shown.length > 0) && (
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 px-5 py-3 border-b border-line">
          {title && <div className="text-sm font-semibold">{title}</div>}
          <div className="flex flex-wrap items-center gap-4">
            {shown.map((variable, index) => {
              const series = seriesAt(index);
              return (
                <div key={variable.id} className={"flex items-center gap-2 text-xs " + series?.className}>
                  <span className="w-3.5 h-[3px] rounded-sm series-dot" />
                  <span className="font-mono font-semibold series-text">{series?.label}</span>
                  <span className="font-medium">{variable.name}</span>
                  <span className="text-muted font-mono">[{variable.unit}]</span>
                  {axisLabels[index] && <span className="text-muted">{axisLabels[index]}</span>}
                </div>
              );
            })}
          </div>
        </div>
      )}
      {/* Los mensajes ocupan el mismo alto que el grafico, para que la
          pagina no salte al llegar la primera muestra. Estilo inline porque
          el alto es una prop, no un valor fijo. */}
      {chart ?? <div style={{ height }}>{message}</div>}
      {/* Fuera del <svg>: no sale en el PNG. Siempre montada, para que el
          lector de pantalla la conozca antes del primer anuncio. */}
      {onMarkerChange && (
        <div className="sr-only" aria-live="polite" data-chart-announcement>
          {announcement}
        </div>
      )}
    </div>
  );
}

/** Con `ref` expone el ChartHandle (toImage). */
export const PlaceholderChartAdapter = forwardRef(PlaceholderChart);

/** Valor de una variable CSS en `element`, ya resuelto. */
function cssToken(element: Element, token: string, fallback: string): string {
  return window.getComputedStyle(element).getPropertyValue(token).trim() || fallback;
}

/** Colores y fuente de la tarjeta, para el encabezado de la imagen. */
function imagePalette(container: Element): ImagePalette {
  return {
    background: cssToken(container, "--surface", "#ffffff"),
    ink: cssToken(container, "--ink", "#111111"),
    muted: cssToken(container, "--muted", "#666666"),
    fontFamily: window.getComputedStyle(container).fontFamily || "sans-serif",
  };
}

/** La misma leyenda que en pantalla: A / B, nombre, unidad y eje. */
function imageLegend(
  container: Element,
  shown: ChartVariable[],
  axisLabels: string[],
): ImageLegendItem[] {
  return shown.map((variable, index) => {
    const series = seriesAt(index);
    return {
      label: series?.label ?? "",
      name: variable.name,
      unit: variable.unit,
      note: axisLabels[index],
      color: series ? cssToken(container, series.token, "#000000") : "#000000",
    };
  });
}

/** Lo que el grafico hace con el mouse y el teclado para marcar un punto. */
interface MarkerInteraction {
  onClick: (event: MouseEvent<SVGSVGElement>) => void;
  onKeyDown: (event: KeyboardEvent<SVGSVGElement>) => void;
}

/**
 * Clic: marca la muestra mas cercana; sobre el punto marcado, lo borra.
 * Flechas: muestra anterior o siguiente. Esc: borra el punto.
 */
function markerInteraction({
  width,
  hasMarker,
  placed,
  nearest,
  step,
  change,
}: {
  width: number;
  /** Hay un punto guardado, se vea o no (Esc lo borra igual). */
  hasMarker: boolean;
  /** El punto marcado, si esta dibujado. */
  placed: { x: number; y: number } | null;
  nearest: (x: number, y: number) => ChartMarker | null;
  step: (direction: -1 | 1) => ChartMarker | null;
  change: (marker: ChartMarker | null) => void;
}): MarkerInteraction {
  return {
    onClick: (event) => {
      // El <svg> se dibuja a 1 px por unidad, pero si el navegador lo
      // escalara, se corrige con el ancho medido.
      const rect = event.currentTarget.getBoundingClientRect();
      const scale = rect.width > 0 ? width / rect.width : 1;
      const x = (event.clientX - rect.left) * scale;
      const y = (event.clientY - rect.top) * scale;
      if (placed !== null && hitsMarker(placed, x, y)) {
        change(null);
        return;
      }
      const next = nearest(x, y);
      if (next !== null) change(next);
    },
    onKeyDown: (event) => {
      if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
        const next = step(event.key === "ArrowLeft" ? -1 : 1);
        if (next === null) return;
        event.preventDefault();
        change(next);
      } else if (event.key === "Escape" && hasMarker) {
        event.preventDefault();
        change(null);
      }
    },
  };
}

/** El nombre accesible del grafico, con como marcar un punto si se puede. */
function withHint(label: string, interaction: MarkerInteraction | undefined, hint: string): string {
  return interaction ? `${label}. ${hint}` : label;
}

/** Props del <svg> segun se pueda marcar o no. */
function svgInteractionProps(interaction: MarkerInteraction | undefined) {
  if (!interaction) return {};
  return {
    tabIndex: 0,
    className: "chart-interactive",
    onClick: interaction.onClick,
    onKeyDown: interaction.onKeyDown,
  };
}

/** Punto marcado listo para dibujar: posicion y lineas de la etiqueta. */
interface MarkerLabel {
  x: number;
  y: number;
  lines: string[];
}

interface TimeMarkerLabel extends MarkerLabel {
  /** Curva del punto: el circulo lleva su color. */
  seriesIndex: number;
}

/** La etiqueta del punto: recuadro con el titulo destacado y los valores,
 *  del lado del punto que tenga lugar. */
function MarkerTag({ marker, plot }: { marker: MarkerLabel; plot: TimeChartLayout["plot"] }) {
  const size = markerLabelSize(marker.lines);
  const at = markerLabelPosition(marker, size, plot);
  const { padX, padY, lineHeight, fontSize } = MARKER_LABEL;
  return (
    <g data-chart-marker-label>
      <rect className="chart-marker-label" x={at.x} y={at.y} width={size.width} height={size.height} rx={4} />
      {marker.lines.map((line, i) => (
        <text
          key={i}
          className={i === 0 ? "chart-marker-title" : "chart-marker-text"}
          x={at.x + padX}
          // Linea base: el alto de la linea menos lo que baja la letra.
          y={at.y + padY + (i + 1) * lineHeight - (lineHeight - fontSize) / 2 - 1}
        >
          {line}
        </text>
      ))}
    </g>
  );
}

function Message({ title, lead }: { title: string; lead?: string }) {
  return (
    <div className="h-full flex flex-col items-center justify-center text-center px-8">
      <div className="text-base font-medium">{title}</div>
      {lead && <div className="text-sm text-muted mt-1">{lead}</div>}
    </div>
  );
}

function TimeChart({
  layout,
  width,
  height,
  label,
  timeTitle,
  marker,
  interaction,
}: {
  layout: TimeChartLayout;
  width: number;
  height: number;
  label: string;
  timeTitle: string;
  marker: TimeMarkerLabel | null;
  interaction: MarkerInteraction | undefined;
}) {
  // useId trae ":" (":r1:"), que no conviene dentro de url(#...).
  const clipId = "chart-clip-" + useId().replace(/:/g, "");
  const { plot, series, yAxes, xTicks } = layout;
  const bottom = plot.top + plot.height;
  const right = plot.left + plot.width;

  return (
    <svg
      width={width}
      height={height}
      viewBox={`0 0 ${width} ${height}`}
      role="img"
      aria-label={label}
      {...svgInteractionProps(interaction)}
    >
      <defs>
        <clipPath id={clipId}>
          <rect x={plot.left} y={plot.top} width={plot.width} height={plot.height} />
        </clipPath>
      </defs>

      <rect className="chart-bg" x={plot.left} y={plot.top} width={plot.width} height={plot.height} />
      {yAxes[0].ticks.map((tick) => (
        <line key={"gy" + tick.label} className="chart-grid" x1={plot.left} x2={right} y1={tick.y} y2={tick.y} />
      ))}
      {xTicks.map((tick) => (
        <line key={"gx" + tick.label} className="chart-grid" x1={tick.x} x2={tick.x} y1={plot.top} y2={bottom} />
      ))}

      <g clipPath={`url(#${clipId})`}>
        {series.map((s) => (
          <g key={s.id} className={seriesAt(s.index)?.className}>
            {/* El area solo con una variable: con dos se superponen y el
                azul y el ambar se mezclan en un gris que tapa las lineas. */}
            {s.area && series.length === 1 && <path className="series-area" d={s.area} />}
            {s.line && <path className="series-stroke" d={s.line} />}
            {s.dots.map((dot, i) => (
              <circle key={i} className="series-point" cx={dot.x} cy={dot.y} r={2.5} />
            ))}
          </g>
        ))}
      </g>

      {yAxes.map((axis) => (
        <YAxis key={axis.side} axis={axis} plot={plot} />
      ))}

      {xTicks.map((tick) => (
        <text key={"xt" + tick.label} className="chart-tick" x={tick.x} y={bottom + 16} textAnchor="middle">
          {tick.label}
        </text>
      ))}
      <text className="chart-axis-title" x={plot.left + plot.width / 2} y={bottom + 34} textAnchor="middle">
        {timeTitle}
      </text>

      {/* Ultimo, para que quede encima de las curvas y de los ejes. */}
      {marker && (
        <g data-chart-marker className={seriesAt(marker.seriesIndex)?.className}>
          <line className="chart-marker-guide" x1={marker.x} x2={marker.x} y1={plot.top} y2={bottom} />
          <circle className="chart-marker-point series-marker" cx={marker.x} cy={marker.y} r={5} />
          <MarkerTag marker={marker} plot={plot} />
        </g>
      )}
    </svg>
  );
}

function YAxis({ axis, plot }: { axis: YAxisLayout; plot: TimeChartLayout["plot"] }) {
  const left = axis.side === "left";
  const tickX = left ? plot.left - 8 : plot.left + plot.width + 8;
  const titleX = left ? 14 : plot.left + plot.width + 56;
  const titleY = plot.top + plot.height / 2;
  // Con dos ejes, cada uno lleva el color de su variable.
  const series = axis.seriesIndex === null ? null : seriesAt(axis.seriesIndex);
  const colored = series ? " series-tick" : "";

  return (
    <g className={series?.className}>
      {axis.ticks.map((tick) => (
        <text
          key={tick.label}
          className={"chart-tick" + colored}
          x={tickX}
          y={tick.y + 3.5}
          textAnchor={left ? "end" : "start"}
        >
          {tick.label}
        </text>
      ))}
      <text
        className={"chart-axis-title" + colored}
        x={titleX}
        y={titleY}
        textAnchor="middle"
        transform={`rotate(${left ? -90 : 90} ${titleX} ${titleY})`}
      >
        {axis.title}
      </text>
    </g>
  );
}

/** Variable B en funcion de la A. La trayectoria es de las dos variables y no
 *  de una, asi que va en un color neutro; el azul y el ambar quedan en los
 *  ejes, para leer cual es cual. */
function XYChart({
  layout,
  width,
  height,
  label,
  marker,
  interaction,
}: {
  layout: XYChartLayout;
  width: number;
  height: number;
  label: string;
  marker: MarkerLabel | null;
  interaction: MarkerInteraction | undefined;
}) {
  const clipId = "chart-clip-" + useId().replace(/:/g, "");
  const { plot, xAxis, yAxis, current } = layout;
  const bottom = plot.top + plot.height;
  const right = plot.left + plot.width;
  const yTitleY = plot.top + plot.height / 2;

  return (
    <svg
      width={width}
      height={height}
      viewBox={`0 0 ${width} ${height}`}
      role="img"
      aria-label={label}
      {...svgInteractionProps(interaction)}
    >
      <defs>
        <clipPath id={clipId}>
          <rect x={plot.left} y={plot.top} width={plot.width} height={plot.height} />
        </clipPath>
      </defs>

      <rect className="chart-bg" x={plot.left} y={plot.top} width={plot.width} height={plot.height} />
      {yAxis.ticks.map((tick) => (
        <line key={"gy" + tick.label} className="chart-grid" x1={plot.left} x2={right} y1={tick.at} y2={tick.at} />
      ))}
      {xAxis.ticks.map((tick) => (
        <line key={"gx" + tick.label} className="chart-grid" x1={tick.at} x2={tick.at} y1={plot.top} y2={bottom} />
      ))}

      <g clipPath={`url(#${clipId})`}>
        {layout.line && <path className="chart-trajectory" d={layout.line} />}
        {layout.dots.map((dot, i) => (
          <circle key={i} className="chart-trajectory-point" cx={dot.x} cy={dot.y} r={2} />
        ))}
        <circle className="chart-current" cx={current.x} cy={current.y} r={4.5} />
      </g>

      {/* Eje X: Variable A */}
      <g className={seriesAt(0)?.className}>
        {xAxis.ticks.map((tick) => (
          <text key={"xt" + tick.label} className="chart-tick series-tick" x={tick.at} y={bottom + 16} textAnchor="middle">
            {tick.label}
          </text>
        ))}
        <text className="chart-axis-title series-tick" x={plot.left + plot.width / 2} y={bottom + 34} textAnchor="middle">
          {xAxis.title}
        </text>
      </g>

      {/* Eje Y: Variable B */}
      <g className={seriesAt(1)?.className}>
        {yAxis.ticks.map((tick) => (
          <text key={"yt" + tick.label} className="chart-tick series-tick" x={plot.left - 8} y={tick.at + 3.5} textAnchor="end">
            {tick.label}
          </text>
        ))}
        <text
          className="chart-axis-title series-tick"
          x={14}
          y={yTitleY}
          textAnchor="middle"
          transform={`rotate(-90 14 ${yTitleY})`}
        >
          {yAxis.title}
        </text>
      </g>

      {/* Sin linea guia: en X·Y el eje X no es el tiempo. */}
      {marker && (
        <g data-chart-marker>
          <circle className="chart-marker-point chart-marker-pair" cx={marker.x} cy={marker.y} r={5} />
          <MarkerTag marker={marker} plot={plot} />
        </g>
      )}
    </svg>
  );
}
