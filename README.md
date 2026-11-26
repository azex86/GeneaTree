# GeneaTree

[![Tests](https://github.com/azex86/GeneaTree/actions/workflows/tests.yml/badge.svg)](https://github.com/azex86/GeneaTree/actions/workflows/tests.yml)
[![Licence : GPL v3](https://img.shields.io/badge/licence-GPL--3.0-blue.svg)](LICENSE)

Application Linux (Ubuntu) de création et de visualisation d'arbres
généalogiques à partir de fichiers GEDCOM (Geneanet, Généatique, Heredis,
Gramps…), avec une prévisualisation interactive et des exports PDF / PNG pour
l'impression grand format.

![Interface de GeneaTree](docs/interface.jpg)

| Thème « Vieux lin » | Thème « Classique » |
|---|---|
| ![Arbre, thème Vieux lin](docs/arbre-vieux-lin.jpg) | ![Arbre, thème Classique](docs/arbre-classique.png) |

![Racine ayant deux unions : conjoints en fourche et cartouches de mariage](docs/detail-unions.jpg)

*Toutes les personnes figurant sur ces images sont fictives
(`samples/famille_exemple.ged`).*

## Fonctionnalités

- Racine : une personne ou une fratrie ; générations ascendantes,
  descendantes et degré de **branches parallèles** (oncles, cousins, cousins
  issus de germains…) réglables.
- Unions multiples, conjoints secondaires des ascendants, implexes.
- Disposition automatique sans chevauchement, connecteurs en fourche.
- Thèmes Classique (fond blanc) et Vieux lin (toile de lin, papier ancien,
  cadres rococo), sans effet sur la disposition.
- Navigation fluide (zoom, déplacement, ajustement, recentrage), même avec
  des milliers de fiches.
- Export PDF vectoriel (page unique grand format, format papier ou mosaïque)
  et PNG haute résolution (DPI au choix).

## Installation (Ubuntu)

Dépendances (paquets officiels Ubuntu) :

```bash
sudo apt install python3-pyside6.qtwidgets python3-pyside6.qtgui python3-pyside6.qtcore python3-numpy
```

Récupération et lancement direct depuis le dossier du projet :

```bash
git clone https://github.com/azex86/GeneaTree.git
cd GeneaTree
./geneatree.sh                              # ou : ./geneatree.sh mon_arbre.ged
```

Installation dans le menu des applications (et commande `geneatree`) pour
l'utilisateur courant :

```bash
./install.sh
```

Autre possibilité, dans un environnement virtuel Python (≥ 3.10) :

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install .
geneatree
```

Un fichier d'exemple couvrant tous les cas du cahier des charges est fourni :
`samples/famille_exemple.ged` (racine conseillée : *Lucas MARTIN*).

## Utilisation

1. **Importer** un fichier `.ged` / `.gedcom`, ou une archive `.zip`
   contenant le GEDCOM et les photos.
2. **Choisir la racine** dans la liste (recherche par nom, prénom ou année),
   puis « Une personne » ou « Sa fratrie ». Dans l'aperçu, un double-clic sur
   une fiche la prend comme racine ; le clic droit propose aussi sa fratrie.
3. Régler les **générations** ascendantes, descendantes et le degré de
   **branches parallèles**.
4. Choisir le **thème** (Classique ou Vieux lin) et les options d'affichage.
5. L'arbre se met à jour automatiquement (ou bouton *Générer / actualiser*).
6. **Exporter** en PDF ou en PNG.

Navigation dans l'aperçu : molette = zoom autour du curseur, glisser = déplacer,
Maj + molette = défilement horizontal, `+` / `-`, `0` = tout afficher,
`C` = recentrer sur la racine, flèches = déplacement. Le zoom « 100 % »
correspond à la taille réelle d'impression.

## Sources de données

| Source | Prise en charge |
|---|---|
| GEDCOM 5.5 / 5.5.1 / 7 | lecture directe (`.ged`, `.gedcom`) |
| Geneanet | export GEDCOM de Geneanet (fichier `.ged` ou archive `.zip`) |
| Généatique | export GEDCOM de Généatique (*Fichier › Exporter › GEDCOM*) |

Les formats natifs de Geneanet et Généatique ne sont pas documentés : on passe
par leur export GEDCOM, qui contient toutes les données utilisées.
Encodages reconnus : UTF-8, UTF-16, ANSEL, ANSI (Windows-1252), IBM PC,
Macintosh — avec correction automatique des en-têtes erronés.

Données récupérées : nom, prénom, sexe, naissance (à défaut baptême), décès (à
défaut inhumation) avec dates et lieux, photographies, date et lieu de mariage.
Les dates approximatives (vers, avant, après, entre…), partielles et du
calendrier républicain sont gérées.

**Photos** : les chemins sont recherchés tels quels, relativement au fichier
GEDCOM, puis par nom de fichier dans le dossier du GEDCOM (utile pour les
chemins Windows `C:\…` des exports Généatique). Le bouton *Dossier des
photos…* ajoute un dossier de recherche. Les photos hébergées en ligne
(adresses `http://`) ne sont pas téléchargées.

## Règles de génération

- **Générations** : 0 = racine ; ascendantes 1 = parents, 2 = grands-parents… ;
  descendantes 1 = enfants, 2 = petits-enfants…
- **Fratrie** : enfants ayant exactement les deux mêmes parents connus, tous en
  génération 0.
- **Branches parallèles (degré D)** : les ascendants de génération D + 1
  (D = 1 : grands-parents, D = 2 : arrière-grands-parents…) sont les ancêtres
  communs ; tous leurs descendants sont affichés, jusqu'à la génération
  descendante maximale de la racine. Le degré est plafonné par le nombre de
  générations ascendantes (on ne développe pas d'ancêtres non affichés).
  Degré 0 : famille directe uniquement (les frères et sœurs n'apparaissent que
  si la racine est une fratrie).
- Les **conjoints** des personnes affichées en descendance ou en branche
  parallèle sont toujours affichés, sous leur partenaire ; leurs propres
  ascendants ne le sont jamais.
- **Unions secondaires d'un ascendant direct** : le conjoint secondaire est
  affiché dans une fourche distincte, à côté et sous l'ascendant (côté
  extérieur du couple) ; les enfants de cette union sont affichés sous lui
  lorsque l'ascendant fait partie des ancêtres communs (degré ≥ 1). Option
  désactivable.
- **Implexe** (une même personne atteinte par plusieurs chemins, par exemple
  un mariage entre cousins) : la personne est développée une seule fois ; ses
  autres occurrences apparaissent en pointillés avec la mention « déjà
  représenté(e) », sans être redéveloppées.

## Disposition

- Chaque bloc (fiche, union, fratrie, lignée) mémorise l'encombrement de ses
  fiches **et de ses connecteurs** pour chaque bande horizontale ; les blocs
  sont rapprochés au maximum sans se chevaucher. L'espacement dépend donc de
  la largeur réelle de chaque branche, et un couple est centré au-dessus de
  ses enfants.
- Les conjoints de la lignée directe sont côte à côte, reliés par un trait
  horizontal portant le cartouche de mariage ; la fratrie descend en fourche
  depuis ce cartouche.
- Les autres unions sont représentées en fourche, à la manière de Geneanet :
  conjoint sous la personne, cartouche de mariage sur la fiche du conjoint,
  enfants sous le conjoint, une fourche par union.
- Enfants triés par date de naissance (à défaut de date : ordre alphabétique,
  après les enfants datés). Exception : un ascendant direct est placé au bord
  intérieur de sa fratrie (côté de son conjoint), pour que le couple reste
  relié sans traverser ses frères et sœurs.
- Avec des branches parallèles de degré ≥ 2, les cousins « intérieurs » se
  trouvent forcément entre deux conjoints de la lignée directe : le trait du
  couple passe alors sous leurs fiches et enjambe leurs connecteurs par de
  petits ponts, sans jamais traverser une fiche.
- Les thèmes ne changent que l'apparence : la hauteur des fiches est calculée
  pour l'ensemble des thèmes, la disposition est donc identique.

## Export

Unités : à l'échelle 100 %, une fiche mesure 150 pt de large (≈ 5,3 cm).

- **PDF** (vectoriel : textes, cadres, ornements et traits restent nets à
  toute taille ; photos intégrées à leur meilleure résolution, jusqu'à
  1600 px) :
  - page unique à la taille de l'arbre, à une échelle ou une largeur finale
    donnée (impression grand format, traceur) ;
  - ajustement à un format de papier (A4 à 2A0, B1, Lettre, Tabloïd ou
    personnalisé), orientation automatique ;
  - mosaïque sur plusieurs pages avec recouvrement et repères de coupe.
- **PNG** : résolution en DPI (inscrite dans le fichier) et échelle ou largeur
  imprimée. L'image est calculée par bandes et compressée au fil de l'eau :
  les très grands formats (plusieurs gigapixels) ne saturent pas la mémoire.

L'aperçu, le PDF et le PNG utilisent le même code de dessin : le résultat est
identique, à la résolution près.

## Développement

```
geneatree/
  gedcom.py        lecture GEDCOM (encodages, CONC/CONT, médias, zip)
  dates.py         dates GEDCOM → français, tri chronologique
  model.py         individus, familles, relations
  selection.py     personnes à afficher selon les paramètres
  layout.py        algorithme de disposition (contours) et connecteurs
  cardtext.py      contenu et dimensions des fiches et cartouches
  render.py        dessin QPainter commun (aperçu, PDF, PNG)
  themes.py        thèmes, textures procédurales, ornements rococo
  export.py        export PDF et PNG
  ui/              interface PySide6
tools/             générateurs de fichiers d'exemple
tests/             tests unitaires
```

Tests (sans affichage) :

```bash
QT_QPA_PLATFORM=offscreen python3 -m unittest discover -s tests
```

Les tests vérifient notamment, sur l'exemple et sur des familles aléatoires,
l'absence de fiches superposées, de connecteurs traversant une fiche et de
cartouches qui se chevauchent, pour de nombreuses combinaisons de paramètres.

Outils :

- `python3 tools/generer_exemple.py` régénère `samples/famille_exemple.ged` et
  ses photos (nécessite Pillow) ;
- `python3 tools/generer_grand_arbre.py grand.ged 1 400` crée un grand arbre
  aléatoire pour les essais de performance.

## Licence

GeneaTree est un logiciel libre distribué sous licence
[GNU GPL version 3](LICENSE) ou ultérieure (GPL-3.0-or-later).
