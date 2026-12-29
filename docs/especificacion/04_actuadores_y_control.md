---
titulo: "ARES-P2-SIM 04 — Actuadores, electrónica de interfaz, movimiento y mecanismos"
version: "1.0"
fecha: "2026-12-29"
---

# 4. Actuadores: qué se manda, cómo se mueve y qué confirma la planta

La arquitectura física es la acordada [I]: cuatro motores, L298P previsto con dos motores en paralelo por canal izquierdo/derecho, ESP32 principal con shield expansor, corona LED, tolva con servos y sensores por canal. Modelos concretos, pines físicos, corriente admisible y tiempos siguen abiertos. Aquí se fija primero un **contrato lógico de HAL** que el firmware obedece en placa y en simulación; después se da un modelo de planta de referencia [E].

## 4.1 Canales lógicos de salida

Los nombres lógicos son estables y no dependen del número de GPIO. La asignación física se rellena en `BoardConfig` cuando se elija placa/shield y se valida en mesa; **no se inventa un pinout de compra**.

| Canal lógico | Tipo de salida | Destino físico | Magnitud | Confirmación posible |
|---|---|---|---|---|
| `motor.left` | PWM+2 dirección | ENA/IN1/IN2 del puente izquierdo → dos motores en paralelo | `u_L∈[−1,+1]`, PWM0–255, sentido | IMU yaw, movimiento estimado; sin encoder no velocidad de rueda directa |
| `motor.right` | PWM+2 dirección | ENB/IN3/IN4 del puente derecho → dos motores en paralelo | `u_R∈[−1,+1]` | ídem |
| `crown` | LED/driver regulado | Corona visible360°, luz de identificación/salida | encendido/apagado, duty fijo | juez observa luz en mundo; firmware registra transiciones |
| `local_led[c]` | GPIO/PWM dimmer | LED local de cámara `c` | duty0–255 | corriente/exposición; no equivale a corona |
| `dispense[c]` | PWM servo o driver | Servo/retención del canal de kit `c` | ángulo `θ_c∈[θ_hold,θ_release]` | sensor de salida por canal + visión; servo sólo no confirma |
| `status` opcional | GPIO | LED de depuración no reglamentario | on/off | Nunca visible/confundible como corona; puede omitirse |
| `aux_terrain` opcional | PWM/dirección | Actuador de suspensión/rampa si existiera | fuera de línea base | Requiere arquitectura nueva y pruebas |

**Prohibiciones de diseño lógico**

- La corona no se conecta al mismo GPIO/PWM que `local_led` ni se usa como flash de visión o adorno de estado. Su driver debe poder mantener el patrón aun cuando el núcleo de visión esté ocupado.
- Un motor izquierdo y uno derecho no comparten intención opuesta por error de cableado lógico: si se detecta inversión de rueda en calibración se corrige en `BoardConfig` de banco, no cambiando la política.
- El firmware no escribe directamente pines de motores desde la visión ni desde el planificador. Todo pasa por `MotionController` y `SafetySupervisor`.

## 4.2 L298P: tabla de verdad y PWM

En un canal genérico tipo L298 con enable `E` y entradas de dirección `IN_a`, `IN_b`:

| Orden lógica | E | IN_a | IN_b | Efecto esperado en motor |
|---|---|---|---|---|
| Avance `u>0` | PWM `d=round(|u|·255)` | HIGH | LOW | Gira en sentido avance con energía proporcional a `d`. |
| Reversa `u<0` | PWM `d=round(|u|·255)` | LOW | HIGH | Gira en reversa con energía proporcional a `d`. |
| Parada activa / brake | HIGH o PWM extremo según driver | LOW | LOW | Motor sin corriente activa/freno; usar parada con rampa y luego E=0 para bajo consumo. |
| Freno rápido alto | HIGH | HIGH | HIGH | Cortocircuita bobinado (brake alto); puede usarse parada de emergencia; no para control normal. |
| Coast/deshabilitado | LOW | cualquiera | cualquiera | Sin par impulsado; rueda puede seguir inercialmente. Es el estado seguro energizado. |
| Sentido no permitido a la vez | HIGH | LOW+HIGH indeterminado | — | No aplica: firmware nunca asigna direcciones contradictorias. |

`u_L,u_R` son velocidades deseadas adimensionales: signo=sentido, magnitud=duty. En ESP32 se sugiere PWM LEDC de `20 kHz` [E] para motor fuera de rango audible, resolución8bits inicial. Frecuencia/resolución real se ajustan a timer libre del shield y specs del driver. La biblioteca Arduino real `ledcWrite`/driver HAL recibe duty; el simulador registra orden, tiempo y alimentación. La planta **no** convierte PWM directamente en velocidad perfecta: modela zona muerta, inercia, fricción, saturación y caída de batería.

**Dos motores por canal [I]:** lado izquierdo `FL+RL` comparten `ENA` y dirección; derecho `FR+RR` comparten `ENB`. Esto da tracción tipo tanque 4×4 de ruedas fijas: ambos motores del mismo lado reciben la misma intención. El firmware puede aplicar compensación por motor/rueda en `BoardConfig` si una rueda tiene ganancia ligeramente distinta, pero no dispone de PWM independiente por motor en el L298P de dos canales. Si la corriente suma de dos motores por lado supera el margen del driver, se modifica el hardware o asignación de canales [I]; no se esconde con software. La planta virtual permite cambiar `driver_current_limit_a` y detectar brownout/limitación, pero los valores reales se miden.

## 4.3 Cinemática de referencia 4×4 por deslizamiento

Marco de referencia: rueda izquierda/derecha en centros laterales `y=+b/2`, `y=−b/2`, `b=0.200 m` [E]; radio de rueda `r_w=0.035 m`. Sea `v` velocidad longitudinal del centro [m/s], `ω` velocidad angular yaw [rad/s] positiva antihoraria. Con el modelo ideal de trayectoria rodante sin patinaje lateral:

```text
v_R = v + ω·b/2          (ruedas derechas, lado y=−b/2)
v_L = v − ω·b/2          (ruedas izquierdas, lado y=+b/2)
ω_wheel,R = v_R/r_w ; ω_wheel,L = v_L/r_w
```

Comprobar signo: giro positivo antihorario tiene rueda derecha más rápida, izquierda más lenta/reversa en giro en sitio. Por tanto la orden de movimiento recibe `(v_cmd, ω_cmd)`:

```text
v_R_cmd = v_cmd + ω_cmd·b/2
v_L_cmd = v_cmd − ω_cmd·b/2
```

y se convierte a orden de lado con saturación/deadzone. En un giro real de vehículo skid-steer las cuatro ruedas deslizan lateralmente; la geometría ideal no reproduce el esfuerzo ni la aceleración angular real. La planta de referencia usa:

```text
τ_side·dω_w/dt = ω_wheel_target_eff − ω_w      (separable por lado, o modelo x'dot=f(x,u) equivalente)
ω_wheel_target_eff = deadzone_inversa(u_side)·ω_wheel_max·factor(bateria, carga)
ω_slip = factor_giro(ω) · ω_ideal ; v_slip = factor_avance(v) · v_ideal   // parámetros [E] calibrables
x_dot=v_slip·cosθ ; y_dot=v_slip·sinθ ; θ_dot=ω_slip
```

Valores iniciales [E]: `ω_wheel_max≈100 rad/s` (≈0.35 m/s con r0.035), constante de tiempo motriz `τ≈0.10 s`, zona muerta de duty≈8–12 %, ganancia angular skid `≈0.6–0.9` a calibrar, fricción estática que impide movimiento bajo umbral. No son datos del RoboRobo concreto. La batería LiPo3S nominal11.1 V [I] puede modelarse con resistencia interna y caída al acelerar; L298P tiene caída de saturación. El modelo debe ser lo bastante rico para reproducir arranques, inercia y errores de giro, y lo bastante simple para ser calibrado: registrar curvas reales PWM→velocidad/ángulo y ajustar.

**Sin encoders [I]:** `ω_wheel_true` es estado de la planta, no sensor del firmware. El firmware sólo ve IMU y ToF/cámaras. La odometría estimada `s_hat` se obtiene con modelo de velocidad:

```text
s_hat(t+Δ)=s_hat(t)+v_hat(PWM,σ̂_batería,carga)·Δ
v_hat = modelo calibrado de planta / tabla PWM→v    // incertidumbre crece con Δ y giros
θ_hat(t+Δ)=θ_hat(t)+(ω_IMU−biaŝ_g)·Δ
```

En el gemelo SIL, `v_hat` puede inicialmente usar los mismos parámetros nominales que la planta pero con error configurable; una simulación con modelo idéntico y sin ruido sería optimista y no cuenta como prueba de robustez. Para aceptación G se inyectan ganancia±15–25 %, batería descendente, fricción variable y deslizamiento de giro, y se mide el error de avance/centrado.

## 4.4 Control de movimiento y bucle cerrado

La salida de más alto nivel es una acción de misión `MOVE_TO(adjacent_cell)`/`TURN_TO(absolute_yaw)`/`REVERSE(distance)`/`STOP`. `MotionController` la traduce a comandos de motores en lazo de tiempo real; nunca bloquea esperando una imagen.

1. **Precondiciones:** pose estimada razonable, rumbo válido, obstacle check por ToF, reloj/watchdog sanos, estado de tolva compatible, arista que el mapa observado permite. Si hay duda, no arranca.
2. **Alineación:** calcular yaw objetivo desde dirección global del vecino en el mapa (`θ_des=atan2(dy,dx)`). Error angular `e_θ=wrap(θ_des−θ_hat)` en `(−π,π]`. Giro en sitio lento con `ω_cmd=Kpω·eθ` limitado, usando IMU como realimentación. Debe terminar cuando `|eθ|<tol_θ` durante ventana estable; si oscila, adaptar zona muerta/deriva. No se comisiona un giro de quince ciclos por tiempo ciego.
3. **Avance centrado:** a velocidad crucero baja, objetivo `v_cmd>0`. Error lateral `e_y` desde ToF laterales. Ley de referencia, ganancias a calibrar [E]:

```text
ω_cmd = clamp(Kp_yaw·wrap(θ_des−θ_hat) + Kp_lat·e_y, −ω_max, +ω_max)
e_y = (d_raw_L − d_raw_R)/2          si ambas paredes laterales presentes
```

Con ambas paredes, `e_y<0` si robot se arrimó a la izquierda; la componente `Kp_lat·e_y` negativa hace girar horariamente para recentrar. Si sólo hay pared izquierda, usar `e_y=d_raw_L−(p/2−offset_L)`; si sólo derecha, `e_y=(p/2−offset_R)−d_raw_R` con signo que corrige alejamiento/acercamiento; al desaparecer una pared, suavizar referencia/decaimiento en lugar de dar un giro brusco. Sin paredes no hay referencia lateral: seguir θ_hat y usar borde/centro de ficha de `CAM_F` si es fiable. Ganancias Kp/Ki/Kd se sintonizan en simulador con retardo y luego en robot.
4. **Estimación de llegada:** integrar avance estimado hasta `s_hat≈p_local` (distancia entre centros, medida/trackeada por zona). El fin no es un contador de aristas: confirmar con bordes/centro visual y/o transiciones de ToF, reducir velocidad en la última fracción y frenar en target. Si la incertidumbre `σθ,σs` excede umbral, re‑centrar con paredes antes de declarar llegada; si no es posible, detener y recuperar por giro/paso corto sensado. Un falso positivo de llegada corrompe mapa y agenda; preferible reintento medido.
5. **Frenado:** reducir PWM progresivamente/controlar para que `v_true→0` en centro. Tras comando cero, esperar que IMU/ToF confirmen quietud; la planta sigue inercia. La parada de emergencia puede usar brake activo según电路.
6. **Giro exacto:** giro en sitio `v_cmd=0`, `ω_cmd` limitada. Ideal wheels opposite. La planta skid real puede necesitar PWM mayor para vencer fricción lateral; `factor_giro` calibra relación ω_real vsωcmd. Confirmar con IMU ángulo final y corregir en bucle interior. La cámara de víctima no debe usarse para servo‑control de yaw reglamentario.
7. **Atasco / colisión:** si comando no nulo persistente y `ω`/avance estimados incompatibles, o ToF frontal se acerca por debajo de holgura mínima sin progreso, o IMU detecta impacto, detener, declarar `STUCK` interno; no insistir con corriente alta. La reserva de par y corriente reales se miden. El juez oficial puede declarar LoP si el equipo solicita rescate/está volcado; el firmware no simula internamente un LoP sin autoridad, sólo registra aborto seguro.

La salida del controlador es siempre una orden de motores con límites de seguridad. Las trayectorias curvas dentro de celda pueden corregirse suavemente; no se permite cortar pared esquina porque el punto central llegue al vecino. La huella circular/rectangular debe permanecer libre de colisión; el margen de holgura de referencia≥10 mm en maniobra normal, ampliado con incertidumbre.

## 4.5 Movimiento de inspección y entrega

**Identificación:** el FSM envía `STOP` y espera quietud real estimada. Debe estar en pose válida dentro del semicírculo, mirando aproximadamente hacia la pared/víctima para `CAM_V`. No girar durante patrón. Terminado patrón y clasificación, decidir víctimas y kits. Si varias víctimas comparten posición se puede ejecutar un solo patrón que las cubra; el firmware debe conocer la cobertura geométrica del área, no asumir que “hay una víctima por ficha”.

**Retirada para entrega:** tras identificar y antes de liberar (interpretación conservadora no accionar tolva durante parpadeo), el robot puede retroceder hacia atrás una distancia calibrada hasta que su huella completa quede fuera del semicírculo de esa víctima. Debe confirmar con modelo geométrico/pose y distancia al muro. El banco abstracto despliega automáticamente; la FSM real no. Si el espacio detrás no está libre, no hay entrega válida en esa pose: abortar liberación y registrar `NO_DELIVERY_ROOM`, sin soltar kit al azar.

**Liberación:** `DISPENSE(channel)` ordena al servo correspondiente el movimiento de expulsión. La mecánica física decide tiempo de viaje y asiento; la política no controla el servo directamente. La fase termina cuando sensores/visión confirman resultado, no por haber esperado un tiempo fijo a ciegas.

## 4.6 Corona LED reglamentaria: formas de onda exactas

`crown` es un actuador oficial, no decorativo. Color no prescrito [R]; usar blanco/neutro regulado y difusor360°. La modulación debe ser observada por el juez virtual como estado físico del LED, no como promesa de firmware.

**Identificación de víctima [R]** — cinco pulsos de 50 % duty, período1 s:

| Intervalo desde `t0` [ms] | Estado físico |
|---:|---|
| [0, 500) | ON |
| [500, 1000) | OFF |
| [1000, 1500) | ON |
| [1500, 2000) | OFF |
| [2000, 2500) | ON |
| [2500, 3000) | OFF |
| [3000, 3500) | ON |
| [3500, 4000) | OFF |
| [4000, 4500) | ON |
| [4500, 5000) | OFF |
| ≥5000 | patrón completo, volver a OFF/idle |

`t0` se registra cuando inicia el primer ON. `ON` es salida alta sostenida a brillo regulado, no PWM visible parpadeante. Implementación [I]: periférico RMT/timer por hardware, ISR breve o módulo temporizador independiente que no dependa de inferencia. Si se usa PWM para brillo, el dimming debe ser mucho mayor que kHz y no confundir al juez; para el patrón se prefiere GPIO/driver con corriente regulada. Si el firmware se reinicia o watchdog resetea, la salida debe volver a OFF de forma segura y patrón interrumpido no se contabiliza; no reanudar silenciosamente a mitad de pulso. La condición de robot quieto/dentro se monitorea; si se pierde durante el patrón, abortar, apagar y registrar `ID_ABORTED_MOTION`. No iniciar patrón como prueba/saludo; uso inválido puede ser misidentification.

**Salida [R]** — luz fija continua sin parpadeo durante **5000 ms** sobre ficha de inicio correcta y robot estacionario. Desde `t_exit0` a `t_exit0+5000` siempre ON; al vencer, el juez declara ronda terminada; firmware apaga/termina. Si no está en inicio, no iniciar salida. Si movimiento percibido, abortar y apagar. La orientación final libre.

**Interbloqueo:** sólo se habilita el driver de corona en estados `ID_PATTERN` o `EXIT_HOLD`; en todos los demás su salida física forzada OFF. Las luces locales de cámara no se enrutan por este canal. Si la luz de visión pudiera parecer patrón al juez por reflejo/vibración, apagarla durante el patrón oficial. En simulación, `CrownDriver` recibe marcas de tiempo del temporizador hardware; retrasos del bucle principal no alteran flancos. La exposición de cámara no determina on/off reglamentario.

## 4.7 Tolva y kits: canales independientes

El concepto aprobado [I] es tolva baja con canales servocontrolados, retención/compuerta o empujador corto, guías/rampa al piso y sensor de salida por canal. El número de canales a bordo **no está decidido**; dos servos es banco mínimo de validación y sólo cubre una víctima herida con dos kits. ARES v2 puede desear servir varias víctimas; el firmware debe rechazar `DISPENSE` cuando `inventario_disponible=0` aunque la agenda lo proponga. El perfil de simulación parametriza `C` canales/posiciones o magazine rotativo lógico `C=2..K`; no asumir que el banco de dos canales es inventario de misión completo.

**Modelo por canal/unidad desplegable**

```text
KitSlot {
  id, estado ∈ {STOWED, ARMED, RELEASING, EXITED, FLOOR_SETTLED, RECOVERED, FAILED},
  servo_cmd∈{HOLD, RELEASE, RETURN}, sensor_salida,
  ultimo_action_id, t_cmd, t_exit, t_settled,
  posicion_estimada_kit, kit_en_zona, kit_quieto
}
```

- Reposo `STOWED`: kit retenido; servo en `θ_hold` (referencia50–90°, según mecánica; calibración real). No debe caer con vibración de marcha.
- Orden `DISPENSE(channel, action_id)`: precondiciones inventario>0, víctima identificada en estado que puntúa kits, patrón terminado, robot completamente fuera, mecanismo armado y batería suficiente. Pasa a `RELEASING`, servo a `θ_release` con velocidad/limitación de corriente segura para evitar golpe. El rango PWM típico de hobby servo es periodo20 ms, pulso0.5–2.5 ms para0–180° [E]; usar constante de calibración, no asumir que todos los servos iguales.
- La planta modela puerta/empujador que libera un kit físico con masa/geometría configurable; recorrido por guía/rampa con fricción y posible atasco. Tras salida, servo retorna a `θ_hold`/posición de resguardo. La salida del apéndice debe retirarse completamente antes de contabilizar robot fuera; si mecanismo invade el semicírculo aunque chasis esté detrás, entrega inválida.
- Sensores de canal: microinterruptor/óptico de salida detecta que kit dejó el dispensador (`EXITED`). No distingue por sí solo si quedó dentro del área, si está quieto o si sigue cayendo. `CAM_F`/`CAM_A` confirman kit asentado en zona; IMU/tiempo de asentamiento complementan. Hasta evidencia suficiente el estado no es `FLOOR_SETTLED` y el FSM no pide segundo kit si pudiera alterar al primero. Un kit en `FAILED`/perdido consume inventario y exige registro/posible recuperación; no rearma mágicamente.
- Para víctima `harmed` se pueden necesitar dos kits; el primero puntúa10 base si válido, segundo completa30 total. Enviar dos simultáneamente puede hacer que colisionen o salgan del área: diseño base secuencial, confirmar asiento del primero, comprobar que segundo no lo desplaza y que ambos/el par cumple regla. `stable`: sólo primero puntúa; no malgastar segundo salvo decisión de inventario justificada. `unharmed`: ningún kit aporta puntos, no enviar. Si estado fue mal clasificado, juez no adjudica lo que corresponda; firmware registra creencia.
- Idempotencia: `action_id` monotónico por canal. Repetir la misma orden con mismo id devuelve estado actual y no mueve servo dos veces. Un timeout sin acuse deja `RELEASING/UNCERTAIN` y pasa a recuperación/fallo seguro; no vuelve a descargar otro kit como si nada. Tras LoP los kits desplegados permanecen en campo y el inventario no se reinicia; `FLOOR_SETTLED` pasados no vuelven a STOWED.

**Geometría de referencia para la planta [E]:** kit cúbico/prismático estable de arista `a=0.020 m` (volumen8 cm³, holgado sobre mínimos reglamentarios1.5 cm/3.375 cm³); masa configurable. No es forma obligatoria. El mundo representa cada kit liberado como cuerpo rígido con pose y velocidad; la auditoría de adjudicación comprueba dimensiones desplegadas, dentro del semicírculo, robot fuera y kit inmóvil. `kit_time` del banco1 s es sólo abstracción de tiempo de expulsión; la planta usa tiempo físico calibrado de apertura, caída, rebote y asentamiento; no debe forzarse a1 s si el mecanismo real tarda otro valor. Para ORACLE_BENCH `kit_time` permanece el del banco.

## 4.8 Energía, corriente y seguridad física

La alimentación probable es LiPo3S11.1V2100mAh o Li-ion equivalente, regulador Pololu5V previsto, fusible, interruptor accesible, riel de potencia motores separado [I, modelos abiertos]. En simulación de planta:

- `v_pack(t)` depende de SoC, corriente motores+servos+LEDs+electrónica, resistencia interna; caída de riel lógico puede resetear ESP32-CAM/principal. Un brownout no se oculta: firmware se reinicia, sensores pueden volver con latencia, patrón se aborta; mundo sigue. La capacidad nominal23.31Wh no es autonomía garantizada; presupuesto de misión≥480s con margen debe medirse.
- El driver L298P pierde tensión y tiene límite de corriente/disipación; dos motores por canal en arranque/atasco pueden excederlo. La planta debe poder inyectar `driver_overcurrent`, `brownout`, `motor_stall`. Firmware reduce PWM/detiene, no “ignora” la protección.
- Watchdog de ESP32 monitoriza bucles de control/seguridad. Si visión se bloquea, tarea de tracción debe seguir pudiendo frenar o el hardware debe cortar enable. Fallo de cámara ⇒ no avanzar a ciegas a identificar; detener de forma segura y conservar mapa/libro en RAM/persistente según diseño.
- Parada de emergencia corta enable/potencia de motores, no la alimentación de lógica; ante pérdida de enlace, sobrecorriente, batería baja o atasco, `SafetySupervisor` fuerza `u_L=u_R=0/coast`, apaga corona (patrón inválido), deshabilita nuevos `DISPENSE`; servo mantiene retención segura sin descargar kits. La planta puede simular botón de parada del operador; el firmware no puede reanudar ronda automáticamente; requiere decisión/juez.

## 4.9 Valores de referencia y qué medir antes de confiar

| Magnitud | Valor inicial [E] | Comprobación/medición que lo sustituye |
|---|---:|---|
| Radio huella | 0.110 m | CAD/masa/antenas; calibre y galga25 cm |
| Track b / wheelbase a | 0.200 /0.150 m | Medir ejes reales |
| Rueda r_w | 0.035 m | Diámetro efectivo cargado |
| PWM motor | 20 kHz, 8 bit | Timer/driver; audible/térmico |
| Velocidad crucero hipótesis | 0.25–0.35 m/s | Curva real por duty/batería/carga |
| τ motor / deadzone | 0.10 s / 8–12 % | Escalón PWM con IMU/cámara/banco |
| Ganancia giro skid | 0.6–0.9 | Giro ±90/180 medido, fricción de piso |
| Servo periodo/pulsos | 50 Hz,500–2500 µs | Hoja del servo real y medición de ángulo |
| Kit de prueba | cubo2.0 cm ≈8 cm³ | Masa/volumen desplegado real; margen |
| Tiempo asiento kit | desconocido | 100 expulsiones por canal, medir t_settle |

**Pruebas de aceptación de actuadores:** (1) banco de motores sin ruedas verifica dirección/frenado; (2) robot colocado sobre galga pasa de avance a giro en sitio positivos y negativos, IMU registra signo; (3) avance recto 10 celdas sin pared a distintas cargas y batería, error lateral/longitudinal; (4) lazo centrado con paredes en laberinto recto y esquinas, sin contacto; (5) reloj lógico osciloscopio/lámpara: patrón5 pulsos500/500 exactos, salida5 s fijos, OFF en reposo, no se afecta por tareas de visión; (6) tolva: 100 expulsiones/canal, kit dentro, robot fuera, segundo kit no desplaza al primero, tasa de atascos y consumo; (7) fallos inyectados: watchdog, pérdida de cámara, atasco de rueda, brownout, servo atascado. Hasta ejecutarlas, todos los valores [E] son parámetros de simulación, no afirmaciones sobre el robot real.
