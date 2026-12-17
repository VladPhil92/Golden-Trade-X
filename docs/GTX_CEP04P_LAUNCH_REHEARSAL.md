# CEP-04P — Ensayo sintético de arranque y parada

Dentro de 14.1/W02, el [verificador](../scripts/cep04_launch_rehearsal.py) reconstruye con qué evidencia se habría solicitado el arranque y comprueba si esa misma secuencia conduce a una parada tras dos observaciones completas. Solo admite BTCUSD y el servidor de pruebas `synthetic`. Los identificadores del perfil son datos declarados. El ensayo se limita a entradas sintéticas, sin conexión, señales ni cambios sobre el equipo del operador.

## Secuencia de prueba

Sea T el primer instante del plan UTC de seis minutos. Todas las horas y métricas proceden de la simulación. La prueba usa dos copias detenidas y exclusivas en un directorio temporal.

| Momento | Comprobación |
|---|---|
| Antes de T − 80 s | Reproducir el informe R0 original y revisarlo por segunda vez en un instante posterior al original. Comprobar las huellas de plan, perfil, calendario e informe. |
| T − 80 s | Solicitar el monitor en el modelo. La traza final debe empezar en ese instante. |
| Desde T − 50 s hasta antes de T | Examinar el prefijo del diario disponible al decidir. Conservar su huella y la de la decisión completa antes de simular el arranque. |
| Primera y segunda observaciones | Reproducir la transición con las dos inspecciones y la última medición completada en cada corte. La prueba usa T y T + 60 s, con siete temporalidades por observación. |
| Revisión final | Cotejar el diario sellado, la traza, los recibos, el informe de interrupción, el marcador sintético y el diario de parada de una sola entrega mediante [CEP-04O](GTX_CEP04O_MONITORED_STOP.md). |

## Dos comprobaciones diferentes

1. `rehearse_launch` devuelve una propuesta. Solo recibe evidencia previa al arranque. Exige controles explícitos, un prefijo íntegro y abierto, registros saludables, antigüedad y separaciones de hasta diez segundos y un presupuesto que llegue al menos a T + 60 s a intervalos nominales de cinco segundos. Una propuesta aislada puede desconocer muestras omitidas o aún en curso. Conservar `tf.digest(tf.encoded(decision))` por separado como `expected_launch_review_sha256`, usando `scripts.agent_timeframe_registry` como `tf`.
2. `review_rehearsal` reconstruye la propuesta desde cero. Exige que el diario sellado empiece por los mismos bytes, que el prefijo termine en la última medición completada al decidir y que la huella original coincida. Cambiar la hora dentro del mismo intervalo también invalida la decisión. Reproduce la secuencia `REQUEST_MONITOR`, `REQUEST_LAUNCH`, `OBSERVE`, `REQUEST_STOP`. El resultado `SYNTHETIC_REHEARSAL_REVIEW_REQUIRED` conserva las huellas de las dos revisiones.

Las huellas permiten detectar cambios frente a referencias conservadas por separado. La autenticidad de las fuentes, el reloj externo, el instante real de arranque y parada, la cobertura continua y la salida de procesos siguen sin verificar. Los valores de control son declaraciones de prueba. Ninguna acción del modelo constituye autorización.

## Reproducción y límites

Con las dependencias de pruebas del repositorio instaladas, desde la raíz, ejecutar

```sh
python -m pytest tests/test_cep04_launch_rehearsal.py tests/test_cep04_stop_target.py tests/test_cep04_delivery.py -q
```

La [prueba](../tests/test_cep04_launch_rehearsal.py) usa un terminal falso, reloj simulado y un receptor de parada en memoria. Comprueba 14 lecturas, una única entrega, ausencia de tercera observación y repetibilidad de la revisión. Incluye casos de rechazo por controles ausentes, mezcla de diarios, prefijo incompleto, mediciones futuras, alertas, huecos y cambios de huellas.

[#302](https://github.com/VladPhil92/Golden-Trade-X/issues/302) permanece DEFERRED. Para un ensayo posterior se requiere renovar el calendario de sesiones y seguir la [ficha R0](audits/GTX_R0_PREREGISTRO_FICHA_20261216.md), verificar R1 y obtener autorización específica. Conservar U4. Este cambio mantiene bloqueadas la adquisición, la reanudación, el entrenamiento y las órdenes.
