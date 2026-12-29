---
titulo: "ARES-P2-SIM 03 — ARES v2: algoritmo de decisión, ecuaciones y port a C++"
version: "1.0"
fecha: "2026-12-29"
fuente: "investigacion/puntuacion_maxima/politicas_normativas.py y simulador_normativo.py"
---

# 3. Algoritmo ARES v2, completo

ARES v2 es una **política de agenda on-line con conciencia de puntaje y tiempo**: después de cada servicio decide a qué frontera ya descubierta ir, o si debe volver a inicio. La versión aquí transcrita es la implementada y probada en el banco normativo Python. Primero se conserva exacta [A]; al final se define el adaptador de percepciones [E] para el gemelo digital.

## 3.1 Diferencia entre libro oficial y estado del planificador

El libro oficial [R] adjudica puntos por eventos físicos. El planificador [A] mantiene una representación interna para estimar ganancias futuras:

| Concepto | Kernel ARES/Python [A] | Juez oficial [R] |
|---|---|---|
| Valor de nueva azul | `50` “valor observable” de agenda. | Base30 + posible +10 Reliability + +10 Exit ⇒ hasta50 si visita única servida correctamente. |
| Valor de azul ya visitada `n` veces | `V(n)`: `50` si n≤1; `20` n=2; `10` n=3; `0` n≥4. | Base `max(0,30−10(n−1))`; Reliability/Exit sólo si n=1. |
| Pérdida de reentrar azul visitada | Suma `V(n)−V(n+1)` para azules visitadas en el camino; se resta al índice. | Además se liquida en libro oficial. El índice es heurística de agenda, no promesa de puntos exactos. |
| Víctima visitada | Estadística `valor_maximo` oficial con geometría y estado reales del banco: identificación máx +20 (rel+exit) + kits {harmed:50,stable:20,unharmed:0}. | `base_id`, kits y componentes oficiales según evento. |
| Tiempo de paso | `move_time` uniforme por arista; `kit_time` por kit. | Tiempo real de motores, giros, sensores y mecanismos; sin encoders y con latencia. |

**No se debe “corregir” `V(n)` a `30→20→10` dentro del kernel si se intenta reproducir el banco: son capas distintas.** El firmware G usa ARES para ordenar acciones y su espejo de puntaje sólo para estimaciones; el adjudicador decide.

## 3.2 Estado de entrada

El kernel recibe una instantánea inmutable/consistente `AresInput`:

- `W,H,N=W·H`, límite `T_limit` [s]; en banco `480.0` [R/B].
- `pos` nodo actual; `t` tiempo de misión transcurrido [s]; `aborted` si ya venció.
- `visited[u]∈{false,true}` y `visited_order` en orden de primera visita.
- `walls_mask[v]` bits de direcciones abiertas **ya observadas/confirmadas**; vecino `neighbor(v,dir)`; grafo no necesariamente completo.
- `tile[u]` clase percibida/etiquetada de ficha. El kernel de agenda admite `lisa`, `azul`, `plateada`, `resalto`, `negra` y otras; `negra` nunca entra a candidatos ni a rutas. Las víctimas están asociadas a `lisa`.
- `victims[u]`: lista de víctimas observadas/registradas en esa celda. Cada una con estado `identificada` y, en O, `valor_maximo`, `kits_que_puntan`; en G se usa el belief §3.10.
- `ledger.blue_visits[u]` número de visitas propias registradas a cada azul; `azules_servidas`, etc. para libro interno.
- `pending_kits`: lista `(víctima, n)` de kits ya ordenados/pendientes de completar de la víctima anterior; `pending_kit_cost=Σn·kit_time`. En el gemelo físico sólo debe quedar pendiente trabajo realmente no terminado.
- `pending_blue`: si se está en azul y falta completar salida/visita posterior; `pending_bump`, `last_checkpoint`, contadores de decisiones/movimientos y libro interno.

Parámetros de ejecución del banco [B]: `move_time` (por defecto1.0 s por arista), `kit_time` (1.0 s por kit), `DWELL_S=5.0 s` [R], `max_victims_per_cell=3` (supuesto del banco), `T_limit=480`. En el simulador físico `move_time` real depende de pose/distancia/velocidad; para port literal se conservan estos parámetros de banco hasta disponer de medición y se documenta la diferencia.

## 3.3 Grafo ponderado y Dijkstra restringido a lo visitado

Las aristas son direcciones abiertas en `walls_mask`. El coste de **entrar** al nodo `u` es

```text
edge_entry(u) = move_time + (DWELL_S si tile[u]==azul y ya se paga espera al entrar, sino 0)
              = cm + 5·[tile[u]==azul]
```

**Dijkstra hacia adelante** desde `pos`: sólo se relajan nodos `u` que ya están `visited[u]` y `tile[u]≠negra`; una azul visitada sí puede reentrarse pagando sus5 s. El coste de llegar a `u` por `v→u` es `dist[v]+edge_entry(u)`. Devuelve `dist[v]`, árbol `parent[v]` para reconstruir camino. No se atraviesan nodos desconocidos ni negros; no se exploran aristas hacia lo no visitado, sólo se evalúan como fronteras un paso más allá.

**Dijkstra inverso desde inicio** sobre nodos visitados no negros: `ds[y]` es coste mínimo desde `y` hasta `start` respetando coste de entrada a cada nodo. Inicializar `ds[start]=0`; si existe arco original `x→y`, entonces `ds[x]=min(ds[x], ds[y]+edge_entry(y))`, porque al moverse de `x` a `y` se paga la entrada de `y`, no la de `x`. El grafo es no dirigido en conectividad pero dirigido en costes por la espera azul; por eso no se usa simplemente `dist[y]`.

Los pesos son positivos (≥move_time>0), por lo que los caminos mínimos son simples; el desempate de Dijkstra con `heapq`/cola de prioridad debe fijar orden por `(distancia,id)` para reproducibilidad.

## 3.4 Generación de candidatos-frontera

Para cada `v` en `visited_order` (orden de primera visita) que sea alcanzable (`dist[v]<∞`) y no negro, y cada dirección abierta `d`:

```text
u = neighbor(v,d)
si visited[u] o tile[u]==negra: descartar
camino = reconstruir(parent, pos→v) + [u]
```

Así un candidato es un nodo no visitado adyacente a una zona ya explorada. Si el mismo `u` tiene varias entradas desde distintos `v`, se conserva el candidato de menor `costo_ida` (a igualdad, el primero hallado en el orden de iteración: `visited_order` y direcciones0..3). El código ordena finalmente candidatos por `u`.

```text
entrada_u = cm + 5·[tile[u]==azul]
costo_ida(u) = dist[v] + entrada_u + pending_kit_cost
```

El coste de kits pendientes de la víctima anterior se paga una sola vez en la primera arista del siguiente trayecto; por eso se suma al viaje del candidato. Es una contabilidad idealizada del banco: en el firmware real no se debe volver a cargar el tiempo cuando el mecanismo ya terminó y el reloj avanzó (§3.9).

**Retorno desde u ya servida.** Tras servir `u`, se puede volver por cualquiera de sus vecinos `y` ya visitados y no negros (no se puede salir por un nodo desconocido):

```text
retorno(u) = min sobre y vecino abierto de u, visited[y], tile[y]≠negra de [edge_entry(y) + ds[y]]
```

Si no existe tal vecino, `retorno=∞`. Obsérvese que se carga la entrada de `y` (p.ej. azul ya visitada cruzada al volver) y luego `ds[y]`. No incluye la estancia/servicio en `u`.

**Valores y servicio extra:**

| `tile[u]` | `valor_observable` base | `servicio_extra_estimado` | `peor_servicio` del escudo |
|---|---:|---|---|
| `azul` nueva | `50.0` (valor de agenda) | `0` (los5 s ya se pagaron en `costo_ida`) | `0` |
| `lisa` | `0`; la política lo sustituye por estimación §3.6 | `0`; la política usa `D_est` | `5 + 2·max_victims_per_cell·kit_time`; con valores banco `5+6·kt` s |
| `plateada` | `10.0` | `0` | `0` |
| `resalto` | `5.0` | `0` | `0` |
| otra (p.ej. terreno puntuable no modelado) | `0.0` | `0` | `0`; ARES v2 no planifica su acceso físico |

`lisa` describe una ficha normal que puede tener cero, una o varias víctimas. El escudo de tiempo supone el peor caso del banco: hasta3 víctimas `harmed` en la celda, un solo patrón de5 s puede cubrirlas, y dos kits puntuables por cada una ⇒ `peor=5+2·3·kt`. Es hipótesis del banco, no cuota oficial; si la percepción/FSM real requiere más patrones o más kits, se reemplaza por cota medida.

**Pérdida por azules revisitadas en el camino.** Sea `camino` la lista de nodos que se atraviesan desde `pos` hasta `u`. Para cada nodo `a` de `camino` que sea `azul` y ya `visited[a]`, con `n=blue_visits[a]` antes de esta acción, se acumula

```text
pérdida_azul(c) = Σ_{a∈camino, azul visitada} [ V(n_a) − V(n_a+1) ]
V(n)=50 si n≤1; 20 si n=2; 10 si n=3; 0 si n≥4.
```

En la primera reentrada típica `50−20=30`; segunda `20−10=10`; tercera `10−0=10`. `u` nueva no figura como visitada en `camino` antes de entrar, por lo que no suma pérdida propia. El trayecto puede cruzar varias azules visitadas; todas cuentan. El kernel actual evalúa cada nodo una vez en el camino reconstruido simple; si se cambiara el planificador a rutas con ciclos habría que contar cada entrada, pero no es el caso.

**Factibilidad temporal con escudo**

```text
worst_time(c) = costo_ida(c) + peor_servicio(c) + retorno(u) + DWELL_S
c.factible = (retorno(u) < ∞)  y  ( t + worst_time(c) ≤ T_limit + 1e−9 )
```

`+DWELL_S` final es la salida fija de5 s, que se exige incluso para candidatos que no sean última acción: el escudo comprueba que, en el peor caso del servicio, todavía queda tiempo para volver a inicio y salir. No es una predicción exacta del costo de salida, es condición conservadora del banco. Si un candidato no es factible se excluye de la agenda; no se “préstamo” tiempo.

## 3.5 Estadística de recompensa de fichas lisas

El planificador no conoce cuánto valdrá una ficha normal no observada; usa las víctimas ya vistas en la ronda como muestra. `n` = número de fichas `lisa` ya visitadas (incluye las que no tenían víctima), `valor_obs` = suma de `valor_maximo` de víctimas en ellas, `con_victima` = nº de esas fichas con≥1 víctima, `kits_obs` = suma de `kits_que_puntan` de esas víctimas. Con peso previo `w`:

```text
mu_hat   = (w·mu_prior   + valor_obs)   / (w+n)
p_hat    = (w·p_prior    + con_victima) / (w+n)
kits_hat = (w·kits_prior + kits_obs)    / (w+n)
D_est    = p_hat·DWELL_S + kits_hat·kit_time
```

`mu` estima valor máximo medio por lisa visitada (incluye ceros); `p_hat` probabilidad de que una lisa contenga≥1 víctima; `kits_hat` kits puntuables esperados por lisa; el servicio esperado es `5 s` de patrón con probabilidad de víctima más tiempo de expulsión por kit esperado. Si `n=0` domina el prior. En ARES no adaptativo los valores por defecto del constructor son `w=4.0`, `mu_prior=30.0`, `p_prior=0.08`, `kits_prior=0.09`. Son constantes [A/B] de la política, no reglas. La estimación es empírico-bayesiana de media ponderada, no un posterior Gamma completo; se implementa tal cual.

`valor_maximo` de cada víctima observada en O:

```text
base_id: sonriente/lineal 5, sonriente/flotante 15, cognitiva/lineal 10, cognitiva/flotante 30
valor_maximo = base_id + 10 + 10 + kits_bonus
kits_bonus: harmed→50, stable→20, unharmed→0
kits_que_puntan: harmed→2, stable→1, unharmed→0
```

Es el máximo que puede aportar si se identifica y atiende completamente, incluyendo las porciones de Reliability y Exit del banco; no es una ganancia ya devengada. `EstadisticaLisas` se recalcula desde cero en cada decisión (no se actualiza incrementalmente); el port puede cachear sólo si demuestra resultado idéntico.

## 3.6 Índice ARES base y elección

Para cada candidato factible, la política base `AgenteARESNormativo(lam, riesgo, bono_victima)` fija:

```text
si tile[u]==lisa:
    valor = mu_hat + bono_victima·p_hat
    servicio = D_est
si no:
    valor = valor_observable(u)          // 50 nueva azul; 10 plateada; 5 resalto
    servicio = 0
valor_neto = valor − riesgo·pérdida_azul(c)     // riesgo≥0 por defecto1.0
tiempo_esperado = costo_ida(c) + servicio
índice(c) = valor_neto − lam·tiempo_esperado
```

Se elige el candidato de **mayor índice**. El desempate determinista es:

```text
minimizar clave(c) = ( −índice(c), costo_ida(c), −valor_neto(c), u )
```

es decir: mayor índice; si empata, menor tiempo de ida; si empata, mayor valor neto; si empata, menor id entero de celda. `lam≥0` es precio sombra del tiempo en unidades de valor por segundo. El constructor base usa `lam=6.0`, `riesgo=1.0`, `bono_victima=0.0`. El campeón empírico nominal del banco es ARES con **λ=16 s⁻¹** (misma familia base salvo ese λ) y se reporta como tal en el plan/informe; no confundir con el valor por defecto del constructor. Un `lam` mayor prioriza menos tiempo; `riesgo>1` penaliza más las azules revisitadas; `bono_victima>0` experimental favorece lisa según probabilidad de víctima. No hay óptimo global demostrado.

## 3.7 Variante adaptativa de valoración azul

`AgenteARESAdaptativoNormativo` usa el mismo esqueleto, pero:

```text
parámetros: lam=16, w=4, mu_prior=15, p_prior=0.10, kits_prior=0.11,
            umbral=0.08, pendiente=700 unidades/probabilidad
alpha = clamp(50 − 700·max(0, p_hat − 0.08), 0, 50)
si tile[u]==azul nueva: valor = alpha (en lugar de50)
si tile[u]==lisa:       valor = mu_hat (sin bono_victima), servicio = D_est
si no:                  valor = valor_observable
valor_neto = valor − 1.0·pérdida_azul(c)
índice = valor_neto − 16·tiempo_esperado
```

Cuando la densidad observada de victimas es baja (`p_hat≤0.08`), alpha≈50 y valora casi como ARES base; cuando hay muchas víctimas, el tiempo de una azul lejana compite peor y alpha baja linealmente hasta0. `ultimo_alpha` se guarda para telemetría. La recompensa contable real no cambia: es sólo valor de agenda. Esta variante es alternativa robusta; los hiperparámetros se fijaron en desarrollo y no se recalibran en validación. El README del banco/registro de versión debe citarse para cualquier cifra comparativa.

## 3.8 Algoritmo completo en pseudocódigo

```text
función ARES_DECIDIR(input):
    si input.aborted: devolver SIN_CANDIDATOS
    D=Dirac; (dist,parent)=DijkstraDesde(input.pos, sólo visitados no negros)
    ds=DijkstraInversoHaciaInicio(sólo visitados no negros)
    est=EstadisticaLisas(input.victims, input.visited_order, params)
    alpha = clamp(50-700*max(0,est.p_hat-0.08),0,50) si adaptativo
    mejor=nil; mejorClave=+inf
    mapa por u={}
    para v en visited_order:
        si no visited[v] o dist[v]==inf o tile[v]==negra: continuar
        para dir en 0..3:
            si arista(v,dir) no abierta: continuar
            u=neighbor(v,dir)
            si visited[u] o tile[u]==negra: continuar
            camino=camino(parent,pos→v)+[u]        // reconstruir desde destino hacia atrás
            entrada=cm + 5 si tile[u]==azul
            costo=dist[v]+entrada+pending_kit_cost
            si u ya en mapa y mapa[u].costo_ida <= costo+1e-12: continuar
            retorno=inf
            para y en vecinos abiertos de u:
                si visited[y] y tile[y]!=negra: retorno=min(retorno,edge_entry(y)+ds[y])
            valor_base,servicio_extra,peor según tabla§3.4 (inicialmente lisa:valor0)
            perdida=Σ V(n_a)-V(n_a+1) para azules visitadas a en camino
            factible = retorno<inf y t+costo+peor+retorno+5 <= T_limit+1e-9
            mapa[u]=Candidato(u,v,camino,pasos=len,costo,retorno,...)
    para c en valores(mapa) ordenados por u:
        si no c.factible: continuar
        si c es lisa: valor=mu(+bono*p); servicio=D
        si c es azul y adaptativo: valor=alpha; servicio=0
        si no: valor=c.valorObservable; servicio=0
        neto=valor-riesgo*c.perdida
        ind=neto-lam*(c.costo+servicio)
        clave=(-ind,c.costo,-neto,c.u)
        si clave<mejorClave: mejorClave=clave; mejor=c
    devolver mejor o SIN_CANDIDATOS si ninguno factible
```

**Bucle de misión del banco**

```text
inicializar: t=0,pos=start,visited[start]=true,visited_order=[start],libro vacío
mientras no aborted y no salió:
    c=ARES_DECIDIR()
    si c==nil: intentarSalir(); romper
    para u en c.camino:
        si no cruzarAristaAbiertaY GastarTiempo(u): romper
        llegadaYServicioReglamentario(u)  // azul espera5, etc.
```

La simulación normativa concreta al entrar a celdas tiene estas reglas [A], que el gemelo G debe reemplazar por eventos físicos:

- Movimiento `_mover(u)` exige arista abierta `v→u`; coste `move_time + 5·[u azul] + pending_kit_cost`. Si excede límite, fija `t=limit`, `aborted=true`, registra fase y no se mueve. Si cabe: incrementa movimientos; si había kits pendientes los despliega y contabiliza en `t_fin`; si había azul pendiente y `u≠pendiente y u≠negra`, la sirve y limpia `pending_blue`; actualiza `pos=u`, marca visitada.
- Negro: limpia pendientes azul/resalto, `registrar_lop(t)`, devuelve pos a último checkpoint; la visita no sirve de cierre azul. Ya obtuvo posible −15.
- Azul: primero puede cobrar resalto pendiente? El orden del código: si `pending_bump` y `tile[u]!=resalto` cobra resalto antes de rama azul; después `visitar_azul` incrementa visitas y `pending_blue=u`; retorna. En llegada a otra ficha no negra anterior se cerró la azul previa. Si la nueva es azul, se abre nueva pendiente (podría ser misma u? Si u==pending_blue no se cierra; visitar azul de nuevo solo posible dejar y volver; al volver a misma debe haber quedado pending, `u==pending_blue`, no cierra y suma visita; pero salir a otra ficha pudo cerrarla antes). Reflejar exactamente en ORACLE_BENCH.
- Plateada: actualiza `last_checkpoint=u` siempre; si primera visita registra10; retorna. Un resalto pendiente se cobra al entrar a plateada (porque no es resalto) antes de la lógica plateada.
- Resalto: si primera visita y `pending_bump` se cobra el anterior al entrar a ficha no resalto; después si resalto nuevo `pending_bump=u`; retorna. Visitar resalto ya visitado no crea nuevo premio pendiente.
- Lisa con víctimas no identificadas: gasta5 s; si no alcanza tiempo queda abortado en `identificacion` sin identificar; si alcanza, identifica todas las pendientes al tiempo final, agenda kits pendientes según `kits_que_puntan`. Si no hay víctimas nuevas no gasta patrón. Esto es automático en banco; en G la percepción y FSM deciden.
- Resalto/rampa/escalera: el libro oficial requiere siguiente visita exitosa; `simulador_normativo` incorpora `pending_bump` y bonos de resalto; no genera relieve físico. Rampas/escaleras se contabilizan por eventos `cobrar_rampa/escalera` cuando el juez HZ las soporte.

**AGRUPACIÓN DE DECISIONES:** una iteración de ARES devuelve `camino` con varios nodos hasta la frontera elegida. El robot real debe ejecutar y confirmar cada arista de ese camino; puede recalcular ARES después de cada llegada/servicio con el mapa actualizado, pero para paridad exacta con Python debe respetar que Python eligió el camino completo y no replanifica a mitad salvo eventos. Una llegada inesperada, ficha no reconocida, fallo de percepción o desviación obliga a detener y replanificar; no a fingir que el camino se cumplió.

## 3.9 Salida y contrato de integración con firmware

**Salida**

```text
Candidato:
  u, via, camino[], pasos
  costo_ida[segundos estimados]
  retorno_costo[segundos]
  t_servicio_est, t_servicio_peor
  valor_observable, perdida_azul
  factible[bool]
Resultado decisión: ÍNDICE de agenda, no una orden motriz.
```

`intentar_salir()` del banco: si `pos==start` camino vacío; si no, Dijkstra desde pos a inicio sobre visitados no negros y reconstruye. Recorre camino con mismas reglas de entrada/servicio (puede volver a cruzar azul y pagar espera); si no llega a tiempo falla `salida`. Luego exige `t+5≤limit`; si cabe suma5 y marca `salio`. ARES no decide salir temprano mientras haya candidatos factibles; el bucle sólo llama salida cuando no hay ninguno. En firmware real pueden existir abortos de seguridad, batería o tiempo; se registran como decisión externa y el resultado no se presenta como ARES puro.

**Port C++ sugerido (sin asignaciones en tiempo real si se desea frugalidad)**

```cpp
enum class Tile : uint8_t { Unknown, Plain, Blue, Silver, Bump, Black, Hazard };
struct Candidate {
  uint16_t u, via; std::vector<uint16_t> path;
  float entryCost, returnCost, worstService, observableValue, blueLoss;
  bool feasible;
};
struct AresParams {
  float lambda = 16.0f;      // perfil nominal; base constructor Python=6.0
  float risk = 1.0f, victimBonus = 0.0f;
  float weight = 4.0f, muPrior = 30.0f, pPrior = 0.08f, kitsPrior = 0.09f;
  float moveTime = 1.0f, kitTime = 1.0f, dayLimit = 480.0f;
  bool adaptive = false;
};
Decision decideAres(const AresInput& in, const AresParams& p);
```

El port host puede usar `std::vector`; en ESP32 se recomienda mapa compacto (`N` máximo de diseño) y buffers fijos, distancias `float`, visitas `uint16_t`. **No se ha demostrado aún que quepa en pila/RAM/tiempo real**; es puerta de medición. Las constantes de empate y comparación con `1e-12`/`1e-9` del Python se conservan para la regresión numérica; en firmware real pueden usarse épsilons justificados sin alegar bit-exactitud.

**Ciclo de vida en G.** Llamar a `decideAres` sólo en estado seguro `IDLE/ARRIVED/SERVICE_COMPLETE`, con snapshot del mapa ya fusionado. Mientras `MOVE`, `TURN`, `ID_PATTERN`, `DISPENSE`, `BLUE_DWELL` no se elige otra frontera. El resultado se convierte en plan de navegación: la primera arista no visitada es el objetivo inmediato; tras cada celda completada se valida el mapa y se puede conservar el plan si el AGENDA sigue igual o replanificar. Las esperas ya consumidas no se vuelven a sumar: `t` es reloj real restante; `pending_kit_cost` sólo incluye mecanismos todavía en tránsito. Los candidatos con `retorno<∞` deben realmente tener ruta física de retorno; G no puede fiarse de bits no observados.

## 3.10 Adaptador de creencias para el gemelo ciego G

El kernel [A] usa dos datos privilegiados: `valor_maximo` con geometría oficial y certeza de clases. El firmware real no los tiene. El adaptador debe producir una entrada ARES **sólo con estado propio** y declarar sus supuestos.

**Observaciones aceptadas.** `tile_class[u]` proviene de `CAM_F`/evidencia de piso con confianza estable; `visited` se marca sólo tras llegada confirmada. `victims[u]` contiene detecciones propias confirmadas por `CAM_V`: tipo (`SONRIENTE/COGNITIVA`), estado por emoción o suma de anillos, confianza, y si el patrón reglamentario cubrió realmente esa víctima. Un señuelo se rechaza; una detección incierta no se convierte en víctima ni en recompensa.

**Creencia de recompensa.** Las creencias se actualizan con víctimas **ya observadas** en la ronda, no con etiquetas del juez. Para cada víctima confirmada `j` se define un valor máximo estimado `r_hat_j`. Perfil conservador inicial [E]:

```text
base_aprox(tipo): sonriente→5, cognitiva→10       // cota inferior oficial si no se conoce geometría
kits_bonus(estado): harmed→50, stable→20, unharmed→0
kits_esperados(estado): harmed→2, stable→1, unharmed→0
r_hat_j = base_aprox(tipo_j) + 10 + 10 + kits_bonus(estado_j)
```

Es una decisión de ingeniería: sobrevalora/ subvalora flotantes según tipo y no pretende reproducir el valor real. Alternativas configurables: `E[base|tipo]` con probabilidad previa de flotante documentada, o cota superior si un modelo topológico online ha confirmado geometría con suficiente confianza. En `EstadisticaLisas`, reemplazar `valor_obs` por `Σ r_hat_j` de víctimas confirmadas y `kits_obs` por `Σ kits_esperados(estado_j)`; `mu_prior,p_prior,kits_prior,w,hasta donde aplique` se declaran perfil G. **No se ha validado que λ=16, priors del banco sigan siendo óptimos con esta creencia**; se calibran en desarrollo o se usa perfil robusto y se reporta la diferencia. La puntuación real la calcula el juez con verdad y no se pasa de vuelta. Si el equipo demuestra un modelo topológico mejor, se versiona como adaptador distinto, no se oculta dentro de `ORACLE_BENCH`.

**Incertidumbre de clase.** Si `tile` no está resuelto, no está permitido elegirla como azul/plateada/recompensa. El FSM vuelve a percibir/avanzar con cautela; `Unknown` puede excluirse de candidatos hasta confirmación. Si hay sospecha de negra, no entrar. Si una detección de víctima baja de umbral se descarta y se registra falso negativo/no identificación, no se completa libro interno. Un falso positivo no crea puntos oficiales; el adaptador puede inducir una mala agenda y el experimento lo mide como pérdida.

## 3.11 Complejidad, numeración y propiedades

Con `N` celdas y grado≤4: dos Dijkstra `O(N log N)`, candidatos `O(N)` con suma de camino/azul `O(N)` por candidato en la implementación directa; total `O(N²)` peor caso. Para mapas15×15 es trivial en PC; en ESP32 se mide; no hay aprendizaje profundo en el núcleo. Índices finitos; `D_est≥0`; `lam≥0`. `pérdida_azul≥0` con `V` monótona no creciente. `factible` puede ser conservador; ausencia de candidatos puede ser por tiempo/retorno aunque queden celdas desconocidas. ARES no garantiza explorar todo: prioriza valor neto/tiempo con precio sombra; cobertura y score se reportan por separado.

## 3.12 Oráculo de regresión obligatorio

Para cada caso de `test_normativa_v2.py` y cada semilla/escenario del banco, el port O debe producir, con los mismos parámetros y snapshot: mismos candidatos (u, camino, costos, pérdida, factible), misma elección, mismo índice redondeado y mismo resultado final de contabilidad. Cualquier diferencia numérica se documenta; no se ajusta la fórmula [A] para hacerla coincidir con el gemelo G. Un cambio de λ/priors se considera nueva política experimental, no corrección silenciosa.
