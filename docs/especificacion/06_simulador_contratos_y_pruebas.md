---
titulo: "ARES-P2-SIM 06 — Contratos de software, configuración, trazabilidad y pruebas de aceptación"
version: "1.0"
fecha: "2026-12-29"
---

# 6. Cómo construir el simulador digital alrededor del firmware Arduino

Los documentos anteriores definen el mundo, la percepción, la política y el firmware. Este contrato convierte esas definiciones en piezas verificables. Distingue con claridad un **SIL de firmware**: el mismo código Arduino C++ de aplicación corre en ESP32 y en un proceso anfitrión, mientras la HAL, el mundo, los dispositivos y el juez virtual cambian de implementación. `ORACLE_BENCH` reproduce el banco Python; `DIGITAL_TWIN` es el robot virtual con percepciones y física, no un tablero que entrega respuestas al algoritmo. Esta entrega sigue siendo especificación de ingeniería: los contratos siguientes indican qué implementar y cómo aceptarlo, no afirman que un binario o modelo de visión ya exista.

## 6.1 Arquitectura de despliegue y aislamiento

```text
┌─────────────────────────────── build de firmware ───────────────────────────────┐
│ apps/ares_firmware (C++ portable)                                               │
│   AresKernel │ MapBelief │ MissionFsm │ MotionController │ CrownService ...     │
│   depends only on IHal + tipos públicos de percepción/acción                     │
└─────────────────────────────────┬────────────────────────────────────────────────┘
                     HAL real ESP32│HAL virtual SIL
          ┌────────────────────────┴─────────────────────────┐
          ▼                                                  ▼
 ArduinoEsp32Hal / WiFi ESP32-CAM                 sim/hal_virtual (mismo interfaz)
          │                                                  │
    pines, RMT, LEDC, I2C, bus cámara             ┌─────────┴──────────────────────┐
                                                   │ sim/plant: mundo, dinámica,   │
                                                   │ dispositivos, render, raycast │
                                                   └─────────┬──────────────────────┘
                                                             │ eventos de mundo
                                                   ┌─────────▼──────────────────────┐
                                                   │ sim/judge: puntuación, patrones│
                                                   │ kits, LoP, ronda. SÓLO host    │
                                                   └────────────────────────────────┘
```

- `kernel`, `firmware`, `hal_interfaces` y modelos públicos de sensores/acciones se compilan para xtensa/ESP32 y para el host. Evitar en esas capas STL/OS que no quepan o no sean portables; usar contenedores estáticos o `std::array` con límites explícitos y revisar uso de heap.
- `sim/*` es biblioteca de anfitrión. Puede usar hilos del sistema para ejecutar el firmware en otro hilo, pero entonces el scheduling, colas y latencias son parte del modelo; una versión inicial determinista de un solo hilo con ticks virtuales es más fácil de reproducir.
- `world_private` contiene mapas completos, tipos reales, lineal/flotante, posiciones verdaderas, estado de kits y penalizaciones. Vive en un namespace/target separado que **no se enlaza** en la build de firmware G. La HAL virtual llama a mundo privado y copia únicamente campos sensoriales/ACK públicos a través del bus de simulación. Que una clase tenga un amigo o `#ifdef` no basta como garantía de no trampa accidental; la matriz de símbolos/headers enlazados se verifica en CI.
- La variante `ORACLE_BENCH` puede usar un adaptador explícito de verdad para alimentar el kernel O; se compila en target distinto y la traza la marca. Nunca se usa para afirmar reconocimiento visual ni autonomía del gemelo G.

### 6.1.1 Árbol objetivo sugerido

```text
proyecto/
  firmware/
    include/ares/            # tipos, kernel, FSM, agenda, creencias
    src/                     # implementación portable del firmware
    include/hal/             # interfaces puras sin Arduino.h
    board/esp32/             # BoardConfig, ArduinoEsp32Hal, pines reales
    platformio.ini           # o estructura Arduino/CMake equivalente
  sim/
    plant/                   # mundo3D, cinématica, dispositivos, servos, energía
    hal_virtual/             # sensores y actuadores virtuales
    perception/              # render/intrínsecos/clasificadores intercambiables
    judge/                   # reglamento, ronda, puntos, eventos
    oracle/                  # adaptador de banco O, no enlazado a G
    host_main.cpp
  config/
    ares_p2_reference.json   # copia/derivado del anexo con hashes
    scenarios/*.json
  tests/
    kernel/ firmware/ plant/ judge/ acceptance/
  tools/
    compare_kernel.py        # oráculo Python, casos y diff de trazas
    summarize_runs.py
  artifacts/                 # se crea por ejecución; no editar a mano
```

Los nombres son una propuesta, no archivos ya creados. El repositorio ya contiene el banco Python en [`../puntuacion_maxima/`](../puntuacion_maxima/politicas_normativas.py) y el reglamento; las implementaciones C++ deben importar sus reglas como oráculo, no duplicar cifras sin prueba de paridad.

## 6.2 Contratos de datos: mundo privado, vista pública y acciones

Los siguientes son C++ ilustrativo de contrato. Toda magnitud usa SI y timestamps `uint64_t` en microsegundos desde el monotónico de sesión; la conversión a `millis()` de Arduino ocurre dentro de la HAL. Los rangos de validez son parámetros del fixture y se validan al cargar.

```cpp
namespace ares::hal {
using TimeUs = std::uint64_t;
struct Vec3 { double x, y, z; };
struct Pose2 { double x, y, yaw; };       // mundo, metros/rad; sólo planta/juez

enum class RangeStatus : uint8_t { OK, NO_RETURN, OUT_OF_RANGE, TIMEOUT, INVALID };
struct RangeSample {
  uint8_t sensor_id; uint64_t seq, t_capture_us, t_ready_us;
  float range_m; RangeStatus status; float quality; bool saturated;
};
struct ImuBatch {
  uint64_t seq, t_first_us; uint32_t count;
  float wx, wy, wz, ax, ay, az;          // muestra/agregado con timestamps reales
  float temperature_c; uint8_t valid_mask;
};
struct ImageFrame {
  uint16_t camera_id, width, height; uint64_t frame_id, t_capture_us, t_ready_us;
  enum class Format : uint8_t { RGB888, JPEG, GRAY8, INVALID } format;
  // buffer y metadatos de exposición; propietario/plazo de vida definidos por HAL.
  std::shared_ptr<const ImageBuffer> pixels; bool valid;
};
struct StillnessSample { bool valid; float omega_z_rad_s; float accel_lin_norm_m_s2; };
}
```

`RangeSample` lleva el retardo de conversión; el firmware no usa una lectura con `t_ready_us` futuro o `age` superior a su cota. La HAL podría publicar además `RangeReading` con `t_medicion` estimada, pero nunca la distancia real de la celda. `ImuBatch` puede modelarse inicialmente como muestras agregadas con primer/último valor y timestamps; para integrar giro correctamente debe conservarse el dt/orden o ejecutarse una tarea de muestreo real. No se permite que el firmware llame a `world.getPose()` ni que un mensaje serialice `Pose2` verdadero. La pose estimada del firmware es otro tipo `EstimatedPose{..., covariance}`.

```cpp
namespace ares::firmware {
enum class Dir : uint8_t { NORTH, EAST, SOUTH, WEST };
enum class TileObs : uint8_t { UNKNOWN, NORMAL, START, BLUE, SILVER, BLACK, RED, RAMP, STAIRS, BUMP, HAZARD, OBSTACLE };
struct EdgeObs { bool known; bool open; float evidence; };
struct ObservedCell {
  TileObs kind; float kind_conf; Dir entry_heading;
  EdgeObs wall[4]; bool visited_by_own_estimate;
  std::array<VictimBelief, MAX_VICTIMS_PER_CELL> victims; uint8_t victim_count;
};
struct VictimBelief {
  uint32_t track_id; bool identified_ok; uint8_t kits_sent;
  Probability p_type;                     // sonriente/cognitiva/desconocida, no valor real
  float p_harmed, p_stable, p_unharmed;   // aprendidas de imagen/estado
  float reward_estado; float reward_incert; // monedas internas, no puntos oficiales
  uint64_t first_seen_us, last_update_us; bool resolved;
};
struct ObservedMap { ObservedCell cells[MAX_CELLS]; uint16_t width, height; ... };
struct InternalLedger {
  uint32_t blue_visits[MAX_CELLS]; uint32_t kits_stowed, kits_released, kits_failed;
  bool pending_blue; uint16_t pending_blue_cell; bool pending_bump;
  uint64_t mission_t0_us, t_last_accounted_us; uint16_t pos; Dir yaw;
};
}
```

Los arreglos estáticos de ejemplo no fijan el tamaño de laberinto: el mapa real usa grilla dispersa/registro dinámico validado y presupuesto de RAM. `reward_estado` se obtiene de creencias visuales y reglas de estado; `VictimBelief` no contiene `lineal/flotante` oculto. En O el adaptador paralelo usa el modelo del banco (`Tile` con valor real, víctimas, `visited`) y se conserva la rama Python; en G nunca se rellena con GroundTruth.

```cpp
enum class ActionType : uint8_t {
  SET_MOTOR_DUTY, BRAKE, COAST, SET_CROWN, START_ID_PATTERN,
  SET_LOCAL_LIGHT, DISPENSE_KIT, RETURN_SERVO, SET_STATUS
};
struct Command {
  ActionType type; uint32_t action_id, channel; uint64_t issued_us;
  float value;                             // duty normalizado/ángulo/estado según tipo
  Command() ...;                           // constructores tipados recomendados
};
enum class AckCode : uint8_t { ACCEPTED, REJECTED_SAFE_STATE, BUSY, UNKNOWN_ACTION, HARDWARE_FAULT };
struct CommandAck {
  uint32_t action_id; AckCode code; uint64_t t_ack_us;
  bool physical_confirmation;              // nunca true sólo por aceptar la orden
};
```

La corona tiene dos órdenes distintas: `SET_CROWN(0|1)` para nivel estático y `START_ID_PATTERN` con `action_id` que sólo acepta un temporizador RMT/ISR autorizado; el patrón no se sintetiza con cinco `sleep`. La confirmación de patrón completado es un evento del driver (`PatternFinished{action_id, flancos_reales, t_inicio, t_fin}`) y exige que el firmware compruebe quietud/pose durante todo el intervalo. La parada mueve ambos motores a `COAST`/salida segura; no confundir una PWM0 con freno activo.

```cpp
namespace ares::hal {
class IHal {
 public:
  virtual TimeUs monotonic_us() = 0;
  virtual bool startImuSampling(uint16_t hz) = 0;
  virtual bool startRangeScan(uint8_t sensor_id, uint16_t hz) = 0;
  virtual bool requestImage(uint16_t camera_id, uint32_t request_id) = 0;
  virtual void setLocalLight(uint16_t camera_id, uint8_t duty) = 0;
  virtual void setMotorSigned(uint8_t side, float u_normalized, uint32_t action_id) = 0;
  virtual void safeStopMotors() = 0;
  virtual AckCode setCrownStatic(bool on, uint32_t action_id) = 0;
  virtual AckCode startIdentificationPattern(uint32_t action_id) = 0;
  virtual AckCode abortCrown(uint32_t action_id) = 0;
  virtual AckCode commandServo(uint8_t channel, bool release, uint32_t action_id) = 0;
  virtual void pollEvents(std::uint64_t max_time_us) = 0;
  // Entrega eventos/listas acotadas; el FSM nunca llama a la planta directamente.
};
}
```

La firma exacta puede ajustarse al estilo Arduino sin cambiar las garantías: operaciones no bloqueantes o acotadas por timeout corto, errores explícitos, idempotencia de `action_id`, sin memoria de mundo privado. En ESP32 el motor usa LEDC/driver con GPIO de dirección; cámara puede ser otro módulo remoto; todo lo no modelado en SIL se declara `available=false` o fallo, no se finge lectura.

## 6.3 Configuración y parámetros

`config/ares_p2_reference.json` parte de [`anexo_valores_de_referencia.json`](anexo_valores_de_referencia.json). El runner debe copiarlo o cargarlo con ruta explícita y registrar su hash; no se edita el anexo para hacer pasar una prueba. Validaciones mínimas: robot cabe bajo techo con margen y su radio≤paso; ToF no atraviesa muros del modelo; radio de rueda>0; track>0; todos los tiempos≥0; probabilidades en[0,1]; `q` de motores finito; límites del driver/batería coherentes; perfiles desconocidos rechazados. El perfil de reglas no se sobrescribe desde un escenario: sólo se elige el modo declarado `ORACLE_BENCH`, `DIGITAL_TWIN` o `TERRAIN_CAPABLE` opt‑in.

En firmware real los mismos valores se convierten a `constexpr`/tabla calibrada y se validan con `static_assert`; el JSON grande vive en host, no se interpreta con un parser dinámico en placa. Los parámetros [E] son puntos de partida para calibrar; ninguna simulación puede presentar el cronómetro o ganancia de un fixture como medición real. Los costes de banco [B] como `move_time=1 s`, `kit_time=1 s` sólo aplican a O. G mide tiempo físico simulado por trayectoria, inferencia, actuación y asentamiento. El anexo es deliberadamente explícito sobre esa frontera.

## 6.4 HAL virtual, bucle temporal y determinismo

### 6.4.1 Frontera dispositivo↔mundo

Cada dispositivo virtual tiene: dirección de muestreo, estado interno, latencia, cola, semilla hija y método `sample(WorldPrivate&, t_now)` que devuelve sólo la lectura pública. ToF lanza rayos reales contra geometría en pose verdadera. Cámaras renderizan desde la pose real con extrínsecos/intrínsecos [E]; el pipeline de percepción puede devolver imagen o features, nunca `tile.kind`/`victim.type` del mundo. El modelo de cámara debe incluir tiempo de lectura, exposición, latencia de inferencia, ruido y confianza; empezar con un **clasificador simulado explícito** (matriz de confusión/abstención) es aceptable para probar plumbing, pero no evidencia de que un modelo real reconozca caras o anillos. El gemelo final debe sustituir ese componente por el modelo entrenado/evaluado con imágenes. La arquitectura de tareas y presupuesto de cómputo ya descritos en el documento 02.

### 6.4.2 Bucle de simulación recomendado

```text
run_seed fija semillas por subsistema (mundo, motores, cada sensor, cámara, energía)
t=0; firmware.setup(); inicializar planta/juez
mientras t < hard_stop y ronda no terminada:
  1. planta integra estado continuo hasta el siguiente instante de control t_next con paso pequeño y evento/crown timestamps exactos
  2. dispositivos convierten muestras cuya latencia vence: encolan RangeSample/ImuBatch/frame listo
  3. scheduler virtual de firmware ejecuta ticks vencidos en orden de tiempo/deadline; entrega sólo lecturas públicas
  4. firmware publica comandos; HAL valida tiempo/estado y los presenta a planta
  5. planta aplica comandos en su timestamp, con límites físicos; ACK vuelve a firmware con latencia modelada
  6. actuadores continuos (motores, servos, kits, corona) evolucionan; juez observa luz/pose/kits reales en tiempo real
  7. juez actualiza patrón/blue/hold/adjudicaciones y emite eventos oficiales al firmware por canal de árbitro
  8. registrar eventos con tiempo simulado; avanzar t
```

El orden de actualización debe definirse y probarse: no se lee una muestra generada por un comando del mismo timestamp sin latencia ni se adjudica un flanco de luz antes de que la planta lo aplique. En un simulador de un hilo con dt fijo de referencia0.5–1 ms, las duraciones de500/500 ms se verifican con tolerancia de discretización documentada; para pruebas de frontera exactas se usan eventos programados temporizador/planta a timepos exactos y el juez evalúa intervalos reales, no el número de iteraciones. En hardware la corona usa RMT/ISR/timer; en SIL su driver virtual reproduce el waveform y latencia de aceptación. Los timeouts de tareas y watchdog son eventos del scheduler, no atajos.

### 6.4.3 Reproducibilidad y fallos

Semilla raíz de 64 bits → generadores independientes por propósito (p.ej. derivación determinista con identificador de flujo, sin compartir un único `rand()` global). Prohibido iterar `unordered_map` para decidir empates, usar dirección de punteros como orden o tiempo real del host dentro de la física. Registrar versiones de binario, configuración, modelo de percepción y dataset. Con misma build/perfil/semilla y sin entrada externa no determinista, las trazas numéricas deben coincidir bit a bit o dentro de una tolerancia declarada en motores flotantes. Si se usan hilos reales, registrar scheduling y hacer first‑hilo determinista para pruebas doradas.

Fallos inyectables: `drop_range(id, prob)`, `stale_image`, `latency_add`, `bit_flip`, `motor_stall`, `driver_limit`, `brownout`, `reset_mcu`, `servo_blocked`, `kit_bounce`, `external_perturbation` sólo en escenarios de robustez. El mundo no se pausa cuando firmware falla. Un reseteo reinicia RAM del firmware pero no el inventario físico, kits en suelo, reloj de ronda ni puntaje oficial. Las pruebas de caos se reportan separadas de la línea base.

## 6.5 Modelos de planta y juez: contrato de fidelidad

**Planta mínima de referencia:** estado verdadero incluye pose y twist del chasis, velocidades angulares de ruedas/lados si se modelan, voltaje/corriente, estado de servos, pose/velocidad de cada kit, tiempo de ronda. Paso integra entradas de motor con saturación/zona muerta/inercia/slip/energía; colisiones se resuelven con geometría de huella y muros; el contacto se registra pero no se “corrige” la pose a favor del firmware. ToF raycast desde orígenes reales, con lag; IMU con ruido/vibración/sesgo; cámara renderiza. Es un modelo skid simplificado calibrable, no un gemelo FEM. Un motor virtual nunca fija por sí mismo `pos=celda siguiente`; el mundo sólo mueve el robot por dinámica.

**Juez separado:** recibe estado verdadero y comandos efectivamente aplicados, no intenciones. Sigue el documento 01 y reglamento. Sus funciones son: medir estacionariedad real durante patrón/salida/azul; reconocer corona física (no variable firmware) en cada instante; verificar posición/huella dentro o fuera del semicírculo según perfil; adjudicar puntos por víctimas/clasificación; verificar kits totalmente desplegados y quietos dentro; validar condiciones posteriores de azul/resalto/rampa/escalera y checkpoints; declarar misidentification/LoP/penalización/tiempo. Emite eventos oficiales resumidos al firmware (p.ej. `ROUND_STARTED`, `PATTERN_VALID`, `KIT_ACCEPTED`) sin campos ocultos innecesarios. El firmware también mantiene su libro interno tentativo; discrepancias entre ambos son resultado experimental, no algo a borrar.

En `ORACLE_BENCH` no se usa esta planta ni el juez de visión para reproducir ARES: se ejecuta la máquina idealizada del banco Python. Para tasas de puntuación G se usa juez/planta. Un resultado de regresión de fórmula puede venir del oráculo; las afirmaciones de autonomía, tiempo de misión y score físico potencial deben venir de G. Las cifras históricas de ARES ya reportadas en el informe no se reescriben con estos parámetros.

## 6.6 Trazabilidad y métricas por ejecución

Formato recomendado: NDJSON/CSV versionado, con `schema_version`, `run_id`, `seed`, `profile`, `config_sha256`, `build_id`, `sim_time_us`, `seq`, `producer`, `event`, campos tipados. En G el archivo de firmware no incluye `ground_truth`; la traza del juez/planta se guarda aparte con su propio hash. Eventos mínimos: inicio/fin de ronda y transición FSM con razón; muestras/edad y descartes; cada plan ARES con `map_revision`, candidato/índice/costes; comandos y ACK físicos; pose verdadera y estimada con incertidumbre; eventos de juez; fallos de actuador; resumen final.

Métricas obligatorias:

- resultado oficial base/reliability/exit/penalizaciones y total, desglose por víctima/ficha; libro interno vs juez;
- cobertura, celdas transitadas, colisiones/contactos, atasco, tiempo total y desglose por desplazamiento/servicio/visión/esperas; tiempo hasta primera meta y salida; acciones repetidas/fallidas;
- error de pose/rumbo, error lateral, llegadas falsas/fallidas, falsos positivos/negativos de visión, aciertos de estado, tasa de patrones válidos/inválidos; kits desplegados/válidos/perdidos/atascados; reinicios/LoP/misidentification;
- latencias p50/p95/p99, jitter, deadlines perdidos, RAM/CPU estimadas; en campañas score medio, mediana, intervalos/percentiles, varianza y desglose por semilla/dificultad, no sólo máximo.

## 6.7 Paridad ARES: del Python probado al C++ sin cambiar la política

El fixture existente [`../puntuacion_maxima/politicas_normativas.py`](../puntuacion_maxima/politicas_normativas.py) es la referencia ejecutable. La tarea de paridad no es reescribir un “ARES parecido”: es portar `EstadisticaLisas` y la variante adaptativa con los mismos campos, orden y desempates. El test genera mundos observados completos (tipos, valores, visitas azules, pendientes, posición, libros, tiempo, parámetros), ejecuta la función Python y obtiene `(candidato, índice, valor, costo_ida, retorno, pérdida_azul, factible, estado)`. Serializa el caso como JSON con enteros exactos; el binario C++ lee el mismo caso, devuelve su resultado y se comparan campos con tolerancia numérica estricta (o representación racional/periodo donde el redondeo importe).

Casos dorados a cubrir: mapa vacío/no visitado; corredor lineal; ramas con distintos costes; selección de frontera a más de un salto; tiempo al límite con/ sin retorno; servició de víctima pendiente y kits; azul nueva, ya visitada en camino, múltiples azules en un camino, reentradas repetidas y pendiente sin cerrar; resalto pendiente; negra excluida y ruta que la evita; tipos `plateada/resalto/lisa/otras`; empate de índice con desempate por tiempo/valor/id; adaptativo con densidad observada≤umbral y por encima, alpha acotado; `lam` base6/nominal16; riesgo distinto de1; `bono_victima`; límite de iteraciones/estado `aborted` si aplica. Los casos se eligen con cobertura de ramas y casos reales generados, no sólo un puñado feliz. Cualquier diferencia se atribuye a bug de port o flotante documentado; no se cambia la política para forzar igualdad.

**Frontera de recompensa:** O reproduce las cifras del banco. G usa el adaptador de creencias, con recompensa conservadora, explícitamente distinto; no se afirma que λ16 siga siendo el mejor con esas creencias ni que el índice coincida con puntos oficiales. Pruebas de sombra pueden alimentar el mapa percibido con perturbaciones, pero cualquier mejora de valor sería una variante nueva a validar, no parte de esta especificación base. No se fija un umbral de éxito inventado para G: la aceptación mínima es ausencia de acceso a verdad oculta, cumplimiento reglamentario y reporte completo de resultados.

## 6.8 Matriz de aceptación del gemelo digital

| ID | Prueba reproducible | Criterio de pasa | Evidencia |
|---|---|---|---|
| T‑K01 | Paridad kernel O para millones de casos/casos dirigidos | candidato exacto y campos numéricos dentro de tolerancia documentada | diff JSON y traza Python/C++ |
| T‑K02 | G con compilación sin GroundTruth | no compila símbolos de mundo en firmware; inspección de headers y nm muestra ausencia de API verdad | build/log de símbolos |
| T‑K03 | Adaptativo/azules/tiempos límite | alpha, V(n), pérdida y retorno coinciden con Python en ramas doradas | cobertura de ramas |
| T‑W01 | Generador de laberintos | reproducibilidad por semilla; validar dimensiones de paso, muros, transitividad y cotas; inyectar casos inválidos y rechazar | mundos y validadores |
| T‑J01 | Corona identificación | cinco flancos ON/OFF reales de500 ms=5000 ms, robot estacionario dentro; variantes <5 s/movimiento/aborto no puntúan | waveform/tiempo/juez |
| T‑J02 | Corona salida | sólo inicio confirmado, luz fija5000 ms continua; movimiento interrumpe; no confundir con patrón | waveform/juez |
| T‑J03 | Semicírculo ID | perfil ID_CENTER etiquetado como supuesto y variante conservadora de auditoría ID_STRICT_FOOTPRINT; no presentar una como texto oficial | configuración y casos |
| T‑J04 | Entrega | kit completo dentro y quieto; robot/apéndices completamente fuera; borde/parcial/invasión no puntúan | poses sintéticas y física |
| T‑J05 | Azul | espera real quieta5 s consecutivos; salir antes no habilita visita; posterior ficha exitosa cierra; reentradas degradan10; cronómetro real | traza de estados/juez |
| T‑J06 | Azul reseteo/fallo | salida prematura produce LoP oficial; penalización y reubicación no otorgan bonus | escenario fallos |
| T‑J07 | Tipos de víctima | sonriente/cognitiva, lineal/flotante base correcta; harmed/stable/unharmed y señuelo; identificación repetida no suma | tabla de casos oficiales |
| T‑J08 | Kits por estado | harmed primer kit10, segundo válido total30; stable primer kit10 y segundo no bonificado; unharmed0; identificación previa a kit | libro juez |
| T‑J09 | Tiempo | ronda termina a480 s incluyendo calibración/espera; no se puntúa acción posterior; no hay descuento encubierto | reloj simulado |
| T‑F01 | Arranque/autotest | sin motores ni corona hasta WAIT_START; fallo crítico lleva a seguro | eventos/FSM |
| T‑F02 | No bloqueo | test de largas esperas/visión colgada con watchdog y control vivos; jitter acotado por parámetros | traza scheduling |
| T‑F03 | Movimiento y llegada | sin encoders, control con IMU/ToF/cámara sigue referencias y no declara llegada por foto aislada; colisiones cero o reportadas | planta + estimador |
| T‑F04 | Identificación | sólo inicia dentro, quieto; una secuencia puede cubrir varias víctimas; no gira ni descarga kits durante patrón por cautela | FSM y juez |
| T‑F05 | Tolva/inventario | harmed dos secuenciales, stable uno, unharmed cero; idempotencia; atasco marca failed; segundo no desplaza primero | eventos/posición kits |
| T‑P01 | Robustez de planta | latencias, ruido, batería, cruce de umbral, fallos inyectados; resultados separados de base | campañas y métricas |
| T‑R01 | Reproducibilidad | misma build/config/semilla → mismas trazas o tolerancia declarada; hashes coherentes | rerun/diff |

Una implementación puede añadir pruebas, pero T‑J/T‑F son bloqueantes para decir “gemelo digital reglamentario” y T‑K para decir “ARES v2 portado”. Si una prueba fracasa se corrige el contrato/modelo y se registra el resultado; no se modifica la regla oficial ni se oculta el fallo. Las pruebas de hardware físico son otro nivel: mesa de motores/servos, osciloscopio de corona, corriente/batería, calibración de IMU/ToF/cámaras y ensayos en pista real con jueces.

## 6.9 Orden de implementación aconsejado y condición de entrega

1. Congelar tipos/HAL y crear fachada del kernel C++ con tests dorados O; correr paridad contra el banco actual. Este hito no requiere robot virtual.
2. Implementar mundo geométrico, colisiones, ToF raycast, motor skid y reloj; sin cámaras aún usar sensores básicos para movimiento y mapa.
3. Añadir juez independiente con pruebas sintéticas de tiempo/patrones/azul/kits/puntos; probar controlador de corona SIL.
4. Añadir render de cámaras y un clasificador explícito imperfecto; construir pipeline de percepción/beliefs, luego modelo entrenado cuando exista dataset. Medir latencia realista y GPU/ESP32 según despliegue.
5. Integrar FSM completa, tolva física virtual, batería/fallos; ejecutar T‑F/T‑J/T‑P en muchos laberintos/semillas; corregir y reportar.
6. Portar HAL real ESP32 y validar por partes contra mediciones. Documentar calibraciones finales y desviaciones; no copiar valores [E] como si fueran medidos.

**Estado de esta entrega:** los documentos 01–06 y el anexo JSON forman la especificación integrada solicitada. Quedan explícitamente abiertos los parámetros físicos [E] que requieren prototipo, el modelo de visión entrenado y la confirmación del comité sobre interpretación de “robot dentro” del semicírculo. El siguiente trabajo de software es implementar y correr las pruebas de esta matriz; no se afirma haber obtenido un score nuevo de robot virtual ni firmware compilado.
