// Muestra una seccion del instructivo escrita en Markdown. `skipHtml` descarta
// el HTML incrustado en los .md (sin el, react-markdown lo muestra como texto):
// asi los comentarios <!-- --> quedan como notas para quien edita y no llegan
// a la pantalla, y el contenido se limita a Markdown, que pandoc tambien
// entiende para el manual PDF.
import Markdown, { defaultUrlTransform, type UrlTransform } from "react-markdown";
import { resolveHelpImage } from "../services/helpContent";

// Las imagenes del instructivo se pasan a la URL de Vite sin filtrar: son
// archivos del propio bundle y Vite puede incrustar las chicas como `data:`,
// que defaultUrlTransform descartaria. Todo lo demas pasa por el filtro por
// defecto de react-markdown.
const urlTransform: UrlTransform = (url, key) => {
  if (key === "src") {
    const image = resolveHelpImage(url);
    if (image !== undefined) return image;
  }
  return defaultUrlTransform(url);
};

export function HelpMarkdown({ markdown }: { markdown: string }) {
  return (
    <div className="prose-sse">
      <Markdown skipHtml urlTransform={urlTransform}>{markdown}</Markdown>
    </div>
  );
}
