# Lanzador del SSE

Una ventana para **levantar el SSE si está abajo y bajarlo si está
levantado**, ver cómo está cada servicio y abrirlo en el navegador, sin usar
la terminal. En desarrollo, además, enciende y apaga un **reactor simulado**
para generar operaciones y ver el tiempo real.

Funciona solo en Linux. Las decisiones de diseño están en
[`docs/decisions/0009-lanzador-del-sse.md`](../../docs/decisions/0009-lanzador-del-sse.md).

- [Para quien lo instala](#para-quien-lo-instala)
- [Para quien lo usa](#para-quien-lo-usa)
- [Espacio en disco](#espacio-en-disco)
- [Para quien lo desarrolla](#para-quien-lo-desarrolla)

## Para quien lo instala

### Requisitos

| Requisito | Cómo instalarlo en Ubuntu | Sin él |
|---|---|---|
| Python 3.10 o más | `sudo apt install python3 python3-tk` | No se instala |
| tkinter | `sudo apt install python3-tk` | No se instala |
| Docker | `sudo apt install docker.io docker-compose-v2` | Se instala y la ventana avisa |
| Docker Compose v2 | `sudo apt install docker-compose-v2` | Se instala y la ventana avisa |
| Grupo `docker` | `sudo usermod -aG docker $USER`, cerrar la sesión y volver a entrar | Se instala y la ventana avisa |

En otras distribuciones, Docker se instala siguiendo
<https://docs.docker.com/engine/install/>.

**El grupo `docker` da un permiso equivalente a ser administrador de la
máquina.** Ni el lanzador ni el instalador lo agregan: lo tiene que dar, a
sabiendas, quien administra la máquina. Con Docker Desktop no hace falta.

Además hace falta una copia del repositorio del SSE. La primera vez que se
levanta, Docker descarga y construye las imágenes: necesita conexión a
internet y unos minutos.

### Instalar

Desde la carpeta del SSE, como su usuario (**sin `sudo`**):

```
scripts/launcher/install.sh                # en el menú de aplicaciones
scripts/launcher/install.sh --escritorio   # además, en el Escritorio
```

Antes de instalar revisa los requisitos y dice el comando exacto para lo que
falte. Después, el SSE aparece como **"SSE RA-0"** en el menú de
aplicaciones.

Con `--escritorio` lo marca como confiable para que GNOME lo abra. Si no
puede, el instalador lo avisa: haga clic derecho sobre el ícono del
Escritorio y elija "Permitir lanzar".

Si se mueve la carpeta del SSE, o se actualiza Python, vuelva a correr
`install.sh`: regenera el acceso directo con la ruta nueva, también el del
Escritorio si ya estaba.

También se puede abrir sin instalar nada: `scripts/launcher/sse-launcher`.

### Desinstalar

```
scripts/launcher/install.sh --desinstalar
```

Quita el acceso directo, del menú y del Escritorio, y el ícono. **No toca el
SSE ni sus datos**: si estaba levantado, sigue levantado.

## Para quien lo usa

### La ventana

Se abre desde el menú de aplicaciones ("SSE RA-0") o desde el Escritorio.
Tiene cuatro partes:

- **El estado general**, arriba, con un mensaje que dice qué hacer y los
  botones **Levantar**, **Bajar** y **Abrir SSE**.
- **Los servicios** que forman el SSE, cada uno con su estado.
- **El reactor simulado**, en desarrollo (ver
  [Simular una operación](#simular-una-operación)).
- **El avance** de lo que se está haciendo: cada paso con su marca y
  **"Ver detalle"**, que muestra los comandos que se ejecutaron y su salida.
  Hace falta para entender un error o para pedir ayuda.

El estado se consulta cada 5 segundos. Si alguien levanta o baja el SSE, o
enciende o apaga el reactor simulado desde la terminal, la ventana lo
muestra en el siguiente refresco.

Solo se puede abrir una ventana a la vez. Si ya hay una abierta, el
lanzador lo avisa: búsquela entre las ventanas abiertas.

**Cerrar la ventana no baja el SSE ni apaga el reactor simulado.** Si se
cierra mientras se está levantando o bajando, pide confirmación. El SSE
puede quedar a medias: la próxima vez, "Levantar" completa lo que falte.

**Bajar nunca borra datos.** Las operaciones, las muestras y la señal del
reactor simulado siguen ahí al volver a levantar.

### Estados del SSE

| Estado | Qué significa | Qué hacer |
|---|---|---|
| ○ Abajo | El SSE no está funcionando. | "Levantar". |
| ↻ Iniciando | Algunos servicios todavía están arrancando. | Esperar, o "Levantar", que espera a que terminen y completa lo que falte. |
| ✓ Levantado | El SSE está funcionando. | "Abrir SSE" lo abre en el navegador. |
| ◐ Parcial | Algunos servicios funcionan y otros no (por ejemplo, alguien detuvo uno desde la terminal). | "Levantar" completa lo que falta; "Bajar" detiene todo. |
| ✗ Con errores | Algún servicio falló. | "Levantar" lo vuelve a poner en marcha. Si se repite, "Ver detalle". |
| ✗ Docker no disponible | Falta Docker, Compose o el permiso para usarlo, o Docker está apagado. | Lo que diga el mensaje. Si solo está apagado, "Levantar" lo arranca. |
| ? No se pudo consultar | Docker responde, pero no se pudo leer el estado de los servicios. | "Levantar" vuelve a intentarlo. El error está en "Ver detalle". |

Cada servicio aparece como **Funcionando**, **Iniciando**, **Detenido**,
**Con errores** o **Sin datos** (mientras no se puede consultar). Los
servicios son la base de datos, el broker MQTT, el login simulado (CAS), el
servidor (backend) y la interfaz web (frontend).

### Levantar

"Levantar" hace todo lo necesario, en ocho pasos que se ven en el panel de
avance:

1. **Revisar los requisitos.** Si Docker está apagado, lo arranca. Con
   Docker Engine aparece una ventana del sistema que pide su contraseña.
2. **Preparar la configuración.** Crea los archivos `.env` que falten desde
   sus ejemplos y agrega a los existentes las variables nuevas. Nunca cambia
   un valor que ya está.
3. **Construir las imágenes**, solo si cambiaron sus dependencias. La
   primera vez tarda unos minutos.
4. **Levantar los contenedores.**
5. **Revisar las dependencias del frontend** y renovarlas si quedaron viejas.
6. **Esperar al servidor** (hasta 120 s).
7. **Aplicar las migraciones** de la base de datos.
8. **Esperar a la interfaz web** (hasta 120 s).

Con el SSE levantado, **"Abrir SSE"** lo abre en el navegador
(<http://localhost:5173>). Para entrar se usa el **login simulado**: "Ingresar
con cuenta UNC" lleva a una página donde se elige un usuario de prueba, sin
contraseña. Desde ahí se recorren el tiempo real, los históricos y la ayuda.

### Simular una operación

El SSE no controla el reactor: solo observa la señal SERMO, que dice si está
operando. En el RA-0 esa señal la publica la FPGA. En desarrollo, la sección
**"Reactor simulado"** la publica en su lugar, para registrar operaciones de
prueba. **No controla el reactor real**, y la sección lo dice a la vista.

Con el SSE levantado:

1. Opcional: escriba el **nombre del ensayo** y el **operador**.
2. **"Encender reactor".** El lanzador publica la señal de encendido y
   espera (hasta 30 s) a que el SSE abra la operación.
3. **"Ver tiempo real"** abre el gráfico en vivo
   (<http://localhost:5173/realtime>) con los datos de la operación.
4. **"Apagar reactor".** El lanzador publica la señal de apagado y espera a
   que el SSE cierre la operación. La operación queda en **Históricos**.

Estados del reactor simulado:

| Estado | Qué significa |
|---|---|
| ● Encendido | Hay una operación abierta: el SSE está registrando. Muestra el nombre del ensayo y el operador, si se escribieron. |
| ○ Apagado | No hay operación abierta. |
| ○ Sin señal | Nunca se publicó una señal en este SSE. "Encender reactor" la publica. |
| ? Desconocido | El SSE está abajo ("Se consulta con el SSE levantado"), o la señal no se pudo leer o interpretar. En ese caso, "Encender reactor" la reemplaza. |

Los botones del reactor se habilitan solo con el SSE levantado.

**Bajar con el reactor encendido** pide confirmación:

- **"Apagar y bajar"** (la opción por defecto): cierra la operación, que
  queda en Históricos, y después baja el SSE.
- **"Bajar sin apagar"**: la señal de encendido queda publicada. Al volver a
  levantar, el SSE sigue registrando: cierra la operación anterior con la
  hora en que se volvió a levantar y abre una nueva. Es lo mismo que pasa si
  el servidor se reinicia durante un ensayo real.
- **"Cancelar"**: no baja nada.

### Mensajes de error

Cada error dice en qué paso falló y por qué. "Ver detalle" muestra el
comando y su salida.

| Mensaje | Qué hacer |
|---|---|
| Docker no está instalado. | Instalarlo (ver [Requisitos](#requisitos)) y volver a abrir el lanzador. |
| Falta Docker Compose v2 (el comando `docker compose`). | `sudo apt install docker-compose-v2` (en otras distribuciones, `docker-compose-plugin`). |
| Docker está apagado. «Levantar» lo arranca; puede pedir la contraseña. | "Levantar" y escribir la contraseña en la ventana del sistema. |
| Se canceló el ingreso de la contraseña: Docker sigue apagado. | "Levantar" otra vez y escribir la contraseña. |
| No se pudo obtener permiso para arrancar Docker: la contraseña no fue correcta o su usuario no puede administrar la máquina. | Reintentar con la contraseña correcta, o pedirle a quien administre la máquina que arranque Docker (`sudo systemctl start docker`). |
| No se puede arrancar Docker desde el lanzador. | Falta `pkexec`. Arrancarlo desde una terminal con `sudo systemctl start docker` y volver a intentar. |
| Docker no respondió en 60 s. | Esperar un poco y volver a intentar. Si se repite, `systemctl status docker` muestra por qué no arranca. |
| Su usuario no tiene permiso para usar Docker. Quien administre la máquina tiene que agregarlo al grupo docker… | Quien administra la máquina corre el comando que muestra el mensaje. Después, cerrar la sesión y volver a entrar. |
| …Ya lo agregaron al grupo docker, pero el cambio se aplica recién al cerrar la sesión y volver a entrar. | Cerrar la sesión y volver a entrar. |
| A la copia del SSE le faltan archivos de configuración de ejemplo. | Volver a descargar el repositorio. |
| No se pudieron crear o completar los archivos de configuración (.env)… | Revisar que su usuario pueda escribir en la carpeta del SSE. |
| El puerto 5173 está ocupado por otro programa: cambie FRONTEND_PORT en el archivo .env de la carpeta del SSE. | Cerrar el otro programa, o cambiar en el `.env` de la carpeta del SSE la variable que nombra el mensaje. Si el mensaje pide cambiar también `CAS_URL` o `CAS_SERVICE_URL` en `apps/backend/.env`, cambiarlas con el mismo puerto. |
| Falló la construcción de las imágenes del SSE. | Revisar la conexión a internet y volver a intentar. |
| Los contenedores del SSE tardaron demasiado en levantar. | Volver a intentar. Si se repite, "Ver detalle". |
| *Servicio* no arrancó: no respondió a tiempo a su chequeo de salud. | "Levantar" otra vez. Si se repite, ver sus mensajes con `docker compose -p sse-ra0 logs <servicio>`. |
| El servidor (backend) no respondió en 120 s. / La interfaz web (frontend) no respondió en 120 s. | Igual que el anterior. |
| Falló una migración de la base de datos. | El SSE no funciona hasta corregirla: avisar al equipo de desarrollo con el contenido de "Ver detalle". |
| No se pudo bajar el SSE. | Volver a intentar. Si se repite, "Ver detalle". |
| El servidor (backend) no está funcionando. Levante el SSE y vuelva a intentar. | Levantar el SSE antes de encender o apagar el reactor simulado. |
| La señal se publicó, pero el servidor no la escucha: MQTT_ENABLED está apagado en apps/backend/.env. | Poner `MQTT_ENABLED=true` en `apps/backend/.env` y volver a levantar. |
| El servidor no abrió (o no cerró) la operación en 30 s. | "Ver detalle" muestra la señal publicada y el estado de la base. Volver a intentar; si se repite, avisar al equipo. |
| Ocurrió un error inesperado en el lanzador. | Es un error del lanzador: avisar al equipo con el contenido de "Ver detalle". |

### Desde la terminal

Lo mismo que hace la ventana, desde `scripts/launcher`:

```
python3 -m sse_launcher status            # estado del SSE y de cada servicio
python3 -m sse_launcher up                # levanta (o completa lo que falte)
python3 -m sse_launcher up --build        # además, reconstruye las imágenes
python3 -m sse_launcher down              # baja; nunca borra datos
python3 -m sse_launcher fpga start --name "Ensayo 1" --operator "Ana"
python3 -m sse_launcher fpga stop
python3 -m sse_launcher fpga status
```

`--detail` en `status` y `fpga status` muestra el detalle técnico.
`scripts/dev/up.sh` es un atajo de `up` (con `-f` sigue los logs).

## Espacio en disco

Cada vez que "Levantar" renueva las dependencias del frontend (paso 5),
Docker crea un volumen nuevo para el `node_modules` y **el anterior queda
huérfano**: no lo usa nadie, pero sigue ocupando disco. Pasa también con
`scripts/dev/up.sh` y con `docker compose up -V`. Después de varias
actualizaciones pueden ser varios GB.

Para liberarlos:

1. **Levante el SSE primero.** Así los volúmenes de la base de datos y del
   broker están en uso y `prune` no los toca.
2. Desde cualquier carpeta:

   ```
   docker volume prune
   ```

   Lista lo que va a borrar y pide confirmación.

**Nunca use `docker volume prune --all` (ni `-a`).** Borra también los
volúmenes con nombre que no estén en uso: con el SSE abajo, eso es **la base
de datos con todas las operaciones y la señal retenida del broker**.

Por la misma razón, con un Docker anterior a la versión 23 (`docker version
--format '{{.Server.Version}}'`), `docker volume prune` sin opciones ya
borraba los volúmenes con nombre sin usar. Por eso el SSE tiene que estar
levantado siempre que se corra.

`prune` borra los volúmenes sin usar de **todos** los proyectos de Docker de
la máquina, no solo los del SSE. Si hay otros proyectos con datos en
volúmenes, levántelos también antes.

## Para quien lo desarrolla

### Estructura

```
scripts/launcher/
  sse-launcher           abre la ventana (revisa Python 3.10 y tkinter)
  install.sh             instala el acceso directo (sse-ra0.desktop.in, icon.svg)
  sse_launcher/
    profiles.py          perfiles: archivo de Compose, proyecto, servicios, puertos
    commands.py          Runner: ejecuta los comandos (testeable sin Docker)
    requirements.py      requisitos y arranque de Docker
    status.py            estado del stack (docker compose ps + HTTP al frontend)
    stack.py             levantar y bajar, paso por paso, con mensajes de error
    fpga.py              reactor simulado (scripts/mqtt/fpga.py dentro del backend)
    view_model.py        qué muestra la ventana en cada estado, sin tkinter
    app.py               la ventana (tkinter): solo dibuja lo de view_model.py
    __main__.py          la línea de comandos
  tests/                 tests de unidad, con un Runner falso y salidas reales de Docker
```

Las reglas que no conviene romper:

- **Solo la biblioteca estándar de Python 3.10.** Sin `pip install`.
- **El núcleo no conoce la interfaz.** Todo lo que se le muestra al usuario
  sale de `view_model.py` y `__main__.py`. `app.py` solo dibuja, y toca
  tkinter solo desde el hilo principal.
- **Los comandos pasan por el `Runner`**, como lista de argumentos, nunca a
  través de un shell, y siempre desde la raíz del repo.
- **Todo comando de Compose sale de `Profile.compose_command`**, que fija el
  proyecto y el archivo.
- **Bajar nunca lleva `-v`, `--volumes` ni `--rmi`.**
- **Los textos van en español**, para alguien que no sabe de Docker. El
  detalle técnico va aparte, en "Ver detalle".

### Tests

```
cd scripts/launcher
python3 -m unittest
```

No necesitan Docker ni pantalla: los comandos pasan por un `Runner` falso
(`tests/support.py`), y `tests/fixtures/` tiene salidas reales de `docker
compose ps`. Los tests de `app.py` se saltean si no hay pantalla.

### Sumar el perfil de producción

Cuando existan las imágenes de producción:

1. En `profiles.py`, un `Profile` nuevo con su archivo de Compose, un
   proyecto propio (distinto de `sse-ra0`), sus servicios (sin el CAS
   simulado) y **`simulated_fpga=False`**. Agregarlo a `PROFILES`. La
   ventana oculta sola la sección del reactor simulado, y `fpga` se niega a
   correr con ese perfil.
2. Revisar los pasos de `Stack.up` que hoy son del stack de desarrollo y
   hacerlos depender del perfil:
   - las dependencias del frontend (`npm ls` y `up -V`), que no existen con
     el frontend construido;
   - la huella de las imágenes (`BUILD_INPUT_FILES` y `BUILD_INPUT_DIRS`);
   - los `.env.example` que se copian (`ENV_EXAMPLE_FILES`).
3. `--profile produccion` ya funciona en la ventana (`sse-launcher`) y en la
   línea de comandos. Para un acceso directo de producción, `install.sh`
   tiene que agregarlo al `Exec`.
4. Actualizar la tabla de perfiles del ADR 0009 y este README.
