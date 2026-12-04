import json
import sys
from typing import Any, Dict
import functions_framework
from cloudevents.http import CloudEvent


class StructuredLogger:
    # Emite JSON en stdout/stderr para que Cloud Logging indexe severity y payload
    @staticmethod
    def log(severity: str, message: str, **kwargs: Any) -> None:
        entry: Dict[str, Any] = {
            "severity": severity.upper(),
            "message": message,
            **kwargs,
        }
        stream = sys.stderr if severity.upper() in ("ERROR", "CRITICAL") else sys.stdout
        print(json.dumps(entry, default=str), file=stream, flush=True)


def extract_file_metadata(event_data: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(event_data, dict):
        raise ValueError("Payload inválido: se esperaba un diccionario.")

    file_name = event_data.get("name")
    bucket_name = event_data.get("bucket")

    if not file_name or not bucket_name:
        raise ValueError(f"Faltan campos obligatorios (name={file_name}, bucket={bucket_name}).")

    # GCS envía 'size' como string en el evento CloudEvent
    raw_size = event_data.get("size", 0)
    try:
        size_bytes = int(raw_size)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Tamaño de archivo inválido: {raw_size}") from exc

    return {
        "file_name": file_name,
        "bucket": bucket_name,
        "size_bytes": size_bytes,
        "content_type": event_data.get("contentType", "application/octet-stream"),
        "time_created": event_data.get("timeCreated"),
        "generation": event_data.get("generation"),
    }


@functions_framework.cloud_event
def process_gcs_event(cloud_event: CloudEvent) -> Dict[str, Any]:
    event_id = cloud_event.get("id", "unknown-id")
    StructuredLogger.log("INFO", "Evento GCS recibido", event_id=event_id)

    try:
        metadata = extract_file_metadata(cloud_event.data)
        StructuredLogger.log(
            "INFO",
            "Metadatos extraídos correctamente",
            event_id=event_id,
            metadata=metadata,
        )
        return {"status": "success", "metadata": metadata}

    except ValueError as val_err:
        StructuredLogger.log("WARNING", "Error de validación", event_id=event_id, error=str(val_err))
        raise

    except Exception as exc:
        StructuredLogger.log(
            "ERROR",
            "Error inesperado procesando evento",
            event_id=event_id,
            error=str(exc),
            error_type=type(exc).__name__,
        )
        raise