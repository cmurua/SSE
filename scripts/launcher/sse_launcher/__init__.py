"""Lanzador del SSE: levanta y baja el stack y muestra su estado.

Ver docs/decisions/0009-lanzador-del-sse.md. El paquete es un nucleo sin
interfaz (perfiles, requisitos, estado, levantar y bajar) que usan la linea
de comandos, scripts/dev/up.sh y, mas adelante, la ventana. Solo usa la
libreria estandar de Python 3.10.

    cd scripts/launcher && python3 -m sse_launcher status|up|down
"""
