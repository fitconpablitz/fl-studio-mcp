# Notas

Notas de campo de `fl-studio-mcp`, medidas sobre **FL Studio 2026.2 (build 5708)**
Producer Edition, macOS (Apple Silicon), diciembre de 2026. La versión en inglés
está en [NOTES.md](NOTES.md).

Esto es lo que costó averiguar: explica las decisiones de diseño, lo que se
descartó y por qué.

## 1. Dos carriles y una regla: nunca quitarle el foco al usuario

| Carril | Transporte | Crea |
| --- | --- | --- |
| Controller MIDI | puerto IAC, nota 127, archivos JSON de comando/respuesta | mixer, canales, patrones, playlist, transporte, parámetros de plugins |
| Script del piano roll | cola JSON + atajo de teclado | notas, acordes, melodías, armonías |

Los dos carriles hablan con el **proceso** de FL Studio, nunca con su ventana:

- El controller se ejecuta dentro de FL en cuanto llega la nota MIDI: da igual qué
  app esté al frente.
- El script del piano roll se lanza con un **Cmd+Opt+Y** sintético enviado con
  `CGEventPostToPid`, que entrega el evento a la cola interna de FL. Funciona con
  FL detrás de otras ventanas y en otro escritorio de macOS.
- `fl_project_save` envía **Cmd+S** igual. Antes usaba System Events con
  `set frontmost of fl to true`, que subía la ventana de FL en mitad de lo que
  estuviera haciendo el usuario; ese camino ya no existe.
- `fl_focus_fl_studio` es la única herramienta que sube FL, y sólo si se llama.

`fl_piano_roll_status` expone `fl_foreground`, así que se puede comprobar que la
ventana se quedó en segundo plano mientras corría una automatización.

Si FL ignora el atajo (hay un diálogo abierto, el proyecto está cargando, el piano
roll todavía se está montando), el servidor lo reenvía hasta tres veces. Nunca cae
en activar FL: activarlo arruinaría el objetivo. Si fallan todos los intentos, las
peticiones quedan en cola y la siguiente llamada las procesa.

## 2. El único paso manual: preparar el script del piano roll

FL Studio recuerda el "último script del piano roll" **sólo en memoria**. Nada más
arrancar, *Run last script again* (Cmd+Opt+Y) está deshabilitado y el atajo no hace
nada. Empieza a funcionar cuando ejecutas un script una vez desde
**Piano roll → Tools → Scripting** en esa sesión.

`fl_piano_roll_status` lo publica como `script_primed`: compara la fecha de
modificación de `piano_roll_state.json` con el tiempo que lleva vivo el proceso de
FL. Cuando es `false`, el MCP no pulsa el atajo y te dice que ejecutes el script
una vez, en lugar de fallar en silencio.

### Lo que se comprobó que *no* es posible

Tarde o temprano alguien pregunta por qué ese clic no se puede automatizar. Esto
se probó sobre la instalación real:

- **Ninguna API puede lanzar un script del piano roll.** FL 2026 trae dentro de
  `FLEngine_x64.dylib` un módulo interno llamado `ilmcp` con `storePRScript` y
  `runPRScript` (junto a `addChannel`, `addEffect`, `search_flc_sounds`, que son
  las herramientas del asistente propio de FL). Pero `import ilmcp` lanza
  `ModuleNotFoundError` desde un controller MIDI: el módulo sólo existe en la
  sesión Python que usa el MCP/asistente interno de FL. Con el controller
  reinstalado y recargado, sigue sin verlo.
- **El menú del piano roll no está en el árbol de accesibilidad.** El `AXMenuBar`
  de `OsxFL` expone sólo `File, Edit, Add, Patterns, View, Options, Tools, Help`.
  El menú triangular del piano roll (donde vive *Scripting → ComposeWithLLM*) lo
  dibuja FL, así que no hay nada que pulsar con `AXPress`. Automatizarlo por
  coordenadas serían clics a ciegas dentro del proyecto del usuario.
- **El "último script" no se guarda en disco.** Ni clave en el plist, ni nada en
  `Settings/`, ni en los `.flp`: reiniciar siempre lo borra. Por eso el preparado
  es por sesión y no por proyecto.
- **FL cachea el código del script.** Sustituir `ComposeWithLLM.pyscript` en disco
  no cambia lo que ejecuta Cmd+Opt+Y: la copia cacheada sigue corriendo hasta que
  vuelves a elegir el script en el menú (observado: un script modificado dejó de
  procesarse hasta restaurar los bytes originales).
- **Otros proyectos MCP tampoco lo resuelven.** `karl-andres/fl-studio-mcp`
  automatiza el *disparo* (activar + pulsar); su fork de KindaMAD documenta que el
  paso por el menú sigue siendo necesario una vez por sesión, y ofrece entrada
  MIDI más `general.dumpScoreLog` como camino alternativo para notas (en tiempo
  real, con peor control del timing).

Así que el suelo es un clic de menú por sesión de FL. Todo lo demás es automático.

## 3. Notas sobre el carril del piano roll

- Las notas se escriben en el **piano roll abierto** (patrón y canal activos), el
  mismo sitio que editaría el script del menú.
- El tiempo va en negras; en 4/4 un compás = 4 beats. Una progresión de 128
  compases son 512 beats.
- Las escrituras grandes son seguras: una prueba de 128 compases (4 tramos de 32
  compases con tríadas) encoló 5 peticiones y FL escribió las 384 notas en una
  sola ejecución cuando llegó el atajo.
- El estado exportado (`piano_roll_state.json`) es la fuente de verdad para leer
  las notas: incluye nombres, ticks, duración y velocidad.

## 4. Chuleta de problemas

| Síntoma | Significa | Qué hacer |
| --- | --- | --- |
| `script_primed: false` | FL se reinició; aún no hay nada que repetir | ejecutar **Tools → Scripting → ComposeWithLLM** una vez |
| `triggered: true` + `timed_out: true` | FL no respondió a 3 envíos (ocupado, diálogo, cargando) | reintentar más tarde; la cola está intacta |
| `accessibility_granted: false` | macOS bloquea las teclas sintéticas | dar Accesibilidad a la app de `accessibility_app` y reabrirla |
| `bridge: no response` | el controller no está asignado al puerto IAC | Options → MIDI settings → elegir el puerto → tipo de controller |
| `fl_foreground: true` trabajando en otra app | FL pasó al frente (sólo lo hacen `fl_focus_fl_studio`, `open_project` o el usuario) | nada más que arreglar |

## 5. Historial corto

- 0.5.0 — Cmd+Opt+Y enviado con `CGEventPostToPid`: sin activar FL, sin cambiar de escritorio.
- 0.5.1 — `fl_project_save` también deja de subir FL; el estado informa
  `fl_foreground`; el atajo se reintenta tres veces en vez de caer en activar FL.
