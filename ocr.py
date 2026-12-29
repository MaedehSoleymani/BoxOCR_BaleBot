import asyncio
from io import BytesIO

import httpx
from pypdf import PdfReader

from config import OCR_BASE_URL, BALE_OCR_API_KEY


class BoxOCRError(Exception):
    def __init__(self, message, status_code=None, code=None):
        super().__init__(message)
        self.status_code = status_code
        self.code = code


def get_pdf_page_count(file_data):
    reader = PdfReader(BytesIO(file_data))

    if reader.is_encrypted:
        raise ValueError("encrypted_pdf")

    return len(reader.pages)


async def download_bale_file(bot, file_id):
    return await bot.download(file_id)


async def process_ocr(
    file_data,
    filename,
    mime_type,
    idempotency_key
):
    if not BALE_OCR_API_KEY:
        raise BoxOCRError("missing_api_key")

    headers = {
        "Authorization": f"Bearer {BALE_OCR_API_KEY}",
        "Idempotency-Key": idempotency_key
    }

    async with httpx.AsyncClient(timeout=30) as client:

        # Create OCR job
        try:
            response = await client.post(
                f"{OCR_BASE_URL}/ocr/jobs/",
                headers=headers,
                files={
                    "file": (
                        filename,
                        file_data,
                        mime_type
                    )
                }
            )

            if response.status_code not in (200, 202):
                raise BoxOCRError(
                    "job_creation_failed",
                    response.status_code,
                    response.json().get("error", {}).get("code")
                )

            job = response.json()["job"]
            job_id = job["id"]

        except httpx.RequestError as exc:
            raise BoxOCRError("network_error") from exc

        # Poll job status
        for _ in range(120):

            if _ > 0:
                await asyncio.sleep(2)

            try:
                response = await client.get(
                    f"{OCR_BASE_URL}/ocr/jobs/{job_id}/",
                    headers={
                        "Authorization": f"Bearer {BALE_OCR_API_KEY}"
                    }
                )

                response.raise_for_status()

            except httpx.HTTPStatusError as exc:
                raise BoxOCRError(
                    "job_status_failed",
                    exc.response.status_code
                ) from exc

            except httpx.RequestError as exc:
                raise BoxOCRError("network_error") from exc

            job = response.json()["job"]
            status = job["status"]

            if status == "completed":
                return job.get("result", {}).get("text", "")

            if status in ("failed", "cancelled"):
                raise BoxOCRError(
                    job.get("error_message") or status,
                    code=job.get("error_code")
                )

        raise BoxOCRError("processing_timeout")