# Golden Trade X — Plan de Consolidación, Integración y Validación (CIV)

## Enmienda propuesta — ingeniería unipersonal y separación de funciones (15 diciembre 2026)

Tras integración aprobada, para PR de ingeniería offline sin cambios de autoridad ni seguridad operativa, la revisión exigida se documenta mediante CI exact-head, revisión automatizada separada (p. ej. Codex), resolución de hallazgos y decisión del propietario, seguida de verificación postmerge. No exigir otro humano como condición de merge de esos PR, ni declarar que la revisión automatizada es independiente humana. El propietario y el operador son la misma persona; otra cuenta no cambia ese hecho. Para 14.1 DEMO read-only, la [enmienda del protocolo de resiliencia](GTX_14_1_RESILIENCE_VALIDATION_PROTOCOL.md#enmienda-propuesta--validación-unipersonal-verificable-15-diciembre-2026) define U0–U4 y R0–R5, con dictamen unipersonal limitado, reproducción de originales y autorización explícita separada. Esta excepción no se aplica a aprobación de gates financieros, DEMO transaccional, capital real, cambios de autoridad ni a afirmaciones de independencia externa. La preparación offline sin dependencia empírica se limita a un paquete activo por vez y no equivale a avanzar en aceptación. No se altera el resto de la matriz CIV.

## Estado de referencia — 8 diciembre 2026

Corte [f33f06c](https://github.com/VladPhil92/Golden-Trade-X/commit/f33f06c05537d92aff18a33682e7b92a75c0293a). Consultar [matriz de componentes y barras](GTX_COMPONENT_PROGRESS.md) y [mapa actualizado](REPOSITORY_MAP.md). #266/#270/#277/#280 integrados en 14.1; #281/#283 abiertos. #273–276/#278 integrados como preparación UI, #282 abierto. Predictivo sintético 100 documentado; economía 100 y G1/G2 no acreditados en esta revisión. Las secciones anteriores/inferiores son históricas cuando indican cortes previos; no se alteran criterios, numeración, dependencias ni permisos. 

**Propuesta 1.0 · 2026-12-08 (Colombia) · fase propietaria transversal 14.1–15.10.**
Complemento del [Plan Maestro 2.0](GTX_MASTER_ROADMAP.md), sujeto a aprobación
expresa del propietario mediante revisión documental. No crea otro roadmap,
no renumera fases, no modifica criterios oficiales ni concede autoridad
operativa. En caso de discrepancia prevalece el Plan Maestro y sus gates.
No ejecutar sobre una captura activa ni emitir órdenes DEMO o reales.

## 1. Línea base verificable

Corte de main [c92cffaa](https://github.com/VladPhil92/Golden-Trade-X/commit/c92cffaa6e6dac75c0de6a072bd557d65af7e7c1).
#212 integrado en main. #266 integrado, con adaptador nativo y publicación
exclusiva. #270 integrado en main: además del verificador inicial, contiene
ledger, reconciliador de campaña y pruebas sintéticas productor–verificador–
ledger. Consultar el contenido integrado, no solo la descripción histórica del PR.
El head exacto #270 4081dced6fbc3f3a18d01607b62e899986430835 tiene cuatro
workflows pendientes al corte; main tiene Reproducible Validation exitoso
(run 48099501768) y CI, Security y MQL5 Windows pendientes. No se presume
aprobación independiente ni aceptación por el hecho de merge.
#273–276 abiertos, preparatorios de UI-02/UI-03; sin aceptación nativa.
#273 y #274 tienen 3/4 checks exitosos; #275 2/4 y #276 1/4 al corte.
Reconsultar antes de actuar. No hay pruebas ejecutadas localmente en esta
intervención documental.

El [registro de implementación](GTX_IMPLEMENTATION_STATUS.md) conserva
evidencia histórica. Run predictivo 47987991986, 100 orígenes sintéticos,
dos pruebas aprobadas, 5243.09 s; no valida rentabilidad, origen real ni
economía 100. Última economía acreditada allí: cuatro orígenes, run
47992451899. Reconsultar las ejecuciones económicas antes de clasificarlas.
La evidencia de las capturas locales, incluidos huecos, debe preservarse
y verificarse por separado; no inferir suficiencia de capturas programadas.

## 2. Método CIV y definición de terminado

Aplicar a cada fase propietaria cinco pasos: consolidar, integrar, validar,
estabilizar y aceptar. Mantener estados independientes de implementación y
validación definidos en el Plan Maestro, con un alcance y SHA exactos.
No usar porcentaje agregado de preparación. Los identificadores de paquete
son etiquetas de trabajo, no fases nuevas ni dependencias alternativas.

| Paquete | Fase propietaria | Entregable / condición propuesta |
|---|---|---|
| CIV-C01 | 14.1 / 15.1 | Inventario de ramas, PR, árbol, módulos y dependencias; comprobar base y destino main, y verificar archivos tras merge. |
| CIV-C02 | 14.1–14.3 / 15.1 | Contratos canónicos, esquemas y compatibilidad entre productor y consumidor; conservar originales y compatibilidad legacy. |
| CIV-C03 | 15.1 | Redundancias y dependencias; reutilizar módulos, retirar solo con migración, prueba y revisión. |
| CIV-C04 | Fase afectada / 15.2 | Clasificar defectos reproducidos y riesgos; corregir causa, añadir regresión, cero defectos críticos para aceptación. |
| CIV-C05 | 15.1 / 15.7–15.8 | Sincronizar README, guías, catálogo e índice sin reescribir evidencia histórica. |
| CIV-C06 | Transversal | Revisión independiente, SHA exacto, evidencia, autorización y verificación posterior. |

Metas de consolidación propuestas: cero módulos no catalogados, duplicados
activos injustificados, dependencias circulares injustificadas, defectos
críticos y cambios críticos sin trazabilidad; inventario completo, cuatro
workflows oficiales exitosos y demás checks aplicables. No alterar tests,
protecciones ni permisos para obtener PASS.

## 3. Ruta crítica de integración

| Paquete | Fase propietaria | Resultado exigible y dependencia |
|---|---|---|
| CIV-I01 | 14.1 | Registro y captura nativa M1/M5/M15/M30/H1/H4/D1. #266 integrado; código piloto no es campaña real. |
| CIV-I02 | 14.1 | Verificador y roundtrip con artefactos originales, positivos/parciales/adversariales. #270 contiene pruebas; verificar resultados exactos e independencia antes de cerrar. |
| CIV-I03 | 14.1–14.2 | Ledger de deduplicación y cuarentena, test de reconstrucción y contrato de campaña. Código #270 presente; faltan ejecución acreditada, checkpoints, exclusión de escritores y recuperación. No duplicar ledger. |
| CIV-I04 | 14.2 | Cohorte causal, joins as-of, evidencias de disponibilidad y conflictos; requiere evidencia de 14.1, no inferir disponibilidad histórica de recibo/cutoff. |
| CIV-I05 | 14.3 | Integrar percepción, contexto, modelos y escenarios por horizonte, conservar benchmark M15. |
| CIV-I06 | 14.3 | Motor determinista, alternativas, incertidumbre, abstención y economía misma política; preregistro y paridad EA. |
| CIV-I07 | 14.4 | Guardián independiente y reserva atómica; depende de 14.3, 13.9 y 6E, diseño offline previo únicamente. |
| CIV-I08 | 14.5 | Gateway tipado, simulación y rechazo de intención caducada; depende de 14.4 y controles oficiales. |
| CIV-I09 | 14.6 | Reconciliación de órdenes, parciales, posiciones y reservas; no inferir fills. |
| CIV-I10 | 14.7 | Incidentes, restart, continuidad y backups verificables; depende de 14.1 y 14.6. |
| CIV-I11 | 14.8 | Ledger financiero, costes, saldo, equity y exposición reconciliados; depende de 14.6–14.7. |
| CIV-I12 | 15.7 | Dashboard unificado; UI-02 exige pruebas Windows y aceptación antes de integración UI-03; dependencias completas según Plan Maestro. |

Reutilizar [registro](AGENT_TIMEFRAME_REGISTRY.md),
[adaptador](AGENT_NATIVE_MTF_CAPTURE.md), [verificador](AGENT_NATIVE_MTF_EVIDENCE.md),
[ledger](AGENT_NATIVE_MTF_LEDGER.md) y [campaña](AGENT_NATIVE_MTF_CAMPAIGN.md).
El contrato de siete temporalidades no cambia el calendario ni la captura
legacy. Cuatro barras por horizonte son propuesta investigativa, no duración
de operación: M1 4 min, M5 20 min, M15 1 h, M30 2 h, H1 4 h,
H4 16 h nominales, D1 cuatro velas elegibles. Comparar candidatos en ventanas
comunes, resolver contradicciones y no contar siete señales correlacionadas
como exposiciones independientes.

## 4. Matriz de validación

| Código | Evidencia requerida |
|---|---|
| CIV-V01 | Unitaria positiva y negativa sobre contratos y funciones. |
| CIV-V02 | Integración real entre módulos, con los mismos originales, hashes y fixtures. |
| CIV-V03 | Regresión legacy, compatibilidad y paridad de resultados. |
| CIV-V04 | Identidad, cobertura, continuidad, duplicados y cuarentena; no completar huecos ficticios. |
| CIV-V05 | Causalidad: cierres, disponibilidad real, origen y cutoff; purga/embargo temporal. |
| CIV-V06 | Predicción reproducible fuera de muestra, alternativas y abstenciones. |
| CIV-V07 | Suficiencia, calibración, incertidumbre y dependencia; sin selección posterior al holdout. |
| CIV-V08 | Economía de política congelada, mismos costes y oportunidades, comparación EA oficial separada; ausentes nulos. |
| CIV-V09 | Preservación de capital: reservas, límites, exposición agregada, caducidad y kill switch. |
| CIV-V10 | Operación: carga, latencia, reinicio, interrupciones, restauración y reconciliación. |
| CIV-V11 | Seguridad: dependencias, identidad, secretos, permisos y rechazo fail-closed. |
| CIV-V12 | Usuario: Windows, instalación/rollback, accesibilidad y estados reales del dashboard. |

Casos adversariales mínimos propuestos: desconexión Internet, reinicio,
cierre MT5, fallo IPC, cambio de cuenta, duplicados, velas contradictorias,
datos obsoletos, reloj desfasado, escritura incompleta, disco insuficiente,
modelo incompatible, rechazo de orden, resultado ambiguo, fill parcial y
kill switch. Los últimos cuatro relativos a ejecución se prueban primero
offline o en simulación; DEMO solo conforme a autorización y gates.
Conservar logs, SHA, test/run IDs, insumos, resultado esperado/observado,
recursos, alcance y limitaciones. Un caso definido no es un caso superado.

## 5. Estabilización y optimización

CIV-E01–E10: procesamiento redundante, RAM, E/S, crecimiento de registros,
reutilización de entrenamiento, latencia, funcionamiento continuo,
rendimiento dashboard, restauración y seguridad. Asociar a 14.7 y 15.2/15.6
o a la fase causante; medir antes/después con entradas congeladas, no reducir
integridad ni cobertura para mejorar velocidad. Propuesta de ensayos
progresivos 1, 6, 24, 72 y 168 horas en entorno aislado y representativo,
sujetos a preregistro, recursos y autorización del operador; no son plazos
garantizados ni sustituyen la campaña prospectiva. No modificar el PC,
MT5 ni la captura activa. Registrar CPU, RSS, disco, latencia, eventos
perdidos, paradas, errores, restauración y equivalencia de salidas.

## 6. Economía y aceptación

Mantener todas las condiciones de las secciones 9, 11 y 13 del Plan Maestro.
Separar prueba predictiva 100, economía sintética 100, evidencia prospectiva
y campaña EA oficial. Conservar denominadores, abstenciones, costes, identidad
y comparabilidad. Umbrales ya propuestos en el Plan Maestro, no aprobados por
CIV: PF neto >=1.30; expectativa neta positiva con incertidumbre; Sharpe >=1
y Sortino >=1.5 con duración/frecuencia adecuadas; drawdown <=10% sujeto a
límites más estrictos; 200 escenarios no solapados como filtro inicial;
forward DEMO 30–60 días inicialmente. Cero duplicados atribuibles al sistema
y reconciliación completa o bloqueo. Ningún ensayo sintético demuestra
rentabilidad. Nunca cambiar umbrales tras ver holdout.

| Gate | Ventana objetivo original desde aprobación del Plan Maestro | Autoridad máxima / condición |
|---|---|---|
| G1 | días 1–15 | Investigación y read-only; evidencia causal y replay reproducible. |
| G2 | días 7–30 | Shadow sin órdenes, decisiones preregistradas y controles independientes. |
| G3 | días 15–35 | DEMO técnica solo con aprobación separada, reserva, reconciliación y parada verificadas. |
| G4 | días 30–75+ | Validación independiente, OOS y forward formal según gates y permisos. |
| G5 | días 65–90+ | Candidato, rollback, ocho requisitos de sección 9 y dictamen explícito. |

Son ventanas orientativas preexistentes; no reiniciar calendario ni avanzar
por vencimiento. G1/G2 no acreditados empíricamente al corte, G3–G5 no
autorizados. GTX 15.10 finaliza con GO para revisión, NO-GO o DEFERRED;
no concede permiso live ni abre GTX 16.

## 7. Cola prioritaria y protocolo de ingeniería

1. Verificar exact-head y main post-merge de #270; investigar fallos y
   revisar independencia. Confirmar integración de cada archivo y que los
   tests productor–verificador–ledger realmente se ejecutaron.
2. Consolidar #273–276 según dependencias; evitar duplicación UI y limitar
   preparación independiente; no aprobar UI-02 por pruebas sintéticas.
3. Cerrar roundtrip y regresiones solo si faltan; reutilizar código #270.
   Validar deduplicación y conflictos, cutoff y reinicio desde originales;
   diseñar checkpoint/lock y medir recursos antes de colector sostenido.
4. Preservar evidencia de operador y verificar suficiencia por horizonte;
   adaptar dataset causal y disponibilidad sin inventar tiempos ni huecos.
5. Completar decisión integrada y economía 100 con política/costes congelados,
   calendario, originales y baseline EA; revisar G1/G2.
6. Integrar 14.4–14.8 en orden de dependencia y aceptar solo conforme a
   controles oficiales. Preparar campaña 14.9 sin habilitarla.
7. Completar 14.10 y 15.1–15.10 según evidencia y gates.

En cada iteración consultar main, ramas, PR, dependencias, checks exactos y
revisiones. Priorizar un bloqueo crítico o una sola tarea elegible; publicar
rama y PR acotados, sin apilar dependencias no aprobadas. Antes de publicar,
reconsultar duplicidad; no abrir otro PR si ya existe uno equivalente.
Tras merge verificar destino, árbol y archivos reales. Si faltan evidencia,
aprobación o recursos, conservar bloqueo; únicamente trabajo offline
independiente compatible. No fusionar sin revisión independiente, checks
exigibles y autorización del propietario. No autoaprobar ni modificar gates.
Registrar fase, paquete, base/head/merge SHA, PR, dependencias, archivos,
pruebas y runs, evidencia/hashes, estado de implementación, estado de
validación, revisión, bloqueo y siguiente acción. Reconsultar antes de
reportar; no repetir alertas sin cambio. El propietario aprueba alcance y
autoridad; ingeniería desarrolla/verifica; revisor independiente acepta;
operador aporta evidencia local y ejecuta pruebas autorizadas.

Esta propuesta no modifica la automatización por sí misma. Adoptarla tras
aprobación documental, sin alterar los límites del Plan Maestro.

## Requisito transversal — inteligencia financiera continua (8 diciembre 2026)

La solicitud del propietario se formaliza en [Continuous Market Intelligence & Learning](GTX_CONTINUOUS_MARKET_INTELLIGENCE.md): adquisición durante sesiones reales de observación, sesiones de investigación/entrenamiento programadas, fuentes MT5 e Internet aprobadas, procesamiento de noticias, análisis técnico/fundamental y fusión causal. Se asigna a 14.1–14.3, 14.7 y 15.2–15.7 según dependencias existentes. Es una especificación propuesta de ingeniería, no una capacidad operativa ya certificada ni una autorización de servicio, gastos, entrenamiento automático, promoción o trading. Se preservan gates, horizonte 15.10 y captura activa.
