**0.6.4**
- Bijsnijden maakt geen stukken artwork meer wit. Bij wit papier op een witte klep zag de app het papier als klep,
  en tekst en logo's die daarop staan (zoals de credits op de achterkant van een hoesje) verdwenen. Nu wordt alleen
  klep langs de rand van het kader wit gemaakt, in een strook van 3 mm die zacht uitloopt (afgeronde hoeken,
  een randje klep). Alles binnen in het artwork blijft staan.

**0.6.3**
- De standaardactie **Kleur en contrast** (witbalans en zwart- en witpunt) is verwijderd: een vaste correctie pakt
  niet bij elke scan goed uit. De kleuren blijven nu zoals de scanner ze levert. Bestaande projecten veranderen pas
  als je ze opnieuw verwerkt.

**0.6.2**
- Nieuw project: kies je een cd uit je collectie, dan kiest de app de verpakking zelf aan de hand van de
  formaatomschrijving op Discogs (bv. Cardsleeve → kartonnen hoes, Digipak, Slimline, Single → CD-single). Noemt
  Discogs geen verpakking, dan wordt het jewel case. Onder de knoppen staat waarom; klopt het niet, klik dan zelf.

**0.6.1**
- Afronden: elke map toont miniaturen van zijn eigen bestanden. Bij Originelen en Archief zie je dus de volledige
  scan (bij een CD-single het hele uitklapvel), niet meer alleen de voorkant uit de FLAC-tags.

**0.6.0**
- Nieuwe verpakking **CD-single**: het uitklapvel uit een smal singledoosje (flap, rug, voorkant en achterkant aan
  één stuk, ongeveer 281 × 121 mm). De app draait het vel aan de hand van de vouwen rechtop en zet alleen de voorkant
  in cover.jpg; het hele vel gaat naar het archief en naar Discogs.
- Nieuw project: je kiest de cd uit je eigen **Discogs-collectie**. Koppel die één keer met je persoonlijke token en
  kies de map; daarna zoek je op artiest, titel, catalogusnummer of releasenummer. Cd's die niet in de map staan, kun
  je niet als nieuw project scannen. Bestaande projecten blijven gewoon te openen.
- De velden Artiest, Titel, Jaar en Catalogusnummer zijn weg: die gegevens komen uit je collectie.

**0.5.1**
- Disc (label): wordt nu rond uitgesneden, precies op de buitenrand (inclusief de doorzichtige rand), met het
  middengat wit, en zo gedraaid dat de tekst op het label recht staat. Daarna op wit, met een eigen witte rand
  die je bij Standaardacties instelt ("Witte rand rond de disc", standaard 30 px).

**0.5.0** — make-over: terug naar de kern
- Nieuw ontwerp in Fluent 2-stijl (Windows 11), met vijf schermen: Projecten, Nieuw project, Scannen, Controle en
  Afronden, plus Standaardacties met de instellingen.
- De app neemt je bij de hand: kies de verpakking (jewel case, slimline, digipak, kartonnen hoes) en de app stelt de
  onderdelen voor; per onderdeel zie je op een tekening van de glasplaat waar en hoe je het neerlegt.
- Vaste standaardacties op elke scan: rechtzetten, bijsnijden, ontrasteren, stof en vlekjes weg, kleur en contrast.
  In de controle zie je voor en na naast elkaar, met wat er per actie gedaan is.
- Vier mappen per project: 1 Originelen, 2 Archief, 3 FLAC-tags (nieuw: cover.jpg, back.jpg, disc.jpg) en 4 Discogs.
  Oude projecten worden bij openen omgezet.
- Afgeronde projecten blijven in de lijst: openen om bij te scannen, of opnieuw verwerken vanaf de originelen.
- Tekst lezen (OCR) en de Discogs-velden zijn eruit; de app is daardoor ook veel kleiner.

**0.4.5**
- Price Code: "PY" (o.a. Polydor/BMG Ariola) wordt nu ook herkend, naast PM/PD/PL/MC/TB.

**0.4.4**
- Discogs-token is uit Instellingen verwijderd (werd alleen gebruikt om releases op te halen
  bij "Nieuw"; werkt ook zonder token, met wat lagere rate limits bij Discogs).
- Tabblad **1 Scannen**: de knop heet nu steeds "Scan F5" (niet meer "Volgende scannen"), en de
  losse knop "Volgende →" is weg (pijltje-rechts werkt nog gewoon als sneltoets).
- De knop **Exporteren** in de bovenbalk is verwijderd (Ctrl+E werkt nog gewoon).

**0.4.3**
- Bugfix: de Label Code werd gemist als "LC" los tussen haakjes van het cijfer staat, zoals
  "(LC) 5896" — dat komt op nogal wat hoezen voor. "LC" wordt nu ook herkend met haakjes,
  dubbele punt of streepjes ertussen.

**0.4.2**
- Bugfix: een streepjescode werd gemist als OCR de kleine markeringen tussen de cijfergroepen
  (bijvoorbeeld "5 099920 467227") als aanhalingsteken of apostrof las in plaats van een spatie.
  Barcode-cijfers worden nu herkend ongeacht zulke OCR-ruis, en ook als er in dezelfde tekst nog
  een ander (niet-EAN) cijferreeksje vlak in de buurt staat.
- Het vak met ruwe OCR-tekst onder de knop **Lees tekst** (nieuw in 0.4.1) is weer verwijderd: de
  gevonden tekst hoort direct in de Discogs-velden zelf te verschijnen, niet in een apart tekstblok.

**0.4.1**
- De waarschuwing "Nog niet van alle bronnen is de tekst gelezen" op tabblad **2 Discogs-velden** is verwijderd: die
  hoorde bij de oude goedkeuringsstap en verscheen nu storend vaak, omdat tekst lezen per pagina en op aanvraag
  gebeurt.
- Onder de knop **Lees tekst** staat nu een vak met de ruwe, door OCR gelezen tekst van de geselecteerde pagina.
  Zo zie je altijd of een scan daadwerkelijk gelezen is, ook als geen van de Discogs-velden er iets in herkent
  (bijvoorbeeld bij een grotendeels handgeschreven tracklist of een te klein/onscherp gedrukt barcodenummer).

**0.4.0**
- Tabblad **2 Tekst lezen** is verwijderd, samen met het twijfelwoorden-correctiescherm en het automatisch lezen van
  tekst na elke scan.
- In tabblad **2 Discogs-velden** (voorheen tabblad 3) selecteer je nu een gescande pagina en klik je op **Lees
  tekst**: de app leest alleen die pagina met OCR en vult de Discogs-velden ermee. Kloppen de waarden niet, pas ze
  dan aan in het vak; *Opslaan als txt* schrijft daarna de Discogs-velden.txt.
- De instellingen "Na goedkeuren automatisch door" en "automatisch exporteren" zijn vervallen, omdat de
  goedkeuringsstap per scan niet meer bestaat.
- De knop "Variant zoeken op Discogs · volgende fase" is verwijderd: die functie komt er niet.

**0.3.0**
- De app heet voortaan **CD-Artwork-Scanner**.
- Tabblad **3 Discogs-velden** sterk vereenvoudigd: het draait nu uitsluitend om de velden die je nodig hebt om de
  juiste releaseversie op Discogs te vinden — Barcode, Label Code, Rights Society, SPARS Code, Price Code,
  Distribution Code en, alleen bij een aangevinkte Spaanse persing, Depósito Legal. Credits, tracklist en overige
  releasegegevens zijn van dit tabblad verwijderd.
- Links in beeld blader je nu door álle gescande onderdelen (inlay, rug, sticker én booklet), niet alleen
  inlay-achterkant en rug: zo vind je ook een Depósito Legal die in het boekje staat. De scan-afbeelding is groter
  gemaakt zodat hij beter leesbaar is.
- Nieuw exportformaat voor `Tekst\<Titel> - Discogs-velden.txt`: eerst de gevonden velden als `Veld: waarde`, dan
  één witregel, dan een korte Engelse tekst die met Discogs-gebruikelijke namen (Back Inlay/Tray Card, Spine,
  Booklet, …) zegt op welk onderdeel elke code gevonden is.

**0.2.0**
- Nieuw tabblad **3 Discogs-velden**. De gecorrigeerde tekst van de inlay-achterkant en de ruggen wordt opgeslagen als `Tekst\<Titel> - inlay.txt` (rug links, rug rechts en achterkant apart). Daarna zet de app elke gelezen waarde bij het Discogs-veld waar hij hoort: Barcode, Catalog#, Label Code, Rights Society, ℗ en ©, credits, studio's, land, tracklist en meer. Je kunt elke waarde aanpassen; met *Bron* zie je waar hij op de scan staat. *Opslaan* maakt `Tekst\<Titel> - Discogs-velden.txt` met per regel `Veld: waarde`.
- Velden die varianten van elkaar onderscheiden, zijn gemarkeerd als zoeksleutel; die zijn bedoeld voor een volgende versie die de juiste release op Discogs zoekt.
- Nieuw onderdeel **Rug** (los gescand, bijvoorbeeld van een digipak of slipcase); de tekst ervan telt mee.

**0.1.5**
- Opengeslagen booklets worden voor Discogs gesplitst in twee losse pagina's, op de vouw. Elke pagina krijgt een eigen witte rand van 3 px en voldoet aan de Discogs-regels (langste zijde 1600 px, kleiner dan 4 MB). Dat leest beter op een scherm. Dit staat standaard aan (Instellingen → Spreads op Discogs als losse pagina's).
- Ook alle andere Discogs-afbeeldingen hebben nu een witte rand van precies 3 px (voorheen werd de rand mee verkleind).
- In de Discogs-weergave zie je beide pagina's naast elkaar.

**0.1.4**
- Verwijderde of ontbrekende onderdelen staan onder *+ Onderdeel toevoegen → Ontbreekt of verwijderd*: ontbrekende bookletspreads tussen de bestaande, de voor- en achterkant en de inlay. Kies er een en hij komt op de juiste plek in de lijst terug, klaar om te scannen. Dit werkt ook na het sluiten van de app.

**0.1.3**
- Nieuwe knop **Akkoord** (sneltoets A) bij een scan met een gele waarschuwing: heb je de scan bekeken en is hij goed, dan wordt het onderdeel groen. De waarschuwingen blijven zichtbaar met "(akkoord)" en staan in het logboek. Wordt de scan later opnieuw verwerkt, dan vervalt het akkoord.

**0.1.2**
- Licht papier op een witte scannerklep (zonder zwart karton) wordt nu goed bijgesneden: de app zoekt dan de dunne schaduwranden van het papier in plaats van kleurverschil. De scan krijgt de melding "kader gevonden aan de papierranden" zodat je even controleert.
- Opengeslagen booklets die in de lengte op de glasplaat liggen, worden automatisch een kwartslag gedraaid; de richting kiest de app aan de hand van de leesbare tekst. In *Kader aanpassen* kun je het draaien zelf instellen.
- Vóór elke scan controleert de app het NAPS2-profiel (resolutie 600 dpi, 24-bit kleur, auto-rechtzetten uit). Scans onder 600 dpi krijgen een waarschuwing.
- Stofjes en haren op de klep tellen niet meer als los onderdeel.

**0.1.1:** de standaard archiefmap is nu `C:\Users\<naam>\CD Artwork` in plaats van Documenten. Staat in Windows-beveiliging *Beveiligde mappen* aan, dan blokkeert Windows schrijven in Documenten door onbekende apps (ook NAPS2). Kan CD Artwork niet in de archiefmap schrijven, dan legt de app nu uit waarom en kun je meteen een andere map kiezen.

**Installeren:** download `CD-Artwork-…-setup.exe` en voer het uit. Windows SmartScreen kan waarschuwen omdat de installer niet digitaal ondertekend is: kies *Meer informatie* → *Toch uitvoeren*. Geen installatie gewenst? Pak `…-portable.zip` uit en start `CD Artwork.exe`.

**Nodig:** Windows 10/11 (64-bit) en [NAPS2](https://www.naps2.com/) voor het scannen.

- Scannen via NAPS2 met het profiel `CDArtwork-Archief-600` (600 dpi, 24-bit, verliesvrije TIFF)
- Automatisch rechtzetten, bijsnijden, wit buiten het artwork en een witte rand van 3 px
- Discogs-map met genummerde JPEG's (sRGB, langste zijde 1600 px, maximaal 4 MB)
- Tekst lezen met PaddleOCR (PP-OCRv6, offline), twijfelwoorden herstellen, goedkeuren en exporteren naar txt
