"""Fetch selected official expanded/special access guidance as Markdown."""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

from bs4 import BeautifulSoup, Tag
from markdownify import markdownify


@dataclass(frozen=True)
class SourcePage:
    filename: str
    url: str
    source: str
    authority: str
    jurisdiction: str
    allowed_hostname: str
    site: str


PAGES = (
    SourcePage(
        filename="us_fda_expanded_access_ind_overview.md",
        url=(
            "https://www.fda.gov/drugs/investigational-new-drug-ind-application/"
            "ind-applications-clinical-treatment-expanded-access-overview"
        ),
        source="fda.gov",
        authority="U.S. Food and Drug Administration",
        jurisdiction="United States",
        allowed_hostname="www.fda.gov",
        site="fda",
    ),
    SourcePage(
        filename="us_fda_expanded_access_information_for_physicians.md",
        url=(
            "https://www.fda.gov/news-events/expanded-access/"
            "expanded-access-information-physicians"
        ),
        source="fda.gov",
        authority="U.S. Food and Drug Administration",
        jurisdiction="United States",
        allowed_hostname="www.fda.gov",
        site="fda",
    ),
    SourcePage(
        filename="us_fda_single_patient_expanded_access_request.md",
        url=(
            "https://www.fda.gov/drugs/investigational-new-drug-ind-application/"
            "physicians-how-request-single-patient-expanded-access-compassionate-use"
        ),
        source="fda.gov",
        authority="U.S. Food and Drug Administration",
        jurisdiction="United States",
        allowed_hostname="www.fda.gov",
        site="fda",
    ),
    SourcePage(
        filename="canada_health_canada_special_access_programs.md",
        url=(
            "https://www.canada.ca/en/health-canada/services/drugs-health-products/"
            "special-access.html"
        ),
        source="canada.ca",
        authority="Health Canada",
        jurisdiction="Canada",
        allowed_hostname="www.canada.ca",
        site="canada",
    ),
    SourcePage(
        filename="canada_request_drug_special_access_program.md",
        url=(
            "https://www.canada.ca/en/health-canada/services/drugs-health-products/"
            "special-access/drugs.html"
        ),
        source="canada.ca",
        authority="Health Canada",
        jurisdiction="Canada",
        allowed_hostname="www.canada.ca",
        site="canada",
    ),
    SourcePage(
        filename="canada_special_access_program_guidance.md",
        url=(
            "https://www.canada.ca/en/health-canada/services/drugs-health-products/"
            "special-access/drugs/guidance.html"
        ),
        source="canada.ca",
        authority="Health Canada",
        jurisdiction="Canada",
        allowed_hostname="www.canada.ca",
        site="canada",
    ),
)


def fetch_html(page: SourcePage) -> bytes:
    result = subprocess.run(
        [
            "curl.exe",
            "--fail",
            "--location",
            "--silent",
            "--show-error",
            "--max-time",
            "60",
            "--user-agent",
            "rarepath-official-guidance-fetcher/1.0",
            "--write-out",
            "%{stderr}\n__FINAL_URL__=%{url_effective}",
            page.url,
        ],
        capture_output=True,
        check=True,
    )
    match = re.search(rb"__FINAL_URL__=(https://\S+)\s*$", result.stderr)
    if match is None:
        raise RuntimeError(f"Could not determine final URL for {page.url}")

    final_url = match.group(1).decode("utf-8")
    final_hostname = (urlparse(final_url).hostname or "").lower()
    if final_hostname != page.allowed_hostname:
        raise RuntimeError(
            f"Refusing redirect outside {page.allowed_hostname}: {final_url}"
        )
    return result.stdout


def select_main_content(soup: BeautifulSoup, page: SourcePage) -> Tag:
    if page.site == "fda":
        content = soup.select_one("main article#main-content")
        if content is None:
            raise RuntimeError(f"FDA main content not found for {page.url}")
        for sidebar in content.find_all("aside"):
            sidebar.decompose()
    else:
        content = soup.select_one("main[property='mainContentOfPage']")
        if content is None:
            raise RuntimeError(f"Canada.ca main content not found for {page.url}")
        for page_details in content.select("section.pagedetails"):
            page_details.decompose()

    for unwanted in content.find_all(
        [
            "script",
            "style",
            "noscript",
            "svg",
            "img",
            "picture",
            "video",
            "audio",
            "iframe",
            "form",
            "button",
            "input",
        ]
    ):
        unwanted.decompose()
    for hidden in content.select("[hidden]"):
        hidden.decompose()
    for link in content.find_all("a"):
        link.unwrap()
    return content


def yaml_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def render_markdown(page: SourcePage, retrieved_date: str) -> tuple[str, str]:
    soup = BeautifulSoup(fetch_html(page), "html.parser", from_encoding="utf-8")
    content = select_main_content(soup, page)
    heading = content.find("h1")
    if heading is None:
        raise RuntimeError(f"Page title not found for {page.url}")
    title = heading.get_text(" ", strip=True)

    body = markdownify(str(content), heading_style="ATX", bullets="-")
    body = body.replace("\u00a0", " ")
    body = re.sub(r"[ \t]+\n", "\n", body)
    body = re.sub(r"\n{3,}", "\n\n", body).strip()

    front_matter = "\n".join(
        [
            "---",
            f"source: {yaml_string(page.source)}",
            f"title: {yaml_string(title)}",
            f"url: {yaml_string(page.url)}",
            f"authority: {yaml_string(page.authority)}",
            f"jurisdiction: {yaml_string(page.jurisdiction)}",
            f"retrieved_date: {yaml_string(retrieved_date)}",
            "---",
        ]
    )
    return title, f"{front_matter}\n\n{body}\n"


def main() -> None:
    repository_root = Path(__file__).resolve().parent.parent
    output_directory = repository_root / "data" / "official_guidance"
    output_directory.mkdir(parents=True, exist_ok=True)
    retrieved_date = date.today().isoformat()

    for page in PAGES:
        title, document = render_markdown(page, retrieved_date)
        destination = output_directory / page.filename
        destination.write_text(document, encoding="utf-8")
        print(f"Saved {destination.name}: {title}")


if __name__ == "__main__":
    main()
