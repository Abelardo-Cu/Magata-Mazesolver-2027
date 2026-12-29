# Evidencias

- `paridad-python-cpp.json`: salida completa de `tools/parity.py --suite full` del 29 de diciembre de 2026. 1 584 episodios y cero discrepancias. Incluye SHA-256 de las fuentes y del ejecutable entonces usado. El SHA del ejecutable puede cambiar al recompilar; el humo actual y la suite comprueban el binario vigente.
- `benchmark-gemelo-7x7-s2027.json`: resumen compacto reproducible de las cuatro políticas nativas en el mismo campo de práctica, 180 s y coste de arista 4.2 s.
- `gemelo-{frontier,density,ares,adaptive}-7x7-s2027.json`: informes completos del gemelo para cada política, incluida la telemetría de observación y las trazas. Son salidas de 180 s, no la exploración de 240 s mencionada como límite en la documentación.

Regenerar: `npm run twin:benchmark` y `python tools\parity.py --suite full --output docs\evidencias\paridad-python-cpp.json`. La suite completa puede tardar varios minutos. Los tiempos de pared de los informes no son una comparación de rendimiento.
