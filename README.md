# CD-Artwork-Scanner

Windows-app om het artwork van cd's archiefwaardig te scannen en de tekst erop te lezen.

**Deel 1, scannen.** Elke scan gaat via [NAPS2](https://www.naps2.com/) met één vast profiel. CD-Artwork-Scanner zet de
scan daarna automatisch recht, snijdt hem bij, maakt alles buiten het artwork wit en zet er een witte rand van 3 px
omheen. Van elke scan komt ook een Discogs-klare JPEG in de map `Discogs`.

**Deel 2, Discogs-velden.** Gericht op wat je nodig hebt om de juiste releaseversie op Discogs te identificeren:
Barcode, Label Code, Rights Society, SPARS Code, Price Code, Distribution Code en (bij een Spaanse persing)
Depósito Legal. Links blader je door alle gescande pagina's (inlay, rug, sticker, booklet); selecteer een pagina en
klik op **Lees tekst** om die pagina met PaddleOCR PP-OCRv6 (via RapidOCR, volledig offline) te laten lezen en de
velden ermee te vullen. Klopt een waarde niet, pas hem dan aan in het vak; elk gevonden veld toont met *Bron* waar
het gevonden is. *Opslaan als txt* schrijft de velden naar `<Titel> - Discogs-velden.txt` — eerst de lijst
`Veld: waarde`, dan een korte Engelse tekst die zegt op welk onderdeel van het artwork elke code te vinden is.

## Installeren

Download de nieuwste `CD-Artwork-Scanner-…-setup.exe` bij [Releases](../../releases). Installeer daarnaast NAPS2.

Naast de genummerde versies (`v0.3.0`, …) staat er altijd een actuele build klaar bij
[release "latest"](../../releases/tag/latest): die wordt automatisch vernieuwd bij elke push naar `main`, dus
ook tussen genummerde versies in is er steeds een installer om te downloaden. Dit is de nieuwste ontwikkelversie,
niet per se even stabiel als een genummerde release.

## Het NAPS2-profiel `CDArtwork-Archief-600`

Maak dit profiel één keer aan in NAPS2 (de app helpt je bij de eerste scan):

| Instelling | Waarde |
|---|---|
| Papierbron | Glasplaat (flatbed) |
| Paginaformaat | Aangepast 260 × 160 mm, uitlijning linksboven |
| Resolutie | 600 dpi |
| Bitdiepte | 24-bit kleur |
| Helderheid / contrast | 0 / 0 |
| Beeldkwaliteit | Maximale kwaliteit (verliesvrij) |
| Auto-rechtzetten | Uit (CD-Artwork-Scanner doet dit zelf) |
| Lege pagina's uitsluiten | Uit |

De app geeft zelf `--tiffcomp lzw` mee, dus de originelen zijn verliesvrije TIFF's met LZW-compressie.

**Tip:** leg een vel mat zwart karton op het artwork voordat je de klep sluit. Heeft het artwork zwarte randen, gebruik
dan wit karton. De app herkent de achtergrondkleur zelf.
Scan je zonder karton en is het papier bijna even licht als de klep, dan zoekt de app de dunne schaduwranden van het
papier. Controleer zo'n scan even; met *Kader aanpassen* zet je het kader en de draairichting zelf.

## Mappen per release

Standaard staat het archief in `C:\Users\<naam>\CD Artwork` (instelbaar). Kies geen map in Documenten, Afbeeldingen of
op het Bureaublad als *Beveiligde mappen* in Windows-beveiliging aanstaat: Windows blokkeert dan CD-Artwork-Scanner en NAPS2.


```
Artiest - Titel (Jaar) [Catnr]\
├─ 01 Origineel\   ruwe NAPS2-scans, alleen-lezen, nooit overschreven
├─ 02 Archief\     rechtgezet, bijgesneden, 3 px wit, TIFF LZW, 600 dpi, XMP-metadata
├─ Discogs\        JPEG sRGB, langste zijde 1600 px, < 4 MB, genummerd in uploadvolgorde
├─ Tekst\          <Titel>.txt (UTF-8) en ocr\*.json
├─ _verwijderd\    verwijderde onderdelen (terug te zetten met Ctrl+Z)
└─ project.json    manifest met checksums, hoeken, kaders en status
```

## Sneltoetsen

| Toets | Actie |
|---|---|
| F5 | Scannen |
| R | Opnieuw scannen |
| A | Akkoord met een gecontroleerde scan (geel wordt groen) |
| ← → | Vorig / volgend onderdeel |
| 1 2 3 | Origineel, verwerkt, Discogs |
| Delete / Ctrl+Z | Onderdeel verwijderen / terugzetten |
| Tab | Volgende twijfel |
| Ctrl+Enter | Goedkeuren |
| Ctrl+E | Exporteren |

## Zelf bouwen

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt pyinstaller pytest
.venv\Scripts\python -m pytest -q
.venv\Scripts\python tools\make_icon.py
.venv\Scripts\python tools\write_version.py
.venv\Scripts\python -m PyInstaller --noconfirm cdartwork.spec
```

De installer wordt gebouwd door GitHub Actions (`.github/workflows/build.yml`) bij elke tag `v*`.

## Techniek

Python, PySide6 (Qt), OpenCV, Pillow, RapidOCR met de PaddleOCR-modellen op ONNX Runtime, ZXing-cpp voor de barcode.
