"""The types of a kernel as its compiler laid them out, read from the BTF its image carries:
the bytes a device running it shows as `/sys/kernel/btf/vmlinux`."""

import re
import struct
from typing import NamedTuple

MAGIC = b"\x9f\xeb"
HEADER = struct.Struct("<HBBIIIII")
RECORD = struct.Struct("<III")
MEMBER = struct.Struct("<III")
ARRAY = struct.Struct("<III")
PARAMETER = struct.Struct("<II")

INT, POINTER, ARRAY_OF, STRUCT, UNION, ENUM, FORWARD, TYPEDEF = range(1, 9)
VOLATILE, CONST, RESTRICT, FUNC, FUNC_PROTO, VAR, DATASEC, FLOAT = range(9, 17)
DECL_TAG, TYPE_TAG, ENUM64 = range(17, 20)
RECORDS = (STRUCT, UNION)
ENUMS = (ENUM, ENUM64)
DEFINED = (*RECORDS, *ENUMS)
QUALIFIERS = (VOLATILE, CONST, RESTRICT)
SIGNED, BOOL = 1 << 24, 2 << 24
# What follows a record of each kind: a fixed number of bytes, and so many more for each of
# its count.
FOLLOWING = {
    INT: (4, 0),
    POINTER: (0, 0),
    ARRAY_OF: (12, 0),
    STRUCT: (0, 12),
    UNION: (0, 12),
    ENUM: (0, 8),
    FORWARD: (0, 0),
    TYPEDEF: (0, 0),
    VOLATILE: (0, 0),
    CONST: (0, 0),
    RESTRICT: (0, 0),
    FUNC: (0, 0),
    FUNC_PROTO: (0, 8),
    VAR: (4, 0),
    DATASEC: (0, 12),
    FLOAT: (0, 0),
    DECL_TAG: (4, 0),
    TYPE_TAG: (0, 0),
    ENUM64: (0, 12),
}
INTEGERS = {
    1: ("signed char", "unsigned char"),
    2: ("short", "unsigned short"),
    4: ("int", "unsigned int"),
    8: ("long", "unsigned long"),
    16: ("__int128", "unsigned __int128"),
}
FLOATS = {4: "float", 8: "double"}
PAD = "    "


class Type(NamedTuple):
    """One record of the BTF: its kind and name; its size in bytes, or for the kinds that name
    another type, that type's number; what follows it for its own kind; and whether its
    members' offsets carry the size of a bit field."""

    kind: int
    name: str
    size: int
    rest: bytes
    fields: bool


class Types(dict[int, Type]):
    """The records of one BTF blob by number, 0 being void, and the blob's strings."""

    def __init__(self, blob: bytes) -> None:
        magic, version, _, header, type_at, type_size, string_at, _ = HEADER.unpack_from(blob)
        assert magic == int.from_bytes(MAGIC, "little") and version == 1, "this is no BTF"
        super().__init__({0: Type(0, "", 0, b"", False)})
        self.strings = blob[header + string_at :]
        at, end = header + type_at, header + type_at + type_size
        while at < end:
            name, info, size = RECORD.unpack_from(blob, at)
            kind, count = info >> 24 & 0x1F, info & 0xFFFF
            fixed, each = FOLLOWING[kind]
            width = fixed + each * count
            self[len(self)] = Type(
                kind,
                self.text(name),
                size,
                blob[at + RECORD.size : at + RECORD.size + width],
                bool(info >> 31),
            )
            at += RECORD.size + width
        assert at == end, "a record of the BTF runs past the end of its types"

    def text(self, at: int) -> str:
        return self.strings[at : self.strings.index(b"\0", at)].decode()


def _named(types: Types, at: int) -> str:
    """How the type ``at`` is called in C."""
    kind, name, size, rest, fields = types[at]
    if kind == INT:
        info = int.from_bytes(rest, "little")
        return "_Bool" if info & BOOL else INTEGERS[size][0 if info & SIGNED else 1]
    if kind == FLOAT:
        return FLOATS[size]
    if kind in RECORDS or kind == FORWARD:
        union = kind == UNION or (kind == FORWARD and not fields)
        return f"{'union' if union else 'struct'} {name or '<anonymous>'}"
    if kind in ENUMS:
        return f"enum {name or '<anonymous>'}"
    return "void" if at == 0 else name


def _direct(name: str) -> str:
    """A declarator about to take the suffix of an array or of a function, in parentheses
    where the suffix would else belong to what it points at."""
    return f"({name})" if name.startswith("*") else name


def _declare(types: Types, at: int, name: str) -> str:
    """The C that declares ``name``, a declarator or nothing at all, to be of the type ``at``."""
    kind, _, target, rest, _ = types[at]
    if kind == POINTER:
        return _declare(types, target, f"*{name}")
    if kind == ARRAY_OF:
        element, _, count = ARRAY.unpack(rest)
        return _declare(types, element, f"{_direct(name)}[{count}]")
    if kind == FUNC_PROTO:
        listed = ", ".join(_declare(types, of, "") for _, of in PARAMETER.iter_unpack(rest))
        return _declare(types, target, f"{_direct(name)}({listed or 'void'})")
    if kind in QUALIFIERS:
        return _declare(types, target, name)
    return f"{_named(types, at)}{' ' if name else ''}{name}"


def _definition(
    types: Types,
    at: int,
    base: int = 0,
    indent: str = "",
    under: str = "",
    member: str = "",
    suffix: str = "",
) -> list[str]:
    """The struct, union, or enum ``at`` as C. A member of it comes to a line with where it
    sits, in bytes from the start of the outermost type, in a comment at the end of the line;
    a member whose type is one of these without a name is written in its place. ``under`` is
    the typedef a type without a name of its own is defined under; ``member`` and ``suffix``
    are the member whose type it is, and what follows the member's name, when it is written in
    the place of that member."""
    kind, name, size, rest, fields = types[at]
    if kind in ENUMS:
        if kind == ENUM:
            values = [(types.text(n), value) for n, value in struct.iter_unpack("<Ii", rest)]
        else:
            values = [
                (types.text(n), low | high << 32)
                for n, low, high in struct.iter_unpack("<IIi", rest)
            ]
        head = f"{indent}enum {name or ''}".rstrip()
        return [
            f"typedef {head} {{" if under else f"{head} {{",
            *(f"{indent}{PAD}{named} = {value}," for named, value in values),
            _closed(indent, under or member, suffix),
        ]
    where = f"at {base}, " if indent else ""
    own = f"{'union' if kind == UNION else 'struct'}{f' {name}' if name else ''}"
    lines = [f"{indent}{'typedef ' if under else ''}{own} {{    /* {where}{size} bytes */"]
    for name_at, target, offset in MEMBER.iter_unpack(rest):
        named, place = types.text(name_at), base + offset // 8
        if fields and offset >> 24:
            lines.append(
                f"{indent}{PAD}{_declare(types, target, named)} : {offset >> 24};"
                f"    /* bit {base * 8 + (offset & 0xFFFFFF)} */"
            )
            continue
        definition, array = types[target], ""
        if definition.kind == ARRAY_OF and not types[ARRAY.unpack(definition.rest)[0]].name:
            element, _, count = ARRAY.unpack(definition.rest)
            definition, target, array = types[element], element, f"[{count}]"
        if definition.kind in DEFINED and not definition.name:
            lines += _definition(types, target, place, indent + PAD, member=named, suffix=array)
        else:
            lines.append(f"{indent}{PAD}{_declare(types, target, named)};    /* {place} */")
    return [*lines, _closed(indent, under or member, suffix)]


def _closed(indent: str, called: str, suffix: str) -> str:
    return f"{indent}}} {called}{suffix};" if called else f"{indent}}};"


SAID = """/* The types of a kernel as its compiler laid them out, read from the BTF of its image.
   A member comes to a line, with where it sits in the comment at the end of the line: in
   bytes from the start of its outermost type, or in bits for a bit field. This is a listing
   to search in, not a header to include. */

/* Typedefs */
"""


def listing(blob: bytes) -> str:
    """Every typedef, struct, union, and enum the BTF ``blob`` describes, as C with where
    every member sits: a listing to search in, not a header to compile against."""
    types = Types(blob)
    typedefs: list[str] = []
    definitions: list[str] = []
    written: set[tuple[str, ...]] = set()
    for at, (kind, name, size, _, _) in enumerate(types.values()):
        if kind == TYPEDEF:
            unnamed = types[size].kind in DEFINED and not types[size].name
            typedefs += (
                _definition(types, size, under=name)
                if unnamed
                else [f"typedef {_declare(types, size, name)};"]
            )
        elif kind in DEFINED and name:
            # The BTF of a kernel built of many parts defines some types twice, alike.
            if (lines := tuple(_definition(types, at))) not in written:
                definitions += lines
                written.add(lines)
    joined = "\n".join([*typedefs, "", "/* Structs, unions, and enums */", "", *definitions])
    return f"{SAID}\n{joined}\n"


def in_image(image: bytes) -> bytes:
    """The BTF that a kernel ``image`` carries uncompressed: the one place its header is."""
    found: list[bytes] = []
    for match in re.finditer(MAGIC, image):
        at = match.start()
        if at + HEADER.size > len(image):
            continue
        _, version, _, header, type_at, _, string_at, string_size = HEADER.unpack_from(image, at)
        if version == 1 and header == HEADER.size and type_at == 0:
            found.append(image[at : at + header + string_at + string_size])
    assert len(found) == 1, f"the kernel image holds the header of a BTF in {len(found)} places"
    return found[0]
