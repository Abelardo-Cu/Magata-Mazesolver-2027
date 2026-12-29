---
titulo: "ARES-P2-SIM 02 — Sensores, acomodo físico, cobertura y datos de entrada"
version: "1.0"
fecha: "2026-12-29"
---

# 2. Sensores, dónde van y qué información producen

Los componentes y cantidad son la arquitectura del equipo [I]; las coordenadas, campos de visión, tasas y umbrales son **referencia de simulación** [E], no medidas del prototipo. La regla práctica es: si el firmware puede obtener un dato en la placa real con el driver previsto, la HAL virtual debe producirlo de forma equivalente; si no existe el sensor, la funcionalidad que dependa de él queda deshabilitada.

## 2.1 Sistema de coordenadas del robot

Origen en la proyección al piso del centro geométrico de la huella circular de referencia. `+X_r` delante, `+Y_r` a la izquierda, `+Z_r` arriba. `θ=0` cuando `+X_r=+X_mundo`. Una posición local `(lx,ly,lz)` se transforma al mundo: `(x,y) + R(θ)·(lx,ly)`; una dirección boresight local `(dx,dy,dz)` rota igual. Ros=izquierda, Starboard=derecha. Las cámaras y ToF usan transformación rígida; no hay que asumir que el centro óptico coincide con el punto de referencia reglamentario.

**Huella/chasis de referencia [E]:** radio máximo `R_robot=0.110 m` incluyendo ruedas, protectores, antenas laterales y cables; altura total máxima de trabajo `0.240 m` con margen <25 cm; distancia entre centros de ruedas izquierda-derecha `b=0.200 m`; distancia entre ejes delantero-trasero `a=0.150 m`; rueda goma `r_w=0.035 m`, ancho `0.020 m`. Centro de masas bajo, batería centrada. Todas estas cifras son geometría de partida: si el CAD real cambia la huella, actualizar el perfil y repetir validación.

## 2.2 Mapa de montaje de referencia

Coordenadas `(x,y,z)` en metros, marco robot, con robot plano en suelo `z=0`. La orientación se da por boresight local; ángulos de inclinación son respecto al plano horizontal, cámara mirando hacia abajo si se indica.

| Dispositivo | Cantidad | Posición local (m) | Boresight / orientación | Rol primario | Datos al firmware |
|---|---:|---|---|---|---|
| ToF frontal `F` | 1 | `(0.095, 0, 0.090)` | +X_r horizontal | Distancia a muro/obstáculo delante y paredes del corredor | `range_m`, estado, calidad, timestamp |
| ToF izquierdo `L` | 1 | `(0, +0.095, 0.090)` | +Y_r horizontal | Distancia a muro izquierdo; centrado lateral | ídem |
| ToF derecho `R` | 1 | `(0, −0.095, 0.090)` | −Y_r horizontal | Distancia a muro derecho; centrado lateral | ídem |
| ToF trasero `B` | 1 | `(−0.095, 0, 0.090)` | −X_r horizontal | Distancia trasera; apoyo a reversa/entrega; cobertura posterior | ídem |
| IMU 6 ejes | 1 | `(0, 0, 0.060)` cerca CDM | Ejes robot; giroscopio Z para yaw | Rumbo relativo, velocidad angular, estado quieto; acelerómetro para vibración/inclinación | `ω_x,ω_y,ω_z [rad/s]`, `a_x,a_y,a_z [m/s²]`, temperatura, timestamp |
| Cámara víctima `CAM_V` | 1 | `(0.025, 0, 0.205)` | +X_r inclinada ~30° abajo; FOV horizontal ~65°, vertical ~55–60°, enfoque cercano | Rostros sonrientes, anillos cognitivos, señuelos; cobertura de paredes de víctimas | Frame/imagen + metadatos exposición; opcional detecciones |
| Cámara piso `CAM_F` | 1 | `(0.080, 0, 0.075)` | +X_r inclinada ~55° abajo; gran angular, FOV horiz. ~100°, vert. ~80°, enfoque cercano | Tipo/color de ficha, borde, centrado sobre inicio/azul/plateada/negra, bordes y línea de avance | Frame/imagen; opcional segmentación |
| Cámara apoyo `CAM_A` (opcional, no base) | 0 o 1 | `(0.085, 0, 0.165)` | +X_r horizontal o leve inclinación abajo; FOV ~75°x60° | Horizonte/approach/pasillo, segunda opinión visual si dos cámaras no bastan | Frame/imagen |
| Luz local `LED_V/S` | 1 por cámara | junto a lente de cada cámara | Ilumina campo visual de esa cámara, difusa | Exposición de visión; **no** es corona reglamentaria | control PWM/duty solicitado y encendido real |
| LED corona | arreglo 360° | nivel superior, difusor visible al juez | 360° horizontal | Identificación víctima / salida | `crown_duty`/estado; el juez mira luz física |

**Justificación del acomodo**

- Los cuatro ToF forman una cruz cardinal a `z=0.090 m`. El muro mínimo mide12.5 cm: el haz queda por debajo del borde superior y por encima de la mayoría de irregularidades del piso; no sirve para medir relieve. Los sensores están dentro del radio de11 cm y separados de ruedas para no interrumpir el haz al girar. El frontal es el que detecta paredes al avanzar; los laterales son la referencia de centrado; el trasero da simetría y permite retrocesos controlados después de entregar kits.
- `CAM_V` se coloca alta y cerca del eje longitudinal, no en la punta del parachoques: cuando el centro entra al semicírculo de identificación el frente puede estar a pocos centímetros del muro. Un lente demasiado adelantado puede acercarse tanto que no enfoque ni abarque la cara de4 cm o los anillos de5 cm. La altura ~20.5 cm y inclinación cercana a30° abajo buscan cubrir desde caras bajas a ≥7 cm hasta la región superior del muro. El campo útil a distancia de muro ~0.10–0.15 m debe verificar el frustum con CAD y banco de imágenes; inclinación final, óptica y enfoque se cierran experimentalmente.
- `CAM_F` se coloca baja y orientada al piso delante para ver la ficha que pisa el robot y las próximas marcas/colores. Debe incluir en su campo una banda de suelo bajo el chasis y hasta ~0.20 m al frente; el borde de la ficha de inicio/objetivos se usa para centrado fino. No se supone que un OV2640 de foco fijo sea óptimo: la simulación declara FOV, distancia de enfoque, viñeta y latencia; la validación física decide módulo/óptica.
- `CAM_A` es la tercera misión candidata (horizonte/navegación o segundo ángulo) y permanece apagada por defecto. En el gemelo digital puede activarse por bandera `num_camaras=2|3`; no se añade automáticamente para maquillar un fallo de las dos primeras. Si se enciende, consume tiempo, energía y ancho de banda.
- Las luces locales se controlan por cámara y sólo durante captura; apagadas fuera. Nunca comparten pin lógico con `crown`, ni parpadean con patrón de identificación. El firmware puede fotografía con corona encendida pero no usarla como flash de visión.

## 2.3 ToF: qué mide exactamente el modelo virtual

Cada ToF es un telémetro de tiempo de vuelo de propósito general de la familia modelada, con alcance útil de referencia [E] `0.040–1.200 m`, resolución `0.001 m`, tasa por sensor `20 Hz` (puede bajarse por multiplexado), latencia de conversión `20–35 ms`. La planta ejecuta un raycast 3D desde el origen óptico virtual; con cono de semiángulo `~12°` devuelve una lectura robusta al blanco dominante (mediana o mínimo según superficie), no una distancia abstracta a la celda.

```text
d_raw_dir = DIST(optical_origin_dir → primera superficie reflectante dentro del cono/boresight)
          + error_de_blanco(θ_incidencia, color, luz)
          + sesgo_térmico + ruido_gaussiano + cuantización
d_eje_dir = d_raw_dir + offset_dir        // offset F/B=0.095; L/R=0.095
```

`d_eje` es la distancia estimada del **origen del robot** al plano de pared proyectado sobre el boresight. Para robot centrado en ficha uniforme de paso `p`, orientación alineada: si hay muro en la frontera delantera, `d_eje≈p/2`; si la celda vecina está abierta y el siguiente muro está a una celda de distancia, `d_eje≈3p/2`. Por tanto `d_eje` pequeño ≈pared adyacente, grande ≈abertura. Un umbral inicial [E] para `p=0.30 m` es `d_wall = 0.225 m = 0.75·p`: `d_eje<d_wall`⇒pared presente alrededor de `p/2`; `d_eje>d_wall`⇒sin muro en la frontera. Con `p=0.26` usar `0.75·p=0.195`; el firmware debe conocer/trackear el tamaño local por zona o usar modelo probabilístico de rango esperado; no un umbral fijo de centímetros si cambia la ficha. La incertidumbre real de haz/sesgo se mide y ensancha la banda.

La planta devuelve además `status∈{OK, NO_RETURN, OUT_OF_RANGE, TIMEOUT, INVALID}`. Los sensores reales pueden tardar más de una trama y compartir bus; la HAL virtual debe emitir una muestra sólo cuando la conversión termina y asociarla a su timestamp, no inventar actualización instantánea. El firmware lee round-robin o por interrupción de datos listos, con timeout y watchdog del bus; una lectura `NO_RETURN` no es “muro lejano” automáticamente.

**Uso algorítmico**

1. Actualizar modelo de paredes de la celda actual: `observed_walls[dir]` con evidencia. Una sola lectura dudosa no declara mundo; exiger al menos dos muestras coherentes en robot quieto/centrado o filtro de consistencia.
2. Estimación de centrado lateral: cuando hay ambas paredes laterales, `e_lat=(d_raw_L−d_raw_R)/2` [m]. Si robot se desplazó a la izquierda, `d_L` baja, `e_lat<0`; corregir rumbo horario. Con una pared, usar error respecto a holgura nominal `p/2−offset`; si no hay paredes, confiar en IMU y estimación de avance, con banda de incertidumbre creciente.
3. Detección de atasco: comando aplicado con PWM significativo durante ventana pero velocidad/avance estimado nulo, IMU sin avance, lectura de pared sin cambio; confirmar dos ventanas. Sin encoders es una inferencia, no una medida directa de rueda.
4. Confirmación de giro: integrar `ω_z` del giroscopio y comparar con yaw objetivo. Un giro de90° =π/2 rad; no asumir que tiempo×PWM fijo da ángulo exacto bajo cualquier batería.

No hay ToF de terreno en línea base. El relieve no se detecta de forma fiable con haces horizontales a9 cm: la cámara de piso ve color/manchas, no altura. Sólo el perfil opt-in `terrain_capable` puede añadir `tof_ground` o sensores equivalentes; sin ellos, el firmware base excluye `RAMP/STAIRS/HAZARD_ZONE` y no promete cobrar `BUMP`.

## 2.4 IMU/giroscopio: datos y procesamiento

La IMU de referencia es genérica de 6 ejes con giroscopio Z y acelerómetro3D, a `200 Hz` de lectura [E]. El modelo de planta produce, en ejes robot:

```text
ω_meas = ω_true + b_g(t) + n_g + escala·ω_true + vibración_motores
b_g(t+dt) = b_g(t) + w_b·sqrt(dt)        (paseo aleatorio de sesgo)
```

`n_g` ruido blanco con densidad configurable; vibración proporcional a PWM/red de ruedas; saturación del sensor; temperatura informativa. Acelerómetro devuelve gravedad rotada más aceleración lineal y vibración; en giro plano `a_z≈+g` con signo convencional configurado. Los sesgos numéricos iniciales son parámetros de fixture, no propiedades universales del MPU/BNO/ICM concreto.

**Calibración dentro de ronda:** con robot realmente inmóvil al inicio, promediar N muestras del giroscopio para estimar `b_g`; registrar tiempo usado dentro de480 s. El acelerómetro puede comprobar nivel/inclinación, no sustituir yaw. Calibrar deriva con ensayos de giro ±90°/180° a distintas baterías; sin magnetómetro como referencia principal por perturbación de motores. El ángulo estimado `θ_hat` se obtiene integrando `ω_z−b_g_hat` por dt real de lectura; el error se trata como incertidumbre, no se resetea silenciosamente con una verdad de simulador.

**Quietud:** el firmware usa comandos de motor cero y ventana de estabilidad `|ω_hat|<0.02 rad/s`, aceleración lineal filtrada sin excitación y lecturas ToF estables durante al menos100 ms [E] para declarar `robot_quieto_estimado`. La regla exige quietud real; el juez virtual mide velocidad de planta `|v|<0.005 m/s`, `|ω_true|<0.01 rad/s` y sin desplazamiento durante la ventana. Para no ser optimista, una ventana sólo cuenta si ambas condiciones se cumplen; la planta no tiene que regalar la estimación de quietud al firmware. Márgenes iniciales ajustables con caracterización.

## 2.5 Cámaras: entradas, campos y roles

Cada cámara es un módulo programable ESP32-CAM independiente o emulado; **mínimo dos con misiones separadas**, hasta tres si la justificación experimental lo exige [I]. La asignación de inferencia es abierta: puede correr en la cámara, en el ESP32 principal o dividida. Lo que se especifica aquí es el dato que debe llegar al consumidor y su significado, no una red neuronal concreta.

### `CAM_V` — cámara de víctima y señalética de pared

- **Apunta a paredes/pared altas delante**, principalmente la ficha actual cuando el robot se aproxima/está en el semicírculo. Debe distinguir una cara sonriente de4 cm de dibujos falsos y rotaciones; tres emoticonos: triste→harmed, neutra→stable, feliz→unharmed. Color/multicolor permitido con contraste; orientación no es etiqueta.
- Debe detectar cinco círculos/ananillos concéntricos de diámetros crecientes1–5 cm, segmentar su color y asignar valor; orden espacial interior→exterior no se fija a una secuencia de color. El firmware suma exactamente cinco valores; resultado2,1,0 mapea harmed/stable/unharmed, cualquier otro −4…4 fuera de esos es señuelo. Debe poder abstenerse ante oclusión, rotación, borrosidad, patrón incompleto.
- Puede haber **varias víctimas en la misma ficha**, en muros distintos (p. ej. frente y lateral); la cámara de víctima y la pose del robot deben cubrir todas las áreas que se pretendan identificar. Una sola foto frontal no detecta automáticamente una víctima en pared lateral. El firmware debe decidir si una pose cubre una o varias áreas; si no, rotar/alinearse de forma reglamentaria antes del patrón. No girar durante el patrón.
- Salida por detección [E]: `camera_id`, `frame_id`, `t_capture`, `t_ready`, `geometry{bbox/centro,diámetro_px,pose_relativa o null}`, `kind∈{SONRIENTE,COGNITIVA,NO_VICTIMA,ILEGIBLE}`, `smile_class`, `ring_values[5]`, `class_scores/confianza`, `quality`. El firmware decide umbral/abstención y asociación a un `victim_track_id`; no se guarda en el planificador una etiqueta oficial `valor_maximo`.
- Iluminación: LED local regulado/filtrado, pulso sólo durante captura, evitar deslumbramiento/reflejos; medir exposición con luz ambiente. No usar corona como flash de visión. La salida de identificación oficial no codifica el estado de víctima; no confundir LED de estado histórico de Entry.

### `CAM_F` — cámara de piso y centrado

- Mira suelo inmediatamente delante/ bajo el chasis con gran angular. Sus funciones: (1) clasificar color/patrón de ficha: normal, inicio, azul, plateada, negra, roja/HZ; (2) detectar borde de la ficha para centrar y comprobar llegada; (3) distinguir áreas de resalto/rampa sólo como pista visual, no certificar transitabilidad; (4) confirmar que un kit desplegado está visible, dentro del semicírculo y quieto cuando corresponda; (5) opcionalmente leer marcas de calibración, nunca un mapa pregrabado.
- El color gris/plateado, azul, negro, rojo puede confundirse por exposición/blanco; la segmentación debe trabajar en espacio calibrado y devolver confianza. El firmware no puede convertir `confianza<umbral` en una ficha premio. En `DIGITAL_TWIN`, una superficie no reconocida se trata como `UNKNOWN`, se reduce velocidad/para si es insegura y se recaptura; no se consulta el suelo real.
- Salida: frame y opcional `FloorObservation{tile_class,color_conf,bbox_borde,centro_px,offset_centro_m,confianza,velocidad_estimada?}`. La cámara no mide directamente el ángulo ni la distancia odométrica; el fusionador calibra homografía píxel↔metros con altura/inclinación. Una imagen de una ficha vecina no es prueba de llegada: se requiere pose/centro soportado y confirmación temporal.

### `CAM_A` — apoyo opcional

Tercer módulo programable, no comprado por defecto. Rol candidato: imagen frontal de pasillo/horizonte que asista navegación, muro no detectado por ToF, señales de esquina o segundo ángulo de detalle para víctima. Debe justificar su consumo con un hueco medido (cobertura, precisión o latencia). En simulación puede habilitarse como `camera_support=true`; si está deshabilitada no existe como entrada. Prohibido que sea un módulo cerrado de visión que resuelva la tarea.

### Lecturas crudas, inferencia y confianza

El gemelo serio entrega a los nodos de visión **imágenes renderizadas** (o features definidas) y mide tiempo de inferencia; no etiquetas perfectas. Para un primer hito puede usarse un banco virtual de clasificadores que añada ruido/confusión a la verdad, pero debe ser un componente explícito con matriz de confusión medida en imágenes reales antes de conclusiones de competición. La salida del clasificador es una probabilidad/confianza, no una garantía. Si la confianza es insuficiente: más capturas/iluminación/pose, abstención; nunca identificar a ciegas ni contar kit.

## 2.6 Fusión: de lecturas a las entradas del algoritmo

| Entrada que necesita ARES/FSM | Fuente primaria | Fusión/condición de aceptación |
|---|---|---|
| `pose_est(x,y,θ)` y covarianza | IMU yaw + modelo de movimiento/rueda; bordes y centrado ToF/cámara | Filtro complementario/EKF ligero o integración con varianza; nunca leer pose real. Tamaño local y deriva calibrados. |
| Pose relativa a pared para identificación/entrega | ToF + distancia al muro/óptica | Calcular desde pose estimada y muro percibido; reconocer cara confirma víctima, no da coordenadas oficiales. Incertidumbre impulsa margen. |
| Mapa topológico observado | ToF cuatro direcciones en cada celda visitada | Bits de muro/aberturas confirmados; nodos visitados; el resto desconocido. Guardar evidencia por dirección y revisión. |
| Tipo de ficha actual | `CAM_F` + llegada confirmada | Clase con confianza; `UNKNOWN` no es ninguna recompensa. Para azul/negra no salir hasta resolver. |
| Víctima(s) confirmada(s) | `CAM_V`, posible `CAM_A` | Tipo, estado, confianza, track asociado a ficha/muro; identificación oficial aún requiere patrón completo y cobertura. |
| `valor_estimado` de víctima para ARES | Detecciones confirmadas + modelo de creencia | Fórmula de §3.10; no `victim.valor_maximo` oculto en G. |
| Quietud y azul cumplida | IMU, PWM cero, ToF estable; cronómetro | Ventana5.000 s reales; cualquier movimiento percibido la invalida. Juez confirma avec pose real. |
| Kit desplegado/zona | Sensores de canal, visión de piso/apoyo, IMU | `presente`, `liberado`, `fuera`, `en_zona`, `quieto`; el servo no basta. |
| Batería/rieles/temperatura | Monitor ADC/divisor, térmico si disponible | [I] seguridad; si no hay lectura calibrada, flags `UNKNOWN`, no inventar porcentaje. |

**Estado de percepción que sale hacia el planificador**

```cpp
struct ObservedCell {
  int id; bool visited, accepted;
  uint8_t wall_bits;            // sólo bits confirmados; unknown no es abierto por defecto
  uint8_t tile_mask;            // evidencia; resuelto cuando una clase domina
  TileClass tile; Uncertainty u_tile;
  uint32_t visits;              // visitas propias confirmadas
  uint32_t revision;
  std::vector<ConfirmedVictim> victims; // observaciones propias con confianza
};
```

Los muros desconocidos nunca se usan como aristas transitables. Los bits pueden refinarse cuando una nueva observación contradice el mapa (siempre conservando log), pero no se reescribe la historia de visitas para beneficio del planificador.

## 2.7 Límites de datos y qué no se debe añadir silenciosamente

- No hay GPS, altar de verdad, LiDAR360°, mapa almacenado, magnetómetro maestro, sensor de color dedicado ni sensor de terreno en la línea base.
- Encoders ausentes: el firmware no puede leer `v_rueda`; la planta sí conoce la verdad para medir error. Podrá añadirse encoder virtual sólo si se cambia la arquitectura y se mide su beneficio.
- No se lee la puntuación oficial, el resultado del juez ni el número de kits acreditados. `score_estimate` es interno y falible.
- No se obtiene información a través de muros ni por encima de ellos. El render de `CAM_V` es una imagen del lado del robot; el motor físico no atraviesa por teledetección.
- Los tiempos de captura/inferencia son parte del rendimiento; una visión perfecta instantánea es una idealización de depuración, no el modo gemelo.
- Calibración de luz y color ocurre en la ronda, cuenta en480 s; los modelos pueden entrenarse fuera con imágenes reales propias, pero no incorporar el mapa concreto.

## 2.8 Pruebas mínimas de sensores

1. **ToF sintético:** robot centrado frente a muro a distancias conocidas 0.055/0.205/0.355 m brutas; verificar `d_raw+offset` y umbral `0.75p`; repetir `p=0.26,0.28,0.30,0.32`, yaw±2°, desplazamiento lateral≤0.04 m, colores oscuros/brillantes, oblicuidad y luz ambiente. Medir falsos positivo/negativo de muro.
2. **IMU:** reposo con sesgo encendido; giros reales controlados ±30/90/180°, pausa, vibración de motores; reportar deriva angular por minuto y error de retorno. La integración no puede usar truth.
3. **Cámaras:** renderizar caras rotadas0–360°, multicolor con contraste, anillos de1–5 cm, ejemplos oficiales suma2/1/0 y señuelo−4; iluminación alta/baja, sombras, movimiento, oclusión. Matriz de confusión ± abstención y latencia; falsos positivos de señuelos. Pruebas negativas con letras/LED rojo‑verde/patrones decorativos.
4. **Cobertura multi‑víctima:** dos paredes con víctimas simultáneas dentro del semicírculo; comprobar que la detección no se limita a la pared frontal. Si el ángulo no cubre, el comportamiento correcto es abstenerse/reposicionar, no inventar una segunda identificación.
5. **Inyección de fallos:** `NO_RETURN`, frame viejo, cámara desconectada, confianza baja, bus mux saturado. La salida debe ser degradación segura y registro, sin avanzar a ciegas ni usar dato oculto.
