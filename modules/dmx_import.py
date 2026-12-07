import csv
import io
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree

from openpyxl import load_workbook
from pypdf import PdfReader

from modules.dmx import validate_article_modes


MAX_IMPORT_FILE_SIZE = 50 * 1024 * 1024
MAX_GDTF_XML_SIZE = 20 * 1024 * 1024
MAX_QLCPLUS_XML_SIZE = 20 * 1024 * 1024
MAX_IMPORT_ROWS = 10000
MAX_PDF_PAGES = 100

_HEADER_ALIASES = {
    "channel_number": (
        "channel", "channel number", "dmx channel", "dmx channel number",
        "kanal", "kanalnummer", "dmx kanal", "dmx kanalnummer", "number", "nr",
    ),
    "function_name": (
        "function", "function name", "channel function", "attribute", "control",
        "funktion", "kanalfunktion", "kanal funktion", "name", "parameter",
    ),
    "value_min": ("min", "minimum", "from", "start", "dmx from", "wert min", "min wert"),
    "value_max": ("max", "maximum", "to", "end", "dmx to", "wert max", "max wert"),
    "description": ("description", "details", "notes", "beschreibung", "hinweis", "funktion details"),
}
_CHANNEL_NUMBER = re.compile(r"^\s*(?:ch(?:annel)?\s*)?(\d{1,3})(?:\s*[:.)-]\s*|\s+|$)", re.IGNORECASE)


def _normalize_header(value: object) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").strip().lower()).strip()


def _header_mapping(row: list[object]) -> dict[str, int]:
    mapping = {}
    headers = [_normalize_header(value) for value in row]
    for field, aliases in _HEADER_ALIASES.items():
        alias_set = {_normalize_header(alias) for alias in aliases}
        for index, header in enumerate(headers):
            if header in alias_set:
                mapping[field] = index
                break
    return mapping


def _parse_integer(value: object, default: int) -> int:
    text = str(value or "").strip()
    if not text:
        return default
    try:
        if text.lower().startswith("0x"):
            return int(text, 16)
        if re.fullmatch(r"[0-9a-fA-F]{2,4}", text) and re.search(r"[a-fA-F]", text):
            return int(text, 16)
        return int(float(text))
    except (TypeError, ValueError, OverflowError):
        return default


def _parse_channel_number(value: object) -> int | None:
    match = _CHANNEL_NUMBER.match(str(value or ""))
    if not match:
        return None
    number = int(match.group(1))
    return number if 1 <= number <= 512 else None


def _rows_to_mode(
    rows: list[list[object]],
    mode_name: str,
    header_mapping: dict[str, int] | None = None,
) -> dict | None:
    rows = [list(row) for row in rows if any(str(value or "").strip() for value in row)]
    if not rows:
        return None
    if len(rows) > MAX_IMPORT_ROWS:
        raise ValueError(f"Eine Tabelle darf höchstens {MAX_IMPORT_ROWS} Zeilen enthalten.")

    mapping = header_mapping
    data_rows = rows
    if mapping is None:
        for index, row in enumerate(rows[:10]):
            candidate = _header_mapping(row)
            if "channel_number" in candidate and "function_name" in candidate:
                mapping = candidate
                data_rows = rows[index + 1:]
                break

    channels_by_number = {}
    if mapping:
        for row in data_rows:
            if mapping["channel_number"] >= len(row) or mapping["function_name"] >= len(row):
                continue
            number = _parse_channel_number(row[mapping["channel_number"]])
            function_name = str(row[mapping["function_name"]] or "").strip()
            if number is None or not function_name:
                continue
            value_min = _cell(row, mapping.get("value_min"), 0)
            value_max = _cell(row, mapping.get("value_max"), 255)
            description = str(_cell(row, mapping.get("description"), "") or "").strip()
            _merge_channel(
                channels_by_number,
                _channel(number, function_name, value_min, value_max, description),
            )
    else:
        for row in data_rows:
            values = [str(value or "").strip() for value in row]
            if not values:
                continue
            number = _parse_channel_number(values[0])
            function_column = 1
            if number is None and len(values) > 1:
                number = _parse_channel_number(values[1])
                function_column = 0
            if number is None:
                match = _CHANNEL_NUMBER.match(" ".join(values))
                if match:
                    number = _parse_channel_number(match.group(1))
                    values[0] = " ".join(values)[match.end():].strip()
                    function_column = 0
            if number is None:
                continue
            function_name = values[function_column] if function_column < len(values) else ""
            if not function_name or _normalize_header(function_name) in {
                "function", "channel function", "funktion", "attribute", "name",
            }:
                continue
            description = " ".join(values[function_column + 1:]).strip()
            _merge_channel(
                channels_by_number,
                _channel(number, function_name, 0, 255, description),
            )

    if not channels_by_number:
        return None
    count = max(channels_by_number)
    mode = {
        "id": None,
        "name": mode_name.strip() or "Importierter Modus",
        "channel_count": count,
        "channels": [channels_by_number[number] for number in sorted(channels_by_number)],
    }
    return validate_article_modes([mode])[0]


def _cell(row: list[object], index: int | None, default: object) -> object:
    if index is None or index >= len(row):
        return default
    return row[index]


def _channel(number: int, name: str, value_min: object, value_max: object, description: str) -> dict:
    minimum = _parse_integer(value_min, 0)
    maximum = _parse_integer(value_max, 255)
    if not 0 <= minimum <= maximum <= 255:
        minimum, maximum = 0, 255
        description = f"{description} (Wertebereich aus Quelle nicht als 8-Bit darstellbar)".strip()
    return {
        "id": None,
        "channel_number": number,
        "function_name": name[:240],
        "value_min": minimum,
        "value_max": maximum,
        "description": description[:1000],
    }


def _merge_channel(channels: dict[int, dict], channel: dict):
    number = channel["channel_number"]
    existing = channels.get(number)
    if existing is None:
        channels[number] = channel
        return
    names = existing["function_name"].split(" / ")
    if channel["function_name"] not in names:
        names.append(channel["function_name"])
    descriptions = [
        value for value in (existing["description"], channel["description"]) if value
    ]
    channels[number] = _channel(
        number,
        " / ".join(names),
        min(existing["value_min"], channel["value_min"]),
        max(existing["value_max"], channel["value_max"]),
        " · ".join(dict.fromkeys(descriptions)),
    )


def _parse_delimited(text: str, mode_name: str) -> dict | None:
    sample = text[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel_tab if "\t" in sample else csv.excel
    rows = list(csv.reader(io.StringIO(text), dialect))
    return _rows_to_mode(rows, mode_name)


def _parse_plain_text(text: str, mode_name: str) -> dict | None:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    table_lines = []
    for line in lines:
        if "|" in line:
            table_lines.append([part.strip() for part in line.strip("|").split("|")])
        elif "\t" in line:
            table_lines.append([part.strip() for part in line.split("\t")])
        elif re.match(r"^(?:ch(?:annel)?\s*)?\d{1,3}(?:\s*[:.)-]|\s{2,})", line, re.IGNORECASE):
            match = _CHANNEL_NUMBER.match(line)
            if match:
                table_lines.append([match.group(1), line[match.end():].strip()])
    if table_lines:
        return _rows_to_mode(table_lines, mode_name)

    numbered_lines = []
    for line in lines:
        match = re.match(
            r"^(?:ch(?:annel)?\s*)?(\d{1,3})\s*[:.)-]\s*(.+)$",
            line,
            re.IGNORECASE,
        )
        if match:
            numbered_lines.append([match.group(1), match.group(2)])
    return _rows_to_mode(numbered_lines, mode_name)


def parse_dmx_text(text: str, mode_name: str = "Importierter Modus") -> list[dict]:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Der eingefügte Inhalt ist leer.")
    if len(text) > 2 * 1024 * 1024:
        raise ValueError("Der eingefügte Inhalt ist größer als 2 MB.")
    mode = _parse_delimited(text, mode_name)
    if mode is None:
        mode = _parse_plain_text(text, mode_name)
    if mode is None:
        raise ValueError(
            "Es wurden keine DMX-Kanäle erkannt. Nutze eine Tabelle mit Kanal- und Funktionsspalte "
            "oder Zeilen wie „1\tDimmer“."
        )
    return [mode]


def _local_name(element: ElementTree.Element) -> str:
    return element.tag.rsplit("}", 1)[-1]


def _direct_children(element: ElementTree.Element, name: str) -> list[ElementTree.Element]:
    return [child for child in list(element) if _local_name(child) == name]


def _gdtf_modes(xml_data: bytes, filename: str) -> list[dict]:
    try:
        root = ElementTree.fromstring(xml_data)
    except ElementTree.ParseError as exc:
        raise ValueError(f"Die GDTF-Datei enthält ungültiges description.xml: {exc}") from exc

    fixture_type = next(
        (element for element in root.iter() if _local_name(element) == "FixtureType"),
        root,
    )
    fixture_name = fixture_type.attrib.get("Name") or Path(filename).stem
    result = []
    mode_containers = [
        element for element in root.iter() if _local_name(element) == "DMXModes"
    ]
    for container in mode_containers:
        for mode_element in _direct_children(container, "DMXMode"):
            mode_name = mode_element.attrib.get("Name") or "DMX-Modus"
            channel_container = next(
                iter(_direct_children(mode_element, "DMXChannels")), None
            )
            if channel_container is None:
                continue
            channels_by_break: dict[int, dict[int, dict]] = {}
            for dmx_channel in _direct_children(channel_container, "DMXChannel"):
                offsets = [
                    int(value.strip())
                    for value in dmx_channel.attrib.get("Offset", "").split(",")
                    if value.strip().isdigit()
                ]
                if not offsets:
                    continue
                dmx_break = _parse_integer(dmx_channel.attrib.get("DMXBreak"), 1)
                if not 1 <= dmx_break <= 64:
                    continue
                logical_channels = _direct_children(dmx_channel, "DMXLogicalChannel")
                function_names = []
                attributes = []
                for logical in logical_channels:
                    attribute = logical.attrib.get("Attribute", "").strip()
                    if attribute and attribute not in attributes:
                        attributes.append(attribute)
                    for function_container in _direct_children(logical, "DMXFunctions"):
                        for function in _direct_children(function_container, "DMXFunction"):
                            function_name = function.attrib.get("Name", "").strip()
                            if function_name and function_name not in function_names:
                                function_names.append(function_name)
                labels = function_names or attributes or ["Unbekannte Funktion"]
                description = f"Attribute: {', '.join(attributes)}" if attributes else ""
                if len(offsets) > 1:
                    description = f"{description} GDTF-Offset: {', '.join(map(str, offsets))}".strip()
                break_channels = channels_by_break.setdefault(dmx_break, {})
                for index, offset in enumerate(offsets):
                    if offset > 512:
                        continue
                    suffix = f" (Fein {index + 1})" if index > 0 else ""
                    _merge_channel(
                        break_channels,
                        _channel(offset, f"{' / '.join(labels)}{suffix}", 0, 255, description),
                    )
            for dmx_break, break_channels in sorted(channels_by_break.items()):
                if not break_channels:
                    continue
                channel_entries = [
                    break_channels[number] for number in sorted(break_channels)
                ]
                channel_count = max(item["channel_number"] for item in channel_entries)
                break_name = f" (Break {dmx_break})" if dmx_break > 1 else ""
                result.append({
                    "id": None,
                    "name": f"{fixture_name} – {mode_name}{break_name}",
                    "channel_count": channel_count,
                    "channels": channel_entries,
                })
    if not result:
        raise ValueError("In der GDTF-Datei wurden keine importierbaren DMX-Modi gefunden.")
    return validate_article_modes(result)


def parse_gdtf_file(path: str | Path) -> list[dict]:
    source = Path(path)
    if source.stat().st_size > MAX_IMPORT_FILE_SIZE:
        raise ValueError("Die GDTF-Datei überschreitet die maximale Größe von 50 MB.")
    try:
        with zipfile.ZipFile(source) as archive:
            description = archive.getinfo("description.xml")
            if description.file_size > MAX_GDTF_XML_SIZE:
                raise ValueError("Die description.xml in der GDTF-Datei ist zu groß.")
            return _gdtf_modes(archive.read(description), source.name)
    except (zipfile.BadZipFile, KeyError) as exc:
        raise ValueError("Die Datei ist kein gültiges GDTF-Archiv mit description.xml.") from exc


def _qlcplus_modes(xml_data: bytes, filename: str) -> list[dict]:
    try:
        root = ElementTree.fromstring(xml_data)
    except ElementTree.ParseError as exc:
        raise ValueError(f"Die QLC+-Datei enthält ungültiges XML: {exc}") from exc
    if _local_name(root) != "FixtureDefinition":
        raise ValueError("Die QLC+-Datei ist keine Fixture-Definition (.qxf).")

    manufacturer_element = next(iter(_direct_children(root, "Manufacturer")), None)
    model_element = next(iter(_direct_children(root, "Model")), None)
    manufacturer = (manufacturer_element.text or "").strip() if manufacturer_element is not None else ""
    model = (model_element.text or "").strip() if model_element is not None else ""
    fixture_name = " ".join(value for value in (manufacturer, model) if value)
    fixture_name = fixture_name or Path(filename).stem

    channel_descriptions = {}
    for channel_definition in _direct_children(root, "Channel"):
        channel_name = channel_definition.attrib.get("Name", "").strip()
        if not channel_name:
            continue
        description_parts = []
        group_element = next(iter(_direct_children(channel_definition, "Group")), None)
        if group_element is not None and (group_element.text or "").strip():
            description_parts.append(f"Gruppe: {group_element.text.strip()}")
        for capability in _direct_children(channel_definition, "Capability"):
            label = (capability.text or "").strip()
            minimum = capability.attrib.get("Min", "").strip()
            maximum = capability.attrib.get("Max", "").strip()
            value_range = f"{minimum}-{maximum}" if minimum and maximum else ""
            detail = ": ".join(value for value in (value_range, label) if value)
            if detail:
                description_parts.append(detail)
        channel_descriptions[channel_name] = " · ".join(description_parts)[:1000]

    modes = []
    for mode_element in _direct_children(root, "Mode"):
        mode_name = mode_element.attrib.get("Name", "").strip() or "QLC+-Modus"
        channels_by_number = {}
        for mode_channel in _direct_children(mode_element, "Channel"):
            zero_based_number = _parse_integer(mode_channel.attrib.get("Number"), -1)
            channel_name = (mode_channel.text or "").strip()
            if not channel_name or not 0 <= zero_based_number < 512:
                continue
            number = zero_based_number + 1
            _merge_channel(
                channels_by_number,
                _channel(
                    number,
                    channel_name,
                    0,
                    255,
                    channel_descriptions.get(channel_name, ""),
                ),
            )
        if not channels_by_number:
            continue
        channel_entries = [
            channels_by_number[number] for number in sorted(channels_by_number)
        ]
        modes.append({
            "id": None,
            "name": f"{fixture_name} – {mode_name}"[:120],
            "channel_count": max(channels_by_number),
            "channels": channel_entries,
        })

    if not modes:
        raise ValueError("In der QLC+-Fixture-Datei wurden keine importierbaren Modi gefunden.")
    return validate_article_modes(modes)


def parse_qlcplus_file(path: str | Path) -> list[dict]:
    source = Path(path)
    if source.stat().st_size > MAX_IMPORT_FILE_SIZE:
        raise ValueError("Die QLC+-Datei überschreitet die maximale Größe von 50 MB.")
    if source.stat().st_size > MAX_QLCPLUS_XML_SIZE:
        raise ValueError("Die QLC+-XML-Datei überschreitet die maximale Größe von 20 MB.")
    return _qlcplus_modes(source.read_bytes(), source.name)


def parse_dmx_import_file(path: str | Path) -> list[dict]:
    source = Path(path)
    if not source.is_file():
        raise ValueError("Die ausgewählte Datei wurde nicht gefunden.")
    if source.stat().st_size > MAX_IMPORT_FILE_SIZE:
        raise ValueError("Importdateien dürfen höchstens 50 MB groß sein.")
    extension = source.suffix.lower()
    mode_name = source.stem[:120] or "Importierter Modus"

    if extension == ".gdtf":
        return parse_gdtf_file(source)
    if extension == ".qxf":
        return parse_qlcplus_file(source)
    if extension in {".csv", ".tsv", ".txt"}:
        try:
            text = source.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            text = source.read_text(encoding="cp1252")
        return parse_dmx_text(text, mode_name)
    if extension == ".xlsx":
        workbook = load_workbook(source, read_only=True, data_only=True)
        modes = []
        try:
            for worksheet in workbook.worksheets:
                if worksheet.max_row > MAX_IMPORT_ROWS:
                    raise ValueError(
                        f"Das Excel-Blatt „{worksheet.title}“ enthält mehr als "
                        f"{MAX_IMPORT_ROWS} Zeilen."
                    )
                rows = []
                for row in worksheet.iter_rows(values_only=True):
                    rows.append(list(row))
                    if len(rows) > MAX_IMPORT_ROWS:
                        raise ValueError(
                            f"Das Excel-Blatt „{worksheet.title}“ enthält mehr als "
                            f"{MAX_IMPORT_ROWS} Zeilen."
                        )
                mode = _rows_to_mode(rows, str(worksheet.title)[:120])
                if mode:
                    modes.append(mode)
                if sum(len(item["channels"]) for item in modes) > MAX_IMPORT_ROWS:
                    raise ValueError(f"Eine Datei darf höchstens {MAX_IMPORT_ROWS} Kanäle enthalten.")
        finally:
            workbook.close()
        if not modes:
            raise ValueError("In der Excel-Datei wurden keine DMX-Kanaltabellen erkannt.")
        return validate_article_modes(modes)
    if extension == ".pdf":
        reader = PdfReader(source)
        if len(reader.pages) > MAX_PDF_PAGES:
            raise ValueError(f"PDF-Dateien dürfen höchstens {MAX_PDF_PAGES} Seiten enthalten.")
        pages = []
        text_size = 0
        for page in reader.pages:
            page_text = page.extract_text(extraction_mode="layout") or ""
            text_size += len(page_text)
            if text_size > 2 * 1024 * 1024:
                raise ValueError("Aus dem PDF wurden mehr als 2 MB Text extrahiert.")
            pages.append(page_text)
        text = "\n".join(pages)
        return parse_dmx_text(text, mode_name)
    raise ValueError(
        "Nicht unterstütztes Dateiformat. Unterstützt werden CSV, TSV, TXT, XLSX, PDF, GDTF und "
        "QLC+-Fixture-Dateien (.qxf). Bilder benötigen OCR und werden derzeit nicht importiert."
    )
