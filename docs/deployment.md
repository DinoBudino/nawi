# Desplegar Ñawi en la nube

Guía para publicar Ñawi en un enlace al que el jurado pueda entrar sin tu laptop. Hay dos
caminos:

- **Railway** (pasos 1 a 5): servicio administrado, ~US$ 5 al mes; se apaga después del evento.
- **Dokploy** (sección «Desplegar en Dokploy»): en tu propio servidor (VPS), con HTTPS automático.

Al final hay notas para otras opciones.

## Cómo queda

```
Navegador ──contraseña──▶  Servicio «nawi» (Dockerfile)          ──▶  Servicio «postgis»
                           API FastAPI + frontend compilado            PostgreSQL + PostGIS
                           un solo enlace: https://….up.railway.app    restaurado desde nawi-db.dump
```

- El **Dockerfile** de la raíz compila el frontend y lo sirve desde la API.
- La **base** se carga con el respaldo `data/processed/nawi-db.dump`. En la nube no se corre el
  pipeline ni se entrena el modelo: las predicciones ya están dentro del respaldo.

## Antes de empezar

- [ ] El código que quieres publicar está en GitHub (la rama fusionada en `main`, o la rama del PR).
- [ ] Un respaldo reciente de la base en tu PC. Si cambiaste algo, genéralo de nuevo:
  ```bash
  docker exec nawi-db pg_dump -U nawi -Fc nawi > data/processed/nawi-db.dump
  ```
- [ ] **Límite de gasto en OpenAI** (platform.openai.com → Settings → Limits). Cualquiera con la
  contraseña puede usar el asistente; el límite evita sorpresas.
- [ ] Docker Desktop abierto en tu PC (lo usas para restaurar el respaldo en la nube con Railway).

## Paso 1 · Crear el proyecto en Railway

1. Entra a <https://railway.com> e inicia sesión con tu cuenta de GitHub.
2. **New Project → Deploy from GitHub repo → `DinoBudino/nawi`.**
   - Si no aparece el repo, Railway pedirá instalar su app de GitHub en ese repositorio. Como el
     dueño es `DinoBudino`, puede que tenga que aprobarlo él.
3. Railway detecta el `Dockerfile` y empieza a construir. **La primera vez fallará al arrancar**
   porque aún no hay base de datos: es normal, sigue con el paso 2.
4. En el servicio → **Settings → Source**, elige la rama a publicar (`main` cuando esté fusionada).

## Paso 2 · Crear la base de datos con PostGIS

Ñawi necesita **PostGIS** (el PostgreSQL normal de Railway no lo trae).

1. En el proyecto: **+ New → Docker Image → `postgis/postgis:16-3.4`.** Llámalo `postgis`.
2. En ese servicio → **Variables**, agrega (usa una contraseña larga propia):
   ```
   POSTGRES_USER=nawi
   POSTGRES_PASSWORD=<una-contraseña-larga>
   POSTGRES_DB=nawi
   PGDATA=/var/lib/postgresql/data/pgdata
   ```
3. **Settings → Volumes → Add volume**, montado en `/var/lib/postgresql/data`. Sin volumen, los
   datos se pierden en cada reinicio.
4. **Settings → Networking → TCP Proxy** en el puerto `5432`. Railway te da una dirección pública
   como `xxxx.proxy.rlwy.net:12345`; la usarás solo para restaurar el respaldo desde tu PC.

## Paso 3 · Restaurar el respaldo en la nube

Desde la carpeta `nawi/` de tu PC (cambia la contraseña y la dirección del TCP Proxy):

```bash
docker run --rm -v "${PWD}/data/processed:/dump" postgis/postgis:16-3.4 \
  pg_restore --no-owner --no-privileges --clean --if-exists \
  -d "postgresql://nawi:<contraseña>@xxxx.proxy.rlwy.net:12345/nawi" /dump/nawi-db.dump
```

- En PowerShell, cambia las `\` del final de línea por `` ` `` o escribe todo en una sola línea.
- Avisos como «schema … does not exist» la primera vez son normales (por `--clean`).
- Comprueba que cargó:
  ```bash
  docker run --rm postgis/postgis:16-3.4 psql "postgresql://nawi:<contraseña>@xxxx.proxy.rlwy.net:12345/nawi" -c "select count(*), count(*) filter (where is_profitable) from analytics.predictions where run_id = (select max(id) from analytics.model_runs)"
  ```
  Debe dar **367** zonas y **143** rentables (la tabla guarda también corridas anteriores; la
  consulta mira solo la última, que es la que usa la app).

## Paso 4 · Configurar la app

En el servicio `nawi` → **Variables**:

| Variable | Valor | Para qué |
|---|---|---|
| `DATABASE_URL` | `postgresql://nawi:<contraseña>@postgis.railway.internal:5432/nawi` | Conexión interna a la base (no usa el TCP Proxy) |
| `OPENAI_API_KEY` | tu clave | El asistente; sin ella responde en modo demo |
| `OPENAI_MODEL` | `gpt-4o-mini` | |
| `APP_PASSWORD` | una contraseña para el jurado | Toda la app la pide (usuario `nawi`) |
| `CATALOG_READ_ONLY` | `false` | Con `false` el líder edita los criterios; `true` los deja en solo lectura |

**Google Maps (opcional).** Sin esto se usa el mapa gratuito OpenFreeMap. Para usar Google Maps
agrega también `VITE_GOOGLE_MAPS_API_KEY` y `VITE_GOOGLE_MAPS_MAP_ID` (ver
[Google Maps en la nube](#google-maps-en-la-nube)). Es un dato de *construcción*: hay que
redesplegar después de cambiarlo.

Luego:

1. **Settings → Networking → Generate Domain.** Te da el enlace público
   (`https://nawi-production-xxxx.up.railway.app`).
2. **Settings → Deploy → Healthcheck Path:** `/api/health`.
3. **Deployments → Redeploy** para que tome las variables.

## Paso 5 · Probar

1. Abre el enlace: el navegador pide usuario y contraseña → `nawi` y tu `APP_PASSWORD`.
2. Revisa que haya **143 zonas rentables** y que el contador superior coincida con tu PC.
3. Haz una pregunta al asistente: debe responder con IA, no «modo demo».
4. Abre el catálogo: debe decir «Versión de demostración: el catálogo se puede ver, pero no
   modificar».

Para el jurado comparte el enlace, el usuario `nawi` y la contraseña.

## Actualizar o apagar

- **Cambios de código:** cada push a la rama elegida se despliega solo.
- **Cambios de datos** (reentrenar, editar el catálogo en tu PC): genera un respaldo nuevo y repite
  el paso 3.
- **Después del evento:** borra el proyecto en Railway (Settings → Danger) y desactiva el TCP
  Proxy si no lo borras, para no dejar la base expuesta.

## Desplegar en Dokploy (servidor propio)

[Dokploy](https://dokploy.com) es un panel autoalojado para desplegar contenedores en tu propio
VPS (Hetzner, DigitalOcean, Contabo…). Usa el mismo `Dockerfile` y el mismo respaldo.

### Requisitos del servidor

- Dokploy instalado (`curl -sSL https://dokploy.com/install.sh | sh`) y acceso a su panel.
- **Al menos 2 GB de RAM** para construir la imagen (compila el frontend e instala las librerías
  de Python). Con 1 GB la construcción puede fallar por falta de memoria: agrega swap
  (`fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile`).
- Un dominio o subdominio (p. ej. `nawi.tudominio.com`) con un registro **A** apuntando a la IP
  del servidor, para el HTTPS.

### D1 · Crear el proyecto

En el panel: **Projects → Create Project** → `nawi`.

### D2 · Base de datos con PostGIS

Ñawi necesita **PostGIS**, no el PostgreSQL normal.

1. En el proyecto: **Create Service → Database → PostgreSQL.**
2. Completa nombre `nawi-db`, base `nawi`, usuario `nawi` y una contraseña larga.
3. En **Docker Image** escribe `postgis/postgis:16-3.4` (en lugar de `postgres:…`).
4. **Deploy.** Dokploy crea el volumen persistente de los datos automáticamente; revísalo en
   **Advanced → Volumes** (montado en `/var/lib/postgresql/data`).
5. En la pestaña **General** anota el **Internal Host** (algo como `nawi-nawidb-abc123`): es el
   nombre con el que la app llega a la base dentro de la red de Dokploy.

### D3 · Restaurar el respaldo (una sola vez)

Copia el respaldo de tu PC al servidor y cárgalo dentro del contenedor de la base:

```bash
# En tu PC, desde la carpeta nawi/
scp data/processed/nawi-db.dump usuario@IP-del-servidor:/tmp/nawi-db.dump

# En el servidor (por SSH)
docker ps --format '{{.Names}}' | grep nawidb        # nombre real del contenedor de la base
docker exec -i <contenedor-de-la-base> pg_restore -U nawi -d nawi   --no-owner --no-privileges --clean --if-exists < /tmp/nawi-db.dump
docker exec <contenedor-de-la-base> psql -U nawi -d nawi -c "select count(*), count(*) filter (where is_profitable) from analytics.predictions where run_id = (select max(id) from analytics.model_runs)"
rm /tmp/nawi-db.dump
```

Debe dar **367** zonas y **143** rentables. Alternativa sin SSH: en la base, **External Port** (p. ej.
`5433`), restaurar desde tu PC con el `docker run … pg_restore` del paso 3 de Railway usando
`postgresql://nawi:<contraseña>@IP-del-servidor:5433/nawi`, y **quitar el puerto externo** al
terminar.

### D4 · La aplicación

1. **Create Service → Application** → `nawi-app`.
2. **Provider: GitHub** → repositorio `DinoBudino/nawi` y la rama a publicar (`main` cuando esté
   fusionada). Si es la primera vez, Dokploy pedirá conectar su GitHub App; como el dueño del repo
   es `DinoBudino`, puede que tenga que aprobarlo él.
3. **Build Type: Dockerfile**, ruta `Dockerfile`, contexto `.` (la raíz del repo).
4. **Environment:**

   | Variable | Valor |
   |---|---|
   | `DATABASE_URL` | `postgresql://nawi:<contraseña>@<Internal Host de D2>:5432/nawi` |
   | `OPENAI_API_KEY` | tu clave |
   | `OPENAI_MODEL` | `gpt-4o-mini` |
   | `APP_PASSWORD` | contraseña para el jurado (usuario `nawi`) |
   | `CATALOG_READ_ONLY` | `false` (con `true` nadie puede guardar criterios) |
   | `STATIC_DIR` | `/app/frontend/dist` (ya viene en la imagen; ponerlo no hace daño) |

5. **Google Maps (opcional):** en **Environment → Build-time Arguments** (no en las variables
   normales) agrega `VITE_GOOGLE_MAPS_API_KEY` y `VITE_GOOGLE_MAPS_MAP_ID`. Ver
   [Google Maps en la nube](#google-maps-en-la-nube).
6. **Deploy.** La primera construcción tarda varios minutos; míralo en **Deployments → Logs**.
   Al arrancar corre las migraciones (no tocan los datos restaurados) y escucha en el puerto
   **8000**.

### D5 · Dominio con HTTPS

1. En la aplicación → **Domains → Add Domain.**
2. **Host:** `nawi.tudominio.com` · **Container Port:** `8000` · **HTTPS:** activado ·
   **Certificate:** Let's Encrypt.
3. Dokploy (con Traefik) obtiene el certificado solo; tarda un par de minutos la primera vez.
   Si falla, revisa que el registro A del dominio ya apunte a la IP del servidor.

### D6 · Probar

Igual que el paso 5 de Railway: el enlace pide usuario `nawi` y la contraseña, hay **143 zonas
rentables**, el asistente responde con IA y el líder puede guardar un criterio (Criterios → Guardar criterio).

**Actualizar:** activa **Auto Deploy** en la aplicación para que cada push a la rama se despliegue,
o pulsa **Deploy** a mano. Para datos nuevos, repite D3 con un respaldo nuevo.

## Probar la imagen en tu PC (opcional)

```bash
docker build -t nawi .
docker run --rm -p 8080:8000 \
  -e DATABASE_URL=postgresql://nawi:nawi_local@host.docker.internal:5432/nawi \
  -e APP_PASSWORD=prueba123 nawi
# http://localhost:8080 · usuario nawi · contraseña prueba123
```

## Google Maps en la nube

El mapa usa Google Maps solo si hay **clave y Map ID**; si no, usa OpenFreeMap (gratis). Vite
incrusta ambos valores al **construir** la imagen, por eso van como argumentos de construcción
(`ARG` en el `Dockerfile`) y no como variables de ejecución. Si los pones solo en las variables
normales del servicio, el mapa seguirá siendo el gratuito.

1. Crea la clave y el Map ID vectorial como en el [README](../README.md#claves).
2. En la clave, restricción por **referentes HTTP** con el dominio final
   (`https://nawi.tudominio.com/*`) y solo la API *Maps JavaScript API*. La clave queda visible
   en el navegador: esa restricción es lo que la protege.
3. Pásalos como argumentos de construcción (Railway los toma de las variables del servicio;
   en Dokploy, **Build-time Arguments**) y redespliega.

Probarlo en tu PC:

```bash
docker build -t nawi \
  --build-arg VITE_GOOGLE_MAPS_API_KEY=AIza... \
  --build-arg VITE_GOOGLE_MAPS_MAP_ID=tu_map_id .
```

## Otras opciones

| Opción | Base | App | Nota |
|---|---|---|---|
| Railway (esta guía) | PostGIS en Docker | Dockerfile | Todo en un lugar; ~US$ 5/mes |
| Dokploy (esta guía) | PostGIS (imagen propia) | Dockerfile | En tu VPS; HTTPS automático; servidor de 2 GB o más |
| Render + Neon | Neon (activar `CREATE EXTENSION postgis`) | Render, Dockerfile | El plan gratis de Render **se duerme**: la primera carga tarda 30–50 s. Mal para una demo en vivo |
| Fly.io | Fly Postgres + PostGIS | Dockerfile | Más configuración por línea de comandos |

En cualquier opción, la app necesita las mismas variables del paso 4 y la base se restaura igual
que en el paso 3.

## Seguridad

- La contraseña es una sola para todos (no hay usuarios). Basta para una demo; para un uso real
  hace falta inicio de sesión con usuarios.
- No subas el `.env` ni pongas claves en el código: van solo en las variables de Railway.
- El enlace con contraseña no expone datos personales: Ñawi solo maneja agregados por zona.
