# Día 1 — Infraestructura Avanzada en GCP

## 1. Resumen y Flujo General

Esta solución implementa una arquitectura basada en eventos (*event-driven*) en Google Cloud Platform para extraer automáticamente los metadatos de cualquier archivo que se suba a la nube.

Cuando alguien carga un archivo en el bucket privado de Cloud Storage, Eventarc detecta que la carga terminó y dispara de forma segura (mediante autenticación IAM) la Cloud Function `gcs-metadata-extractor`. La función valida los datos del archivo y guarda un registro ordenado en formato JSON dentro de Cloud Logging.

```mermaid
flowchart LR
    U["Cliente / Cuenta Uploader"] -->|"1. Sube un archivo"| B["Bucket: gcp-dia1-storage-israel-2026 (us-central1)"]
    B -->|"2. Emite evento: object.v1.finalized"| E["Eventarc (Autenticación IAM)"]
    E -->|"3. Invoca con permiso run.invoker"| CF["Cloud Function 2da Gen: gcs-metadata-extractor"]
    CF -->|"4. Escribe JSON en stdout / stderr"| CL["Cloud Logging (jsonPayload)"]
    B -->|"Reglas de ciclo de vida"| LC["30 días: Nearline | 90 días: Eliminación"]
```

---

## 2. Desglose de Cuentas de Servicio y Permisos (IAM)

Para no usar la cuenta predeterminada de Google Cloud (que tiene permisos de más sobre todo el proyecto), se separaron las tareas en dos cuentas de servicio aplicando el principio de privilegios mínimos: cada cuenta solo puede hacer exactamente lo que le corresponde.

| Cuenta de Servicio | Alcance | Roles Asignados | Qué hace |
| :--- | :--- | :--- | :--- |
| `israel-ibarra-worker-gsp@gcp-dia-1-infraestructura-av.iam.gserviceaccount.com` | Proyecto, Bucket y Cloud Run | `roles/logging.logWriter`, `roles/storage.objectViewer`, `roles/eventarc.eventReceiver`, `roles/run.invoker` | Ejecuta la Cloud Function, recibe los avisos de Eventarc, lee metadatos del bucket y escribe registros en Cloud Logging. |
| `israel-ibarra-uploader-gcp@gcp-dia-1-infraestructura-av.iam.gserviceaccount.com` | Exclusivamente el Bucket | `roles/storage.objectCreator` | Solo puede subir archivos al bucket; no tiene permiso para leer, modificar ni borrar nada. |

### Diagrama de Separación de Permisos

```mermaid
flowchart TD
    UP["Cuenta Uploader (israel-ibarra-uploader-gcp)"] -->|"Solo subir archivos (objectCreator)"| B["Bucket: gcp-dia1-storage-israel-2026"]
    WK["Cuenta Worker (israel-ibarra-worker-gsp)"] -->|"Solo lectura (objectViewer)"| B
    WK -->|"Recibe eventos (eventReceiver)"| EV["Eventarc"]
    WK -->|"Invoca la función (run.invoker)"| CF["Cloud Function: gcs-metadata-extractor"]
    WK -->|"Guarda registros (logWriter)"| CL["Cloud Logging"]
```

> **Nota de seguridad:** Ninguna de las cuentas tiene claves JSON descargadas (`No hay claves`), evitando riesgos de filtración de credenciales. Al desplegar el código, Cloud Build utiliza temporalmente `roles/run.builder` únicamente durante la compilación.

![Cuentas de servicio e IAM](docs/screenshots/01_iam_cuentas_servicio.png)

---

## 3. Configuración Paso a Paso

- **Proyecto:** `gcp-dia-1-infraestructura-av`
  - **APIs habilitadas:** Cloud Storage, Cloud Run/Functions, Eventarc, Cloud Build, Artifact Registry y Cloud Logging.
- **Almacenamiento (Cloud Storage):**
  - Bucket `gcp-dia1-storage-israel-2026` en la región `us-central1`, clase `Standard`.
  - **Seguridad:** Control de acceso uniforme activado y acceso público bloqueado por completo.
  - **Reglas de ciclo de vida (lifecycle policy):** Para optimizar costos, los archivos pasan automáticamente a clase `Nearline` (almacenamiento más económico) a los `30` días y se eliminan automáticamente a los `90` días.

![Reglas de ciclo de vida del bucket](docs/screenshots/02_bucket_permisos_lifecycle.png)

- **Función Serverless (Cloud Function 2da Gen):**
  - Servicio `gcs-metadata-extractor` (revisión `00002-7lx`), entorno Python, `1` CPU, `512 MiB` de memoria y función principal (*entrypoint*) `process_gcs_event`.
  - **Activador (trigger):** Eventarc escuchando el evento `google.cloud.storage.object.v1.finalized` (se dispara en cuanto un archivo termina de subirse).
  - **Acceso restringido:** Requiere autenticación IAM obligatoria (no acepta peticiones públicas sin permiso).

![Configuración de Cloud Function](docs/screenshots/03_cloud_function_config.png)

---

## 4. Cómo está estructurado el código (`main.py`)

El código se diseñó de forma modular para que sea fácil de leer, mantener y probar sin depender de la nube:

- **Separación en 3 piezas:**
  - `StructuredLogger`: formatea y envía cada registro en formato JSON.
  - `extract_file_metadata`: valida que los datos del archivo estén completos y los devuelve limpios.
  - `process_gcs_event`: recibe el evento de Cloud Storage y coordina las dos piezas anteriores.
- **Registros estructurados en una sola línea JSON:** Al imprimir cada registro en una sola línea hacia la salida estándar (`stdout`) o de errores (`stderr`), Cloud Logging reconoce automáticamente el nivel de gravedad (`severity`) y cada campo dentro de `jsonPayload`, facilitando las búsquedas y filtros.
- **Validación de datos (validación defensiva):** Cloud Storage envía el tamaño del archivo (`size`) como texto; la función lo convierte a número entero (`int`), revisa que existan `name` y `bucket`, y separa los errores por datos incompletos (`WARNING`) de los fallos inesperados (`ERROR`).

---

## 5. Resolución de Problemas, Pruebas en Vivo y Pruebas Unitarias

### Resolución de Problemas (Troubleshooting — Error `403 Forbidden`)

Al activar la autenticación obligatoria en la Cloud Function, la primera carga de prueba falló con un error `403` (`The IAM principal lacks {run.routes.invoke} permission`). Esto ocurrió porque, aunque la cuenta `worker` recibía el evento de Eventarc, todavía no tenía permiso explícito para invocar el servicio de Cloud Run.

**Solución:** Se asignó el rol `roles/run.invoker` a `israel-ibarra-worker-gsp@gcp-dia-1-infraestructura-av.iam.gserviceaccount.com` únicamente sobre el servicio `gcs-metadata-extractor`, manteniendo el principio de privilegios mínimos.

![Error 403 inicial en Cloud Logging](docs/screenshots/04_error_403_troubleshooting.png)

### Verificación en Vivo (Cloud Logging)

Tras corregir el permiso, se subió el archivo de prueba `CDMX_prueba.jpg` (`972.3 KB`) al bucket. La función respondió con `POST 200` en `7 ms` y guardó los metadatos estructurados (`severity: INFO` y `jsonPayload.metadata`) en Cloud Logging.

![Logs estructurados y POST 200](docs/screenshots/05_logs_post_200_json.png)

### Pruebas Unitarias Locales (`test_main.py`)

Se crearon 5 pruebas unitarias ejecutadas con `pytest` para verificar el código de forma local sin tener que desplegar a GCP en cada cambio. Cubren tanto el flujo exitoso (*happy path*) como casos de error (`ValueError` cuando faltan campos obligatorios o el tamaño no es numérico).

`pytest` se instala únicamente dentro del entorno virtual local (`.venv`) y se deja fuera de `requirements.txt` para no cargar dependencias innecesarias en el entorno de producción.

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install pytest
pytest -v
```

Resultado obtenido: `5 passed in 0.32s`.

![Ejecución de pruebas unitarias con pytest](docs/screenshots/06_pruebas_unitarias_ok.png)
