# Día 1 — Infraestructura Avanzada en GCP

## 1. Resumen y Diagrama de Flujo

Arquitectura event-driven para extracción automática de metadatos en Google Cloud Platform: al cargarse un objeto en el bucket de Cloud Storage, Eventarc captura el evento de finalización y lo envía mediante autenticación IAM (OIDC) hacia la Cloud Function 2da Gen (`process_gcs_event`), la cual valida los atributos del archivo y emite logs estructurados en JSON directamente hacia Cloud Logging.

```mermaid
flowchart LR
    U["Cliente / Uploader"] -->|"Carga de objeto"| B["Bucket: gcp-dia1-storage-israel-2026 (us-central1)"]
    B -->|"google.cloud.storage.object.v1.finalized"| E["Eventarc (Auth IAM OIDC)"]
    E -->|"SA: worker / roles/run.invoker"| CF["Cloud Function 2da Gen: gcs-metadata-extractor (process_gcs_event)"]
    CF -->|"stdout / stderr"| CL["Cloud Logging (jsonPayload)"]
    B -->|"Lifecycle Policy"| LC["30 días: Nearline | 90 días: Eliminación"]
```

---

## 2. Desglose de Cuentas de Servicio y Permisos

| Cuenta de Servicio | Alcance | Roles | Función |
| :--- | :--- | :--- | :--- |
| `israel-ibarra-worker-gsp@gcp-dia-1-infraestructura-av.iam.gserviceaccount.com` | Proyecto, Bucket y Cloud Run | `roles/logging.logWriter`, `roles/storage.objectViewer`, `roles/eventarc.eventReceiver`, `roles/run.invoker` | Ejecución de la Cloud Function, recepción de eventos Eventarc y escritura de logs. |
| `israel-ibarra-uploader-gcp@gcp-dia-1-infraestructura-av.iam.gserviceaccount.com` | Solo Bucket (recurso) | `roles/storage.objectCreator` | Carga exclusiva de objetos sin lectura ni borrado. |

> **Nota de seguridad:** Ninguna de las cuentas de servicio cuenta con claves JSON exportadas (`No hay claves`). Cloud Build utiliza temporalmente `roles/run.builder` únicamente en tiempo de compilación.

![Cuentas de servicio e IAM](docs/screenshots/01_iam_cuentas_servicio.png)

---

## 3. Configuración Paso a Paso

- **Proyecto:** `gcp-dia-1-infraestructura-av`
  - **APIs habilitadas:** Cloud Storage, Cloud Run/Functions, Eventarc, Cloud Build, Artifact Registry y Cloud Logging.
- **Cloud Storage:**
  - Bucket `gcp-dia1-storage-israel-2026` en región `us-central1`, clase `Standard`.
  - Control de acceso uniforme y prevención de acceso público activados.
  - Reglas de ciclo de vida: transición a clase `Nearline` a los `30` días y eliminación automática a los `90` días.

![Reglas de ciclo de vida del bucket](docs/screenshots/02_bucket_permisos_lifecycle.png)

- **Cloud Function (2da Gen):**
  - Servicio `gcs-metadata-extractor` (revisión `00002-7lx`), runtime Python, `1` CPU, `512 MiB` de memoria, entrypoint `process_gcs_event`.
  - Trigger Eventarc configurado para el evento `google.cloud.storage.object.v1.finalized`.
  - Invocación protegida con autenticación requerida vía IAM.

![Configuración de Cloud Function](docs/screenshots/03_cloud_function_config.png)

---

## 4. Decisiones Técnicas en `main.py`

- **Separación de responsabilidades en 3 componentes:** `StructuredLogger` (formateo y emisión de logs), `extract_file_metadata` (validación y normalización de payload) y `process_gcs_event` (entrypoint de CloudEvent).
- **Logs estructurados en una sola línea JSON:** Escritos hacia `stdout` o `stderr` para que Cloud Logging indexe automáticamente `severity` y `jsonPayload`.
- **Validación defensiva:** Conversión explícita de `size` (que GCS envía como string en el evento) a `int`, diferenciando errores de validación de entrada (`WARNING`) frente a fallos inesperados (`ERROR`).

---

## 5. Troubleshooting, Verificación en Vivo y Pruebas Unitarias

### Troubleshooting (`403 Forbidden`)

Al habilitar la autenticación IAM requerida en el servicio Cloud Run subyacente, Eventarc falló inicialmente con código `403` (`The IAM principal lacks {run.routes.invoke} permission`). Se resolvió asignando el rol `roles/run.invoker` a la cuenta `israel-ibarra-worker-gsp@gcp-dia-1-infraestructura-av.iam.gserviceaccount.com` únicamente a nivel del servicio `gcs-metadata-extractor`.

![Error 403 inicial en Cloud Logging](docs/screenshots/04_error_403_troubleshooting.png)

### Verificación en Vivo

Se cargó el archivo `CDMX_prueba.jpg` (`972.3 KB`) en el bucket, obteniendo respuesta `POST 200` en `7 ms` y generando el registro estructurado con `severity: INFO` y `jsonPayload.metadata` en Cloud Logging.

![Logs estructurados y POST 200](docs/screenshots/05_logs_post_200_json.png)

### Pruebas Unitarias Locales (`test_main.py`)

Suite de 5 pruebas con `pytest` cubriendo el flujo exitoso y el manejo de errores (`ValueError` por campos obligatorios faltantes y tamaño inválido). `pytest` se instala únicamente en el entorno virtual local `.venv` (fuera de `requirements.txt` para no incluir dependencias de testing en el despliegue).

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install pytest
pytest -v
```

Resultado esperado: `5 passed in 0.32s`.

![Ejecución de pruebas unitarias con pytest](docs/screenshots/06_pruebas_unitarias_ok.png)
