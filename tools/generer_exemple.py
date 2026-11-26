#!/usr/bin/env python3
"""Génère samples/famille_exemple.ged : une famille fictive couvrant les cas
du cahier des charges (unions multiples de la racine et des ascendants,
branches collatérales, parent isolé, dates approximatives ou
républicaines, dates inconnues, photos)."""
from __future__ import annotations

import os
import sys

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(os.path.dirname(HERE), "samples")

persons: dict[str, dict] = {}
families: list[dict] = []


def P(pid, given, surname, sex, birt=None, bplac=None, deat=None, dplac=None, photo=None):
    persons[pid] = dict(given=given, surname=surname, sex=sex, birt=birt, bplac=bplac,
                        deat=deat, dplac=dplac, photo=photo, famc=[], fams=[])


def F(fid, husb, wife, children=(), date=None, place=None, div=False):
    families.append(dict(id=fid, husb=husb, wife=wife, children=list(children),
                         date=date, place=place, div=div))
    for s in (husb, wife):
        if s:
            persons[s]["fams"].append(fid)
    for c in children:
        persons[c]["famc"].append(fid)


# --- Racine et sa fratrie ---------------------------------------------------
P("I1", "Lucas", "Martin", "M", "14 MAR 1985", "Lyon, 69123, Rhône, Auvergne-Rhône-Alpes, France", photo="photos/lucas.png")
P("I2", "Emma", "Martin", "F", "2 JUN 1982", "Lyon, 69123, Rhône, Auvergne-Rhône-Alpes, France")
P("I3", "Hugo", "Martin", "M", "ABT 1988", "Villeurbanne, 69266, Rhône, Auvergne-Rhône-Alpes, France")
# conjoints et enfants de la racine
P("I4", "Chloé", "Bernard", "F", "5 JAN 1987", "Grenoble, 38185, Isère, Auvergne-Rhône-Alpes, France", photo="C:\\Users\\Famille\\Mes images\\chloe.png")
P("I5", "Léa", "Martin", "F", "20 SEP 2012", "Lyon, 69123, Rhône, Auvergne-Rhône-Alpes, France")
P("I6", "Sarah", "Petit", "F", "11 NOV 1989", "Annecy, 74010, Haute-Savoie, Auvergne-Rhône-Alpes, France")
P("I7", "Nathan", "Martin", "M", "3 APR 2019", "Grenoble, 38185, Isère, Auvergne-Rhône-Alpes, France")
P("I8", "Jade", "Martin", "F", "28 JUL 2021", "Grenoble, 38185, Isère, Auvergne-Rhône-Alpes, France")
F("F1", "I1", "I4", ["I5"], "12 JUN 2010", "Lyon, 69123, Rhône, Auvergne-Rhône-Alpes, France", div=True)
F("F2", "I1", "I6", ["I7", "I8"], "22 SEP 2018", "Annecy, 74010, Haute-Savoie, Auvergne-Rhône-Alpes, France")
# sœur Emma
P("I9", "Thomas", "Dubois", "M", "1980", "Paris, 75056, Paris, Île-de-France, France")
P("I10", "Louis", "Dubois", "M", "8 FEB 2010", "Paris, 75056, Paris, Île-de-France, France")
P("I11", "Alice", "Dubois", "F", "17 OCT 2013", "Paris, 75056, Paris, Île-de-France, France")
F("F3", "I9", "I2", ["I10", "I11"], "4 JUL 2008", "Lyon, 69123, Rhône, Auvergne-Rhône-Alpes, France")

# --- Parents -----------------------------------------------------------------
P("I20", "Pierre", "Martin", "M", "9 MAY 1955", "Lyon, 69123, Rhône, Auvergne-Rhône-Alpes, France", photo="photos/pierre.png")
P("I21", "Marie", "Durand", "F", "30 AUG 1958", "Villeurbanne, 69266, Rhône, Auvergne-Rhône-Alpes, France", photo="photos/marie.png")
F("F10", "I20", "I21", ["I1", "I2", "I3"], "14 JUN 1980", "Lyon, 69123, Rhône, Auvergne-Rhône-Alpes, France")
# union secondaire du père
P("I22", "Anne", "Leroy", "F", "1956", "Mâcon, 71270, Saône-et-Loire, Bourgogne-Franche-Comté, France")
P("I23", "Julien", "Martin", "M", "15 FEB 1977", "Mâcon, 71270, Saône-et-Loire, Bourgogne-Franche-Comté, France")
P("I24", "Camille", "Roux", "F", "1979", "Dijon, 21231, Côte-d'Or, Bourgogne-Franche-Comté, France")
P("I25", "Manon", "Martin", "F", "2005", "Dijon, 21231, Côte-d'Or, Bourgogne-Franche-Comté, France")
F("F11", "I20", "I22", ["I23"], "1976", "Mâcon, 71270, Saône-et-Loire, Bourgogne-Franche-Comté, France", div=True)
F("F12", "I23", "I24", ["I25"], "2003", "Dijon, 21231, Côte-d'Or, Bourgogne-Franche-Comté, France")

# --- Grands-parents paternels ---------------------------------------------
P("I30", "Jean", "Martin", "M", "2 FEB 1925", "Hauteville-Lompnes, 01185, Ain, Auvergne-Rhône-Alpes, France", "12 DEC 2001", "Lyon, 69123, Rhône, Auvergne-Rhône-Alpes, France", photo="photos/jean.png")
P("I31", "Jeanne", "Moreau", "F", "17 MAR 1928", "Belley, 01034, Ain, Auvergne-Rhône-Alpes, France", "3 JAN 2015", "Lyon, 69123, Rhône, Auvergne-Rhône-Alpes, France", photo="photos/jeanne.png")
P("I32", "Michel", "Martin", "M", "1 OCT 1951", "Lyon, 69123, Rhône, Auvergne-Rhône-Alpes, France")
P("I33", "Françoise", "Martin", "F", None, None)  # date inconnue : tri alphabétique
P("I34", "Sophie", "Fournier", "F", "1953", "Bourg-en-Bresse, 01053, Ain, Auvergne-Rhône-Alpes, France")
P("I35", "Antoine", "Martin", "M", "1978", "Lyon, 69123, Rhône, Auvergne-Rhône-Alpes, France")
P("I36", "Claire", "Martin", "F", "1981", "Lyon, 69123, Rhône, Auvergne-Rhône-Alpes, France")
P("I37", "Julie", "Lefebvre", "F", "1980", "Lille, 59350, Nord, Hauts-de-France, France")
P("I38", "Paul", "Martin", "M", "2008", "Lille, 59350, Nord, Hauts-de-France, France")
F("F20", "I30", "I31", ["I20", "I32", "I33"], "8 APR 1950", "Belley, 01034, Ain, Auvergne-Rhône-Alpes, France")
F("F21", "I32", "I34", ["I35", "I36"], "1976", "Bourg-en-Bresse, 01053, Ain, Auvergne-Rhône-Alpes, France")
F("F22", "I35", "I37", ["I38"], "2006", "Lille, 59350, Nord, Hauts-de-France, France")
# premier mariage de la grand-mère paternelle (union secondaire côté intérieur)
P("I39", "Robert", "Girard", "M", "1922", "Belley, 01034, Ain, Auvergne-Rhône-Alpes, France", "1948", "Belley, 01034, Ain, Auvergne-Rhône-Alpes, France")
P("I40", "Bernard", "Girard", "M", "1947", "Belley, 01034, Ain, Auvergne-Rhône-Alpes, France")
F("F23", "I39", "I31", ["I40"], "1946", "Belley, 01034, Ain, Auvergne-Rhône-Alpes, France")

# --- Grands-parents maternels ---------------------------------------------
P("I50", "Henri", "Durand", "M", "1930", "Villeurbanne, 69266, Rhône, Auvergne-Rhône-Alpes, France", "1995", "Villeurbanne, 69266, Rhône, Auvergne-Rhône-Alpes, France")
P("I51", "Louise", "Lambert", "F", "1932", "Vienne, 38544, Isère, Auvergne-Rhône-Alpes, France", "2020", "Vienne, 38544, Isère, Auvergne-Rhône-Alpes, France")
P("I52", "Paul", "Durand", "M", "1960", "Villeurbanne, 69266, Rhône, Auvergne-Rhône-Alpes, France")
P("I53", "Isabelle", "Mercier", "F", "1962", "Valence, 26362, Drôme, Auvergne-Rhône-Alpes, France")
P("I54", "Lucie", "Durand", "F", "1990", "Valence, 26362, Drôme, Auvergne-Rhône-Alpes, France")
P("I55", "Théo", "Durand", "M", "1993", "Valence, 26362, Drôme, Auvergne-Rhône-Alpes, France")
F("F30", "I50", "I51", ["I21", "I52"], "1956", "Vienne, 38544, Isère, Auvergne-Rhône-Alpes, France")
F("F31", "I52", "I53", ["I54", "I55"], "1988", "Valence, 26362, Drôme, Auvergne-Rhône-Alpes, France")

# --- Arrière-grands-parents -------------------------------------------------
P("I60", "Joseph", "Martin", "M", "ABT 1895", "Hauteville-Lompnes, 01185, Ain, Auvergne-Rhône-Alpes, France", "1960", "Hauteville-Lompnes, 01185, Ain, Auvergne-Rhône-Alpes, France")
P("I61", "Marguerite", "Blanc", "F", "1898", "Nantua, 01269, Ain, Auvergne-Rhône-Alpes, France", "BEF 1970")
P("I62", "Marcel", "Martin", "M", "1922", "Hauteville-Lompnes, 01185, Ain, Auvergne-Rhône-Alpes, France", "1990")
P("I63", "Yvonne", "Perrin", "F", "1924")
P("I64", "Gérard", "Martin", "M", "1948", "Nantua, 01269, Ain, Auvergne-Rhône-Alpes, France")
F("F40", "I60", "I61", ["I30", "I62"], "1920", "Nantua, 01269, Ain, Auvergne-Rhône-Alpes, France")
F("F41", "I62", "I63", ["I64"], "1946")

P("I65", "Louis", "Moreau", "M", "1900", "Belley, 01034, Ain, Auvergne-Rhône-Alpes, France", "1975")
P("I66", "Hélène", "Garnier", "F", "1903", "Chambéry, 73065, Savoie, Auvergne-Rhône-Alpes, France", "1980")
P("I67", "André", "Moreau", "M", "1930", "Belley, 01034, Ain, Auvergne-Rhône-Alpes, France")
P("I68", "Simone", "Faure", "F", "1932")
P("I69", "Daniel", "Moreau", "M", "1955", "Chambéry, 73065, Savoie, Auvergne-Rhône-Alpes, France")
F("F42", "I65", "I66", ["I31", "I67"], "1926", "Chambéry, 73065, Savoie, Auvergne-Rhône-Alpes, France")
F("F43", "I67", "I68", ["I69"], "1953")

P("I70", "Émile", "Durand", "M", "1902", "Lyon, 69123, Rhône, Auvergne-Rhône-Alpes, France", "1970")
P("I71", "Berthe", "Chevalier", "F", "1905", "Lyon, 69123, Rhône, Auvergne-Rhône-Alpes, France", "1988")
P("I72", "Lucien", "Durand", "M", "1933", "Lyon, 69123, Rhône, Auvergne-Rhône-Alpes, France", "2010")
F("F44", "I70", "I71", ["I50", "I72"], "1928", "Lyon, 69123, Rhône, Auvergne-Rhône-Alpes, France")

P("I73", "Auguste", "Lambert", "M", "1899", "Vienne, 38544, Isère, Auvergne-Rhône-Alpes, France", "1944")
P("I74", "Rose", "Faure", "F", "1901", "Vienne, 38544, Isère, Auvergne-Rhône-Alpes, France", "1983")
F("F45", "I73", "I74", ["I51"], "1929", "Vienne, 38544, Isère, Auvergne-Rhône-Alpes, France")
# parent isolé : seule la mère de Rose est connue
P("I75", "Mathilde", "Faure", "F", "1878", "Vienne, 38544, Isère, Auvergne-Rhône-Alpes, France", "1950")
F("F46", None, "I75", ["I74"])

# --- Lignée profonde (dates anciennes et républicaines) ---------------------
P("I80", "François", "Martin", "M", "BEF 1868", "Hauteville, Ain, France", "1931", "Hauteville, Ain, France")
P("I81", "Marie-Joséphine", "Rousseau", "F", "1872", "Saint-Rambert-en-Bugey, 01384, Ain, Auvergne-Rhône-Alpes, France")
F("F50", "I80", "I81", ["I60"], "1893", "Hauteville, Ain, France")
P("I82", "Jacques", "Martin", "M", "1834", "Hauteville, Ain, France", "1902")
P("I83", "Claudine", "Bonnet", "F", "BET 1835 AND 1840", "Hauteville, Ain, France")
F("F51", "I82", "I83", ["I80"], "1862")
P("I84", "Jean-Baptiste", "Martin", "M", "@#DFRENCH R@ 12 VEND 0003", "Hauteville, Ain, France", "1871")
P("I85", "Pierrette", "Collet", "F", "1798")
F("F52", "I84", "I85", ["I82"], "@#DFRENCH R@ 3 GERM 0013")


def gedcom_text() -> str:
    out = ["0 HEAD", "1 SOUR GeneaTree", "2 NAME Générateur d'exemple GeneaTree",
           "1 GEDC", "2 VERS 5.5.1", "2 FORM LINEAGE-LINKED", "1 CHAR UTF-8"]
    for pid, p in persons.items():
        out.append(f"0 @{pid}@ INDI")
        out.append(f"1 NAME {p['given']} /{p['surname']}/")
        out.append(f"2 GIVN {p['given']}")
        out.append(f"2 SURN {p['surname']}")
        out.append(f"1 SEX {p['sex']}")
        if p["birt"] or p["bplac"]:
            out.append("1 BIRT")
            if p["birt"]:
                out.append(f"2 DATE {p['birt']}")
            if p["bplac"]:
                out.append(f"2 PLAC {p['bplac']}")
        if p["deat"] or p["dplac"]:
            out.append("1 DEAT")
            if p["deat"]:
                out.append(f"2 DATE {p['deat']}")
            if p["dplac"]:
                out.append(f"2 PLAC {p['dplac']}")
        if p["photo"]:
            out.append("1 OBJE")
            out.append(f"2 FILE {p['photo']}")
            out.append("3 FORM png")
        for f in p["famc"]:
            out.append(f"1 FAMC @{f}@")
        for f in p["fams"]:
            out.append(f"1 FAMS @{f}@")
    for f in families:
        out.append(f"0 @{f['id']}@ FAM")
        if f["husb"]:
            out.append(f"1 HUSB @{f['husb']}@")
        if f["wife"]:
            out.append(f"1 WIFE @{f['wife']}@")
        for c in f["children"]:
            out.append(f"1 CHIL @{c}@")
        if f["date"] or f["place"]:
            out.append("1 MARR")
            if f["date"]:
                out.append(f"2 DATE {f['date']}")
            if f["place"]:
                out.append(f"2 PLAC {f['place']}")
        if f["div"]:
            out.append("1 DIV Y")
    out.append("0 TRLR")
    return "\n".join(out) + "\n"


def make_portrait(path: str, seed: int, female: bool, old: bool):
    rng = np.random.default_rng(seed)
    w, h = 240, 300
    yy, xx = np.mgrid[0:h, 0:w]
    base = np.array([150, 140, 120]) if old else np.array([120, 150, 185])
    bg = base[None, None, :] * (0.75 + 0.35 * (1 - yy[..., None] / h)) + rng.normal(0, 6, (h, w, 1))
    img = Image.fromarray(np.clip(bg, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(img)
    skin = (226, 196, 170) if not old else (205, 185, 160)
    cloth = tuple(int(v) for v in rng.integers(40, 140, 3))
    hair = (70, 45, 25) if not old else (190, 190, 190)
    d.ellipse([40, 200, 200, 380], fill=cloth)
    d.rectangle([100, 165, 140, 215], fill=skin)
    if female:
        d.ellipse([62, 55, 178, 215], fill=hair)
    d.ellipse([75, 70, 165, 185], fill=skin)
    d.chord([72, 58, 168, 140], 180, 360, fill=hair)
    d.ellipse([97, 115, 107, 123], fill=(40, 30, 20))
    d.ellipse([133, 115, 143, 123], fill=(40, 30, 20))
    d.arc([105, 140, 135, 160], 20, 160, fill=(150, 80, 70), width=3)
    if old:
        arr = np.asarray(img).astype(np.float64)
        gray = arr.mean(axis=2, keepdims=True)
        sep = gray * np.array([1.07, 0.95, 0.78])[None, None, :]
        img = Image.fromarray(np.clip(sep, 0, 255).astype(np.uint8))
    img.save(path)


def main():
    os.makedirs(os.path.join(OUT_DIR, "photos"), exist_ok=True)
    with open(os.path.join(OUT_DIR, "famille_exemple.ged"), "w", encoding="utf-8") as fh:
        fh.write(gedcom_text())
    portraits = [("lucas", 1, False, False), ("pierre", 2, False, False), ("marie", 3, True, False),
                 ("jean", 4, False, True), ("jeanne", 5, True, True), ("chloe", 6, True, False)]
    for name, seed, fem, old in portraits:
        make_portrait(os.path.join(OUT_DIR, "photos", f"{name}.png"), seed, fem, old)
    print(f"{len(persons)} individus, {len(families)} familles → {OUT_DIR}")


if __name__ == "__main__":
    sys.exit(main())
