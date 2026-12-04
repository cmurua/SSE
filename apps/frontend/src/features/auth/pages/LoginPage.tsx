// Pantalla de login. Puerto de Login.jsx del prototipo (fondo verde con
// patron de plano, wordmark, tarjeta blanca y escudos), adaptado a CAS: en
// lugar de usuario y contrasena, un boton que lleva al Autenticador de la UNC.
//
// No hay pagina de callback: CAS vuelve a /api/v1/auth/validate, que atiende
// el backend, y el backend redirige a `?to=` o, si fallo, de vuelta aca con
// `?error=` (ver docs/decisions/0003-autenticacion-con-cas.md). Despues de un
// cierre por inactividad se vuelve con `?reason=idle` (ADR 0007).
import type { MouseEvent } from "react";
import { useTranslation } from "react-i18next";
import { Navigate, useSearchParams } from "react-router-dom";
import { IAlert, IHexagon } from "@/components/icons";
import { LanguageSelector } from "@/components/ui/LanguageSelector";
import { useAuth } from "../hooks/useAuth";
import { authApi } from "../services/authApi";
import { safeReturnPath, toLoginError, toLoginReason } from "../services/loginParams";

// Patron de plano del prototipo: dos puntos y una cuadricula de 40 px.
const BLUEPRINT_BACKGROUND = [
  "radial-gradient(circle at 20% 30%, #fff 0 1px, transparent 2px)",
  "radial-gradient(circle at 80% 70%, #fff 0 1px, transparent 2px)",
  "repeating-linear-gradient(0deg, transparent 0 39px, rgba(255,255,255,.4) 39px 40px)",
  "repeating-linear-gradient(90deg, transparent 0 39px, rgba(255,255,255,.4) 39px 40px)",
].join(", ");

const SUBMIT_CLASS = "btn-dark block w-full mt-5 !py-3 !rounded-lg !text-sm text-center";

export function LoginPage() {
  const { t } = useTranslation(["auth", "common"]);
  const { status, error, login } = useAuth();
  const [params] = useSearchParams();

  const returnTo = safeReturnPath(params.get("to"));
  // Con sesion no hay nada que hacer aca: se va adonde se iba a volver
  // despues de ingresar (p. ej. un link a /login?to=/realtime de otra
  // pestana que ya ingreso).
  if (status === "authenticated") return <Navigate to={returnTo} replace />;

  const loginError = toLoginError(params.get("error"));
  const loginReason = toLoginReason(params.get("reason"));
  // Los motivos de la URL primero: explican por que se volvio al login. Si
  // no hay, el de AuthProvider (no se pudo preguntar por la sesion).
  const message = loginError
    ? t(`login.errors.${loginError}`)
    : loginReason
      ? t(`login.reasons.${loginReason}`)
      : error
        ? t("sessionCheckFailed")
        : null;

  // Es un link con la URL real (se ve al pasar el mouse y no depende del
  // clic), pero navega con login(): marca la pagina como saliendo, igual que
  // cualquier otra ida al backend (ver services/api/session.ts). Con Ctrl,
  // Cmd, Shift o Alt se deja hacer al navegador (abrir en otra pestana,
  // etc.), como con cualquier link: esta pagina no se va.
  const onSubmit = (event: MouseEvent<HTMLAnchorElement>) => {
    if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) {
      return;
    }
    event.preventDefault();
    login(returnTo);
  };

  return (
    <div className="min-h-screen w-full flex flex-col bg-green-deep text-white relative overflow-hidden">
      <div
        aria-hidden="true"
        className="absolute inset-0 opacity-[0.06] pointer-events-none"
        style={{ backgroundImage: BLUEPRINT_BACKGROUND }}
      />

      <div className="absolute top-5 right-6 z-10">
        <LanguageSelector variant="flags" showLabel />
      </div>

      <main className="flex-1 flex flex-col items-center justify-center px-6 py-12 relative">
        <div className="flex items-end gap-5 mb-10">
          <div className="text-white leading-none font-bold tracking-tight text-[64px]">
            {t("common:appName")}
          </div>
          {/* Angosto para que el nombre largo quede en tres lineas, como en el
              prototipo, sin partirlo a mano en cada idioma. */}
          <div className="border-l border-white/30 pl-5 pb-1 w-[9rem] box-content text-[11px] leading-[1.35] tracking-[0.18em] text-white/60 font-medium uppercase">
            {t("common:appLong")}
          </div>
        </div>

        <section
          aria-labelledby="login-title"
          className="w-full max-w-[420px] bg-surface text-[var(--ink)] rounded-xl shadow-lg p-7"
        >
          <h1 id="login-title" className="mb-1 text-[15px] font-semibold">
            {t("login.title")}
          </h1>
          <p className="mb-5 text-xs text-muted">{t("login.subtitle")}</p>

          {message && (
            <div
              role="alert"
              className="mb-1 flex items-start gap-2 px-3 py-2 rounded-lg bg-bad-soft text-bad text-xs"
            >
              <IAlert size={14} className="mt-0.5 shrink-0" />
              <span>{message}</span>
            </div>
          )}

          {status === "loading" ? (
            <button type="button" disabled className={SUBMIT_CLASS}>
              {t("checkingSession")}
            </button>
          ) : (
            <a href={authApi.loginUrl(returnTo)} onClick={onSubmit} className={SUBMIT_CLASS}>
              {t("login.submit")}
            </a>
          )}

          <p className="mt-3 text-[11px] text-muted text-center">{t("login.hint")}</p>
        </section>

        {/* En pantallas angostas, uno debajo del otro y sin separadores. */}
        <div className="mt-12 flex flex-col sm:flex-row items-start sm:items-center gap-5 sm:gap-7 text-white/85">
          <Crest label="UNC" subtitle={t("common:institution")} />
          <span aria-hidden="true" className="hidden sm:block w-px h-10 bg-white/15" />
          <Crest label="FCEFyN" subtitle={t("common:faculty")} mono />
          <span aria-hidden="true" className="hidden sm:block w-px h-10 bg-white/15" />
          <Crest label="RA-0" subtitle={t("login.reactor")} mono />
        </div>
        <p className="mt-6 text-[11px] text-white/40 text-center">{t("login.secure")}</p>
      </main>
    </div>
  );
}

function Crest({ label, subtitle, mono = false }: { label: string; subtitle: string; mono?: boolean }) {
  return (
    <div className="flex items-center gap-3">
      <div className="w-9 h-9 rounded-full border border-white/40 flex items-center justify-center">
        <IHexagon size={18} />
      </div>
      <div>
        <div className={"text-sm font-semibold leading-tight" + (mono ? " font-mono" : "")}>{label}</div>
        <div className="text-[10px] text-white/55 leading-tight max-w-[120px]">{subtitle}</div>
      </div>
    </div>
  );
}
