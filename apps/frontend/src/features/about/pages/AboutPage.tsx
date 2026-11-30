// "Conozca el RA-0": presentacion del reactor, ficha tecnica y lineas de uso
// didactico. Puerto de About.jsx del prototipo. Los datos tecnicos, las
// lineas didacticas y la foto esperan validacion o permiso del RA-0: mientras
// tanto se ven como pendientes (ver ../content/ra0.ts y content/photos).
import { useTranslation } from "react-i18next";
import { Photo } from "@/components/ui/Photo";
import { RA0_PHOTOS } from "@/content/photos";
import { RA0_FACTS, RA0_TEACHING_LINES } from "../content/ra0";

const kickerClass = "font-mono text-[11px] uppercase tracking-widest text-muted";

export function AboutPage() {
  const { t } = useTranslation("about");
  const factsPending = RA0_FACTS.some((fact) => !fact.validated);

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
            <p className="text-[14px] leading-relaxed text-[var(--label)] mb-3">
              {t("intro.reactor")}
            </p>
            <p className="text-[14px] leading-relaxed text-[var(--label)]">{t("intro.system")}</p>
          </section>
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
                  <dt className="text-[12px] text-muted">{t(`facts.items.${fact.id}.label`)}</dt>
                  {fact.validated ? (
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

          <section className="card card-pad" data-section="teaching">
            <h3 className={kickerClass + " mb-3"}>{t("teaching.title")}</h3>
            {RA0_TEACHING_LINES.length > 0 ? (
              <ul className="text-[13px] text-[var(--label)] space-y-2 list-disc pl-5">
                {RA0_TEACHING_LINES.map((id) => (
                  <li key={id}>{t(`teaching.lines.${id}`)}</li>
                ))}
              </ul>
            ) : (
              <p className="text-[13px] text-muted italic" data-pending="true">
                {t("teaching.pending")}
              </p>
            )}
          </section>
        </aside>
      </div>
    </div>
  );
}
