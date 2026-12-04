import unittest
from cloudevents.http import CloudEvent
from main import extract_file_metadata, process_gcs_event


class TestGcsMetadataExtractor(unittest.TestCase):
    def test_extract_metadata_success(self):
        payload = {
            "name": "CDMX_prueba.jpg",
            "bucket": "gcp-dia1-storage-israel-2026",
            "size": "972278",
            "contentType": "image/jpeg",
            "timeCreated": "2026-12-04T21:06:19.815Z",
            "generation": "1796418379805447",
        }
        result = extract_file_metadata(payload)
        self.assertEqual(result["file_name"], "CDMX_prueba.jpg")
        self.assertEqual(result["size_bytes"], 972278)
        self.assertEqual(result["content_type"], "image/jpeg")

    def test_extract_metadata_missing_required_fields(self):
        with self.assertRaises(ValueError):
            extract_file_metadata({"bucket": "gcp-dia1-storage-israel-2026"})

    def test_extract_metadata_invalid_size(self):
        payload = {
            "name": "archivo.txt",
            "bucket": "gcp-dia1-storage-israel-2026",
            "size": "no-es-numero",
        }
        with self.assertRaises(ValueError):
            extract_file_metadata(payload)

    def test_process_gcs_event_success(self):
        attributes = {
            "type": "google.cloud.storage.object.v1.finalized",
            "source": "//storage.googleapis.com/projects/_/buckets/gcp-dia1-storage-israel-2026",
            "id": "test-event-001",
        }
        data = {
            "name": "reporte.pdf",
            "bucket": "gcp-dia1-storage-israel-2026",
            "size": "1024",
            "contentType": "application/pdf",
        }
        event = CloudEvent(attributes, data)
        response = process_gcs_event(event)
        self.assertEqual(response["status"], "success")
        self.assertEqual(response["metadata"]["file_name"], "reporte.pdf")

    def test_process_gcs_event_invalid_payload(self):
        attributes = {
            "type": "google.cloud.storage.object.v1.finalized",
            "source": "//storage.googleapis.com/projects/_/buckets/gcp-dia1-storage-israel-2026",
            "id": "test-event-002",
        }
        event = CloudEvent(attributes, {"name": "sin_bucket.txt"})
        with self.assertRaises(ValueError):
            process_gcs_event(event)


if __name__ == "__main__":
    unittest.main()