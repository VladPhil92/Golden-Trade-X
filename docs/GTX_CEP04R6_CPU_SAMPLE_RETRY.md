# CEP-04R.6: reintento acotado de la lectura de CPU

Hallazgo del ensayo R2 del 17-dic-2026 (22:50 COT): el monitor de recursos se detuvo en la
muestra 41 con `cpu_percent = null`, un minuto después de que el CLI parara solo. El monitor
trata "sin dato" como alerta (cierre seguro) y no se debilita.

Medición nativa en el PC del propietario (Windows 11, 200 lecturas de 0,25 s y 60 de 1,0 s):
4/200 y 1/60 lecturas dieron delta total cero, es decir, el contador de `GetSystemTimes` no
avanzó entre las dos lecturas; ninguna dio `idle > total`. La tasa (~2 %) no depende de la
duración de la ventana. Con 90 muestras, una traza completa fallaría casi siempre.

Cambio: `agent_system_health.probe` repite la ventana de CPU hasta
`CPU_SAMPLE_ATTEMPTS = 3` veces (la segunda lectura pasa a ser la primera de la siguiente
ventana) y devuelve `None` solo si las tres fallan. Una excepción del lector sigue dando
`None` de inmediato. Los límites (85 % CPU, 1,5 GiB RAM, 5 GiB disco) y la regla "sin dato =
alerta" no cambian. El peor caso añade 0,5 s a una muestra de 5 s.

No autoriza adquisición, entrenamiento ni órdenes. 14.1 sigue DEFERRED. Pruebas sintéticas
añadidas: contador atascado una vez (se recupera) y contador atascado siempre (queda `None`
tras los intentos acotados).
