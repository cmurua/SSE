// @vitest-environment happy-dom
//
// Lo que dibuja el adapter se mira en el markup (react-dom/server: los
// efectos, como el ResizeObserver, no corren y se usa el ancho por defecto).
// El punto marcado (tarea 8.4) se prueba montado en happy-dom, con clics y
// teclas sobre el <svg>.
import { act, cleanup, fireEvent, render as mount } from "@testing-library/react";
import { createRef, useState } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "@/i18n";
import { formatTime } from "../../format";
import type { CanvasLike, SvgExportEnvironment } from "../../svgImage";
import type { ChartHandle, ChartMarker, ChartPoint, ChartRendererProps } from "../../types";
import { computeTimeChart, computeXYChart } from "./geometry";
import { PlaceholderChartAdapter } from "./PlaceholderChartAdapter";

// toImage() con un canvas falso: happy-dom no dibuja imagenes. Se guarda el
// SVG que iria al canvas para ver que lleva el punto.
const exported = vi.hoisted(() => ({ svg: "" }));
vi.mock("../../svgImage", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../svgImage")>();
  const canvas: CanvasLike = {
    width: 0,
    height: 0,
    getContext: () => ({ scale: () => {}, drawImage: () => {} }),
    toBlob: (callback) => callback(new Blob(["png"], { type: "image/png" })),
  };
  const env: SvgExportEnvironment = {
    getStyle: (node) => window.getComputedStyle(node as unknown as Element),
    serialize: (node) => new XMLSerializer().serializeToString(node as unknown as Node),
    loadImage: async (src) => {
      exported.svg = decodeURIComponent(src.slice(src.indexOf(",") + 1));
      return {} as CanvasImageSource;
    },
    createCanvas: () => canvas,
  };
  return {
    ...actual,
    svgChartToPng: (...args: Parameters<typeof actual.svgChartToPng>) =>
      actual.svgChartToPng(args[0], args[1], args[2], env),
  };
});

// happy-dom tiene un navigator en ingles: se fija el castellano, como en el
// resto de los tests.
beforeEach(async () => {
  await i18n.changeLanguage("es");
});
afterEach(cleanup);

const POT = { id: "POTM4", name: "Potencia", unit: "W" };
const REA = { id: "REACTM4", name: "Reactividad", unit: "pcm" };
const points = (values: number[]): ChartPoint[] =>
  values.map((v, i) => ({ t: 1_763_474_400_000 + i * 1000, v }));

function render(props: Partial<ChartRendererProps>) {
  return renderToStaticMarkup(
    <PlaceholderChartAdapter variables={[]} data={{}} mode="time" {...props} />,
  );
}

describe("PlaceholderChartAdapter", () => {
  it("sin variables muestra el estado vacio", () => {
    const html = render({});
    expect(html).toContain("Seleccione una variable");
    expect(html).not.toContain("<svg");
  });

  it("con variables pero sin muestras espera los datos", () => {
    const html = render({ variables: [POT] });
    expect(html).toContain("Esperando datos");
    expect(html).toContain("Potencia");
  });

  it("con una variable dibuja la linea y el area bajo la curva", () => {
    const html = render({ variables: [POT], data: { POTM4: points([5, 5.1, 5.2]) } });
    expect(html).toContain('role="img"');
    expect(html.match(/class="series-stroke"/g)).toHaveLength(1);
    expect(html.match(/class="series-area"/g)).toHaveLength(1);
  });

  it("con dos variables dibuja solo las lineas, con el color de A y de B", () => {
    const html = render({
      variables: [POT, REA],
      data: { POTM4: points([5, 5.1, 5.2]), REACTM4: points([0, 10, 20]) },
      timeWindowMs: 300_000,
    });
    expect(html.match(/class="series-stroke"/g)).toHaveLength(2);
    expect(html).not.toContain('class="series-area"');
    expect(html).toContain('class="series-a"');
    expect(html).toContain('class="series-b"');
    // Doble eje: la leyenda dice cual es cual.
    expect(html).toContain("eje izq.");
    expect(html).toContain("eje der.");
  });

  it("dibuja como mucho 2 variables (RF05)", () => {
    const html = render({
      variables: [POT, REA, { id: "X", name: "Otra", unit: "V" }],
      data: { POTM4: points([1, 2]), REACTM4: points([1, 2]), X: points([1, 2]) },
    });
    expect(html.match(/class="series-stroke"/g)).toHaveLength(2);
    expect(html).not.toContain("Otra");
  });

  it("muestra el titulo", () => {
    expect(render({ title: "Variable vs. tiempo", variables: [POT] })).toContain(
      "Variable vs. tiempo",
    );
  });

  it("modo X·Y: dibuja la trayectoria y resalta el par actual, con A en X y B en Y", () => {
    const html = render({
      variables: [POT, REA],
      data: { POTM4: points([5, 5.1, 5.2]), REACTM4: points([0, 10, 20]) },
      mode: "xy",
    });
    expect(html).toContain('aria-label="Gráfico de Reactividad en función de Potencia"');
    expect(html.match(/class="chart-trajectory"/g)).toHaveLength(1);
    expect(html.match(/class="chart-current"/g)).toHaveLength(1);
    expect(html).toContain("Potencia [W]");
    expect(html).toContain("Reactividad [pcm]");
    expect(html).toContain("eje X");
    expect(html).toContain("eje Y");
    expect(html).not.toContain("series-stroke");
  });

  it("modo X·Y con una sola variable explica que hacen falta 2", () => {
    const html = render({ variables: [POT], data: { POTM4: points([5]) }, mode: "xy" });
    expect(html).toContain("Elija 2 variables");
    expect(html).not.toContain("<svg");
  });

  it("modo X·Y sin pares todavia espera los datos", () => {
    const html = render({ variables: [POT, REA], data: { POTM4: points([5]) }, mode: "xy" });
    expect(html).toContain("Esperando datos");
  });
});

describe("PlaceholderChartAdapter: punto marcado (tarea 8.4)", () => {
  const T0 = 1_763_474_400_000;
  const POT_DATA = points([5, 5.1, 5.2, 5.3, 5.4]);
  // Reactividad baja mientras Potencia sube: cada una tiene su eje, y asi las
  // curvas quedan separadas en pantalla (salvo en el medio, donde se cruzan).
  const REA_DATA = points([40, 30, 20, 10, 0]);

  /** El grafico con el punto guardado afuera, como lo usa una pagina. */
  function Controlled(props: Partial<ChartRendererProps> & { onChange?: (m: ChartMarker | null) => void }) {
    const [marker, setMarker] = useState<ChartMarker | null>(props.marker ?? null);
    return (
      <PlaceholderChartAdapter
        variables={[POT, REA]}
        data={{ POTM4: POT_DATA, REACTM4: REA_DATA }}
        mode="time"
        {...props}
        marker={marker}
        onMarkerChange={(next) => {
          setMarker(next);
          props.onChange?.(next);
        }}
      />
    );
  }

  function setup(props: Partial<ChartRendererProps> = {}) {
    const onChange = vi.fn();
    const view = mount(<Controlled {...props} onChange={onChange} />);
    const svg = view.container.querySelector("svg")!;
    const width = Number(svg.getAttribute("width"));
    const label = () => view.container.querySelector("[data-chart-marker-label]")?.textContent ?? null;
    const live = () => view.container.querySelector("[aria-live]")?.textContent ?? null;
    return { view, svg, width, onChange, label, live };
  }

  /** Posicion en pantalla de una muestra de modo tiempo. */
  function timeSampleAt(width: number, variableId: string, index: number) {
    const layout = computeTimeChart({
      variables: [POT, REA],
      data: { POTM4: POT_DATA, REACTM4: REA_DATA },
      width,
      height: 360,
    })!;
    return layout.series.find((s) => s.id === variableId)!.samples[index];
  }

  it("un clic marca la muestra mas cercana y la etiqueta dice variable, hora y valor", () => {
    const { svg, width, onChange, label, live } = setup();
    const sample = timeSampleAt(width, "POTM4", 1);
    fireEvent.click(svg, { clientX: sample.x + 2, clientY: sample.y - 2 });

    expect(onChange).toHaveBeenLastCalledWith({ variableId: "POTM4", t: T0 + 1000 });
    expect(label()).toContain("Potencia");
    expect(label()).toContain(`X: ${formatTime(T0 + 1000)}`);
    expect(label()).toContain("Y: 5.100 W");
    expect(live()).toBe(`Potencia: 5.100 W a las ${formatTime(T0 + 1000)}`);
    // Circulo y linea guia, en el color de su curva.
    expect(svg.querySelector("[data-chart-marker]")?.getAttribute("class")).toBe("series-a");
    expect(svg.querySelector(".chart-marker-guide")).not.toBeNull();
  });

  it("otro clic lo mueve, tambien a la otra curva", () => {
    const { svg, width, onChange, label } = setup();
    const first = timeSampleAt(width, "POTM4", 1);
    fireEvent.click(svg, { clientX: first.x, clientY: first.y });
    const other = timeSampleAt(width, "REACTM4", 3);
    fireEvent.click(svg, { clientX: other.x, clientY: other.y });

    expect(onChange).toHaveBeenLastCalledWith({ variableId: "REACTM4", t: T0 + 3000 });
    expect(label()).toContain("Reactividad");
    expect(label()).toContain("Y: 10.00 pcm");
    expect(svg.querySelectorAll("[data-chart-marker]")).toHaveLength(1);
  });

  it("un clic sobre el punto marcado lo borra", () => {
    const { svg, width, onChange, label, live } = setup();
    const sample = timeSampleAt(width, "POTM4", 0);
    fireEvent.click(svg, { clientX: sample.x, clientY: sample.y });
    fireEvent.click(svg, { clientX: sample.x + 3, clientY: sample.y + 3 });

    expect(onChange).toHaveBeenLastCalledWith(null);
    expect(label()).toBeNull();
    expect(live()).toBe("Punto borrado");
  });

  it("Esc lo borra", () => {
    const { svg, onChange, label } = setup({ marker: { variableId: "POTM4", t: T0 + 2000 } });
    expect(label()).toContain("Y: 5.200 W");
    fireEvent.keyDown(svg, { key: "Escape" });
    expect(onChange).toHaveBeenLastCalledWith(null);
    expect(label()).toBeNull();
  });

  it("las flechas recorren las muestras de la curva del punto", () => {
    const { svg, onChange, label } = setup({ marker: { variableId: "REACTM4", t: T0 + 2000 } });
    fireEvent.keyDown(svg, { key: "ArrowRight" });
    expect(onChange).toHaveBeenLastCalledWith({ variableId: "REACTM4", t: T0 + 3000 });
    fireEvent.keyDown(svg, { key: "ArrowLeft" });
    fireEvent.keyDown(svg, { key: "ArrowLeft" });
    expect(onChange).toHaveBeenLastCalledWith({ variableId: "REACTM4", t: T0 + 1000 });
    expect(label()).toContain("Y: 30.00 pcm");
  });

  it("sin punto, la flecha izquierda marca la ultima muestra", () => {
    const { svg, onChange } = setup();
    fireEvent.keyDown(svg, { key: "ArrowLeft" });
    expect(onChange).toHaveBeenLastCalledWith({ variableId: "POTM4", t: T0 + 4000 });
  });

  it("el grafico se enfoca con Tab y su nombre dice como marcar", () => {
    const { svg } = setup();
    expect(svg.getAttribute("tabindex")).toBe("0");
    expect(svg.getAttribute("aria-label")).toContain("Esc lo borra");
  });

  it("sin onMarkerChange no se puede marcar ni hay region que anuncie", () => {
    const view = mount(
      <PlaceholderChartAdapter variables={[POT]} data={{ POTM4: POT_DATA }} mode="time" />,
    );
    const svg = view.container.querySelector("svg")!;
    expect(svg.getAttribute("tabindex")).toBeNull();
    expect(view.container.querySelector("[aria-live]")).toBeNull();
    expect(svg.getAttribute("aria-label")).not.toContain("Esc");
  });

  it("un punto que no esta dibujado no se muestra", () => {
    const { label } = setup({ marker: { variableId: "POTM4", t: T0 + 60_000 } });
    expect(label()).toBeNull();
  });

  it("modo X·Y: marca el par y la etiqueta dice B en funcion de A, los dos valores y la hora", () => {
    const { svg, width, onChange, label, live } = setup({ mode: "xy" });
    const layout = computeXYChart({
      variables: [POT, REA],
      data: { POTM4: POT_DATA, REACTM4: REA_DATA },
      width,
      height: 360,
    })!;
    const pair = layout.pairs[3];
    fireEvent.click(svg, { clientX: pair.x, clientY: pair.y });

    expect(onChange).toHaveBeenLastCalledWith({ t: T0 + 3000 });
    expect(label()).toContain("Reactividad en función de Potencia");
    expect(label()).toContain("X: 5.300 W");
    expect(label()).toContain("Y: 10.00 pcm");
    expect(label()).toContain(`Hora: ${formatTime(T0 + 3000)}`);
    expect(live()).toContain("Potencia: 5.300 W; Reactividad: 10.00 pcm");
    // Sin linea guia: el eje X no es el tiempo.
    expect(svg.querySelector(".chart-marker-guide")).toBeNull();
  });

  it("un punto de modo tiempo no se muestra en X·Y", () => {
    const { label } = setup({ mode: "xy", marker: { variableId: "POTM4", t: T0 + 1000 } });
    expect(label()).toBeNull();
  });

  it("el PNG incluye el punto y su etiqueta; sin punto, no", async () => {
    const ref = createRef<ChartHandle>();
    const props = {
      ref,
      variables: [POT],
      data: { POTM4: POT_DATA },
      mode: "time" as const,
      onMarkerChange: () => {},
    };
    const view = mount(<PlaceholderChartAdapter {...props} marker={{ variableId: "POTM4", t: T0 + 2000 }} />);
    await act(() => ref.current!.toImage({ title: "OP-1" }));
    expect(exported.svg).toContain("data-chart-marker");
    expect(exported.svg).toContain("chart-marker-point");
    expect(exported.svg).toContain("Y: 5.200 W");
    // La region aria-live esta fuera del <svg>: no sale en la imagen.
    expect(exported.svg).not.toContain("aria-live");

    view.rerender(<PlaceholderChartAdapter {...props} marker={null} />);
    await act(() => ref.current!.toImage({ title: "OP-1" }));
    expect(exported.svg).not.toContain("data-chart-marker");
  });
});
