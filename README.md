# CD-Artwork-Scanner

Windows-app die je stap voor stap door het scannen van cd-artwork op een flatbedscanner leidt, en elke scan
automatisch bijsnijdt en verbetert.

1. **Nieuw project.** Kies een cd uit je eigen Discogs-collectie en kies de verpakking: jewel case, slimline,
   CD-single, digipak of kartonnen hoes. De app stelt de lijst onderdelen voor, in scanvolgorde.
2. **Scannen.** Per onderdeel laat de app op een tekening van de glasplaat zien waar en hoe je het neerlegt. Eén
   druk op **Scan (F5)** en [NAPS2](https://www.naps2.com/) scant met het vaste profiel.
3. **Controle.** Op elke scan gaan dezelfde standaardacties los (zie hieronder). Je ziet voor en na naast elkaar,
   met wat er gedaan is. **Enter** keurt goed en gaat door naar het volgende onderdeel.
4. **Afronden.** Het project staat in vier mappen klaar. Afgeronde projecten blijven in de lijst: openen om iets bij
   te scannen, of **opnieuw verwerken** als de standaardacties of uitvoerinstellingen veranderen.

## Discogs-collectie koppelen

Je scant alleen cd's die in je Discogs-collectie staan. Klik de eerste keer bij *Nieuw project* op **Koppelen…**, vul
je persoonlijke token in (discogs.com → Settings → Developers → Generate token), klik op **Verbinden** en kies de map.
Later wijzigen kan daar ook, of bij *Standaardacties* → Instellingen. De app leest je collectie alleen. De lijst wordt
bewaard en bijgewerkt als hij ouder is dan een kwartier; met **Bijwerken** haal je hem meteen opnieuw op. Bestaande
projecten kun je altijd openen, ook als de cd niet in de map staat.

Het token staat leesbaar in `%APPDATA%\CD Artwork\settings.json`, net als de andere instellingen.

## CD-single

Voor het uitklapvel uit een smal singledoosje. Vouw het helemaal open en leg het in de lengte op het glas; het
NAPS2-profiel moet daarvoor de hele glasplaat (A4) scannen in plaats van 260 × 160 mm. De app zoekt de vouwen, draait
het vel rechtop en gebruikt alleen de voorkant als `cover.jpg`. Een cd-single in een los kartonnen hoesje is een
*Kartonnen hoes*.

## Standaardacties

1. Origineel vastleggen (alleen-lezen, SHA-256, waarschuwing als het geen 600 dpi is)
2. Oriëntatie (kwartslag als het onderdeel dwars lag; met D draai je zelf, en de app onthoudt de richting)
3. Rechtzetten
4. Bijsnijden op de rand van het artwork, met controle van het formaat. Een disc wordt rond uitgesneden precies op
   de buitenrand, met het middengat wit, en zo gedraaid dat de tekst op het label recht staat; daarna komt hij op
   wit met een eigen witte rand (in px, instelbaar)
5. Ontrasteren: het drukraster dempen tegen moiré, daarna randen en tekst voorzichtig terug aanscherpen
6. Stof en vlekjes weg (alleen losse vlekjes tot ca. 0,15 mm, niets wat aan tekst of beeld vastzit)
7. Kleur en contrast: witbalans op het papier en zwart- en witpunt, begrensd en alleen als er wit papier in beeld is
8. Uitvoer: archief-TIFF, en per JPEG verkleinen, licht verscherpen en naar sRGB

Ontrasteren, stof en kleur zijn los aan of uit te zetten bij *Standaardacties*.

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

**Tip:** leg een vel zwart papier op het artwork voordat je de klep sluit. Heeft het artwork zwarte randen, gebruik
dan wit papier. De app herkent de achtergrondkleur zelf.
Scan je zonder en is het papier bijna even licht als de klep, dan zoekt de app de dunne schaduwranden van het
papier. Controleer zo'n scan even; met *Bijsnijden* (C) en *Kwartslag draaien* (D) stel je het zelf bij.

## Mappen per project

Standaard staat het archief in `C:\Users\<naam>\CD Artwork` (instelbaar). Kies geen map in Documenten, Afbeeldingen of
op het Bureaublad als *Beveiligde mappen* in Windows-beveiliging aanstaat: Windows blokkeert dan CD-Artwork-Scanner en NAPS2.

```
Artiest - Titel (Jaar) [Catnr]\
├─ 1 Originelen\   ruwe NAPS2-scans, alleen-lezen, nooit overschreven
├─ 2 Archief\      met alle standaardacties, TIFF LZW, 600 dpi, kleurprofiel en XMP-metadata
├─ 3 FLAC-tags\    JPEG sRGB, lange zijde 1400 px, max. 1 MB: cover.jpg, back.jpg, disc.jpg en de rest genummerd
├─ 4 Discogs\      JPEG sRGB, lange zijde 1600 px, max. 4 MB, genummerd in uploadvolgorde
├─ _verwijderd\    verwijderde onderdelen (terug te zetten met Ctrl+Z)
└─ project.json    manifest met checksums, hoeken, kaders, standaardacties en status
```

Projecten van eerdere versies (met `01 Origineel`, `02 Archief` en `Discogs`) worden bij openen omgezet naar deze
indeling.

## Sneltoetsen

| Toets | Actie |
|---|---|
| F5 | Scannen |
| Enter | Goedkeuren en door naar het volgende onderdeel |
| R | Opnieuw scannen |
| C | Bijsnijden (handmatig kader) |
| D | Kwartslag draaien |
| ↑ ↓ | Vorig / volgend onderdeel |
| Delete / Ctrl+Z | Onderdeel verwijderen / terugzetten |
| Ctrl+N | Nieuw project |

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

Python, PySide6 (Qt) in Fluent 2-stijl, OpenCV, Pillow. Alles werkt offline, behalve het ophalen van je Discogs-collectie.
