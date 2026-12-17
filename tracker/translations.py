"""Reading and compiling gettext translation catalogues without GNU gettext.

Django's ``compilemessages`` command needs the external ``msgfmt`` program,
which is not installed on most Windows machines. These small classes do the
same job in pure Python so the project can be set up with ``pip`` alone:

* ``PoEntry``   - one translatable message (singular or plural).
* ``PoCatalog`` - parses a ``.po`` file into entries and finds entries
                  that are missing or were only copied from the English.
* ``MoWriter``  - turns a catalogue into the binary ``.mo`` format that
                  Python's ``gettext`` module (and therefore Django) reads.
* ``MessageExtractor`` - finds every string marked for translation in the
                  templates and Python code, so a test can check that none of
                  them is missing from the catalogue.
"""

from __future__ import annotations

import array
import ast
import re
import struct
from dataclasses import dataclass, field
from pathlib import Path

MO_MAGIC = 0x950412DE
CONTEXT_SEPARATOR = "\x04"
# A translator writes "#, same-as-source" above an entry whose English text is
# meant to stay unchanged (a brand name, for example).
SAME_AS_SOURCE_FLAG = "same-as-source"
# Parts of a message that are never translated: placeholders, HTML tags and
# upper-case codes such as currency codes.
_NOT_WORDS = re.compile(r"%\(\w+\)[sd]|%%|\{\{.*?\}\}|<[^>]+>|\b[A-Z]{2,}\b")
_WORD = re.compile(r"[A-Za-z]{2,}")


def has_words(text: str) -> bool:
    """True if ``text`` contains English words that a translator should translate."""
    return bool(_WORD.search(_NOT_WORDS.sub(" ", text)))


class PoSyntaxError(ValueError):
    """The ``.po`` file is not valid."""

    def __init__(self, path, line_number: int, problem: str):
        super().__init__(f"{path}:{line_number}: {problem}")
        self.line_number = line_number


@dataclass
class PoEntry:
    msgid: str
    msgid_plural: str | None = None
    msgctxt: str | None = None
    msgstr: str = ""
    msgstr_plural: dict[int, str] = field(default_factory=dict)
    flags: set[str] = field(default_factory=set)

    @property
    def is_header(self) -> bool:
        return self.msgid == "" and self.msgctxt is None

    @property
    def is_fuzzy(self) -> bool:
        return "fuzzy" in self.flags

    @property
    def is_translated(self) -> bool:
        if self.msgid_plural is not None:
            return bool(self.msgstr_plural) and all(self.msgstr_plural.values())
        return bool(self.msgstr)

    @property
    def is_copy_of_source(self) -> bool:
        """The "translation" is just the English text pasted back in."""
        if not self.is_translated or SAME_AS_SOURCE_FLAG in self.flags:
            return False
        if self.msgid_plural is not None:
            sources = {self.msgid, self.msgid_plural}
            copied = all(text in sources for text in self.msgstr_plural.values())
        else:
            copied = self.msgstr == self.msgid
        return copied and has_words(self.msgid)

    @property
    def key(self) -> str:
        """The lookup key used inside a ``.mo`` file."""
        if self.msgctxt is not None:
            return f"{self.msgctxt}{CONTEXT_SEPARATOR}{self.msgid}"
        return self.msgid

    def mo_pair(self) -> tuple[bytes, bytes]:
        if self.msgid_plural is not None:
            original = f"{self.key}\0{self.msgid_plural}"
            translated = "\0".join(self.msgstr_plural[i] for i in sorted(self.msgstr_plural))
        else:
            original, translated = self.key, self.msgstr
        return original.encode("utf-8"), translated.encode("utf-8")


def _unquote(text: str, path, line_number: int) -> str:
    text = text.strip()
    if len(text) < 2 or text[0] != '"' or text[-1] != '"':
        raise PoSyntaxError(path, line_number, f"expected a quoted string, got {text!r}")
    try:
        # A .po string uses the same escapes as a Python string literal.
        return ast.literal_eval(text)
    except (SyntaxError, ValueError) as exc:
        raise PoSyntaxError(path, line_number, f"bad string {text!r}") from exc


class PoCatalog:
    """All entries of one ``.po`` file."""

    def __init__(self, entries: list[PoEntry], path=None):
        self.entries = entries
        self.path = path

    @classmethod
    def from_file(cls, path) -> "PoCatalog":
        path = Path(path)
        return cls.parse(path.read_text(encoding="utf-8"), path=path)

    @classmethod
    def parse(cls, text: str, path=None) -> "PoCatalog":
        entries: list[PoEntry] = []
        current: PoEntry | None = None
        flags: set[str] = set()
        target: tuple[str, int | None] | None = None  # which field a "..." line continues

        def finish():
            nonlocal current
            if current is not None:
                entries.append(current)
            current = None

        for number, raw in enumerate(text.splitlines(), start=1):
            line = raw.strip()
            if not line:
                continue
            if line.startswith("#,"):
                flags |= {flag.strip() for flag in line[2:].split(",") if flag.strip()}
                continue
            if line.startswith("#"):
                continue
            keyword, _, rest = line.partition(" ")
            if line.startswith('"'):
                if current is None or target is None:
                    raise PoSyntaxError(path, number, "string continuation without a keyword")
                value = _unquote(line, path, number)
                name, index = target
                if name == "msgstr_plural":
                    current.msgstr_plural[index] += value
                else:
                    setattr(current, name, getattr(current, name) + value)
            elif keyword == "msgctxt":
                finish()
                current = PoEntry(msgid="", msgctxt=_unquote(rest, path, number), flags=flags)
                flags, target = set(), ("msgctxt", None)
            elif keyword == "msgid":
                if current is None or current.msgid or target != ("msgctxt", None):
                    finish()
                    current = PoEntry(msgid="", flags=flags)
                    flags = set()
                current.msgid = _unquote(rest, path, number)
                target = ("msgid", None)
            elif keyword == "msgid_plural" and current is not None:
                current.msgid_plural = _unquote(rest, path, number)
                target = ("msgid_plural", None)
            elif keyword == "msgstr" and current is not None:
                current.msgstr = _unquote(rest, path, number)
                target = ("msgstr", None)
            elif keyword.startswith("msgstr[") and keyword.endswith("]") and current is not None:
                try:
                    index = int(keyword[7:-1])
                except ValueError as exc:
                    raise PoSyntaxError(path, number, f"bad plural index in {keyword!r}") from exc
                current.msgstr_plural[index] = _unquote(rest, path, number)
                target = ("msgstr_plural", index)
            else:
                raise PoSyntaxError(path, number, f"unexpected line {raw!r}")
        finish()
        return cls(entries, path=path)

    @property
    def header(self) -> PoEntry | None:
        return next((entry for entry in self.entries if entry.is_header), None)

    def messages(self) -> list[PoEntry]:
        """Entries that are real messages (not the header)."""
        return [entry for entry in self.entries if not entry.is_header]

    def compilable(self) -> list[PoEntry]:
        """Entries that belong in the ``.mo`` file: the header plus finished translations."""
        return [
            entry
            for entry in self.entries
            if entry.is_header or (entry.is_translated and not entry.is_fuzzy)
        ]

    def copied_from_source(self) -> list[PoEntry]:
        """Entries whose translation is still the untranslated English text."""
        return [entry for entry in self.messages() if entry.is_copy_of_source]

    def lookup(self, msgid: str, msgctxt: str | None = None) -> PoEntry | None:
        for entry in self.entries:
            if entry.msgid == msgid and entry.msgctxt == msgctxt:
                return entry
        return None

    def duplicates(self) -> list[str]:
        seen, repeated = set(), []
        for entry in self.entries:
            if entry.key in seen:
                repeated.append(entry.key)
            seen.add(entry.key)
        return repeated


class MoWriter:
    """Writes a catalogue in the GNU ``.mo`` format (little-endian, no hash table)."""

    HEADER_SIZE = 7 * 4

    def __init__(self, catalog: PoCatalog):
        self.catalog = catalog

    def to_bytes(self) -> bytes:
        pairs = sorted(entry.mo_pair() for entry in self.catalog.compilable())
        originals = translations = b""
        positions = []
        for original, translated in pairs:
            positions.append((len(originals), len(original), len(translations), len(translated)))
            originals += original + b"\0"
            translations += translated + b"\0"

        count = len(pairs)
        originals_start = self.HEADER_SIZE + 16 * count
        translations_start = originals_start + len(originals)
        original_table, translation_table = [], []
        for orig_offset, orig_len, trans_offset, trans_len in positions:
            original_table += [orig_len, originals_start + orig_offset]
            translation_table += [trans_len, translations_start + trans_offset]

        header = struct.pack(
            "<Iiiiiii",
            MO_MAGIC,
            0,  # file format revision
            count,
            self.HEADER_SIZE,  # where the table of originals starts
            self.HEADER_SIZE + 8 * count,  # where the table of translations starts
            0,  # hash table size (not used)
            0,  # hash table offset
        )
        tables = array.array("i", original_table + translation_table)
        if struct.pack("=i", 1) != struct.pack("<i", 1):
            tables.byteswap()
        return header + tables.tobytes() + originals + translations

    def write(self, path) -> Path:
        path = Path(path)
        path.write_bytes(self.to_bytes())
        return path


def mo_path_for(po_path) -> Path:
    return Path(po_path).with_suffix(".mo")


# ---------------------------------------------------------------------------
# Finding the strings that are marked for translation
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class MarkedMessage:
    msgid: str
    msgid_plural: str | None = None
    msgctxt: str | None = None
    source: str = field(default="", compare=False)


_STRING = r"""(?:"([^"]*)"|'([^']*)')"""
_TRANSLATE_TAG = re.compile(r"\{%\s*(?:translate|trans)\s+" + _STRING + r"(?P<rest>[^%]*)%\}")
_UNDERSCORE = re.compile(r"\b_\(\s*" + _STRING + r"\s*\)")
_CONTEXT = re.compile(r"\bcontext\s+" + _STRING)
_BLOCK = re.compile(
    r"\{%\s*(?:blocktranslate|blocktrans)\b(?P<options>.*?)%\}(?P<body>.*?)"
    r"\{%\s*(?:endblocktranslate|endblocktrans)\s*%\}",
    re.DOTALL,
)
_PLURAL = re.compile(r"\{%\s*plural\s*%\}")
_VARIABLE = re.compile(r"\{\{\s*([\w.]+)\s*\}\}")
_TRIM = re.compile(r"\s*\n\s*")

PYTHON_FUNCTIONS = {
    # name: (index of msgctxt, index of msgid, index of msgid_plural)
    "_": (None, 0, None),
    "gettext": (None, 0, None),
    "gettext_lazy": (None, 0, None),
    "gettext_noop": (None, 0, None),
    "ngettext": (None, 0, 1),
    "ngettext_lazy": (None, 0, 1),
    "pgettext": (0, 1, None),
    "pgettext_lazy": (0, 1, None),
    "npgettext": (0, 1, 2),
    "npgettext_lazy": (0, 1, 2),
}


def _first(match, start=1):
    return match.group(start) if match.group(start) is not None else match.group(start + 1)


def _block_msgid(text: str, trimmed: bool) -> str:
    """Rebuild the msgid Django uses for a ``{% blocktranslate %}`` body."""
    pieces, position = [], 0
    for variable in _VARIABLE.finditer(text):
        pieces.append(text[position:variable.start()].replace("%", "%%"))
        pieces.append(f"%({variable.group(1)})s")
        position = variable.end()
    pieces.append(text[position:].replace("%", "%%"))
    result = "".join(pieces)
    return _TRIM.sub(" ", result.strip()) if trimmed else result


class MessageExtractor:
    """Collects ``MarkedMessage`` objects from templates and Python modules."""

    def __init__(self, template_dirs, python_dirs, exclude_parts=("migrations", "tests")):
        self.template_dirs = [Path(d) for d in template_dirs]
        self.python_dirs = [Path(d) for d in python_dirs]
        self.exclude_parts = set(exclude_parts)

    def messages(self) -> set[MarkedMessage]:
        found: set[MarkedMessage] = set()
        for folder in self.template_dirs:
            for path in sorted(folder.rglob("*.html")):
                found |= self.from_template(path.read_text(encoding="utf-8"), source=str(path))
        for folder in self.python_dirs:
            for path in sorted(folder.rglob("*.py")):
                if self.exclude_parts & set(path.parts):
                    continue
                found |= self.from_python(path.read_text(encoding="utf-8"), source=str(path))
        return found

    @staticmethod
    def from_template(text: str, source: str = "") -> set[MarkedMessage]:
        found = set()
        for match in _TRANSLATE_TAG.finditer(text):
            context = _CONTEXT.search(match.group("rest"))
            found.add(MarkedMessage(_first(match), msgctxt=_first(context) if context else None, source=source))
        for match in _BLOCK.finditer(text):
            options, body = match.group("options"), match.group("body")
            trimmed = "trimmed" in options.split()
            context = _CONTEXT.search(options)
            parts = _PLURAL.split(body, maxsplit=1)
            singular = parts[0]
            plural = parts[1] if len(parts) == 2 else None
            found.add(
                MarkedMessage(
                    _block_msgid(singular, trimmed),
                    msgid_plural=_block_msgid(plural, trimmed) if plural is not None else None,
                    msgctxt=_first(context) if context else None,
                    source=source,
                )
            )
        for match in _UNDERSCORE.finditer(text):
            found.add(MarkedMessage(_first(match), source=source))
        return found

    @staticmethod
    def from_python(text: str, source: str = "") -> set[MarkedMessage]:
        found = set()
        for node in ast.walk(ast.parse(text)):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", None)
            if name not in PYTHON_FUNCTIONS:
                continue
            ctx_index, id_index, plural_index = PYTHON_FUNCTIONS[name]

            def literal(index):
                if index is None or index >= len(node.args):
                    return None
                arg = node.args[index]
                return arg.value if isinstance(arg, ast.Constant) and isinstance(arg.value, str) else None

            msgid = literal(id_index)
            if msgid is None:
                continue
            found.add(
                MarkedMessage(
                    msgid,
                    msgid_plural=literal(plural_index),
                    msgctxt=literal(ctx_index),
                    source=f"{source}:{node.lineno}",
                )
            )
        return found

    def missing_from(self, catalog: PoCatalog) -> list[MarkedMessage]:
        """Marked messages that have no finished translation in ``catalog``."""
        missing = []
        ordered = sorted(self.messages(), key=lambda m: (m.msgid, m.msgid_plural or "", m.msgctxt or ""))
        for message in ordered:
            entry = catalog.lookup(message.msgid, message.msgctxt)
            if entry is None or not entry.is_translated or entry.is_fuzzy:
                missing.append(message)
        return missing
