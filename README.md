# EventTech Barcode Manager

Lokale Inventar- und Lagerverwaltungssoftware für Veranstaltungstechnik auf Windows und Raspberry Pi OS
64-Bit.

## Installation

Python 3.11 oder neuer wird für die Entwicklung benötigt.

```bat
C:\Python315\python.exe -m pip install -r requirements.txt
C:\Python315\python.exe main.py
```

## Artikeldetails

In der Artikelverwaltung öffnet **Details** alle gespeicherten Artikeldaten. Ein Doppelklick auf einen
Artikel öffnet dieselbe Ansicht. Neben Stammdaten werden, falls vorhanden, Barcodes, DMX-Daten,
Reparaturen, Dokumente, Fotos, Lagerbewegungen und Scan-Verlauf angezeigt.

Beim Erstellen oder Bearbeiten eines Artikels kann **Bedienhinweise automatisch ergänzen** aktiviert werden.
Die technischen Daten erhalten dann allgemeine, an der Kategorie orientierte Sicherheitshinweise sowie einen
Suchlink nach einer passenden Herstelleranleitung. Die Hinweise werden beim Speichern aktualisiert, nicht
mehrfach angehängt; beim Deaktivieren wird nur der automatisch erzeugte Abschnitt entfernt. Der Suchlink wird
erst beim Anklicken an Google übermittelt und muss anhand des exakten Modells geprüft werden.

Im selben Dialog öffnet **DMX-Modi und Kanäle bearbeiten** den DMX-Editor. Dort lassen sich mehrere Modi
mit jeweils bis zu 512 Kanälen anlegen, umbenennen und entfernen. Pro Kanal können Nummer, Funktion,
Wertebereich und Beschreibung gepflegt werden. Die Änderungen werden erst mit dem Artikel gespeichert;
vorhandene Modus- und Kanal-IDs bleiben beim Bearbeiten erhalten. Tabellen lassen sich als CSV, TSV, TXT,
Excel-XLSX oder textbasiertes PDF importieren; kopierte Tabellen sowie GDTF- und QLC+-Fixture-Dateien
(`.qxf`) können ebenfalls eingelesen werden. QLC+-Profile aus Version 4 und 5 werden versionsoffen
ausgewertet und alle enthaltenen Modi übernommen. Erkannte Kanäle erscheinen erst in einer Vorschau und
werden als zusätzliche Modi übernommen, ohne bestehende zu ersetzen. GDTF-Dateien mit mehreren DMX-Breaks
werden getrennt importiert.

Unter **Einstellungen → DMX-Websuche** wird ein Schlüssel für die
[Brave Search API](https://api-dashboard.search.brave.com/register) hinterlegt. Der Schlüssel wird im
lokalen Betriebssystem-Schlüsselbund geschützt. Erst beim Start der Suche werden Hersteller und Modell
an Brave übertragen. Die Brave-Schnellstartanleitung verlangt eine Kreditkarte, um einen Plan zu aktivieren;
der Search-Plan enthält laut aktueller Preisseite monatlich $5 Guthaben. Suchtreffer werden nicht automatisch
als DMX-Daten gespeichert: Quellen lassen sich im Browser prüfen und eine passende Datei anschließend
importieren. **GDTF Share öffnen** führt zur GDTF-Bibliothek; dort ist gegebenenfalls eine Anmeldung
erforderlich. Bild-OCR und gescannte PDFs werden derzeit nicht unterstützt.

Im DMX-Editor kannst du außerdem **Fixture-Kataloge ohne API-Key durchsuchen**. Die App sucht in der
Open Fixture Library (deren Archiv wird lokal zwischengespeichert), in Fixture.ID und in den öffentlichen
DMXIS-Fixture-Profilen. Avolites Fixture Finder und ChamSys Fixture Finder werden als offizielle
Browser-Suchen angeboten, wenn keine verlässliche direkte Abfrage verfügbar ist. Angezeigte Kanalnamen
und Modi sind Suchhinweise und werden nicht ungeprüft gespeichert; kontrolliere das Profil beim Anbieter,
bevor du es importierst oder verwendest. Bei nicht erreichbaren Katalogen zeigt die App eine Warnung an.

## Eventplanung

Unter **Events** lassen sich Veranstaltungen mit Zeitraum, Ort, Ansprechpartner, Veranstalter, Status und
Notizen erfassen. Jedem Event können einzelne vorhandene Artikel mit benötigter, ausgegebener,
zurückgegebener, fehlender und beschädigter Menge zugeordnet werden. Überlappende Reservierungen werden
gegen den Artikelbestand geprüft und bei einem Konflikt nicht gespeichert. Events mit noch offenen
Rückgaben können nicht gelöscht werden. Das Dashboard zeigt zusätzlich die Stückzahl noch offener Rückgaben
und Artikel mit erforderlicher Wartung. Die lokale Datenbank legt die Eventtabellen automatisch an.

## Datenablage

- Datenbank: `%LOCALAPPDATA%\EventTechBarcodeManager\eventtech.db`
- Fotos und Dokumente: `%LOCALAPPDATA%\EventTechBarcodeManager\Dateien`
- Backups: `%LOCALAPPDATA%\EventTechBarcodeManager\Backups`

## Software-Updates

Unter **Einstellungen → Software-Update** kann die Desktop-App manuell nach neuen GitHub-Releases suchen.
Ein passender Windows-Installer oder Linux-`.deb` wird erst nach Bestätigung heruntergeladen und vor dem
Start per SHA-256 geprüft. Unter Linux setzt die automatische Installation `pkexec` und `apt-get` voraus.
Wenn für das System kein passendes Installationspaket verfügbar ist, öffnet die App stattdessen die offizielle
Release-Seite.

## Scanner

Die Scanner-Erfassung läuft über das Tastatur-HID-Protokoll. Zebra-USB- und Bluetooth-HID-Scanner werden
ohne spezielle Treiber unterstützt. Unter **Einstellungen → Scanner auswählen** lassen sich von Windows
gemeldete Tastatur-/HID-Geräte auflisten und ein bevorzugtes Gerät merken. HID-Tastaturscanner können von
Windows jedoch nicht immer einzeln von einer normalen Tastatur unterschieden werden. Präfix, Suffix und
Scanner-Test sind ebenfalls dort verfügbar.

## iPad oder Android als Scanner

1. Windows-PC und iPad/Android-Gerät mit demselben lokalen WLAN verbinden.
2. In **Einstellungen → iPad / Android** die Kopplung starten und den QR-Code im Mobilbrowser öffnen.
3. Auf der geöffneten Seite das **Kamera-Zertifikat installieren** laden. Auf dem iPad das geladene Profil unter **Einstellungen → Profil geladen** installieren und unter **Allgemein → Info → Zertifikatsvertrauenseinstellungen** vollständig aktivieren. Android kann je nach Version ebenfalls eine Installation des CA-Zertifikats verlangen.
4. Die angezeigte **HTTPS-Adresse** öffnen, **Live-Kamera starten** antippen und den Barcode mittig ins Bild halten. Erkannte Codes werden automatisch dekodiert und protokolliert.
5. Falls die Live-Kamera nicht genutzt werden kann, steht weiterhin die Fotoaufnahme zur Verfügung.

Die Kameraauswertung erfolgt lokal auf dem PC. Es wird keine externe Scan-Cloud verwendet. Für die Kopplung muss
Windows eingehende Verbindungen im privaten Netzwerk zulassen. Das lokale Zertifikat bleibt auf diesem PC; bei
einer geänderten Netzwerkadresse kann eine erneute Installation nötig sein. Der Kopplungs-QR-Code enthält ein
Sitzungstoken; nur im vertrauenswürdigen WLAN verwenden und die Kopplung nach dem Einsatz beenden. Alternativ
kann ein Bluetooth-HID-Scanner direkt mit dem Mobilgerät gekoppelt und als Tastatureingabe verwendet werden.

## Cloud-Synchronisierung zwischen PCs

Die Cloud-Funktion verwendet Supabase. SQLite bleibt die lokale Offline-Datenbank. Änderungen werden bei
Cloud-Verbindung automatisch beim Start und anschließend etwa alle fünf Minuten abgeglichen; **Jetzt
synchronisieren** startet einen sofortigen Abgleich. Bei Änderungen desselben Datensatzes auf mehreren PCs
fragt die App, ob die lokale oder die Cloud-Version behalten werden soll. Leere/neu installierte PCs laden
den bereits vorhandenen Cloud-Bestand herunter. Nach einem erfolgreichen Abgleich zeigt die App den
Zeitpunkt der letzten Synchronisierung in den Cloud-Einstellungen an.

Für die Ersteinrichtung wird ein Supabase-Projekt benötigt:

1. Erstelle ein Projekt im Supabase-Dashboard und kopiere Projekt-URL sowie den öffentlichen Publishable-/anon-Key.
2. Führe `supabase\migrations\202611230001_eventtech_sync.sql` einmal im Supabase **SQL Editor** aus.
3. Führe danach `supabase\migrations\202611270001_eventtech_events.sql` aus, damit Events und
   Artikelzuordnungen synchronisiert und Reservierungskonflikte auch serverseitig geprüft werden.
4. Installiere die Supabase CLI und führe im Projektordner `supabase login` sowie
   `supabase link --project-ref <Projekt-ID>` aus.
5. Erzeuge in **Einstellungen → Cloud-Synchronisierung** einen Organisationsschlüssel. Trage denselben Wert in
   den Supabase Function Secrets als `EVENTTECH_SHARED_KEY` ein.
6. Veröffentliche den Endpunkt mit `supabase functions deploy eventtech-sync --no-verify-jwt`.
7. Trage Projekt-URL, öffentlichen Key und denselben Organisationsschlüssel unter
   **Einstellungen → Cloud-Synchronisierung** auf jedem PC ein. Auf dem ersten PC mit dem vorhandenen
   Inventar auf **Jetzt synchronisieren** klicken; weitere PCs laden diesen Bestand beim ersten Sync.

Die App speichert den Organisationsschlüssel pro Windows-Benutzer mit DPAPI verschlüsselt. Den
`service_role`-Key niemals in der App, im Quellcode oder in einer Nachricht eintragen; die Edge Function
verwendet ihn nur serverseitig. Alle PCs mit dem gemeinsamen Schlüssel erhalten Zugriff auf denselben Bestand.
Bei Verlust des Schlüssels muss `EVENTTECH_SHARED_KEY` im Supabase-Dashboard ersetzt und auf allen PCs
aktualisiert werden.

Unter **Einstellungen → Cloud-Synchronisierung** können die Supabase-Verbindungseinstellungen als
passwortgeschützte JSON-Datei exportiert und auf einem anderen Gerät importiert werden. Die Datei enthält
URL, öffentlichen Schlüssel und – falls vorhanden – den Organisationsschlüssel, verschlüsselt mit AES-GCM.
Verwende ein starkes Dateipasswort mit mindestens 12 Zeichen und bewahre es getrennt von der Datei auf.
Nach dem Import speichert die Desktop-App den Organisationsschlüssel wieder im geschützten Windows- bzw.
Linux-Schlüsselspeicher.

## GitHub-Pages-Web-App

Die browserbasierte App im Ordner `web` unterstützt Anmeldung, Artikelsuche und -bearbeitung,
Lagerstruktur und Regal-Grafik, DMX-Modi und -Kanäle, Reparaturen, Inventuren, Scan-Verlauf,
Eventplanung mit Einzelartikel-Zuordnung und Reservierungskonfliktprüfung, optionale automatische
Bedienhinweise, Barcode-Erzeugung und Etikettendruck, CSV-Export sowie JSON-Backup. Das Dashboard zeigt
Artikel mit erforderlicher Wartung und offene Event-Rückgaben; der Browser merkt sich außerdem, wann die
Daten zuletzt erfolgreich aktualisiert wurden.
Die Kamera kann auf unterstützten
Geräten als Scanner verwendet werden; USB-/Bluetooth-HID-Scanner funktionieren über das Eingabefeld.
Fotos und Dokumente lassen sich für Web-Nutzer privat in Supabase speichern.

Die Webseite wird statisch über GitHub Pages ausgeliefert. Artikeldaten bleiben in Supabase. Der öffentliche
Publishable-/anon-Key und die Projekt-URL sind in `web/supabase-config.js` als Standardverbindung hinterlegt
und werden beim ersten Aufruf im Browser gespeichert; sie müssen nicht pro Gerät eingegeben werden. Diese
öffentlichen Werte gewähren allein keinen Datenzugriff. Die Supabase-Richtlinien erlauben Lesen, Schreiben und
Dateizugriff ausschließlich für freigegebene Konten. Der `service_role`-Key und der Desktop-Organisationsschlüssel
gehören niemals in die Webseite oder das öffentliche Repository.

### Einrichten

1. Erstelle ein Supabase-Projekt. Für ein neues Projekt führe
   `supabase\migrations\202611230001_eventtech_sync.sql` im SQL Editor aus. Wenn du bereits die Desktop-
   Cloud-Synchronisierung eingerichtet hast, ist diese Basismigration schon vorhanden.
2. Führe anschließend `supabase\migrations\202611240001_eventtech_web_auth.sql` im SQL Editor aus.
   Diese Migration erlaubt angemeldeten Benutzern das Lesen und stellt eine geschützte RPC für Änderungen
   bereit; direkte Schreibrechte auf der Synchronisierungstabelle werden nicht vergeben.
3. Führe `supabase\migrations\202611250001_eventtech_web_attachments.sql` aus. Sie erstellt den privaten
   Datei-Bucket und die Metadatentabelle für Web-Anhänge (bis zu 20 MB pro Datei).
4. Erstelle zuerst dein eigenes Konto unter **Authentication → Users** im Supabase-Dashboard und setze dort
   ein starkes, eigenes Passwort. Führe dann `supabase\migrations\202611260001_eventtech_web_approval.sql`
   aus. Die Migration sperrt alle noch nicht freigegebenen Konten sowohl für Bestandsdaten als auch für
   Datei-Anhänge.
5. Führe `supabase\migrations\202611270001_eventtech_events.sql` aus, damit die Eventverwaltung in Web und
   Desktop über dieselben Cloud-Datensätze synchronisiert wird. Führe danach
   `supabase\migrations\202612080001_eventtech_web_admin_approval.sql` aus, damit Admins neue Konten direkt
   mit Adminrechten freigeben können.
6. Weise deinem Konto im Supabase **SQL Editor** einmalig die Adminrolle zu. Ersetze den Platzhalter durch
   deine Admin-E-Mail-Adresse:

   ```sql
   update public.eventtech_web_profiles
   set role = 'admin', status = 'approved'
   where user_id = (
       select id from auth.users
       where lower(email) = lower('ADMIN_EMAIL_HERE')
   );
   ```

   Es gibt absichtlich kein öffentlich fest eingebautes `admin/admin`-Passwort. Der Admin meldet sich mit
   der E-Mail und dem bei der Kontoerstellung gesetzten Passwort an. Das Passwort kann später unter
   **Einstellungen → Passwort ändern** geändert werden.
7. Aktiviere in Supabase **Authentication → Providers → Email** die E-Mail-Anmeldung und Registrierung.
   Neue Konten erscheinen zunächst als ausstehend und erhalten erst nach Freigabe durch den Admin Zugriff.
   Lass die E-Mail-Bestätigung aktiviert, damit sich niemand mit einer fremden Adresse registrieren kann.
8. Ergänze unter **Authentication → URL Configuration** die GitHub-Pages-Adresse als Site URL und erlaubte
   Redirect URL: `https://gggamingkarotte-byte.github.io/EventTechBarcodeManager/`.
9. Öffne im GitHub-Repository **Settings → Pages** und wähle **GitHub Actions** als Build-/Deployment-Quelle.
   Der Workflow `.github\workflows\deploy-web.yml` veröffentlicht den Ordner `web` automatisch nach Pushes
   auf `main`; ein manueller Start ist auch unter **Actions → Deploy inventory web app → Run workflow** möglich.
10. Rufe `https://gggamingkarotte-byte.github.io/EventTechBarcodeManager/` auf und melde dich mit deinem
   Admin-Konto an. In **Einstellungen → Neue Konten freigeben** kannst du Registrierungen
   normal freigeben, **Als Admin freigeben** oder ablehnen. Die Anmeldung bleibt auf dem jeweiligen Browser
   gespeichert; auf gemeinsam genutzten Geräten nach der Nutzung abmelden.

Die voreingestellte Browserverbindung kann bei Bedarf unter **Einstellungen → Supabase-Verbindung** als
passwortgeschützte JSON-Datei exportiert oder importiert werden. Die Website-Datei enthält nur Projekt-URL
und öffentlichen Schlüssel; der Browser speichert den Organisationsschlüssel nicht. Beim Import einer
Desktop-Datei wird dieser Schlüssel daher nicht in der Website abgelegt. Das Dateipasswort muss mindestens
12 Zeichen lang sein.

Für die Desktop-App-Cloud-Synchronisierung richte zusätzlich die oben beschriebene Edge Function ein.
Für lokale Web-Entwicklung installiere Node.js, führe `npm ci` und `npm run build` im Ordner `web` aus und
öffne `web` über einen lokalen HTTPS- oder HTTP-Server.

Der Kamerascan benötigt HTTPS und eine Kamera-Freigabe. Die App verwendet die eingebaute Barcode-API, wenn
verfügbar, und einen lokal gebündelten Decoder als Fallback, auch für mobile Browser wie Safari auf dem iPad.
Falls der Kamerazugriff nicht verfügbar ist, kann der Code manuell eingegeben oder mit einem USB-/
Bluetooth-HID-Scanner in das Suchfeld übertragen werden. Kamerabilder werden lokal verarbeitet und nicht
gespeichert oder an Dritte übertragen.

## Regal-Grafik

Unter **Regal-Grafik** kannst du ein Lager und Regal auswählen und die enthaltenen Böden, Boxen und Artikel
überblicken. Artikel lassen sich am Desktop per Drag-and-drop zwischen den angezeigten Boxen verschieben.
Weitere Lager, Regale, Böden und Boxen verwaltest du über **Lagerort verwalten**; Artikel können außerdem
im Bearbeitungsformular einem beliebigen Lagerplatz zugeordnet werden.

## Barcode-Werkstatt

In der **Barcode-Werkstatt** kannst du Code 128-, EAN-13- und QR-Barcodes erstellen, optional einen eigenen
Inhalt angeben, sie Artikeln zuweisen und als PNG herunterladen. Gespeicherte Codes lassen sich zur
Druckliste hinzufügen. Mit **PDF drucken / speichern** öffnet der Browser eine A4-Druckansicht; dort kann
über die Druckfunktion des Browsers ein PDF gespeichert werden.

Synchronisiert werden Artikel, Lagerplätze, Barcodes, DMX-Daten, Reparaturen, Bewegungen, Scan-Verlauf und
Inventuren. Web-Anhänge liegen privat im Supabase-Storage und können von allen angemeldeten Benutzern des
gemeinsamen Inventars gelesen und verwaltet werden. Dateien, die ausschließlich in der Desktop-App importiert
wurden, bleiben lokal und werden nicht automatisch in diesen Web-Speicher übernommen. Der kostenlose Supabase-Tarif hat
änderbare Speicher-/Nutzungslimits und ersetzt kein zusätzliches Backup.

## Tests

```bat
python -m unittest discover -s tests -v
```

## Windows-EXE

`assets\icon.ico` ist enthalten. Mit Python und den in `requirements.txt` genannten Paketen:

```bat
build.bat
```

Die portable Anwendung wird unter `dist\EventTechBarcodeManager` erzeugt. Mit installiertem Inno Setup 6
erstellt das Skript zusätzlich `dist\installer\EventTechBarcodeManager-Setup-1.1.5.exe`. Der Build verwendet
zuerst die lokale virtuelle Umgebung, danach Python aus dem PATH oder den Python-Launcher.

Der Installer erlaubt die Installation nur für den aktuellen Benutzer ohne Administratorrechte oder für alle
Benutzer mit Administratorfreigabe. Datenbank, Dokumente und Backups werden getrennt unter
`%LOCALAPPDATA%\EventTechBarcodeManager` gespeichert und bei der Deinstallation nicht entfernt.

## Linux-Installer (.deb)

`.deb`-Pakete werden für Debian- und Ubuntu-basierte Distributionen sowie Raspberry Pi OS gebaut:

- **amd64** für 64-Bit-x86-PCs (`x86_64`)
- **arm64** für 64-Bit-ARM-Geräte (`aarch64`), einschließlich Raspberry Pi OS 64-Bit

Andere Paketformate und 32-Bit-Linux werden nicht unterstützt. Fedora, Arch Linux und andere nicht-Debian-
basierte Distributionen können `.deb`-Dateien nicht nativ installieren.

Nach dem Push der Paketierung auf `main`:

1. Öffne **Actions → Build Linux .deb packages** und starte **Run workflow**.
2. Lade für dein Gerät das passende Artefakt herunter: `eventtech-linux-amd64` oder `eventtech-linux-arm64`.
3. Entpacke die ZIP-Datei und installiere die enthaltene `.deb`-Datei:
   `sudo apt install ./eventtech-barcode-manager_*_amd64.deb` oder
   `sudo apt install ./eventtech-barcode-manager_*_arm64.deb`
4. Starte **EventTech Barcode Manager** über das Anwendungsmenü.

Der Installer richtet GNOME Keyring als geschützten Speicher für Cloud- und Scanner-Schlüssel ein. Die
Cloud-Schlüssel von Windows werden nicht automatisch übertragen; gib den Organisationsschlüssel unter Linux
erneut ein. USB- und Bluetooth-HID-Scanner funktionieren als Tastatureingabe; die Auswahl einzelner Scanner-
Geräte bleibt Windows vorbehalten.
