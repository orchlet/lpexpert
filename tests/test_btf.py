"""The types of a kernel as the BTF in its image tells them."""

import struct
import unittest

from lpexpert import btf


class Blob:
    """A BTF blob, built a type at a time as a test names them."""

    def __init__(self) -> None:
        self.strings = bytearray(b"\0")
        self.types = bytearray()
        self.count = 0

    def word(self, name: str) -> int:
        """Where a string is in the blob, putting it there."""
        at = len(self.strings)
        self.strings += name.encode() + b"\0"
        return at

    def add(
        self,
        kind: int,
        name: str = "",
        size: int = 0,
        *rest: int,
        count: int = 0,
        fields: bool = False,
    ) -> int:
        """Put in a type of ``kind``: named ``name``, of ``size`` bytes or of the type
        ``size``, with ``count`` members, and followed by the words ``rest``. Its number is
        returned."""
        self.count += 1
        info = kind << 24 | count | int(fields) << 31
        self.types += struct.pack("<III", self.word(name) if name else 0, info, size)
        self.types += struct.pack(f"<{len(rest)}I", *rest)
        return self.count

    def bytes(self) -> bytes:
        header = btf.HEADER.pack(
            0xEB9F, 1, 0, btf.HEADER.size, 0, len(self.types), len(self.types), len(self.strings)
        )
        return header + self.types + self.strings


def kernel() -> Blob:
    """The BTF of a kernel small enough to read whole: what the listing has to get right."""
    blob = Blob()
    INT = blob.add(btf.INT, "int", 4, 32 | btf.SIGNED)
    BYTE = blob.add(btf.INT, "DW_ATE_unsigned_8", 1, 8)
    POINT = blob.add(
        btf.STRUCT, "point", 16, blob.word("x"), INT, 0, blob.word("y"), INT, 32, count=2
    )
    AT_POINT = blob.add(btf.POINTER, "", POINT)
    BYTES = blob.add(btf.ARRAY_OF, "", 0, BYTE, INT, 4)
    blob.add(
        btf.STRUCT,
        "frame",
        24,
        blob.word("origin"),
        POINT,
        0,
        blob.word("flags"),
        INT,
        3 << 24 | 160,
        blob.word("spare"),
        INT,
        5 << 24 | 163,
        count=3,
        fields=True,
    )
    AT_NOTHING = blob.add(btf.POINTER, "", 0)
    PAIR = blob.add(
        btf.UNION, "", 8, blob.word("data"), AT_NOTHING, 0, blob.word("raw"), BYTES, 0, count=2
    )
    blob.add(btf.STRUCT, "holder", 16, 0, PAIR, 0, blob.word("next"), AT_POINT, 64, count=2)
    COUNTER = blob.add(btf.STRUCT, "", 4, blob.word("value"), INT, 0, count=1)
    blob.add(btf.TYPEDEF, "counter_t", COUNTER)
    blob.add(btf.TYPEDEF, "byte_t", BYTE)
    blob.add(btf.TYPEDEF, "bytes_t", BYTES)
    blob.add(btf.TYPEDEF, "point_t", POINT)
    blob.add(
        btf.ENUM,
        "color",
        4,
        blob.word("RED"),
        0,
        blob.word("GREEN"),
        1,
        blob.word("NEG"),
        0xFFFFFFFF,
        count=3,
    )
    blob.add(btf.ENUM64, "big", 8, blob.word("ONE"), 0, 1, count=1)
    GO = blob.add(btf.FUNC_PROTO, "", INT, 0, AT_POINT, count=1)
    AT_GO = blob.add(btf.POINTER, "", GO)
    MODULE = blob.add(btf.FORWARD, "module", fields=True)
    AT_MODULE = blob.add(btf.POINTER, "", MODULE)
    blob.add(
        btf.STRUCT, "ops", 16, blob.word("go"), AT_GO, 0, blob.word("owner"), AT_MODULE, 64, count=2
    )
    ROW = blob.add(btf.ARRAY_OF, "", 0, INT, INT, 4)
    AT_ROW = blob.add(btf.POINTER, "", ROW)
    AT_AT_ROW = blob.add(btf.POINTER, "", AT_ROW)
    blob.add(
        btf.STRUCT,
        "grid",
        16,
        blob.word("rows"),
        AT_ROW,
        0,
        blob.word("cells"),
        AT_AT_ROW,
        64,
        count=2,
    )
    # The same struct again, as a kernel built of many parts has it: it is listed once.
    blob.add(btf.STRUCT, "point", 16, blob.word("x"), INT, 0, blob.word("y"), INT, 32, count=2)
    MODE = blob.add(btf.ENUM, "", 4, blob.word("OFF"), 0, blob.word("ON"), 1, count=2)
    blob.add(btf.TYPEDEF, "mode_t", MODE)
    TAG = blob.add(
        btf.STRUCT, "", 4, blob.word("id"), BYTE, 0, blob.word("proto"), BYTE, 16, count=2
    )
    TAGS = blob.add(btf.ARRAY_OF, "", 0, TAG, INT, 2)
    blob.add(btf.STRUCT, "path", 8, blob.word("vlan"), TAGS, 0, count=1)
    KIND = blob.add(btf.ENUM, "", 4, blob.word("KIND_A"), 0, count=1)
    blob.add(btf.STRUCT, "thing", 8, blob.word("kind"), KIND, 0, count=1)
    READ_ONLY = blob.add(btf.CONST, "", POINT)
    AT_READ_ONLY = blob.add(btf.POINTER, "", READ_ONLY)
    blob.add(btf.STRUCT, "watcher", 8, blob.word("at"), AT_READ_ONLY, 0, count=1)
    return blob


LISTED = """\
/* The types of a kernel as its compiler laid them out, read from the BTF of its image.
   A member comes to a line, with where it sits in the comment at the end of the line: in
   bytes from the start of its outermost type, or in bits for a bit field. This is a listing
   to search in, not a header to include. */

/* Typedefs */

typedef struct {    /* 4 bytes */
    int value;    /* 0 */
} counter_t;
typedef unsigned char byte_t;
typedef unsigned char bytes_t[4];
typedef struct point point_t;
typedef enum {
    OFF = 0,
    ON = 1,
} mode_t;

/* Structs, unions, and enums */

struct point {    /* 16 bytes */
    int x;    /* 0 */
    int y;    /* 4 */
};
struct frame {    /* 24 bytes */
    struct point origin;    /* 0 */
    int flags : 3;    /* bit 160 */
    int spare : 5;    /* bit 163 */
};
struct holder {    /* 16 bytes */
    union {    /* at 0, 8 bytes */
        void *data;    /* 0 */
        unsigned char raw[4];    /* 0 */
    };
    struct point *next;    /* 8 */
};
enum color {
    RED = 0,
    GREEN = 1,
    NEG = -1,
};
enum big {
    ONE = 4294967296,
};
struct ops {    /* 16 bytes */
    int (*go)(struct point *);    /* 0 */
    struct module *owner;    /* 8 */
};
struct grid {    /* 16 bytes */
    int (*rows)[4];    /* 0 */
    int (**cells)[4];    /* 8 */
};
struct path {    /* 8 bytes */
    struct {    /* at 0, 4 bytes */
        unsigned char id;    /* 0 */
        unsigned char proto;    /* 2 */
    } vlan[2];
};
struct thing {    /* 8 bytes */
    enum {
        KIND_A = 0,
    } kind;
};
struct watcher {    /* 8 bytes */
    struct point *at;    /* 0 */
};
"""


class ListingTests(unittest.TestCase):
    def test_every_type_is_listed_as_c_with_where_each_of_its_members_sits(self):
        self.assertEqual(btf.listing(kernel().bytes()), LISTED)


class ImageTests(unittest.TestCase):
    def test_the_btf_is_cut_out_of_a_kernel_image_by_its_header(self):
        built = kernel().bytes()
        # The image starts as an EFI application, and another version of BTF may look alike.
        stale = btf.HEADER.pack(0xEB9F, 2, 0, btf.HEADER.size, 0, 0, 0, 0)
        image = b"MZ" + stale + bytes(64) + built + b"\x9f\xeb\x01"
        self.assertEqual(btf.in_image(image), built)

    def test_an_image_that_carries_no_btf_or_more_than_one_is_refused(self):
        for image in (b"MZ" + bytes(64), kernel().bytes() * 2):
            with self.subTest(image=len(image)), self.assertRaises(AssertionError):
                btf.in_image(image)

    def test_what_is_no_btf_is_refused(self):
        with self.assertRaises(AssertionError):
            btf.Types(bytes(64))


if __name__ == "__main__":
    unittest.main()
