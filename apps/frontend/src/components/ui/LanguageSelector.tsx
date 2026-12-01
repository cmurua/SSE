// Selector de idioma (RF09, tarea 7.2; ADR 0008). Elegir un idioma llama a
// setLanguage(): la pantalla cambia en el acto, sin recargar, y la eleccion
// queda en localStorage, asi sobrevive a un F5 y al viaje de ida y vuelta al
// login de CAS.
//
// Dos variantes, las dos pensadas para el fondo verde oscuro:
// - "menu": un boton con la bandera y el codigo del idioma activo que abre un
//   menu con los tres. Es la del encabezado, donde no hay lugar para mas.
// - "flags": las tres banderas a la vista, como en Login.jsx del prototipo.
//   Es la de la pantalla de login (tarea 1.12).
//
// El nombre de cada idioma va siempre en ese idioma ("Português", nunca
// "Portugués") y con su atributo `lang`, para que lo reconozca quien no
// entiende el idioma actual y el lector de pantalla lo pronuncie bien.
import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import { useTranslation } from "react-i18next";
import { setLanguage } from "@/i18n";
import {
  DEFAULT_LANGUAGE,
  LANGUAGES,
  LANGUAGE_NAMES,
  toLanguage,
  type Language,
} from "@/i18n/languages";
import { ICheck, IChevronD } from "@/components/icons";
import { Flag } from "./Flag";
import { MENU_OPEN_KEYS, menuKeyTarget } from "./languageMenu";

export interface LanguageSelectorProps {
  variant: "menu" | "flags";
  /** Solo "flags": muestra la palabra "Idioma" antes de las banderas. */
  showLabel?: boolean;
  /** Solo "menu": arranca con el menu abierto. Sirve para los tests, que
   *  renderizan a HTML sin poder hacer clic. */
  defaultOpen?: boolean;
}

export function LanguageSelector({ variant, showLabel = false, defaultOpen = false }: LanguageSelectorProps) {
  const { i18n } = useTranslation("common");
  const current = toLanguage(i18n.resolvedLanguage ?? i18n.language) ?? DEFAULT_LANGUAGE;
  const select = (language: Language) => void setLanguage(language);

  return variant === "menu" ? (
    <LanguageMenu current={current} onSelect={select} defaultOpen={defaultOpen} />
  ) : (
    <LanguageFlags current={current} onSelect={select} showLabel={showLabel} />
  );
}

interface VariantProps {
  current: Language;
  onSelect: (language: Language) => void;
}

const flagFrame = "w-6 h-4 rounded-[2px] overflow-hidden ring-1 ring-white/30 shrink-0";

function LanguageMenu({ current, onSelect, defaultOpen }: VariantProps & { defaultOpen: boolean }) {
  const { t } = useTranslation("common");
  const menuId = useId();
  const currentIndex = LANGUAGES.indexOf(current);
  const [open, setOpen] = useState(defaultOpen);
  const [active, setActive] = useState(currentIndex);
  const rootRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const itemRefs = useRef<(HTMLButtonElement | null)[]>([]);

  const openMenu = () => {
    setActive(currentIndex);
    setOpen(true);
  };

  const close = (returnFocus: boolean) => {
    setOpen(false);
    if (returnFocus) buttonRef.current?.focus();
  };

  // Con el menu abierto, el foco esta en la opcion activa.
  useEffect(() => {
    if (open) itemRefs.current[active]?.focus();
  }, [open, active]);

  // Un clic fuera del selector cierra el menu.
  useEffect(() => {
    if (!open) return;
    const onPointerDown = (event: PointerEvent) => {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [open]);

  const onButtonKeyDown = (event: KeyboardEvent<HTMLButtonElement>) => {
    if (MENU_OPEN_KEYS.includes(event.key)) {
      event.preventDefault();
      openMenu();
    }
  };

  const onMenuKeyDown = (event: KeyboardEvent<HTMLUListElement>) => {
    if (event.key === "Escape") {
      event.preventDefault();
      close(true);
      return;
    }
    // Tab sale del menu y el foco sigue su camino normal.
    if (event.key === "Tab") {
      setOpen(false);
      return;
    }
    const target = menuKeyTarget(event.key, active, LANGUAGES.length);
    if (target !== null) {
      event.preventDefault();
      setActive(target);
    }
  };

  const choose = (language: Language) => {
    onSelect(language);
    close(true);
  };

  return (
    <div ref={rootRef} className="relative" data-language-selector="menu">
      <button
        ref={buttonRef}
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        aria-label={t("language.current", {
          name: LANGUAGE_NAMES[current],
          code: current.toUpperCase(),
        })}
        title={LANGUAGE_NAMES[current]}
        onClick={() => (open ? close(false) : openMenu())}
        onKeyDown={onButtonKeyDown}
        className="flex items-center gap-1.5 text-[12px] font-mono uppercase text-white/85 hover:text-white"
      >
        <Flag code={current} className={flagFrame} />
        <span>{current}</span>
        <IChevronD size={14} />
      </button>

      {open && (
        <ul
          id={menuId}
          role="menu"
          aria-label={t("language.label")}
          onKeyDown={onMenuKeyDown}
          className="absolute right-0 top-full mt-2 z-50 min-w-[170px] py-1 rounded-md border border-line bg-surface text-[var(--ink)] shadow-lg"
        >
          {LANGUAGES.map((language, index) => {
            const selected = language === current;
            return (
              <li key={language} role="none">
                <button
                  ref={(element) => {
                    itemRefs.current[index] = element;
                  }}
                  type="button"
                  role="menuitemradio"
                  aria-checked={selected}
                  tabIndex={index === active ? 0 : -1}
                  lang={language}
                  onClick={() => choose(language)}
                  className="w-full flex items-center gap-2.5 px-3 py-2 text-[13px] text-left outline-none hover:bg-surface-hover focus:bg-surface-hover"
                >
                  <Flag code={language} className="w-6 h-4 rounded-[2px] ring-1 ring-black/10 shrink-0" />
                  <span className={"flex-1" + (selected ? " font-semibold" : "")}>
                    {LANGUAGE_NAMES[language]}
                  </span>
                  {selected && <ICheck size={14} />}
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

function LanguageFlags({ current, onSelect, showLabel }: VariantProps & { showLabel: boolean }) {
  const { t } = useTranslation("common");

  return (
    <div
      role="group"
      aria-label={t("language.label")}
      className="flex items-center gap-3"
      data-language-selector="flags"
    >
      {showLabel && (
        <span aria-hidden="true" className="text-[11px] uppercase tracking-widest text-white/55 font-mono mr-1">
          {t("language.label")}
        </span>
      )}
      {LANGUAGES.map((language) => {
        const selected = language === current;
        return (
          <button
            key={language}
            type="button"
            lang={language}
            aria-pressed={selected}
            title={LANGUAGE_NAMES[language]}
            onClick={() => onSelect(language)}
            className={
              "w-10 h-7 rounded-[3px] overflow-hidden ring-offset-2 ring-offset-[var(--green-900)] transition-all " +
              (selected
                ? "ring-2 ring-white scale-105"
                : "ring-1 ring-white/30 opacity-80 hover:ring-white/70 hover:opacity-100")
            }
          >
            <Flag code={language} className="w-full h-full" />
            <span className="sr-only">{LANGUAGE_NAMES[language]}</span>
          </button>
        );
      })}
    </div>
  );
}
