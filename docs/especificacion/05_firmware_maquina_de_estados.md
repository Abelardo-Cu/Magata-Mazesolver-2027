---
titulo: "ARES-P2-SIM 05 — Firmware Arduino C++, tareas y máquina de estados reglamentaria"
version: "1.0"
fecha: "2026-12-29"
---

# 5. Del núcleo ARES al robot que se mueve, espera, alumbra y entrega

Este documento especifica el **firmware de aplicación** que falta para llevar ARES v2 a un robot. ARES v2 decide una agenda sobre fichas ya visitadas; no identifica víctimas, no conduce ruedas ni espera cinco segundos. Las reglas se citan con [R], el kernel portado con [A], decisiones ya tomadas con [I] y esta arquitectura de software como propuesta implementable [E]. No es un sketch compilado ni un resultado experimental nuevo.

## 5.1 Principios de tiempo real y autoridad

1. El firmware corre en ESP32 como Arduino C++ y llama a una HAL delgada. En placa usa WiFi/ESP32‑CAM, ToF, IMU, LEDC y servos reales; en simulación las mismas clases de aplicación reciben implementaciones virtuales. `setup()` inicializa HAL y seguridad; `loop()` no contiene `delay()` largo ni esperas ocupadas.
2. El presupuesto de ronda es **480 s reales incluyendo puesta en marcha/calibración** [R]. `mission_clock` arranca al inicio de ronda indicado por el árbitro/simulador, no cuando termina el autotest. Los 5 s de cada identificación, los 5 s de salida y cada espera azul consumen ese reloj. `calibration` debe ser breve y con tiempo contado; si se hace antes de que empiece la ronda según regla/árbitro se registra como tal, sin descontar esperas dentro de la ronda.
3. Toda orden física lleva `action_id` y devuelve acuse. El firmware no deduce éxito por enviar una orden. La planta puede aceptar la orden y aun así atascarse, tardar en asentar un kit o resetearse.
4. La verdad oculta no entra al firmware G. `DIGITAL_TWIN` enlaza sólo la HAL publicada; el módulo de mundo y el juez no comparten cabeceras mutables con la aplicación.
5. El **kernel ARES v2 se conserva**. No se mejora su política cambiando umbrales a mitad de ronda. Las capas nuevas pueden negar una acción insegura o impracticable; ese veto se registra y no se presenta como una decisión del kernel.

## 5.2 Composición de tareas y flujo de datos

| Ejecutor | Periodo/frecuencia de referencia [E] | Produce | Restricción |
|---|---|---|---|
| Captura IMU | muestreo200 Hz; lotes≤10 ms | `ImuBatch` con timestamps, ω,az, validez | No se bloquea esperando red |
| Sondeo ToF | 20–50 Hz por sensor, escalonado | `RangeSample` con edad, obstáculo/confianza | Escritura conciliada; nunca leer durante transacción sin comprobar |
| Captura víctima | a demanda en `OBSERVE`/brazo de identificación | frame RGB/JPEG bruto + tiempo | Cero copias grandes de más; doble búfer/PSRAM si existe |
| Captura piso/entrega | continua lenta o bajo demanda; 5–15 Hz | frame `CAM_F`, calidad de textura | Usa luz local, no corona |
| HAL/planta virtual | paso fijo de simulación, p.ej.1 ms o menor con subpasos | nuevas lecturas y eventos | Avanza aunque el firmware esté atascado; incluye latencias |
| Control de movimiento | lazo100–200 Hz | orden `MotorCommand` | Puede correr en tarea dedicada o tick periódico |
| Seguridad/watchdog | comprobación≥50 Hz y WDT hardware | estado seguro/veto/reset | Prioridad máxima; alimentación condicionada a salud real |
| Sensor de salida/tolva | evento GPIO + sondeo5–20 ms | cambios por canal, acuse servo | Filtro antirrebote |
| FSM de misión | evento/10–50 Hz cuando despierta | acciones de negocio y transiciones | Único escritor del libro interno |
| Registro/telemetría | buffer circular, volcado por lotes | traza y métricas | Nunca síncrono dentro de lazo crítico |

Los datos sensoriales se publican como **última muestra con número de secuencia y edad**, no como variables verdaderas compartidas. Si una tarea de visión tarda80 ms, el controlador de motores sigue frenando con el último comando y el watchdog detecta retraso. Un frame de cámara sólo es válido para una decisión si `age` está dentro de su cota; para `IDENTIFY` el frame de referencia y los posteriores deben provenir de una pose quieta comprobada. Los resultados de cómputo se devuelven con `job_id`; un resultado viejo se descarta si la FSM ya cambió de acción. En SIL los modelos de cámara pueden ejecutarse en el paso de mundo, pero cualquier coste computacional configurado (`vision_latency_ms`, cola) se contabiliza en tiempo de ronda y puede provocar muestras obsoletas.

## 5.3 Macroestado, subestados y transiciones

```mermaid
stateDiagram-v2
    [*] --> BOOT
    BOOT --> SELF_TEST: HAL inicializada
    SELF_TEST --> WAIT_START: sensores críticos OK
    SELF_TEST --> FAULT_SAFE: fallo crítico
    WAIT_START --> EXPLORE: inicio de ronda
    EXPLORE --> PLAN: parado y libro actualizado
    PLAN --> NAVIGATE_EDGE: candidato y camino
    PLAN --> RETURN_START: sin candidato factible / camino de salida
    NAVIGATE_EDGE --> ARRIVAL_CHECK: avance/giro terminado
    ARRIVAL_CHECK --> SERVICE_BLUE: ficha azul nueva/visitada
    ARRIVAL_CHECK --> SERVICE_BUMP: resalto detectado
    ARRIVAL_CHECK --> EXPLORE: otra ficha, actualizar libro
    ARRIVAL_CHECK --> FAULT_SAFE: no se puede confirmar llegada
    SERVICE_BLUE --> EXPLORE: espera reglamentaria cumplida
    SERVICE_BUMP --> EXPLORE: impacto/servicio confirmado
    EXPLORE --> OBSERVE: víctima avistada e identificación propuesta
    OBSERVE --> IDENTIFY_ALIGN: confianza suficiente y pose factible
    OBSERVE --> EXPLORE: sin víctima / se descarta
    IDENTIFY_ALIGN --> IDENTIFY_PATTERN: dentro, quieto y estable
    IDENTIFY_PATTERN --> IDENTIFY_DECIDE: patrón completo
    IDENTIFY_PATTERN --> FAULT_SAFE: movimiento/fallo/temporizador
    IDENTIFY_DECIDE --> DELIVERY_RETREAT: kit(s) indicados
    IDENTIFY_DECIDE --> EXPLORE: sin kit o sin espacio
    DELIVERY_RETREAT --> DISPENSE: robot y apéndices fuera
    DISPENSE --> SETTLE_KIT: kit liberado
    SETTLE_KIT --> EXPLORE: resultado anotado; siguiente kits si corresponde
    SETTLE_KIT --> FAULT_SAFE: atasco/incierto
    RETURN_START --> EXIT_ALIGN: ruta terminada
    EXIT_ALIGN --> EXIT_HOLD: sobre inicio, quieto y validado
    EXIT_HOLD --> DONE: 5000 ms continuos cumplidos
    EXIT_HOLD --> FAULT_SAFE: movimiento/fallo
    FAULT_SAFE --> RECOVERY: causa recuperable y autorizada
    RECOVERY --> WAIT_START: reinicio/checkpoint sincronizado
    DONE --> [*]
```

Son macroestados; los servicios de ficha y de víctima pueden ser subrutinas no bloqueantes que retornan al bucle de misión, pero el diagrama obliga a que mientras tanto no se ordene otro movimiento. `FAULT_SAFE` no significa automáticamente puntaje cero ni vuelve por sí solo a explorar.

### 5.3.1 Arranque y espera

`BOOT`: inicializar reloj monótono, memoria, HAL, drivers; no activar motores. `SELF_TEST`: verificar IMU viva y calibrable, al menos sensores necesarios para navegación/identificación, actuador corona obligatorio, servos/retorno de inventario si hay kits, batería dentro de rango. Un sensor opcional puede quedar `UNAVAILABLE` si el FSM tiene estrategia pasiva explícita; IMU, corona y corte de motores no son opcionales para una ronda competitiva. Si falla algo crítico, salida segura y diagnóstico. `WAIT_START`: motores deshabilitados/coast, corona OFF, ningún servo de descarga. Al recibir inicio del árbitro, fijar `mission_t0`; no iniciar salida ni identificación en este estado. Si el robot ya está colocado sobre inicio, la primera percepción del piso confirma ficha/rumbo; no se presupone mapa.

### 5.3.2 Exploración y agenda

`EXPLORE` integra nueva evidencia del mapa observado, estado de víctimas y visitas, y decide si necesita una nueva consulta ARES. Para una celda recién reconocida como no negra se actualiza su clase y recompensa observable. Las víctimas se asocian a la celda/muro por geometría observada; varias víctimas pueden corresponder a un mismo centro de ficha. Un objeto dudoso no se marca como víctima confirmada ni como recompensa puntuada; se mantiene como creencia con varianza.

`PLAN` invoca **el mismo kernel** ARES v2 descrito en el documento 03, con pose actual ya confirmada en nodo visitado, grafo de visitados/observados, `blue_visits`, pendientes, `tiempo`, `limite`, `inicio`, `bono_victima`, `riesgo`, `lam` y `perfil estadístico`. Devuelve candidato elegido, índice, costo_ida, retorno, valor, riesgo/pérdida azul y camino reconstruido. En O el adaptador copia exactamente las entradas y libro del banco; en G se calcula con beliefs sin mirar el estado verdadero. Si no hay candidato factible, ARES invoca la política de salida y devuelve un camino a inicio si cabe. `D` en G es una estimación: que ARES crea que cabe no exige al árbitro conceder tiempo extra ni completa mágicamente la misión.

`NAVIGATE_EDGE` recorre el próximo centro del camino confirmado, no teletransporta el robot al destino del plan. Antes de moverse comprueba precondiciones de movimiento, que el siguiente sea vecino observado con arista transitable y no una ficha negra/obstáculo confirmado. La ejecución hace una micro‑acción conducente a un solo vecino y vuelve a comprobar la llegada. Tras parada confirmada, fusiona lecturas y registra la ficha/visita real del nodo alcanzado. En G conviene replanificar en el siguiente punto de decisión válido porque las creencias cambiaron; en una ronda O de paridad se ejecuta el camino y las reglas exactas que el objeto Python llama `_mover`, registrando cada llegada. No se avanza si el sistema no puede estimar llegada/rumbo o si el camino se vuelve inseguro; intentar recuperar pose y volver a planificar es una interrupción de bajo nivel que se registra.

### 5.3.3 Llegada, libro interno y tipos de ficha

`ARRIVAL_CHECK` es un estado observable, no un instante mágico: fusión de avance estimado, borde/centro de ficha, ToF y giro debe dar evidencia suficiente de que el centro del robot está en la celda siguiente; la geometría de huella permanece libre de colisión. Si la confianza cae antes de confirmar, pasar a recuperación de pose/retroceso seguro en vez de marcar una celda equivocada para siempre. Una llegada confirmada actualiza la celda visitada. El orden de contabilización del kernel se conserva: la visita azul no se convierte en puntos de salida hasta cumplir espera y posterior visita válida; el resalto requiere su servicio; la negra es pérdida de progreso y no una simple celda visitada.

**Azul [R].** Al llegar o detectar que se está sobre una ficha azul, el control de movimiento debe quedar en parada real y el FSM entra en `SERVICE_BLUE`. Durante al menos **5 s consecutivos completamente quieto** no se gira en sitio, no se ordena a la tolva y no se sale hacia otra ficha; la ingeniería conservadora tampoco usa la corona para esta espera. Si todavía hay inercia, la espera válida empieza cuando la estimación de quietud es estable y transcurre sin descontar latencia. Sólo después puede ejecutar movimiento hacia otra ficha. Un fallo de corriente, reinicio o atasco que obliga a moverse antes de vencer no se disfraza: puede constituir salida prematura/LoP según árbitro. El contador interno de visitas propias sigue `blue_visits` para el kernel; el juez decide degradación oficial. La primera visita posterior exitosa a otra ficha dispara la contabilización según reglas; pisar de nuevo una azul ya servida rebaja su valor, por eso ARES incluye riesgo de pérdida. No usar el razonamiento de ARES como permiso para abandonar antes de los 5 s.

**Resalto y ficha plateada [R].** Un resalto normal puntúa por servicio/impacto controlado reconocido por reglas; el firmware no debe confundirlo con una anomalía de movimiento ni repetir ataques a ciegas. Confirmar la ficha y el evento reglamentario de impacto/servicio que el perfil exige; guardar `pending_bump` interno según el kernel. En HZ/terreno extremo no está en línea base: no se escala un resalto de2 cm sin mecanismo validado. Ficha plateada es premio de agenda según observación; no autoriza saltarse identificación de víctimas ni salida.

**Ficha negra [R].** No debe elegirse como candidata ni atravesarse. Si por error de percepción se entra o el juez declara LoP, el árbitro puede solicitar retirar el robot y reubicarlo en el último progreso válido. El firmware pasa a `FAULT_SAFE`/reinicio de ronda interna, apaga corona y motores, no presume que conserva inventario ni puntos desplegados. La penalización oficial la aplica el juez; el libro interno registra la pérdida de progreso y el estado físico reiniciado según evento del árbitro.

### 5.3.4 Detectar, identificarse y clasificar

`OBSERVE` puede ser una fase breve detenida o de aproximación lenta autorizada para obtener imágenes de la víctima con `CAM_V`, respetando holgura de pared y sin invadir una ficha negra. La mera detección de una forma a distancia no autoriza encender el patrón. `IDENTIFY_ALIGN`: si la víctima está en un área alcanzable y el robot puede situar su centro de huella dentro del semicírculo de15 cm sin colisión, preparar pose/rumbo estables y encuadre; apagar luces locales si parpadean/pudieran confundir y asegurar corona OFF. La definición exacta de “robot dentro” para huella de radio~11 cm frente a semicírculo15 cm está pendiente del comité; el juez virtual usa `ID_CENTER` como supuesto explícito, no como cita normativa [R+I+E]. Con la aproximación conservadora de auditoría `ID_STRICT_FOOTPRINT` el firmware debe verificar que la huella completa cae dentro; con este chasis resulta inviable y no se presenta esa variante como regla oficial.

`IDENTIFY_PATTERN` se inicia sólo si robot completamente quieto, dentro del área, con víctima visible y confianza suficiente, tiempo restante≥5 s más retorno seguro, y temporizador hardware pronto. Ordenar `BEGIN_ID_PATTERN(t0)`; la salida física es ON/OFF 500 ms×5 ciclos, total5000 ms. El patrón es de una secuencia que puede identificar simultáneamente todas las víctimas cuya área cubra la huella/posición [R], por lo que la FSM guarda el conjunto de pistas visuales bajo cobertura, no una única víctima por foto. Durante todo el patrón se supervisa movimiento: si la IMU indica giro/desplazamiento real o hay colisión, no se ordena “reanudar donde iba”; se aborta, corona OFF, y el intento se registra inválido. Un juez puede contar uso de luz sin puntaje como misidentification; no se garantiza que todo aborto sea gratuito. El firmware no cambia el estado a identificado por haber terminado el timer: espera acuse hardware de cinco flancos completos y ventana de decisión.

`IDENTIFY_DECIDE`: usar clasificación obtenida de imágenes de calidad, modelo/reglas de estado (sonriente: rostro triste→harmed, neutro→stable, feliz→unharmed; cognitiva: aritmética de anillos; lineal/flotante por señales visuales que deben especificarse) y calibración probabilística. La oscilación de confianza se resuelve con más observación permitida; si sigue bajo umbral, no solicitar kit. Distinguir dos cosas: el juez decide si identificación obtuvo puntaje; el firmware decide cuántos kits intentar según creencia y política de seguridad de inventario. No se envía kit a `unharmed`; `stable` recibe a lo sumo un primer kit útil; `harmed` puede recibir dos, pero sólo si hay dos y el plan demuestra que no se pierde el primero. Según la tabla oficial [R], una identificación correcta de sonriente vale5 en ficha lineal y15 en flotante; una cognitiva vale10 en lineal y30 en flotante. Los kits para `harmed` dan10 por el primer kit y el segundo válido eleva el total a30 para esa víctima; para `stable`, el primer kit vale10. `unharmed` no paga kit. Identificación y kits son componentes distintos; reliability y bonus de salida los calculan las reglas oficiales y el juez, no el firmware ni el valor de agenda de ARES.

### 5.3.5 Entrega sin invadir el semicírculo

`DELIVERY_RETREAT`: ya completado el patrón y decididos cuántos kits necesita el brazo, el chasis debe salir completamente del semicírculo de esa víctima y además retirar apéndices/tolva desplegada antes de liberar. La distancia de retroceso se calcula con pose, polígono/huella real incluyendo tolerancia, radio15 cm y punto de la víctima; no con el radio del punto abstracto. Si el robot parte dentro por el centro, debe comprobar una separación estricta de todos los puntos del robot, ruedas y mecanismo respecto del área; el margen de seguridad de referencia≥1 cm es ingeniería [E]. Verificar sentido de marcha atrás y obstáculo trasero; si no hay corredor, buscar trayectoria alternativa dentro de tiempo, o pasar a `NO_DELIVERY_ROOM` y no liberar. Si se acercó más de lo previsto, puede ser necesario salir, recentrar/re‑verificar y sólo entonces dispensar. Nunca mover tolva durante el patrón mientras la aclaración oficial esté abierta [R].

`DISPENSE`: por cada kit, orden idempotente con `action_id` y `channel` a “expulsar unidad”. La retención debe diseñarse para no soltar con marcha/vibración; el firmware sólo ordena tras confirmar fuera. `SETTLE_KIT` observa sensor de salida y cámara/estimación de caída: el kit debe estar completamente desplegado, quieto y completamente dentro del semicírculo correspondiente. Sensor de compuerta abierta no demuestra “dentro del área”; esperar un tiempo calibrado sin visión es evidencia débil y debe reportarse como tal. En harmed, tras confirmar el primer kit asentado, verificar que el segundo puede salir sin golpear al primero; puede usarse otro canal/posición. Si primero se perdió fuera o no está quieto, actuar según estrategia de recuperación/fallo; no contar internamente puntos que sólo adjudica el juez. Registro de cantidades `kits_inicial`, `desplegados`, `en_suelo`, `fallidos`: nunca inventar un tercer kit ni reponer al reiniciar. Tras terminar, actualizar evidencia de víctima y volver a agenda. La salida temprana no está forzada por ARES, pero un fallo de seguridad puede obligarla y se reporta fuera de política pura.

### 5.3.6 Retorno y salida reglamentaria

`RETURN_START` sigue un camino reconstruido por ARES sobre conocidos transitables, pagando esperas de azules revisitadas. Al llegar, verificar por percepción que se está sobre la ficha de inicio designada y no sólo un patrón de textura parecido; la orientación es libre. Si no se reconoce con confianza, no encender salida a ciegas: puede ser misidentification. `EXIT_ALIGN` detiene por completo, apaga corona hasta el instante autorizado y prepara temporizador. `EXIT_HOLD` enciende **luz fija continua**, sin parpadeo, durante5000 ms ininterrumpidos con robot estacionario sobre inicio [R]. La secuencia no es un patrón de identificación; no alterna cinco pulsos. Si cualquier movimiento real invalida la quietud, abortar el hold, apagar; no sumar cinco segundos si no hay confirmación de pose. `DONE` sólo lo declara el árbitro/simulador según evento; firmware apaga corona y motores y queda inactivo. La salida debe poder iniciarse aun cuando el ensayo de ARES se haya quedado sin candidatos factibles; si regresa y no caben5 s, no se afirma bonus.

## 5.4 Bucle de decisión y pseudocódigo de integración

```cpp
void AresFirmware::tick(uint32_t now_ms) {
  safety.tick(now_ms);                         // siempre primero; puede vetar todo
  sensors.drain(now_ms);                       // HAL: publica muestras con secuencia
  if (safety.inSafeStop()) { enterFaultIfNeeded(); return; }
  switch (state_) {
    case WAIT_START:
      if (arbiter.roundStarted()) beginMission(now_ms);
      break;
    case EXPLORE:
      fusion.absorb(sensors);                  // sólo observaciones, nunca GroundTruth
      updateObservedGraphAndBeliefs();
      if (now_ms - last_plan_ms_ >= PLAN_MIN_INTERVAL) requestPlan(now_ms);
      break;
    case PLAN: {                               // kernel puro, salida = PlanResult
      auto result = ares_.plan(observedGraph_, observedPose_, internalLedger_,
                               makePolicyConfig(profile_));
      acceptPlanOrReturn(result, now_ms);      // valida factibilidad física local
      break;
    }
    case NAVIGATE_EDGE:
      if (motion_.tick(now_ms, fusedBearing(), rangeSafety()) == ARRIVED_CONFIRMED)
        enterArrivalCheck(now_ms);
      break;
    case OBSERVE: perception_.tick(now_ms, state_); break;
    case SERVICE_BLUE:
      if (motion_.isReallyStill() && blueQuiet_.elapsed(now_ms) >= 5000)
        closeBlueServiceAndExplore(now_ms);
      break;
    case IDENTIFY_PATTERN:
      if (!isStill_ || crown_.status() == ABORTED) abortIdentification(now_ms);
      else if (crown_.patternCompleted()) state_ = IDENTIFY_DECIDE;
      break;
    case EXIT_HOLD:
      if (!isStill_ || !onStartConfirmed_) abortExitHold(now_ms);
      else if (exitHold_.elapsed(now_ms) >= 5000) awaitArbiterDone();
      break;
    // ...estados restantes de la tabla...
  }
  logger_.appendEvent(now_ms, state_, internalLedger_.nonSecretSummary());
}
```

`requestPlan` no deja el estado bloqueado mientras se ejecuta un cómputo si puede hacerse en otro núcleo; usa `job_id`, revisión del mapa y deadline. En ESP32 conviene reservar ARES para cuando el robot está parado en una ficha/refugio, de modo que un cálculo de decenas de ms no comprometa la conducción; se mide el peor caso. En Python/C++ de banco el kernel es determinista y no usa reloj real. Las transiciones dependen de datos fusionados y del temporizador, no de `delay(5000)`.

## 5.5 Seguridad, fallos y recuperación

| Evento | Detección | Respuesta inmediata | Reanudación |
|---|---|---|---|
| Comando de movimiento con obstáculo frontal | ToF/contacto/pose | Frenar, retroceder sólo si corredor seguro; vetar borde | Reobservar y replanificar. |
| Atasco/sobrecorriente | PWM sin avance coherente, corriente virtual, IMU | Coast/brake seguro, corona OFF, sin nuevos kits | Diagnóstico; si árbitro pide reposición, reiniciar libro según LoP; no forzar ruedas. |
| Reinicio ESP32/WDT | Arranque y firma de sesión | Motores, corona y descargas deshabilitados hasta confirmar | RAW claro; recuperar checkpoint sólo por mecanismo de misión permitido; no sumar dos veces acciones ya confirmadas por planta. |
| Brownout | Tensión/regulador virtual y reinicio | Igual que reinicio; planta conserva kits físicos y penalizaciones | No asumir batería llena ni kit recogido; medir y registrar. |
| Pérdida de una cámara | watchdog de frames | Si la tarea pendiente exige esa cámara, parar/no identificar a ciegas | Continuar navegación segura si hay sensores suficientes; replanificar sin víctimas dudosas. |
| Visión lenta o colgada | edad de frame/job vencido | Control y watchdog siguen; descartar resultado viejo | Repetir observación con límite, después pasar a plan alternativo. |
| Patrón interrumpido/movimiento | IMU/flancos incompletos | Abortar, OFF, registrar fallo | Reintento sólo con nueva pose estable; jamás reanudar a mitad. |
| Tolva atascada/sensor sin salida | servo sin cambio de sensor tras ventana adaptativa | Cortar esfuerzo del servo, marcar canal `FAILED/UNCERTAIN` | Probar otro canal o declarar kit fallido; no consumir dos acciones por mismo id. |
| Fin de tiempo o batería crítica | reloj del árbitro/monitor batería | Si todavía hay ronda, dirigir a inicio sólo si retorno+5 s cabe y es seguro; si no, aterrizar movimientos/kits de forma segura | DONE por tiempo; nunca prolongar ronda. |

Un reinicio no borra el mundo: los kits desplegados siguen en el suelo, las víctimas identificadas por el juez mantienen su historial y el robot puede sufrir penalizaciones. Por eso firmware y planta comparten un registro persistente de acciones externas/idempotencia o el árbitro resuelve el estado autoritativo; el firmware G no obtiene ventaja de verdad oculta al recuperar. `FAULT_SAFE` de ingeniería se distingue de `LoP` oficial: la penalización/retroceso a checkpoint sólo ocurre por reglas/arbitraje, no porque el firmware simplemente desee reiniciarse.

## 5.6 Criterios de terminado del firmware de aplicación

1. En O, portar y comparar transiciones de agenda/libro; en G, ninguna consulta a verdad. El FSM puede impedir una acción insegura, pero se registra `veto` y no se cambia el puntaje oficial.
2. Pruebas de tiempo real con jitter/latencia: durante toda espera de5000 ms el watchdog y el control siguen latiendo; un frame lento no prolonga la ronda sin registrarla. Relojes verificados en hardware.
3. Prueba de corona en osciloscopio: cinco pulsos500 ms ON/500 ms OFF =5000 ms para ID; fijo5000 ms para salida; OFF fuera de estados; abortos inmediatos por movimiento. Repetición de acción no reinicia secuencia.
4. Azul: robot quieto5 s reales antes de cualquier paso, pérdida/penalización modelada si falla; no se acredita el bonus antes de la visita siguiente.
5. Semicírculo: congelar pose y huella durante ID; en entrega comprobar kit completo dentro y robot/apéndices completos fuera con tolerancia; prueba negativa de kit sobre borde/inmóvil parcial.
6. Kits/fichas: secuencia harmed dos, stable uno, unharmed cero; inventario y atascos; LoP y reinicio con mundo persistente; no doble gasto.
7. Salida: sólo sobre inicio designado confirmado, quieto5 s continuos con luz fija; devuelve tiempo/puntos a juez y no los autoatribuye.

La convergencia de todas estas condiciones es la especificación ejecutable para el siguiente paso de ingeniería; todavía hay que implementar los módulos, compilar en ESP32 y validar ensayos reales. El documento 06 traduce esta máquina de estados en interfaces, archivos, responsabilidades del simulador y matriz de pruebas.
