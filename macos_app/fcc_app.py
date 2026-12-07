"""Punto de entrada de Free Claude Code for Mac (.app).

Arranca el backend de FCC (FastAPI + uvicorn) en localhost sin abrir el
navegador del sistema y muestra una ventana nativa de macOS (WebKit mediante
pywebview) que aloja la interfaz. Nada de terminal, nada de navegador externo.
"""

from __future__ import annotations

import os
import sys
import threading
import webbrowser  # solo fallback si pywebview falta

# Asegurar que el paquete free_claude_code sea importable desde el bundle.
_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.abspath(os.path.join(_HERE, os.pardir))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

PORT = int(os.environ.get("PORT", "8082"))
HOST = os.environ.get("HOST", "127.0.0.1")


def _start_fcc_backend() -> None:
    """Lanza el servidor FCC en un hilo daemon (bloquea el hilo)."""
    os.environ.setdefault("FCC_OPEN_BROWSER", "false")
    from free_claude_code.cli.entrypoints import serve  # noqa: WPS433

    serve(console_logging=False)


def _open_native_window() -> None:
    """Abre una ventana nativa de macOS apuntando al admin local de FCC."""
    try:
        import webview  # pywebview: WebKit nativo de macOS, no Chrome/Safari
    except Exception:  # pywebview no instalado: fallback a navegador (solo dev)
        url = f"http://{HOST}:{PORT}/admin"
        print(f"pywebview no disponible. Abre manualmente: {url}")
        webbrowser.open(url)
        return

    window = webview.create_window(
        title="Free Claude Code for Mac",
        url=f"http://{HOST}:{PORT}/admin",
        width=1100,
        height=750,
        resizable=True,
        min_size=(800, 500),
        text_select=False,
    )
    webview.start(debug=False, gui="cocoa")  # cocoa = WebKit nativo de macOS


def main() -> None:
    # 1. Arrancar el backend FCC en segundo plano.
    backend = threading.Thread(target=_start_fcc_backend, daemon=True, name="fcc-backend")
    backend.start()

    # 2. Mostrar la ventana nativa (bloquea hasta cerrar la app).
    _open_native_window()


if __name__ == "__main__":
    main()
