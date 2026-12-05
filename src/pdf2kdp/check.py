"""Validate an EPUB with epubcheck, or with structural checks when it is absent."""

from __future__ import annotations

import os
import posixpath
import re
import shutil
import subprocess
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree as ET

_OPF = "http://www.idpf.org/2007/opf"
_DC = "http://purl.org/dc/elements/1.1/"
_CONTAINER = "urn:oasis:names:tc:opendocument:xmlns:container"
_XHTML = "http://www.w3.org/1999/xhtml"
_MODIFIED_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
_MIMETYPE = b"application/epub+zip"


@dataclass
class CheckResult:
    """Outcome of ``pdf2kdp check``."""

    ok: bool
    messages: list[str] = field(default_factory=list)
    engine: str = "structural"


def check_epub(path: Path) -> CheckResult:
    """Validate ``path``. Uses epubcheck on PATH when it is installed."""

    path = Path(path)
    if not path.is_file():
        return CheckResult(False, [f"File not found: {path}"])
    external = _run_epubcheck(path)
    if external is not None:
        return external
    return _structural_check(path)


def _run_epubcheck(path: Path) -> CheckResult | None:
    executable = shutil.which("epubcheck")
    if executable:
        command = [executable, str(path)]
    else:
        jar = os.environ.get("EPUBCHECK_JAR")
        java = shutil.which("java")
        if not jar or not java or not Path(jar).is_file():
            return None
        command = [java, "-jar", jar, str(path)]
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return CheckResult(False, [f"epubcheck failed to run: {exc}"], "epubcheck")
    output = "\n".join(part.strip() for part in (completed.stdout, completed.stderr) if part and part.strip())
    if completed.returncode == 0:
        return CheckResult(True, [output or "epubcheck passed"], "epubcheck")
    lines = [line for line in output.splitlines() if line.strip()]
    return CheckResult(False, lines or [f"epubcheck exited {completed.returncode}"], "epubcheck")


def _structural_check(path: Path) -> CheckResult:
    errors: list[str] = []
    try:
        archive = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        return CheckResult(False, ["File is not a ZIP archive, so it is not an EPUB"])

    with archive:
        infos = archive.infolist()
        if not infos:
            return CheckResult(False, ["EPUB archive is empty"])
        _check_mimetype(path, infos[0], archive, errors)
        names = set(archive.namelist())
        opf_path = _container_opf(archive, names, errors)
        if opf_path is None:
            return CheckResult(False, errors or ["Missing package document"])
        _check_package(archive, names, opf_path, errors)
    return CheckResult(not errors, errors or ["structural checks passed"])


def _check_mimetype(path: Path, info: zipfile.ZipInfo, archive: zipfile.ZipFile, errors: list[str]) -> None:
    if info.filename != "mimetype":
        errors.append("The first ZIP entry must be uncompressed 'mimetype'")
        return
    if info.compress_type != zipfile.ZIP_STORED:
        errors.append("'mimetype' must be stored uncompressed")
    if info.extra:
        errors.append("'mimetype' must not have a ZIP extra field")
    if archive.read("mimetype") != _MIMETYPE:
        errors.append("mimetype content must be application/epub+zip")
    header = path.read_bytes()[:60]
    if len(header) >= 38 and header[30:38] != b"mimetype":
        errors.append("'mimetype' is not stored at the start of the ZIP local header")


def _container_opf(archive: zipfile.ZipFile, names: set[str], errors: list[str]) -> str | None:
    container_name = "META-INF/container.xml"
    if container_name not in names:
        errors.append("Missing META-INF/container.xml")
        return None
    try:
        root = ET.fromstring(archive.read(container_name))
    except ET.ParseError as exc:
        errors.append(f"container.xml is not well-formed XML: {exc}")
        return None
    rootfile = root.find(f".//{{{_CONTAINER}}}rootfile")
    if rootfile is None:
        errors.append("container.xml has no rootfile")
        return None
    full_path = rootfile.get("full-path") or ""
    media = rootfile.get("media-type") or ""
    if media != "application/oebps-package+xml":
        errors.append("container.xml rootfile media-type must be application/oebps-package+xml")
    if not full_path or full_path not in names:
        errors.append(f"Package document is missing from the archive: {full_path or '(empty)'}")
        return None
    return full_path


def _check_package(archive: zipfile.ZipFile, names: set[str], opf_path: str, errors: list[str]) -> None:
    try:
        package = ET.fromstring(archive.read(opf_path))
    except ET.ParseError as exc:
        errors.append(f"Package document is not well-formed XML: {exc}")
        return
    version = package.get("version") or ""
    if not version.startswith("3"):
        errors.append(f"Package version must be EPUB 3 (found {version or 'none'})")
    uid_name = package.get("unique-identifier")
    if not uid_name:
        errors.append("Package is missing unique-identifier")

    metadata = package.find(f"{{{_OPF}}}metadata")
    manifest = package.find(f"{{{_OPF}}}manifest")
    spine = package.find(f"{{{_OPF}}}spine")
    if metadata is None or manifest is None or spine is None:
        errors.append("Package document needs metadata, manifest, and spine")
        return

    titles = [element.text.strip() for element in metadata.findall(f"{{{_DC}}}title") if element.text and element.text.strip()]
    languages = [element.text.strip() for element in metadata.findall(f"{{{_DC}}}language") if element.text and element.text.strip()]
    if not titles:
        errors.append("Metadata is missing dc:title")
    if not languages:
        errors.append("Metadata is missing dc:language")
    identifiers = metadata.findall(f"{{{_DC}}}identifier")
    if uid_name and not any(
        element.get("id") == uid_name and (element.text or "").strip() for element in identifiers
    ):
        errors.append("dc:identifier with the package unique-identifier is missing")
    modified = [
        (element.text or "").strip()
        for element in metadata.findall(f"{{{_OPF}}}meta")
        if element.get("property") == "dcterms:modified"
    ]
    if not any(_MODIFIED_RE.match(value) for value in modified):
        errors.append("Metadata is missing dcterms:modified in YYYY-MM-DDThh:mm:ssZ form")

    base = posixpath.dirname(opf_path)
    items: dict[str, str] = {}
    nav_count = 0
    cover_count = 0
    for item in manifest.findall(f"{{{_OPF}}}item"):
        item_id = item.get("id") or ""
        href = item.get("href") or ""
        if not item_id or item_id in items:
            errors.append(f"Manifest item has a missing or duplicate id: {item_id or '(empty)'}")
            continue
        resolved = _resolve(base, href)
        if resolved is None:
            errors.append(f"Manifest href is invalid: {href}")
            continue
        if resolved not in names:
            errors.append(f"Manifest item is missing from the archive: {href}")
        items[item_id] = resolved
        properties = set((item.get("properties") or "").split())
        if "nav" in properties:
            nav_count += 1
        if "cover-image" in properties:
            cover_count += 1
            media = item.get("media-type") or ""
            if media not in {"image/jpeg", "image/png"}:
                errors.append("cover-image must be a JPEG or PNG")
    if nav_count != 1:
        errors.append("EPUB 3 requires exactly one manifest item with the nav property")
    if cover_count < 1:
        errors.append("Manifest is missing an item with the cover-image property")

    refs = [item.get("idref") or "" for item in spine.findall(f"{{{_OPF}}}itemref")]
    if not refs:
        errors.append("Spine has no items")
    for ref in refs:
        if ref not in items:
            errors.append(f"Spine references an unknown manifest id: {ref}")

    for resolved in items.values():
        if resolved.endswith((".xhtml", ".html")) and resolved in names:
            _check_xhtml(archive, resolved, names, errors)


def _check_xhtml(archive: zipfile.ZipFile, name: str, names: set[str], errors: list[str]) -> None:
    try:
        root = ET.fromstring(archive.read(name))
    except ET.ParseError as exc:
        errors.append(f"{name} is not well-formed XML: {exc}")
        return
    directory = posixpath.dirname(name)
    is_nav = name.endswith("nav.xhtml")
    if is_nav and not root.findall(f".//{{{_XHTML}}}a"):
        errors.append("Navigation document has no links")
    for element in root.iter():
        tag = element.tag.rsplit("}", 1)[-1]
        attribute = {"img": "src", "link": "href", "a": "href"}.get(tag)
        if attribute is None:
            continue
        href = element.get(attribute) or ""
        target = href.split("#", 1)[0]
        if not target:
            continue
        if target.startswith(("http://", "https://", "mailto:")):
            errors.append(f"{name} references a remote resource: {href}")
            continue
        resolved = _resolve(directory, target)
        if resolved is None or resolved not in names:
            errors.append(f"{name} references a missing file: {href}")


def _resolve(base: str, href: str) -> str | None:
    target = unquote(href.split("#", 1)[0])
    if not target or target.startswith(("/", "\\")) or "\\" in target:
        return None
    if ":" in target.split("/", 1)[0]:
        return None
    path = posixpath.normpath(posixpath.join(base, target))
    if path.startswith("../") or path == "..":
        return None
    return path
