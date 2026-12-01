// Foto que llena su recuadro (object-cover), con un epigrafe opcional abajo a
// la izquierda sobre un degradado que lo hace legible. Las fotos estan en
// content/photos.

export interface PhotoProps {
  src: string;
  alt: string;
  caption?: string;
  /** Tamano y forma del recuadro (alto minimo, columnas, etc.). */
  className?: string;
}

export function Photo({ src, alt, caption, className = "" }: PhotoProps) {
  return (
    <figure className={"relative overflow-hidden rounded-xl border border-line " + className}>
      <img src={src} alt={alt} className="absolute inset-0 w-full h-full object-cover" />
      <div className="absolute inset-0 bg-gradient-to-t from-black/45 to-transparent pointer-events-none" />
      {caption && (
        <figcaption className="absolute bottom-2 left-3 font-mono text-[10px] uppercase tracking-wider text-white/85">
          {caption}
        </figcaption>
      )}
    </figure>
  );
}
