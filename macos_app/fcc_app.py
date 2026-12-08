"""Punto de entrada de Free Claude Code for Mac (.app).

Arranca el backend de FCC (FastAPI + uvicorn) en localhost y muestra una
ventana nativa de macOS (WebKit mediante pywebview) con la interfaz de la app.
Nada de terminal, nada de navegador externo.

Flujo:
  1. Arranca el servidor FCC (API) en un hilo daemon.
  2. Arranca un servidor HTTP estático simple que sirve index.html (UI).
  3. Si no hay NVIDIA_NIM_API_KEY en ~/.fcc/.env, abre una ventana de
     bienvenida para que el usuario ingrese su key desde la app.
  4. Luego muestra la app principal (index.html).
"""

from __future__ import annotations

import http.server
import os
import socketserver
import sys
import threading
import time
import urllib.request

# Asegurar que el paquete free_claude_code sea importable desde el bundle.
_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.abspath(os.path.join(_HERE, os.pardir))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

PORT = int(os.environ.get("PORT", "8082"))
HOST = os.environ.get("HOST", "127.0.0.1")
BASE_URL = f"http://{HOST}:{PORT}"
STATIC_PORT = 8081
ENV_DIR = os.path.expanduser("~/.fcc")
ENV_FILE = os.path.join(ENV_DIR, ".env")


def _resource_path(filename: str) -> str:
    """Encuentra un archivo de recurso dentro del bundle o en desarrollo."""
    if getattr(sys, "frozen", False):
        # Ejecutándose dentro de un .app de py2app.
        bundle_dir = os.path.dirname(sys.executable)
        resource_dir = os.path.join(os.path.dirname(bundle_dir), "Resources")
        path = os.path.join(resource_dir, filename)
        if os.path.exists(path):
            return path
    # Desarrollo: relativo al repo raíz.
    path = os.path.join(_REPO_ROOT, filename)
    if os.path.exists(path):
        return path
    return filename


class ConfigAPI:
    """API expuesta a JavaScript para guardar la API key de NVIDIA NIM."""
    def save_api_key(self, api_key: str) -> str:
        """Guarda la API key en ~/.fcc/.env y retorna 'ok' o error."""
        try:
            api_key = (api_key or "").strip()
            if not api_key:
                return "error: Ingresá una API key válida."
            os.makedirs(ENV_DIR, exist_ok=True)
            lines = [
                f"NVIDIA_NIM_API_KEY={api_key}\n",
                "FCC_OPEN_BROWSER=false\n",
            ]
            if os.path.exists(ENV_FILE):
                with open(ENV_FILE, "r", encoding="utf-8") as f:
                    existing = f.read()
                preserved = [
                    line for line in existing.splitlines()
                    if not line.startswith("NVIDIA_NIM_API_KEY=")
                    and not line.startswith("FCC_OPEN_BROWSER=")
                ]
                lines = preserved + lines
            with open(ENV_FILE, "w", encoding="utf-8") as f:
                f.writelines(lines)
            return "ok"
        except Exception as exc:  # noqa: BLE001
            return f"error: {exc}"


def _has_api_key() -> bool:
    """Verifica si ~/.fcc/.env existe y tiene NVIDIA_NIM_API_KEY."""
    if not os.path.exists(ENV_FILE):
        return False
    try:
        with open(ENV_FILE, "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("NVIDIA_NIM_API_KEY="):
                    value = line.strip().split("=", 1)[1].strip()
                    if value:
                        return True
    except Exception:  # noqa: BLE001
        pass
    return False


def _start_fcc_backend() -> None:
    """Lanza el servidor FCC en un hilo daemon (bloquea el hilo)."""
    os.environ.setdefault("FCC_OPEN_BROWSER", "false")
    from free_claude_code.cli.entrypoints import serve  # noqa: WPS433

    serve(console_logging=False)


def _wait_for_server(timeout: float = 30.0) -> bool:
    """Espera a que el servidor FCC responda."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(
                f"{BASE_URL}/admin/api/status", timeout=1.5
            ) as resp:
                if resp.status == 200:
                    return True
        except Exception:  # noqa: BLE001
            time.sleep(0.5)
    return False


def _start_static_server() -> None:
    """Sirve index.html desde el bundle en un puerto local."""
    index_path = _resource_path("index.html")
    dir_path = os.path.dirname(os.path.abspath(index_path))

    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=dir_path, **kwargs)

        def log_message(self, format, *args):  # noqa: A002
            pass  # silenciar logs de acceso

    with socketserver.TCPServer(("127.0.0.1", STATIC_PORT), Handler) as httpd:
        httpd.serve_forever()


_CONFIG_HTML = """<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Free Claude Code for Mac - Configuración</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #f5f5f7; color: #1d1d1f; display: flex; align-items: center; justify-content: center; min-height: 100vh; }
  .card { background: #ffffff; border: 1px solid #d2d2d7; border-radius: 16px; padding: 40px; width: 100%; max-width: 420px; box-shadow: 0 10px 30px rgba(0,0,0,0.08); }
  h1 { font-size: 24px; font-weight: 600; margin-bottom: 8px; letter-spacing: -0.5px; }
  p { font-size: 14px; color: #86868b; margin-bottom: 24px; line-height: 1.5; }
  .form-group { margin-bottom: 16px; }
  label { display: block; font-size: 13px; font-weight: 500; margin-bottom: 8px; color: #1d1d1f; }
  input[type="password"] { width: 100%; padding: 12px 14px; font-size: 14px; border: 1px solid #d2d2d7; border-radius: 8px; background: #f5f5f7; color: #1d1d1f; outline: none; transition: border-color 0.2s; }
  input[type="password"]:focus { border-color: #007aff; background: #ffffff; }
  button { width: 100%; padding: 12px; background: #007aff; color: #ffffff; border: none; border-radius: 8px; font-size: 15px; font-weight: 500; cursor: pointer; transition: background 0.2s; }
  button:hover { background: #0069d9; }
  button:disabled { background: #a8a8ad; cursor: not-allowed; }
  #error { color: #ff3b30; font-size: 12px; margin-top: 12px; display: none; }
  #status { color: #34c759; font-size: 13px; margin-top: 12px; display: none; }
  .hint { font-size: 12px; color: #86868b; margin-top: 16px; }
  .hint a { color: #007aff; text-decoration: none; }
  .hint a:hover { text-decoration: underline; }
</style>
</head>
<body>
<div class="card">
  <h1>Free Claude Code for Mac</h1>
  <p>Bienvenido. Para comenzar, ingresá tu API key de NVIDIA NIM.</p>
  <div class="form-group">
    <label for="apiKey">API Key de NVIDIA NIM</label>
    <input type="password" id="apiKey" placeholder="sk-... o tu clave de build.nvidia.com">
  </div>
  <button id="saveBtn">Guardar y continuar</button>
  <div id="error"></div>
  <div id="status"></div>
  <div class="hint">¿No tenés una key? Conseguila en <a href="https://build.nvidia.com/" target="_blank">build.nvidia.com</a></div>
</div>
<script>
  const btn = document.getElementById('saveBtn');
  const input = document.getElementById('apiKey');
  const error = document.getElementById('error');
  const status = document.getElementById('status');

  btn.addEventListener('click', async () => {
    const key = input.value.trim();
    if (!key) {
      error.textContent = 'Ingresá una API key válida.';
      error.style.display = 'block';
      status.style.display = 'none';
      return;
    }
    btn.disabled = true;
    btn.textContent = 'Guardando...';
    error.style.display = 'none';
    status.style.display = 'none';
    try {
      const result = await window.pywebview.api.save_api_key(key);
      if (result === 'ok') {
        status.textContent = 'Guardado. Iniciando app...';
        status.style.display = 'block';
        setTimeout(() => {
          window.location.href = 'http://127.0.0.1:8081/';
        }, 800);
      } else {
        error.textContent = 'Error al guardar: ' + result;
        error.style.display = 'block';
        btn.disabled = false;
        btn.textContent = 'Guardar y continuar';
      }
    } catch (e) {
      error.textContent = 'No se pudo conectar con la app.';
      error.style.display = 'block';
      btn.disabled = false;
      btn.textContent = 'Guardar y continuar';
    }
  });

  input.addEventListener('keypress', (e) => {
    if (e.key === 'Enter') btn.click();
  });
</script>
</body>
</html>"""


def _open_window() -> None:
    """Abre la ventana nativa de macOS con la UI o la configuración."""
    try:
        import webview  # pywebview: WebKit nativo de macOS
    except Exception:  # pywebview no instalado: fallback a navegador (solo dev)
        import webbrowser
        url = f"http://{HOST}:{STATIC_PORT}/"
        print(f"pywebview no disponible. Abre manualmente: {url}")
        webbrowser.open(url)
        return

    if _has_api_key():
        # Ya hay configuración: abrir app directamente.
        webview.create_window(
            title="Free Claude Code for Mac",
            url=f"http://{HOST}:{STATIC_PORT}/",
            width=1100,
            height=750,
            resizable=True,
            min_size=(800, 500),
            text_select=False,
        )
    else:
        # Primera vez: pantalla de configuración. Al guardar, navega a la app.
        api = ConfigAPI()
        webview.create_window(
            title="Free Claude Code for Mac - Configuración",
            html=_CONFIG_HTML,
            width=460,
            height=560,
            resizable=False,
            min_size=(420, 520),
            text_select=False,
            js_api=api,
        )
    webview.start(debug=False, gui="cocoa")  # cocoa = WebKit nativo de macOS


def main() -> None:
    # 1. Arrancar el backend FCC (API) en segundo plano.
    backend = threading.Thread(target=_start_fcc_backend, daemon=True, name="fcc-backend")
    backend.start()

    # 2. Arrancar el servidor estático para la UI (index.html).
    static = threading.Thread(target=_start_static_server, daemon=True, name="fcc-static")
    static.start()

    # 3. Esperar un poco a que el servidor FCC esté listo (no bloqueante crítico).
    _wait_for_server()

    # 4. Mostrar la ventana nativa (bloquea hasta cerrar la app).
    _open_window()


if __name__ == "__main__":
    main()
