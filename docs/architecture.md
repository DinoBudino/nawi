# Arquitectura de Ñawi

> CAJATHON 2026. Datos públicos reales (INEI, PNUD, SBS, SUNAT, Meta, Google Open Buildings,
> OpenStreetMap) y estimaciones del modelo; no se usa la cartera de Caja Trujillo. Cómo funciona el
> modelo: [model-card.md](model-card.md). Cómo publicarlo: [deployment.md](deployment.md).

```mermaid
flowchart LR
  subgraph Sources["pipeline/sources (raw)"]
    A[census · INEI Censo 2025] --- B[meta_population · Meta 30 m] --- C[open_buildings · Google]
    D[sbs · créditos por oficina + EEFF Caja] --- E[sunat · padrón RUC] --- F[osm · OpenStreetMap]
    G[synthetic_portfolio · pendiente, no se usa]
  end
  subgraph Core["pipeline/core"]
    H[grid · H3 res. 8] --> I[cruce con las celdas: en build_features]
    I --> J[k_anonymity · k ≥ 10]
  end
  subgraph Features["pipeline/features"]
    K[build_features] --> L[travel_time]
  end
  subgraph Modeling["pipeline/modeling"]
    M[train · boosting por cuantiles monótono + MAPIE + bootstrap] --> N[predict · brecha, margen, rentable, SHAP]
  end
  subgraph App
    P[(PostGIS)] --> Q[repositories] --> R[FastAPI]
    R <--> S[agent · GPT-4o mini]
    R <--> U[catálogo · productos y acciones]
    R --> T[React + deck.gl · MapLibre/OpenFreeMap u opcional Google Maps]
  end
  Sources --> Core --> Features --> Modeling --> P
```

## Base de datos

PostgreSQL 16 + PostGIS 3.4. El esquema se define en `backend/src/nawi/db/models.py` y se aplica
con migraciones Alembic (`uv run nawi db upgrade`).

| Esquema | Tablas | Contenido |
|---|---|---|
| `raw` | una por fuente (se crean al implementarla) | Datos tal como llegan |
| `core` | `cells`, `branches`, `competitors`, `businesses`, `portfolio_cells` | Entidades limpias sobre la grilla H3 |
| `analytics` | `cell_features`, `model_runs`, `predictions` | Variables, corridas y resultados del modelo |
| `app` | `catalog_items`, `conversations`, `visits` | Catálogo de productos y acciones; uso del asistente; visitas (siguiente etapa) |

`core.portfolio_cells` tiene una restricción `customers >= 10`: la base rechaza cualquier agregado
que describa a menos de 10 clientes.

## Pipeline

Cada unidad de trabajo es un `Step` (`pipeline/base.py`) con nombre, etapa, entradas, salidas y
dependencias. Cada fuente es un `Source` con dos métodos, `extract` (archivo → `raw`) y
`transform` (`raw` → `core`), que se convierten en dos pasos. El orden vive en
`pipeline/registry.py` y una prueba verifica que ninguna dependencia corra después de quien la usa.

Estado: implementados los pasos que usa la app: el `extract` de cada fuente, `grid`,
`build_features`, `train` y `predict`. Siguen en `pending`, a propósito:

- los `transform` de cada fuente: el cruce con las celdas se hace todo junto en `build_features`;
- `synthetic_portfolio` y `k_anonymity`: sin cartera de la Caja no hay agregados de clientes;
- `travel_time` (OSRM): hoy los minutos son línea recta × 1.35 a 20 km/h.

### Cómo implementar una fuente

1. Abre `backend/src/nawi/pipeline/sources/<fuente>.py`.
2. Si necesitas tablas en `raw`, agrégalas en `db/models.py` y crea la migración.
3. Implementa `extract` y `transform`. Deben ser **idempotentes** (correr dos veces = mismo resultado).
4. Prueba con `uv run nawi pipeline run --only <fuente>` y agrega un test.

### Reparto sugerido

| Fuente / paso | Responsable |
|---|---|
| `census`, `meta_population`, `open_buildings` | _por asignar_ |
| `sbs`, `synthetic_portfolio`, `k_anonymity` | _por asignar_ |
| `sunat`, `osm` | _por asignar_ |
| `features`, `modeling` | _por asignar_ |
| `frontend` | _por asignar_ |

## API, servicios y repositorios

| Endpoint | Qué devuelve |
|---|---|
| `GET /api/zones?inclusion_weight=0.4&max_minutes=15&branch=…&only_profitable=true&limit=` | Zonas ordenadas por prioridad + resumen (evaluadas, rentables, brecha de las mostradas); minutos medidos desde `branch` |
| `GET /api/zones/{h3}?branch=…` | Ficha: rango p10–p90, brecha, margen, acceso, competidores, explicación (SHAP) y productos y acciones del catálogo con su motivo |
| `GET /api/plan?advisors=2&days=5&max_minutes=&inclusion_weight=` | Plan semanal: qué zonas visitar y qué días |
| `GET /api/branches` | Agencias (piloto / control) |
| `POST /api/assistant` | `{message, context}` → respuesta, herramientas usadas, acciones sobre el mapa, plan y sugerencias |
| `GET /api/catalog` · `POST` · `PUT /{id}` · `DELETE /{id}` | Catálogo de productos y acciones con sus criterios y su cobertura (zonas donde aplica) |
| `POST /api/catalog/preview` | Cobertura que tendría un producto o acción antes de guardarlo |

Capas:

- **repositories/** solo leen datos. `DemoZoneRepository` usa unas pocas zonas sintéticas
  (`demo/synthetic.py`); `PostgisZoneRepository` lee la última corrida de
  `analytics.predictions` unida a `core.cells` y `analytics.cell_features`. `factory.py` elige
  PostGIS en cuanto el modelo haya escrito predicciones; el frontend no cambia.
- **services/zones.py** aplica las reglas de negocio igual para ambos: filtros,
  `priority = (1 − w)·crecimiento + w·inclusión` y `certainty` a partir del ancho p10–p90.
- **services/catalog.py**: qué productos y acciones aplican en cada zona según los criterios del
  catálogo (editable en la app), con el motivo de cada uno.
- **services/plan.py**: plan semanal (reglas simples: ~50 clientes por visita y hasta 3 visitas
  por zona, a ajustar con las tiendas piloto).
- **agent/**: `tools.py` expone 7 herramientas: `find_zones` (también busca por nombre o
  distrito y ordena por brecha, margen o certeza), `explain_zone`, `capture_plan` (datos, vía
  los mismos servicios) y `locate_branch`, `highlight_cells`, `open_zone`, `set_view` (acciones
  que el frontend aplica al mapa y a la barra lateral). `assistant._finish` garantiza el
  resaltado en el mapa (y, en modo demo, la nota de datos sintéticos) aunque el modelo lo olvide.
  `uv run nawi eval-assistant` corre 22 preguntas y verifica herramientas, acciones, cifras y
  que se mantenga en su tema (`scope.py`: rechaza pedidos fuera de tema, consejos de inversión,
  inyección de prompt y datos personales de clientes). Con `OPENAI_API_KEY` responde GPT-4o mini (`assistant.py`); sin clave,
  `demo.py` reconoce preguntas típicas (zonas a X min, "¿por qué…?", comparar, plan) y usa las
  mismas herramientas, así la demo funciona sin costo.

Cada respuesta indica `source` (`demo` | `database`) y `synthetic`.

Lo que el modelo debe escribir para que la app lo muestre: una fila en `analytics.model_runs` y,
por celda, `analytics.predictions` (p10/p50/p90, gap, annual_margin, is_profitable,
growth_score, inclusion_score y `shap` como `{feature: contribución}` con las claves de
`schemas.DriverFeature`), más `core.cells.name` y `analytics.cell_features`.

## Decisiones

| Decisión | Motivo |
|---|---|
| Un repositorio, dos proyectos (backend y frontend) | Menos coordinación; pipeline, modelos y API comparten código Python |
| Código, carpetas, base de datos y comandos en inglés; interfaz en español | Convención estándar; los usuarios finales son supervisores de agencia |
| Modelos ORM como fuente de verdad + Alembic | Los cambios de esquema quedan versionados; `nawi db check` evita olvidos |
| H3 calculado en Python, guardado como texto + polígono PostGIS | Evita instalar la extensión h3-pg en Windows |
| Docker para la base en desarrollo; una imagen (API + frontend) para publicar | En desarrollo Python y Node corren nativos, más fácil de depurar; en la nube todo vive en un solo servicio |
| Productos y acciones en un catálogo editable, no en el código | Los criterios los define la Caja; el modelo solo estima potencial y brecha |
| uv y comandos `uv run nawi …` (sin bash ni make) | Mismos comandos en Linux y Windows |
| Mapa base MapLibre + OpenFreeMap; Google Maps opcional con clave | Sin costo ni tarjeta para el equipo; Google queda listo si alguien configura la facturación |
| Herramientas de mapa del agente como "acciones" | El servidor no mueve el mapa: devuelve qué resaltar y el frontend lo hace |
| Modo demo sin claves ni base | Cualquiera del equipo puede correr el proyecto el primer día |

## Alcance

- **Núcleo (hackathon):** grilla, fuentes, variables, modelo, puntaje, SHAP, mapa, ranking y asistente.
- **Hecho además:** catálogo editable, filtros, ficha completa, fichas PDF, despliegue con Docker.
- **Extra (si hay tiempo):** OSRM (tiempos reales) y OR-Tools (reparto entre asesores).
- **Siguiente etapa:** registro de visitas (`app.visits`) para recalibrar el modelo.
