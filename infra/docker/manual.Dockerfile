# Imagen para generar el manual de usuario en PDF (scripts/docs/build_manual.sh).
# pandoc/latex solo trae Latin Modern, que no tiene algunos simbolos del
# instructivo (▶, ≈, subindices); DejaVu los tiene. babel-spanish es para
# `lang: es-AR` (guiones, "Capítulo", "Índice", "Figura").
FROM pandoc/latex:3.6
RUN apk add --no-cache font-dejavu fontconfig \
 && tlmgr install babel-spanish hyphen-spanish \
 && fc-cache -f
