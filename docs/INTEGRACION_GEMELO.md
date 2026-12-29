# Integración ARES-P2 ↔ Rescue Maze Digital Twin

## 1. Frontera de responsabilidades

Esta guía partió de la integración con el gemelo `0.5.0-alpha.3` (rama `feat/robot-05-camaras-kit`). Desde ARES `v0.1.1` se entrega junto al gemelo `0.5.0-alpha.4`, que incorpora el cargador, el artefacto y el panel descritos en la sección 6. Los repositorios conservan historias independientes.

```text
Sesión real de Simulation del gemelo (20 Hz de control, 200 Hz de física)
   │ snapshot de banco: pose, ranges, tileKind, tileCol/row, onBump, tiempo
   ▼
twin/ares-pilot.mjs — observación, espera azul y guía de movimiento
   │ una consulta JSON por decisión, proceso nativo
   ▼
build/ares_host.exe — kernel C++17 ARES-P2 real
   │ decisión: ruta de exploración o plan de salida
   ▼
robot.drive(v, omega) / robot.stop() del gemelo
```

El gemelo 0.5 usa cámaras raw y firmware WASM. **Esta integración no usa ese firmware ni sus cámaras**: el cargador público de programas `.mjs` del gemelo permite ejecutar el piloto, que a su vez consulta el binario nativo. La locomoción y la percepción de bajo nivel son las del banco legacy del gemelo. Por eso el resultado se describe como co-simulación de laboratorio y nunca como firmware 0.5 autónomo o validación física.

## 2. Fixture y observación

El campo se obtiene del generador normativo con `--width=7 --height=7 --seed=2027 --family=perfecto --scenario=mixto`. El exportador conserva muros, lisa, azul, plateada, negra y resaltos. Convierte la salida en `start` y exporta los resaltos como obstáculos elevados de 0.01 m en sentido NS para que el gemelo pueda validarlos. El fixture versionado no contiene víctimas; los campos de víctima del protocolo se envían con ceros porque el banco de práctica no las modela. No se afirma equivalencia contable entre el oráculo Python y este mapa jugado en el gemelo.

Estimación del piloto:

1. Entra en cada baldosa y registra `kind`, `open_mask`, `visited_order` y número de azules.
2. Mide la máscara con cuatro rangos cuando está centrado y alineado. En el banco, muro ≈ 0.065 m y arista abierta ≥ 0.165 m; el umbral de clasificación es 0.15 m.
3. Al percibir una vecina abierta no visitada crea una frontera hipotética lisa y le asigna **sólo la arista de regreso** al nodo actual. No copia tipo, máscara ni valor del mapa oculto.
4. Al visitarla reemplaza esa hipótesis por la observación real. Si descubre una negra puede provocar LoP; ya ocurrió en la exploración de 240 s. No se presenta el piloto como oráculo perfecto.
5. El perfil numérico lleva el reloj real de misión y un coste medio de arista `moveTime` calibrado en 4.2 s para este banco. No es una medición de fábrica: es el intervalo aproximado entre centros, incluyendo giros y frenado. El gemelo sigue decidiendo la física; el perfil sólo afecta la planificación de plazos.

## 3. Ejecución y salida

```powershell
node twin\run_integration.mjs --policy=ares --max-time=180 --move-time=4.2 --seed=2027 --out=build\ares.json
```

- `--policy`: `frontier`, `density`, `ares` o `adaptive`; se pasa literalmente al kernel.
- `--max-time`: presupuesto en segundos de misión; también se comunica como `profile.time_limit`.
- `--move-time`: coste de arista usado por el kernel; por defecto 4.2 s.
- `--params`: objeto JSON de parámetros admitidos por el host, por ejemplo `--params='{"lambda":2}'`.
- `--twin`, `--map`, `--seed`, `--out`: ruta del gemelo, mapa 7×7, semilla y archivo de informe.
- `ARES_HOST_EXE` permite seleccionar otro ejecutable del mismo protocolo. El runner comprueba respuesta única, estado de salida e id coincidente; ante fallo se detiene.

El informe `magata-ares-twin-integration/1` guarda validez del mapa, SHA-256 del host, del piloto y del mapa, versión del gemelo, configuración, resumen físico/puntaje del gemelo, traza de decisiones, rutas elegidas y celdas observadas. Los campos `summary.events` documentan la cronología de puntos de práctica.

## 4. Resultado canónico observado

Condiciones: mapa 7×7 semilla 2027, semilla de simulación 2027, presupuesto 180 s, perfil de movimiento 4.2 s. La sesión física consume 36 000 ticks de control y termina por tiempo; el piloto ya había decidido regresar y se encontraba detenido en el inicio.

| Política | Candidatos elegidos | Celdas únicas visitadas | Puntos de práctica | Desglose |
|---|---:|---:|---:|---|
| `frontier` | 20 | 18 | 50 | azul 40, plateada 10, resaltos 0 |
| `density` | 20 | 18 | 50 | azul 40, plateada 10, resaltos 0 |
| `ares` | 20 | 18 | 50 | azul 40, plateada 10, resaltos 0 |
| `adaptive` | 20 | 18 | 50 | azul 40, plateada 10, resaltos 0 |

Las trazas son idénticas. El último plan de las cuatro es `found=false`, con ruta de regreso `[0]`, `route_found=true`, `within_time=true`. En la última decisión documentada para ARES, tiempo de misión 154.25 s, la ruta final propuesta es de una arista; el robot llega y se detiene antes de agotar el presupuesto. El reloj del gemelo sigue hasta 180 s porque no se le pide cerrar la sesión antes.

Los 40 puntos azules son netos: el gemelo registra dos concesiones de +30, dos penalizaciones de −10 y las esperas correspondientes. La intervención de espera del piloto es deliberada: al entrar en azul permanece inmóvil 104 ticks de control (5.2 s), margen sobre los 5 s exigidos por el gemelo.

### Por qué no se concluye superioridad

El campo no tiene víctimas ni rangos que permitan diferenciar el valor esperado de las políticas; todas eligen la misma secuencia. El experimento sí verifica que el presupuesto incide en la decisión: con 120 s y coste 4.2 s el planificador renuncia antes a seguir explorando, regresa y obtiene 30 puntos. En una corrida exploratoria con 240 s, el presupuesto permite seguir, el piloto entra en una negra no conocida y el gemelo marca LoP. Esas observaciones describen este banco; no son una ley general.

## 5. Reproducir y ampliar

```powershell
npm test
npm run parity:smoke
npm run twin:benchmark
```

Para añadir otro campo deberá revisarse el límite de 7×7 del piloto: sus dimensiones y coordenadas observadas están especializadas al fixture. También queda pendiente una estrategia de percepción para no entrar a negras, observación de víctimas o kits desde el gemelo y, sobre todo, portar la máquina de estados al firmware del robot real. Nada de eso se declara implementado aquí.

## 6. ARES nativo conduce el robot visible del gemelo

`firmware/wasm/ares_bridge.cpp` exporta la ABI C del mismo objeto C++ `magata::ares`; no reimplementa la política en JavaScript. La compilación reproducible es:

```powershell
npm run build:wasm
# o: node tools/build_wasm.mjs --out=build/ares.wasm
```

Requiere Zig 0.17.1 en `../.deps/ziglang/zig.exe`, `ZIG_EXE` o PATH. El script pasa las rutas relativas canónicas al compilador, usa `-target wasm32-wasi -std=c++17 -O2 -fno-rtti -mexec-model=reactor` y caché bajo `build/`. El reactor de salida pesa **1 518 132 B** y tiene SHA-256 `d36c80e9a198dc5d5b26258f784232047e0ec80e652d9946e6b87cb2230062ef`, idéntico al artefacto de distribución del gemelo. Los binarios de `build/` continúan siendo regenerables e ignorados por Git.

El módulo ES sin APIs Node `twin/ares-wasm.mjs` compila e instancia el reactor con pilas WASI de retorno, llama a `_initialize` y traduce cada consulta a `ares_reset`, carga de celdas/visitas/perfil/configuración y evaluación. Devuelve la misma decisión de exploración o salida que el host. El gemelo sirve una copia versionada en `vendor/ares/ares.wasm` y su adaptador de banco es `src/core/ares-driver.js`.

```text
Navegador: app.js → fetch vendor/ares/ares.wasm → WebAssembly.instantiate
    → createAresDriver(robot del gemelo, kernel.evaluate)
    → decisión/ruta ARES → robot.drive/stop → física + robot 3D + estela
```

La ruta del visor mantiene las mismas fronteras que el host: el piloto observa tipos al entrar, infiere aristas abiertas con ToF y pide una agenda al kernel. No recibe el mapa oculto ni ejecuta el HAL de cámaras/ADC raw 0.5. El panel del gemelo lo declara co-simulación de laboratorio y `hardwareProfile.verifiedOnRobot:false`.

Verificación al publicar `v0.1.1`:

- `npm test`: **9/9**, incluidas dos pruebas nuevas. La primera compara por SHA-256 el WASM reconstruido con el vendorizado y el cargador de ambos repositorios. La segunda corre el host nativo y el WASM dentro de `Simulation` con seed 2027, 180 s y `moveTime=4.2` y compara resumen físico, puntuación, 20 decisiones, 3600 ticks, parada en inicio, traza, rutas y celdas observadas: iguales. La frontera JSON normaliza el cero negativo `-0` del chasis.
- En Chromium real con el gemelo `0.5.0-alpha.4`, banco ARES de 300 s, se observó el robot desplazándose con ARES como control por defecto: pausa numéricamente estable, final cooperativo en 2,62 s desde la reanudación, exportación correcta y cero errores de página/consola/red. Resultado: 35 decisiones, 32 celdas observadas, regreso al inicio, 85 puntos de práctica, LoP 0. La evidencia está en el repositorio hermano: `docs/evidencias/evidencia-ares-integracion-7x7-s2027-20261229t153249z.json`.
- El resultado de 85 puntos es a 300 s y el canónico de la tabla es a 180 s: no se usan para afirmar mejora de política. Tampoco se infiere rendimiento físico. La próxima frontera real es llevar la máquina de estados al firmware del robot y añadir percepción que reconozca riesgos, víctimas y kits; no forma parte de esta entrega.
