# Procedimiento operativo del par adyacente (R4) — lo que funcionó el 20-dic-2026

Estado: procedimiento de operación, solo documentación. No modifica código ni autoriza nada.
Contexto: pares w/x (8:40 y 8:46 a. m. COT) e y/z (10:40 y 10:46 a. m. COT) del 20-dic-2026, equipo Windows 11 con Python 3.12.

## 1. Hechos que condicionan la operación
1. **El operador pide el login DEMO por teclado.** La CLI ejecuta `getpass` ("DEMO account login (identity only, not password)") después de comprobar que faltan como máximo 60 s para el inicio. Si el operador no escribe el número a tiempo, las observaciones salen tarde (observado: 2 minutos tarde, o 0 observaciones). Necesita una alarma audible a T-50 s de cada ventana.
2. **El monitor de recursos considera sana** una muestra solo con CPU ≤ 85 %, memoria **disponible** ≥ 1,5 GiB y disco libre ≥ 5 GiB (`scripts/cep04_monitor_adapter.py`, `_healthy`). Un equipo con ~2,5 GB de memoria disponible en reposo tiene un margen de ~1 GB. El monitor de la ventana 1 se cortó dos veces, en la misma muestra (la 31, ~71 s tras el inicio), con memoria disponible de ~1 GB y CPU de 86–95 %. Causa sin determinar. Mitigación operativa: reiniciar el equipo y cerrar navegadores y apps pesadas antes de la ventana 1.
3. **El corte del verificador lo declara el revisor** (fin de cada ventana planificada); no se lee del runtime. Ver `R4_DOS_SESIONES.md` §2.
4. La CLI para sola tras 2 observaciones (`OPERATOR_OBSERVATION_LIMIT`, salida 3). Eso ocurre ~61 s tras el inicio; deja ~250 s hasta T2-50 para el traspaso.

## 2. Línea de tiempo (T1 = inicio de la ventana 1; T2 = T1 + 360 s)
| Hora | Acción |
|---|---|
| T1 − 3,5 h | Archivar el marcador de la ventana anterior con U4 publicado; crear el par (planes de 6 slots, hueco 0); R0/R1 de ambos; autorización publicada; inicializar los dos runtimes |
| T1 − 25 min | Equipo reiniciado, apps cerradas, MT5 abierto en la cuenta DEMO con Algo Trading apagado |
| T1 − 20 min y − 19 min | Monitores de recursos de la ventana 1 y de la ventana 2 (cada uno en su pestaña) |
| T1 − 10 min | Lanzar el script del par (comprueba memoria libre, inventario de procesos y CPU en reposo) |
| T1 − 50 s | Alarma: el operador escribe el login DEMO |
| T1 + ~60 s | La CLI para sola; el script genera el U4 y lo copia al portapapeles |
| T1 + 60 s … T2 − 50 s | El operador publica el U4 en #302; el script archiva el marcador solo si el hash coincide y no hay procesos de captura |
| T2 − 50 s | Alarma: el operador escribe el login DEMO |
| T2 + ~60 s | La CLI para sola; cierre: copias del runtime, inspección (R3), conciliación del par (R4), diarios de los monitores |

## 3. Reglas
- Si el marcador de la ventana 1 no queda archivado y verificado antes de T2 − 50 s, la ventana 2 se registra como **no ejecutada** y no se reintenta.
- Los textos que se publican en #302 se generan desde archivos y se copian desde el Bloc de notas, nunca desde la terminal. Antes de publicar se comparan los hashes con la pantalla.
- No se publica una plantilla genérica de resultado: debe indicar el estado real del marcador (archivado o retenido).
- Cada ventana conserva su transcript, inventarios de procesos antes y después, ZIP de evidencia y traza del monitor; la ausencia de una traza se declara.

## 4. Qué no demuestra
Este procedimiento produce adyacencia planificada e integridad de evidencia, no continuidad operativa ni independencia. La revisión es unipersonal con asistencia automatizada.
