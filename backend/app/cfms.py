from __future__ import annotations

import re
from datetime import datetime
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

from app.models import OnlineDocument, ParsedCouncilFileDetail, ParsedFileActivity, ParsedSearchResult
from app.utils import normalize_space, split_people, to_cfms_date, to_iso_date

CFMS_BASE_URL = "https://cityclerk.lacity.org/lacityclerkconnect"


def absolute_cfms_url(path: str) -> str:
    return urljoin(f"{CFMS_BASE_URL}/", path)


def parse_search_results(html: str) -> list[ParsedSearchResult]:
    soup = BeautifulSoup(html, "html.parser")
    rows = soup.select("#CFIResultList tbody tr")
    results: list[ParsedSearchResult] = []

    for row in rows:
        cells = row.find_all("td")
        if not cells:
            continue
        link = cells[0].find("a")
        file_number = normalize_space(link.get_text()) if link else ""
        if not file_number:
            continue
        href = link.get("href", "") if link else ""
        results.append(
            ParsedSearchResult(
                file_number=file_number,
                title=normalize_space(cells[1].get_text()) if len(cells) > 1 else "",
                last_changed_at=to_iso_date(normalize_space(cells[2].get_text()) if len(cells) > 2 else ""),
                cfms_url=absolute_cfms_url(href),
                source_row_id=normalize_space(cells[5].get_text()) if len(cells) > 5 and normalize_space(cells[5].get_text()) else None,
            )
        )

    return results


def _text_for_label(soup: BeautifulSoup, label: str) -> str | None:
    for element in soup.select(".reclabel"):
        if normalize_space(element.get_text()) != label:
            continue
        sibling = element.find_next_sibling(class_="rectext")
        if sibling is None:
            return None
        text = normalize_space(sibling.get_text(" "))
        return text or None
    return None


def _people_for_label(soup: BeautifulSoup, label: str) -> list[str]:
    for element in soup.select(".reclabel"):
        if normalize_space(element.get_text()) != label:
            continue
        sibling = element.find_next_sibling(class_="rectext")
        if sibling is None:
            return []
        return split_people([div.get_text(" ") for div in sibling.find_all("div")])
    return []


def _split_name(full_name: str) -> tuple[str, str]:
    parts = normalize_space(full_name).split()
    if not parts:
        return "", ""
    if len(parts) == 1:
        return parts[0], ""
    return parts[0], " ".join(parts[1:])


def _parse_tip_documents(container) -> list[OnlineDocument]:
    documents: list[OnlineDocument] = []
    if container is None:
        return documents
    for row in container.select("table.inscrolltbl tr"):
        cells = row.find_all("td")
        if not cells:
            continue
        link = cells[0].find("a")
        title = normalize_space(link.get_text()) if link else normalize_space(cells[0].get_text(" "))
        if not title:
            continue
        url = absolute_cfms_url(link.get("href", "")) if link else ""
        doc_date = to_iso_date(normalize_space(cells[-1].get_text()) if len(cells) > 1 else "")
        documents.append(OnlineDocument(title=title, url=url, doc_date=doc_date))
    return documents


def _parse_online_documents(soup: BeautifulSoup) -> list[OnlineDocument]:
    container = soup.select_one("#CFI_OnlineDocsContent")
    if container is None:
        documents: list[OnlineDocument] = []
        for link in soup.select("table.inscrolltbl a"):
            row = link.find_parent("tr")
            cells = row.find_all("td") if row else []
            title = normalize_space(link.get_text())
            if not title:
                continue
            documents.append(
                OnlineDocument(
                    title=title,
                    url=absolute_cfms_url(link.get("href", "")),
                    doc_date=to_iso_date(normalize_space(cells[-1].get_text()) if cells else ""),
                )
            )
        return documents
    documents: list[OnlineDocument] = []
    for row in container.select("tr"):
        cells = row.find_all("td")
        if len(cells) < 2:
            continue
        link = cells[0].find("a")
        if link is None:
            continue
        title = normalize_space(link.get_text())
        if not title:
            continue
        documents.append(
            OnlineDocument(
                title=title,
                url=absolute_cfms_url(link.get("href", "")),
                doc_date=to_iso_date(normalize_space(cells[1].get_text())),
            )
        )
    return documents


def _parse_file_activities(soup: BeautifulSoup) -> list[ParsedFileActivity]:
    tip_documents: dict[str, list[OnlineDocument]] = {}
    for tip in soup.select("div[id^='showtip_']"):
        tip_id = tip.get("id", "").strip()
        if not tip_id:
            continue
        tip_documents[tip_id] = _parse_tip_documents(tip)

    activities: list[ParsedFileActivity] = []
    label = next(
        (element for element in soup.select(".reclabel") if normalize_space(element.get_text()) == "File Activities"),
        None,
    )
    table = label.find_next("table", class_="inscrolltbl") if label else None
    if table is None:
        return activities

    for row in table.find_all("tr")[1:]:
        cells = row.find_all("td")
        if len(cells) < 2:
            continue
        activity_date = to_iso_date(normalize_space(cells[0].get_text()))
        description = normalize_space(cells[1].get_text(" "))
        if not activity_date or not description:
            continue
        tip_id = None
        if len(cells) > 2:
            onclick = cells[2].find("img").get("onclick", "") if cells[2].find("img") else ""
            match = re.search(r"TagToTip\('([^']+)'", onclick)
            tip_id = match.group(1) if match else None
        activities.append(
            ParsedFileActivity(
                activity_date=activity_date,
                description=description,
                documents=tip_documents.get(tip_id or "", []),
            )
        )
    return activities


def _parse_vote_info(soup: BeautifulSoup) -> dict[str, str]:
    container = soup.select_one("#CFI_VotesContent")
    if container is None:
        return {}
    vote_info: dict[str, str] = {}
    for row in container.select("tr"):
        cells = row.find_all("td")
        if len(cells) != 2:
            continue
        label = normalize_space(cells[0].get_text()).rstrip(":")
        value = normalize_space(cells[1].get_text())
        if label and value:
            vote_info[label] = value
    return vote_info


def _parse_vote_members(soup: BeautifulSoup) -> list[dict[str, str | None]]:
    container = soup.select_one("#CFI_VotesContent")
    if container is None:
        return []
    tables = container.select("table.inscrolltbl")
    if not tables:
        return []
    vote_members: list[dict[str, str | None]] = []
    for row in tables[-1].select("tr"):
        cells = row.find_all("td")
        if len(cells) < 3:
            continue
        member_name = normalize_space(cells[0].get_text())
        if not member_name:
            continue
        first_name, last_name = _split_name(member_name)
        vote_members.append(
            {
                "member_name": member_name,
                "first_name": first_name,
                "last_name": last_name,
                "cd": normalize_space(cells[1].get_text()) or None,
                "vote": normalize_space(cells[2].get_text()) or None,
            }
        )
    return vote_members


def _parse_project_movers(movers: list[str], seconders: list[str]) -> list[dict[str, str | None]]:
    project_movers: list[dict[str, str | None]] = []
    for role, people in (("primary", movers), ("secondary", seconders)):
        for name in people:
            first_name, last_name = _split_name(name)
            project_movers.append(
                {
                    "name": name,
                    "first_name": first_name,
                    "last_name": last_name,
                    "district": None,
                    "role": role,
                }
            )
    return project_movers


def parse_council_file_detail(html: str) -> ParsedCouncilFileDetail:
    soup = BeautifulSoup(html, "html.parser")
    header_text = normalize_space(soup.select_one("#CouncilFileHeader .cfheader").get_text(" "))
    file_number = header_text.replace("Council File:", "", 1).strip()
    title = ""
    for element in soup.select(".reclabel"):
        if normalize_space(element.get_text()) == "Title":
            sibling = element.find_next_sibling(class_="rectext")
            title = normalize_space(sibling.get_text(" ")) if sibling else ""
            break

    districts = [
        item.replace("Council District", "", 1).strip()
        for item in split_people([_text_for_label(soup, "Council District") or ""])
    ]
    movers = _people_for_label(soup, "Mover")
    seconders = _people_for_label(soup, "Second")
    online_docs = _parse_online_documents(soup)

    activities = _parse_file_activities(soup)
    vote_info = _parse_vote_info(soup)
    vote_members = _parse_vote_members(soup)
    project_movers = _parse_project_movers(movers, seconders)

    return ParsedCouncilFileDetail(
        file_number=file_number,
        title=title,
        received_at=to_iso_date(_text_for_label(soup, "Date Received / Introduced")),
        last_changed_at=to_iso_date(_text_for_label(soup, "Last Changed Date")),
        expiration_date=to_iso_date(_text_for_label(soup, "Expiration Date")),
        reference_numbers=_text_for_label(soup, "Reference Numbers"),
        mover_seconder_comment=_text_for_label(soup, "Mover/Seconder Comment"),
        direct_to_council=(_text_for_label(soup, "Direct to Council") or "").lower() == "yes",
        districts=districts,
        movers=movers,
        seconders=seconders,
        initiated_by=_text_for_label(soup, "Initiated by"),
        activity_count=len(activities),
        online_docs=[doc for doc in online_docs if doc.title],
        vote_info=vote_info,
        vote_members=vote_members,
        project_movers=project_movers,
        activities=activities,
    )


def fetch_search_results(start_date: datetime, end_date: datetime) -> tuple[str, list[ParsedSearchResult]]:
    body = {
        "searchform": "advanced",
        "DateRecStart": to_cfms_date(start_date),
        "DateRecEnd": to_cfms_date(end_date),
    }
    response = httpx.post(
        f"{CFMS_BASE_URL}/index.cfm?fa=vcfi.doSearch",
        data=body,
        headers={"content-type": "application/x-www-form-urlencoded"},
        timeout=30.0,
    )
    response.raise_for_status()
    html = response.text
    return html, parse_search_results(html)


def fetch_council_file_detail(cfms_url: str) -> tuple[str, ParsedCouncilFileDetail]:
    response = httpx.get(cfms_url, timeout=30.0)
    response.raise_for_status()
    html = response.text
    return html, parse_council_file_detail(html)
