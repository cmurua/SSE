// Plugin de remark para el glosario: agrupa cada termino (un titulo `##`) con
// su definicion (lo que sigue hasta el proximo `##`) en un
// <div class="help-term">, y todos los terminos en un <div class="help-glossary">,
// que el CSS muestra en dos columnas como en Help.jsx. Lo que esta antes del
// primer `##` (el titulo `#`) queda igual. El .md sigue siendo Markdown comun:
// la agrupacion es solo de la pantalla, el PDF (tarea 6.6) no la usa.
//
// mdast-util-to-hast convierte un nodo de tipo desconocido con hijos en un
// <div>, y `data.hName`/`data.hProperties` fijan la etiqueta y los atributos.

interface MdNode {
  type: string;
  depth?: number;
  children?: MdNode[];
  data?: { hName?: string; hProperties?: Record<string, unknown> };
}

const isTerm = (node: MdNode) => node.type === "heading" && node.depth === 2;

const wrap = (className: string, children: MdNode[]): MdNode => ({
  type: "helpGlossaryGroup",
  data: { hName: "div", hProperties: { className: [className] } },
  children,
});

export function remarkGlossary() {
  return (tree: unknown) => {
    const root = tree as MdNode;
    const children = root.children ?? [];
    const first = children.findIndex(isTerm);
    if (first === -1) return;

    const terms: MdNode[] = [];
    for (const node of children.slice(first)) {
      if (isTerm(node)) terms.push(wrap("help-term", [node]));
      else terms[terms.length - 1].children!.push(node);
    }
    root.children = [...children.slice(0, first), wrap("help-glossary", terms)];
  };
}
