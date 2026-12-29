# Changelog

## [0.1.1] — 2026-12-29 — ARES nativo en el visor

### Añadido

- Puente C ABI `firmware/wasm/ares_bridge.cpp` sobre el mismo kernel C++17; compilación Zig 0.17.1 a reactor `wasm32-wasi` con `tools/build_wasm.mjs` y salida regenerable `build/ares.wasm`.
- Cargador sin APIs Node `twin/ares-wasm.mjs` y entrega del artefacto al gemelo `0.5.0-alpha.4`, que lo ejecuta en el navegador y conduce con él su robot 3D de práctica. ARES es ahora el control por defecto del visor en su banco 7×7; el firmware raw 0.5 permanece aparte.
- Pruebas `tests/ares-wasm.test.mjs`: igualdad byte a byte del reactor reconstruido con el vendido y paridad de la sesión completa de 180 s frente al host nativo (resumen físico, puntuación, decisiones, traza, rutas y celdas observadas). `npm test` pasa a **9/9**.

### Medido y límites

- WASM: 1 518 132 B, SHA-256 `d36c80e9a198dc5d5b26258f784232047e0ec80e652d9946e6b87cb2230062ef`; reproduce el host en el fixture de 180 s con 20 decisiones, 18 celdas y 50 puntos.
- En Chromium real, Gemelo `0.5.0-alpha.4`, sesión de 300 s: 35 decisiones, 32 celdas, regreso al inicio, 85 puntos de práctica, cero víctimas y LoP 0; pausa estable y exportación de evidencia sin errores. La evidencia y sus límites viven en el repositorio del gemelo.
- Sigue siendo co-simulación de banco: usa pose, rangos y tipos de baldosa heredados, no el HAL raw de cámaras/ADC ni hardware físico. Sólo admite el fixture 7×7 sin víctimas; no demuestra superioridad estadística.

## [0.1.0] — 2026-12-29 — laboratorio ARES-P2 + gemelo

### Verificado

- Núcleo C++17 `magata::ares` con `plan_next` y `plan_exit` para las variantes frontera cercana, densidad adaptativa, ARES y ARES adaptativo con resguardo.
- Paridad completa contra el oráculo Python: 1 584 episodios, 116 806 llamadas de política y salida, error numérico máximo 0.0, cero fallos. El informe conserva los SHA-256 de fuentes y del ejecutable empleado.
- Host JSONL nativo, exportador reproducible del campo de práctica, mapa 7×7 resultante y guía de laboratorio `twin/ares-pilot.mjs`.
- Integración con Rescue Maze Digital Twin 0.5.0-alpha.3 sin modificar el gemelo. Presupuesto canónico 180 s, coste de arista medio calibrado 4.2 s: 20 decisiones, 18 celdas visitadas, regreso al inicio, 0 LoP, 50 puntos de práctica (40 azules, 10 plateadas).
- Las cuatro variantes nativas recorren el mismo fixture con idéntico resultado. Es una prueba de integración y presupuesto; no acredita ventaja estadística de ARES.
- Siete pruebas automatizadas: integridad de evidencia completa, humo Python↔C++ vigente, exportador determinista, integración canónica, presupuesto insuficiente con regreso, rechazo de mapa de tamaño no soportado y las otras tres políticas.

### Limitaciones de esta entrega

- No es firmware del robot físico ni usa el HAL de cámaras/ADC 0.5 del gemelo. El adaptador usa la API legada y telemetría de banco.
- Sin víctimas en el fixture exportado, sin uso de kits y sin comparación estadística de políticas.
- El fixture es un único 7×7; el runner rechaza otros tamaños. La entrada a una baldosa negra no se evita por completo cuando la frontera aún es desconocida.
- La licencia MIT cubre el trabajo original; el material de referencia heredado bajo `oracle/referencia/` y `docs/especificacion/` queda fuera de esa afirmación de licencia.
