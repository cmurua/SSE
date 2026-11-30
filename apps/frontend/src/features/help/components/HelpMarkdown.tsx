// Muestra una seccion del instructivo escrita en Markdown. `skipHtml` descarta
// el HTML incrustado en los .md (sin el, react-markdown lo muestra como texto):
// asi los comentarios <!-- --> quedan como notas para quien edita y no llegan
// a la pantalla, y el contenido se limita a Markdown, que pandoc tambien
// entiende para el manual PDF.
import Markdown, { defaultUrlTransform, type Components, type UrlTransform } from "react-markdown";
import { resolveHelpImage } from "../services/helpContent";
import { remarkGlossary } from "../services/remarkGlossary";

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

// En la pantalla de Ayuda el titulo `#` ya se ve en la pestana (como en
// Help.jsx, donde el panel no repetia el titulo). Queda oculto a la vista pero
// no a los lectores de pantalla, que lo usan para navegar por titulos.
const HIDDEN_TITLE: Components = {
  h1: ({ children }) => <h1 className="sr-only">{children}</h1>,
};

const GLOSSARY_PLUGINS = [remarkGlossary];

export interface HelpMarkdownProps {
  markdown: string;
  /** Oculta a la vista el titulo `#` de la seccion. */
  hideTitle?: boolean;
  /** Muestra los terminos (`##` + definicion) en dos columnas. */
  glossary?: boolean;
}

export function HelpMarkdown({ markdown, hideTitle = false, glossary = false }: HelpMarkdownProps) {
  return (
    <div className="prose-sse">
      <Markdown
        skipHtml
        urlTransform={urlTransform}
        components={hideTitle ? HIDDEN_TITLE : undefined}
        remarkPlugins={glossary ? GLOSSARY_PLUGINS : undefined}
      >
        {markdown}
      </Markdown>
    </div>
  );
}
