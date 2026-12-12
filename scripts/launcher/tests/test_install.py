"""install.sh: requisitos, acceso directo, Escritorio y desinstalacion.

Corre el script de verdad, con bash, en una carpeta personal temporal y con
un PATH armado a mano: python3, docker, id, getent, xdg-user-dir y gio son
programas falsos que responden segun variables de entorno, y del sistema
solo estan las herramientas basicas que usa el script. Asi se prueba cada
requisito faltante sin tocar la maquina, y que el instalador no llama a nada
mas (por ejemplo, que no toca el stack).
"""

from __future__ import annotations

import ast
import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree

LAUNCHER_DIR = Path(__file__).resolve().parents[1]
INSTALL_FILES = ("install.sh", "sse-launcher", "sse-ra0.desktop.in", "icon.svg")
MARKER = "# Generado por scripts/launcher/install.sh"

BASH = shutil.which("bash")
# Lo que el script usa del sistema; todo lo demas es falso o no existe.
SYSTEM_TOOLS = ("readlink", "dirname", "mkdir", "rm", "chmod", "mv", "cp", "cat")

STUBS = {
    "python3": """
case "$2" in
  *version_info*) echo "${FAKE_PYTHON_VERSION-3.12}" ;;
  *tkinter*) exit "${FAKE_TKINTER_EXIT:-0}" ;;
  *) exit 99 ;;
esac
""",
    "docker": """
echo "$*" >>"$FAKE_LOG_DIR/docker"
if [ "$*" = "compose version --short" ]; then
  [ -n "${FAKE_COMPOSE_VERSION-2.34.0}" ] || exit 1
  echo "${FAKE_COMPOSE_VERSION-2.34.0}"
  exit 0
fi
exit 99
""",
    "id": """
case "$*" in
  -un) echo "${FAKE_USER:-ana}" ;;
  -nG) echo "${FAKE_SESSION_GROUPS:-ana docker}" ;;
  "-nG ${FAKE_USER:-ana}") echo "${FAKE_USER_GROUPS:-ana docker}" ;;
  *) exit 99 ;;
esac
""",
    "getent": """
[ "$*" = "group docker" ] || exit 99
exit "${FAKE_DOCKER_GROUP_EXIT:-0}"
""",
    "xdg-user-dir": """
[ "$*" = "DESKTOP" ] || exit 99
echo "$FAKE_DESKTOP_DIR"
""",
    "gio": """
echo "$*" >>"$FAKE_LOG_DIR/gio"
exit "${FAKE_GIO_EXIT:-0}"
""",
}


def window_class() -> str:
    """WINDOW_CLASS de app.py, leido sin importar tkinter."""
    tree = ast.parse((LAUNCHER_DIR / "sse_launcher" / "app.py").read_text("utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "WINDOW_CLASS" for t in node.targets
        ):
            return ast.literal_eval(node.value)
    raise AssertionError("app.py no define WINDOW_CLASS")


def parse_desktop(text: str) -> dict[str, str]:
    entries = {}
    for line in text.splitlines():
        if line and not line.startswith(("#", "[")):
            key, _, value = line.partition("=")
            entries[key] = value
    return entries


def parse_exec(value: str) -> list[str]:
    """Argumentos del Exec segun la especificacion de los .desktop.

    Primero se deshacen los escapes de un valor string y despues las
    comillas del Exec. No admite codigos de campo: el acceso directo no usa.
    """
    unescaped = []
    chars = iter(value)
    for char in chars:
        if char == "\\":
            nxt = next(chars)
            unescaped.append({"s": " ", "n": "\n", "t": "\t", "r": "\r"}.get(nxt, nxt))
        else:
            unescaped.append(char)
    text = "".join(unescaped)

    args: list[str] = []
    i = 0
    while i < len(text):
        if text[i] == " ":
            i += 1
            continue
        if text[i] != '"':
            raise AssertionError(f"argumento sin comillas en {value!r}")
        i += 1
        arg = []
        while text[i] != '"':
            if text[i] == "\\":
                i += 1
                if text[i] not in '"`$\\':
                    raise AssertionError(f"escape invalido en {value!r}")
            elif text[i] in "`$":
                raise AssertionError(f"caracter reservado sin escapar en {value!r}")
            arg.append(text[i])
            i += 1
        i += 1
        joined = "".join(arg)
        if "%" in joined.replace("%%", ""):
            raise AssertionError(f"codigo de campo en {value!r}")
        args.append(joined.replace("%%", "%"))
    return args


class InstallTest(unittest.TestCase):
    def setUp(self) -> None:
        if BASH is None:
            self.skipTest("falta bash")
        if os.geteuid() == 0:
            self.skipTest("el instalador no corre como root")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.home = self.tmp / "home"
        self.desktop = self.home / "Escritorio"
        self.desktop.mkdir(parents=True)
        self.logs = self.tmp / "logs"
        self.logs.mkdir()

        self.stubs = self.tmp / "stubs"
        self.stubs.mkdir()
        for name, body in STUBS.items():
            self.write_stub(name, body)
        self.tools = self.tmp / "tools"
        self.tools.mkdir()
        for name in SYSTEM_TOOLS:
            path = shutil.which(name)
            if path is None:
                self.skipTest(f"falta {name}")
            (self.tools / name).symlink_to(path)

        self.repo = self.make_repo("repo")
        self.env = {
            "HOME": str(self.home),
            "PATH": f"{self.stubs}:{self.tools}",
            "LANG": "C.UTF-8",
            "FAKE_LOG_DIR": str(self.logs),
            "FAKE_DESKTOP_DIR": str(self.desktop),
        }

    # --- ayudas -------------------------------------------------------------

    def write_stub(self, name: str, body: str) -> None:
        path = self.stubs / name
        path.write_text(f"#!{BASH}\n{body}", encoding="utf-8")
        path.chmod(0o755)

    def remove_stub(self, name: str) -> None:
        (self.stubs / name).unlink()

    def make_repo(self, name: str) -> Path:
        """Una copia de scripts/launcher con lo que necesita el instalador."""
        launcher = self.tmp / name / "scripts" / "launcher"
        launcher.mkdir(parents=True)
        for file in INSTALL_FILES:
            shutil.copy2(LAUNCHER_DIR / file, launcher / file)
        return launcher

    def run_install(
        self, *args: str, repo: Path | None = None, **env: str
    ) -> subprocess.CompletedProcess[str]:
        script = (repo or self.repo) / "install.sh"
        return subprocess.run(
            [BASH, str(script), *args],
            env={**self.env, **env},
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )

    @property
    def entry(self) -> Path:
        return self.home / ".local/share/applications/sse-ra0.desktop"

    @property
    def icon(self) -> Path:
        return self.home / ".local/share/icons/hicolor/scalable/apps/sse-ra0.svg"

    @property
    def desktop_entry(self) -> Path:
        return self.desktop / "sse-ra0.desktop"

    def exec_args(self, path: Path | None = None) -> list[str]:
        text = (path or self.entry).read_text(encoding="utf-8")
        return parse_exec(parse_desktop(text)["Exec"])

    def log(self, name: str) -> list[str]:
        path = self.logs / name
        return path.read_text(encoding="utf-8").splitlines() if path.exists() else []

    # --- instalar -----------------------------------------------------------

    def test_instala_el_acceso_directo_y_el_icono(self) -> None:
        result = self.run_install()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("✓ Python 3.12", result.stdout)
        self.assertIn("✓ tkinter", result.stdout)
        self.assertIn("✓ Docker Compose v2 (2.34.0)", result.stdout)
        self.assertIn("✓ Permiso para usar Docker (grupo docker)", result.stdout)
        self.assertNotIn("✗", result.stdout)
        self.assertIn('"SSE RA-0" está en el menú de aplicaciones', result.stdout)

        text = self.entry.read_text(encoding="utf-8")
        self.assertTrue(text.startswith(MARKER))
        entries = parse_desktop(text)
        self.assertEqual(entries["Type"], "Application")
        self.assertEqual(entries["Terminal"], "false")
        self.assertEqual(entries["Categories"], "Education;Science;")
        self.assertEqual(entries["Icon"], "sse-ra0")
        self.assertEqual(
            self.exec_args(),
            [str(self.stubs / "python3"), str(self.repo / "sse-launcher")],
        )
        self.assertEqual(stat.S_IMODE(self.entry.stat().st_mode), 0o644)
        self.assertEqual(
            self.icon.read_bytes(), (LAUNCHER_DIR / "icon.svg").read_bytes()
        )
        self.assertFalse(self.desktop_entry.exists())
        # Solo pregunta la version de Compose: no toca el stack.
        self.assertEqual(self.log("docker"), ["compose version --short"])
        self.assertEqual(self.log("gio"), [])

    def test_la_clase_de_la_ventana_agrupa_el_acceso_directo(self) -> None:
        # Tk pone en WM_CLASS el className con la primera letra en mayuscula.
        name = window_class()
        self.run_install()

        entries = parse_desktop(self.entry.read_text(encoding="utf-8"))
        self.assertEqual(entries["StartupWMClass"], name[0].upper() + name[1:])

    def test_el_acceso_directo_es_valido(self) -> None:
        validate = shutil.which("desktop-file-validate")
        if validate is None:
            self.skipTest("falta desktop-file-validate")
        repo = self.make_repo('Mi Tesis $HOME `x` "q" back\\slash 100%d')
        self.run_install(repo=repo)

        result = subprocess.run(
            [validate, str(self.entry)], capture_output=True, text=True, check=False
        )
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        # Solo admite la sugerencia de que Education y Science son las dos
        # categorias principales, que pide el issue: ni errores ni avisos.
        self.assertNotIn("error:", output)
        self.assertNotIn("warning:", output)

    def test_rutas_con_caracteres_especiales(self) -> None:
        repo = self.make_repo('Mi Tesis $HOME `x` "q" back\\slash 100%d ñandú')
        result = self.run_install(repo=repo)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.exec_args()[1], str(repo / "sse-launcher"))

    def test_rechaza_una_ruta_con_saltos_de_linea(self) -> None:
        repo = self.make_repo("con\nsalto")
        result = self.run_install(repo=repo)

        self.assertEqual(result.returncode, 1)
        self.assertIn("caracteres de control", result.stderr)
        self.assertFalse(self.entry.exists())

    def test_volver_a_correrlo_actualiza_la_ruta(self) -> None:
        self.run_install("--escritorio")
        moved = self.make_repo("movido")

        result = self.run_install(repo=moved)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.exec_args()[1], str(moved / "sse-launcher"))
        # El del Escritorio tambien, aunque esta vez no se pidio --escritorio.
        self.assertEqual(
            self.exec_args(self.desktop_entry)[1], str(moved / "sse-launcher")
        )
        self.assertEqual(len(self.log("gio")), 2)

    def test_no_pisa_un_acceso_directo_ajeno_del_menu(self) -> None:
        self.entry.parent.mkdir(parents=True)
        self.entry.write_text("[Desktop Entry]\nName=Otro\n", encoding="utf-8")

        result = self.run_install()

        self.assertEqual(result.returncode, 1)
        self.assertIn("que no creó este instalador", result.stderr)
        self.assertIn("Name=Otro", self.entry.read_text(encoding="utf-8"))
        self.assertFalse(self.icon.exists())

    def test_respeta_xdg_data_home(self) -> None:
        data = self.tmp / "datos"
        self.run_install(XDG_DATA_HOME=str(data))

        self.assertTrue((data / "applications/sse-ra0.desktop").is_file())
        self.assertTrue((data / "icons/hicolor/scalable/apps/sse-ra0.svg").is_file())
        self.assertFalse(self.entry.exists())

    def test_ignora_un_xdg_data_home_relativo(self) -> None:
        self.run_install(XDG_DATA_HOME="relativo")

        self.assertTrue(self.entry.is_file())

    # --- Escritorio ---------------------------------------------------------

    def test_escritorio_lo_copia_ejecutable_y_confiable(self) -> None:
        result = self.run_install("--escritorio")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.desktop_entry.read_bytes(), self.entry.read_bytes())
        self.assertEqual(stat.S_IMODE(self.desktop_entry.stat().st_mode), 0o755)
        self.assertEqual(
            self.log("gio"), [f"set {self.desktop_entry} metadata::trusted true"]
        )
        self.assertIn(f"En el Escritorio: {self.desktop_entry}", result.stdout)
        self.assertNotIn("Permitir lanzar", result.stdout)

    def test_escritorio_sin_gio_explica_como_permitirlo(self) -> None:
        self.remove_stub("gio")
        result = self.run_install("--escritorio")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.desktop_entry.is_file())
        self.assertIn('"Permitir lanzar"', result.stdout)

    def test_escritorio_si_gio_falla_explica_como_permitirlo(self) -> None:
        result = self.run_install("--escritorio", FAKE_GIO_EXIT="1")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('"Permitir lanzar"', result.stdout)

    def test_escritorio_no_pisa_un_archivo_ajeno(self) -> None:
        self.desktop_entry.write_text("[Desktop Entry]\nName=Otro\n", encoding="utf-8")
        result = self.run_install("--escritorio")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("no creó este", result.stdout)
        self.assertIn("Name=Otro", self.desktop_entry.read_text(encoding="utf-8"))

    def test_escritorio_sin_carpeta_de_escritorio(self) -> None:
        result = self.run_install("--escritorio", FAKE_DESKTOP_DIR=str(self.home))

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("no tiene una carpeta de Escritorio", result.stdout)
        self.assertTrue(self.entry.is_file())
        self.assertFalse((self.home / "sse-ra0.desktop").exists())

    def test_escritorio_que_no_existe(self) -> None:
        missing = self.home / "Desktop"
        result = self.run_install("--escritorio", FAKE_DESKTOP_DIR=str(missing))

        self.assertIn(f"no existe la carpeta {missing}", result.stdout)
        self.assertFalse(missing.exists())

    def test_escritorio_sin_xdg_user_dir_usa_desktop(self) -> None:
        self.remove_stub("xdg-user-dir")
        (self.home / "Desktop").mkdir()
        self.run_install("--escritorio")

        self.assertTrue((self.home / "Desktop/sse-ra0.desktop").is_file())

    # --- desinstalar --------------------------------------------------------

    def test_desinstalar_quita_todo_lo_instalado(self) -> None:
        self.run_install("--escritorio")
        (self.logs / "docker").unlink()

        result = self.run_install("--desinstalar")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.entry.exists())
        self.assertFalse(self.desktop_entry.exists())
        self.assertFalse(self.icon.exists())
        self.assertIn("El SSE y sus datos quedan como estaban", result.stdout)
        self.assertEqual(self.log("docker"), [])

    def test_desinstalar_sin_nada_instalado(self) -> None:
        result = self.run_install("--desinstalar")

        self.assertEqual(result.returncode, 0, result.stderr)

    def test_desinstalar_no_borra_archivos_ajenos(self) -> None:
        self.entry.parent.mkdir(parents=True)
        self.entry.write_text("[Desktop Entry]\nName=Otro\n", encoding="utf-8")
        self.desktop_entry.write_text("[Desktop Entry]\nName=Otro\n", encoding="utf-8")

        result = self.run_install("--desinstalar")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.entry.exists())
        self.assertTrue(self.desktop_entry.exists())
        self.assertEqual(result.stdout.count("no lo creó este instalador"), 2)

    def test_desinstalar_no_revisa_requisitos(self) -> None:
        self.run_install()
        self.remove_stub("python3")

        result = self.run_install("--desinstalar")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("Python", result.stdout)
        self.assertFalse(self.entry.exists())

    # --- requisitos que impiden instalar ------------------------------------

    def test_sin_python(self) -> None:
        self.remove_stub("python3")
        result = self.run_install()

        self.assertEqual(result.returncode, 1)
        self.assertIn("sudo apt install python3 python3-tk", result.stdout)
        self.assertIn("No se instaló el acceso directo", result.stdout)
        self.assertFalse(self.entry.exists())
        self.assertFalse(self.icon.exists())

    def test_python_viejo(self) -> None:
        result = self.run_install(FAKE_PYTHON_VERSION="3.9")

        self.assertEqual(result.returncode, 1)
        self.assertIn("✗ Python 3.10 o más", result.stdout)
        self.assertIn("Este Python es el 3.9", result.stdout)
        self.assertFalse(self.entry.exists())

    def test_python_cuya_version_no_se_entiende(self) -> None:
        result = self.run_install(FAKE_PYTHON_VERSION="")

        self.assertEqual(result.returncode, 1)
        self.assertIn("No se pudo averiguar la versión", result.stdout)

    def test_python_4_alcanza(self) -> None:
        result = self.run_install(FAKE_PYTHON_VERSION="4.0")

        self.assertEqual(result.returncode, 0, result.stderr)

    def test_sin_tkinter(self) -> None:
        result = self.run_install(FAKE_TKINTER_EXIT="1")

        self.assertEqual(result.returncode, 1)
        self.assertIn("sudo apt install python3-tk", result.stdout)
        self.assertFalse(self.entry.exists())

    def test_no_reemplaza_un_acceso_directo_previo_si_falta_un_requisito(self) -> None:
        self.run_install()
        before = self.entry.read_bytes()

        self.run_install(FAKE_TKINTER_EXIT="1", repo=self.make_repo("otro"))

        self.assertEqual(self.entry.read_bytes(), before)

    # --- requisitos que solo avisan -----------------------------------------

    def test_sin_docker_instala_y_dice_como_instalarlo(self) -> None:
        self.remove_stub("docker")
        result = self.run_install(FAKE_USER="ana")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("sudo apt install docker.io docker-compose-v2", result.stdout)
        self.assertIn("sudo usermod -aG docker ana", result.stdout)
        self.assertIn("lo marcado con ✗ hay que resolverlo", result.stdout)
        self.assertTrue(self.entry.is_file())

    def test_sin_compose_v2(self) -> None:
        result = self.run_install(FAKE_COMPOSE_VERSION="")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("✗ Docker Compose v2", result.stdout)
        self.assertIn("sudo apt install docker-compose-v2", result.stdout)
        self.assertTrue(self.entry.is_file())

    def test_compose_v1(self) -> None:
        result = self.run_install(FAKE_COMPOSE_VERSION="1.29.2")

        self.assertIn("✗ Docker Compose v2", result.stdout)

    def test_compose_con_v_adelante(self) -> None:
        result = self.run_install(FAKE_COMPOSE_VERSION="v2.20.2")

        self.assertIn("✓ Docker Compose v2 (v2.20.2)", result.stdout)

    def test_fuera_del_grupo_docker(self) -> None:
        result = self.run_install(
            FAKE_USER="jnunez", FAKE_SESSION_GROUPS="jnunez", FAKE_USER_GROUPS="jnunez"
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("✗ Permiso para usar Docker", result.stdout)
        self.assertIn("sudo usermod -aG docker jnunez", result.stdout)
        self.assertIn("cierre la sesión y vuelva a entrar", result.stdout)
        self.assertTrue(self.entry.is_file())

    def test_agregado_al_grupo_sin_volver_a_entrar(self) -> None:
        result = self.run_install(
            FAKE_SESSION_GROUPS="ana", FAKE_USER_GROUPS="ana docker"
        )

        self.assertIn("ya está en el grupo docker", result.stdout)
        self.assertNotIn("usermod", result.stdout)

    def test_grupo_con_nombre_parecido_no_cuenta(self) -> None:
        result = self.run_install(
            FAKE_SESSION_GROUPS="ana docker-users", FAKE_USER_GROUPS="ana docker-users"
        )

        self.assertIn("sudo usermod -aG docker ana", result.stdout)

    def test_sin_grupo_docker_no_hace_falta(self) -> None:
        result = self.run_install(
            FAKE_DOCKER_GROUP_EXIT="2",
            FAKE_SESSION_GROUPS="ana",
            FAKE_USER_GROUPS="ana",
        )

        self.assertIn("✓ Permiso para usar Docker (sin grupo docker", result.stdout)
        self.assertNotIn("✗", result.stdout)

    # --- argumentos ---------------------------------------------------------

    def test_ayuda(self) -> None:
        result = self.run_install("--help")

        self.assertEqual(result.returncode, 0)
        self.assertIn("--desinstalar", result.stdout)
        self.assertFalse(self.entry.exists())

    def test_opcion_desconocida(self) -> None:
        result = self.run_install("--desktop")

        self.assertEqual(result.returncode, 2)
        self.assertIn("opción desconocida: --desktop", result.stderr)
        self.assertFalse(self.entry.exists())

    def test_escritorio_y_desinstalar_no_van_juntos(self) -> None:
        result = self.run_install("--escritorio", "--desinstalar")

        self.assertEqual(result.returncode, 2)

    def test_falta_un_archivo_del_repo(self) -> None:
        (self.repo / "icon.svg").unlink()
        result = self.run_install()

        self.assertEqual(result.returncode, 1)
        self.assertIn("icon.svg", result.stderr)
        self.assertFalse(self.entry.exists())


class RepoFilesTest(unittest.TestCase):
    def test_el_instalador_es_ejecutable(self) -> None:
        self.assertTrue(os.access(LAUNCHER_DIR / "install.sh", os.X_OK))

    def test_la_plantilla_tiene_la_marca_y_un_solo_exec(self) -> None:
        lines = (LAUNCHER_DIR / "sse-ra0.desktop.in").read_text("utf-8").splitlines()
        self.assertTrue(lines[0].startswith(MARKER))
        self.assertEqual([l for l in lines if l.startswith("Exec=")], ["Exec=@EXEC@"])

    def test_el_icono_es_un_svg_que_se_reconoce(self) -> None:
        data = (LAUNCHER_DIR / "icon.svg").read_bytes()
        root = ElementTree.fromstring(data)
        self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
        # Los cargadores reconocen un SVG por "<svg" al principio del archivo
        # (shared-mime-info lo busca en los primeros 256 bytes).
        self.assertIn(b"<svg", data[:256])

    def test_parse_exec_de_la_especificacion(self) -> None:
        # Ejemplo de la especificacion: un "\" literal son cuatro.
        self.assertEqual(parse_exec(r'"a\\\\b" "c d" "100%%"'), ["a\\b", "c d", "100%"])


if __name__ == "__main__":
    unittest.main()
