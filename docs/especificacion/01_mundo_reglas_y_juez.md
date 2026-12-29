---
titulo: "ARES-P2-SIM 01 — Mundo virtual, restricciones del reglamento y juez"
version: "1.0"
fecha: "2026-12-29"
---

# 1. Mundo virtual, reglas y juez

Este documento define **qué sabe el simulador** y qué se considera una misión válida. Las etiquetas [R], [B], [E] son las del README. El objetivo no es copiar un laberinto de competición: es generar mundos diversos que respeten cotas oficiales y medir el firmware sin filtraciones.

## 1.1 Convenciones espaciales y temporales

- Mundo 3D de ingeniería: `X` hacia el este de la cuadrícula, `Y` hacia el norte, `Z` arriba. Gravedad `g=9.80665 m/s²` hacia −Z.
- Una celda `i = j·W + k` (o `(k,j)`) es un cuadrado rectangular en el suelo; su centro está en `( (k+0.5)·p_x, (j+0.5)·p_y )`. En primera instancia `p_x=p_y=p`, pero el contrato admite `p_x[k,j]`, `p_y[k,j]` por zona.
- Un robot tiene pose de planta `q=(x,y,θ)`; `θ=0` mira hacia +X, positivo antihorario. Vector avance local `[cosθ,sinθ]`; izquierda local `[−sinθ,cosθ]`. Altura `z` y cabeceo/balanceo pertenecen a la dinámica 3D sólo si se activa terreno; el estimador base los ignora.
- Reloj de misión `t_round` [s] comienza cuando el miembro del equipo arranca con el robot colocado. **Incluye calibración y ronda; presupuesto 480 s** [R]. Un cronómetro de pared distinto del tiempo simulado se registra para medir factor de tiempo real. `t_world` monótono no retrocede; los `float` de tiempo del firmware usan `uint32_t millis()` y comparación modular, o `uint64_t` en el host.

## 1.2 Qué es una ficha y qué es un muro

Cada celda tiene como mínimo: tipo de superficie, cuatro lados `N,E,S,W` (`bit mask` 0x1/0x2/0x4/0x8) que indican si el lado tiene muro o abertura, y zona. El grafo de tránsito declarado por el mundo tiene aristas bidireccionales por cada abertura entre dos celdas transitables.

| Cota | Regla 2027 [R] | Uso en simulación |
|---|---|---|
| Lados de ficha | Rectangulares, **26–32 cm inclusive**, tolerancia 0 % para esos lados; pueden variar entre zonas. | `p ∈ [0.260,0.320] m`; primer fixture `0.300 m`. No añadir ±10 % al mínimo/máximo. Un laberinto multizona requiere `p_cell` y modelo de transición. |
| Muro | Altura mínima **12.5 cm** desde el piso del campo; longitud correspondiente a la ficha; incluye soportes/pilares/perfiles. | Plano/bloque virtual con `h_wall ≥ 0.125 m`; fixture `h=0.150 m`, grosor configurable. El render y ToF usan la geometría real, no sólo bits. |
| Techo/overpass | Altura libre mínima **25 cm**. | Robot de referencia completo `<0.250 m`; el perfil de colisión lo comprueba. Overpass opcional no planificado por ARES v2. |
| Huecos/juntas | Desniveles ≤ **3 mm**. | Ruido de rueda/ToF; no convertirlos en rampa. |
| Obstáculo | Altura mínima **15 cm**, forma/material libres; a ≥20 cm de todo muro o tocándolo y a ≥20 cm del borde opuesto y de otro obstáculo; esquinable. | El plantador puede incluirlos como obstáculos 3D; no son fichas de puntuación. El firmware base no tiene un planificador de rodeo validado: en G se marcan peligro y se excluyen del tránsito si la percepción los detecta. No inventar cuota. |
| Resalto | Normal ≤ **1 cm**, fijo, no sobre rampa/escalera; en HZ ≤ **2 cm**, permitido sobre rampa. | Tipo `BUMP`; sólo con modelo de terreno. El banco ARES lo usa como ficha plana de recompensa 5; eso es abstracción [B], no física. |
| Rampa | Ancho de ficha; normal ≤25°, HZ ≤30°; termina en horizontal, sin dos adyacentes en pico. | Tipo `RAMP_NORMAL`/`RAMP_HZ`, pendiente y dirección; no transitable por perfil base sin controlador validado. |
| Escalera | Escalón ≤2 cm, pendiente normal ≤25°/HZ ≤30°, ancho de ficha, termina horizontal; pico sólo con meseta ≥15 cm y menor que ficha. | Tipo `STAIRS`; modelo de contacto discretizado; fuera del perfil base. |
| Escombros | Sólo HZ; cada pieza ≤1 cm, libres, apilables, altura de pila sin cota publicada. | Opcional en perfil HZ; una pila puede superar 1 cm. No reducir a una cota de altura. |

No hay número máximo publicado de fichas, ni cuadrícula oficial de 15×15, ni cantidad fija de obstáculos, colores, víctimas o HZ. **15×15 es únicamente el banco histórico** [B] y no debe usarse como afirmación normativa. Un generador puede limitar por presupuesto de cómputo, pero esos límites se reportan como del experimento.

## 1.3 Tipos de superficie

| `tipo` interno | Percepción esperada | Conducta permitida | Efecto de puntuación resumido |
|---|---|---|---|
| `FLOOR` / liso | Suelo normal, a veces con víctima(s) en pared. | Entrar y servir víctimas si se confirma. | 0 por la celda; víctimas según tabla. |
| `START` | Ficha designada de inicio; fuera de HZ; orientación inicial libre. | Salida sólo aquí, estacionario y luz fija 5 s. | Habilita Exit al completar; no es generally un premio por entrar. |
| `SILVER` | Plateada. | Visitar; guarda checkpoint de reinicio. | 10 base una vez + reliability/exit computados por juez. |
| `BLUE` | Azul. | Entrar, quedar completamente quieto 5 s consecutivos, salir después a otra ficha y lograr visita posterior exitosa. | Valor final 30→20→10→0 según visitas; conducta especial detallada abajo. |
| `BLACK` | Negra. | No es piso transitable; entrar produce LoP. | Reinicia al último checkpoint plateado exitoso o inicio; reloj sigue; kits desplegados no se reponen. |
| `RED` | Roja. | Marca entrada a Hazard Zone. | 0 por sí sola; requiere Controlador HZ si se atraviesa. |
| `BUMP` | Resalto. | Sólo HZ/terreno validado. | 5 si siguiente visita exitosa es ficha sin resalto; no multiplica Exit ni Reliability. |
| `RAMP`/`STAIRS` | Relieve. | Sólo controlador de terreno validado. | 10 cada uno si siguiente visita exitosa a ficha horizontal distinta. |
| `HAZARD_ZONE` | Región encerrada por muros/barreras, puede haber varias, no contiene inicio. | Opt-in; no impide explorar el resto. | Habilita variantes HZ; Obstáculos no puntúan. |

Los colores rojo/negro/azul/plateado se usan para que una cámara de piso calibrada los distinga bajo iluminación variable. El mundo define también color/reflectancia/material para render; que el firmware los lea correctamente es tarea de percepción. La ficha negra no es atravesable por ARES: `candidatos()` la excluye y Dijkstra la trata como muro.

## 1.4 Víctimas: verdad del mundo y clasificación

Una víctima pertenece a una celda y a una cara de muro admisible. Puede haber varias por celda en muros distintos; una misma posición fija del robot puede cubrir varias áreas de identificación [R]. El muro que contiene víctima no debe estar de cara a ficha de color, obstáculo, resalto, escalera o rampa; todas las partes de la víctima quedan a **≥7 cm** del piso; rostro/anillos sobresalen ≤3 mm y pueden rotarse; diámetro sonriente 4 cm; anillos cognitivos diámetros 1,2,3,4,5 cm [R].

| Tipo | Observación visual | Clase | Estado oficial |
|---|---|---|---|
| Sonriente | Cara tipo emoji triste/neutra/feliz; color contrastante, multicolor admitido; rotación no indica estado. | triste | `harmed` |
| Sonriente | 〃 | neutra | `stable` |
| Sonriente | 〃 | feliz | `unharmed` |
| Cognitiva | Cinco anillos concéntricos; valores de color: negro −2, rojo −1, amarillo 0, verde +1, azul +2. | suma 2 | `harmed` |
| Cognitiva | 〃 | suma 1 | `stable` |
| Cognitiva | 〃 | suma 0 | `unharmed` |
| Cognitiva | 〃 | cualquier otra suma, p. ej. −4 | **señuelo**, no víctima |
| Cualquiera | Cara falsa, dibujo decorativo, patrón incompleto. | no víctima | no identificable |

El robot no puede asumir que todo patrón parecido es víctima ni que todas las caras son válidas. La geometría **lineal/flotante no es una propiedad visual**: es topológica. Lineal es una ficha asociada al recorrido que, siguiendo sólo pared izquierda o sólo pared derecha desde inicio, permite llegar a ella y volver al inicio; flotante no cumple eso; las negras cuentan como muro [R]. La determinación oficial compete al juez. El mundo puede guardar `geometry_label`, pero **el firmware G no la recibe**.

Valor de identificación oficial por tipo y geometría [R]:

| Víctima | Ficha lineal | Ficha flotante |
|---|---:|---:|
| Sonriente | 5 | 15 |
| Cognitiva | 10 | 30 |

Kits: el equipo los aporta y viaja con el robot; no hay máximo de unidades a bordo publicado; cada kit individual puntúa una sola vez; desplegado debe medir ≥1.5 cm en cada dimensión y ≥3.375 cm³; preferible margen físico 1.8 cm. Kits desplegados no se reponen tras LoP; recuperarlos físicamente sería posible, pero el diseño base no lo supone. La entrega válida exige víctima identificada correctamente, kit completamente dentro del semicírculo de radio15 cm y completamente desplegado/detenido, robot completamente fuera de esa área [R]. Véase §1.7 para el modelo geométrico.

## 1.5 Juez y contabilidad oficial

El mundo o juez mantiene el libro de eventos; el firmware mantiene un espejo para decidir, que puede equivocarse. Las constantes y fórmulas siguientes se toman de [`modelo_puntuacion.py`](../puntuacion_maxima/modelo_puntuacion.py), revisión v2; los casos de prueba del repo son su oráculo de contabilidad, no el firmware.

**Componentes**

- Identificación: `B_id = Σ base_id(v)` sobre víctimas correctamente identificadas por primera vez.
- Kits: por víctima identificada con `n` kits válidos, `B_kit = Σ puntuacion_kits(v,n)`. `harmed`: n=0→(0,0), n=1→(10 base,10 rel), n≥2→(30 base,20 rel) — el par vale 30, no 40; `stable`: n≥1→(10,10); `unharmed`: 0. Sólo cuentan kits que cumplen geometría y estado; terceros no publican premio.
- Azul: primera visita válida puede pagar base30; cada reincidencia baja valor en10 hasta0: `B_azul = Σ max(0,30−10·max(0,N_v−1))` sobre azules servidas, donde `N_v` es número de visitas registradas. Reliability y Exit usan sólo azules servidas con **exactamente una visita**.
- Plateadas: 10 cada una, base una vez; actualiza checkpoint de reinicio la última visita exitosa aunque ya hubiera pagado.
- Resaltos: 5 base una vez tras siguiente visita exitosa a ficha sin resalto; no aportan Reliability ni Exit.
- Rampas/escaleras: 10 base c/u una vez; tras visitar, siguiente visita exitosa debe ser ficha horizontal distinta de la ficha desde la que se inició el elemento.

**Fórmulas**

```text
base = B_id + B_kits + B_azul + 10·P + 5·J + 10·R + 10·E_s
reliability_bruta = 10·(num_identificaciones + (rel_kits/10) + azules_servidas_con_visitas_exactamente_1)
reliability = max(0, reliability_bruta − 15·LoP)
exit_bonus = 0 si no salió; si salió: 10·num_identificaciones + 10·azules_servidas_con_visitas_exactamente_1 + 5·R + 5·E_s
penalizacion_directa = 5·misidentificaciones
total = max(0, base + reliability + exit_bonus − penalizacion_directa)
```

Aquí `P` plateadas, `J` resaltos, `R` rampas, `E_s` escaleras. Para interpretar el modelo de banco: cada víctima identificada correctamente aporta `base_id + 10 Reliability + 10 Exit prospectivo`; los kits aportan base y Reliability; una azul servida una sola vez aporta 30 base +10 Reliability +10 Exit prospectivo. Estas contribuciones condicionadas explican `Victima.valor_maximo` que consume ARES; no son puntos pagados al identificar sin más. La geometría de salida se describe en §1.6.

**Penalizaciones y Loss of Progress (LoP)** [R]

- LoP declarado por atasco/volcado a petición del equipo, contacto no permitido con robot/campo, visita a negra o abandono de azul antes de completar espera e intento de otra visita. Cada LoP resta 15 a Reliability (no a `base`); el reloj no se detiene; el robot se recoloca en última plateada visitada con éxito o inicio. El mundo conserva el campo modificado y kits desplegados. En el simulador se registra `LoP` oficial sólo con la autoridad del juez; el firmware puede declarar `STUCK_ABORT` y el juez decide puntaje/colocación.
- Misidentification: usar la luz de identificación sin obtener puntaje de víctima o salida, por ejemplo sobre ficha incorrecta; −5 directa por evento. Identificar repetidamente la misma víctima real no es misidentification, pero no vuelve a pagar. La incertidumbre de una clasificación errónea no inventa una penalización específica distinta de las reglas; el juez no acredita lo no válido.

Un simulador puede implementar el libro como función pura de eventos físicos y reglamentarios, y almacenar log inmutable `(t,evento,datos,puntos)`. El firmware nunca recibe este libro en G.

## 1.6 Identificación, salida y zonas

**Semicírculo de identificación:** radio `r_area=0.15 m`, en el suelo delante de la víctima, proyectado desde su muro; el diámetro coincide con la línea del muro/base y el arco se abre al corredor. El PDF no da una fórmula de centro alternativa ni tolerancia de borde. El modelo de simulación [E] usa como centro la proyección ortogonal del centro de la cara sobre el piso y define:

```text
S(v) = { p∈R² : ||p − c_v|| ≤ 0.15 m  y  (p − c_v)·n_v ≥ 0 }
```

`n_v` apunta desde el muro hacia el corredor libre. Para muro al este de la celda y robot mirándolo, es habitual `c_v` sobre el plano del muro y `n_v` hacia el interior de la celda. El punto de referencia de planta del robot es el centro de su huella circular de radio `R_robot=0.11 m` [E]. Perfil por defecto de identificación: **centro dentro** de `S(v)` y robot soportado sin colisión. Es una decisión de modelo pendiente de aclaración: el texto dice el robot dentro, pero con robot de radio11 cm una interpretación de huella completa dentro de un semicírculo de radio15 cm es geométricamente imposible. El perfil se llama `ID_CENTER`, debe declararse y consultarse al comité. Un perfil `ID_STRICT_FOOTPRINT` existe para auditoría y marcará inviable la identificación con este chasis; no se oculta.

**Patrón de identificación:** con robot estacionario durante todo el ciclo y luz de identificación visible al juez, `ON 500 ms / OFF 500 ms`, cinco pares, total **5000 ms incluyendo el OFF final del quinto ciclo**. La misma secuencia puede cubrir varias víctimas reales cuyas áreas cubra la posición. No girar durante el parpadeo; por interpretación conservadora tampoco accionar tolva durante la identificación. La luz no debe usarse para otros fines: un destello que el juez considere intento inválido puede costar misidentification. Color no fijado; usar blanco/neutro inequívoco [R]. El patrón se implementa en hardware temporizado o capa de bajo nivel que no dependa de que termine una inferencia [I].

**Salida:** robot estacionario sobre ficha de inicio correcta, luz de identificación fija encendida sin parpadeo durante **5000 ms** consecutivos; al completar termina ronda y se calcula Exit. Orientación no tiene que ser la inicial. Intentar salida en ficha incorrecta o usar luz como adorno puede ser misidentification [R].

**Azul:** entrar no paga. Debe permanecer completamente quieto **5 s consecutivos** antes de moverse a otra ficha; giro en sitio no está aclarado, usar quietud total conservadora. Luego debe existir visita posterior exitosa a otra ficha (no la misma azul; una negra no cierra pago). El valor base degrada por reentradas 30→20→10→0; el libro real y el del kernel usan escalas relacionadas pero no idénticas (§3.5). Si se abandona antes de los5 s y se intenta otra visita, el juez puede declarar LoP. Un fallo de atención aquí no se oculta: FSM impide salir de `BLUE_DWELL` antes de completar ventana.

**Kit:** el receptor es el semicírculo de una víctima concreta. El firmware debe estar estacionario o retirarse; condición simultánea final: kit íntegramente dentro (cada punto del kit en región cerrada), `v_kit≈0` y asentado; robot completamente fuera. Modelo conservador: huella del robot (círculo radio11 cm más apéndices desplegados) no intersecta interior del semicírculo; para el centro, `||p_robot−c_v|| > 0.15+R_robot+margin`, con `margin=0.01 m` de simulación. La entrega de dos kits a `harmed`: ambos individualmente válidos, segundo no debe expulsar al primero; puede liberarse en cola. El mundo aplica física de tolva, no teletransporta kits. El firmware no recibe `kit_scored`: recibe confirmación de mecanismo y percepción de kit en zona; el juez puntúa aparte.

## 1.7 Tiempo, inicio y aleatoriedad

- Inicio: ficha de inicio designada, fuera de HZ; robot colocado a cualquier orientación y arrancado por miembro del equipo [R]. El firmware no recibe `yaw_inicial` global ni mapa; estima yaw relativo. Para evitar acoplamiento, la planta puede fijar `θ0` uniforme o elegido por semilla; el firmware sólo lee IMU/tierra.
- Ronda: `time_limit=480.0 s` [R]. Configurable sólo para pruebas unitarias; un resultado de campaña debe usar480. El banco normativo truncaba el tiempo al límite si una acción no cabía y la marcaba `aborted`; el juez virtual debe registrar la hora exacta del último evento válido y negar acciones incompletas igualmente.
- El movimiento, giro, liberación de kits y cualquier calibración consumen reloj. La espera azul de5 s entra dentro del costo de viaje del modelo [A/B]; identificación de5 s y salida de5 s están en el modelo [A]; expulsión de kits se modela `kit_time` por kit [B].
- Aleatoriedad: una semilla controla topología, colocación, iluminación, ruido y tiempos de planta. La verdad nunca se comunica al firmware; sólo se usa para reproducir escenario en otro backend.

## 1.8 Generador de laberintos: contrato

**Familias de experimento del banco [B]:** `perfecto` (árbol/conexión acíclica sin bucles interiores) y `trenzado` (con ciclos). La generación concreta del repo puede reutilizarse como fixture, pero el simulador físico añade geometría 3D y continuous motion. No se requiere que ARES sea óptimo en ambas; se reportan por separado.

**Contrato normativo mínimo [R]** para cualquier campo candidato:

1. Número entero de fichas rectangulares; cada zona con `p_x,p_y∈[0.26,0.32]`; transiciones de tamaño sólo en zonas/niveles conectados por rampa/escalera. Para el primer hito, un solo `p` uniforme es válido como fixture.
2. Muros con `h≥0.125 m`, alineados a lados de ficha; aberturas sin bloqueo. Geometría de obstáculos/rampas/escaleras cumple §1.2. Si se activa relieve, valida pendientes, escalones, meseta y adyacencia.
3. Inicio fuera de HZ, exactamente uno en el modelo de juez aunque el reglamento no imponga topología fija; orientación inicial libre. Grafo transitable conexo desde inicio para todas las fichas accesibles por suelo si el mundo pretende ser resoluble.
4. Negro: entrada provoca LoP por regla; no necesitas hacerlo inalcanzable. Para la clasificación topológica lineal/flotante se trata como muro. Rojo sólo en entradas HZ si se generan zonas HZ.
5. Fichas de color y elementos no tienen cuota oficial. Azul/plateada/resalto/rampa/escalera/negro son opcionales; el generador puede elegirlos con distribuciones de campaña, pero debe reportar cuáles impuso.
6. Víctimas: uno o ambos formatos; estados sin proporción obligada; muro admisible ≥7 cm; señuelos posibles. No colocar víctima en muro de cara a ficha de color/obstáculo/resalto/escalera/rampa. Comprobar que el semicírculo de identificación es alcanzable por al menos una pose libre del robot, sobre todo esquinas.
7. Obstáculos, rampas, escaleras, resaltos, escombros: validar sus cotas y separaciones. Escombros sólo HZ, libres, pieza≤1 cm; no asumir cota de pila. Un generador puede omitir estas clases por perfil `base_sin_HZ`; entonces no puntúa sus bonos y lo declara.
8. ARES v2 no usa fracciones de recompensa blanda: para el fixture de puntuación, asigna a cada ficha lisa/víctima una etiqueta lineal/flotante mediante el procedimiento topológico del juez. Es verdad oculta y entrada de evaluación, no un sensor.

**Validador obligatorio antes de aceptar mundo:** devuelve `WorldValidationReport {ok, violaciones[], cotas_usadas, advertencias}`. Violaciones duras de geometría invalidan la ejecución y no se maquillan con tolerancias generales del 10 %. La documentación normativa detalla además lo que el PDF deja abierto; los valores [E] rellenan esos huecos para simular y deben quedar marcados como supuestos.

## 1.9 Observación y filtraciones

El mundo debe exponer dos APIs separadas:

```cpp
// Sólo planta / adaptador ORACLE_BENCH. Nunca en firmware DIGITAL_TWIN.
struct GroundTruth { Pose true_pose; std::vector<CellTruth> map; std::vector<VictimTruth> victims; ScoreLedger official; };

// Servicios que sí puede consumir el firmware, a través de HAL/modelos:
struct SensorFrame { TofSample tof[4]; ImuSample imu; CameraYield cams; MechanismFeedback mech; uint32_t sim_us; };
```

El render de cámara debe producir una imagen (o tensor) desde geometría/cara/iluminación; el clasificador es firmware o un nodo de inferencia propia con latencia/energía medida. Para el primer simulador SIL se permite un **clasificador virtual de percepción** que reciba `ObservationRequest(camera, frame)` y devuelva detecciones con confianza, pero debe implementar confusión, ruido, oclusión y latencia configurables; no puede consultar la tabla de puntuación ni etiquetas lineales/flotantes. El juez virtual recibe eventos físicos y determina identificación/entrega; el firmware sólo recibe su propia percepción y sus contadores internos.

## 1.10 Modelo de acontecimientos mínimos

| Evento del mundo | Disparador | Actualización oficial |
|---|---|---|
| `ENTER_CELL(u)` | Centro/visita exitosa cuando robot cruza de forma válida y es soportado según criterio del juez. | Registra visitas azul/plateada/resalto; identificación no se cobra por entrar. |
| `ID_PATTERN_STARTED/COMPLETED` | Luz correcta y quietud; completado tras 5 s. | Al completar patrón válido, identifica víctimas reales cubiertas y clasificadas correctamente; registra Attempt si no aplica. |
| `KIT_SETTLED(v, kit)` | Física de kit dentro, quieto, robot fuera. | Acredita kit si víctima identificada y estado lo permite, una sola vez por unidad. |
| `BLUE_STILL(v,5s)` | ROBOT quieto exactamente5 s sobre azul. | Habilita cierre de visita; no paga aún. |
| `NEXT_VISIT_SUCCESS(u)` | Llegada exitosa a otra ficha no negra. | Cierra azul pendiente; paga valor actual; actualiza exit/rel; puede cobrar resalto previo. |
| `LOP(reason)` | Negro, atasco declarado, contacto no permitido, azul abandonada. | Reliability −15, recolocación, reloj sigue. |
| `EXIT_DONE` | Inicio correcto, quieto, luz fija5 s. | Acredita Exit y termina. |

La FSM del firmware no puede suponer que cada llegada dispara automáticamente `IDENTIFY`: primero debe percebir víctima(s), confirmar cobertura de su semicírculo y decidir patrón. En `ORACLE_BENCH`, el adaptador de banco puede seguir la versión idealizada para paridad con Python; esa abstracción se marca y no se mezcla con el gemelo.
