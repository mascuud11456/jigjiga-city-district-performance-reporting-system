"""Compile .po files to .mo without needing GNU gettext installed."""
import ast
import struct
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand


def parse_po(text):
    entries, msgid, msgstr, cur = {}, None, None, None
    for raw in text.splitlines() + [""]:
        line = raw.strip()
        if line.startswith("msgid "):
            if msgid is not None:
                entries[msgid] = msgstr
            msgid, msgstr, cur = ast.literal_eval(line[6:]), "", "id"
        elif line.startswith("msgstr "):
            msgstr, cur = ast.literal_eval(line[7:]), "str"
        elif line.startswith('"'):
            if cur == "id":
                msgid += ast.literal_eval(line)
            else:
                msgstr += ast.literal_eval(line)
    if msgid is not None:
        entries[msgid] = msgstr
    return entries


def write_mo(entries, path):
    keys = sorted(entries)
    ids = b"".join(k.encode() + b"\0" for k in keys)
    strs = b"".join(entries[k].encode() + b"\0" for k in keys)
    n = len(keys)
    koffsets, voffsets, o = [], [], 0
    for k in keys:
        koffsets.append((len(k.encode()), o))
        o += len(k.encode()) + 1
    o = 0
    for k in keys:
        voffsets.append((len(entries[k].encode()), o))
        o += len(entries[k].encode()) + 1
    start = 7 * 4 + n * 16
    out = struct.pack("Iiiiiii", 0x950412DE, 0, n, 28, 28 + n * 8, 0, 0)
    out += b"".join(struct.pack("ii", ln, start + off) for ln, off in koffsets)
    out += b"".join(struct.pack("ii", ln, start + len(ids) + off) for ln, off in voffsets)
    Path(path).write_bytes(out + ids + strs)


class Command(BaseCommand):
    help = "Compile locale/*/LC_MESSAGES/*.po into .mo files"

    def handle(self, *args, **options):
        for po in Path(settings.BASE_DIR, "locale").rglob("*.po"):
            write_mo(parse_po(po.read_text(encoding="utf-8")), po.with_suffix(".mo"))
            self.stdout.write(f"compiled {po}")
