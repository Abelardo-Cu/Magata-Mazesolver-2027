---
titulo: "ARES-P2-SIM — documentación de implementación para simulación digital"
version: "1.0"
fecha: "2026-12-29"
estado: "Especificación de ingeniería para construir y validar el gemelo digital; no es firmware terminado ni certificación física"
---

# ARES-P2-SIM v1.0 — de ARES v2 al robot virtual con código Arduino C++

Esta carpeta es la especificación completa para construir un **simulador digital del robot real ARES-P2**: el firmware se escribe como Arduino C++ para ESP32, con bibliotecas reales de sensores/actuadores y una HAL delgada; en el simulador se compila el mismo código de aplicación y se sustituyen la planta, los pines y los dispositivos por modelos virtuales. El simulador posee el laberinto y calcula la física; el firmware sólo puede leer lo que leería el robot.

> **Regla de oro:** el plano mundial, las etiquetas ocultas y el puntaje concedido por el juez viven en el lado simulador. El firmware recibe distancias, IMU, imágenes/observaciones y confirmaciones físicas. Nunca recibe `posicion_real`, `tipo_verdadero`, `lineal/flotante` ni `puntos` como si fueran lecturas de un sensor.

## 1. Qué contiene y qué no

**Sí contiene**

- el contrato del mundo virtual y del juez, con las restricciones del Rescue Maze 2027 que afectan al generador;
- el acomodo de sensores y actuadores del montaje de referencia ARES-P2, sus ejes, márgenes y datos producidos;
- la transcripción matemática de la política **ARES v2** implementada en [`../puntuacion_maxima/politicas_normativas.py`](../puntuacion_maxima/politicas_normativas.py), incluidas sus entradas, empates y condiciones de salida;
- la separación entre el **kernel de decisión ARES v2** y las capas que el banco Python no implementa: percepción, movimiento, máquina de estados reglamentaria, tolva y seguridad;
- el protocolo SIL recomendado para usar el mismo sketch Arduino en la placa y en el simulador;
- modelos de referencia, valores iniciales, pruebas de aceptación y trazabilidad.

**No contiene ni promete**

- firmware Arduino compilable terminado, modelo de visión entrenado, CAD, tarjeta PCB ni lista de compras cerrada;
- una puntuación garantizada: ARES v2 es una política de agenda heurística, no un óptimo global demostrado;
- validez experimental de motores, L298P, regulador, IMU, ToF, cámaras o tolva. Las coordenadas de montaje son un **gemelo de referencia** que hay que ajustar con mediciones;
- un laberinto oficial fijo. El tamaño 15×15 del banco es una configuración de experimento, no una regla.

## 2. Documentos: leer en este orden

| # | Documento | Pregunta que responde |
|---:|---|---|
| 1 | [01_mundo_reglas_y_juez.md](01_mundo_reglas_y_juez.md) | ¿Qué mundo se simula, qué es verdad oculta, qué ve el robot y cómo puntúa el juez? |
| 2 | [02_sensores_y_percepcion.md](02_sensores_y_percepcion.md) | ¿Dónde va cada sensor, hacia dónde mira, qué datos entrega y cómo se convierte en entradas del algoritmo? |
| 3 | [03_algoritmo_ares_v2.md](03_algoritmo_ares_v2.md) | ¿Cuál es exactamente el algoritmo que elige la siguiente celda, con fórmulas, pseudocódigo y límites? |
| 4 | [04_actuadores_y_control.md](04_actuadores_y_control.md) | ¿Cómo se mueve el robot, cómo se liberan kits y qué actuaciones reglamentarias existen? |
| 5 | [05_firmware_maquina_de_estados.md](05_firmware_maquina_de_estados.md) | ¿Cómo se integran ARES, sensores, motores, luz y tolva en un firmware no bloqueante y seguro? |
| 6 | [06_simulador_contratos_y_pruebas.md](06_simulador_contratos_y_pruebas.md) | ¿Qué interfaces C++/HAL, archivos de configuración y pruebas deben existir para que el gemelo digital sea reproducible? |
| 7 | [anexo_valores_de_referencia.json](anexo_valores_de_referencia.json) | Parámetros iniciales editables de la planta virtual, montaje y perfiles de juez. **No son reglas.** |

Fuentes primarias del proyecto: [reglamento oficial sintetizado](../reglamento/reglamento-2027.md), [PDF oficial archivado](../reglamento/fuentes/RCJRescueMaze2027-final_LastUpdated-2026-12-18.pdf), [informe y banco ARES v2](../puntuacion_maxima/informe_ares.md), [dictamen de compatibilidad](../puntuacion_maxima/dictamen_compatibilidad.md) y [plan físico ARES-P2](../robot_fisico/plan_armado_robot_ares.md). Si esta carpeta contradice el PDF inglés, prevalece el PDF.

## 3. Etiquetas de evidencia usadas

| Etiqueta | Significado | Puede cambiarse |
|---|---|---|
| **[R]** | Regla oficial o lectura conservadora documentada del reglamento. | No. Si cambia la norma, se actualiza el juez y se revalida. |
| **[A]** | Ecuación o comportamiento del kernel ARES v2 del banco Python. | Sólo versionando la política; para reproducir resultados, no tocar. |
| **[B]** | Parámetro de experimento del banco (por ejemplo `move_time=1 s`, `kit_time=1 s`, semillas). | Sí, para campañas; nunca presentarlo como regla. |
| **[I]** | Decisiones de ingeniería del equipo ya registradas (4 motores, ESP32 principal, mínimo 2 ESP32-CAM, 4 ToF, giroscopio, sin encoders en base). | Cambio de arquitectura explícito y prueba nueva. |
| **[E]** | Propuesta de referencia de esta especificación para que la simulación sea ejecutable: coordenadas, modelo de ruido, pines lógicos, parámetros de planta. | Sí, tras medir el robot real o justificar el modelo. |

## 4. Las tres capas que no deben confundirse

```text
┌─────────────────────────────────────────────────────────────────────┐
│ CAPA 3 — SIMULADOR / JUEZ / PLANTA VIRTUAL                         │
│ verdad: laberinto, muros, víctimas, pose, contacto, luces, kits   │
│ calcula: render de cámaras, raycast ToF, IMU, dinámica, puntos     │
│ expone: HAL virtual, lecturas crudas, eventos de mundo y resultado │
└───────────────▲───────────────────────────────────────┬─────────────┘
                │ lecturas filtradas / eventos           │ órdenes fabricadas
┌───────────────┴───────────────────────────────────────▼─────────────┐
│ CAPA 2 — FIRMWARE ARES-P2 (Arduino C++ real, ESP32)                 │
│ percepción → mapa observado → agenda ARES v2 → motion → tolva/luz  │
│ libro interno de misión, temporizadores, watchdog, control seguro   │
│ misma lógica en placa y en simulador; sólo cambia la HAL            │
└─────────────────────────────────────────────────────────────────────┘
┌─────────────────────────────────────────────────────────────────────┐
│ CAPA 1 — NÚCLEO ARES v2 (portable C++)                              │
│ datos ya observados + belief de recompensa → siguiente candidato   │
│ determinista, sin acceso a la planta, sin memoria del mundo oculto │
└─────────────────────────────────────────────────────────────────────┘
```

ARES v2 resuelve **qué frontera visitar a continuación** sobre un grafo ya recorrido. No resuelve por sí solo: reconocer una ficha, navegar entre centros, estimar cuándo se llegó, mantener el robot dentro del semicírculo, ejecutar el patrón de luz o soltar un kit. Esta especificación añade esas capas sin atribuirles los resultados del banco.

## 5. Dos modos obligatorios del simulador

| Modo | Qué etiquetas recibe el firmware | Uso permitido |
|---|---|---|
| **O — Oráculo de banco** (`ORACLE_BENCH`) | El adaptador de investigación entrega al kernel la misma información idealizada que `SimuladorNormativo`: tipo de ficha, víctimas con `valor_maximo` y geometría oficial, visitas ya contabilizadas. | Reproducir/verificar el port C++ contra Python, depurar fórmulas. **No** demostrar autonomía visual. |
| **G — Gemelo digital ciego** (`DIGITAL_TWIN`) | Sólo salidas de la HAL: ToF, IMU, render de cámaras y confirmaciones de mecanismos. El juez y la planta mantienen la verdad en un objeto inaccesible al firmware. | Simulación del robot de competición. Usa la adaptación de creencias de la sección 3.10 del documento del algoritmo. |

`ORACLE_BENCH` es un banco de pruebas de la política; `DIGITAL_TWIN` es el producto. Un resultado obtenido en O nunca se reporta como resultado de G. Para que el firmware no haga trampa ni accidentalmente, los dos backends deben ser bibliotecas enlazadas distintas y la compilación G no debe exponer los campos `GroundTruth`.

## 6. Invariantes de oro para la implementación

1. **Tiempo y unidades:** SI; metros, radianes, segundos, voltios. Yaw positivo = antihorario visto desde +Z. PWM es adimensional 0–255 para esta especificación.
2. **Tiempo reglamentario:** la ronda dura como máximo **480 s incluyendo calibración** [R]. Los 5 s de identificación, 5 s de salida y cada espera azul son tiempo real de misión, no tiempo acelerado sin contabilizarlo.
3. **No bloqueo:** ninguna espera de cientos o miles de milisegundos congela tracción, watchdog, avance de timers ni registro. Las esperas son estados con `millis()`/temporizadores; los patrones de luz usan hardware/RMT o interrupción temporizada fiable.
4. **Orden de autoridad:** parada de emergencia / watchdog / batería → seguridad de movimiento → reglas de ficha y luz → agenda ARES → control PID. Una orden de ARES no puede saltarse una prohibición reglamentaria.
5. **Idempotencia:** una orden repetida por timeout de comunicación no giro dos veces, no cobra dos víctimas, no dispara dos servos ni reinicia un patrón ya vencido. Cada acción tiene `action_id`, estado y acuse.
6. **Confirmar antes de contabilizar:** haber ordenado `servo.move()` no es kit desplegado; haber ordenado PWM no es celda alcanzada; el firmware mantiene un libro interno basado en observaciones y acuses de la planta. El juez mantiene el libro oficial.
7. **Cero verdad oculta en firmware G:** ni mapa, ni random seed, ni lista de víctimas, ni etiquetas lineal/flotante se exponen. Toda decisión se reconstruye desde stream de sensores.
8. **Reproducibilidad:** mundo, sensores, tiempo y firmware registran semilla, versiones y hashes; dos ejecuciones de la misma build/semilla con el mismo backend dan la misma traza hasta el redondeo documentado.

## 7. Brechas conocidas que el simulador debe hacer visibles

| Brecha | Estado real | Decisión para ARES-P2-SIM |
|---|---|---|
| ARES v2 es agenda de puntuación, no firmware completo | El banco supone movimiento por arista, detección perfecta y despliegue automático. | El kernel se porta tal cual; perímetro, control y FSM son capas nuevas etiquetadas [E], no se mezclan con lo ya validado [A]. |
| Recompensa oculta | `EstadisticaLisas` usa `valor_maximo` real de víctimas vistas, incluida geometría lineal/flotante que el robot no ve por apariencia. | O puede usarlo para regresión. G usa beliefs observables (§3.10) y mide la puntuación real por separado. El λ=16 nominal no garantiza el mismo ranking con beliefs. |
| Radio del robot vs. semicírculo | El banco usa robot puntual; el reglamento exige robot dentro para identificar y completamente fuera para entregar. | El juez virtual trabaja con huella física. Perfil por defecto basado en centro para identificación (verificar con comité); entrega con círculo de robot fuera. Nunca reducirlo a un booleano regalado por el mundo. |
| Rampas, escaleras, escombros y terreno | Herramientas de puntuación existen; ARES v2 no los planifica ni el banco original los simula como relieve. | El mundo puede generarlos; el perfil base no los recorre ni los diputa como premio. Un perfil HZ opt-in exige controlador de terreno y pruebas aparte. |
| Sin encoders | Decisión del equipo [I]; giroscopio da yaw, no distancia viajada. | La planta no expone encoders en base. El firmware estima avance con modelo de velocidad/rueda calibrado y anclas visuales/ToF; el error se mide. Encoders opcionales requieren cambio de arquitectura. |
| Visión en ESP32-CAM | Modelo/óptica y reparto sin seleccionar; poca RAM/CPU. | La HAL ofrece imágenes/observaciones con tiempo de cómputo; entrenar y medir. No asumir clasificador perfecto en G. |
| L298P y energía | Corriente de dos motores por canal y picos de 2–3 cámaras/servos sin medir. | La planta virtual puede modelar caída de riel y atasco, pero umbrales reales se calibran en mesa. Una orden de alto consumo no crea potencia disponible. |

Estas brechas ya están reconocidas en [`dictamen_compatibilidad.md`](../puntuacion_maxima/dictamen_compatibilidad.md); esta carpeta las convierte en contratos verificables.

## 8. Definición de terminado de una implementación del gemelo

Una build candidata sólo se declara integrada cuando: (a) el test de paridad C++/Python reproduce la misma secuencia de candidatos y decisiones del kernel O; (b) el juez virtual supera los casos dorados de puntuación; (c) el firmware G completa misiones en laberintos generados sin leer verdad oculta; (d) las pruebas de luz, azul, semicírculo, kits, LoP y tiempo quedan registradas; y (e) se informan precisión, colisiones, varianza de puntuación y latencia, no sólo el mejor score. La matriz concreta está en el documento 6.

## 9. Cambios

- **1.0 (29-12-2026):** primera especificación ARES-P2-SIM. Consolida ARES v2 del banco vigente, arquitectura física v0.4 y reglamento 2027; añade capas de percepción, control y simulación con etiquetas de evidencia. No modifica el código ni los resultados de [`../puntuacion_maxima/`](../puntuacion_maxima/README.md).
