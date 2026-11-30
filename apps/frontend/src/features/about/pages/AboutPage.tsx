// "Conozca el RA-0": presentacion del reactor, ficha tecnica, mision, lineas
// de trabajo y servicios. Puerto de About.jsx del prototipo. Los datos y sus
// fuentes estan en ../content/ra0.ts; los textos, en about.json. La foto
// espera permiso del RA-0: mientras tanto se ve como pendiente (ver
// content/photos).
import { useTranslation } from "react-i18next";
import { Photo } from "@/components/ui/Photo";
import { RA0_PHOTOS } from "@/content/photos";
import { RA0_FACTS, RA0_SERVICES, RA0_SOURCES, RA0_WORK_LINES } from "../content/ra0";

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
  const factsPending = RA0_FACTS.some((fact) => !fact.confirmed);

  return (
    <div className="space-y-5">
      <div className="banner">{t("title")}</div>

      <div className="grid grid-cols-12 gap-5">
        <div className="col-span-12 lg:col-span-7 space-y-4">
          <Photo
            src={RA0_PHOTOS.controlRoom}
            alt={t("common:photos.controlRoom.alt")}
            caption={t("common:photos.controlRoom.caption")}
            className="h-[320px]"
          />

          <section className="card card-pad">
            <div className={kickerClass + " mb-2"}>{t("intro.kicker")}</div>
            <h2 className="text-[22px] font-semibold mb-3">{t("intro.heading")}</h2>
            <div className="text-[14px] leading-relaxed text-[var(--label)] space-y-3">
              <p>{t("intro.reactor")}</p>
              <p>{t("intro.core")}</p>
              <p>{t("intro.system")}</p>
            </div>
          </section>

          <section className="card card-pad" data-section="mission">
            <h3 className={kickerClass + " mb-3"}>{t("mission.title")}</h3>
            <p className={bodyClass}>{t("mission.text")}</p>
          </section>

          <ListCard
            section="work-lines"
            title={t("workLines.title")}
            items={RA0_WORK_LINES.map((id) => t(`workLines.items.${id}`))}
          />
        </div>

        <aside className="col-span-12 lg:col-span-5 space-y-4">
          <section className="card card-pad" data-section="facts">
            <h3 className={kickerClass + " mb-3"}>{t("facts.title")}</h3>
            <dl className="grid grid-cols-1 gap-2.5">
              {RA0_FACTS.map((fact) => (
                <div
                  key={fact.id}
                  data-fact={fact.id}
                  className="flex items-baseline justify-between gap-4 py-1.5 border-b border-line last:border-0"
                >
                  <dt className="text-[12px] text-muted shrink-0">
                    {t(`facts.items.${fact.id}.label`)}
                  </dt>
                  {fact.confirmed ? (
                    <dd className="text-[13px] font-medium text-right">
                      {t(`facts.items.${fact.id}.value`)}
                    </dd>
                  ) : (
                    <dd className="text-[13px] text-right text-muted italic" data-pending="true">
                      {t("facts.pending")}
                    </dd>
                  )}
                </div>
              ))}
            </dl>
            {factsPending && (
              <p className="mt-3 text-[12px] text-muted">{t("facts.pendingNote")}</p>
            )}
          </section>

          <ListCard
            section="services"
            title={t("services.title")}
            items={RA0_SERVICES.map((id) => t(`services.items.${id}`))}
          />

          <section className="card card-pad" data-section="equipment">
            <h3 className={kickerClass + " mb-3"}>{t("equipment.title")}</h3>
            <p className={bodyClass}>{t("equipment.text")}</p>
          </section>
        </aside>

        <section className="col-span-12 card card-pad" data-section="sources">
          <h3 className={kickerClass + " mb-3"}>{t("sources.title")}</h3>
          <ol className="text-[12px] text-muted space-y-1 list-decimal pl-5">
            {RA0_SOURCES.map((source) => (
              <li key={source.id} data-source={source.id}>
                {source.url ? (
                  <a
                    href={source.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="underline hover:text-[var(--ink)]"
                  >
                    {t(`sources.items.${source.id}`)}
                  </a>
                ) : (
                  t(`sources.items.${source.id}`)
                )}
              </li>
            ))}
          </ol>
        </section>
      </div>
    </div>
  );
}
