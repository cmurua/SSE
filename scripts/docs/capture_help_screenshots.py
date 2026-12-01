#!/usr/bin/env python3
"""Saca las capturas de pantalla del instructivo de Ayuda (tarea 7.3).

Recorre el SSE en un Firefox sin ventana (headless), como lo haria un
usuario, y guarda cada captura en apps/frontend/src/content/help/img/ con el
nombre que usan los .md. Asi, cuando cambia la interfaz, las capturas se
vuelven a sacar con un comando en lugar de a mano.

    scripts/docs/capture_help_screenshots.py              # en espanol
    scripts/docs/capture_help_screenshots.py --lang en    # con sufijo -en

Hace falta:
- el stack levantado (`docker compose up`) con un token de desarrollo vigente
  (apps/frontend/README.md, "Sesion de desarrollo");
- Firefox y geckodriver instalados (en Ubuntu: `snap install firefox` trae
  los dos). Otro geckodriver se indica con --geckodriver.

Que hace con el reactor simulado: arranca una operacion con el simulador de
la FPGA si no habia una, espera a que el grafico tenga datos y, al final, la
detiene para la captura de "Tiempo Real no disponible". Si al empezar habia
una operacion abierta, al terminar arranca otra, para dejar el reactor como
estaba (la que estaba abierta queda cerrada en Historicos).

Solo usa la biblioteca estandar de Python.
"""

from __future__ import annotations

import argparse
import base64
import json
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
IMG_DIR = ROOT / "apps/frontend/src/content/help/img"
LANGUAGES = ("es", "en", "pt")
# Ancho de pantalla de las capturas: el de una notebook comun.
WINDOW = {"width": 1366, "height": 900}


# --- WebDriver (protocolo W3C, sin dependencias) ----------------------------


class Browser:
    def __init__(self, geckodriver: str):
        port = _free_port()
        self.base = f"http://127.0.0.1:{port}"
        self.driver = subprocess.Popen(
            [geckodriver, "--port", str(port)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        _wait(lambda: self._ping(), 20, "geckodriver no arranco")
        caps = {"moz:firefoxOptions": {"args": ["-headless"]}}
        self.session = self._call("POST", "/session", {"capabilities": {"alwaysMatch": caps}})[
            "sessionId"
        ]
        self._call("POST", self._s("/window/rect"), WINDOW)

    def _s(self, path: str) -> str:
        return f"/session/{self.session}{path}"

    def _ping(self) -> bool:
        try:
            self._call("GET", "/status")
            return True
        except OSError:
            return False

    def _call(self, method: str, path: str, body: dict | None = None):
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(
            self.base + path, method=method, data=data, headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(request, timeout=120) as response:
            return json.load(response)["value"]

    def go(self, url: str) -> None:
        self._call("POST", self._s("/url"), {"url": url})

    def js(self, script: str, *args):
        return self._call("POST", self._s("/execute/sync"), {"script": script, "args": list(args)})

    def find(self, css: str) -> str | None:
        try:
            found = self._call("POST", self._s("/element"), {"using": "css selector", "value": css})
        except urllib.error.HTTPError:
            return None
        return next(iter(found.values()))

    def wait_for(self, css: str, timeout: float = 30) -> str:
        return _wait(lambda: self.find(css), timeout, f"no aparecio {css!r}")

    def click(self, css: str) -> None:
        self._call("POST", self._s(f"/element/{self.wait_for(css)}/click"), {})

    def shot_page(self, path: Path) -> None:
        """La pagina entera, no solo lo que entra en la ventana."""
        _save(path, self._call("GET", self._s("/moz/screenshot/full")))

    def shot_element(self, css: str, path: Path) -> None:
        element = self.wait_for(css)
        _save(path, self._call("GET", self._s(f"/element/{element}/screenshot")))

    def close(self) -> None:
        try:
            self._call("DELETE", self._s(""))
        finally:
            self.driver.terminate()


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _wait(check, timeout: float, error: str):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = check()
        if result:
            return result
        time.sleep(0.5)
    raise SystemExit(f"Error: {error} en {timeout:.0f} s.")


def _save(path: Path, png_base64: str) -> None:
    path.write_bytes(base64.b64decode(png_base64))
    print(f"  {path.relative_to(ROOT)}")


# --- Reactor simulado ---------------------------------------------------------


def fpga(command: str) -> str:
    result = subprocess.run(
        ["docker", "compose", "exec", "-T", "backend", "python", "/scripts/mqtt/fpga.py", command],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout


def operation_open() -> bool:
    return "Operacion abierta" in fpga("status")


# --- Capturas -----------------------------------------------------------------


def capture(browser: Browser, base_url: str, lang: str, chart_seconds: int) -> None:
    def img(name: str) -> Path:
        return IMG_DIR / (f"{name}.png" if lang == "es" else f"{name}-{lang}.png")

    # El idioma se elige como lo haria el usuario: queda en localStorage.
    browser.go(base_url + "/")
    browser.js("localStorage.setItem('sse.language', arguments[0])", lang)

    # Tiempo Real, con Potencia (ya elegida al entrar) y la barra de control 1.
    browser.go(base_url + "/realtime")
    browser.wait_for('[data-panel="control-bars"]', 60)
    browser.click('[data-variable="POSBC1"]')
    print(f"  esperando {chart_seconds} s a que el grafico tenga datos...")
    time.sleep(chart_seconds)
    browser.shot_page(img("tiempo-real-pantalla"))
    browser.shot_element('[data-panel="control-bars"]', img("tiempo-real-panel-nucleo"))
    browser.shot_element("header", img("introduccion-estado-reactor"))
    browser.click('[data-mode="xy"]')
    time.sleep(2)
    browser.shot_element('[data-panel="chart"]', img("tiempo-real-xy"))

    # Historicos: el listado y el detalle de la operacion mas reciente.
    browser.go(base_url + "/historicals")
    browser.wait_for("[data-operation]")
    operation_id = browser.js("return document.querySelector('[data-operation]').dataset.operation")
    time.sleep(1)
    browser.shot_page(img("historicos-listado"))
    browser.go(f"{base_url}/historicals/{operation_id}")
    browser.wait_for('[data-panel="analysis-window"]', 60)
    browser.wait_for('[data-panel="chart"] svg', 60)
    time.sleep(2)
    browser.shot_page(img("historicos-detalle"))
    browser.shot_element('[data-panel="analysis-window"]', img("historicos-ventana"))


def capture_unavailable(browser: Browser, base_url: str, lang: str) -> None:
    name = "tiempo-real-no-disponible"
    browser.go(base_url + "/realtime")
    browser.wait_for('[data-panel="status"]', 60)
    time.sleep(1)
    browser.shot_element(
        '[data-panel="status"]', IMG_DIR / (f"{name}.png" if lang == "es" else f"{name}-{lang}.png")
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--lang", choices=LANGUAGES, action="append",
                        help="idioma de las capturas; se puede repetir (por defecto, es)")
    parser.add_argument("--base-url", default="http://localhost:5173")
    parser.add_argument("--geckodriver", default=shutil.which("geckodriver") or "geckodriver")
    parser.add_argument("--chart-seconds", type=int, default=75,
                        help="cuanto esperar en Tiempo Real para que el grafico tenga datos")
    args = parser.parse_args()
    languages = args.lang or ["es"]

    was_open = operation_open()
    if not was_open:
        print("Arrancando una operacion con el simulador de la FPGA...")
        fpga("start")

    browser = Browser(args.geckodriver)
    try:
        for lang in languages:
            print(f"Capturas en {lang}:")
            capture(browser, args.base_url, lang, args.chart_seconds)
        print("Deteniendo la operacion para 'Tiempo Real no disponible'...")
        fpga("stop")
        for lang in languages:
            browser.go(args.base_url + "/")
            browser.js("localStorage.setItem('sse.language', arguments[0])", lang)
            capture_unavailable(browser, args.base_url, lang)
    finally:
        browser.close()
        if was_open:
            print("Habia una operacion abierta al empezar: se arranca otra.")
            fpga("start")
    return 0


if __name__ == "__main__":
    sys.exit(main())
