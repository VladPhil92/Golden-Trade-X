# CEP-04R.7: reintento acotado cuando el contador de inactividad no avanza

Hallazgo de la ventana C del 18-dic-2026 (16:00 COT, plan nuevo-d): el CLI se detuvo solo con
`OPERATOR_RESOURCE_STOP` antes de la primera observación. El diario del monitor tiene 15 muestras
de CPU entre 0,7 % y 3,7 % y la muestra 16 (T − 5 s) con `cpu_percent = 100.0`, RAM y disco dentro de límites.

Medición posterior en el PC del propietario (Windows 11, host en reposo, 720 ventanas de 0,25 s):
17 con el contador total parado (ya cubiertas por CEP-04R.6), 1 con el contador de inactividad
sin avanzar mientras el total sí avanzó (lectura de exactamente 100 %), 1 con inactividad mayor que el total.
Con la CPU a ~3 % un 100 % real no es creíble; es la misma familia de anomalía del contador de
`GetSystemTimes`. No está probado que esa anomalía causara la alerta de las 16:00: es la explicación con datos.

Cambio: en `agent_system_health.probe`, una ventana cuya inactividad no avanzó se repite hasta
`CPU_SAMPLE_ATTEMPTS = 3` veces, como ya se hacía con el total parado. Si las tres ventanas leen igual,
se conserva la lectura de 100 % y la alerta se mantiene: una saturación real y sostenida sigue parando todo.
Los límites (85 % CPU, 1,5 GiB RAM, 5 GiB disco) y la regla "sin dato = alerta" no cambian. El peor caso
añade 0,5 s a una muestra de 5 s.

No autoriza adquisición, entrenamiento ni órdenes. 14.1 sigue DEFERRED. Pruebas sintéticas añadidas:
inactividad parada una vez (se recupera), parada siempre (queda 100 % y alerta) y carga real alta sin
parada de inactividad (no se reintenta).
