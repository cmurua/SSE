#!/usr/bin/env bash
# Genera el manual de usuario en PDF (RF07, tareas 6.6 y 7.5), uno por idioma,
# a partir del mismo contenido que la pantalla de Ayuda:
# apps/frontend/src/content/help/<idioma>/*.md, en el orden de las pestanas
# (HELP_SECTIONS en helpContent.ts).
#
# Uso, desde cualquier carpeta del repo:
#   scripts/docs/build_manual.sh            # los tres idiomas
#   scripts/docs/build_manual.sh en         # solo uno
#
# Corre pandoc en un contenedor (infra/docker/manual.Dockerfile), asi que solo
# hace falta Docker. Deja cada PDF en
# apps/frontend/public/manual/manual-usuario-sse-<idioma>.pdf, y la pantalla
# de Ayuda ofrece el del idioma activo. Cuando volver a generarlo:
# docs/manual-usuario/README.md.
set -euo pipefail

ROOT="$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
IMAGE="sse-manual"
CONTENT_DIR="apps/frontend/src/content/help"
HELP_CONTENT_TS="apps/frontend/src/features/help/services/helpContent.ts"
OUTPUT_DIR="apps/frontend/public/manual"

LANGUAGES=("$@")
if [ "${#LANGUAGES[@]}" -eq 0 ]; then
  LANGUAGES=(es en pt)
fi

# Las secciones salen de helpContent.ts para que el PDF siga siempre el orden
# de la pantalla. Si se agrega una seccion alla, entra sola en el PDF.
mapfile -t SECTIONS < <(
  grep -o 'HELP_SECTIONS = \[[^]]*\]' "$ROOT/$HELP_CONTENT_TS" | grep -o '"[^"]*"' | tr -d '"'
)
if [ "${#SECTIONS[@]}" -eq 0 ]; then
  echo "No se encontro HELP_SECTIONS en $HELP_CONTENT_TS" >&2
  exit 1
fi

# Portada e indice en el idioma del manual. `lang` elige la separacion en
# silabas y los rotulos de LaTeX ("Capitulo", "Chapter", "Figura").
metadata() {
  case "$1" in
    es) TITLE="Manual de usuario"
        SUBTITLE="SSE · Sistema de Soporte a la Enseñanza · Reactor Nuclear RA-0"
        VERSION_LABEL="Versión del"
        TOC_TITLE="Índice"
        LANG_TAG="es-AR" ;;
    en) TITLE="User manual"
        SUBTITLE="SSE · Teaching Support System · RA-0 Nuclear Reactor"
        VERSION_LABEL="Version of"
        TOC_TITLE="Contents"
        LANG_TAG="en-US" ;;
    pt) TITLE="Manual do usuário"
        SUBTITLE="SSE · Sistema de Apoio ao Ensino · Reator Nuclear RA-0"
        VERSION_LABEL="Versão de"
        TOC_TITLE="Sumário"
        LANG_TAG="pt-BR" ;;
    *) echo "Idioma desconocido: $1 (es, en o pt)" >&2; exit 1 ;;
  esac
}

mkdir -p "$ROOT/$OUTPUT_DIR"
docker build --quiet --tag "$IMAGE" --file "$ROOT/infra/docker/manual.Dockerfile" "$ROOT/infra/docker" >/dev/null

for lang in "${LANGUAGES[@]}"; do
  metadata "$lang"
  HELP_DIR="$CONTENT_DIR/$lang"

  FILES=()
  for section in "${SECTIONS[@]}"; do
    if [ ! -f "$ROOT/$HELP_DIR/$section.md" ]; then
      echo "Falta $HELP_DIR/$section.md" >&2
      exit 1
    fi
    FILES+=("$section.md")
  done

  # Fecha de version: la del ultimo commit que toco el contenido de ese
  # idioma o las imagenes, para que regenerar sin cambios de el mismo PDF.
  VERSION_DATE="$(git -C "$ROOT" log -1 --format=%cs -- "$HELP_DIR" "$CONTENT_DIR/img")"
  VERSION_DATE="${VERSION_DATE:-$(date +%F)}"
  OUTPUT="$OUTPUT_DIR/manual-usuario-sse-$lang.pdf"

  # header-includes ensancha el numero de seccion en el indice (4.10,
  # 4.11...). Se trabaja desde la carpeta del idioma: las imagenes se
  # escriben como ../img/<archivo>, relativas al .md (ver
  # docs/manual-usuario/README.md).
  docker run --rm \
    --user "$(id -u):$(id -g)" \
    --volume "$ROOT:/data" \
    --workdir "/data/$HELP_DIR" \
    --env HOME=/tmp \
    "$IMAGE" \
    "${FILES[@]}" \
    --from markdown \
    --pdf-engine xelatex \
    --top-level-division chapter \
    --toc --toc-depth 2 \
    --number-sections \
    --metadata title="$TITLE" \
    --metadata subtitle="$SUBTITLE" \
    --metadata author="Universidad Nacional de Córdoba · FCEFyN" \
    --metadata date="$VERSION_LABEL $VERSION_DATE" \
    --metadata lang="$LANG_TAG" \
    --metadata toc-title="$TOC_TITLE" \
    --variable documentclass=report \
    --variable papersize=a4 \
    --variable geometry:margin=2.5cm \
    --variable colorlinks=true \
    --variable mainfont="DejaVu Serif" \
    --variable sansfont="DejaVu Sans" \
    --variable monofont="DejaVu Sans Mono" \
    --variable header-includes='\makeatletter\renewcommand*\l@section{\@dottedtocline{1}{1.5em}{2.8em}}\makeatother' \
    --output "/data/$OUTPUT"

  echo "Manual generado: $OUTPUT ($VERSION_DATE)"
done
