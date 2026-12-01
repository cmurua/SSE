// "Conozca el RA-0". Se lee de arriba hacia abajo:
//   1. la foto de la consola, el nombre del reactor y cuatro cifras clave;
//   2. que es, al lado de la ficha tecnica;
//   3. la historia, como linea de tiempo (horizontal en pantallas anchas,
//      vertical en el celular);
//   4. lo que se hace en el RA-0: mision (con el equipamiento), lineas de
//      trabajo y servicios a terceros;
//   5. la ubicacion: el mapa y la direccion.
// Los datos estan en ../content/ra0.ts, con la fuente de cada uno anotada
// (en la pantalla no se citan); los textos, en about.json.
import { useTranslation } from "react-i18next";
import { Photo } from "@/components/ui/Photo";
import { RA0_LOCATION_MAP, RA0_PHOTOS } from "@/content/photos";
import {
  RA0_FACTS,
  RA0_HIGHLIGHTS,
  RA0_HISTORY,
  RA0_SERVICES,
  RA0_WORK_LINES,
} from "../content/ra0";

const kickerClass = "font-mono text-[11px] uppercase tracking-widest text-muted";
const bodyClass = "text-[13px] leading-relaxed text-[var(--label)]";

interface ListCardProps {
  section: string;
  title: string;
  items: readonly string[];
}

function ListCard({ section, title, items }: ListCardProps) {
  return (
    <section className="card card-pad" data-section={section}>
      <h3 className={kickerClass + " mb-3"}>{title}</h3>
      <ul className={bodyClass + " space-y-2 list-disc pl-5"}>
        {items.map((text, i) => (
          <li key={i}>{text}</li>
        ))}
      </ul>
    </section>
  );
}

export function AboutPage() {
  const { t } = useTranslation("about");

  return (
    <div className="space-y-5">
      <div className="banner">{t("title")}</div>

      {/* 1. Foto, nombre y cifras clave, en una sola tarjeta */}
      <section className="card overflow-hidden" data-section="hero">
        <Photo
          src={RA0_PHOTOS.controlConsole}
          alt={t("common:photos.controlConsole.alt")}
          caption={t("common:photos.controlConsole.caption")}
          className="h-[220px] sm:h-[340px]"
          bare
        />
        <div className="card-pad">
          <div className={kickerClass + " mb-1"}>{t("hero.kicker")}</div>
          <h2 className="text-[24px] font-semibold leading-tight">{t("hero.heading")}</h2>
          <p className="text-[13px] text-muted mt-1">{t("hero.subtitle")}</p>
          <dl className="mt-5 grid grid-cols-2 lg:grid-cols-4 gap-3">
            {RA0_HIGHLIGHTS.map((id) => (
              <div
                key={id}
                data-highlight={id}
                className="rounded-lg border border-line px-4 py-3 flex flex-col-reverse gap-0.5"
              >
                <dt className="text-[11px] text-muted">{t(`highlights.${id}.label`)}</dt>
                <dd className="text-[18px] font-semibold leading-tight">
                  {t(`highlights.${id}.value`)}
                </dd>
              </div>
            ))}
          </dl>
        </div>
      </section>

      {/* 2. Que es | Ficha tecnica, del mismo ancho (y el mismo alto: la
          grilla estira las dos tarjetas) */}
      <div className="grid grid-cols-12 gap-5">
        <section className="col-span-12 lg:col-span-6 card card-pad" data-section="intro">
          <h3 className={kickerClass + " mb-3"}>{t("intro.title")}</h3>
          <div className="text-[14px] leading-relaxed text-[var(--label)] space-y-3">
            <p>{t("intro.reactor")}</p>
            <p>{t("intro.core")}</p>
            <p>{t("intro.system")}</p>
          </div>
        </section>

        <section className="col-span-12 lg:col-span-6 card card-pad" data-section="facts">
          <h3 className={kickerClass + " mb-3"}>{t("facts.title")}</h3>
          <dl className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-3">
            {RA0_FACTS.map((id) => (
              <div key={id} data-fact={id} className="border-b border-line pb-2">
                <dt className="text-[11px] text-muted">{t(`facts.items.${id}.label`)}</dt>
                <dd className="text-[13px] font-medium">{t(`facts.items.${id}.value`)}</dd>
              </div>
            ))}
          </dl>
        </section>
      </div>

      {/* 3. Historia */}
      <section className="card card-pad" data-section="history">
        <h3 className={kickerClass + " mb-5"}>{t("history.title")}</h3>
        <ol className="grid grid-cols-1 md:grid-cols-4 xl:grid-cols-7 gap-x-5 gap-y-6">
          {RA0_HISTORY.map((id) => (
            <li
              key={id}
              data-history={id}
              className="relative pl-5 border-l-2 border-line md:pl-0 md:pt-5 md:border-l-0 md:border-t-2"
            >
              <span
                aria-hidden="true"
                className="absolute -left-[6px] top-1 md:left-0 md:-top-[6px] w-2.5 h-2.5 rounded-full bg-[var(--green-700)]"
              />
              <div className="font-mono text-[13px] font-semibold text-[var(--ink)]">
                {t(`history.items.${id}.when`)}
              </div>
              <p className={bodyClass + " mt-1"}>{t(`history.items.${id}.text`)}</p>
            </li>
          ))}
        </ol>
      </section>

      {/* 4. Lo que se hace en el RA-0 */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <section className="card card-pad" data-section="mission">
          <h3 className={kickerClass + " mb-3"}>{t("mission.title")}</h3>
          <p className={bodyClass}>{t("mission.text")}</p>
          <h4 className={kickerClass + " mt-5 mb-2"}>{t("equipment.title")}</h4>
          <p className={bodyClass} data-section="equipment">
            {t("equipment.text")}
          </p>
        </section>
        <ListCard
          section="work-lines"
          title={t("workLines.title")}
          items={RA0_WORK_LINES.map((id) => t(`workLines.items.${id}`))}
        />
        <ListCard
          section="services"
          title={t("services.title")}
          items={RA0_SERVICES.map((id) => t(`services.items.${id}`))}
        />
      </div>


      {/* 5. Ubicacion */}
      <section className="card card-pad" data-section="location">
        <h3 className={kickerClass + " mb-4"}>{t("location.title")}</h3>
        <div className="grid grid-cols-1 md:grid-cols-12 gap-5 items-start">
          <figure className="md:col-span-8" data-location="map">
            <img
              src={RA0_LOCATION_MAP}
              alt={t("location.alt")}
              loading="lazy"
              className="w-full rounded-lg border border-line"
            />
            <figcaption className="mt-1.5 text-right text-[11px] text-muted">
              {t("location.attribution")}
            </figcaption>
          </figure>
          <address className="md:col-span-4 not-italic text-[14px] leading-relaxed text-[var(--label)]">
            <div className="font-semibold text-[var(--ink)]">{t("location.place")}</div>
            <div>{t("location.campus")}</div>
            <div>{t("location.street")}</div>
            <div>{t("location.city")}</div>
          </address>
        </div>
      </section>
    </div>
  );
}
