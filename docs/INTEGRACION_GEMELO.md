# Integración ARES-P2 ↔ Rescue Maze Digital Twin

## 1. Frontera de responsabilidades

El gemelo comprobado es la versión `0.5.0-alpha.3`, construida desde la rama publicada `feat/robot-05-camaras-kit` del repositorio hermano. La integración no requiere ni realiza cambios en el gemelo.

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
