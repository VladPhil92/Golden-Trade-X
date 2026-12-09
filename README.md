# Golden Trade X (GTX)

**Inteligencia financiera, análisis de mercado, protección del capital y trading sistemático.**

Desarrollado por **CTG One Technology S.A.S.**

[![Licencia MIT](https://img.shields.io/badge/Licencia-MIT-blue.svg)](LICENSE) ![Python](https://img.shields.io/badge/Python-3.12-3776AB) ![MetaTrader 5](https://img.shields.io/badge/MetaTrader-5-orange) ![Estado](https://img.shields.io/badge/Estado-Investigaci%C3%B3n%20experimental-lightgrey)

[Arquitectura](#arquitectura-y-estructura-del-software) · [Funcionalidades](#qué-puede-hacer-y-qué-se-está-construyendo) · [Desarrollo](#cómo-avanza-el-desarrollo) · [Documentación](#documentación-y-recursos)

> GTX es un proyecto experimental en desarrollo. La observación de mercado, la investigación cuantitativa y la infraestructura de ejecución tienen distintos niveles de madurez. La operación DEMO transaccional integral y el uso de capital real todavía no están autorizados ni validados.

## ¿Qué es Golden Trade X?

Golden Trade X es una plataforma de software para investigar, analizar y, una vez superadas las pruebas y autorizaciones correspondientes, ejecutar estrategias financieras a través de MetaTrader 5 (MT5).

Su propósito es evolucionar de un asesor experto con reglas de trading hacia un sistema de inteligencia financiera supervisable: un software que observa el mercado, compara alternativas, evalúa el riesgo, puede abstenerse de operar y registra evidencia de sus decisiones para mejorar de forma controlada.

GTX busca proteger el capital y mantener una disciplina operativa antes de perseguir rentabilidad. No garantiza ganancias, no elimina el riesgo de pérdida y no es todavía un producto comercial listo para operar.

## ¿Qué puede hacer y qué se está construyendo?

| Funcionalidad | ¿Qué significa para el usuario? | Estado |
|---|---|---|
| Análisis técnico | Examinar tendencias, impulso, volatilidad, estructura y costes del mercado. | Componentes EA implementados; eficacia económica pendiente de validación. |
| Análisis multitemporal | Comparar velas de 1, 5, 15 y 30 minutos, 1 y 4 horas y 1 día. | Piloto de captura de siete temporalidades; M15 sigue siendo la referencia de investigación. |
| Inteligencia de decisiones | Evaluar candidatos, incertidumbre, escenarios y razones para operar o esperar. | Módulos de investigación e integración experimental; aceptación prospectiva pendiente. |
| Análisis fundamental | Incorporar eventos económicos y noticias pertinentes al contexto financiero. | Filtros y contratos existentes; integración continua de noticias propuesta, no certificada. |
| Gestión de riesgo | Controlar tamaño de posiciones, exposición, pérdidas, margen y límites de operación. | Controles EA existentes; guardián independiente integrado pendiente. |
| Aprendizaje y memoria | Conservar observaciones y resultados, comparar modelos y evaluar mejoras sin cambiar automáticamente una estrategia autorizada. | Herramientas de investigación implementadas; ciclo operativo continuo pendiente. |
| Conexión a MetaTrader 5 | Consultar cotizaciones y datos de cuenta, y controlar una futura ejecución autorizada. | EA e infraestructura de captura existentes; conexión integral desde el dashboard pendiente. |
| Seguimiento financiero en tiempo real | Ver balance, equity, posiciones, ganancias, pérdidas, costes y estado de conexión. | Contabilidad y sincronización de producción pendientes. |
| Trading automatizado | Enviar, modificar y cerrar órdenes con controles de riesgo y confirmación del bróker. | Motor EA existente; operación DEMO integral no acreditada y real bloqueada. |
| Dashboard de escritorio | Administrar y supervisar GTX desde una interfaz gráfica en Windows. | Command Center en desarrollo; no es todavía una aplicación de producción aceptada. |

El universo piloto es GOLD/XAU y BTCUSD, con símbolos exactos dependientes del bróker y validación independiente de cada activo. La ruta inicial de validación se centra en XM; no se afirma compatibilidad operativa con todos los brókeres.

## ¿En qué se diferencia de un bot de trading convencional?

Un bot convencional puede seguir reglas predefinidas de entrada y salida. GTX incorpora ese enfoque en su EA, pero su arquitectura objetivo amplía las capacidades con investigación cuantitativa, comparación de modelos, evaluación de incertidumbre, trazabilidad, preservación de capital y supervisión humana.

La diferencia está en el diseño y en las capacidades que se están validando, no en una superioridad de rentabilidad demostrada. El aprendizaje se realiza mediante evaluación controlada: las nuevas estrategias no adquieren permiso de operar por sí solas.

## ¿Cómo funciona GTX con MetaTrader 5?

```mermaid
flowchart TD
    B[Bróker y mercado] <-->|Cotizaciones y confirmaciones| M[MetaTrader 5]
    M -->|Datos de mercado y cuenta| A[Adquisición y análisis GTX]
    A --> D[Evaluación de oportunidades]
    D --> R[Controles de riesgo y permisos]
    R -->|Solo si está autorizado| E[Motor de ejecución EA / gateway]
    E --> M
    A --> H[Registro y memoria]
    D --> H
    M --> H
    H --> U[Command Center y supervisión]
    U -->|Control y permisos del usuario| R
```

El diagrama representa la arquitectura objetivo, no una certificación de integración completa.

MetaTrader 5 proporciona acceso al mercado y a la cuenta del bróker. GTX analiza la información recibida y está diseñado para consolidar decisiones, registros, controles y supervisión. El Expert Advisor (EA) es el componente instalado dentro de MT5; Python proporciona herramientas de análisis, datos e investigación externas.

Se contempla que el usuario pueda conectar la cuenta desde el Command Center, observar información sin conceder permisos de trading, iniciar una sesión de análisis o captura y, cuando se cumplan los requisitos de validación, autorizar una sesión DEMO. La recepción de datos y la ejecución de órdenes son permisos independientes. La sincronización de cuenta, reconexión y contabilidad deben acreditarse antes de dar por terminada la integración.

## Arquitectura y estructura del software

GTX separa la investigación financiera, el registro de evidencia, la supervisión y la ejecución. Las interfaces no sustituyen los contratos de riesgo ni las autorizaciones. La arquitectura de referencia es [GTX-FIO](docs/AGENT_MASTER_SPECIFICATION.md); el [diseño técnico](docs/ARCHITECTURE.md) describe los componentes existentes.

| Capa / directorio | Responsabilidad |
|---|---|
| [MQL5/](MQL5/README.md) | Expert Advisor, señales, gestión de riesgo, órdenes y pruebas nativas dentro de MetaTrader 5. |
| [scripts/](scripts/README.md) | Adquisición, verificación, inteligencia causal, evaluación de decisiones, investigación y herramientas Python. |
| [config/](config/README.md) | Contratos, políticas, parámetros y presets versionados. |
| [data/](data/README.md) | Evidencia de investigación retenida y procedencia; no es un almacén público de credenciales. |
| [dashboard/](dashboard/README.md) | Dashboards offline y preparación de la interfaz de escritorio. |
| [tests/](tests/README.md) | Pruebas unitarias, adversariales y de integración; no sustituyen ensayos reales. |
| [docs/](docs/README.md) | Especificaciones, guías, auditorías y criterios de aceptación. |
| [.github/](.github/GOVERNANCE.md) | Automatización, workflows y gobernanza de ingeniería. |

### Ciclo de información y decisión

1. Adquirir velas cerradas y contexto de fuentes autorizadas; retener procedencia, reloj y datos ausentes.
2. Verificar integridad, preservar originales y construir cohortes causales sin anticipar resultados.
3. Evaluar candidatos LONG, SHORT y NO_TRADE, sus costes, incertidumbre y alternativas.
4. Someter toda intención a control independiente de capital, exposición, permisos y caducidad.
5. Solo con autorización separada, ejecutar y reconciliar confirmaciones del bróker; registrar evidencia para evaluación posterior.

Los pasos 3–5 describen el objetivo de integración, no una cadena operativa ya aceptada. M15 conserva su papel de baseline de investigación; las siete temporalidades nativas no son siete estrategias validadas.

## Command Center: experiencia de usuario

El Command Center es la interfaz de escritorio prevista para utilizar GTX sin depender de comandos de consola en el flujo habitual. Su diseño contempla:

- Visión general: balance, equity, exposición y estado del sistema.
- Cuentas y bróker: conexión con MT5 y modo de funcionamiento.
- Inteligencia de mercado: precios, gráficos, temporalidades y contexto.
- Centro de decisiones: oportunidades, justificación, incertidumbre y abstenciones.
- Operaciones y cartera: órdenes, posiciones, historial y distribución de capital.
- Gestión de riesgo y rendimiento: pérdidas, límites, costes y resultados.
- Memoria, aprendizaje e investigación: datos, experimentos y resultados de validación.
- Salud del sistema y administración: conectividad, diagnósticos y permisos.

Estas son capacidades objetivo de la interfaz; su integración con datos reales y controles de operación sigue en desarrollo. El prototipo no acredita que el software ya pueda operar automáticamente.

## ¿Cómo se utilizará?

| Modo | Propósito |
|---|---|
| Observación | Consultar y registrar información del mercado y de la cuenta sin enviar órdenes. |
| Investigación / Shadow | Evaluar hipótesis y registrar decisiones simuladas sin afectar el capital. |
| DEMO supervisada | Probar la ejecución con dinero virtual, tras superar los controles de entrada y obtener autorización. |
| REAL | Posible etapa futura, sujeta a evaluación independiente y autorización explícita. Actualmente bloqueada. |

La experiencia final prevista es instalar GTX en Windows, conectar MT5, seleccionar una cuenta, escoger el modo permitido y supervisar la sesión desde el dashboard. El instalador definitivo y este flujo integral están pendientes de aceptación.

Para desarrolladores y pruebas controladas ya existe el procedimiento de instalación manual del EA descrito en la referencia técnica inferior. Instalar archivos no concede permiso para activar trading ni iniciar capturas adicionales.

## ¿Cómo avanza el desarrollo?

La primera generación tiene un horizonte definido en **GTX 15.10**. El trabajo se organiza en una secuencia de investigación, integración, pruebas y revisión de lanzamiento.

| Etapa | Objetivo en lenguaje sencillo |
|---|---|
| GTX 8–10 | Investigar estrategias, validar datos y comparar métodos de predicción. |
| GTX 11–13 | Consolidar evidencia, evaluar adaptación y estudiar protección de cartera y capital. |
| GTX 14.1–14.3 | Integrar la adquisición continua de datos y el motor de análisis y decisiones. |
| GTX 14.4–14.10 | Integrar riesgo, ejecución, reconciliación, recuperación, contabilidad y prueba DEMO supervisada. |
| GTX 15.1–15.10 | Auditar el conjunto, completar la interfaz, preparar instalación y revisar el candidato de lanzamiento. |

### Estado de desarrollo y siguiente entrega

Corte comprobado: [227ed61](https://github.com/VladPhil92/Golden-Trade-X/commit/227ed617875eff927e96bd4ad0608940c6d1a532), 8 de diciembre de 2026 (Colombia).

| Fase | Implementación observada | Aceptación / condición pendiente |
|---|---|---|
| 14.1 — Runtime y adquisición | Captura nativa, verificador, ledger, checkpoints (#280), diagnóstico spawn (#281), conector y CLI (#283) integrados. | **Única fase activa.** Consolidar rutas de adquisición, coordinación legacy, exclusión cooperativa, recuperación y ensayo sostenido Windows/MT5 de solo lectura. |
| 14.2 — Inteligencia causal | Código parcial ya integrado, incluidos desarrollos multitemporales (#297). | Congelada hasta aceptar 14.1; integración no equivale a validación causal. |
| 14.3 — Motor de decisiones | Investigación integrada; ensayo predictivo sintético de 100 orígenes documentado. | Congelada; economía de 100, evidencia prospectiva y G1/G2 pendientes. |
| 14.4–14.10 — Riesgo y despliegue | Diseño y componentes previos reutilizables. | Congeladas; respetar dependencias y autorización DEMO separada. |
| 15.1–15.10 — Candidato de lanzamiento | Preparación de interfaz y otros componentes conservada. | Congeladas; no ampliar el dashboard ni declarar un release aceptado. |

El [ensayo predictivo sintético 100](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/47987991986) y el [ensayo económico sintético 4](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/47992451899) son evidencias distintas, no resultados de mercado ni prueba de rentabilidad. No se reconoce aceptación de G1–G5. El horizonte final sigue siendo GTX 15.10: GO para revisión, NO-GO o DEFERRED.

La secuencia actual es estricta: cerrar criterios de 14.1 antes de iniciar 14.2, aplicar el [procedimiento CIV](docs/GTX_CONSOLIDATION_INTEGRATION_VALIDATION.md) y conservar código y ramas ya existentes. No existe todavía una campaña oficial completa que demuestre rentabilidad estable ni autorización para operar con capital real.

Consulta la [matriz de progreso](docs/GTX_COMPONENT_PROGRESS.md) para los hitos verificables y el [Plan Maestro](docs/GTX_MASTER_ROADMAP.md) para las dependencias, criterios de aceptación y límites de alcance. Los hitos no equivalen a un porcentaje de preparación comercial.

## Documentación y recursos

- [Plan Maestro de Desarrollo](docs/GTX_MASTER_ROADMAP.md): hoja de ruta y criterios de aceptación.
- [Estado de implementación](docs/GTX_IMPLEMENTATION_STATUS.md): situación técnica de los componentes.
- [Inteligencia financiera continua](docs/GTX_CONTINUOUS_MARKET_INTELLIGENCE.md): propuesta de observación, noticias y aprendizaje.
- [Mapa del repositorio](docs/REPOSITORY_MAP.md) e [índice documental](docs/README.md): navegación para desarrolladores.
- [Automatización y gobernanza](.github/GOVERNANCE.md): controles CI, seguridad y workflows.
- [Licencia MIT](LICENSE).

---

## Referencia técnica y trazabilidad de ingeniería

La siguiente sección conserva el detalle de ingeniería y los cortes históricos para desarrolladores, investigadores y auditores. Para evaluar preparación operativa prevalecen los criterios del Plan Maestro y el estado verificable del corte correspondiente.

<details>
<summary>Consultar estado técnico, arquitectura, pruebas, instalación manual e historial de desarrollo</summary>

## Estado histórico — 8 diciembre 2026 (corte f33f06c)

Corte [f33f06c](https://github.com/VladPhil92/Golden-Trade-X/commit/f33f06c05537d92aff18a33682e7b92a75c0293a): 707 archivos y 34 directorios. [Matriz de fases con barras](docs/GTX_COMPONENT_PROGRESS.md) · [Inventario por componente](docs/REPOSITORY_COMPONENT_INVENTORY.md) · [Mapa](docs/REPOSITORY_MAP.md). GTX conserva M15 como baseline de investigación y cuenta con piloto nativo M1/M5/M15/M30/H1/H4/D1, no con siete estrategias aceptadas. Ruta crítica 14.1–14.3; 14.4 diseño offline; 15.7 UI preparatoria. PR #281/#282/#283 abiertos. Reproducible Validation exitoso; CI/Security/MQL5 Windows en curso en el head exacto. Gates G1–G5 sin aceptación acreditada; sin DEMO transaccional ni live.

| Fase | Componente | Avance de hitos documentales/técnicos | Hitos ordenados (los primeros N están observados) | Evidencia al corte | Siguiente condición |
|---|---|---|---|---|---|
| 14.1 | Adquisición nativa MTF | `████░ 4/5` | Perfil 7 TF; captura; verificador/ledger; runtime/checkpoint; campaña local aceptada | #257, #266, #270, #277, #280; #281/#283 abiertos | Campaña real, exclusión de escritores y recuperación/recursos verificados |
| 14.2 | Datos causales | `██░░ 2/4` | Contrato legacy; requisito MTF; cohorte MTF integrada; aceptación causal real | #213–214; #255 | Unir as-of siete marcos, disponibilidad y etiquetas sin fuga |
| 14.3 | Motor integrado | `███░░ 3/5` | Motor legacy; escala predictiva 100; ensayo económico 4; economía 100 acreditada; G2 prospectivo | #242–254; runs 47987991986 y 47992451899 | Economía 100, política común, evidencia prospectiva, G1/G2 |
| 14.4 | Guardián de riesgo | `█░░░ 1/4` | Diseño; integración independiente; carreras/restart; aceptación | #248 (diseño) | Reserva atómica, caducidad, kill switch; depende de 14.3 |
| 15.7 | Command Center | `██░░░ 2/5` | UI-01 diseño; UI-02 herramientas; UI-02 aceptación; UI-03 shell; UI-04–11 integración/aceptación | #256, #258, #261, #268, #271–276, #278; #282 abierto | Benchmark Windows, identidad/licencia y shell; UI-03 preparatorio no cerrado |
| 15.10 | Release Candidate | `█░░░ 1/4` | Criterios; candidato congelado; evidencia; dictamen | Plan Maestro | GO para revisión / NO-GO / DEFERRED; sin live |

Barras = hitos históricos observados de alcance desigual, no porcentajes de preparación. Para el estado de desarrollo al corte más reciente de esta portada, consultar la sección superior; la matriz conserva su propio corte.

[![CI](https://github.com/VladPhil92/Golden-Trade-X/actions/workflows/ci.yml/badge.svg)](https://github.com/VladPhil92/Golden-Trade-X/actions/workflows/ci.yml)
[![MQL5 Windows Build](https://github.com/VladPhil92/Golden-Trade-X/actions/workflows/mql5-windows.yml/badge.svg)](https://github.com/VladPhil92/Golden-Trade-X/actions/workflows/mql5-windows.yml)
[![Licencia: MIT](https://img.shields.io/badge/Licencia-MIT-blue.svg)](LICENSE)
![MQL5](https://img.shields.io/badge/MQL5-MetaTrader%205-orange)
![Python](https://img.shields.io/badge/Python-3.12-3776AB)

**Golden Trade X** es una plataforma experimental de trading sistemático para MetaTrader 5, orientada a GOLD/XAU y BTCUSD en M15, con perfiles independientes y validación por activo. Combina un EA modular en MQL5 con herramientas Python para validación estadística, telemetría, Strategy Tester reproducible, rolling IS → frozen OOS, robustez y forward demo controlado.

Desarrollado y mantenido por **CTG One Technology S.A.S.**

**Plan Maestro de Desarrollo:** [GTX_MASTER_ROADMAP.md](docs/GTX_MASTER_ROADMAP.md). La planificación de la primera generación queda limitada a GTX 15.10; el documento distingue implementación, validación y autorización de lanzamiento.

## Navegación y estado de integración

[Mapa completo del repositorio](docs/REPOSITORY_MAP.md) · [Estado de ingeniería](docs/GTX_IMPLEMENTATION_STATUS.md) · [Índice documental](docs/README.md) · [Plan Maestro](docs/GTX_MASTER_ROADMAP.md)

**Corte verificable de ingeniería:** [3934219](https://github.com/VladPhil92/Golden-Trade-X/commit/393421950d6e56302c2a15ffaa15c8aec3251b51) (7 de diciembre de 2026, Colombia). EA MQL5 **2.64**; numeración GTX del Plan Maestro independiente. #226 y #228 fusionados. #229 era un correctivo abierto al corte, no integrado. Los estados son históricos y deben consultarse de nuevo antes de ejecutar o fusionar.

- PR #228, head `d69b557c`: [CI](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/47964528202) — 1544 pruebas aprobadas, 1 omitida por opt-in, cobertura reportada 85.96% de los módulos configurados; no es cobertura de todo el repositorio.
- [Ensayo separado de cuatro decisiones](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/47964528639/job/147134994185): 2 tests aprobados en 198.55 s; 42.86 s primera reconciliación, 42.90 s repetición, 35.15 s con compromiso ausente; fixture 18,887,260 bytes. Resultados sintéticos, no P&L ni benchmark de 100.
- Campaña de 100 decisiones: implementada como prueba opt-in, sin ejecución de 100 verificada al corte. A2/A3 abiertos. A5: cobertura de calendario declarado no equivale a cobertura completa del mercado.
- G1/G2 no aceptados empíricamente; G3–G5 y capital real no autorizados. Paridad económica prospectiva con la misma política, comparación EA oficial, revisión independiente y evidencia original siguen pendientes.


## Estado del proyecto

> **Experimental / official quantitative validation pending.** La ingeniería y el sistema de validación tienen un nivel de madurez avanzado, pero todavía **no existe una campaña oficial OOS + robustness + forward DEMO completada** que demuestre un edge rentable y estable. Un CI verde, una compilación correcta o un backtest aislado no constituyen evidencia de rentabilidad futura.

El trading apalancado puede producir pérdida parcial o total del capital. Este repositorio no constituye asesoría financiera.

La secuencia de desarrollo es deliberadamente fail-closed:

```text
CORRECTNESS
→ DATA QUALITY
→ REPRODUCIBILITY
→ QUANTITATIVE VALIDATION
→ ROBUSTNESS
→ FORWARD DEMO
→ MANUAL RELEASE REVIEW
→ CONTROLLED PRODUCTION
```

No se añaden indicadores o modelos por complejidad nominal. Cada modificación de estrategia debe convertirse en una hipótesis falsable y evaluarse sin contaminación OOS.

## Arquitectura del EA

```text
Market / Broker
      │
      ▼
SignalEngine
      │
      ├── AdaptiveAnalysisEngine (opt-in, GOLD/BTC)
      ├── MarketRegimeEngine
      ├── SmartMoneyEngine
      ├── FibonacciEngine
      └── ConfidenceEngine
      │
      ▼
RiskManager
      │
      ▼
OrderManager ── server-side confirmation
      │
      ▼
Broker
      │
      ├── PositionStateManager
      ├── PartialTakeProfit
      ├── Break-Even / ATR Trailing
      ├── HealthMonitor
      ├── TradeLogger
      └── ResearchTelemetry
```

### Componentes MQL5 principales

| Módulo | Responsabilidad |
|---|---|
| `SignalEngine.mqh` | EMA 21/55, RSI, ADX, ATR, volumen, H4 y candidato closed-bar |
| `AdaptiveAnalysisEngine.mqh` | score multi-activo normalizado: tendencia/ATR, momentum, ADX, H4, estructura, eficiencia, spread bps y volumen relativo |
| `MarketRegimeEngine.mqh` | clasificación heurística de régimen |
| `SmartMoneyEngine.mqh` | BOS, CHOCH, FVG, order blocks, liquidity sweep |
| `FibonacciEngine.mqh` | contexto/swing y confluencia Fibonacci |
| `ConfidenceEngine.mqh` | Confluence Score heurístico configurable |
| `RiskManager.mqh` | sizing, DD, kill switch, Kelly opcional, portfolio cap |
| `OrderManager.mqh` | ejecución, retries y confirmación server-side |
| `PositionStateManager.mqh` | Initial R inmutable, identidad y estado persistente |
| `PartialTakeProfit.mqh` | cierre parcial basado en Initial R |
| `EquityCurveFilter.mqh` | reducción de tamaño según curva de equity |
| `NewsFilter.mqh` | ventanas macroeconómicas y política fail-closed |
| `EconomicCalendarData.mqh` | calendario generado desde contrato económico versionado |
| `SessionFilter.mqh` | sesión y protección de viernes |
| `HealthMonitor.mqh` | conexión, margen, SL huérfano |
| `TradeLogger.mqh` | ledger CSV por posición cerrada |
| `ResearchTelemetry.mqh` | señales, ejecuciones, outcomes y procedencia de sesión |

## Trading correctness y capital real

La capa de integridad del EA exige evidencia server-side y distingue `order ticket`, `deal ticket`, `POSITION_IDENTIFIER` y position ticket. El estado durable se indexa por `POSITION_IDENTIFIER`; Initial R permanece inmutable; sizing usa `OrderCalcProfit()` y cuentas netting con ownership ambiguo fallan cerrado.

Además, el repositorio incorpora un interlock explícito:

```text
InpAllowRealTrading=false
```

Una cuenta REAL con el valor por defecto aborta `OnInit()`. Los presets versionados deben conservar ese valor en `false`, el validator rechaza overrides y el bit forma parte del fingerprint de runtime. La infraestructura de investigación **no autoriza capital real**.

## Gestión de riesgo por defecto

| Control | Default |
|---|---:|
| Riesgo por operación | 1.0 % |
| DD diario | 4 % |
| DD semanal | 8 % |
| DD mensual | 15 % |
| Pérdidas consecutivas | 3 |
| SL base | ATR × 2 |
| TP base | ATR × 3 |
| Partial TP | 50 % a +1 Initial R |
| Break-even | +0.5 Initial R |
| Portfolio Risk Cap | OFF, 1.5 % si se activa |
| Kelly | OFF |
| Minimum Initial RR | OFF (`0.0`) |

Estos valores son configuración de referencia, no parámetros demostrados como óptimos.

## Calendario económico

El repositorio diferencia dos niveles:

1. **Exploración/demo no oficial:** mientras `EconomicCalendarData.mqh` indique `GTX_ECONOMIC_CALENDAR_APPROVED=false`, NFP/CPI pueden conservar el fallback heurístico documentado y FOMC conserva fechas verificadas de fallback.
2. **Campaña oficial:** `scripts/pre_campaign_readiness.py` exige un contrato económico aprobado, con procedencia BLS/Federal Reserve, cobertura completa de toda la ventana walk-forward y un `EconomicCalendarData.mqh` generado exactamente desde ese contrato.

Por diseño, los archivos `config/economic_calendar.example.json` y `config/official_validation_campaign.example.json` son DRAFT. No pueden convertirse en evidencia oficial simplemente cambiando una etiqueta: el gate valida contenido, cobertura y consistencia del include generado.

## Testing real

### CI Linux

En pushes a `main` y PR dirigidos a `main` se verifican, entre otros (los pushes a ramas de desarrollo sin PR ya no disparan los tres workflows duplicados; Security conserva su programación):

- integridad de dependencias;
- `pip check`;
- compilación Python;
- Ruff;
- tests Python + coverage;
- cobertura específica de módulos críticos de evidencia;
- XGBoost/scikit-learn compatibility;
- análisis estático MQL5;
- presets e invariantes cruzadas;
- contrato económico generado;
- estructura del repositorio;
- consistencia EA/CHANGELOG;
- dashboard;
- secret scanning;
- supply-chain de GitHub Actions.

### MetaEditor + MetaTrader Windows

`.github/workflows/mql5-windows.yml` instala MetaTrader 5, compila realmente `GoldenTradeX.mq5` y ejecuta la batería automatizada de scripts MQL5. El gate requiere compilación sin errores y ejecución satisfactoria; un linter no sustituye esta verificación.

La estructura actual es:

```text
L1  Python/unit contracts
L2  MQL5 module/integration scripts ejecutados en MetaTrader
L3  Registered Strategy Tester experiments
L4  Official rolling IS → frozen OOS campaign
L5  Robustness + fixed-window forward DEMO
```

## Research y reproducibilidad

`scripts/` incluye tooling para:

- análisis de backtests, Monte Carlo, PSR/DSR y performance;
- telemetry SQLite;
- experiment registry content-addressed;
- parser normalizado de reportes MT5;
- Strategy Tester harness y matrices de ablación;
- walk-forward planner, selector IS, aggregate OOS y promotion gate;
- robustness planner/aggregate/gate;
- forward demo readiness/planner/evaluator/gate;
- execution-environment attestation;
- official campaign freeze y runner;
- RC1 manual release-review gate;
- calendario económico content-addressed y pre-campaign readiness.

El antiguo `walk_forward_optimizer.py` sigue siendo una herramienta diagnóstica post-hoc; **no sustituye** al pipeline oficial. El walk-forward oficial vuelve a ejecutar Strategy Tester:

```text
IS candidate runs
→ IS-only selection
→ exact preset freeze
→ independent OOS Strategy Tester run
→ roll window
→ aggregate OOS
→ promotion policy frozen before observation
```

## Campaña oficial v3.0-rc1

La infraestructura ya puede congelar:

```text
Git SHA
candidate universe + preset hashes
DEMO execution environment
MT5 build / broker / server / symbol / timeframe
walk-forward plan
OOS promotion policy
robustness template + policy
forward-demo policy
economic-calendar contract
exact campaign dependency lock
```

El workflow manual `Official Validation Campaign` ejecuta un preflight, congela la campaña, compila el build, realiza attestation de la cuenta DEMO y sólo entonces ejecuta rolling IS → frozen OOS.

**Estado actual:** infraestructura disponible; configuración genérica multi-broker todavía refiere a ejemplos y build provisional. Hay contratos versionados XM GOLD y BTCUSD con alcance de broker único, no portabilidad multibroker. Ningún resultado OOS oficial completado y verificable al corte permite declarar `v3.0-rc1 OOS validated`. La attestation runtime, los costes y la aceptación siguen separados.

## Backtesting y evidencia

Exploración rápida puede usar modelos menos costosos. La evidencia final debe usar:

```text
Every tick based on real ticks
```

Conservar siempre:

- EA/Git SHA;
- EX5/hash;
- preset/hash;
- candidate-universe hash;
- broker/company/server;
- símbolo exacto;
- MT5 build;
- período IS/OOS;
- capital/leverage/currency;
- spread, comisión, swap y slippage model;
- economic-calendar hash;
- policy hashes;
- número de configuraciones probadas;
- reportes MT5 raw + normalizados;
- experiment registry.

## Gates antes de capital real

Una candidata no puede avanzar sólo porque un backtest sea positivo. La secuencia prevista requiere:

- OOS aggregate positivo bajo policy pre-registrada;
- tamaño muestral suficiente;
- drawdown aceptable;
- estabilidad entre folds y parámetros;
- control de selección/multiple testing;
- stress de costes;
- replicación entre brokers cuando aplique;
- forward DEMO de ventana fija;
- continuidad de telemetría/fingerprint;
- recovery operacional;
- revisión manual RC1/RC2.

Incluso un `FORWARD_DEMO_PASS` conserva `live_trading_authorized=false` hasta una decisión de producción separada.

## Supply-chain y gobernanza

Los workflows versionados usan referencias de GitHub Actions fijadas a commits completos. `scripts/workflow_supply_chain_check.py` rechaza refs mutables. Para campañas oficiales existe además `config/campaign_requirements.lock` con versiones directas exactas.

`.github/scripts/configure-governance.ps1` declara la protección deseada de `main`: PR obligatorio, rama actualizada, resolución de conversaciones, bloqueo de force-push/deletion y los cuatro gates agregados (`CI`, `Security`, `MQL5`, `Reproducibility`). La aplicación efectiva de esa política depende de permisos administrativos de GitHub y debe verificarse en la configuración del repositorio.

## Hitos históricos de producto (no numeración del Plan Maestro)

```text
v2.62     Trading Correctness                         DONE
v2.63     Automated MQL5 Verification                DONE
v2.64     Adaptive Multi-Asset Analysis               DONE; evidence pending
v2.70     Research Telemetry / Event Ledger           DONE
v2.80     Quant Research / Ablation tooling           DONE; evidence pending
v2.90     Reproducible Validation                     DONE
v2.90.2   Rolling IS → Frozen OOS contracts           DONE
v2.90.3   Robustness framework                        DONE
v2.90.4   Forward Demo observation contracts          DONE
v3.0-rc1  Official OOS validation infrastructure      READY; evidence pending
v3.0-rc2  Forward validated                           PENDING
v3.1      Daily opportunity / multi-symbol research   READY; research-only
v3.2      BTCUSD multi-asset expansion                 READY; evidence pending
v3.3      Adaptive GOLD/BTC analysis                   READY; research-only
v3.4      XM single-broker robustness                  READY; XM-only validation path
v3.0      Controlled production                       BLOCKED
```

## Quantitative Research Layer (GTX-QRL)

Offline research modules complement the official EA validation path; they
do not replace it or enable live execution. See [constitutional architecture](docs/AGENT_MASTER_SPECIFICATION.md).

| Phase | Research module |
|---|---|
| 8B.2 | [Evidence extraction](docs/AGENT_EVIDENCE_EXTRACTION.md) |
| 8B.3 | [Historical market evidence](docs/AGENT_HISTORICAL_MARKET.md) |
| 8B.4 | [Matched comparative backtesting](docs/AGENT_COMPARATIVE_BACKTESTING.md) |
| 8B.5 | [Chronological statistical validation](docs/AGENT_STATISTICAL_VALIDATION.md) |
| 8B.6 | [Frozen regime adaptation](docs/AGENT_REGIME_ADAPTATION.md) |
| 8B.7 | [Adversarial quote paths](docs/AGENT_ADVERSARIAL_MARKET.md) |
| 8B.8 | [Capital efficiency](docs/AGENT_CAPITAL_EFFICIENCY.md) |
| 8B.9A | [Joint cost/capital stress](docs/AGENT_JOINT_CAPITAL_STRESS.md) |
| 8B.9B | [Joint adversarial capital stress](docs/AGENT_JOINT_ADVERSARIAL_CAPITAL.md) |
| 8B.10 | [Strategy ensemble research](docs/AGENT_STRATEGY_ENSEMBLE.md) |
| 8B.11 | [Portfolio allocation research](docs/AGENT_PORTFOLIO_ALLOCATION.md) |
| 8B.12 | [Integrated quantitative evaluation](docs/AGENT_INTEGRATED_EVALUATION.md) |
| 8B.13 | [Evaluation registration](docs/AGENT_EVALUATION_REGISTRATION.md) |

Use original provenance-checked offline inputs. Synthetic CI verifies software
contracts, not economic viability; official OOS and forward DEMO evidence remain
separate gates. No changes to the running local capture are required.

## Integrated Financial Intelligence (GTX 9)

| Phase | Capability |
|---|---|
| 9.1 | [Skills & Capability Registry](docs/AGENT_CAPABILITY_REGISTRY.md) — metadata inventory and prerequisite planning only |
| 9.2 | [Evidence Gateway](docs/AGENT_EVIDENCE_GATEWAY.md) — pinned historical market evidence |
| 9.3 | [Intelligence Orchestrator](docs/AGENT_INTELLIGENCE_ORCHESTRATOR.md) — static offline research workflow |
| 9.4 | [Dynamic World Model](docs/AGENT_DYNAMIC_WORLD.md) — causal multidimensional closed-bar features |
| 9.5 | [Scenario Intelligence](docs/AGENT_SCENARIO_INTELLIGENCE.md) — falsifiable unweighted scenario contracts |
| 9.6 | [Probabilistic Intelligence](docs/AGENT_PROBABILISTIC_INTELLIGENCE.md) — frozen scenario benchmark and historical holdout |
| 9.7 | [Strategy Selection Engine](docs/AGENT_STRATEGY_SELECTION.md) — matched historical economic policy comparison |
| 9.8 | [Adversarial Intelligence](docs/AGENT_ADVERSARIAL_INTELLIGENCE.md) — frozen policy sensitivity and cost stress |
| 9.9 | [Decision Intelligence](docs/AGENT_DECISION_INTELLIGENCE.md) — explainable historical evidence review |
| 9.10 | [Experience & Learning Engine](docs/AGENT_EXPERIENCE_LEARNING.md) — historical feedback and separate probability challenger window |
| 9.11 | [Execution Intelligence](docs/AGENT_EXECUTION_INTELLIGENCE.md) — isolated synthetic sizing and lifecycle drills |
| 9.12 | [Institutional Command Center](docs/AGENT_INSTITUTIONAL_COMMAND_CENTER.md) — consolidated read-only HTML and JSON supervision |

The registry never executes modules or grants trading permission. Existing local capture remains unchanged.

## Empirical Intelligence & Validation (GTX 10)

| Phase | Capability |
|---|---|
| 10.1 | [Empirical Evidence Audit](docs/AGENT_EMPIRICAL_EVIDENCE_AUDIT.md) — pinned archive, schedule and sample reconciliation |
| 10.2 | [High-Performance Market Replay](docs/AGENT_HIGH_PERFORMANCE_REPLAY.md) — indexed horizon bounds and shared-direction replay cache |
| 10.3 | [Historical Training Dataset Engineering](docs/AGENT_HISTORICAL_TRAINING_DATASET.md) — pinned causal scenario features and label partitions |
| 10.4 | [Advanced Feature Engineering](docs/AGENT_ADVANCED_FEATURE_ENGINEERING.md) — causal multitimeframe features and frozen preprocessing |
| 10.5 | [Machine Learning Benchmarking](docs/AGENT_ML_BENCHMARK.md) — six fixed probability benchmarks on common chronological evidence |
| 10.6 | [Walk-Forward Optimization](docs/AGENT_WALK_FORWARD.md) — nested expanding-window search and disjoint outer evaluation |
| 10.7 | [Statistical Significance & Robustness](docs/AGENT_STATISTICAL_ROBUSTNESS.md) — paired block uncertainty and multiple comparison diagnostics |
| 10.8 | [Capital Efficiency Validation](docs/AGENT_CAPITAL_EFFICIENCY_VALIDATION.md) — frozen matched policy capital and cost sensitivity |
| 10.9 | [Prospective DEMO Validation](docs/AGENT_PROSPECTIVE_DEMO_VALIDATION.md) — local shadow forecast registration and reconciliation |
| 10.10 | [Institutional Readiness Assessment](docs/AGENT_INSTITUTIONAL_READINESS.md) — scoped research evidence and outstanding independent gates |

Audit stable copies after capture; software validation is not proof of economic viability.

## Empirical Integration & Operational Engineering (GTX 11)

| Phase | Capability |
|---|---|
| 11.1 | [Capture Recovery & Evidence Preservation](docs/AGENT_CAPTURE_EVIDENCE_PRESERVATION.md) — verified snapshot and reproducible empirical handoff |
| 11.2 | [Unified Empirical Research Pipeline](docs/AGENT_UNIFIED_EMPIRICAL_PIPELINE.md) — verified handoff, shared research stages and reproducible artifact manifest |
| 11.3 | [Historical Data Expansion](docs/AGENT_HISTORICAL_DATA_EXPANSION.md) — retrospective coverage and segmented quote exports |
| 11.4 | [Computational Performance Benchmarking](docs/AGENT_COMPUTATIONAL_BENCHMARK.md) — measured replay parity and pinned research stage profiling |
| 11.5 | [Model Training & Comparative Evaluation](docs/AGENT_MODEL_TRAINING_EXPERIMENT.md) — three-window selection and frozen final forecast ledger |
| 11.6 | [Model-to-Strategy Economic Integration](docs/AGENT_MODEL_ECONOMIC_INTEGRATION.md) — frozen model forecasts and paired economic replay |
| 11.7 | [Independent Evidence Attestation](docs/AGENT_INDEPENDENT_EVIDENCE_ATTESTATION.md) — pinned external Ed25519 receipt verification |
| 11.8 | [Operational Security & Fault Tolerance](docs/AGENT_RESEARCH_WORKER_GUARD.md) — fixed isolated research worker and verified publication |
| 11.9 | [Prospective Shadow Campaign](docs/AGENT_PROSPECTIVE_SHADOW_CAMPAIGN.md) — signed commitment reconciliation and full observed-origin scoring |
| 11.10 | [Institutional Release Audit](docs/AGENT_INSTITUTIONAL_RELEASE_AUDIT.md) — local ten-phase research release review and retained artifact lineage |

## GTX 12 — Adaptive Trading Intelligence

Adaptive promotion and deployment remain unauthorized pending empirical validation.

| Phase | Development |
|---|---|
| 12.1 | [Advanced Market Regime Detection](docs/AGENT_ADVANCED_MARKET_REGIME.md) — frozen volatility reference and causal multi-timeframe context |
| 12.2 | [Predictive Model Drift Detection](docs/AGENT_PREDICTIVE_MODEL_DRIFT.md) — same-candidate distribution and predictive loss review |
| 12.3 | [Contextual Strategy Selection](docs/AGENT_CONTEXTUAL_STRATEGY_SELECTION.md) — three-window contextual utility and pooled policy comparison |
| 12.4 | [Adaptive Parameter Optimization](docs/AGENT_ADAPTIVE_PARAMETER_OPTIMIZATION.md) — four-window validation-only fixed grid and final policy comparison |
| 12.5 | [Champion–Challenger Models](docs/AGENT_CHAMPION_CHALLENGER.md) — frozen pair comparison on later preserved evidence |
| 12.6 | [Controlled Incremental Learning](docs/AGENT_CONTROLLED_INCREMENTAL_LEARNING.md) — additive conditional counts and frozen retention/final comparison |
| 12.7 | [Experimental Meta-Learning](docs/AGENT_EXPERIMENTAL_META_LEARNING.md) — episodic learning-rule selection and frozen final comparison |
| 12.8 | [Uncertainty Intelligence](docs/AGENT_UNCERTAINTY_INTELLIGENCE.md) — entropy, model disagreement, empirical sets and selective error review |
| 12.9 | [Explainable Financial Intelligence](docs/AGENT_EXPLAINABLE_FINANCIAL_INTELLIGENCE.md) — local sensitivity, uncertainty traces and retained utility decomposition |
| 12.10 | [Adaptive Intelligence Validation](docs/AGENT_ADAPTIVE_INTELLIGENCE_VALIDATION.md) — local adaptive research dossier and cross-report lineage |

### GTX 13 — Autonomous Portfolio & Capital Management (offline research)

| Phase | Development |
|---|---|
| 13.1 | [Multi-Asset Intelligence](docs/AGENT_MULTI_ASSET_INTELLIGENCE.md) — pinned common observation and return matrix |
| 13.2 | [Dynamic Capital Allocation](docs/AGENT_DYNAMIC_CAPITAL_ALLOCATION.md) — causal rolling capped risk weights and matched price-return comparison |
| 13.3 | [Advanced Position Sizing](docs/AGENT_ADVANCED_POSITION_SIZING.md) — synthetic integer volumes and shared stressed risk budgets |
| 13.4 | [Leverage & Margin Intelligence](docs/AGENT_LEVERAGE_MARGIN_INTELLIGENCE.md) — synthetic collateral and effective leverage stress review |
| 13.5 | [Portfolio Correlation Intelligence](docs/AGENT_PORTFOLIO_CORRELATION_INTELLIGENCE.md) — common covariance, causal risk contributions and dependence shifts |
| 13.6 | [Tail Risk Management](docs/AGENT_TAIL_RISK_MANAGEMENT.md) — empirical loss quantiles, expected shortfall and chronological exceedance review |
| 13.7 | [Liquidity Intelligence](docs/AGENT_LIQUIDITY_INTELLIGENCE.md) — retained quote quality, spreads, gap coverage and declared cost proxies |
| 13.8 | [Liquidity & Execution Optimization](docs/AGENT_EXECUTION_OPTIMIZATION.md) — evaluación hipotética de ejecución |
| 13.9 | [Capital Preservation Engine](docs/AGENT_CAPITAL_PRESERVATION.md) — protección, reservas y evidencia de liberación |
| 13.10 | [Portfolio Stress Validation](docs/AGENT_PORTFOLIO_STRESS_VALIDATION.md) — estrés integrado de capital y costes |

## GTX 14 — Supervised Operational Deployment

| Fase | Capacidad implementada / pendiente |
|---|---|
| 14.1 | [Acquisition Runtime](docs/AGENT_ACQUISITION_RUNTIME.md) — catálogo de sesiones terminales, preservación y diagnósticos |
| 14.2 | [Causal Data Intelligence](docs/AGENT_CAUSAL_DATA_INTELLIGENCE.md) — cohortes multisesión con cortes y conflictos explícitos |
| 14.3 | [Decision Engine](docs/AGENT_INTEGRATED_DECISION_ENGINE.md) · [Economic Replay](docs/AGENT_INTEGRATED_ECONOMIC_REPLAY.md) · [Signed Parity](docs/AGENT_INTEGRATED_SIGNED_PARITY.md) |
| 14.3 | [Registration](docs/AGENT_INTEGRATED_CAMPAIGN_REGISTRATION.md) · [Reconciliation](docs/AGENT_INTEGRATED_CAMPAIGN_RECONCILIATION.md) · [Capture Coverage](docs/AGENT_CAMPAIGN_CAPTURE_COVERAGE.md) |
| 14.3 | [Signed Campaign Scale](docs/AGENT_SIGNED_CAMPAIGN_SCALE.md) — cuatro decisiones comprobadas; 100 pendientes |
| 14.4–14.10 | Riesgo independiente, gateway, reconciliación, resiliencia, ledger, forward DEMO y aceptación: pendientes |

## GTX 15 — Institutional Production Release

15.1–15.10 permanecen pendientes conforme al [Plan Maestro](docs/GTX_MASTER_ROADMAP.md). No existe autorización automática de producción.

No portfolio execution or capital authority is granted.

## Instalación

1. MetaTrader 5 → **Archivo → Abrir carpeta de datos**.
2. Copiar `MQL5/Experts/GoldenTradeX/` a `MQL5/Experts/`.
3. Copiar `MQL5/Include/GoldenTradeX/` a `MQL5/Include/`.
4. Compilar `GoldenTradeX.mq5` en MetaEditor.
5. Para pruebas offline, usar el baseline `config/GoldenTradeX.set` o los presets experimentales bajo `config/research/`, sin modificar interlocks.
6. Validar cada símbolo independientemente, conservar evidencia y obtener autorización separada antes de cualquier campaña DEMO.
7. No activar el EA, AutoTrading, capturas adicionales ni órdenes DEMO/reales por el hecho de instalar o superar CI.

## Licencia

MIT © 2026 CTG One Technology S.A.S.

## Requisito transversal — inteligencia financiera continua (8 diciembre 2026)

La solicitud del propietario se formaliza en [Continuous Market Intelligence & Learning](docs/GTX_CONTINUOUS_MARKET_INTELLIGENCE.md): adquisición durante sesiones reales de observación, sesiones de investigación/entrenamiento programadas, fuentes MT5 e Internet aprobadas, procesamiento de noticias, análisis técnico/fundamental y fusión causal. Se asigna a 14.1–14.3, 14.7 y 15.2–15.7 según dependencias existentes. Es una especificación propuesta de ingeniería, no una capacidad operativa ya certificada ni una autorización de servicio, gastos, entrenamiento automático, promoción o trading. Se preservan gates, horizonte 15.10 y captura activa.

</details>
