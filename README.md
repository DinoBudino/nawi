# Ñawi

**Inteligencia territorial para la captación de clientes · CAJATHON 2026 (desafío COM-01)**

Ñawi («ojo» en quechua) identifica, prioriza y explica zonas rentables de captación en
Trujillo metropolitano sobre una grilla de hexágonos H3, con un asistente de IA que trabaja sobre
el mapa.

> Los datos son **públicos y reales** (INEI Censo 2025, SBS, SUNAT, Meta, Google Open Buildings,
> OpenStreetMap) y las cifras por zona son **estimaciones del modelo**. No se usa la cartera de
> Caja Trujillo: con ella el modelo se recalibraría. Los productos y acciones sugeridos salen de
> un catálogo editable en la app, no del modelo.

## Estructura

```
nawi/
├── backend/                 Python 3.12 (uv)
│   ├── src/nawi/
│   │   ├── api/             FastAPI: app y routers (/api/health, /zones, /plan, /branches, /assistant)
│   │   ├── agent/           Asistente GPT-4o mini, herramientas y modo demo sin clave
│   │   ├── cli/             Comandos `uv run nawi …`
│   │   ├── db/              Conexión y modelos ORM (fuente de verdad del esquema)
│   │   ├── demo/            Pocas zonas sintéticas mientras no exista el modelo
│   │   ├── geo/             Grilla H3 y geometrías
│   │   ├── pipeline/        raw → core → features → modeling
│   │   │   ├── sources/     Una fuente por archivo (census, sbs, osm, …)
│   │   │   ├── core/        Grilla en la base, k-anonimato
│   │   │   ├── features/    Variables por celda
│   │   │   └── modeling/    Boosting por cuantiles (monótono), MAPIE, SHAP
│   │   ├── repositories/    Lectura de datos: PostGIS o demo, transparente para la API
│   │   ├── services/        Reglas de negocio: filtros, prioridad, plan y catálogo de productos
│   │   └── schemas.py       Modelos Pydantic compartidos
│   ├── migrations/          Migraciones Alembic
│   └── tests/               unit/ (sin base) e integration/ (con PostGIS)
├── frontend/                React + Vite + TypeScript
│   └── src/
│       ├── api/             Cliente y tipos (espejo de schemas.py), etiquetas en español
│       ├── components/      TopBar, filters/ (buscador y filtros), ranking/, map/, zone/ (ficha), assistant/
│       ├── hooks/           useZones: consulta /api/zones según los filtros
│       └── session.ts       Usuario actual (fijo en el concepto; luego autenticación)
├── infra/                   docker-compose: PostgreSQL 16 + PostGIS 3.4
├── scripts/                 start.sh (Linux/macOS) y start.ps1 (Windows): arranque en un comando
├── data/{raw,processed}     Datos locales (no se suben a GitHub)
├── notebooks/               Exploración
└── docs/                    Arquitectura y decisiones
```

Más detalle en [docs/architecture.md](docs/architecture.md). Cómo funciona el modelo, en
[docs/model-card.md](docs/model-card.md), y cómo publicarlo en la nube, en [docs/deployment.md](docs/deployment.md).

## Requisitos (Linux y Windows)

| Herramienta | Linux (CachyOS / Arch) | Windows |
|---|---|---|
| Git | `sudo pacman -S git` | `winget install Git.Git` |
| uv (Python) | `sudo pacman -S uv` | `winget install astral-sh.uv` |
| Node.js 22+ | `sudo pacman -S nodejs npm` | `winget install OpenJS.NodeJS.LTS` |
| Docker | `sudo pacman -S docker docker-compose`, `sudo systemctl enable --now docker`, `sudo usermod -aG docker $USER` y volver a iniciar sesión | `winget install Docker.DockerDesktop` (usa WSL2) |

uv descarga Python 3.12 por su cuenta; no hace falta instalarlo aparte.

## Primer arranque

### Con un solo comando

Linux, macOS, WSL o Git Bash:

```bash
./scripts/start.sh
```

Windows (PowerShell):

```powershell
.\scripts\start.ps1
# si PowerShell bloquea el script:
powershell -ExecutionPolicy Bypass -File .\scripts\start.ps1
```

Crea los `.env`, levanta PostGIS, migra, corre el pipeline **solo la primera vez**, y arranca
la API (http://localhost:8000/docs) y el frontend (http://localhost:5173). Ctrl+C detiene la API y el
frontend; la base sigue en Docker (`docker compose -f infra/docker-compose.yml down` la apaga).

| Opción (bash / PowerShell) | Efecto |
|---|---|
| `--pipeline` / `-Pipeline` | Vuelve a correr el pipeline aunque ya haya corrido |
| `--no-pipeline` / `-NoPipeline` | No corre el pipeline: usa lo que ya tenga la base (por ejemplo, un respaldo restaurado); si está vacía, la app muestra datos demo |
| `--no-db` / `-NoDb` | Sin Docker ni PostGIS: modo demo, el catálogo no guarda cambios |
| `--restore` / `-Restore` | Restaura el respaldo de la base aunque ya esté restaurado |
| `--no-restore` / `-NoRestore` | No restaura el respaldo, aunque exista |

**Con un respaldo de la base** (`data/processed/nawi-db.dump`, p. ej. en otra computadora) no hace
falta descargar ni entrenar nada: el script lo **restaura solo** la primera vez y **cada vez que el
archivo cambia** (guarda su SHA-256 como comentario de la base), y salta el pipeline. Cuando el
equipo te pase un respaldo nuevo, copia el archivo a `data/processed/` y vuelve a correr
`./scripts/start.sh`. Restaurar reemplaza el contenido de la base: lo registrado a mano en tu copia
(negocios en campo, conversaciones) se pierde. Para generar un respaldo nuevo:

```bash
docker exec nawi-db pg_dump -U nawi -Fc nawi > data/processed/nawi-db.dump
```

**Mismas cifras en todas las computadoras.** El modelo usa semilla fija y OpenStreetMap se descarga
tal como estaba en una fecha fija, pero el padrón de la SUNAT cambia a diario. Para correr el
pipeline con los datos del equipo, copia `data/raw` desde la computadora de referencia y verifica:

```bash
cd backend && uv run nawi data check   # compara data/raw con backend/src/nawi/pipeline/data_manifest.json
```

Pon `OPENAI_API_KEY` en `.env` antes de arrancar si quieres el asistente real.

### Paso a paso

Los comandos son los mismos en Linux y en Windows (PowerShell), salvo `cp` → `copy`.

```bash
git clone https://github.com/DinoBudino/nawi.git
cd nawi

# 1. Variables de entorno (pon tu OPENAI_API_KEY en .env para el asistente)
cp .env.example .env
cp frontend/.env.example frontend/.env

# 2. Base de datos: PostgreSQL + PostGIS en Docker (Docker Desktop debe estar abierto)
docker compose -f infra/docker-compose.yml --env-file .env up -d

# 3. Backend (terminal 1)
cd backend
uv sync --group ml              # incluye las librerías del modelo (scikit-learn, MAPIE, SHAP)
uv run nawi db upgrade          # crea los esquemas raw, core, analytics y app
uv run nawi pipeline run        # descarga los datos, arma las variables y entrena (ver abajo)
uv run nawi api                 # http://localhost:8000/docs

# 4. Frontend (terminal 2)
cd frontend
npm install
npm run dev                     # http://localhost:5173
```

### Qué hace `uv run nawi pipeline run`

Corre las cuatro etapas en orden. La primera vez **descarga ~900 MB** y tarda entre 10 y 30
minutos según la conexión; después reutiliza lo descargado en `data/raw/`.

| Etapa | Qué produce | Comando suelto |
|---|---|---|
| raw | Descarga y filtra a Trujillo: Censo 2025 y PNUD (distritos), Meta (población 30 m), Open Buildings (~470 MB), SBS (créditos por oficina), SUNAT (~380 MB), OpenStreetMap | `uv run nawi pipeline run raw` |
| core | Grilla H3 de Trujillo en la base | `uv run nawi pipeline run core` |
| features | Variables por celda: población, negocios, minutos a cada agencia (por calles de OSM, `osm/roads.json`), competencia | `uv run nawi pipeline run features` |
| modeling | Entrena el modelo con 196 provincias, puntúa las celdas y guarda SHAP | `uv run nawi pipeline run modeling` |

El catálogo de productos y acciones se crea solo la primera vez que se abre (tabla
`app.catalog_items`) y desde ahí se edita en la app con el botón **Catálogo**.

Sin Docker la app también funciona, pero con pocas zonas **demo** y sin guardar cambios del
catálogo.

### Comprobar que todo funciona

```bash
cd backend
uv run nawi health          # la base responde
uv run pytest -q            # ~90 pruebas
uv run nawi eval-assistant  # 32 preguntas al asistente, incluidas 7 de alcance y manipulación y 10 de roles; meta ≥ 80 % (gasta tokens de OpenAI)
cd ../frontend && npx tsc -b && npm run lint
```

### Problemas frecuentes

| Síntoma | Causa y solución |
|---|---|
| La API dice `source: demo` y hay pocas zonas | La base no está levantada o falta correr el pipeline. Abre Docker Desktop, `docker compose … up -d` y `uv run nawi pipeline run` |
| `Address already in use` en el puerto 8000 o 5173 | Quedó un proceso anterior. En Windows: `netstat -ano \| findstr :8000` y `taskkill /PID <pid> /F` |
| La página queda en blanco o no refleja un cambio | El vigilante de archivos de Vite a veces pierde cambios en Windows. Guarda de nuevo el archivo o reinicia `npm run dev` y recarga con Ctrl+Shift+R |
| El asistente responde «modo demo» | Falta `OPENAI_API_KEY` en `.env`; reinicia la API después de ponerla |
| Cambié el código del backend y no se ve | Reinicia la API (`uv run nawi api`) |

## Comandos

| Comando | Qué hace |
|---|---|
| `uv run nawi --help` | Lista todos los comandos |
| `uv run nawi health` | ¿Responde la base de datos? |
| `uv run nawi grid` | Cuenta las celdas H3 (sin base) |
| `uv run nawi db upgrade` / `downgrade -1` / `current` | Migraciones |
| `uv run nawi db revision -m "mensaje"` | Nueva migración desde `db/models.py` |
| `uv run nawi db check` | Falla si hay cambios en modelos sin migración |
| `uv run nawi pipeline list` | Pasos del pipeline, en orden, con sus tablas |
| `uv run nawi pipeline run [raw\|core\|features\|modeling]` | Corre una etapa (o todas) |
| `uv run nawi pipeline run --only sbs` | Corre solo una fuente o paso |
| `uv run nawi pipeline run --dry-run` | Calcula sin escribir |
| `uv run nawi seed users` | Usuarios demo de la sede 2 (contraseña: `DEMO_PASSWORD` de `.env`) |
| `uv run nawi seed portfolio [--as-of AAAA-MM-DD]` | Cartera, RCC, asignaciones y 2 semanas de gestiones **sintéticas** (borra las gestiones registradas) |
| `uv run nawi businesses locate` | Ubica los negocios SUNAT con OpenStreetMap (gratis) y carga `core.business_registry` |
| `uv run nawi businesses locate --google-max N` | Además, simula cuántos pedidos haría a Google para lo que OSM no ubicó; **no envía nada** |
| `uv run nawi eval-assistant [--repeat 3] [--demo]` | 32 preguntas al asistente (7 de alcance y manipulación, 10 de roles); meta ≥ 80 % (usa `OPENAI_API_KEY`) |
| `uv run pytest` | Pruebas (las de base se saltan si no hay PostGIS) |
| `uv run ruff check . && uv run ruff format .` | Estilo |
| `uv sync --group ml` | Instala las librerías de modelado y Jupyter |

## Perfiles del piloto (sede 2)

La app pide iniciar sesión. Tras restaurar el respaldo o correr `nawi seed users` y `nawi seed
portfolio`, hay tres perfiles de prueba; la contraseña de todos es `DEMO_PASSWORD` de `.env`:

| Usuario | Perfil | Ve |
|---|---|---|
| `asesor.institucional1` | Asesor de negocios (Sede Institucional) | Mi cartera, Mi avance, Mis zonas |
| `lider.institucional` | Líder administrador | Mapa (asigna zonas, agrupa por sector o distrito), Gestión de asesores, Avance del equipo, Cartera, Criterios |
| `jefe.zonal` | Jefe zonal (7 tiendas de la sede 2) | Mapa (agrupa por sector o distrito), Avance por tienda, Potenciales, Criterios |

Hay más asesores (`asesor.institucional2`…`6`, dos por tienda) y un líder por tienda (`lider.larco`,
`lider.hermelinda`, `lider.peru`, `lider.esperanza`, `lider.capricornio`, `lider.milagro`).
La cartera (104 créditos), el RCC (≈ 3 000 personas) y los nombres, DNI y teléfonos son **sintéticos**.
El backend aplica los mismos permisos que la interfaz (403 o 404 fuera del alcance del perfil).

**Negocios formales de una zona.** En la ficha, «Negocios · Ver detalle» lista los contribuyentes
activos de la SUNAT ubicados en la zona, con dirección, dueño (solo personas naturales, RUC 10),
un minimapa y descarga CSV. La ubicación sale de la dirección escrita cruzada con calles,
urbanizaciones y lugares con nombre (colegios, mercados, parques) de OpenStreetMap: ≈ 86,3 % de
35 890 negocios ubicados, sin costo. 94 quedan en la puerta exacta porque su nombre coincide con
un negocio de OpenStreetMap a menos de 300 m: igual, o una forma corta con una palabra poco común
en el padrón («GRUPO OTIPLAST E.I.R.L.» ~ «Otiplast»; un apellido o «ferretería» no bastan).

- **Negocios sin ubicar.** La ficha dice cuántos negocios del distrito no se pudieron ubicar
  (pueden estar en esa zona o en otra del distrito) y «Ver lista» los muestra con buscador y CSV.

- **Urbanizaciones que faltan.** `backend/src/nawi/geocode/urbanizaciones_manual.csv` lista las 100
  urbanizaciones sin ubicar con más negocios (≈ 1 270 negocios). Basta llenar `lat`, `lng` y
  `fuente` de una fila (el centro de la urbanización, tomado de cualquier mapa) y correr
  `uv run nawi businesses locate` y luego `uv run nawi pipeline run features` y `modeling`.
- **Registro en campo.** Asesores y líderes registran en «Ver detalle» los negocios informales que
  encuentran y el dueño de negocios formales (la SUNAT solo lo publica para RUC 10). Quedan en
  `app.field_businesses`, salen en la ficha, el minimapa y el CSV, y no cambian el modelo.

## Claves

- `SESSION_SECRET` y `DEMO_PASSWORD` (en `.env`): firma de la sesión y contraseña de los usuarios
  demo. Genera un secreto largo y aleatorio; sin él, las sesiones se pierden al reiniciar la API.
- `OPENAI_API_KEY` (en `.env`): sin ella, el asistente responde en **modo demo**.
- `GOOGLE_GEOCODING_API_KEY` (opcional, en `.env`): solo la usa `nawi businesses locate` para lo que
  OSM no ubicó, y **solo** con `--google-max N --confirm`. Tope duro de 5 000 pedidos al mes
  (contador en `data/processed/geocode_usage.json`) y caché en `data/processed/geocode_cache.parquet`.
  La app nunca llama a Geocoding. Pon además un límite diario en la consola de Google Cloud.
- Mapa base: por defecto **MapLibre + OpenFreeMap** (datos de OpenStreetMap), gratis y sin clave.
- Opcional: con `VITE_GOOGLE_MAPS_API_KEY` y `VITE_GOOGLE_MAPS_MAP_ID` en `frontend/.env` se usa
  Google Maps en su lugar (requiere cuenta de facturación en Google Cloud). Restringe la clave por
  referente HTTP.
- Nunca subas archivos `.env`.

## Forma de trabajo

- Código, tablas, comandos, commits y ramas en **inglés**; textos de la interfaz en **español**.
- Una rama por tarea (`feat/sbs-source`, `fix/grid-outline`) y pull request hacia `main`.
- Commits con [Conventional Commits](https://www.conventionalcommits.org/): `feat(pipeline): extract SBS offices`.
- Cambios de esquema en `db/models.py` + migración (`uv run nawi db revision -m "…"`), revisada a mano.
- Nunca agregados con menos de 10 clientes, ni datos de `data/` ni archivos `.env` en el repo.
