"""Lecture des fichiers GEDCOM (5.5 / 5.5.1 / 7), y compris les exports
Geneanet, Généatique, Heredis, Gramps…

Points gérés :
- détection de l'encodage (BOM, en-tête CHAR : UTF-8, ANSEL, ANSI, IBMPC,
  MACINTOSH, UNICODE) avec repli automatique ;
- lignes CONC / CONT ;
- individus : nom, prénom, sexe, naissance / baptême, décès / inhumation,
  photos (OBJE en ligne ou en enregistrement, chemins Windows, relatifs…) ;
- familles : conjoints, enfants, mariage, divorce ;
- archives .zip (export Geneanet / GEDZIP) contenant le .ged et les médias.
"""
from __future__ import annotations

import os
import re
import tempfile
import unicodedata
import zipfile
from dataclasses import dataclass, field

from .dates import parse_date
from .model import Database, Event, Family, Person

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tif", ".tiff", ".webp"}


# ---------------------------------------------------------------------------
# Encodage
# ---------------------------------------------------------------------------
_ANSEL_SPACING = {
    0xA1: "Ł", 0xA2: "Ø", 0xA3: "Đ", 0xA4: "Þ", 0xA5: "Æ", 0xA6: "Œ", 0xA7: "ʹ",
    0xA8: "·", 0xA9: "♭", 0xAA: "®", 0xAB: "±", 0xAC: "Ơ", 0xAD: "Ư", 0xAE: "ʼ",
    0xB0: "ʻ", 0xB1: "ł", 0xB2: "ø", 0xB3: "đ", 0xB4: "þ", 0xB5: "æ", 0xB6: "œ",
    0xB7: "ʺ", 0xB8: "ı", 0xB9: "£", 0xBA: "ð", 0xBC: "ơ", 0xBD: "ư", 0xBE: "□",
    0xBF: "■", 0xC0: "°", 0xC1: "ℓ", 0xC2: "℗", 0xC3: "©", 0xC4: "♯", 0xC5: "¿",
    0xC6: "¡", 0xC7: "ß", 0xC8: "€", 0xCF: "ß",
}
_ANSEL_COMBINING = {
    0xE0: "\u0309", 0xE1: "\u0300", 0xE2: "\u0301", 0xE3: "\u0302", 0xE4: "\u0303",
    0xE5: "\u0304", 0xE6: "\u0306", 0xE7: "\u0307", 0xE8: "\u0308", 0xE9: "\u030C",
    0xEA: "\u030A", 0xEB: "\uFE20", 0xEC: "\uFE21", 0xED: "\u0315", 0xEE: "\u030B",
    0xEF: "\u0310", 0xF0: "\u0327", 0xF1: "\u0328", 0xF2: "\u0323", 0xF3: "\u0324",
    0xF4: "\u0325", 0xF5: "\u0333", 0xF6: "\u0332", 0xF7: "\u0326", 0xF8: "\u031C",
    0xF9: "\u032E", 0xFA: "\uFE22", 0xFB: "\uFE23", 0xFE: "\u0313",
}


def decode_ansel(data: bytes) -> str:
    out: list[str] = []
    pending: list[str] = []
    for b in data:
        if b < 0x80:
            out.append(chr(b))
            if pending:
                out.extend(pending)
                pending = []
        elif b in _ANSEL_COMBINING:
            pending.append(_ANSEL_COMBINING[b])
        else:
            out.append(_ANSEL_SPACING.get(b, "\uFFFD"))
            if pending:
                out.extend(pending)
                pending = []
    return unicodedata.normalize("NFC", "".join(out))


def decode_gedcom_bytes(data: bytes) -> tuple[str, str]:
    """Retourne (texte, encodage détecté)."""
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8", errors="replace"), "UTF-8"
    if data.startswith(b"\xff\xfe") or data.startswith(b"\xfe\xff"):
        return data.decode("utf-16", errors="replace"), "UTF-16"
    if len(data) > 4 and data[0] == 0 and data[1] == ord("0"):
        return data.decode("utf-16-be", errors="replace"), "UTF-16"
    if len(data) > 4 and data[0] == ord("0") and data[1] == 0:
        return data.decode("utf-16-le", errors="replace"), "UTF-16"
    head = data[:65536]
    m = re.search(rb"^\s*1\s+CHAR\s+([^\r\n]+)", head, re.M)
    declared = m.group(1).strip().upper().decode("ascii", "ignore") if m else ""
    # De nombreux logiciels déclarent ANSI/ANSEL mais écrivent en UTF-8 :
    # si le contenu est de l'UTF-8 valide, on le privilégie.
    try:
        text = data.decode("utf-8")
        return text, "UTF-8" if declared in ("", "UTF-8", "UTF8") else f"UTF-8 (déclaré {declared})"
    except UnicodeDecodeError:
        pass
    if declared.startswith("ANSEL"):
        return decode_ansel(data), "ANSEL"
    if declared in ("IBMPC", "IBM PC", "IBM-PC", "DOS"):
        return data.decode("cp850", errors="replace"), "IBMPC"
    if declared.startswith("MAC"):
        return data.decode("mac_roman", errors="replace"), "MACINTOSH"
    if declared in ("UNICODE", "UTF-16"):
        return data.decode("utf-16", errors="replace"), "UTF-16"
    return data.decode("cp1252", errors="replace"), "ANSI (Windows-1252)"


# ---------------------------------------------------------------------------
# Analyse syntaxique
# ---------------------------------------------------------------------------
@dataclass
class Node:
    level: int
    tag: str
    value: str = ""
    xref: str | None = None
    children: list["Node"] = field(default_factory=list)

    def first(self, tag: str) -> "Node | None":
        for c in self.children:
            if c.tag == tag:
                return c
        return None

    def all(self, *tags: str) -> list["Node"]:
        return [c for c in self.children if c.tag in tags]

    def val(self, tag: str) -> str:
        n = self.first(tag)
        return n.value.strip() if n else ""


_LINE_RE = re.compile(r"^\s*(\d+)\s+(?:(@[^@]+@)\s+)?(\S+)(?: (.*))?$")


def parse_nodes(text: str) -> list[Node]:
    records: list[Node] = []
    stack: list[Node] = []
    for raw in text.splitlines():
        line = raw.rstrip("\r\n")
        if not line.strip():
            continue
        m = _LINE_RE.match(line)
        if not m:
            # ligne de continuation non conforme : on l'ajoute à la précédente
            if stack:
                stack[-1].value += "\n" + line.strip()
            continue
        level = int(m.group(1))
        xref = m.group(2)
        tag = m.group(3).upper()
        value = m.group(4) or ""
        if tag in ("CONC", "CONT") and stack:
            # rattaché au nœud du niveau inférieur
            while stack and stack[-1].level >= level:
                stack.pop()
            if stack:
                parent = stack[-1]
                parent.value += ("\n" if tag == "CONT" else "") + value
            continue
        node = Node(level, tag, value, xref)
        while stack and stack[-1].level >= level:
            stack.pop()
        if stack:
            stack[-1].children.append(node)
        else:
            records.append(node)
        stack.append(node)
    return records


# ---------------------------------------------------------------------------
# Conversion en modèle
# ---------------------------------------------------------------------------
def _split_name(value: str) -> tuple[str, str]:
    value = value.strip()
    if "/" in value:
        m = re.match(r"^(.*?)/(.*?)/(.*)$", value)
        if m:
            given = (m.group(1) + " " + m.group(3)).strip()
            return " ".join(given.split()), m.group(2).strip()
        given, _, sur = value.partition("/")
        return given.strip(), sur.strip()
    return value, ""


def _event(node: Node | None) -> Event | None:
    if node is None:
        return None
    date = parse_date(node.val("DATE"))
    place = node.val("PLAC")
    if not place:
        addr = node.first("ADDR")
        if addr is not None:
            place = addr.val("CITY") or addr.value.strip()
    ev = Event(date, " ".join(place.split()))
    return None if ev.is_empty else ev


def _clean_xref(x: str) -> str:
    return x.strip().strip("@")


def _media_files(node: Node, objects: dict[str, Node]) -> list[tuple[str, bool]]:
    """Retourne les fichiers (chemin, principal?) d'un nœud OBJE."""
    target = node
    if node.value.strip().startswith("@"):
        target = objects.get(_clean_xref(node.value))
        if target is None:
            return []
    prim = target.val("_PRIM").upper().startswith("Y") or node.val("_PRIM").upper().startswith("Y")
    files = []
    for f in target.all("FILE"):
        path = f.value.strip()
        form = (f.val("FORM") or target.val("FORM")).lower()
        if path:
            files.append((path, prim, form))
    out = []
    for path, prim, form in files:
        ext = os.path.splitext(path.split("?")[0])[1].lower()
        if ext in IMAGE_EXT or form in ("jpg", "jpeg", "png", "gif", "bmp", "tif", "tiff",
                                         "image/jpeg", "image/png", "image/gif", "webp"):
            out.append((path, prim))
    return out


def build_database(records: list[Node]) -> Database:
    db = Database()
    objects = {_clean_xref(r.xref): r for r in records if r.tag == "OBJE" and r.xref}
    head = next((r for r in records if r.tag == "HEAD"), None)
    if head:
        sour = head.first("SOUR")
        if sour:
            db.software = (sour.val("NAME") or sour.value).strip()

    for rec in records:
        if rec.tag == "INDI" and rec.xref:
            pid = _clean_xref(rec.xref)
            p = Person(pid)
            name_nodes = rec.all("NAME")
            if name_nodes:
                nn = name_nodes[0]
                for cand in name_nodes:
                    typ = cand.val("TYPE").lower()
                    if typ in ("birth", "naissance", ""):
                        nn = cand
                        break
                given, sur = _split_name(nn.value)
                p.given = nn.val("GIVN") or given
                p.surname = nn.val("SURN") or sur
                p.given = " ".join(p.given.replace(",", " ").split())
            sex = rec.val("SEX").upper()[:1]
            p.sex = sex if sex in ("M", "F") else "U"
            p.birth = _event(rec.first("BIRT"))
            p.baptism = _event(rec.first("BAPM") or rec.first("CHR"))
            p.death = _event(rec.first("DEAT"))
            p.burial = _event(rec.first("BURI") or rec.first("CREM"))
            famc_nodes = rec.all("FAMC")
            # parents biologiques en premier
            famc_nodes.sort(key=lambda n: 0 if n.val("PEDI").lower() in ("", "birth") else 1)
            p.famc = [_clean_xref(n.value) for n in famc_nodes if n.value.strip()]
            p.fams = [_clean_xref(n.value) for n in rec.all("FAMS") if n.value.strip()]
            media: list[tuple[str, bool]] = []
            for o in rec.all("OBJE"):
                media.extend(_media_files(o, objects))
            # Certains logiciels utilisent des balises propriétaires
            for tag in ("_PHOTO", "_PICT", "_IMAGE"):
                for n in rec.all(tag):
                    if n.value.strip().startswith("@"):
                        media.extend(_media_files(n, objects))
                    elif n.value.strip():
                        media.append((n.value.strip(), False))
            media.sort(key=lambda t: 0 if t[1] else 1)
            p.photo_refs = [m[0] for m in media]
            db.persons[pid] = p
        elif rec.tag == "FAM" and rec.xref:
            fid = _clean_xref(rec.xref)
            fam = Family(fid)
            h = rec.val("HUSB")
            w = rec.val("WIFE")
            fam.husband = _clean_xref(h) if h else None
            fam.wife = _clean_xref(w) if w else None
            fam.children = [_clean_xref(c.value) for c in rec.all("CHIL") if c.value.strip()]
            marr = rec.first("MARR")
            fam.marriage = _event(marr)
            if fam.marriage is None and marr is None:
                # à défaut de mariage : contrat, publication de bans…
                fam.marriage = _event(rec.first("MARC") or rec.first("MARB"))
            fam.divorced = rec.first("DIV") is not None
            db.families[fid] = fam

    # Cohérence : liens FAMC/FAMS manquants côté individus
    for fam in db.families.values():
        for sp in fam.spouses():
            p = db.persons.get(sp)
            if p and fam.id not in p.fams:
                p.fams.append(fam.id)
        for c in fam.children:
            p = db.persons.get(c)
            if p and fam.id not in p.famc:
                p.famc.append(fam.id)
    # Liens pendants
    for p in db.persons.values():
        p.famc = [f for f in p.famc if f in db.families]
        p.fams = [f for f in p.fams if f in db.families]
    return db


# ---------------------------------------------------------------------------
# Résolution des photos
# ---------------------------------------------------------------------------
class MediaResolver:
    def __init__(self, search_dirs: list[str]):
        self.search_dirs = [d for d in search_dirs if d and os.path.isdir(d)]
        self._index: dict[str, str] | None = None

    def _build_index(self) -> dict[str, str]:
        idx: dict[str, str] = {}
        count = 0
        for root_dir in self.search_dirs:
            for dirpath, dirnames, filenames in os.walk(root_dir):
                dirnames[:] = [d for d in dirnames if not d.startswith(".")]
                for fn in filenames:
                    if os.path.splitext(fn)[1].lower() in IMAGE_EXT:
                        idx.setdefault(fn.lower(), os.path.join(dirpath, fn))
                        count += 1
                if count > 200000:
                    return idx
        return idx

    def resolve(self, ref: str) -> str | None:
        ref = ref.strip()
        if not ref or re.match(r"^[a-z]+://", ref, re.I):
            if ref.lower().startswith("file://"):
                ref = ref[7:]
            else:
                return None  # médias distants (Geneanet en ligne) non téléchargés
        norm = ref.replace("\\", "/")
        if os.path.isfile(norm):
            return norm
        for d in self.search_dirs:
            cand = os.path.join(d, norm.lstrip("/"))
            if os.path.isfile(cand):
                return cand
        # Chemins Windows absolus (C:/…) ou relatifs inconnus : recherche par nom
        if self._index is None:
            self._index = self._build_index()
        base = os.path.basename(norm).lower()
        return self._index.get(base)


def resolve_photos(db: Database, extra_dirs: list[str] | None = None) -> None:
    dirs = list(db.media_dirs) + list(extra_dirs or [])
    resolver = MediaResolver(dirs)
    for p in db.persons.values():
        p.photos = []
        for ref in p.photo_refs:
            path = resolver.resolve(ref)
            if path and path not in p.photos:
                p.photos.append(path)


# ---------------------------------------------------------------------------
# Point d'entrée
# ---------------------------------------------------------------------------
def load_gedcom(path: str, extra_media_dirs: list[str] | None = None) -> Database:
    path = os.path.abspath(path)
    media_dirs: list[str] = []
    ged_path = path
    if zipfile.is_zipfile(path):
        tmp = tempfile.mkdtemp(prefix="geneatree_")
        with zipfile.ZipFile(path) as zf:
            zf.extractall(tmp)
        geds = []
        for dirpath, _, filenames in os.walk(tmp):
            for fn in filenames:
                if fn.lower().endswith((".ged", ".gedcom")):
                    full = os.path.join(dirpath, fn)
                    geds.append((os.path.getsize(full), full))
        if not geds:
            raise ValueError("L'archive ne contient aucun fichier GEDCOM (.ged).")
        ged_path = max(geds)[1]
        media_dirs = [os.path.dirname(ged_path), tmp]
    else:
        media_dirs = [os.path.dirname(path)]
    with open(ged_path, "rb") as fh:
        data = fh.read()
    text, enc = decode_gedcom_bytes(data)
    if not re.search(r"^\s*0\s+(@[^@]+@\s+)?(HEAD|INDI)", text[:4096], re.M):
        raise ValueError("Ce fichier ne semble pas être un fichier GEDCOM valide.")
    records = parse_nodes(text)
    db = build_database(records)
    db.source_path = path
    db.media_dirs = media_dirs
    db.warnings.append(f"Encodage : {enc}")
    resolve_photos(db, extra_media_dirs)
    return db
