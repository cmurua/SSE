// Foto que llena su recuadro (object-cover), con un epigrafe opcional abajo a
// la izquierda. Sin `src` (foto todavia sin permiso para publicarse, ver
// content/photos) dibuja el recuadro gris del prototipo (.img-placeholder)
// con un aviso, del mismo tamano: cambiar el null por la foto no mueve nada.
import { useTranslation } from "react-i18next";

export interface PhotoProps {
  src: string | null;
  alt: string;
  caption?: string;
  /** Tamano y forma del recuadro (alto minimo, columnas, etc.). */
  className?: string;
}

export function Photo({ src, alt, caption, className = "" }: PhotoProps) {
  const { t } = useTranslation("common");

  return (
    <figure
      className={"relative overflow-hidden rounded-xl border border-line " + className}
      data-photo={src ? "ready" : "pending"}
    >
      {src ? (
        <>
          <img src={src} alt={alt} className="absolute inset-0 w-full h-full object-cover" />
          <div className="absolute inset-0 bg-gradient-to-t from-black/45 to-transparent pointer-events-none" />
        </>
      ) : (
        <div className="absolute inset-0 img-placeholder flex items-center justify-center p-4">
          <span className="font-mono text-[11px] text-muted text-center">
            {t("photos.pending")}
          </span>
        </div>
      )}
      {caption && (
        <figcaption
          className={
            "absolute bottom-2 left-3 font-mono text-[10px] uppercase tracking-wider " +
            (src ? "text-white/85" : "text-muted")
          }
        >
          {caption}
        </figcaption>
      )}
    </figure>
  );
}
