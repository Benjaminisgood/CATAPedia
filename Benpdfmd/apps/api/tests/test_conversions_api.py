from __future__ import annotations

from io import BytesIO

from PyPDF2 import PdfWriter



def _login(client):
    response = client.post(
        "/login",
        data={"username": "benbenbuben", "password": "benbenbuben", "next": "/"},
        follow_redirects=False,
    )
    assert response.status_code == 303


def _make_pdf_bytes() -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=300)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def test_conversion_roundtrip_with_pypdf2(client):
    _login(client)

    response = client.post(
        "/api/conversions",
        files={"file": ("paper.pdf", _make_pdf_bytes(), "application/pdf")},
        data={"engine": "pypdf2", "options_json": "{}"},
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["engine_name"] == "pypdf2"
    assert payload["status"] == "succeeded"
    assert payload["stored_md_path"].endswith(".md")
    assert payload["cache_hit"] is False

    listed = client.get("/api/conversions")
    assert listed.status_code == 200
    assert listed.json()[0]["id"] == payload["id"]


def test_duplicate_pdf_with_different_name_hits_cache(client):
    _login(client)
    pdf_bytes = _make_pdf_bytes()

    first = client.post(
        "/api/conversions",
        files={"file": ("paper-a.pdf", pdf_bytes, "application/pdf")},
        data={"engine": "pypdf2", "options_json": "{}"},
    )
    assert first.status_code == 201
    first_payload = first.json()

    second = client.post(
        "/api/conversions",
        files={"file": ("paper-b.pdf", pdf_bytes, "application/pdf")},
        data={"engine": "pypdf2", "options_json": "{}"},
    )
    assert second.status_code == 200
    second_payload = second.json()

    assert second_payload["id"] == first_payload["id"]
    assert second_payload["cache_hit"] is True


def test_markdown_download_endpoint(client):
    _login(client)

    created = client.post(
        "/api/conversions",
        files={"file": ("downloadable.pdf", _make_pdf_bytes(), "application/pdf")},
        data={"engine": "pypdf2", "options_json": "{}"},
    )
    assert created.status_code == 201
    payload = created.json()

    downloaded = client.get(f"/api/conversions/{payload['id']}/markdown")
    assert downloaded.status_code == 200
    assert downloaded.headers["content-type"].startswith("text/markdown")


def test_reject_non_pdf_upload(client):
    _login(client)

    response = client.post(
        "/api/conversions",
        files={"file": ("not-a-pdf.txt", b"hello", "text/plain")},
        data={"engine": "pypdf2", "options_json": "{}"},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "invalid_pdf_header"
