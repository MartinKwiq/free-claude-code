"""Build script para Free Claude Code for Mac (.app) usando py2app.

Ejecuta esto SOLO en macOS (tu iMac 2010 con macOS Sonoma):

    cd macos_app
    python3.13 -m pip install py2app
    python3.13 setup.py py2app

Resultado: dist/Free Claude Code for Mac.app
"""
import os
import sys

from setuptools import setup

# free_claude_code vive en src/ (raíz del repo), no en macosApp/.
# py2app usa modulegraph, que lee sys.path (no respeta package_dir),
# así que agregamos src/ al path para que encuentre el paquete.
_HERE = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.abspath(os.path.join(_HERE, os.pardir, "src"))
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

APP = ["fcc_app.py"]
# index.html va dentro del bundle como recurso estático (fallback / mockup).
DATA_FILES = ["../index.html"]

OPTIONS = {
    "argv_emulation": False,
    # Paquetes que py2app no detecta automáticamente.
    "packages": [
        "free_claude_code",
        "fastapi",
        "uvicorn",
        "loguru",
        "pydantic",
        "httpx",
        "starlette",
    ],
    "includes": ["webview"],
    # Ícono de la app: convertir fcc-logo.svg a fcc-logo.icns en macOS y
    # descomentar la siguiente linea (colocar fcc-logo.icns junto a setup.py).
    # "iconfile": "fcc-logo.icns",
    "plist": {
        "CFBundleName": "Free Claude Code for Mac",
        "CFBundleDisplayName": "Free Claude Code for Mac",
        "CFBundleIdentifier": "com.freeclaudecode.mac",
        "CFBundleVersion": "1.0.0",
        "CFBundleShortVersionString": "1.0.0",
        "NSHighResolutionCapable": True,
        "NSRequiresAquaSystemAppearance": False,
        "LSUIElement": False,  # True si no quieres que aparezca en el Dock
    },
}

setup(
    app=APP,
    data_files=DATA_FILES,
    options={"py2app": OPTIONS},
)
# Las dependencias (pywebview, fastapi, uvicorn, loguru, pydantic, httpx,
# py2app) se instalan por separado con: pip install -r requirements-app.txt
