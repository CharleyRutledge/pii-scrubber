"""Redact every part of a Word file, not only the text on the page.

A .docx is a zip of XML parts. Headers, footers, footnotes, comments, text
boxes, links, tracked changes, pictures and author details each live in
their own place and are all shared along with the file.
"""

import re
from pathlib import Path

from .html_tools import replace_spans

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_C = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"
_SPACE = "{http://www.w3.org/XML/1998/namespace}space"
_PARAGRAPHS = {_W + "p", _A + "p"}
_TEXT = {_W + "t", _A + "t"}
_GAPS = {_W + "tab": "\t", _W + "br": "\n", _W + "cr": "\n", _A + "br": "\n", _W + "noBreakHyphen": "-"}
_DELETED = {_W + "del", _W + "moveFrom"}
_PERSONAL_ATTRIBUTES = {"author", "initials", "userId"}
_WRITTEN_ATTRIBUTES = {"descr", "title", "alt", "tooltip", "displayText"}
_APP_FIELDS = {"Company", "Manager", "HyperlinkBase", "Template", "TitlesOfParts", "HeadingPairs", "HLinks"}
_CORE_FIELDS = ("author", "last_modified_by", "title", "subject", "comments", "keywords", "category", "identifier")


def redact_docx(path: Path, output_path: Path, scrubber, redact_image) -> None:
    """`redact_image(data, suffix)` returns a clean copy of a picture."""
    import docx
    from docx.oxml import parse_xml
    from lxml import etree

    document = docx.Document(str(path))
    for field in _CORE_FIELDS:
        setattr(document.core_properties, field, "")

    roots = []
    for part in document.part.package.iter_parts():
        for rel in part.rels.values():
            if rel.is_external:
                rel._target = "about:blank"
        root = getattr(part, "element", None)
        if root is None and part.content_type.endswith("xml") and part.blob:
            root = parse_xml(part.blob)
            roots.append((part, root))
        elif root is not None:
            roots.append((None, root))
        elif root is None:
            _redact_binary(part, redact_image)

    texts = []
    for _, root in roots:
        _remove_deleted(root)
        texts += ["".join(_shown(n) for n in nodes) for nodes in _paragraph_nodes(root)]
    scrubber.prepare(texts)

    for part, root in roots:
        name = str(part.partname) if part is not None else ""
        if name == "/docProps/core.xml":
            continue
        if name == "/docProps/custom.xml":
            for child in list(root):
                root.remove(child)
        if name == "/docProps/app.xml":
            for child in list(root):
                if etree.QName(child).localname in _APP_FIELDS:
                    root.remove(child)
        else:
            _redact_root(root, scrubber, everything=name.startswith("/customXml/item"))
        if part is not None:
            part._blob = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)

    document.save(str(output_path))


def _redact_binary(part, redact_image) -> None:
    name = str(part.partname)
    if part.content_type.startswith("image/"):
        part._blob = redact_image(part.blob, Path(name).suffix.lower())
    elif re.match(r"/word/(?:embeddings|printerSettings|activeX|vba)", name):
        part._blob = b""


def _remove_deleted(root) -> None:
    for element in [e for e in root.iter(*_DELETED) if e.find(_W + "r") is not None]:
        element.getparent().remove(element)


def _shown(node) -> str:
    return node.text or "" if node.tag in _TEXT else _GAPS[node.tag]


def _paragraph_nodes(root):
    """The text pieces of each paragraph. A text box sits inside another
    paragraph, so each piece belongs to the nearest one around it."""
    groups: dict = {}
    for node in root.iter(*_TEXT, *_GAPS):
        owner = next((a for a in node.iterancestors() if a.tag in _PARAGRAPHS), None)
        groups.setdefault(owner if owner is not None else node, []).append(node)
    return groups.values()


def _redact_root(root, scrubber, everything: bool) -> None:
    for nodes in _paragraph_nodes(root):
        pieces = [_shown(n) for n in nodes]
        text = "".join(pieces)
        if not text.strip():
            continue
        for node, old, new in zip(nodes, pieces, replace_spans(pieces, scrubber.entities(text))):
            if new == old:
                continue
            if node.tag in _TEXT:
                node.text = new
                node.set(_SPACE, "preserve")
            else:
                node.getparent().remove(node)
    for field in root.iter(_W + "instrText"):
        field.text = re.sub(r'(?<=HYPERLINK )\s*"[^"]*"', '"about:blank"', scrubber.rules(field.text or ""))
    for cached in root.iter(_C + "v"):
        cached.text = scrubber.text(cached.text or "")
    for element in root.iter():
        if not isinstance(element.tag, str):
            continue
        if everything and element.text and element.text.strip():
            element.text = scrubber.text(element.text)
        for key, value in element.attrib.items():
            local = key.rsplit("}", 1)[-1]
            if local in _PERSONAL_ATTRIBUTES:
                element.set(key, "")
            elif local in _WRITTEN_ATTRIBUTES or element.tag == _W + "docVar" and local == "val":
                element.set(key, scrubber.text(value))
