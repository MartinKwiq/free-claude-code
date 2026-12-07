# Diseño: Free Claude Code — App nativa de macOS (sin terminal, sin navegador)

## Objetivo

Convertir Free Claude Code en una aplicación nativa de macOS (`.app`) que el usuario pueda descargar e instalar como cualquier app de Mac App Store:

- **Sin terminal**: el usuario no escribe comandos.
- **Sin navegador**: la interfaz es una ventana nativa de macOS, no una página web en localhost.
- **Autoinstalador**: todo lo necesario (Python 3.13, venv, dependencias, configuración) se instala al lanzar la app por primera vez.
- **Registro de eventualidades**: un panel interno ("Registro") guarda errores, arranques, cambios de configuración y diagnósticos para soporte.

---

## Arquitectura de la app

```
Free Claude Code.app/
├── Contents/
│   ├── MacOS/
│   │   └── fcc-app-bin          # Ejecutable nativo (PyInstaller / py2app)
│   ├── Resources/
│   │   ├── python/              # Python 3.13 embebido (framework)
│   │   ├── venv/                # Entorno virtual con dependencias
│   │   ├── src/                 # Código de free-claude-code
│   │   ├── icon.icns            # Ícono de la app
│   │   └── default_settings.env # Configuración por defecto
│   └── Info.plist
```

- El ejecutable nativo lanza el backend de FCC (FastAPI + uvicorn) en un puerto local **sin abrir el navegador**.
- La UI nativa de macOS (SwiftUI o PyQt/PySide) se conecta al backend local por HTTP.
- Todo corre en `localhost`; nada sale a internet excepto las llamadas a los proveedores de IA (NVIDIA NIM, etc.).

---

## Flujo de primer lanzamiento

1. El usuario abre `Free Claude Code.app` desde la carpeta de Aplicaciones.
2. La app detecta si ya está inicializada:
   - **No**: muestra un asistente de configuración (idioma, carpeta de trabajo, API Key de NVIDIA NIM).
   - **Sí**: abre la ventana principal directamente.
3. El backend se inicia silenciosamente en segundo plano.
4. La ventana principal muestra el estado del servidor (Online / Offline) y el acceso a las funciones.

---

## Diseño de la interfaz (ventana principal)

### Barra de título
- Ícono de la app + "Free Claude Code"
- Botones de macOS (cerrar, minimizar, maximizar)

### Barra lateral (izquierda)
- **Estado del servidor**: verde = en línea, rojo = detenido
- Botón: "Iniciar servidor" / "Detener servidor"
- **Proveedores**: NVIDIA NIM (configurar API Key)
- **Registro**: panel de eventos y errores (ver más abajo)
- **Ajustes**: configuración general

### Área principal (centro)

Vista por defecto — "Panel de control":

```
┌─────────────────────────────────────────────────────────┐
│  Free Claude Code                                       │
│  Servidor: ● En línea  |  Puerto: 8082  |  Versión: X   │
├─────────────────────────────────────────────────────────┤
│                                                         │
│  [ Iniciar servidor ]  [ Detener servidor ]             │
│                                                         │
│  --- Configuración rápida ---                           │
│  API Key de NVIDIA NIM: [________________] [Guardar]    │
│  Carpeta de proyectos:    [/Users/.../proyectos] [Examinar] │
│                                                         │
│  --- Integraciones ---                                  │
│  Claude Code:    [Conectar]                             │
│  Codex:          [Conectar]                             │
│                                                         │
│  --- Registro de eventos ---                            │
│  10:15  App iniciada                                    │
│  10:16  Servidor en línea (puerto 8082)                 │
│  10:17  API Key de NVIDIA NIM configurada               │
│                                                         │
└─────────────────────────────────────────────────────────┘
```

### Panel de "Registro" (eventualidades)

Pestaña accesible desde la barra lateral. Muestra una lista cronológica con:
- Fecha y hora
- Nivel (INFO, WARNING, ERROR)
- Mensaje
- Botón "Copiar al portapapeles" para enviar al soporte

Ejemplo:
```
14:32  ERROR  No se pudo conectar a NVIDIA NIM: API Key inválida
14:30  INFO   Servidor iniciado en puerto 8082
14:29  INFO   App lanzada por primera vez
```

Esto cumple el requisito de "tener un registro de este tipo de eventualidades".

---

## Configuración (sin terminal)

Toda la configuración se edita desde la app:

| Ajuste | Dónde se edita | Valor por defecto |
|--------|----------------|-------------------|
| API Key NVIDIA NIM | Ajustes > Proveedores | (vacío, requerido para voz) |
| Carpeta de trabajo | Ajustes > General | ~/Documentos/fcc |
| Puerto del servidor | Ajustes > Avanzado | 8082 |
| Iniciar al abrir sesión | Ajustes > General | Desactivado |
| Abrir navegador | Ajustes > Avanzado | **Nunca** (requisito del usuario) |

---

## ¿Cómo se empaqueta?

1. **py2app** o **PyInstaller** para construir el `.app` a partir del código Python existente.
2. Se incluye un Python 3.13 embebido (el iMac 2010 no puede instalar Python 3.14, pero sí 3.13).
3. Las dependencias se instalan en el `venv` dentro del `.app` durante el build.
4. El resultado es un solo archivo `Free Claude Code.app` que el usuario arrastra a `/Aplicaciones`.

---

## Versión de Windows (etapa 2)

- Se construirá como `.exe` (instalador de Windows) usando la misma estrategia: Python embebido + PyInstaller.
- **No depende del navegador**: UI nativa de Windows (WPF, WinForms o PyQt).
- El código de backend es el mismo; solo cambia la capa de empaquetado y UI nativa.

---

## Próximos pasos (pendiente de tu aprobación)

1. **Tú revisas este diseño** y me dices qué cambiar (colores, flujo, nombres, qué pantallas incluir).
2. Yo construyo el `.app` de macOS con el diseño aprobado.
3. Tú pruebas en tu iMac 2010.
4. En una segunda etapa, hacemos la versión de Windows.

---

¿Te parece bien este diseño? ¿Hay algo que quieras agregar, quitar o cambiar antes de que lo construya?
