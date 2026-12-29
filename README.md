# Magata MazeSolver 2027 · ARES-P2-SIM

Repositorio independiente de investigación para el planificador **ARES-P2**: un núcleo C++17 de políticas de exploración, comparado contra el oráculo Python e integrado en laboratorio con [Rescue Maze Digital Twin](../Robocup/Categorias/Rescue%20Maze/digital%20twin). Desde v0.1.1 el mismo núcleo también se compila a WASM y conduce el robot 3D del visor.

> **Estado:** `v0.1.1` experimental de laboratorio. El planificador nativo está implementado y verificado numéricamente contra el oráculo. Su conexión con el gemelo es una **co-simulación de banco 7×7**, no firmware autónomo del robot físico ni una puntuación oficial de Rescue Maze.

## Resultado comprobable

| Comprobación | Observación | Evidencia |
|---|---|---|
| Paridad Python O ↔ C++17 | **1 584 episodios**, 116 806 llamadas de política, 116 806 planes de salida, 115 222 candidatos seleccionados, **0 discrepancias**, error numérico absoluto máximo **0.0** | [Informe completo](docs/evidencias/paridad-python-cpp.json) |
| Suite automatizada | **9/9 pruebas** aprobadas; incluye humo vigente Python↔C++, exportador determinista, rechazo de tamaño no soportado, integración nativa y paridad nativa↔WASM con el gemelo | `npm test` |
| Integración con gemelo | A 180 s y coste de arista calibrado 4.2 s: las cuatro políticas nativas completan **20 decisiones**, visitan **18 celdas**, regresan al inicio y obtienen **50 puntos de práctica**, LoP 0 | [Resumen](docs/evidencias/benchmark-gemelo-7x7-s2027.json), [informe ARES](docs/evidencias/gemelo-ares-7x7-s2027.json) |
| ARES en el visor | El reactor C++17→WASM reconstruido coincide byte a byte con el distribuido; a 180 s reproduce resumen, decisiones, traza, rutas y celdas del host nativo. En Chromium real a 300 s: 35 decisiones, 32 celdas, 85 puntos de práctica, LoP 0 | [Integración](docs/INTEGRACION_GEMELO.md), [evidencia de interfaz](../Robocup/Categorias/Rescue%20Maze/digital%20twin/docs/evidencias/evidencia-ares-integracion-7x7-s2027-20261229t153249z.json) |

La puntuación anterior es la estimación del banco de práctica del gemelo. **No se compara con el puntaje oficial ni con el oráculo Python**, que miden otra cosa con otros contratos.

## Inicio rápido

Requisitos efectivamente usados: Windows, PowerShell, Node.js 22 o posterior (probado con 26.8.1), Python 3.13, Visual Studio Build Tools MSVC x64 y Zig 0.17.1 (se busca en `../.deps/ziglang/zig.exe` o en `ZIG_EXE`). No hay dependencias npm externas para ejecutar las pruebas. El gemelo debe estar instalado como hermana del repositorio o indicarse con `MAGATA_TWIN_ROOT`.

```powershell
npm test                         # compila host + WASM y ejecuta las 9 pruebas
npm run build:wasm               # reactor wasm32-wasi en build/ares.wasm, sin red
npm run parity:smoke             # 26 episodios Python ↔ C++; ~2.5 s
npm run twin:benchmark           # cuatro políticas sobre el mismo fixture, 180 s
node twin\run_integration.mjs --policy=ares --max-time=180 --move-time=4.2 --out=build\ares.json
python tools\export_twin_map.py --width=7 --height=7 --seed=2027 --output=twin\maps\ares-practica-7x7.json
```

`npm test` ejecuta `tools/build_host.ps1` y `tools/build_wasm.mjs` antes de las pruebas. El ejecutable, WASM de `build/`, objetos y cachés están ignorados por Git y se regeneran. Si el gemelo está en otra ruta:

```powershell
node twin\run_integration.mjs --policy=adaptive --max-time=180 --twin="C:\ruta\digital twin"
```

## Arquitectura

```text
firmware/include/ares/kernel.hpp  +  firmware/src/kernel.cpp   ← políticas C++17 (sin Python)
                  │
        host/main.cpp + host/json_lite.hpp                     ← anfitrión JSONL, no firmware
          ├── tools/parity.py  ↔  oracle/referencia/…           ← paridad numérica O ↔ C++
          ├── twin/ares-pilot.mjs  ↔  Simulation JS del gemelo  ← laboratorio conductual 7×7
          └── firmware/wasm/ares_bridge.cpp → build/ares.wasm  ← reactor para el visor alpha.4
```

- **`firmware/`**: aquí significa *núcleo portable de planificación*, no una imagen para ESP32. `plan_next` elige frontera/objetivo y `plan_exit` calcula el regreso. Las reglas de selección y costes están en la [especificación ARES-P2](docs/especificacion/03_algoritmo_ares_v2.md).
- **`host/`**: proceso nativo que recibe una consulta JSON por línea y devuelve una decisión. Sirve igual para paridad y para el gemelo; no conoce el mapa oculto.
- **`oracle/referencia/`**: simulador y políticas Python heredados de la especificación de trabajo. Se conservan para reproducir la paridad; no son una fuente oficial del certamen ni se afirma que sean código de despliegue del robot.
- **`twin/ares-pilot.mjs`**: guía de movimiento y observación para la API pública heredada del gemelo. El piloto **no es el kernel** y su lazo no está implementado en el microcontrolador.
- **`firmware/wasm/ares_bridge.cpp` y `twin/ares-wasm.mjs`**: puente C ABI del mismo kernel y cargador WASI sin APIs Node. `tools/build_wasm.mjs` usa Zig 0.17.1 y reproduce el WASM de `vendor/ares/ares.wasm` en el gemelo; las pruebas comparan bytes y comportamiento nativo↔WASM.
- **`docs/especificacion/`**: material de trabajo recibido para esta línea. `docs/evidencias/` contiene resultados generados y fechados, no caché.
- **`tools/parity.py`**: suite Python↔C++. Las opciones son `--suite smoke|full`, `--exe` y `--output`.

## Qué significa la integración con el gemelo

La integración parte del gemelo `0.5.0-alpha.3` y se entrega con `0.5.0-alpha.4`, que añade el contrato WASM y la vista ARES. Ambos repositorios se versionan por separado. El runner Node importa `Simulation` determinista de 20 Hz y carga el piloto como programa `.mjs`; por cada decisión lanza el ejecutable C++ nativo mediante JSON. La ruta del visor instancia `build/ares.wasm` en el navegador y usa el mismo piloto adaptado como `src/core/ares-driver.js`. En ambas la locomoción y la física son del gemelo; las decisiones son del kernel C++ real. El detalle de la ruta WASM está en [Integración y protocolo](docs/INTEGRACION_GEMELO.md).

El fixture `twin/maps/ares-practica-7x7.json` se exporta desde un campo normativo Python con semilla 2027. Conserva muros, tipos de baldosa y dos resaltos; **no contiene víctimas**. El piloto mide la máscara de aristas con la telemetría de rangos y reconoce el tipo al entrar. Las fronteras no visitadas sólo exponen su arista de regreso conocida; por ello el mapa observado puede ser optimista acerca de salidas aún no vistas.

Resultados del único fixture, mismo seed y presupuesto:

| Política nativa | Decisiones | Celdas visitadas | Tiempo simulado | Regreso al inicio | LoP | Puntos de práctica |
|---|---:|---:|---:|---|---:|---:|
| `frontier` | 20 | 18 | 180 s | sí | 0 | 50 |
| `density` | 20 | 18 | 180 s | sí | 0 | 50 |
| `ares` | 20 | 18 | 180 s | sí | 0 | 50 |
| `adaptive` | 20 | 18 | 180 s | sí | 0 | 50 |

Desglose de los 50 puntos: 40 netos de baldosas azules (dos eventos de +30 y dos penalizaciones de −10) y 10 de una plateada; cero resaltos acreditados. La pose final es aproximadamente `(0.185, 0.150)` m, dentro de 3.5 cm del centro de inicio. El robot permanece detenido por decisión del piloto y la sesión del gemelo termina por reloj en 180 s.

**Lectura correcta:** las cuatro políticas coinciden en este campo simple sin observaciones de víctima que las diferencien. Esto prueba arranque, locomoción, consultas nativas, espera azul, regreso solicitado por el planificador y presupuesto de tiempo. **No demuestra que ARES sea mejor**, ni rendimiento estadístico. Los tiempos de pared de los informes son ruido de entorno y no se usan para rankear.

Más detalle, opciones y limitaciones: [Integración y protocolo de laboratorio](docs/INTEGRACION_GEMELO.md).

## Límites explícitos

- **No implementado:** firmware completo para ESP32-S3 CAM, máquina de estados física, comunicaciones o control de actuadores del robot real; tampoco el HAL de visión cruda del gemelo 0.5. La guía del adaptador recibe pose, `tileKind`, `onBump` y rangos del banco legacy. No debe etiquetarse como firmware verificado en hardware.
- **No implementado:** lectura de víctimas o kit desde el gemelo, entrega de kits, bonificación de salida oficial o arbitraje reglamentario. El gemelo tiene un compás/campo legado que no equivale a la percepción restringida 0.5.
- **No verificado:** calibración física de motores, fricción o giroscopio; aquí la locomoción es la del gemelo. `moveTime=4.2 s` es una calibración empírica de ese banco, no una constante del robot real.
- **No verificado:** superioridad estadística entre políticas, generalización a otros tamaños, familias, ruido o distribución de víctimas. El adaptador rechaza actualmente mapas distintos de 7×7 antes de simular.
- **Entrada negra:** al no conocer el tipo de una frontera hasta pisarla, una política puede entrar en una negra y producir LoP. Ocurrió en una corrida exploratoria con presupuesto 240 s; no se oculta en la evidencia de 180 s, donde no se cruzó ninguna negra. El adaptador no es un oráculo perfecto del mapa.
- **Licencia de referencia:** el código de planificación y los scripts de este repositorio se publican bajo [MIT](LICENSE). Los archivos bajo `oracle/referencia/` y `docs/especificacion/` son material heredado de trabajo; su licencia de terceros no está establecida por este repositorio.

## Reproducción y publicación

El cuello de botella es la suite de paridad completa (Python + proceso nativo, ~500 s de CPU acumulada en esta máquina), no las pruebas de integración. `npm run parity:smoke` es la comprobación rápida de cada cambio del kernel; la evidencia completa incluye hashes de las fuentes usadas. Para regenerarla:

```powershell
python tools\parity.py --suite full --output docs\evidencias\paridad-python-cpp.json
```

Los cuatro JSON de políticas y el resumen se regeneran con `npm run twin:benchmark`. Consulta [CHANGELOG.md](CHANGELOG.md) para el alcance de esta entrega.
