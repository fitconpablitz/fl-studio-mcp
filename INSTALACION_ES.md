# Instalación de FL Studio MCP (guía para OpenCode / Claude)

> **Cómo usar este archivo:** adjúntalo (o pega su contenido) en OpenCode o
> Claude y escribe: *“Sigue las instrucciones de este archivo para instalar FL
> Studio MCP paso a paso.”* El asistente ejecutará los comandos y te pedirá los
> datos o permisos que necesite.

> **Para el asistente de IA:** este archivo es un procedimiento de instalación.
> Ejecútalo paso a paso en la máquina del usuario, verificando cada resultado.
> No inventes rutas ni versiones. Pide confirmación antes de sobrescribir
> configuraciones existentes. Al terminar, demuestra que funciona llamando a
> `fl_health`.

**Objetivo:** instalar el servidor MCP que controla FL Studio 2026 en macOS en
vivo, conectarlo a OpenCode o Claude Desktop y verificar el puente MIDI.

**Repositorio:** <https://github.com/fitconpablitz/fl-studio-mcp>

**Notas técnicas:** [NOTES_ES.md](NOTES_ES.md) (español) ·
[NOTES.md](NOTES.md) (English). Explican por qué el MCP nunca trae FL al frente y
por qué el script del piano roll necesita un clic por sesión.

**Requisitos**

- macOS (Apple Silicon o Intel)
- FL Studio 2026 instalado (funciona con la API de scripting de FL 20.7+)
- Python 3.10 o superior (`python3 --version`)
- Git
- Permiso para escribir en `~/Documents`

---

## Paso 1 — Clonar el repositorio

Usa una ruta **sin espacios** para evitar problemas:

```bash
git clone https://github.com/fitconpablitz/fl-studio-mcp.git ~/Documents/fl-studio-mcp
cd ~/Documents/fl-studio-mcp
```

Verifica que existan `pyproject.toml` y `src/fl_studio_mcp/server.py`.

## Paso 2 — Crear el entorno e instalar

```bash
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -e .
```

Verifica:

```bash
.venv/bin/python -c "import fl_studio_mcp; print(fl_studio_mcp.__version__)"
```

Debe imprimir `0.4.0` (o la versión instalada) sin errores de dependencias.

## Paso 3 — Instalar los scripts dentro de FL Studio

```bash
./scripts/install_controller.sh
```

Debe copiar dos scripts:

```text
~/Documents/Image-Line/FL Studio/Settings/Hardware/FLStudioMCP/device_FLStudioMCP.py
~/Documents/Image-Line/FL Studio/Settings/Piano roll scripts/ComposeWithLLM.pyscript
```

Comprueba que existan:

```bash
ls -l "$HOME/Documents/Image-Line/FL Studio/Settings/Hardware/FLStudioMCP/device_FLStudioMCP.py"
ls -l "$HOME/Documents/Image-Line/FL Studio/Settings/Piano roll scripts/ComposeWithLLM.pyscript"
```

> Alternativa: más adelante puedes pedir a la IA que llame a
> `fl_install_controller` y `fl_piano_roll_install`, que hacen lo mismo desde el
> servidor.

## Paso 4 — Activar el IAC Driver en macOS

1. Abre **Audio MIDI Setup** (`/System/Applications/Utilities/Audio MIDI Setup.app`).
2. Menú **Ventana → Mostrar estudio MIDI**.
3. Selecciona **IAC Driver**.
4. Marca **El dispositivo está en línea**.
5. Asegúrate de que exista al menos un bus (por ejemplo `Bus 1`).

Sin este paso el servidor no puede enviar el trigger MIDI.

## Paso 5 — Asignar el controller en FL Studio

1. Abre FL Studio.
2. Ve a **Options → MIDI settings**.
3. En la lista **Input**, selecciona el puerto **IAC Driver Bus 1**.
4. Actívalo.
5. En **Controller type**, elige **FL Studio MCP Controller**.
6. Si no aparece, pulsa **Refresh device list**.
7. Cierra la ventana.

No uses el controller antiguo `FL Studio MCP Bridge` si existe: está obsoleto.

## Paso 6 — Activar composición en el piano roll

1. En FL Studio, selecciona un canal y abre su **Piano roll**.
2. Ve a **Tools → Scripting → ComposeWithLLM** y ejecútalo una vez **por cada
   sesión de FL Studio**. FL solo recuerda el último script mientras está
   abierto: si reinicias FL, "Run last script again" no repite nada hasta que
   vuelvas a elegir un script. `fl_piano_roll_status` lo indica en
   `script_primed`.
3. Si no das permiso de **Accesibilidad**, no pasa nada: las tools encolan las
   notas y tú pulsas **Cmd+Opt+Y** en el piano roll, o usas el menú.

### Permiso de Accesibilidad (disparo automático)

Para que el agente pulse Cmd+Opt+Y por ti, macOS exige Accesibilidad. **La app
normalmente NO aparece en la lista** hasta que la pides, y cuando el intento es
silencioso macOS lo deniega sin mostrarla. Se añade a mano:

1. Pide al agente: *“llama a `fl_piano_roll_status`”* y copia el valor de
   `accessibility_app`. Es la ruta exacta de la app que ejecuta el MCP, por
   ejemplo `/Applications/OpenCode.app`. Funciona aunque la app tenga otro
   nombre visible.
2. Abre **Ajustes del Sistema → Privacidad y seguridad → Accesibilidad**.
3. Pulsa **+** (te pedirá la contraseña), luego **Cmd+Shift+G**, pega la ruta y
   pulsa **Añadir**.
4. Comprueba que el interruptor esté **activado** y **cierra y vuelve a abrir la
   app**: el permiso se aplica al arrancar el proceso.

Si la respuesta dice `triggered: true` pero `timed_out: true`, el atajo se envió
tres veces pero FL no alcanzó a ejecutar el script (proyecto pesado, un diálogo
abierto o el script cargando). Mira `fl_piano_roll_status`: si `script_primed` es
`false` ejecuta **Tools → Scripting → ComposeWithLLM** una vez; si
`script_installed` es `false` llama a `fl_piano_roll_install`. En cualquier caso las
peticiones quedan en cola y se escriben la próxima vez que el script se ejecute.

### FL en segundo plano, sin robarte el foco

Todas las automatizaciones apuntan al **proceso** de FL, no a su ventana:

- El atajo del piano roll (Cmd+Opt+Y) y el guardado (`fl_project_save`, Cmd+S) se
  envían con CoreGraphics directamente al proceso, así que funcionan con FL
  detrás de otras ventanas o en otro escritorio de macOS.
- Puedes seguir trabajando mientras el agente escribe notas, toca el mixer o
  guarda el proyecto. `fl_piano_roll_status` incluye `fl_foreground` para
  comprobar que FL se quedó atrás.
- Si FL ignora el atajo (diálogo abierto, proyecto cargando), el servidor lo
  reintenta tres veces; nunca trae FL al frente.
- `fl_focus_fl_studio` es la única herramienta que sube la ventana de FL, y sólo
  si la llamas tú.

> El atajo Cmd+Opt+Y reejecuta el último script del piano roll. Si cambias de
> canal o de patrón, vuelve a ejecutar ComposeWithLLM desde el menú.

Ese primer clic por sesión no se puede automatizar de forma fiable, y está
comprobado: FL 2026 trae un módulo interno `ilmcp` con `runPRScript`, pero sólo
existe dentro de la sesión propia de FL (`import ilmcp` da `ModuleNotFoundError`
desde un controller script), y el menú *Tools → Scripting* del piano roll lo dibuja
FL, así que no aparece en el árbol de accesibilidad de macOS. Después de ese clic,
el atajo funciona hasta que reinicies FL. Los detalles están en
[NOTES_ES.md](NOTES_ES.md).

## Paso 7 — Conectar el servidor al cliente MCP

### Opción A — OpenCode (recomendado)

Edita o crea el archivo global:

```text
~/.config/opencode/opencode.json
```

Si ya existe, **fusiona** la clave `mcp.servers` sin borrar el resto. Ejemplo
completo:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "servers": {
      "fl-studio": {
        "type": "local",
        "command": [
          "/Users/TU_USUARIO/Documents/fl-studio-mcp/.venv/bin/fl-studio-mcp"
        ],
        "cwd": "/Users/TU_USUARIO/Documents/fl-studio-mcp",
        "protocol": "legacy",
        "environment": {
          "FL_STUDIO_MCP_MIDI_PORT": "Driver IAC Bus 1"
        }
      }
    }
  }
}
```

Sustituye `TU_USUARIO` por el nombre real. `protocol: "legacy"` es necesario
porque el servidor usa el handshake clásico de MCP (`mcp<2`). OpenCode recarga
la configuración sola; si no, ejecuta `/reload`. **No hace falta reiniciar.**

### Opción B — Claude Desktop

Edita o crea:

```text
~/Library/Application Support/Claude/claude_desktop_config.json
```

Fusiona esta clave:

```json
{
  "mcpServers": {
    "fl-studio": {
      "command": "/Users/TU_USUARIO/Documents/fl-studio-mcp/.venv/bin/fl-studio-mcp",
      "env": {
        "FL_STUDIO_MCP_MIDI_PORT": "Driver IAC Bus 1"
      }
    }
  }
}
```

Cierra y vuelve a abrir Claude Desktop para que arranque el servidor.

## Paso 8 — Verificar

Con FL Studio abierto y el controller asignado, pide al asistente:

```text
Llama a fl_health
```

Resultado esperado:

```json
{
  "midi_port_open": true,
  "port_name": "Driver IAC Bus 1",
  "controller_installed": true,
  "fl_running": true,
  "bridge": "ok",
  "fl_version": "Producer Edition v26.2 ...",
  "ticks_per_bar": 384,
  "ticks_per_beat": 96
}
```

Si `bridge` es `"ok"`, la instalación terminó.

Prueba funcional rápida (no destructiva):

```text
Llama a fl_arrangement_list_markers
```

Debe devolver una lista JSON (puede estar vacía).

---

## Uso rápido

### Crear la estructura de canción

Pide:

```text
Crea la estructura Intro 4, Chorus 4, Bridge 4, Chorus 4, Outro 4
empezando en el compás 0
```

La tool `fl_create_arrangement_structure` coloca marcadores en los compases
`0, 4, 8, 12, 16`. En 4/4 con 96 PPQ cada compás son 384 ticks.

También puedes indicar secciones explícitas:

```json
{
  "sections": [
    {"name": "Intro", "bars": 4},
    {"name": "Verse", "bars": 8},
    {"name": "Chorus", "bars": 8}
  ],
  "start_bar": 0
}
```

### Componer acordes, melodías y armonías

Abre el **Piano roll** del canal donde quieras escribir. El agente puede generar
la música o escribirla él mismo.

Idea completa en un solo paso (acordes + bajo + melodía + armonía):

```text
Arma una idea en La menor con la progresión i-VI-III-VII, 4 compases,
y usa la semilla 7
```

Eso llama a `fl_compose_idea` con:

```json
{
  "progression": "i-VI-III-VII",
  "key": "A",
  "scale": "minor",
  "bars": 4,
  "seed": 7
}
```

Tools disponibles:

| Tool | Para qué |
| --- | --- |
| `fl_compose_idea` | Todo junto: acordes, bajo, melodía y armonía |
| `fl_compose_chords` | Progresión de acordes con números romanos |
| `fl_compose_melody` | Melodía reproducible con `seed` |
| `fl_compose_harmony` | Terceras, sextas u octavas diatónicas |
| `fl_compose_score` | Score completo escrito por el agente, por capas |
| `fl_piano_roll_add_notes` | Notas sueltas |
| `fl_piano_roll_state` | Leer lo que hay en el piano roll |
| `fl_piano_roll_focus` | Mostrar/enfocar el piano roll (solo para el atajo manual) |

El tiempo se mide en **negras** (beats): en 4/4 un compás son 4 negras. Cada
nota usa `{"midi": 60, "time": 0, "duration": 1, "velocity": 0.8}`.

> El recurso `fl://composition` lista todas las escalas y tipos de acorde
> disponibles, por si quieres pedir algo concreto (dórico, mixolidio, maj7,
> sus4, blues...).

Si `auto_trigger` falla por permisos, las notas quedan en cola. Pulsa
**Cmd+Opt+Y** en el piano roll o llama a `fl_piano_roll_trigger`.

### Transporte, mixer, canales, plugins

Ejemplos de peticiones:

- “Dale play y luego stop”
- “Pon el track 3 del mixer a volumen 0.85 y paneado a la izquierda”
- “Lista los canales y sus volúmenes”
- “Cambia el nombre del patrón 1 a ‘Beat’”
- “Sube el parámetro 4 del plugin del canal 0 a 0.7”
- “Haz undo”

### Cobertura completa de la API

- `fl_api_modules`: módulos disponibles.
- `fl_api_list(module)`: lista todas las funciones de un módulo.
- `fl_api_call(module, function, args, kwargs)`: ejecuta cualquier función.

Ejemplo:

```json
{
  "module": "arrangement",
  "function": "currentTime",
  "args": [0]
}
```

### Agrupar pistas del playlist

La API de FL Studio **no permite crear grupos por código**. La tool
`fl_playlist_group_tracks` valida las pistas, escribe un plan y devuelve los
pasos manuales:

1. Selecciona las pistas en el playlist.
2. Clic derecho en la cabecera de la pista que será parte del grupo.
3. Elige **Group with above track**.

Si la pista superior es la 1, primero mueve una pista vacía desde abajo por
encima de la pista 1 y agrupa debajo de ella.

---

## Solución de problemas

| Síntoma | Causa / solución |
| --- | --- |
| `bridge: "no response"` | FL no está abierto, el IAC no está online, o el controller no está asignado al input IAC. Revisa pasos 4 y 5. |
| `No MIDI output ports found` | Activa el IAC Driver en Audio MIDI Setup. |
| El puerto tiene otro nombre | Ejecuta `fl_midi_list_ports` y define `FL_STUDIO_MCP_MIDI_PORT` con el nombre exacto. |
| `Timeout` persistente | Pulsa **Refresh device list** en FL y vuelve a seleccionar **FL Studio MCP Controller**. |
| Error `SystemError ... FileIO ... NULL` | Estás usando un script antiguo. Reinstala con `./scripts/install_controller.sh` y reinicia FL. |
| `fl_project_save` falla | macOS requiere permiso de **Accesibilidad** para la app que ejecuta AppleScript (Terminal u OpenCode). |
| Los marcadores no se ven lejos | Un proyecto vacío tiene duración corta; añade clips o extiende la canción. |
| Los marcadores se duplican | La API no tiene borrar marcadores. Usa `fl_undo` o bórralos a mano. |
| Las notas no aparecen en el piano roll | Ejecuta `fl_piano_roll_status`; si falta el script, `fl_piano_roll_install`. Luego abre el piano roll y ejecuta **Tools → Scripting → ComposeWithLLM** una vez. |
| `Cmd+Opt+Y` no hace nada tras reiniciar FL | FL pierde el "último script" al reiniciarse. `script_primed: false` lo delata: ejecuta **Tools → Scripting → ComposeWithLLM** una vez en esta sesión. La cola no se pierde. |
| `timed_out: true` con `triggered: true` | FL no respondió a 3 envíos del atajo (ocupado o con un diálogo). | Reintenta después: la cola sigue intacta. |
| FL se subió al frente solo | Sólo lo hacen `fl_focus_fl_studio`, `open_project` o el usuario. | No uses esas tools si no quieres cambiar de ventana; el resto corre en segundo plano. |
| `trigger_error` menciona Accesibilidad | Da permiso de **Accesibilidad** a OpenCode/Terminal, o usa `auto_trigger=False` y pulsa **Cmd+Opt+Y**. |
| Las notas van al patrón equivocado | El script escribe en el piano roll abierto. Selecciona el canal/patrón correcto antes de componer. |
| Claude no ve las tools | Cierra Claude Desktop por completo y vuelve a abrirlo (solo lee la config al iniciar). |

## Actualizar

```bash
cd ~/Documents/fl-studio-mcp
git pull
.venv/bin/pip install -e .
./scripts/install_controller.sh
```

Reinicia FL Studio o vuelve a seleccionar el controller para recargar el script.

## Desinstalar

1. Elimina la entrada `fl-studio` de la configuración del cliente MCP.
2. Borra `~/Documents/Image-Line/FL Studio/Settings/Hardware/FLStudioMCP/`.
3. Borra `~/Documents/Image-Line/FL Studio/Settings/Piano roll scripts/ComposeWithLLM.pyscript`
   (y sus archivos `mcp_*.json` / `piano_roll_state.json`).
4. Borra la carpeta del repositorio y su `.venv`.

## Notas

- Todo el control es local: MIDI por IAC + archivos JSON en la carpeta de FL.
- No se envía audio ni datos del proyecto a Internet.
- Probado en FL Studio 2026.2 (Producer Edition v26.2 build 5708), macOS,
  puerto `Driver IAC Bus 1`.
- La integración de composición (`ComposeWithLLM`) está basada en
  [karl-andres/fl-studio-mcp](https://github.com/karl-andres/fl-studio-mcp), que
  a su vez parte de [calvinw/fl-studio-mcp](https://github.com/calvinw/fl-studio-mcp).
