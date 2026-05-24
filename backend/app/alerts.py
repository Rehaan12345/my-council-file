from __future__ import annotations

import httpx

from app.config import get_app_url, get_resend_config
from app.models import CouncilFile, DistrictConfig


def send_council_file_alert(
    file: CouncilFile,
    config: DistrictConfig,
) -> tuple[bool, str | None]:
    resend_config = get_resend_config()
    if not resend_config or not config.alertEmails:
        return False, None

    detail_url = f"{get_app_url()}/files/{file.fileNumber}"
    subject = f"MyCIS alert: {file.fileNumber} in Council District {config.watchedDistrict}"
    payload = {
        "from": resend_config["from"],
        "to": config.alertEmails,
        "subject": subject,
        "html": f"""
        <h2>{file.fileNumber}</h2>
        <p>{file.title}</p>
        <p>Districts: {', '.join(file.districts) or 'Unknown'}</p>
        <p>Movers: {', '.join(file.movers) or 'Unknown'}</p>
        <p><a href="{detail_url}">Open in MyCIS</a></p>
        <p><a href="{file.cfmsUrl}">Open in CFMS</a></p>
        """,
    }
    response = httpx.post(
        "https://api.resend.com/emails",
        json=payload,
        headers={
            "Authorization": f"Bearer {resend_config['api_key']}",
            "Content-Type": "application/json",
        },
        timeout=30.0,
    )
    response.raise_for_status()
    provider_id = response.json().get("id")
    return True, provider_id
