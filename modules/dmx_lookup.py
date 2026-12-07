import io
import json
import re
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit

from config import DATA_DIR


BRAVE_SEARCH_URL = "https://api.search.brave.com/res/v1/web/search"
OFL_DOWNLOAD_URL = "https://open-fixture-library.org/download.ofl"
FIXTURE_ID_SEARCH_URL = "https://fixture.id/filterData.php"
DMXIS_RPC_URL = "https://fixtures.dmxis.com/services/index.php"
MAX_CATALOG_RESPONSE_SIZE = 8 * 1024 * 1024
MAX_OFL_ARCHIVE_SIZE = 16 * 1024 * 1024
MAX_OFL_EXPANDED_SIZE = 64 * 1024 * 1024
MAX_SEARCH_RESPONSE_SIZE = 2 * 1024 * 1024
MAX_ERROR_RESPONSE_SIZE = 16 * 1024


class _RejectRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, new_url):
        raise ValueError("Die Brave-Suchanfrage wurde auf eine unerwartete Adresse umgeleitet.")


class _SameHostRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, new_url):
        source = urlsplit(req.full_url)
        target = urlsplit(new_url)
        if target.scheme != "https" or target.hostname != source.hostname:
            raise ValueError("Die Kataloganfrage wurde auf eine unerwartete Adresse umgeleitet.")
        return super().redirect_request(req, fp, code, msg, headers, new_url)


def _open_search_request(request):
    opener = urllib.request.build_opener(_RejectRedirectHandler())
    return opener.open(request, timeout=15)


def _read_catalog_response(
    request: urllib.request.Request,
    max_size: int = MAX_CATALOG_RESPONSE_SIZE,
) -> bytes:
    opener = urllib.request.build_opener(_SameHostRedirectHandler())
    try:
        with opener.open(request, timeout=20) as response:
            final_url = urlsplit(response.geturl())
            original_url = urlsplit(request.full_url)
            if final_url.scheme != "https" or final_url.hostname != original_url.hostname:
                raise ValueError("Die Kataloganfrage wurde auf eine unerwartete Adresse umgeleitet.")
            payload = response.read(max_size + 1)
    except urllib.error.HTTPError as exc:
        exc.close()
        raise ValueError(f"Fixture-Katalog HTTP {exc.code}") from None
    if len(payload) > max_size:
        raise ValueError("Die Katalogantwort ist unerwartet groß.")
    return payload


def _catalog_json_request(request: urllib.request.Request) -> dict:
    try:
        payload = json.loads(_read_catalog_response(request))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("Der Fixture-Katalog hat eine ungültige Antwort zurückgegeben.") from exc
    if not isinstance(payload, dict):
        raise ValueError("Der Fixture-Katalog hat ein unerwartetes Antwortformat zurückgegeben.")
    return payload


def _catalog_get_json(url: str) -> dict:
    request = urllib.request.Request(
        url,
        headers={"Accept": "application/json", "User-Agent": "EventTechBarcodeManager"},
    )
    return _catalog_json_request(request)


def _search_query_variants(query: str) -> list[str]:
    words = query.split()
    variants = [query]
    if len(words) > 1:
        variants.append(" ".join(words[1:]))
        for trailing_words in range(1, len(words) - 1):
            variants.append(" ".join(words[1:-trailing_words]))
    return list(dict.fromkeys(variant for variant in variants if variant))


def _catalog_rpc(method: str, params: list) -> object:
    request = urllib.request.Request(
        DMXIS_RPC_URL,
        data=json.dumps({
            "service": "dmxis.fixturedb",
            "method": method,
            "params": params,
            "id": 1,
        }).encode("utf-8"),
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": "EventTechBarcodeManager",
        },
        method="POST",
    )
    payload = _catalog_json_request(request)
    error = payload.get("error")
    if isinstance(error, dict):
        detail = error.get("message")
        message = detail if isinstance(detail, str) else "unbekannter API-Fehler"
        raise ValueError(f"DMXIS hat die Anfrage abgelehnt: {message[:300]}")
    if "result" not in payload:
        raise ValueError("DMXIS hat kein Suchergebnis zurückgegeben.")
    return payload["result"]


def _search_open_fixture_library(query: str) -> tuple[list[dict], list[str]]:
    cache_path = DATA_DIR / "FixtureCatalogs" / "open-fixture-library.zip"
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    warnings = []
    archive_data = None
    cache_is_fresh = (
        cache_path.is_file()
        and (cache_path.stat().st_mtime + 24 * 60 * 60) > time.time()
    )
    if cache_is_fresh:
        archive_data = cache_path.read_bytes()
    else:
        request = urllib.request.Request(
            OFL_DOWNLOAD_URL,
            headers={"Accept": "application/zip", "User-Agent": "EventTechBarcodeManager"},
        )
        try:
            archive_data = _read_catalog_response(request, MAX_OFL_ARCHIVE_SIZE)
            temporary_path = cache_path.with_suffix(".tmp")
            temporary_path.write_bytes(archive_data)
            temporary_path.replace(cache_path)
        except (OSError, urllib.error.URLError, ValueError) as exc:
            if not cache_path.is_file():
                raise
            archive_data = cache_path.read_bytes()
            warnings.append(f"Open Fixture Library: Aktualisierung fehlgeschlagen; Cache wird verwendet ({str(exc)[:180]}).")

    if archive_data is None or len(archive_data) > MAX_OFL_ARCHIVE_SIZE:
        raise ValueError("Das OFL-Archiv ist leer oder unerwartet groß.")
    terms = [term.casefold() for term in re.findall(r"[^\W_]+", query, flags=re.UNICODE)]
    matches = []
    with zipfile.ZipFile(io.BytesIO(archive_data)) as archive:
        entries = [item for item in archive.infolist() if item.filename.lower().endswith(".json")]
        if len(entries) > 5000 or sum(item.file_size for item in entries) > MAX_OFL_EXPANDED_SIZE:
            raise ValueError("Das OFL-Archiv enthält unerwartet viele oder große Profile.")
        for item in entries:
            parts = Path(item.filename).parts
            if len(parts) != 2 or item.file_size > 1024 * 1024:
                continue
            profile = json.loads(archive.read(item))
            if not isinstance(profile, dict) or not isinstance(profile.get("name"), str):
                continue
            manufacturer_slug = parts[0]
            manufacturer = manufacturer_slug.replace("-", " ").title()
            searchable = f"{manufacturer_slug.replace('-', ' ')} {profile['name']}".casefold()
            matched_terms = sum(term in searchable for term in terms)
            if not matched_terms:
                continue
            modes = profile.get("modes")
            if not isinstance(modes, list):
                continue
            slug = item.filename[:-5]
            link = "https://open-fixture-library.org/" + "/".join(
                quote(part, safe="-")
                for part in slug.split("/")
            )
            for mode in modes:
                if not isinstance(mode, dict) or not isinstance(mode.get("channels"), list):
                    continue
                channels = [name for name in mode["channels"] if isinstance(name, str) and name]
                channel_summary = ", ".join(channels[:24])
                if len(channels) > 24:
                    channel_summary += ", …"
                metadata = profile.get("meta")
                authors = metadata.get("authors") if isinstance(metadata, dict) else []
                if isinstance(authors, list) and authors:
                    author_names = ", ".join(str(author) for author in authors[:3])
                    channel_summary = f"{channel_summary} · Autoren: {author_names}"
                mode_name = str(mode.get("name") or "Standard")
                matches.append((matched_terms, {
                    "title": f"Open Fixture Library — {manufacturer} {profile['name']} ({mode_name})",
                    "link": link,
                    "snippet": f"{len(channels)} Kanäle: {channel_summary or 'keine Kanalnamen angegeben'}",
                }))
    if matches:
        best_score = max(score for score, _ in matches)
        matches = [match for match in matches if match[0] == best_score]
    matches.sort(key=lambda result: result[0], reverse=True)
    return [result for _, result in matches[:10]], warnings


def _search_fixture_id(query: str) -> list[dict]:
    fixtures = []
    for search_term in _search_query_variants(query):
        parameters = {
            "fixtureName": search_term,
            "channelCount": "0",
            "sourceDatabase": "avolites",
            "exactFilter": "false",
            "selectedAttributes": "[]",
            "page": "1",
        }
        payload = _catalog_get_json(f"{FIXTURE_ID_SEARCH_URL}?{urlencode(parameters)}")
        fixtures = payload.get("fixtures")
        if not isinstance(fixtures, list):
            raise ValueError("Fixture.ID hat eine unerwartete Fixture-Liste zurückgegeben.")
        if fixtures:
            break
    results = []
    for fixture in fixtures[:10]:
        if not isinstance(fixture, dict):
            continue
        name = str(fixture.get("name") or "Unbenanntes Fixture")
        manufacturer = str(fixture.get("manufacturer") or "Hersteller unbekannt")
        mode = str(fixture.get("mode") or "Modus unbekannt")
        channels = fixture.get("channels")
        if not isinstance(channels, list):
            channels = []
        channel_names = [str(channel) for channel in channels if isinstance(channel, str) and channel]
        summary = ", ".join(channel_names[:24])
        if len(channel_names) > 24:
            summary += ", …"
        results.append({
            "title": f"Fixture.ID — {manufacturer} {name} ({mode})",
            "link": "https://fixture.id/",
            "snippet": f"{len(channel_names)} Kanäle: {summary or 'keine Kanalnamen angegeben'}",
        })
    return results


def _search_dmxis(query: str) -> tuple[list[dict], list[str]]:
    fixtures = []
    for search_term in _search_query_variants(query):
        fixtures = _catalog_rpc("get_publicfixtures_revb", [search_term])
        if not isinstance(fixtures, list):
            raise ValueError("DMXIS hat eine unerwartete Fixture-Liste zurückgegeben.")
        if fixtures:
            break
    results = []
    warnings = []
    for fixture in fixtures[:5]:
        if not isinstance(fixture, dict):
            continue
        fixture_id = str(fixture.get("FixtureID") or "")
        manufacturer = str(fixture.get("Manufacturer") or "Hersteller unbekannt").strip()
        name = str(fixture.get("Fixture") or "Unbenanntes Fixture").strip()
        if not fixture_id.isdigit():
            continue
        try:
            modes = _catalog_rpc("get_fixturemodes", [fixture_id])
            if not isinstance(modes, list):
                raise ValueError("DMXIS hat eine ungültige Modusliste zurückgegeben.")
            for mode in modes[:2]:
                if not isinstance(mode, dict):
                    continue
                mode_id = str(mode.get("FixtureModeID") or "")
                if not mode_id.isdigit():
                    continue
                channels = _catalog_rpc("get_channels", [mode_id])
                if not isinstance(channels, list):
                    raise ValueError("DMXIS hat eine ungültige Kanalliste zurückgegeben.")
                channel_names = [
                    str(channel.get("Name") or "").strip()
                    for channel in channels
                    if isinstance(channel, dict) and str(channel.get("Name") or "").strip()
                ]
                summary = ", ".join(channel_names[:24])
                if len(channel_names) > 24:
                    summary += ", …"
                author = str(fixture.get("Author") or "").strip()
                if author:
                    summary = f"{summary} · Beitrag: {author}"
                results.append({
                    "title": (
                        f"DMXIS Fixtures — {manufacturer} {name} "
                        f"({str(mode.get('Name') or 'Standard')})"
                    ),
                    "link": "https://fixtures.dmxis.com/",
                    "snippet": f"{len(channel_names)} Kanäle: {summary or 'keine Kanalnamen angegeben'}",
                })
        except (OSError, urllib.error.URLError, ValueError) as exc:
            warnings.append(f"DMXIS ({manufacturer} {name}): {str(exc)[:180]}")
    return results[:10], warnings


def search_fixture_catalogs(query: str) -> tuple[list[dict], list[str]]:
    query = query.strip()
    if not query:
        raise ValueError("Gib zuerst Hersteller und Modell ein.")
    results = []
    warnings = []
    providers = (
        ("Open Fixture Library", _search_open_fixture_library),
        ("Fixture.ID", _search_fixture_id),
        ("DMXIS Fixtures", _search_dmxis),
    )
    for provider_name, search in providers:
        try:
            provider_result = search(query)
            if isinstance(provider_result, tuple):
                provider_results, provider_warnings = provider_result
                warnings.extend(provider_warnings)
            else:
                provider_results = provider_result
            results.extend(provider_results)
        except (OSError, urllib.error.URLError, ValueError, zipfile.BadZipFile, json.JSONDecodeError) as exc:
            warnings.append(f"{provider_name}: {str(exc)[:240]}")
    results.extend([
        {
            "title": "Avolites Fixture Finder — im Browser suchen",
            "link": "https://avofixturefinder.com/",
            "snippet": (
                "Öffnet die offizielle Suche nach Hersteller, Modell, Kanalzahl und Kanal-Attributen. "
                f"Suchbegriff: {query}"
            ),
        },
        {
            "title": "ChamSys Fixture Finder — im Browser suchen",
            "link": "https://fixturefinder.chamsys.co.uk/",
            "snippet": (
                "Öffnet den offiziellen Finder; die App führt dort keine direkte API-Abfrage aus. "
                f"Suchbegriff: {query}"
            ),
        },
    ])
    return results, warnings


def _http_error_detail(error: urllib.error.HTTPError, api_key: str) -> str:
    try:
        body = error.read(MAX_ERROR_RESPONSE_SIZE + 1)
    finally:
        error.close()
    try:
        payload = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return ""
    if not isinstance(payload, dict):
        return ""
    api_error = payload.get("error")
    if not isinstance(api_error, dict):
        return ""
    code = api_error.get("code")
    detail = api_error.get("detail")
    parts = [
        str(value).replace(api_key, "[geschwärzt]")[:500]
        for value in (code, detail)
        if isinstance(value, str) and value
    ]
    return ": ".join(parts)


def search_dmx_profiles(query: str, api_key: str) -> list[dict]:
    query = query.strip()
    if not query:
        raise ValueError("Gib zuerst Hersteller und Modell ein.")
    api_key = api_key.strip()
    if not api_key:
        raise ValueError("Ein Brave Search API-Key muss eingerichtet sein.")

    parameters = {
        "q": query,
        "count": 10,
        "country": "DE",
        "search_lang": "de",
        "text_decorations": "false",
    }
    request = urllib.request.Request(
        f"{BRAVE_SEARCH_URL}?{urlencode(parameters)}",
        headers={
            "Accept": "application/json",
            "X-Subscription-Token": api_key,
            "User-Agent": "EventTechBarcodeManager",
        },
    )
    try:
        with _open_search_request(request) as response:
            if not response.geturl().startswith("https://api.search.brave.com/"):
                raise ValueError("Die Brave-Suchanfrage wurde auf eine unerwartete Adresse umgeleitet.")
            payload_bytes = response.read(MAX_SEARCH_RESPONSE_SIZE + 1)
    except urllib.error.HTTPError as exc:
        detail = _http_error_detail(exc, api_key)
        message = f"Brave-Suche fehlgeschlagen (HTTP {exc.code})"
        if detail:
            message = f"{message}: {detail}"
        raise ValueError(f"{message}.") from None
    except urllib.error.URLError as exc:
        raise ValueError(f"Brave-Suche nicht erreichbar: {exc.reason}") from None
    if len(payload_bytes) > MAX_SEARCH_RESPONSE_SIZE:
        raise ValueError("Die Brave-Suchergebnisse sind unerwartet groß.")

    try:
        payload = json.loads(payload_bytes)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("Brave hat eine ungültige Suchantwort zurückgegeben.") from exc
    if not isinstance(payload, dict):
        raise ValueError("Brave hat ein unerwartetes Suchformat zurückgegeben.")

    web_data = payload.get("web", {})
    if not isinstance(web_data, dict):
        raise ValueError("Brave hat ein unerwartetes Suchformat zurückgegeben.")
    web_results = web_data.get("results", [])
    if not isinstance(web_results, list):
        raise ValueError("Brave hat ein unerwartetes Suchformat zurückgegeben.")

    matches = []
    for item in web_results[:10]:
        if not isinstance(item, dict):
            continue
        link = str(item.get("url") or "")
        parsed_link = urlsplit(link)
        if parsed_link.scheme != "https" or not parsed_link.hostname:
            continue
        matches.append({
            "title": str(item.get("title") or link)[:240],
            "link": link,
            "snippet": str(item.get("description") or "")[:1000],
        })
    return matches
