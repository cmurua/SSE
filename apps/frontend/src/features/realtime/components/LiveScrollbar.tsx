// Barra de desplazamiento del grafico en vivo (tarea 8.2), debajo del
// grafico. El riel es lo guardado (hasta 5 min) y la manija, la ventana
// visible. Moverla hacia atras detiene la vista; llevarla al extremo derecho
// (o Fin) vuelve a seguir el vivo.
//
// A la derecha, "● En vivo" (tarea 8.3), siempre en el mismo lugar como en
// los reproductores de video: el punto es verde y late mientras la vista
// sigue lo nuevo, y gris con la vista detenida. Detenida, tocarlo vuelve al
// vivo. No aparece ni desaparece, asi la barra no salta.
//
// Con el mouse o el dedo se arrastra la manija, o se toca el riel y la manija
// se centra ahi. Con el teclado responde como un input type="range" (ver
// scrollKey en liveViewport.ts).
//
// No guarda la vista: la recibe y avisa la nueva a RealtimePage.
import { useRef, type KeyboardEvent, type PointerEvent } from "react";
import { useTranslation } from "react-i18next";
import { formatTime } from "@/features/operation-viewer/services/instantValues";
import {
  canScroll,
  FOLLOW_LIVE,
  isFollowing,
  scrollbarThumb,
  scrollKey,
  scrollTo,
  timeAtFraction,
  viewEnd,
  type LiveView,
  type TimeSpan,
} from "../services/liveViewport";

export interface LiveScrollbarProps {
  /** Lo guardado de las variables que se ven. null = todavia sin muestras. */
  span: TimeSpan | null;
  windowMs: number;
  view: LiveView;
  onChange: (view: LiveView) => void;
}

export function LiveScrollbar({ span, windowMs, view, onChange }: LiveScrollbarProps) {
  const { t } = useTranslation("realtime");
  const trackRef = useRef<HTMLDivElement>(null);
  const thumbRef = useRef<HTMLDivElement>(null);
  // Distancia del puntero al borde derecho de la ventana mientras se arrastra
  // (ms). null = no se esta arrastrando.
  const grab = useRef<number | null>(null);

  if (span === null) return null;
  const enabled = canScroll(span, windowMs);
  const end = viewEnd(view, span, windowMs)!;
  const following = isFollowing(view, span, windowMs);
  const thumb = scrollbarThumb(span, windowMs, end);

  const timeAt = (clientX: number) => {
    const rect = trackRef.current?.getBoundingClientRect();
    if (!rect || rect.width === 0) return null;
    return timeAtFraction(span, (clientX - rect.left) / rect.width);
  };

  const onPointerDown = (event: PointerEvent<HTMLDivElement>) => {
    if (!enabled || event.button !== 0) return;
    const at = timeAt(event.clientX);
    if (at === null) return;
    const onThumb = (event.target as HTMLElement).closest("[data-scroll-thumb]") !== null;
    // Sobre la manija se la arrastra desde donde se la tomo; en el riel, la
    // manija se centra en el punto tocado.
    grab.current = onThumb ? at - end : -windowMs / 2;
    event.preventDefault();
    event.currentTarget.setPointerCapture(event.pointerId);
    thumbRef.current?.focus();
    if (!onThumb) onChange(scrollTo(at - grab.current, span, windowMs));
  };

  const onPointerMove = (event: PointerEvent<HTMLDivElement>) => {
    if (grab.current === null) return;
    const at = timeAt(event.clientX);
    if (at !== null) onChange(scrollTo(at - grab.current, span, windowMs));
  };

  const stopDragging = () => {
    grab.current = null;
  };

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const next = scrollKey(event.key, view, span, windowMs);
    if (next === null) return;
    event.preventDefault();
    onChange(next);
  };


  return (
    <div
      data-panel="live-scroll"
      className="card flex flex-wrap items-center gap-x-3 gap-y-2 px-4 py-2"
      title={enabled ? undefined : t("scroll.nothingMore")}
    >
      <span className="text-[11px] text-muted font-mono tabular-nums">{formatTime(span.start)}</span>
      <div
        ref={trackRef}
        className={"live-scroll flex-1 min-w-[8rem]" + (enabled ? "" : " is-disabled")}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={stopDragging}
        onPointerCancel={stopDragging}
      >
        <div className="live-scroll-track" />
        <div
          ref={thumbRef}
          data-scroll-thumb
          role="slider"
          tabIndex={enabled ? 0 : -1}
          aria-label={t("scroll.label")}
          aria-disabled={enabled ? undefined : true}
          aria-valuemin={Math.round(Math.min(span.start + windowMs, span.end))}
          aria-valuemax={Math.round(span.end)}
          aria-valuenow={Math.round(end)}
          aria-valuetext={t("scroll.valueText", {
            from: formatTime(end - windowMs),
            to: formatTime(end),
          })}
          onKeyDown={onKeyDown}
          className="live-scroll-thumb"
          style={{ left: `${thumb.left}%`, width: `${thumb.width}%` }}
        />
      </div>
      <span className="text-[11px] text-muted font-mono tabular-nums">{formatTime(span.end)}</span>
      <button
        type="button"
        data-live-toggle
        // Siguiendo el vivo no hay nada que hacer, pero el control queda (y
        // se puede enfocar) para que diga el estado.
        aria-disabled={following ? true : undefined}
        onClick={following ? undefined : () => onChange(FOLLOW_LIVE)}
        title={following ? undefined : t("scroll.backToLive")}
        className={"live-toggle " + (following ? "is-live" : "is-paused")}
      >
        <span aria-hidden="true" className={"w-2 h-2 rounded-full shrink-0 " + (following ? "bg-good pulse-dot" : "bg-band")} />
        {t("scroll.live")}
        {!following && <span className="sr-only"> {t("scroll.pausedHint")}</span>}
      </button>
    </div>
  );
}
