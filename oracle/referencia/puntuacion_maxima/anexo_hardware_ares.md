# Anexo de hardware para ejecutar ARES v2 con reglas oficiales

**Estado (v0.4, 29 de diciembre de 2026):** arquitectura base elegida por el equipo: cuatro motores en tracción 4×4 convencional, cuatro ToF cardinales, ESP32 principal con shield expansor previsto, **mínimo dos módulos ESP32-CAM con misiones separadas y hasta tres si son necesarios**, giroscopio y encoders ausentes en la etapa inicial. Decisiones de electrónica con modelo abierto: regulador Pololu de 5 V, L298P previsto con dos motores por canal y multiplexores. Supuestos provisionales adicionales: LED local por cámara, LiPo 3S 11.1 V 2100 mAh o Li-ion equivalente, motores RoboRobo probables, ruedas de goma y chasis MDF de 3 mm probable. El grado de cada decisión y sus comprobaciones están en [`../robot_fisico/registro_decisiones_ares_p2.md`](../robot_fisico/registro_decisiones_ares_p2.md). Ningún componente está comprado, montado ni medido; no es una lista obligatoria del reglamento.

## 1. Qué debe hacer el robot real que el banco no demuestra

El banco v2 es un simulador de decisión de rutas. Supone robot puntual, identificación instantánea al llegar a una ficha lisa, despliegue automático del número máximo útil de kits y una recompensa de víctima conocida. Un robot físico debe resolver, como mínimo: localización y movimiento, lectura robusta de paredes, clasificación visual de fichas y víctimas, conteo de kits físicos, expulsión que cumpla el semicírculo, temporización de luz reglamentaria, detección de LoP y regreso. Por eso las cifras del informe son una cota de referencia del banco, no una predicción directa de puntaje.

## 2. Conteo de sensores y cámaras

Se cuentan módulos o transductores, no cables, shields ni repuestos. La base elegida para el prototipo contiene **un IMU, cuatro ToF y dos módulos ESP32-CAM como mínimo**, con hasta tres cámaras si se justifica, sin encoders obligatorios:

| Grupo | Cantidad | Función |
|---|---:|---|
| IMU de 6 o 9 ejes | 1 | Rumbo relativo por giroscopio, inclinación y detección de quietud; chip y fusión por decidir; no confiar en magnetómetro dentro de campos de motor |
| Encoders incrementales | 0 en la base | No hay medida directa de rotación de ruedas en esta etapa; giroscopio y ToF son las referencias. Son mejora opcional futura, no requisito ni promesa |
| Sensores de distancia direccionales | 4 | Frente, derecha, atrás e izquierda para paredes y puertas; familia ToF láser o equivalente elegido y validado |
| Módulos ESP32-CAM | **2 como mínimo; hasta 3 si son necesarios** | Visión de propósito general programable. Dos módulos con misiones separadas, candidatas víctima y piso; la tercera función de apoyo se justifica con cobertura, precisión o tiempo. Familias populares probables y reparto de inferencia según eficiencia medida |

A partir de ahí:

- **+1 ToF orientado al terreno** opcional: sería un quinto transductor, adicional a los cuatro cardinales; ayuda a detectar piso, rampa, escalón o resalto, pero no demuestra por sí solo cumplimiento en Hazard. Si se omite, hay que limitar la estrategia a terreno caracterizado.
- **Dos ESP32-CAM** forman la base mínima de visión con misiones separadas; por ejemplo, un módulo a víctima y otro a piso, con montaje, enfoque y exposición independientes. El conteo de módulos sensoriales de esa base es 1 IMU + 4 ToF + 2 cámaras = **7 módulos**. Un **tercer ESP32-CAM** de apoyo —horizonte/navegación u otro detalle a decidir— llevaría el conteo a **8 módulos**; no es obligatorio comprarlo si dos bastan, pero el diseño debe admitirlo. El ESP32 principal, shield, driver L298P, regulador Pololu y multiplexadores son electrónica de control/alimentación, no se suman a esta cifra de transductores.
- **LiDAR:** no forma parte de la base decidida. La comparación teórica anterior se conserva como antecedente, pero no se presupuesta un LiDAR 360° ni se cuenta como sustituto elegido de los cuatro ToF.
- **Encoders futuros:** no se cuentan en la base. Si se añaden más adelante, su número y pines se decide tras medir la deriva; no cambian las decisiones de motor, IMU ni ESP32 ya tomadas.
- **Luz local por cámara:** el LED integrado de la ESP32-CAM o un LED pequeño añadido pertenece a la iluminación de visión; no es un sensor ni sustituye la corona regulada. Hasta tres LEDs locales más la corona deben entrar en el presupuesto de 5 V y en las pruebas de exposición/reflejos.

Las cifras anteriores son de arquitectura, no un récord. Si un sensor de propósito general integra varias funciones (por ejemplo un módulo con IMU y magnetómetro), se cuenta el módulo y se declara qué funciones se usan. ESP32-CAM es una placa programable con cámara de propósito general; las restricciones de construcción siguen: sensores y bibliotecas generales sí con código propio y comprensible, módulos cerrados de visión que resuelvan la tarea primaria no.

## 3. Cámaras e iluminación

| Cámara | Posición objetivo | Trabajo | Riesgo a controlar |
|---|---|---|---|
| Candidata víctima | Frontal-superior, inclinación ajustable; posición a diseñar con maqueta/CAD | detectar sonriente vs cognitiva, cinco anillos con valores −2…−2 y suma 0/1/2; no confundir con luces de Entry | desenfoque a corta distancia, reflejos, rotación, poca luz, movimiento; iluminación difusa de buena reproducción cromática, LED local controlado y exposición validada con la cámara real |
| Candidata piso | Frontal-inferior gran angular, enfoque cercano; posición a diseñar | tipo de ficha, borde, centrado sobre inicio, proximidad a negras | vibración, distorsión, reflejo especular; validar con modelos impresos a escala y ángulos reales. Un OV2640 de enfoque fijo puede no enfocar bien ambas distancias |
| Tercera de apoyo | No decidida | Horizonte/navegación u otro ángulo de detalle, sólo si dos módulos no dan cobertura/tiempo | peso, consumo, pines, ancho de banda y complejidad; no añadir cámara sin un hueco medido que lo justifique |
| Módulos | ESP32-CAM programable, **2 mínimos, hasta 3**; familia popular como supuesto | cámara de propósito general, no un módulo cerrado de reconocimiento | modelo exacto, memoria PSRAM, cuadros por segundo, exposición, enfoque, calor y picos de corriente. El reparto de inferencia se elige donde sea más eficiente |

**Iluminación local de visión:** supuesto del equipo: usar el LED integrado de cada ESP32-CAM si la placa real lo trae; si no, añadir manualmente un LED pequeño a cada cámara. Debe alimentarse regulado con resistencia o interruptor transistor/MOSFET y controlarse por GPIO; comprobar que no deslumbre, no queme la imagen, no caliente en exceso y consuma dentro del presupuesto. Es luz de cámara, no la señal reglamentaria; su parpadeo no puede confundirse con identificación.

La **luz observada por el juez** es un actuador reglamentario, no ilusión decorativa. Se recomienda corona visible de 360° con difusor, controlada por temporizador hardware/RMT del ESP32 o un temporizador auxiliar programable si se demuestra necesario. Identificación oficial: cinco ciclos de 500 ms encendido y 500 ms apagado = 5 s, incluyendo el último apagado; robot dentro del semicírculo y estacionario, sin giro. Salida: luz fija 5 s sobre inicio. Un uso no autorizado puede ser misidentification de −5. El color no está fijado; use un patrón inequívoco y no reutilice el LED integrado de la ESP32-CAM ni luces de depuración visibles como señal.

## 4. Computación y control

| Nivel | Decisión actual | Responsabilidad | Motivo o límite |
|---|---|---|---|
| Control principal | ESP32, placa popular probable, modelo exacto por confirmar; shield expansor previsto | PWM de cuatro motores mediante L298P previsto, IMU, cuatro ToF con multiplexor, servos, lógica ARES si cabe, registro, watchdog y parada segura | reemplaza la arquitectura anterior SBC+MCU; el shield no añade cómputo. Debe demostrar pines, RAM, tiempos, niveles 3.3 V y convivencia de tareas |
| Visión | **dos módulos ESP32-CAM con misiones separadas como mínimo; hasta tres si se justifican**, familia popular probable | captura, exposición, preprocesamiento y clasificación de víctima/ficha/piso; resultado o características al controlador | visión embebida es mucho más restringida que una SBC; la asignación de inferencia y el número final 2/3 se deciden midiendo exactitud, latencia, RAM y consumo. No está demostrada para todas las clases |
| Enlace y multiplexores | enlaces cortos versionados ESP32↔cámaras; multiplexor I²C (por ejemplo TCA9548A o equivalente 3.3 V) para ToF/IMU | órdenes idempotentes, observaciones con marca de tiempo y acceso ordenado a sensores con dirección repetida | las cámaras son microcontroladores y no esclavas del mux I²C; verificar canales, pull-ups, UART/SPI disponibles y que la comunicación no bloquee motores, corona ni watchdog |

El banco v2 usa `move_time` y `kit_time` como segundos por acción; no demuestra que la política quepa en un ESP32. Las funciones `elegir` de ARES son principalmente estadística y aritmética sobre candidatos, sin aprendizaje profundo, pero dependen de operaciones del simulador Python y no se han medido en hardware. Medir primero el latido percepción→decisión→actuación, memoria libre y energía. Si ARES tarda más que un ciclo de control, el firmware debe congelar movimiento y mantener la reserva de seguridad; no debe improvisar una orden. Una política más frugal puede ser la opción realista hasta disponer de esa medición. El equipo decidió procesar la imagen donde sea más eficiente: comparar inferencia local en cada cámara, envío de características/miniaturas al principal o reparto por rol; no hay aún asignación cerrada.

## 5. Presupuesto de movimiento y alimentación

- **Tracción decidida:** cuatro motores y cuatro ruedas de goma, dos por lado en acomodo 4×4 convencional delantero/trasero. Gira por patinaje diferencial entre lado izquierdo y derecho. No es la base anterior de dos ruedas y dos omnis; tampoco se presupone mecanum. Se debe medir el deslizamiento lateral y la respuesta de cada motor. Los motores RoboRobo son la familia probable, modelo pendiente.
- **Driver eléctrico previsto:** L298P con dos motores en paralelo por canal (izquierda/derecha). El L298 clásico se especifica alrededor de 2 A por puente con límites térmicos y presenta caída de tensión; dos motores por canal suman corriente en arranques y atasco. Es obligatorio medir corriente por lado con carga y comprobar disipación/nivel lógico 3.3 V del shield. Si dos motores exceden el margen, revisar driver MOSFET o asignación de canales; no se asume todavía que L298P baste.
- **Shield y multiplexores:** el shield expansor es adaptador de pines/alimentación, no más RAM/CPU. Verificar pines PWM, UART, I²C y que ningún nivel de 5 V entre a GPIO ESP32 (3.3 V). Los multiplexores para ToF/IMU deben ser compatibles con 3.3 V, dirección, corriente y latencia; las ESP32-CAM requieren alimentación y enlace propios.
- **Sin encoders en la base:** el giroscopio da rumbo relativo y los ToF dan referencias de distancia; no hay odometría directa de rueda. El avance se estima por PWM/tiempo y corrección con paredes. Batería, carga y fricción cambian la velocidad; la deriva debe medirse antes de confiar en trayectos largos a ciegas.
- **Diámetro/velocidad:** ruedas ≈60–75 mm y reductora que permita ≈0.25–0.35 m/s en piso son puntos de partida. A 0.30 m/s, una rueda de 70 mm gira ≈82 rpm; una de 60 mm ≈96 rpm. No es una promesa: el tiempo real incluye aceleración, alineación, centrado y frenado, y la selección final de motor/reducción sigue abierta.
- **Chasis:** objetivo compacto de planta casi circular de 200–225 mm de diámetro exterior incluyendo ruedas/protectores, altura total ≤225 mm y altura de techo reglamentaria 250 mm; medir la versión terminada con cables y mástil. Material principal probable **MDF de 3 mm**, con PLA alternativo para piezas geométricas; reforzar soportes de motor/batería/tolva, sellar cantos, ventilar calor y evitar humedad. Las fichas oficiales miden 26–32 cm y los muros ≥12.5 cm; el robot debe caber también con tolerancias de campo. No usar el diámetro como cota reglamentaria inventada.
- **Masa y centro:** batería baja y centrada, rigidez torsional, cuatro ruedas coplanares y con contacto; objetivo de referencia ≈1.3–1.5 kg sin kits, a revisar con masa real. El peso de kits, servos y batería cuenta; no hay máximo reglamentario fijo de unidades, pero cada kit extra consume volumen, par y autonomía.
- **Energía:** **probable LiPo 3S de 11.1 V nominales y 2100 mAh, o Li-ion equivalente**; energía nominal de referencia ≈23.31 Wh, no autonomía medida. Confirmar corriente de descarga, protección/BMS, conector, cargador, fusible e interruptor. **Regulador Pololu de 5 V previsto, modelo y corriente por determinar:** debe sostener un ESP32 principal, 2–3 ESP32-CAM, LEDs locales y periféricos; los servos pueden necesitar riel separado. No usar el regulador para motores, ni alimentar cámaras desde GPIO. Medir caída de riel al arrancar cuatro motores/capturar cámaras y probar 480 s con reserva.

## 6. Tolva de kits: corregir la suposición v1

El anexo anterior hablaba de «kits oficiales que el robot debe rescatar» y de hasta dos a bordo. Eso no es la regla 2027. Los kits son unidades físicas aportadas por el equipo, viajan con el robot, no hay máximo publicado de cantidad y cada una puntúa una vez tras cumplir geometría y condiciones. El banco v2, en cambio, supone que siempre hay un kit disponible y que el despliegue ocurre automáticamente. Es la brecha hardware-modelo más importante.

Requisitos de diseño:

1. Cada kit desplegado debe medir al menos **1.5 cm en cada dimensión** y volumen ≥**3.375 cm³**. Conviene superarlo ligeramente y comprobar volumen real de la geometría desplegada, no sólo la envolvente de diseño. Forma y material son libres.
2. Para una víctima herida hacen falta dos kits válidos; para una estable uno; para una ilesa ninguno. El robot necesita inventario suficiente para la misión que pretende, o recuperar kits ya desplegados si su mecánica lo permite sin incumplir reglas. Los kits desplegados no reaparecen solos tras un LoP.
3. La entrega se hace sólo después de identificación válida, con el robot **completamente fuera del semicírculo de 15 cm** y cada kit **completamente dentro, desplegado y detenido**. La lectura conservadora es que ninguna parte del robot —chasis, ruedas o apéndice desplegado— invada el área al entregar. El área es un semicírculo de radio 15 cm proyectado desde el muro de la víctima hacia el corredor; no es un círculo completo.
4. Propuesta mecánica: tolva de baja altura con unidades individuales retenidas, canales de liberación de dos o más vías y sensores de presencia/salida. Un actuador lineal corto, compuerta con rampa o empujador controlado puede depositar suavemente el kit en la zona interior; no lanzarlo con energía sobrante. La recuperación de unidades es opcional y sólo tiene sentido con agarre seguro; no asumirla para el puntaje.
5. Validación obligatoria con plantilla física: marcar el semicírculo de radio15 cm, colocar el robot en posición de identificación y luego en posición de entrega, grabar desde arriba y verificar por vídeo que robot y kits cumplen. Medir 100 ciclos: unidad expulsada, tiempo hasta quiescencia, dispersion lateral, atascos y consumo pico. La geometría exacta de borde y centro no está desarrollada en detalle por la norma; dejar margen y consultar casos límite al juez.

## 7. Capa de cumplimiento que debe programarse

```text
INICIO
  ├─ sobre ficha inicio, robot estacionario: luz fija 5.0 s → exit válido
  ├─ ficha negra / contacto no autorizado / atasco declarado → LoP: −15 reliability
  ├─ ficha azul: permanecer quieto 5.0 s; sólo después visitar otra ficha válida
  ├─ ficha lisa con víctima: dentro del semicírculo, quieto
  │     luz: 500 ms on / 500 ms off × 5 ciclos = 5.0 s exactos
  │     clasificar sonriente/cognitiva y anillos; registrar una sola identificación por víctima
  ├─ entrega: robot completamente fuera; kit completamente dentro, desplegado y quieto
  └─ misidentification: luz usada sin identificación/salida válida → −5 total
```

Un ToF de terreno —si se añade— y los sensores de corriente deben alimentar paradas de seguridad, no autorizar a ARES a ignorar la reserva. La temporización de luz y quietud debe apoyarse en timers hardware y watchdog, no en que el planificador o la inferencia terminen a tiempo. El estado “azul pendiente de confirmación” no se marca como cobrado hasta la visita posterior; en hardware conviene registrar la hora de detención y no girar ni actuar durante la espera conservadora de cinco segundos. Todas las cifras de tiempo de firmware deben medirse con instrumentación.

## 8. Criterios de aceptación antes de llamar «ARES integrado»

| Prueba | Criterio objetivo inicial |
|---|---|
| Seguridad eléctrica y tracción | fusible correcto; corriente por canal L298P medida con dos motores por lado y dentro de margen térmico/eléctrico; riel Pololu de 5 V estable con 1 ESP32 + 2/3 ESP32-CAM y LEDs; sin reinicios al arrancar motores o servos; parada de emergencia efectiva por hardware |
| Giro y avance sin encoders | error de rumbo y distancia medido en varias distancias/ángulos y suelos; deriva del giroscopio y variación de PWM por batería cuantificadas; incertidumbre suficiente para reserva de salida |
| Cómputo embebido | portación de la política elegida al ESP32 con memoria, pila y latencia de peor caso medidas; corona y watchdog siguen atendidos durante captura o decisión |
| Paredes | detección correcta de las cuatro direcciones con distintos colores de muro y luz ambiental; sin leer víctimas como puertas |
| Visión de fichas | exactitud de clasificación y rechazo de señuelos/colores no válidos en condiciones de iluminación de pista |
| Visión embebida | sensibilidad/especificidad de sonriente/cognitiva y suma de anillos, además de fichas de piso, con ESP32-CAM real y LED local en condiciones físicas; tasa de rechazo ante señuelos, luces accidentales y desenfoque; matriz de confusión, memoria, FPS, latencia y consumo registrados; decisión justificada de 2 o 3 módulos y de dónde se infiere |
| Protocolo de identificación | osciloscopio o captura: 5 ciclos, 5.000 s nominales incluyendo cierre apagado; inmóvil todo el tiempo; salida fija 5 s |
| Kits | 100 expulsiones consecutivas registradas; cada kit dentro y detenido; robot completamente fuera; tiempo y energía reales |
| Azul y LoP | simulación inyectada de abandono prematuro, negra, atasco y pérdida de enlace; el libro de auditoría coincide con el vídeo |
| Rampa/terreno | cruzar los obstáculos oficiales representativos con carga real; registrar tiempos/pendientes; si no se supera, restringir la estrategia en vez de maquillar el modelo |
| Energía | prueba completa de 480 s desde batería al 100 % con reserva medida; repetir tras varias misiones/cargas |

Sólo cuando estas mediciones existan se puede sustituir `move_time`, `kit_time`, probabilidades de identificación y disponibilidad de kits del banco por valores empíricos y repetir la evaluación de políticas. Hasta entonces, ARES v2 es una hipótesis racional y auditable; los sensores y el plan descritos son el camino para ponerla a prueba, no la evidencia de que ya esté lograda. La actualización 0.4 registra decisiones y supuestos provisionales de hardware —mínimo dos ESP32-CAM y hasta tres, iluminación local, MDF 3 mm probable, L298P previsto con dos motores por canal, Pololu 5 V, mux, batería 3S— y sus comprobaciones; no cambia las cifras experimentales del banco ni declara cumplimiento físico ya demostrado.

## 9. Referencias de diseño

La justificación del banco está en [`informe_ares.md`](informe_ares.md). Las restricciones reglamentarias primarias están en [`reglamento-2027.md`](../reglamento/reglamento-2027.md), especialmente §3.2 sobre sensores, §4.4.6 sobre área, §6 sobre tiempos y fichas, §7 sobre identificación y kits. El plan de armado y su registro de decisiones se actualizan en [`robot_fisico`](../robot_fisico/plan_armado_robot_ares.md); el plan original v1 queda aislado como histórico.
