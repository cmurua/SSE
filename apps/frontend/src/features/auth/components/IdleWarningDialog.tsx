// Aviso previo al cierre de sesion por inactividad (ADR 0007, tarea 4.4).
//
// Solo muestra el estado de la cuenta (useIdleTimer, via el contexto de
// sesion): cuando aparece, la cuenta regresiva, "Seguir conectado" y el
// logout manual. Lo demas ya lo resuelve la cuenta:
// - aparece 60 s antes del cierre (WARN_BEFORE_MS), relativo al cierre;
// - con el aviso activo, mover el mouse o desplazarse no cuenta: solo
//   stayConnected(), que avisa al servidor en el momento;
// - aparece y se cierra en todas las pestanas a la vez (BroadcastChannel).
import {
  useCallback,
  useEffect,
  useId,
  useRef,
  useSyncExternalStore,
  type KeyboardEvent,
} from "react";
import { useTranslation } from "react-i18next";
import { useAuthContext } from "@/app/providers/authContext";

export function IdleWarningDialog() {
  const { idle, logout } = useAuthContext();
  if (!idle.warning || idle.closesAt === null) return null;
  return (
    <WarningDialog
      closesAt={idle.closesAt}
      onStay={idle.stayConnected}
      // Sin argumentos: es el logout manual, no el de inactividad.
      onLogout={() => logout()}
    />
  );
}

interface WarningDialogProps {
  /** Cuando se cierra la sesion (epoch ms). */
  closesAt: number;
  onStay: () => void;
  onLogout: () => void;
}

function WarningDialog({ closesAt, onStay, onLogout }: WarningDialogProps) {
  const { t } = useTranslation("auth");
  const titleId = useId();
  const messageId = useId();
  const stayRef = useRef<HTMLButtonElement>(null);
  const logoutRef = useRef<HTMLButtonElement>(null);
  const secondsLeft = useSecondsLeft(closesAt);

  // El foco va a "Seguir conectado" al aparecer, y vuelve adonde estaba al
  // cerrarse.
  useEffect(() => {
    const previous = document.activeElement;
    stayRef.current?.focus();
    return () => {
      if (previous instanceof HTMLElement && previous.isConnected) previous.focus();
    };
  }, []);

  // Modal: Tab y Shift+Tab no salen del dialogo.
  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key !== "Tab") return;
    const first = stayRef.current;
    const last = logoutRef.current;
    if (first === null || last === null) return;
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  }

  return (
    <div className="fixed inset-0 z-[100] flex items-center justify-center bg-black/40 p-6">
      {/* La cuenta regresiva no es una region viva: el lector de pantalla
          lee el mensaje al aparecer el dialogo, no cada segundo. */}
      <div
        role="alertdialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={messageId}
        onKeyDown={onKeyDown}
        className="card card-pad w-full max-w-[440px] shadow-lg"
      >
        <h2 id={titleId} className="text-[18px] font-semibold text-[var(--ink)]">
          {t("idleWarning.title")}
        </h2>
        <p id={messageId} className="mt-2 text-[14px] text-[var(--ink-2)]">
          {t("idleWarning.message", { time: formatCountdown(secondsLeft) })}
        </p>
        {/* <button> con las clases de <Button>: hacen falta las refs para el
            foco, y <Button> no las reenvia. */}
        <div className="mt-6 flex flex-wrap justify-end gap-3">
          <button ref={logoutRef} type="button" className="btn-ghost" onClick={onLogout}>
            {t("idleWarning.logoutNow")}
          </button>
          <button ref={stayRef} type="button" className="btn-dark" onClick={onStay}>
            {t("idleWarning.stayConnected")}
          </button>
        </div>
      </div>
    </div>
  );
}

/** Segundos que faltan para `closesAt`, redondeados hacia arriba (60 s
 *  antes del cierre es 60, y 0 recien al cerrar). Se calcula con la hora
 *  real y se vuelve a mirar en cada cambio de segundo, no cada 1 s fijo:
 *  asi la cuenta no se atrasa ni saltea numeros. */
function useSecondsLeft(closesAt: number): number {
  const subscribe = useCallback(
    (onChange: () => void) => {
      let timer: ReturnType<typeof setTimeout>;
      const schedule = () => {
        const remaining = closesAt - Date.now();
        const delay = remaining > 0 ? remaining % 1_000 || 1_000 : 1_000;
        timer = setTimeout(() => {
          onChange();
          schedule();
        }, delay);
      };
      schedule();
      return () => clearTimeout(timer);
    },
    [closesAt],
  );
  return useSyncExternalStore(subscribe, () => secondsUntil(closesAt));
}

function secondsUntil(at: number): number {
  return Math.max(0, Math.ceil((at - Date.now()) / 1_000));
}

/** Segundos como m:ss: 60 es "1:00". */
function formatCountdown(seconds: number): string {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}
