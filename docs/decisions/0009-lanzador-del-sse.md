# ADR 0009 — Lanzador del SSE

## Estado
Aceptado. Cierra la tarea 9.1 y es la base de las tareas 9.2 a 9.7
(Milestone 9).

## Contexto
Hoy, para levantar el SSE y simular una operacion hace falta una terminal,
Docker y varios pasos: crear los `.env`, construir las imagenes, levantar los
contenedores, aplicar las migraciones y publicar SERMO con
`scripts/mqtt/fpga.py`. `scripts/dev/up.sh` junta casi todo eso, pero sigue
siendo un comando de terminal, y la operacion simulada se arranca aparte con
`docker compose exec backend python /scripts/mqtt/fpga.py start`.

El SSE no lo van a probar solo los desarrolladores. Docentes y operadores
tienen que poder abrirlo para ver cada funcionalidad (login, tiempo real,
historicos, ayuda) sin saber que es Docker ni Compose.

Hay dos detalles del repo que pesan en las decisiones:

- **El proyecto de Compose sale del `.env`.** `docker-compose.yml` no tiene
  `name:`; el nombre `sse-ra0` lo da `COMPOSE_PROJECT_NAME` en el `.env` de
  la raiz. Sin `.env` el proyecto se llamaria como la carpeta del repo.
- **Sin `.env`, `docker compose ps` falla.** El archivo exige variables con
  `${VAR:?...}` y Compose las resuelve en cualquier comando, incluido `ps`:

  ```
  error while interpolating services.db.environment.POSTGRES_USER: required variable POSTGRES_USER is missing a value
  ```

  Es justo lo que pasa en un clon recien hecho, el primer arranque de un
  docente.

## Decision

### Quien lo usa y que hace
Un acceso directo de Linux que abre una ventana para **levantar el SSE si
esta abajo y bajarlo si esta levantado**, ver como esta cada servicio y
abrirlo en el navegador. Lo usan docentes, operadores y el equipo. En el
perfil de desarrollo, ademas, enciende y apaga un **reactor simulado** para
generar operaciones y ver el tiempo real.

### Tecnologia
- **Solo Linux.** Es donde corre el SSE y donde trabaja el equipo.
- **Python 3 (3.10 o mas) con tkinter, solo la libreria estandar.** Python
  ya esta en cualquier distribucion de escritorio; tkinter es la unica
  interfaz grafica que viene con el. Sin dependencias no hay entorno virtual
  ni `pip install` que explicarle a un docente. En Ubuntu tkinter es un
  paquete aparte (`python3-tk`): lo revisa el instalador (`install.sh`). Se
  pide 3.10 para cubrir Ubuntu 22.04.
- Sin `aiomqtt` ni otro cliente MQTT, **el lanzador no habla con el broker**:
  todo lo que pasa por MQTT lo hace a traves de los contenedores (ver
  "Reactor simulado"). Para las pocas requests HTTP que necesita alcanza
  `urllib`.

### Estructura
El codigo vive en `scripts/launcher/` (paquete `sse_launcher`). Tiene un
**nucleo sin interfaz**: perfiles, requisitos, estado, levantar, bajar y el
reactor simulado. Lo usan:

- la ventana (tkinter);
- la linea de comandos (`python3 -m sse_launcher status|up|down|fpga`);
- `scripts/dev/up.sh`, que pasa a delegar en el nucleo (tarea 9.3). Asi hay
  una sola forma de levantar el stack, y lo que se prueba desde la terminal
  es lo mismo que hace la ventana.

Los comandos se ejecutan detras de una interfaz, para testear el nucleo sin
Docker, siempre desde la raiz del repo y con los argumentos como lista,
nunca a traves de un shell.

### Perfiles
Un perfil dice que stack se levanta:

| Perfil | Archivo | Proyecto | URL | FPGA simulada |
|---|---|---|---|---|
| Desarrollo | `docker-compose.yml` | `sse-ra0` | `http://localhost:<FRONTEND_PORT>` | Si |

- **Hoy solo existe "desarrollo"**: el stack completo con el CAS simulado,
  lo necesario para probar cada funcionalidad.
- **"Produccion" se suma cuando existan las imagenes de produccion**
  (Evoluciones futuras en `overview.md`). Nunca tiene FPGA simulada: ahi la
  senal SERMO la publica la FPGA real, y un boton que la imitara podria abrir
  o cerrar operaciones que no existieron.
- **El despliegue de prueba** (`docker-compose.deploy.yml`, proyecto
  `sse-ra0-deploy`, tarea 1.14) no es el perfil de produccion: usa las
  imagenes de desarrollo detras de nginx. El lanzador no lo maneja.

**El perfil fija el proyecto de Compose.** Todo comando de Compose del
lanzador lleva `-p <proyecto> -f <archivo>`, y no depende de
`COMPOSE_PROJECT_NAME`. Para resolver las variables usa el `.env` de la raiz
y, si todavia no existe, el `.env.example` (`--env-file`). Asi el estado se
puede consultar desde un clon recien hecho, antes del primer "Levantar", y
la respuesta es "Abajo" en lugar de un error de interpolacion. Consultar el
estado nunca crea ni modifica un `.env`: eso lo hace solo "Levantar".

### Estado
**El estado se consulta cada vez, nunca se guarda en un archivo propio.**
Sale de:

- `docker compose ps --all --format json`: que servicios corren y como esta
  su healthcheck;
- una request HTTP al frontend, para confirmar que el SSE ya responde antes
  de decir "Levantado" (el frontend no tiene healthcheck);
- el mensaje SERMO retenido en el broker, para el reactor simulado.

Al no tener estado propio, la ventana muestra siempre lo mismo que la
terminal: si alguien baja el stack o publica SERMO con `fpga.py`, la ventana
lo refleja en el siguiente refresco (tarea 9.4).

### Levantar y bajar
- **Levantar** hace los pasos de `up.sh`: requisitos, `.env`, imagenes solo
  si cambiaron, `node_modules`, espera y migraciones. Es idempotente: con el
  stack parcial completa lo que falta. La reconstruccion forzada queda solo
  en la linea de comandos (`up --build`).
- **Bajar es `docker compose down`**, sin `-v`, `--volumes` ni `--rmi`.
  **Nunca borra volumenes, imagenes ni datos**: las operaciones, las
  muestras y el mensaje SERMO retenido (volumen `sse_mosquitto_data`)
  sobreviven.
- **Cerrar la ventana no toca el stack ni el reactor simulado.** Si hay una
  operacion en curso, pide confirmacion y avisa que "Levantar" completa lo
  que haya quedado a medias.

### Docker apagado
Si el daemon no responde, el lanzador **lo arranca**:

- con `pkexec systemctl start docker` (Docker Engine), que pide la
  contrasena en una ventana del sistema;
- o con `systemctl --user start docker-desktop` si esa unidad existe (Docker
  Desktop), que no pide contrasena.

Espera hasta 60 s a que responda. Si se cancela la contrasena, el mensaje lo
dice.

El lanzador **no agrega al usuario al grupo `docker`**: requiere `sudo` y
volver a iniciar sesion, y es un permiso equivalente a root que tiene que
dar quien administra la maquina a sabiendas. Lo indica el instalador
(`install.sh`), con el comando exacto, y la ventana lo explica si falta. El grupo solo
hace falta con Docker Engine: Docker Desktop usa un socket propio de cada
usuario.

### Instalacion
`scripts/launcher/install.sh` instala el acceso directo **para el usuario
que lo corre, sin `sudo`** (se niega a correr como root): el SSE aparece en
el menu de aplicaciones y se abre con un clic, sin terminal.

- **Genera `~/.local/share/applications/sse-ra0.desktop`** desde
  `sse-ra0.desktop.in`, con `Terminal=false`, las categorias
  `Education;Science;` y `StartupWMClass=Sse-ra0`, la clase que Tk le da a
  la ventana (`WINDOW_CLASS` en `app.py`), para que el dock la agrupe con su
  icono. Respeta `XDG_DATA_HOME`.
- **El `Exec` lleva la ruta absoluta del Python que reviso y la del repo**:
  `"<python3>" "<repo>/scripts/launcher/sse-launcher"`. Asi la ventana se
  abre con el mismo Python que paso la revision, aunque el `PATH` de la
  sesion grafica sea otro que el de la terminal. Las rutas van entre
  comillas y con los escapes de la especificacion de los `.desktop`: un repo
  en una carpeta con espacios, `$` o `%` funciona.
- **Copia el icono** (`icon.svg`, propio del SSE) a
  `~/.local/share/icons/hicolor/scalable/apps/sse-ra0.svg`.
- **Con `--escritorio`** copia el acceso directo a la carpeta del Escritorio
  (`xdg-user-dir DESKTOP`), lo hace ejecutable y lo marca como confiable con
  `gio set ... metadata::trusted true`: GNOME abre un `.desktop` del
  Escritorio solo asi. Si no puede marcarlo, dice como permitirlo a mano.
- **Es idempotente**: volver a correrlo regenera el acceso directo con la
  ruta actual del repo, tambien el del Escritorio si ya estaba, aunque no se
  pase `--escritorio`. Asi, si se mueve el repo, alcanza con volver a
  correrlo.
- **`--desinstalar`** quita el acceso directo (del menu y del Escritorio) y
  el icono. No revisa requisitos ni toca el stack ni sus datos.
- **Solo pisa o borra archivos que genero el**: la primera linea del
  `.desktop` lleva la marca `# Generado por scripts/launcher/install.sh`. Un
  `sse-ra0.desktop` ajeno en el Escritorio o en el menu queda como esta.

Antes de instalar revisa los requisitos y, si falta algo, dice el comando
exacto para resolverlo:

| Requisito | Si falta | Instala igual |
|---|---|---|
| Python 3.10 o mas | `sudo apt install python3 python3-tk` | No |
| tkinter | `sudo apt install python3-tk` | No |
| Docker | `sudo apt install docker.io docker-compose-v2` y el grupo | Si |
| Docker Compose v2 | `sudo apt install docker-compose-v2` | Si |
| Grupo `docker` | `sudo usermod -aG docker <usuario>` y volver a entrar | Si |

**Sin Python 3.10 o sin tkinter no instala**: con `Terminal=false` la
ventana no podria abrirse y el error no lo veria nadie. **Sin Docker,
Compose o el grupo instala igual y avisa**: la ventana se abre, explica lo
que falta y vuelve a revisarlo en cada refresco. No revisa que el daemon
este andando: si esta apagado, el lanzador lo arranca (ver "Docker
apagado"). El grupo solo se pide si existe: sin grupo `docker` (Docker
Desktop) no hace falta.

### Reactor simulado
Solo en perfiles con FPGA simulada (hoy, desarrollo):

- **Encender y apagar usan `scripts/mqtt/fpga.py` tal cual**, con
  `docker compose exec -T backend python /scripts/mqtt/fpga.py start|stop`.
  `fpga.py` importa `app` y `aiomqtt`, asi que corre dentro del contenedor
  `backend`; el lanzador no copia su logica. El camino es el mismo que se
  prueba hoy: el backend abre la operacion al recibir SERMO (ADR 0004).
- **Despues de publicar, espera a que el backend abra o cierre la
  operacion**, consultando `fpga.py status` (hasta 30 s). Asi el progreso
  dice si de verdad paso, y "Apagar y bajar" no baja el SSE con la operacion
  todavia abierta: al volver a levantar, el backend la cerraria con la hora
  de ese momento y su duracion quedaria mal.
- **El estado se lee del broker**, con `mosquitto_sub` dentro del contenedor
  `mqtt`, en el topico `MQTT_TOPIC_SERMO` (por defecto `ra0/sermo`). No se
  usa `fpga.py status` porque tambien consulta la base y es mas lento, y el
  estado se refresca seguido.
- **La ventana lo presenta como una simulacion**: el SSE no controla el
  reactor, solo lo observa. La seccion lo dice a la vista para que nadie
  crea que esta encendiendo el RA-0.
- Bajar con el reactor simulado encendido pide confirmacion: "Apagar y
  bajar" (la opcion por defecto), "Bajar sin apagar" o "Cancelar". Si se
  baja sin apagarlo, el retenido queda en el broker y al volver a levantar
  el SSE sigue registrando: cierra la operacion que quedo abierta, con la
  hora en que arranca, y abre una nueva. Es lo mismo que pasa si se reinicia
  el servidor durante un ensayo real (ADR 0004).

### Textos
**Solo en espanol**, a diferencia de la interfaz del SSE (ADR 0008). El
lanzador lo usan quienes instalan y prueban el SSE en la facultad, no los
visitantes, y traducirlo sumaria un mecanismo de i18n propio (el del
frontend es de TypeScript) para un publico que habla espanol.

Los mensajes estan escritos para alguien que no sabe de Docker ("El puerto
5173 esta ocupado por otro programa: cambie `FRONTEND_PORT` en el `.env`"),
con el detalle tecnico (comando, salida, codigo de error) aparte, en un
"Ver detalle" desplegable.

### Fuera de alcance
- Ver los logs de los contenedores. El "Ver detalle" muestra la salida de
  los comandos que ejecuto el lanzador, no `docker compose logs`.
- Reconstruir las imagenes a la fuerza desde la ventana (queda
  `python3 -m sse_launcher up --build`).
- Windows y macOS. `scripts/dev/up.ps1` y `down.ps1` siguen como estan y no
  forman parte del lanzador.
- El perfil de produccion, hasta que existan sus imagenes.
- El despliegue de prueba (`docker-compose.deploy.yml`).

## Consecuencias
- Cualquiera con Docker instalado (en el grupo `docker`, si es Docker
  Engine) puede levantar el SSE, probarlo y simular una operacion con un
  clic, sin terminal.
- `up.sh` y el lanzador comparten la logica: un cambio en como se levanta
  el stack se hace una sola vez, en `scripts/launcher/`, en Python.
- Si alguien cambia `COMPOSE_PROJECT_NAME` en su `.env`, `docker compose`
  desde la terminal y el lanzador ven stacks distintos. El valor esperado es
  el del `.env.example` (`sse-ra0`).
- Sumar el perfil de produccion es agregar un perfil sin FPGA simulada; la
  ventana oculta esa seccion sola.
- El lanzador no puede saber si el reactor real esta operando: solo lee el
  SERMO del broker del stack que levanto.
