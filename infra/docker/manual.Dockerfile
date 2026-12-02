# Imagen para generar el manual de usuario en PDF (scripts/docs/build_manual.sh).
# pandoc/latex solo trae Latin Modern, que no tiene algunos simbolos del
# instructivo (▶, ≈, subindices); DejaVu los tiene. babel-spanish y
# babel-portuges son para `lang: es-AR` y `pt-BR` (guiones y rotulos como
# "Capítulo" o "Figura"); el ingles ya viene con babel.
FROM pandoc/latex:3.6
RUN apk add --no-cache font-dejavu fontconfig \
 && tlmgr install babel-spanish hyphen-spanish babel-portuges hyphen-portuguese \
 && fc-cache -f
