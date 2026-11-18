from app.main import _mercury_documents
from pypdf import PdfReader
from io import BytesIO


def payload(apiary_id):
    return {
        "apiary_id": apiary_id,
        "recipient": "ООО Медовый край",
        "product_name": "Мёд цветочный",
        "weight_kg": 12.5,
        "batch_number": "LOT-2026-01",
        "production_date": "2026-06-01",
        "expiry_date": "2028-06-01",
        "examination_conclusion": "Соответствует требованиям ветеринарной экспертизы",
    }


def test_mercury_json_has_apiary_batch_and_demo_disclaimer(client, hive):
    response = client.post("/api/fgis/mercury/vsd", json=payload(hive["apiary_id"]))
    assert response.status_code == 200
    result = response.json()
    assert result["document_type"] == "DEMO_VSD"
    assert "ДЕМОНСТРАЦИОННЫЙ ДОКУМЕНТ" in result["disclaimer"]
    assert "Не официальный ВСД" in result["disclaimer"]
    assert result["apiary"]["name"] == "Горная долина"
    assert result["recipient"] == "ООО Медовый край"
    assert result["product_name"] == "Мёд цветочный"
    assert result["weight_kg"] == 12.5
    assert result["batch_number"] == "LOT-2026-01"


def test_mercury_validates_apiary_dates_and_batch(client, hive):
    data = payload(hive["apiary_id"])
    assert client.post("/api/fgis/mercury/vsd", json=data | {"apiary_id": 999}).status_code == 404
    assert client.post("/api/fgis/mercury/vsd", json=data | {"weight_kg": 0}).status_code == 422
    assert client.post("/api/fgis/mercury/vsd", json=data | {"expiry_date": "2026-01-01"}).status_code == 422
    assert client.post("/api/fgis/mercury/vsd", json=data | {"batch_number": " "}).status_code == 422


def test_mercury_pdf_is_valid_and_contains_disclaimer(client, hive):
    result = client.post("/api/fgis/mercury/vsd", json=payload(hive["apiary_id"])).json()
    response = client.get(f"/api/fgis/mercury/vsd/{result['document_id']}/pdf")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF-")
    text = " ".join(page.extract_text() or "" for page in PdfReader(BytesIO(response.content)).pages)
    assert "ДЕМОНСТРАЦИОННЫЙ ДОКУМЕНТ" in text
    assert "Не официальный ВСД" in text
    assert "ООО Медовый край" in text
    assert "Заключение ветсанэкспертизы" in text


def test_mercury_pdf_not_found_and_documents_are_session_scoped(client, hive):
    assert client.get("/api/fgis/mercury/vsd/unknown/pdf").status_code == 404
    result = client.post("/api/fgis/mercury/vsd", json=payload(hive["apiary_id"])).json()
    assert result["document_id"] in _mercury_documents
    _mercury_documents.pop(result["document_id"])
