#!/usr/bin/env python3
"""Génère un grand fichier GEDCOM aléatoire (familles fictives) pour tester
les performances et la robustesse de la disposition.

Usage : python3 tools/generer_grand_arbre.py [sortie.ged] [graine] [taille]
"""
from __future__ import annotations

import os
import random
import sys

GIVEN_M = ["Jean", "Pierre", "Louis", "Joseph", "François", "Jacques", "Antoine", "Claude",
           "Michel", "André", "Henri", "Paul", "Marcel", "Émile", "Lucien", "Auguste"]
GIVEN_F = ["Marie", "Jeanne", "Marguerite", "Anne", "Françoise", "Louise", "Catherine",
           "Madeleine", "Hélène", "Rose", "Berthe", "Suzanne", "Claudine", "Julie", "Lucie"]
SURNAMES = ["Martin", "Bernard", "Dubois", "Thomas", "Robert", "Richard", "Petit", "Durand",
            "Leroy", "Moreau", "Simon", "Laurent", "Lefebvre", "Michel", "Garcia", "David",
            "Bertrand", "Roux", "Vincent", "Fournier", "Morel", "Girard", "André", "Mercier",
            "Dupont", "Lambert", "Bonnet", "François", "Martinez", "Legrand", "Garnier", "Faure"]
PLACES = ["Lyon", "Villeurbanne", "Grenoble", "Belley", "Nantua", "Vienne", "Chambéry",
          "Annecy", "Bourg-en-Bresse", "Mâcon", "Saint-Étienne", "Valence", "Roanne"]


def generate(seed: int = 1, per_gen: int = 120, gens: int = 11):
    rng = random.Random(seed)
    persons: dict[str, dict] = {}
    fams: dict[str, dict] = {}
    counter = {"i": 0, "f": 0}

    def new_person(sex, surname, year, famc=None):
        counter["i"] += 1
        pid = f"I{counter['i']}"
        given = rng.choice(GIVEN_M if sex == "M" else GIVEN_F)
        if rng.random() < 0.3:
            given += "-" + rng.choice(GIVEN_M if sex == "M" else GIVEN_F)
        persons[pid] = dict(id=pid, sex=sex, given=given, surname=surname, year=year,
                            famc=famc, fams=[],
                            birt=year if rng.random() < 0.9 else None,
                            deat=year + rng.randint(20, 90) if year < 1940 and rng.random() < 0.7 else None,
                            place=rng.choice(PLACES))
        return pid

    def new_family(h, w, year):
        counter["f"] += 1
        fid = f"F{counter['f']}"
        fams[fid] = dict(id=fid, husb=h, wife=w, chil=[], year=year if rng.random() < 0.8 else None,
                         place=rng.choice(PLACES))
        for s in (h, w):
            if s:
                persons[s]["fams"].append(fid)
        return fid

    year = 1700
    current = [new_person("M" if i % 2 == 0 else "F", rng.choice(SURNAMES), year + rng.randint(0, 10))
               for i in range(per_gen // 2)]
    for g in range(gens):
        men = [p for p in current if persons[p]["sex"] == "M"]
        women = [p for p in current if persons[p]["sex"] == "F"]
        rng.shuffle(men)
        rng.shuffle(women)
        couples = []
        while men and women:
            h = men.pop()
            w = None
            for i, cand in enumerate(women):
                if persons[cand]["famc"] is None or persons[cand]["famc"] != persons[h]["famc"]:
                    w = women.pop(i)
                    break
            if w is None:
                break
            couples.append((h, w))
        # célibataires mariés à des personnes « extérieures »
        for single in men + women:
            if rng.random() < 0.6:
                sx = persons[single]["sex"]
                other = new_person("F" if sx == "M" else "M", rng.choice(SURNAMES),
                                   persons[single]["year"] + rng.randint(-5, 5))
                couples.append((single, other) if sx == "M" else (other, single))
        nxt = []
        for h, w in couples:
            y = max(persons[h]["year"], persons[w]["year"]) + rng.randint(20, 30)
            fid = new_family(h, w, y)
            for _ in range(rng.choice([0, 1, 1, 2, 2, 3, 3, 4, 5, 6])):
                c = new_person(rng.choice("MF"), persons[h]["surname"], y + rng.randint(1, 15), fid)
                fams[fid]["chil"].append(c)
                nxt.append(c)
            # remariage occasionnel
            if rng.random() < 0.12:
                widow = rng.choice((h, w))
                sx = persons[widow]["sex"]
                other = new_person("F" if sx == "M" else "M", rng.choice(SURNAMES), persons[widow]["year"])
                f2 = new_family(widow, other, y + 15) if sx == "M" else new_family(other, widow, y + 15)
                for _ in range(rng.choice([0, 1, 2, 3])):
                    c = new_person(rng.choice("MF"), persons[fams[f2]["husb"]]["surname"],
                                   y + rng.randint(16, 25), f2)
                    fams[f2]["chil"].append(c)
                    nxt.append(c)
        rng.shuffle(nxt)
        current = nxt[:per_gen]
    return persons, fams, current


def to_gedcom(persons, fams) -> str:
    out = ["0 HEAD", "1 SOUR GeneaTreeRandom", "1 GEDC", "2 VERS 5.5.1", "1 CHAR UTF-8"]
    for p in persons.values():
        out += [f"0 @{p['id']}@ INDI", f"1 NAME {p['given']} /{p['surname']}/", f"1 SEX {p['sex']}"]
        if p["birt"]:
            out += ["1 BIRT", f"2 DATE {p['birt']}", f"2 PLAC {p['place']}"]
        if p["deat"]:
            out += ["1 DEAT", f"2 DATE {p['deat']}"]
        if p["famc"]:
            out.append(f"1 FAMC @{p['famc']}@")
        for f in p["fams"]:
            out.append(f"1 FAMS @{f}@")
    for f in fams.values():
        out.append(f"0 @{f['id']}@ FAM")
        if f["husb"]:
            out.append(f"1 HUSB @{f['husb']}@")
        if f["wife"]:
            out.append(f"1 WIFE @{f['wife']}@")
        for c in f["chil"]:
            out.append(f"1 CHIL @{c}@")
        if f["year"]:
            out += ["1 MARR", f"2 DATE {f['year']}", f"2 PLAC {f['place']}"]
    out.append("0 TRLR")
    return "\n".join(out) + "\n"


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "grand_arbre.ged"
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    size = int(sys.argv[3]) if len(sys.argv) > 3 else 120
    persons, fams, last = generate(seed, size)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(to_gedcom(persons, fams))
    print(f"{len(persons)} individus, {len(fams)} familles → {os.path.abspath(path)}")
    print("Racine suggérée :", last[0] if last else "?")


if __name__ == "__main__":
    main()
