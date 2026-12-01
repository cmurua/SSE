// Banderas del selector de idioma (tarea 7.2), portadas de Login.jsx del
// prototipo: Argentina para el espanol, Estados Unidos para el ingles y
// Brasil para el portugues. Son decorativas: el nombre del idioma lo da quien
// las usa (ver LanguageSelector), por eso van con aria-hidden.
import type { Language } from "@/i18n/languages";

export interface FlagProps {
  code: Language;
  className?: string;
}

export function Flag({ code, className = "" }: FlagProps) {
  return (
    <svg
      viewBox={VIEW_BOX[code]}
      preserveAspectRatio="none"
      className={"block " + className}
      aria-hidden="true"
      focusable="false"
      data-flag={code}
    >
      {code === "es" && <Argentina />}
      {code === "en" && <UnitedStates />}
      {code === "pt" && <Brazil />}
    </svg>
  );
}

const VIEW_BOX: Record<Language, string> = {
  es: "0 0 40 28",
  en: "0 0 70 37",
  pt: "0 0 70 49",
};

const SUN_RAYS = Array.from({ length: 16 }, (_, i) => (i * Math.PI) / 8);

function Argentina() {
  return (
    <>
      <rect width="40" height="28" fill="#74ACDF" />
      <rect y="9.33" width="40" height="9.33" fill="#FFFFFF" />
      <g transform="translate(20 14)" fill="#F6B40E" stroke="#85340A" strokeWidth="0.25">
        <circle r="2.6" />
        {SUN_RAYS.map((a, i) => (
          <circle key={i} cx={Math.cos(a) * 4} cy={Math.sin(a) * 4} r="0.65" />
        ))}
      </g>
    </>
  );
}

const STRIPE = 37 / 13;

function UnitedStates() {
  return (
    <>
      {Array.from({ length: 13 }, (_, i) => (
        <rect
          key={i}
          y={i * STRIPE}
          width="70"
          height={STRIPE}
          fill={i % 2 === 0 ? "#B22234" : "#FFFFFF"}
        />
      ))}
      <rect width="28" height={STRIPE * 7} fill="#3C3B6E" />
      {/* Campo de estrellas simplificado, como en el prototipo. */}
      {Array.from({ length: 5 }, (_, r) =>
        Array.from({ length: 6 }, (_, c) => (
          <circle key={`${r}-${c}`} cx={2.5 + c * 4.5} cy={2.5 + r * 4} r="0.9" fill="#FFFFFF" />
        )),
      )}
    </>
  );
}

function Brazil() {
  return (
    <>
      <rect width="70" height="49" fill="#009C3B" />
      <polygon points="35,5 65,24.5 35,44 5,24.5" fill="#FFDF00" />
      <circle cx="35" cy="24.5" r="9" fill="#002776" />
      <path d="M26,21 Q35,28 44,21" fill="none" stroke="#FFFFFF" strokeWidth="1.4" />
    </>
  );
}
