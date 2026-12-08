"""Punto de entrada de Free Claude Code for Mac (.app).

Arranca el backend de FCC (FastAPI + uvicorn) en localhost y muestra una
ventana nativa de macOS (WebKit mediante pywebview) con la interfaz de la app.
Nada de terminal, nada de navegador externo.

Flujo:
  1. Lee ~/.fcc/.env para obtener puerto, API key y modelo.
  2. Si el puerto está en uso, busca uno libre y lo escribe en ~/.fcc/.env.
  3. Arranca el servidor FCC (API) en un hilo daemon.
  4. Arranca un servidor HTTP estático simple que sirve index.html (UI).
  5. Si no hay NVIDIA_NIM_API_KEY, abre una ventana de bienvenida para que el
     usuario ingrese su key desde la app (sin terminal).
  6. Muestra la app principal (index.html) expuesta a través de pywebview js_api
     para que la UI pueda guardar configuración, chatear, leer logs y copiar
     al portapapeles.
"""

from __future__ import annotations

import http.server
import json
import os
import socket
import socketserver
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

# Asegurar que el paquete free_claude_code sea importable desde el bundle.
_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.abspath(os.path.join(_HERE, os.pardir))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

ENV_DIR = os.path.expanduser("~/.fcc")
ENV_FILE = os.path.join(ENV_DIR, ".env")
LOG_DIR = os.path.join(ENV_DIR, "logs")
LOG_FILE = os.path.join(LOG_DIR, "server.log")
DEFAULT_PORT = 8082
STATIC_PORT = 8081
DEFAULT_MODEL = "nvidia_nim/nvidia/nemotron-3-ultra-550b-a55b"
HOST = "127.0.0.1"


def _read_env() -> dict[str, str]:
    """Lee ~/.fcc/.env y retorna un diccionario de claves/valores."""
    env: dict[str, str] = {}
    if os.path.exists(ENV_FILE):
        try:
            with open(ENV_FILE, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    if "=" in line:
                        key, value = line.split("=", 1)
                        env[key.strip()] = value.strip()
        except Exception:  # noqa: BLE001
            pass
    return env


def _write_env(updates: dict[str, str]) -> None:
    """Escribe/actualiza claves en ~/.fcc/.env preservando las demás."""
    os.makedirs(ENV_DIR, exist_ok=True)
    env = _read_env()
    env.update(updates)
    with open(ENV_FILE, "w", encoding="utf-8") as f:
        for k, v in env.items():
            f.write(f"{k}={v}\n")


def _get_port() -> int:
    """Obtiene el puerto configurado en ~/.fcc/.env o el default."""
    env = _read_env()
    try:
        return int(env.get("PORT", str(DEFAULT_PORT)))
    except ValueError:  # noqa: BLE001
        return DEFAULT_PORT


def _find_free_port(start_port: int) -> int:
    """Busca un puerto libre empezando desde start_port."""
    port = start_port
    for _ in range(50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:  # noqa: BLE001
                port += 1
    return start_port


def _port_in_use(port: int) -> bool:
    """Verifica si un puerto está en uso en localhost."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


def _resolve_port() -> int:
    """Resuelve el puerto final: lee de .env, si está en uso busca libre y guarda."""
    configured = _get_port()
    if not _port_in_use(configured):
        return configured
    free = _find_free_port(configured + 1)
    _write_env({"PORT": str(free)})
    return free


PORT = _resolve_port()
BASE_URL = f"http://{HOST}:{PORT}"


class AppAPI:
    """API expuesta a JavaScript mediante pywebview js_api.

    Los métodos se invocan desde la UI como window.pywebview.api.<metodo>(...)
    y se ejecutan en Python, evitando problemas de CORS entre el servidor
    estático (puerto 8081) y el backend FCC (puerto 8082 u otro).
    """

    def get_config(self) -> str:
        """Retorna la configuración actual como JSON string."""
        env = _read_env()
        return json.dumps({
            "port": env.get("PORT", str(DEFAULT_PORT)),
            "has_api_key": bool(env.get("NVIDIA_NIM_API_KEY", "").strip()),
            "model": env.get("MODEL", DEFAULT_MODEL),
        })

    def save_port(self, port: str) -> str:
        """Guarda el puerto del servidor en ~/.fcc/.env."""
        try:
            port = (port or "").strip()
            if not port:
                return "error: Ingresá un puerto válido."
            port_int = int(port)
            if port_int < 1 or port_int > 65535:
                return "error: Puerto fuera de rango (1-65535)."
            _write_env({"PORT": str(port_int)})
            return "ok"
        except ValueError:
            return "error: Puerto inválido."
        except Exception as exc:  # noqa: BLE001
            return f"error: {exc}"

    def save_api_key(self, api_key: str) -> str:
        """Guarda la API key de NVIDIA NIM en ~/.fcc/.env."""
        try:
            api_key = (api_key or "").strip()
            if not api_key:
                return "error: Ingresá una API key válida."
            _write_env({
                "NVIDIA_NIM_API_KEY": api_key,
                "FCC_OPEN_BROWSER": "false",
            })
            return "ok"
        except Exception as exc:  # noqa: BLE001
            return f"error: {exc}"

    def send_chat(self, model: str, message: str) -> str:
        """Envía un mensaje al backend de FCC y retorna la respuesta del asistente."""
        try:
            model = (model or "").strip() or DEFAULT_MODEL
            message = (message or "").strip()
            if not message:
                return "error: Mensaje vacío."

            payload = json.dumps({
                "model": model,
                "messages": [{"role": "user", "content": message}],
                "stream": False,
            }).encode("utf-8")

            req = urllib.request.Request(
                f"{BASE_URL}/v1/chat/completions",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=120) as resp:
                body = resp.read().decode("utf-8")
                data = json.loads(body)

            choices = data.get("choices") or []
            if choices:
                msg = choices[0].get("message") or {}
                content = msg.get("content", "")
                if content:
                    return content
            return "error: No se recibió respuesta del asistente."
        except urllib.error.HTTPError as exc:
            try:
                detail = exc.read().decode("utf-8")
            except Exception:  # noqa: BLE001
                detail = str(exc)
            return f"error: HTTP {exc.code} - {detail}"
        except Exception as exc:  # noqa: BLE001
            return f"error: {exc}"

    def get_logs(self) -> str:
        """Lee el archivo de log del servidor y retorna las entradas como JSON."""
        entries: list[str] = []
        if os.path.exists(LOG_FILE):
            try:
                with open(LOG_FILE, "r", encoding="utf-8", errors="replace") as f:
                    for line in f:
                        line = line.rstrip("\n")
                        if line.strip():
                            entries.append(line)
            except Exception:  # noqa: BLE001
                pass
        return json.dumps({"entries": entries})

    def copy_to_clipboard(self, text: str) -> str:
        """Copia texto al portapapeles de macOS usando pbcopy."""
        try:
            proc = subprocess.run(
                ["pbcopy"],
                input=text,
                text=True,
                capture_output=True,
                timeout=5,
            )
            if proc.returncode == 0:
                return "ok"
            return f"error: pbcopy falló ({proc.returncode})"
        except FileNotFoundError:
            return "error: pbcopy no disponible en este sistema"
        except Exception as exc:  # noqa: BLE001
            return f"error: {exc}"


def _start_fcc_backend() -> None:
    """Lanza el servidor FCC en un hilo daemon (bloquea el hilo)."""
    os.environ.setdefault("FCC_OPEN_BROWSER", "false")
    os.environ["PORT"] = str(PORT)
    from free_claude_code.cli.entrypoints import serve  # noqa: WPS433

    serve(console_logging=False)


def _wait_for_server(port: int, timeout: float = 30.0) -> bool:
    """Espera a que el servidor FCC responda en /health."""
    url = f"http://{HOST}:{port}/health"
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.5) as resp:
                if resp.status == 200:
                    return True
        except Exception:  # noqa: BLE001
            time.sleep(0.5)
    return False


def _start_static_server(static_port: int) -> None:
    """Sirve index.html desde el bundle en el puerto indicado."""
    index_path = _resource_path("index.html")
    dir_path = os.path.dirname(os.path.abspath(index_path))

    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=dir_path, **kwargs)

        def log_message(self, format, *args):  # noqa: A002
            pass  # silenciar logs de acceso

    with socketserver.TCPServer(("127.0.0.1", static_port), Handler) as httpd:
        httpd.serve_forever()


def _resource_path(filename: str) -> str:
    """Encuentra un archivo de recurso dentro del bundle o en desarrollo."""
    if getattr(sys, "frozen", False):
        bundle_dir = os.path.dirname(sys.executable)
        resource_dir = os.path.join(os.path.dirname(bundle_dir), "Resources")
        path = os.path.join(resource_dir, filename)
        if os.path.exists(path):
            return path
    path = os.path.join(_REPO_ROOT, filename)
    if os.path.exists(path):
        return path
    return filename


_CONFIG_HTML = """<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Free Claude Code for Mac - Configuración</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #f5f5f7; color: #1d1d1f; display: flex; align-items: center; justify-content: center; min-height: 100vh; }
  .card { background: #ffffff; border: 1px solid #d2d2d7; border-radius: 16px; padding: 40px; width: 100%; max-width: 440px; box-shadow: 0 10px 30px rgba(0,0,0,0.08); }
  h1 { font-size: 24px; font-weight: 600; margin-bottom: 8px; letter-spacing: -0.5px; }
  p { font-size: 14px; color: #86868b; margin-bottom: 24px; line-height: 1.5; }
  .form-group { margin-bottom: 16px; }
  label { display: block; font-size: 13px; font-weight: 500; margin-bottom: 8px; color: #1d1d1f; }
  input[type="password"], input[type="text"] { width: 100%; padding: 12px 14px; font-size: 14px; border: 1px solid #d2d2d7; border-radius: 8px; background: #f5f5f7; color: #1d1d1f; outline: none; transition: border-color 0.2s; }
  input[type="password"]:focus, input[type="text"]:focus { border-color: #007aff; background: #ffffff; }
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
  <p>Bienvenido. Para comenzar, ingresá tu API key de NVIDIA NIM y confirmá el puerto del servidor.</p>
  <div class="form-group">
    <label for="apiKey">API Key de NVIDIA NIM</label>
    <input type="password" id="apiKey" placeholder="sk-… o tu clave de build.nvidia.com">
  </div>
  <div class="form-group">
    <label for="port">Puerto del servidor</label>
    <input type="text" id="port" placeholder="8082">
  </div>
  <button id="saveBtn">Guardar y continuar</button>
  <div id="error"></div>
  <div id="status"></div>
  <div class="hint">¿No tenés una key? Conseguila en <a href="https://build.nvidia.com/" target="_blank">build.nvidia.com</a></div>
</div>
<script>
  const btn = document.getElementById('saveBtn');
  const input = document.getElementById('apiKey');
  const portInput = document.getElementById('port');
  const error = document.getElementById('error');
  const status = document.getElementById('status');

  btn.addEventListener('click', async () => {
    const key = input.value.trim();
    const port = portInput.value.trim();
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
      if (port) {
        const portResult = await window.pywebview.api.save_port(port);
        if (portResult !== 'ok') {
          error.textContent = 'Error al guardar puerto: ' + portResult;
          error.style.display = 'block';
          btn.disabled = false;
          btn.textContent = 'Guardar y continuar';
          return;
        }
      }
      const result = await window.pywebview.api.save_api_key(key);
      if (result === 'ok') {
        status.textContent = 'Guardado. Iniciando app...';
        status.style.display = 'block';
        setTimeout(() => {
          window.close();
        }, 600);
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


def _open_config_window() -> None:
    """Abre una ventana nativa de macOS para configurar la API key y puerto."""
    try:
        import webview  # pywebview: WebKit nativo de macOS
    except Exception:  # pywebview no instalado: fallback a navegador (solo dev)
        import webbrowser
        print("pywebview no disponible.")
        webbrowser.open("https://build.nvidia.com/")
        return

    api = AppAPI()
    webview.create_window(
        title="Free Claude Code for Mac - Configuración",
        html=_CONFIG_HTML,
        width=480,
        height=620,
        resizable=False,
        min_size=(440, 580),
        text_select=False,
        js_api=api,
    )
    webview.start(debug=False, gui="cocoa")


def _open_admin_window(static_url: str) -> None:
    """Abre la ventana principal de la app (index.html servido estáticamente)."""
    try:
        import webview  # pywebview: WebKit nativo de macOS
    except Exception:  # pywebview no instalado: fallback a navegador (solo dev)
        import webbrowser
        print(f"pywebview no disponible. Abre manualmente: {static_url}")
        webbrowser.open(static_url)
        return

    api = AppAPI()
    webview.create_window(
        title="Free Claude Code for Mac",
        url=static_url,
        width=1150,
        height=800,
        resizable=True,
        min_size=(850, 550),
        text_select=False,
        js_api=api,
    )
    webview.start(debug=False, gui="cocoa")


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


def main() -> None:
    # 1. Resolver puerto: lee de ~/.fcc/.env, si está en uso busca libre y guarda.
    port = _resolve_port()
    os.environ["PORT"] = str(port)
    os.environ.setdefault("FCC_OPEN_BROWSER", "false")

    # 2. Determinar puerto del servidor estático (UI).
    static_port = STATIC_PORT
    if _port_in_use(static_port):
        static_port = _find_free_port(static_port + 1)

    # 3. Arrancar el backend FCC en hilo daemon.
    backend = threading.Thread(
        target=_start_fcc_backend, daemon=True, name="fcc-backend"
    )
    backend.start()

    # 4. Arrancar el servidor estático para la UI en hilo daemon.
    static = threading.Thread(
        target=lambda: _start_static_server(static_port),
        daemon=True,
        name="fcc-static",
    )
    static.start()

    # 5. Esperar a que el backend FCC esté listo (no bloqueante crítico).
    _wait_for_server(port)

    # 6. Mostrar ventanas nativas.
    if not _has_api_key():
        _open_config_window()  # bloquea hasta que se cierra la ventana de config
    _open_admin_window(f"http://{HOST}:{static_port}/")


if __name__ == "__main__":
    main()
