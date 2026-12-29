"""The parts of a PDF that aren't text or pictures on the page.

Author details, comments, form fields, links, bookmarks, attachments, hidden
layers and descriptions for screen readers are all shared with the file, so
they are removed or turned into normal page text that is then redacted.
"""

import re

_SPOKEN = ("ActualText", "Alt")
_SPOKEN_TEXT = re.compile(rb"/(ActualText|Alt|E)\s*(\((?:\\.|[^\\()]|\((?:\\.|[^\\()])*\))*\)|<[0-9A-Fa-f\s]*>)", re.DOTALL)
_JPEG_DETAILS = {0xE1, 0xED, 0xFE}


def reveal(doc) -> None:
    """Turn form fields and comments into page text, and hidden layers on,
    so that everything can be read. Layers are only on in memory.

    Text for screen readers goes first: it is read in place of what the page
    shows, so the text under it would be missed.
    """
    doc.bake()
    for xref in range(1, doc.xref_length()):
        _remove_spoken(doc, xref)
    for layer in doc.layer_ui_configs():
        if not layer["on"] and not layer["locked"]:
            doc.set_layer_ui_config(layer["number"], 1)


def remove_hidden(doc, scrub_text) -> None:
    """Remove everything personal that isn't on a page."""
    for page in doc:
        for link in page.get_links():
            if link.get("uri") or link.get("file"):
                page.delete_link(link)
    for i, entry in enumerate(doc.get_toc(simple=False)):
        title = scrub_text(entry[1])
        if title != entry[1]:
            doc.set_toc_item(i, title=title)
    for name in list(doc.embfile_names()):
        doc.embfile_del(name)
    doc.set_metadata({})
    doc.del_xml_metadata()
    catalog = doc.pdf_catalog()
    for key in ("OpenAction", "AA", "Names/JavaScript", "Names/EmbeddedFiles", "PieceInfo", "Collection", "AF"):
        parent = key.split("/")[0]
        if doc.xref_get_key(catalog, parent)[0] != "null":
            doc.xref_set_key(catalog, key, "null")
    for xref in range(1, doc.xref_length()):
        _clean_object(doc, xref)


def _remove_spoken(doc, xref: int) -> None:
    keys = doc.xref_get_keys(xref)
    for key in _SPOKEN:
        if key in keys:
            doc.xref_set_key(xref, key, "null")
    if not doc.xref_is_stream(xref) or "Length1" in keys or doc.xref_get_key(xref, "Subtype")[1] == "/Image":
        return
    stream = doc.xref_stream(xref)
    if stream and b"BDC" in stream and _SPOKEN_TEXT.search(stream):
        doc.update_stream(xref, _SPOKEN_TEXT.sub(b"", stream))


def _clean_object(doc, xref: int) -> None:
    keys = doc.xref_get_keys(xref)
    for key in ("PieceInfo", "Metadata", "Thumb", "LastModified"):
        if key in keys:
            doc.xref_set_key(xref, key, "null")
    if "T" in keys and doc.xref_get_key(xref, "S")[0] == "name" and "P" in keys:
        doc.xref_set_key(xref, "T", "null")
    if "Filter" in keys and doc.xref_get_key(xref, "Subtype")[1] == "/Image" \
            and doc.xref_get_key(xref, "Filter")[1] == "/DCTDecode":
        _clean_jpeg(doc, xref)


def _clean_jpeg(doc, xref: int) -> None:
    raw = doc.xref_stream_raw(xref)
    clean = strip_jpeg_details(raw)
    if clean != raw:
        parms = doc.xref_get_key(xref, "DecodeParms")
        doc.update_stream(xref, clean, compress=False)
        doc.xref_set_key(xref, "Filter", "/DCTDecode")
        if parms[0] != "null":
            doc.xref_set_key(xref, "DecodeParms", parms[1])


def strip_jpeg_details(data: bytes) -> bytes:
    """Drop camera details, location and comments without touching the picture."""
    if data[:2] != b"\xff\xd8":
        return data
    out, i = [data[:2]], 2
    while i + 4 <= len(data) and data[i] == 0xFF:
        marker = data[i + 1]
        if marker == 0xDA:
            break
        end = i + 2 + int.from_bytes(data[i + 2:i + 4], "big")
        if marker not in _JPEG_DETAILS:
            out.append(data[i:end])
        i = end
    return b"".join(out) + data[i:]
