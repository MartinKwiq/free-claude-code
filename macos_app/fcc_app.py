"""Punto de entrada de Free Claude Code for Mac (.app).

Arranca el backend de FCC (FastAPI + uvicorn) en localhost sin abrir el
navegador del sistema y muestra una ventana nativa de macOS (WebKit mediante
pywebview) que aloja la interfaz. Nada de terminal, nada de navegador externo.

Si no existe ~/.fcc/.env con NVIDIA_NIM_API_KEY, se abre primero una ventana
de bienvenida para que el usuario ingrese su API key desde la app misma.
"""

from __future__ import annotations

import os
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
ENV_DIR = os.path.expanduser("~/.fcc")
ENV_FILE = os.path.join(ENV_DIR, ".env")


class ConfigAPI:
    """API expuesta a JavaScript para guardar la API key y configurar la app."""
    def save_api_key(self, api_key: str) -> str:
        """Guarda la API key en ~/.fcc/.env y retorna 'ok' o error."""
        try:
            os.makedirs(ENV_DIR, exist_ok=True)
            lines = [f"NVIDIA_NIM_API_KEY={api_key}\n", "FCC_OPEN_BROWSER=false\n"]
            # Preservar otras variables si ya existen.
            if os.path.exists(ENV_FILE):
                with open(ENV_FILE, "r", encoding="utf-8") as f:
                    existing = f.read()
                preserved = []
                for line in existing.splitlines():
                    if line.startswith("NVIDIA_NIM_API_KEY=") or line.startswith("FCC_OPEN_BROWSER="):
                        continue
                    preserved.append(line)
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


def _wait_for_server(timeout: float = 20.0) -> bool:
    """Espera a que el servidor FCC responda en /admin."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{BASE_URL}/admin", timeout=1.5) as resp:
                if resp.status == 200:
                    return True
        except Exception:  # noqa: BLE001
            time.sleep(0.5)
    return False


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
          window.location.href = 'http://127.0.0.1:8082/admin';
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


def _open_config_window() -> None:
    """Abre una ventana nativa de macOS para configurar la API key."""
    try:
        import webview  # pywebview: WebKit nativo de macOS
    except Exception:  # pywebview no instalado: fallback a navegador (solo dev)
        import webbrowser
        print("pywebview no disponible.")
        webbrowser.open("https://build.nvidia.com/")
        return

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
    webview.start(debug=False, gui="cocoa")


def _open_admin_window() -> None:
    """Abre la ventana principal de administración de FCC."""
    try:
        import webview  # pywebview: WebKit nativo de macOS
    except Exception:  # pywebview no instalado: fallback a navegador (solo dev)
        import webbrowser
        url = f"{BASE_URL}/admin"
        print(f"pywebview no disponible. Abre manualmente: {url}")
        webbrowser.open(url)
        return

    _wait_for_server()
    webview.create_window(
        title="Free Claude Code for Mac",
        url=f"{BASE_URL}/admin",
        width=1100,
        height=750,
        resizable=True,
        min_size=(800, 500),
        text_select=False,
    )
    webview.start(debug=False, gui="cocoa")


def main() -> None:
    if _has_api_key():
        # Ya hay configuración: iniciar backend y abrir admin directo.
        backend = threading.Thread(target=_start_fcc_backend, daemon=True, name="fcc-backend")
        backend.start()
        _open_admin_window()
    else:
        # Primera vez: pantalla de configuración, luego backend y admin.
        _open_config_window()
        backend = threading.Thread(target=_start_fcc_backend, daemon=True, name="fcc-backend")
        backend.start()
        _open_admin_window()


if __name__ == "__main__":
    main()
