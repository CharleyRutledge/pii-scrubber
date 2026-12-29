"""HTML text extraction and redaction without a full HTML parser.

Text is read the way a browser shows it: entities such as `&#64;` are
decoded, and words split by inline tags such as <b> are joined. Comments and
scripts are removed, because they can hold anything and nobody sees them.
"""

import base64
import binascii
import html
import re

_COMMENT = r"<!--.*?(?:-->|\Z)"
_TOKEN = re.compile(
    rf"({_COMMENT}|<script\b[^>]*>.*?(?:</script\s*>|\Z)|<style\b[^>]*>.*?(?:</style\s*>|\Z)"
    r"|<(?=[a-zA-Z/!?])(?:\"[^\"]*\"|'[^']*'|[^'\">])*>)",
    re.IGNORECASE | re.DOTALL,
)
_DROPPED = re.compile(r"<(?:!--|script\b)", re.IGNORECASE)
_INLINE = re.compile(
    r"</?(?:a|abbr|b|bdi|bdo|cite|code|data|em|font|i|ins|kbd|mark|q|s|small|span|strong|sub|sup|time|u|wbr)\b",
    re.IGNORECASE,
)
_ATTRIBUTE = re.compile(r"""([^\s"'<>/=]+)(\s*=\s*)("[^"]*"|'[^']*'|[^\s"'>]+)""")
_WRITTEN = {"alt", "title", "value", "placeholder", "aria-label", "summary", "label"}
_LEFT_ALONE = {"class", "style", "id", "d", "points", "viewbox", "transform", "integrity", "xmlns", "srcset"}
_DESCRIBING_META = re.compile(r"\b(?:author|creator|publisher|description|keywords|title|copyright)\b", re.IGNORECASE)
_DATA_IMAGE = re.compile(r"data:image/(png|jpe?g|gif|webp|bmp);base64,(.*)", re.IGNORECASE | re.DOTALL)


def split_html_segments(markup: str) -> list[tuple[bool, str]]:
    """Split HTML into (is_markup, segment) pairs. Comments, scripts and
    styles are one piece of markup each, including what is inside them."""
    return [(i % 2 == 1, piece) for i, piece in enumerate(_TOKEN.split(markup)) if piece]


def extract_html_text(markup: str) -> str:
    return "".join(html.unescape(seg) for is_markup, seg in split_html_segments(markup) if not is_markup)


def replace_spans(pieces: list[str], entities) -> list[str]:
    """Replace entities found in the joined `pieces`, keeping the pieces apart.
    The label goes where the entity starts."""
    out, start = [], 0
    for piece in pieces:
        end, cursor, parts = start + len(piece), start, []
        for e in entities:
            if e.end <= start or e.start >= end:
                continue
            parts.append(piece[cursor - start:max(e.start, start) - start])
            if e.start >= start:
                parts.append(f"[{e.label}]")
            cursor = min(e.end, end)
        parts.append(piece[cursor - start:])
        out.append("".join(parts))
        start = end
    return out


def redact_html(markup: str, scrubber, redact_image=None) -> str:
    """`redact_image(data, suffix)` cleans images stored in the page itself."""
    segments = [s for s in split_html_segments(markup) if not (s[0] and _DROPPED.match(s[1]))]
    blocks: list[list[int]] = [[]]
    for i, (is_markup, segment) in enumerate(segments):
        if not is_markup:
            blocks[-1].append(i)
        elif not _INLINE.match(segment) and blocks[-1]:
            blocks.append([])
    shown = {i: html.unescape(segments[i][1]) for block in blocks for i in block}
    joined = ["".join(shown[i] for i in block) for block in blocks]
    scrubber.prepare(joined)

    out = [_redact_tag(seg, scrubber, redact_image) if is_markup else seg for is_markup, seg in segments]
    for block, text in zip(blocks, joined):
        entities = scrubber.entities(text) if text.strip() else []
        for i, new in zip(block, replace_spans([shown[i] for i in block], entities)):
            if new != shown[i]:
                out[i] = html.escape(new, quote=False)
    return "".join(out)


def _redact_tag(tag: str, scrubber, redact_image) -> str:
    if not re.match(r"<[a-zA-Z]", tag) or re.match(r"<style\b", tag, re.IGNORECASE):
        return tag
    name = re.match(r"<([a-zA-Z0-9:-]+)", tag).group(1).lower()

    def replace(m: re.Match) -> str:
        attribute, raw = m.group(1).lower(), m.group(3)
        value = html.unescape(raw[1:-1] if raw[0] in "\"'" else raw)
        if attribute in _LEFT_ALONE or not value.strip():
            return m.group()
        if image := _DATA_IMAGE.match(value):
            new = _redact_data_image(image, redact_image)
        elif attribute in {"href", "action", "formaction"} and name in {"a", "area", "form", "button", "input"}:
            new = "#" if re.match(r"\s*[a-z][a-z0-9+.-]*:|\s*//", value, re.IGNORECASE) else scrubber.rules(value)
        elif attribute in _WRITTEN or (name == "meta" and attribute == "content" and _DESCRIBING_META.search(tag)):
            new = scrubber.text(value)
        elif re.match(r"(?:https?:)?//", value):
            new = value if scrubber.rules(re.sub(r"^(?:https?:)?//", "", value)) == value.split("//", 1)[1] else "#"
        else:
            new = scrubber.rules(value)
        return m.group() if new == value else f'{m.group(1)}{m.group(2)}"{html.escape(new)}"'

    return _ATTRIBUTE.sub(replace, tag)


def _redact_data_image(image: re.Match, redact_image) -> str:
    if redact_image is None:
        return image.group()
    kind = image.group(1).lower()
    try:
        data = base64.b64decode(re.sub(r"\s", "", image.group(2)))
    except (binascii.Error, ValueError):
        return "#"
    return f"data:image/{kind};base64,{base64.b64encode(redact_image(data, '.' + kind)).decode()}"
