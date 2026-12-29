> **Hinweis zum Wechsel auf signierte Pakete**  
> Dieses Repository dokumentiert den bisherigen Git-Stand bis 1.7.4. Neue Pakete werden über [Arvelaro Systems · Bilderrahmen](https://github.com/ArvelaroSystems/Bilderrahmen) bereitgestellt. Der bisherige Git-Updater wechselt nicht automatisch auf den neuen Kanal. Bitte bis zur Freigabe des ersten signierten Pakets die bestehende Installation weiterverwenden und beim Umstieg die dortigen Hinweise zur Prüfung des öffentlichen Schlüssels beachten. Die folgende Anleitung bezieht sich auf den bisherigen Stand.

# picture_frame · 1.7.4

Lokale HDMI-Diashow für Raspberry Pi 5 und 4. Die Bedienung erfolgt im Browser des Telefons, Tablets oder PCs. Die Wiedergabe funktioniert ohne WLAN und Internet. Für die Erstinstallation und GitHub-Updates wird Internet benötigt. Keine Abos, keine externen Schriftarten, keine Cloud für Medien.

## Upgrade von Versionen vor 1.6.0

Auf einem bereits eingerichteten Bilderrahmen einmal vor dem Dashboard-Update ausführen. Die Neuinstallation bringt die Pakete mit.

```bash
sudo apt-get update
sudo apt-get install -y python3-cryptography poppler-utils
```

Danach **Einstellungen → Gerät → GitHub-Update starten**. Die Caddy-Konfiguration und WSS 1.0.1 bleiben unverändert.

### Anmeldung merken

Für Admins und normale User bietet die HTTPS-Web-App **30 Tage angemeldet bleiben**. Auf dem eigenen Gerät aktiviert lassen, auf gemeinsam genutzten Geräten abwählen. Die App hinterlegt einen nicht exportierbaren privaten Geräteschlüssel in IndexedDB. Der Pi speichert den öffentlichen Schlüssel und das Ablaufdatum beim Konto. Die normale Sitzung läuft bis zu zwölf Stunden. Beim erneuten Öffnen wird bei Bedarf eine neue Sitzung per signierter Einmalabfrage eingerichtet. Pro Konto sind bis zu zwölf Geräte hinterlegt. Bei Abmeldung wird das Gerät entfernt, beim Passwort- oder Rollenwechsel werden alle Geräte des Kontos abgemeldet. Nach Verlust eines Geräts sofort das Kennwort ändern. Lokaler HTTP-Zugriff unterstützt nur die bisherige Sitzung.

### Gruppenzugang vor Ort

Im Browser die lokale IPv4-Adresse oder den Gerätenamen (z. B. `http://bilderrahmen.local`) öffnen, **Gruppe** wählen und den Gruppennamen eingeben. Alle Personen im selben Netz mit Kenntnis des Namens können die Medien dieser Gruppe ansehen, hinzufügen und löschen. Für den Einsatz ein vertrauenswürdiges Netz ohne fremde Teilnehmer verwenden. Keine Portweiterleitung oder vorgeschaltete Proxys mit lokaler Quelladresse einrichten.

Der Dienst prüft beim Login und jeder authentifizierten Gruppenanfrage die direkte IPv4-Verbindung und die aktuelle Netzmaske der angesprochenen LAN- oder WLAN-Schnittstelle. Der WSS-Zugang, der Setup-Hotspot und andere Subnetze sind ausgeschlossen. Die öffentliche HTTPS-Web-App bleibt den anderen Konten vorbehalten. Mit 1.6.2 entfernt der Dienst alte Kennworthashes und registrierte Geräte der Gruppen beim Start. Gruppennamen, Logos und Medien bleiben bestehen.

### Ordner

- **Allgemein** enthält die bisherigen Medien. Ab Version 1.7.3 können auch bisherige User-Konten Medien in allen Ordnern ansehen, hochladen, ersetzen und löschen.
- **Einstellungen → Gruppen → + Gruppe** legt bis zu sechs Gruppen an. Gruppenname und Login sind identisch (1–40 Zeichen, auch Umlaute und Leerzeichen). Gruppen verwenden kein Passwort. Das Gruppenlogo (PNG, JPEG oder WebP) ist optional. Für runde Motive PNG oder WebP mit transparenten Ecken verwenden. Der Schatten folgt der Kontur und fällt wie beim Hauptlogo nach unten. Ohne Gruppenlogo bleibt nur das vorhandene Hauptlogo sichtbar. **Bearbeiten** erlaubt Umbenennen sowie Logo- und Positionswechsel. Ohne neue Datei bleibt das bisherige Logo erhalten. Zum Entfernen **Gruppenlogo entfernen** auswählen und speichern. Das Löschen entfernt Konto und Gruppe aus der Wiedergabe. Die Dateien bleiben im geschützten Verzeichnis `/var/lib/picture-frame/archiv` und belegen weiter Speicherplatz.
- **Mediathek** bietet Admins die Ordnerauswahl. Ein Gruppenkonto sieht nur den eigenen Ordner und darf dort hochladen und löschen. Für eine gleichnamige Datei zuerst die alte löschen. Admins können die Reihenfolge am Desktop ändern.
- In der Mediathek oben links markieren. Der rote Papierkorb neben dem Speicherbalken löscht nach Bestätigung nur die markierten Dateien im geöffneten Ordner. Ein Ordnerwechsel hebt die Auswahl auf.
- Nur im Event-Ordner lässt sich die Reihenfolge ändern. Am PC das Vorschaubild auf die Zielposition ziehen, auf dem Handy den Griff oben rechts benutzen. Alternativ den Griff fokussieren und die Pfeiltasten verwenden.
- Alle gültigen Änderungen unter **Einstellungen → Anzeige** werden automatisch gespeichert. Bei Text, Zahlen und Reglern erfolgt das nach einer kurzen Eingabepause.
- **Event** wird einmal pro Durchlauf als zusammenhängende Folge an einer zufälligen Stelle eingefügt. Die Reihenfolge entspricht der Mediathek (neue Einträge nach Dateiname). Eventname, Position, Hintergrundfarbe und Transparenz unter **Einstellungen → Anzeige → Event** wählen. 0 % zeigt die Farbe deckend, 100 % blendet den Hintergrund aus. Standard ist Schwarz mit 35 % Transparenz. Die Schrift bleibt weiß. Ein leerer Titel blendet den Text aus.
- **Ankündigungen** nimmt auch unverschlüsselte PDFs bis 40 MiB und 50 Seiten an. Jede PDF-Seite wird beim Upload lokal in ein Bild umgewandelt und in Seitenfolge vollständig angezeigt. Die Mediathek zeigt die erste Seite vollständig als kleines Vorschaubild. Anzeigedauer unter **Einstellungen → Anzeige** pro Foto oder PDF-Seite separat von 1 bis 86400 Sekunden, voreingestellt 20. Videos spielen wie in den anderen Ordnern bis zum Ende.
- „Bearbeiten“ öffnet ein Popup mit dem Gruppenlogo. Der Stift ersetzt das Bild, der Papierkorb entfernt nur das Logo. Änderungen an Gruppen werden automatisch gespeichert. Den Namen mit Enter oder beim Verlassen des Felds übernehmen. Logo und Position werden direkt beim Auswählen gespeichert.
- **Einstellungen → Protokoll** zeigt Administratoren die laufende und die beiden vorherigen Runden. Die lokale SQLite-Datei unter `/var/lib/picture-frame/playback.sqlite3` enthält Namen und Zeiten, keine Bildinhalte. Der Player meldet jeden Wechsel. Die Dauer reicht vom Einblenden bis zum nächsten Wechsel einschließlich Standzeit und Ladezeit. Beim Stromausfall bleibt die letzte Dauer unbekannt. Die Messung erfolgt in Chromium, der Fernseher liefert keine Bildbestätigung.
- Der Soll-Ist-Vergleich zählt PDF-Seiten einzeln. Eine vollständige Ankündigung zählt erst, wenn alle Seiten gezeigt wurden. Fehler, entfernte Medien und zusätzliche Anzeigen werden ausgewiesen. Änderungen am Modus gelten für die nächste Runde. Ein einzelnes normales Standbild bleibt dauerhaft stehen.
- **Zufallswiedergabe** mischt alle Ordner in einer gemeinsamen Runde. Jedes abspielbare Foto und Video kommt einmal vor, das Event bleibt als geordnete Folge zusammen. Jede Ankündigung erscheint dreimal verteilt über die Runde, bei PDFs jeweils mit allen Seiten in Reihenfolge. Bei sehr wenigen anderen Medien sind direkte Wiederholungen möglich. Gelöschte Dateien entfallen sofort, neue Dateien kommen ab der nächsten Runde dazu. Ein Player-Neustart beginnt eine neue Runde.
- In beiden Modi wird der Plan vor jeder Runde neu berechnet. Ankündigungen werden dreimal möglichst gleichmäßig nach der Anzahl der Medien verteilt. Events bleiben zusammen und können Abstände verschieben. Bei Listenwiedergabe werden Gruppenmedien einzeln eingestreut. Die Reihenfolge der allgemeinen Medien bleibt bei ausgeschalteter Zufallswiedergabe erhalten. Das Hauptlogo bleibt sichtbar. Seine Ecke ist bei den Gruppen- und Eventpositionen ausgeblendet. Bei nachträglichen Konflikten wechselt die Zusatzanzeige automatisch auf die gegenüberliegende Seite.

Die neuen Ordner liegen unter `/var/lib/picture-frame/ordner`, die bisherigen Dateien bleiben unter `/var/lib/picture-frame/bilder`. PDFs über die Mediathek hochladen. Bei Sicherungen das gesamte Datenverzeichnis einschließlich `pdf-seiten` und `users.json` schützen und gemeinsam sichern.

## Als Web-App installieren

Nach dem Update die HTTPS-Adresse des Dashboards öffnen. Die lokale HTTP-IP bleibt für den Browserzugriff verfügbar.

- iPhone oder iPad in Safari über **Teilen → Zu Home-Bildschirm hinzufügen** und, sofern angeboten, **Als Web-App öffnen** aktivieren.
- Android in Chrome über **⋮ → Zum Startbildschirm hinzufügen → Installieren**. Für den App-Modus die Installation wählen, sofern auch eine einfache Verknüpfung angeboten wird.
- Anschließend über das neue Symbol **Bilderrahmen** starten. Beim ersten Start ist eventuell eine neue Anmeldung nötig. Bereits bestehende einfache Lesezeichen ggf. ersetzen.

Das Manifest bevorzugt Vollbild und verwendet sonst den eigenständigen App-Modus. Systemleisten sind geräteabhängig. Updates laufen weiter über **Einstellungen → Gerät**. Die Verwaltung benötigt eine Verbindung zum Pi. Kein Service Worker speichert Dashboard, Anmeldedaten oder Medien offline. Die HDMI-Diashow bleibt unabhängig davon.

Manifest und App-Symbole verwenden feste Varianten der Logo-Adresse und funktionieren mit WSS 1.0.1. Die PNG-Symbole entstehen aus dem mitgelieferten SVG über den SVG-Lader des Raspberry Pi OS Desktops. Falls der Update-Test wegen fehlender Grafikpakete fehlschlägt, einmal `sudo apt-get install python3-gi gir1.2-gdkpixbuf-2.0 librsvg2-common` ausführen und das Update wiederholen.

## Mediathek am Smartphone

Das Plus öffnet die Dateiauswahl. Admins und User tippen auf ein Foto oder Videostandbild und blättern durch Wischen oder mit den Pfeilen. Die Vorschau folgt der Fingerbewegung und lädt die benachbarten Bilder vor. Bei aktivierter Bewegungsreduktion entfällt die Animation. Zum Löschen in der Mediathek ein oder mehrere Medien markieren und den roten Papierkorb wählen. Im Event-Ordner lässt sich die Reihenfolge auch per Touch ändern. Der Speicherstand steht unter **Einstellungen → Gerät**.

## Dashboard im normalen LAN und WLAN

Ab 1.3.1 genügt bei Neuinstallationen die IPv4-Adresse oder der lokale Gerätename im Browser, z. B. `http://bilderrahmen.local`. Bisherige Links mit `:8080` bleiben gültig.

Bei bestehenden Geräten zuerst das GitHub-Update installieren und danach einmal per SSH `sudo bash /opt/picture-frame/current/install-http.sh` ausführen. Das Update allein installiert keine neuen Systemdienste. Falls bereits ein Webserver auf Port 80 läuft, bricht die Einrichtung des Zusatzdienstes ab.

Der Dienst `frame-http` richtet beim Booten eine eigene nftables-Tabelle für eingehendes IPv4-HTTP auf eth0 und wlan0 ein. Nur lokale Ziele werden an 8080 weitergereicht. Die Hotspot-Adresse 192.168.4.1 ist ausgenommen. Von einem zweiten Gerät mit `curl http://IP-DES-PI/health` testen. Auf dem Pi selbst bleibt der Test über 127.0.0.1:8080. Zum Abschalten `sudo systemctl disable --now frame-http` ausführen.

## Optionaler Fernzugriff für einen Bilderrahmen (ab 1.3.0)

Der integrierte Prozess `frame-remote.service` ist mit dem Vermittlungsdienst Bilderrahmen WSS 1.0.1 kompatibel. Er öffnet keinen eingehenden Port. Ein separater, bereits geschützter Relay-Server mit HTTPS, WebSocket-Unterstützung und einem eigenen Geräteschlüssel wird benötigt. Ohne Einrichtung bleibt der Fernzugriff aus.

1. Bei vorhandenen Geräten das Dashboard aktualisieren und einmal per SSH `sudo bash /opt/picture-frame/current/install-remote.sh HOSTNAME` mit dem DNS-Namen des eigenen Vermittlers ausführen (ohne https://). Bei einer Neuinstallation alternativ `sudo FRAME_REMOTE_HOST=HOSTNAME bash install.sh`. Ein vorhandener separater Agent muss vorher mit `sudo systemctl disable --now bilderrahmen-wss@agent` gestoppt werden. Auf dem Bilderrahmen wird kein privates Repository benötigt.
2. In einem vertrauenswürdigen lokalen Netz oder über eine SSH-Portweiterleitung als Admin **Einstellungen → Netzwerk → Fernzugriff** öffnen. Über ungeschütztes fremdes WLAN die Zugangsdaten nicht direkt per HTTP übertragen. Beispiel für einen lokalen SSH-Tunnel mit `ssh -L 18080:127.0.0.1:8080 BENUTZER@PI` und anschließend `http://127.0.0.1:18080`.
3. Serveradresse kontrollieren, den 64-stelligen Geräteschlüssel einfügen, aktivieren und speichern. Der Schlüssel bleibt beim Deaktivieren lokal gespeichert. Das Feld leer lassen, um ihn beizubehalten. Zum Widerruf am Vermittler rotieren. Die Anzeige aktualisiert sich etwa alle sieben Sekunden.
4. Über Mobilfunk die HTTPS-Adresse aufrufen und mit den vorhandenen Konten prüfen. Keine zusätzliche Benutzerverwaltung. Über den Tunnel ist die Kopplung schreibgeschützt. Unbekannte Routen, Ersteinrichtung und lokale Kioskfunktionen sind gesperrt. Die lokale Wiedergabe bleibt bei Ausfall der Verbindung verfügbar.

Der root-verwaltete Zielname liegt in `/etc/picture-frame-remote.host`. Der Schlüssel liegt ausschließlich auf dem Gerät in der geschützten Datei `/var/lib/picture-frame/remote.json` und auf dem Vermittler. Backups entsprechend schützen. Das Dashboard liefert nur Status und Kopplungsinformationen. Der Vermittler verarbeitet die übertragenen Daten, deshalb nur einen eigenen vertrauenswürdigen Server verwenden. Die Freigabe im fremden Netzwerk vorab abstimmen.

Der Agent liegt unter `current/deploy`. Beim Neustart des Hauptdienstes durch ein Dashboard-Update oder Rollback startet systemd auch den gekoppelten Agenten neu. Diagnose mit `systemctl status frame-remote` und `sudo journalctl -u frame-remote -n 25 --no-pager`. Bei einem Ausfall des Agenten läuft das Dashboard unabhängig weiter.

## Startbild B

**1.6.10 – bestehende Geräte mit eingerichtetem Startbild**  
Nach dem Dashboard-Update einmal als Desktop-Benutzer per SSH ausführen:

```bash
python3 /opt/picture-frame/current/deploy/start_profile.py && sudo reboot
```

Bei Neuinstallationen wird das Profil automatisch eingerichtet. Es startet das Logo direkt im labwc-Autostart und verwendet für die lokale Sitzung einen transparenten Standardzeiger. Das betrifft auch den lokalen Desktop außerhalb von Chromium. Die Bedienung über andere Geräte bleibt unverändert. Zum Zurücknehmen denselben Befehl mit `--restore` direkt hinter `start_profile.py` ausführen. Die EEPROM-Einstellungen bleiben unverändert. Beim HDMI-Moduswechsel kann der Fernseher kurz schwarz bleiben.


Ab 1.6.7 wird die Plymouth-Verzögerung auf null gesetzt und das Standard-Startabbild der Firmware-Partition geprüft (Pi 5 mit kernel_2712.img bzw. Pi 4 mit kernel8.img). Bei eigener Kernel- oder initramfs-Auswahl die verwendete Datei separat prüfen. Nach dem Neustart zeigt `sudo bash /opt/picture-frame/current/install-splash.sh --check` die aktiven Bootoptionen und die eingebetteten Dateien. Beim frühen Logo müssen HDMI und der Kernel bereits aktiv sein.

Das feste Startbild mit den blauen Lichtwellen liegt lokal unter `web/boot.png`. Es benötigt keine Verbindung zum Internet. Im Dashboard gibt es dafür keine Einstellungen.

Bei einer Neuinstallation richtet der Installer das Startbild ein. Bei vorhandenen Geräten zuerst das Dashboard-Update installieren, dann einmal per SSH auf dem Pi ausführen und die Fertigmeldung abwarten.

```bash
sudo bash /opt/picture-frame/current/install-splash.sh && sudo reboot
```

Während der Einrichtung werden Pakete installiert und die initramfs-Dateien neu erstellt. Stromversorgung bis zum Abschluss sicherstellen. Der Installer sichert die Bootparameter und den Namen des bisherigen Plymouth-Themas unter `/var/backups/picture-frame-splash`. Für verschlüsselte Systeme mit Einträgen in crypttab ist das Skript nicht vorgesehen.

- Ab der frühen Kernelanzeige ist eine farbreduzierte Fassung in Full HD vorgesehen. Der Pi skaliert das frühe Bild nicht. Je nach Monitor erscheinen anfangs Ränder oder ein mittiger Ausschnitt. Firmware, HDMI-Synchronisation und Auflösungswechsel können vorübergehend sichtbar bleiben.
- Plymouth zeigt das Motiv mit animierten Ladepunkten. Ein temporäres Wayland-Fenster überbrückt den Kioskstart. Es schließt sich 180 ms nach Erkennung des ersten lokalen Playerabrufs (nach der Zeichenpause für das Browserlogo) oder nach spätestens 60 Sekunden.
- Der Player blendet zum ersten geladenen Medium über. Ohne Medien blendet er nach 2,5 Sekunden zur leeren Anzeige über. Die Drehung der Diashow betrifft nur die Wiedergabe. Der Bootscreen ist für Querformat ausgelegt.
- Das Dashboard-Update allein aktualisiert den Player. Es verändert die Bootpartition nicht.

Um die frühere Bootkonfiguration wiederherzustellen, `sudo bash /opt/picture-frame/current/install-splash.sh --restore` ausführen und neu starten. Die Wiederherstellung bricht ab, falls die Bootparameter inzwischen anderweitig verändert wurden. Kiosk und Player behalten das Motiv.

## Update bei veralteter Versionsanzeige

Wenn eine ältere Version trotz verfügbarer Aktualisierung „Software ist aktuell“ meldet, per SSH einmal `sudo systemctl start picture-frame-update.service` ausführen. Anschließend `cat /run/picture-frame-update/status` und `cat /opt/picture-frame/current/VERSION` prüfen und das Dashboard neu laden. Dieser Dienst lädt den Hauptzweig direkt per Git und behält Versionsvergleich, Tests und Rückfall auf die vorherige Installation bei. Bei Fehlern hilft `sudo journalctl -u picture-frame-update.service -n 50 --no-pager`.

## Kiosk ab 1.1.2

Nach dem Dashboard-Update einmal als Desktop-Benutzer `systemctl --user restart frame-kiosk.service` ausführen oder den Pi neu starten. Chromium nutzt ein eigenes temporäres Profil unter `$XDG_RUNTIME_DIR/frame-display`. Die Vorgaben werden bei jedem Kioskstart neu geschrieben. Übersetzungsvorschläge, Passwortspeicherung und Webbenachrichtigungen sind für die Anzeige deaktiviert. Der Kiosk verwendet `--password-store=basic` ohne Desktop-Schlüsselbund. Dieses Profil ist nur für die lokale Live-Ansicht vorgesehen. Darin keine Zugangsdaten eingeben. Andere Browserprofile und der Systemschlüsselbund bleiben unverändert.

## HDMI und Fotohintergrund ab 1.1.0

Bei einem Update von älteren Versionen zuerst das GitHub-Update im Dashboard durchführen. Danach einmal als angemeldeter Desktop-Benutzer per SSH ausführen (bei Neuinstallation bereits enthalten).

```bash
sudo apt-get update && sudo apt-get install -y wlr-randr && systemctl --user restart frame-kiosk.service
```

Unter **Anzeige → HDMI-Auflösung** den bevorzugten TV-Modus (Automatisch), HD (1280 × 720) oder Full HD (1920 × 1080) wählen und speichern. Der Kiosk prüft alle vier Sekunden den ersten aktiven HDMI-Ausgang unter labwc, auch nach erneutem Anschließen. Bei fester Größe wird eine angebotene Frequenz möglichst nahe 60 Hz verwendet. Fehlt die Größe, gilt der bevorzugte Modus des TVs oder die aktuelle Einstellung. Die Rückmeldung zeigt den gemessenen Modus mit kurzer Verzögerung. Die Wahl betrifft den laufenden Desktop ab Kioskstart. Bootbild und andere Anschlüsse bleiben unverändert.

**Fotohintergrund C** ist bei „Vollständig anzeigen“ voreingestellt. Er füllt freie Flächen mit einer weichgezeichneten Kopie des Fotos. Unschärfe, Abdunklung und Randbreite lassen sich anpassen. Für Texttafeln bei Bedarf „Einfarbig“ wählen. Videos nutzen die Grundfarbe. Das Logo bleibt separat.

## Vorbereitung

- Raspberry Pi OS **64 Bit mit Desktop, Debian 13 Trixie und labwc** frisch installieren. Beim Pi 5 mit M.2 HAT+ empfiehlt sich die NVMe als Systemlaufwerk. Bei Systemstart von SD liegen auch die Medien standardmäßig auf der SD. Es wird keine SSD formatiert oder automatisch eingebunden.
- Im Raspberry Pi Imager den ersten Benutzer (UID 1000), WLAN, Hostnamen z. B. bilderrahmen und bei Bedarf SSH einrichten. Für den Dauerbetrieb ausreichendes Netzteil und Kühlung vorsehen.
- TV vor dem Booten einschalten und per Micro-HDMI anschließen. Raspberry Pi OS wählt den Bildschirmmodus über HDMI. Chromium verwendet die gesamte verfügbare Fläche, auch bei einer anderen Auflösung als 1920 × 1080.
- Die Installation aktiviert die automatische Desktop-Anmeldung und deaktiviert die Bildschirmabschaltung. Ein eigenes Gerät verwenden. Wer physischen Zugriff hat, kann den Kiosk verlassen.

## Installation

Im Terminal des Pi oder per SSH als normaler Benutzer ausführen.

```bash
sudo apt update && sudo apt install -y git
git clone https://github.com/jotebu/picture_frame.git
cd picture_frame
bash install.sh
```

Der Installer installiert Debian-Pakete, prüft die Anwendung mit temporären Testdaten und richtet systemd, labwc und die lokale Speicherung ein. Den **Einrichtungscode** aus dem Terminal aufbewahren. Anschließend `sudo reboot` ausführen. Bis zur ersten Mediendatei bleibt das TV-Bild schwarz.

1. Im selben Netz `http://bilderrahmen.local` oder `http://IP-DES-PI` öffnen. Den tatsächlichen Namen zeigt die Installation, die IP liefert `hostname -I`.
2. Einrichtungscode, frei gewählten Admin-Namen und Passwort eingeben. Den Code kann man vor der Einrichtung mit `sudo cat /var/lib/picture-frame/setup-code` nachlesen. Nach erfolgreicher Anlage wird er gelöscht.
3. Reguläre Benutzernamen bestehen aus 2 bis 32 Kleinbuchstaben, Ziffern, Punkt, Bindestrich oder Unterstrich. Mit Buchstabe oder Ziffer beginnen. Passwortlänge 12 bis 100 Zeichen.
4. Dateien auf die gestrichelte Fläche ziehen oder diese zur Dateiauswahl antippen. Die Uploads laufen nacheinander. Videos werden anschließend automatisch vorbereitet.

**Netzwerkgrenze** Das Dashboard verwendet HTTP ohne Transportverschlüsselung. Nur in einem vertrauenswürdigen, abgeschotteten LAN verwenden. Keine Portweiterleitung ins Internet. Für entfernten Zugriff VPN oder HTTPS mit einem geeigneten Reverse Proxy einsetzen. Das lokale Display vertraut ausschließlich auf die Loopback-Verbindung mit dem lokalen Host-Header. Port 8080 nicht über einen Proxy unter diesem Host-Header weiterreichen.

## Dashboard

Nach dem Login öffnet sich die Mediathek direkt. Einzelne oder mehrere Fotos und Videos auf die gestrichelte Fläche ziehen und loslassen. Der Upload startet sofort. Alternativ die Fläche anklicken oder antippen und Dateien auswählen. Über das Zahnrad oben rechts gelangt der Admin zu Anzeige, Logo, Netzwerk, Benutzer und Gerät. Das Haus führt zur Mediathek zurück. Unter Gerät erscheinen CPU-Temperatur und Lüfterdrehzahl, sofern die Sensoren verfügbar sind. Die Lüfterregelung bleibt beim Betriebssystem. Im Kontomenü oben rechts wählen alle Benutzer Dunkel, Hell oder Auto. Auto folgt der Systemeinstellung. Die Auswahl wird im jeweiligen Browser gespeichert. Unter „Passwort ändern“ das bisherige Passwort und zweimal das neue eingeben. Danach nur das betroffene Konto neu anmelden.

**Upgrade von 0.3.0** Für die Kurzadresse im Hotspot einmal im ursprünglichen Klon `git pull --ff-only && sudo bash install.sh` ausführen. Das bereits eingerichtete Hotspot-Passwort bleibt erhalten. Das Dashboard-Update allein aktualisiert nur die Webanwendung. Im Hotspot leitet der WLAN-Dienst HTTP auf Port 80 an 8080 weiter, ausschließlich für wlan0 und 192.168.4.1. Die alte Adresse mit Port 8080 funktioniert weiter.

### Logo auf dem Fernseher

Unter **Einstellungen → Logo** gibt es zwei unabhängige Speicherplätze. Unter **Festes Logo** einmal das Standardlogo hochladen. Unter **Eigenes Logo** lässt sich eine Alternative hinterlegen. Beide Dateien liegen lokal auf dem Pi und bleiben bei Updates erhalten. Akzeptiert werden PNG, WebP und JPEG bis 8 MiB und 12 Megapixel.

| Darstellung | Ergebnis |
| --- | --- |
| D · Weicher weißer Rand | Weiße Fläche mit Innenabstand, abgerundeten Ecken, weicher Außenkante, dezentem Schatten und 3 % Abstand zum Bildschirmrand |
| C · Weiße Eckblende | Weißer Hintergrund bündig an beiden Bildrändern, groß gerundete Ecke zur Bildmitte |
| Original ohne Rahmen | Eigene Transparenz bleibt sichtbar, ohne zusätzliche weiße Fläche |

Die Vorschau zeigt die gewählte Position im Quer- oder Hochformat. **Logo speichern** aktiviert den gewählten Platz, den Stil und die Ecke. Eine neue Datei ist nur beim ersten Hochladen oder Ersetzen nötig. **Entfernen** löscht den gewählten Speicherplatz. Die Einblendung steht über Bildern, Videos und Übergängen und bleibt in Pausen und bei leerer Mediathek sichtbar. Vorhandene Logos aus 0.3.1 bleiben unter „Eigenes Logo“ im bisherigen Stil erhalten.

## WLAN am Standort ohne LAN

**Upgrade auf 1.6.5** Nach dem Dashboard-Update einmal per SSH `sudo bash /opt/picture-frame/current/install-wifi.sh` ausführen. Achtung, der Dienst behält das aktive, über das Dashboard gespeicherte Standort-WLAN und entfernt weitere vom Bilderrahmen angelegte WLAN-Profile. Separat im Betriebssystem oder im Imager angelegte Profile bleiben unberührt. Ohne aktive WLAN-Verbindung wartet die Bereinigung bis zur erfolgreichen Verbindung. Vorher benötigte Zugangsdaten sichern. Der Setup-Hotspot bleibt separat.

**Vor der Abfahrt** die Installation mit Internet abschließen. Beim Setup ein separates, zufälliges Passwort für den Hotspot wählen (12–63 druckbare ASCII-Zeichen). Es bleibt bei erneuter Installation erhalten. Alternativ liest `sudo bash install.sh --hotspot-key-stdin` die erste Zeile der Standardeingabe als Passwort und ersetzt einen vorhandenen Schlüssel. Das Passwort nur lokal bereitstellen. Falls abgefragt, das WLAN-Land passend zum Einsatzort angeben. Den Dashboard-Admin mit dem Einrichtungscode anlegen und die Medien aufspielen. Der Login hat ein eigenes Passwort.

1. Gerät starten. NetworkManager verbindet sich mit bekannten WLANs. Bleibt wlan0 rund 60 Sekunden getrennt, startet der Pi nach einem Scan **Bilderrahmen-Setup** im 2,4-GHz-Band. Ein LAN-Kabel verhindert den Start nicht. Eine bestehende WLAN-Verbindung ohne Internet genügt für den normalen Betrieb.
2. Handy mit **Bilderrahmen-Setup** verbinden. Die Meldung „Kein Internet“ akzeptieren und im WLAN bleiben. Im Browser [http://192.168.4.1](http://192.168.4.1) öffnen. Bei Problemen mobile Daten oder VPN vorübergehend ausschalten.
3. Als Admin unter **Netzwerk** das Standort-WLAN auswählen, Passwort eingeben und **Verbinden und speichern** drücken. Auch manuelle Eingabe und versteckte SSIDs sind möglich. Unterstützt werden persönliche WPA2-PSK-Netze mit DHCPv4 und Passphrasen aus 8–63 druckbaren ASCII-Zeichen. Offene Netze, reine WPA3-SAE-Netze und Firmen-WLAN mit Benutzerzertifikat sind nicht vorgesehen.
4. Der Hotspot verschwindet beim Wechsel. Nach erfolgreicher Verbindung das Smartphone ins Zielnetz wechseln, über den Hostnamen oder die neue IP anmelden. Bei einem Fehler zuerst das bisherige WLAN und anschließend den Setup-Hotspot prüfen. Das alte Profil bleibt erhalten. Ein neu verbundenes und gespeichertes WLAN ersetzt das alte. Bei einem fehlgeschlagenen Wechsel versucht der Pi zuerst, das vorige WLAN wiederherzustellen.
5. Die Netzliste stammt vom letzten Scan. **Netze suchen** unterbricht einen aktiven Hotspot kurz. Danach wieder verbinden. Ohne verbundene Geräte prüft der Pi im Hotspot-Modus alle fünf Minuten bei vorhandenen Profilen auf wieder erreichbare Netze.

**Netzwerk** zeigt Geräteadressen und WLAN-Signal. Nur Admins können das Standort-WLAN wechseln oder den Hotspot starten. Das Hotspot-Passwort bleibt im Dashboard unveränderlich. Bei vergessenem Schlüssel am Pi mit `sudo cat /etc/picture-frame/hotspot.key` nachsehen. Keine Schlüssel in Screenshots oder Fehlerberichte aufnehmen.

**Technik und Grenzen** Der unabhängige Dienst `frame-wifi` steuert NetworkManager auf wlan0. Er sperrt im Setup-Modus Weiterleitung über wlan0 per nftables und verwendet die eigene Tabelle inet frame_setup. Das Setup-Netz 192.168.4.0/24 darf sich nicht mit einem gleichzeitig angeschlossenen LAN überschneiden. Der Pi stellt kein Internet-Gateway bereit. Das Dashboard nutzt HTTP, auch für die Übermittlung der WLAN-Daten. Nur im eigenen geschützten Setup-WLAN oder in vertrauenswürdigen Netzen verwenden. Am Standort muss die Kommunikation zwischen Smartphone und Pi im WLAN erlaubt sein.

**Upgrade von 0.2.0** Einmal im Git-Klon `git pull --ff-only && bash install.sh` ausführen und neu starten. Das reine Dashboard-Update installiert den neuen Systemdienst und seine Debian-Pakete nicht. Für die Erstinstallation genügen die normalen Schritte oben. Auch spätere Änderungen am privilegierten WLAN-Dienst erfordern eine erneute Installation. Diagnose über `systemctl status frame-wifi` und `journalctl -u frame-wifi -n 50 --no-pager`.

**Standorttest** Mit laufender Diashow den Setup-Hotspot manuell starten, vom Handy aus ein absichtlich falsches Passwort testen und nach der Rückkehr korrekt verbinden. Danach ohne LAN und außerhalb des bekannten WLANs neu starten. Hotspot, Upload, Wiedergabe und erneute Verbindung prüfen.

## Rechte und Bedienung

| Funktion | Admin | User | Gruppe |
| --- | --- | --- | --- |
| Neue Dateien hochladen | Alle Ordner | Alle Ordner | Eigene Gruppe |
| Ersetzen | Ja | Ja | Nein |
| Löschen und Vorschau | Alle Ordner | Alle Ordner | Eigene Gruppe |
| Event sortieren | Ja | Ja | Nein |
| Einstellungen und Protokoll | Ja | Nein | Nein |
| Konten und Gruppen verwalten | Ja | Nein | Nein |
| Eigenes Passwort ändern | Ja | Ja | Entfällt |
| Darstellung ändern | Ja | Ja | Ja |
| Neustart, Gerätename, Lüfterprofil, Update | Ja | Nein | Nein |

Unter **Einstellungen → Benutzer** die Rolle Admin oder User beim Anlegen wählen oder in der Kontoliste ändern. User ist vorausgewählt und erhält Zugriff auf die gesamte Mediathek. Die bisherigen Kennwörter bleiben beim Rollenwechsel erhalten. Admins können weitere Admins anlegen. Das bei der Einrichtung angelegte Hauptkonto ist immer Admin. Es wird in der Benutzerverwaltung weder aufgelistet noch zur Änderung oder Löschung freigegeben. Bei alten Installationen ohne Markierung übernimmt das erste noch vorhandene Admin-Konto in der gespeicherten Reihenfolge diese Funktion. Ein zusätzliches Konto kann sich nicht selbst löschen. Nur Admins dürfen Rollen zuweisen. Änderungen der Rolle und Löschungen beenden laufende Sitzungen des betroffenen Kontos. Medien bleiben erhalten. Neue Dateien erscheinen ohne Freigabeschritt auf dem TV. Nur vertrauenswürdige Personen einladen. Sitzungen enden spätestens nach zwölf Stunden oder bei Neustart des Servers.

- **Fotos** – JPG/JPEG bis 64 Megapixel, PNG und WebP bis 32 Megapixel, jeweils maximal 40 MiB. Bei JPEGs mit eingebetteten Zusatzbildern (MPO) wird das Hauptbild geprüft. Die Originaldatei bleibt unverändert. Chromium wertet die EXIF-Ausrichtung aus. Bei HEIC-Fotos vor dem Hochladen als JPEG exportieren.
- **Handyvideos** – MOV, MP4, M4V und 3GP bis 512 MiB pro Datei. FFmpeg prüft den Videostream und erstellt eine H.264/AAC-Kopie mit 30 fps bis Full HD im Quer- oder Hochformat. Die Drehinformation des Videos wird beim Umwandeln berücksichtigt. HEVC kann besonders bei 4K auf dem Pi länger dauern. HDR/Dolby Vision wird nicht farbverbindlich konvertiert. Für vorhersehbare Farben SDR aufnehmen. Für Originale und Kopien ausreichend Platz lassen. Bei knappem Speicher kann die Konvertierung warten oder fehlschlagen.
- **Anzeige** – Bilddauer 1 bis 86400 Sekunden. Videos spielen bis zum Ende, Ton ist anfangs aus. Während der zusätzlichen Standzeit (0 bis 60 Sekunden) bleibt das Foto oder das letzte Videobild sichtbar. Der gewählte Übergang startet, sobald die nächste Datei bereit ist. Bereits gespeicherte Pausenzeiten gelten als zusätzliche Standzeit. Für einen unmittelbaren Übergang 0 einstellen. Dateien per Pfeil verschieben oder Zufall wählen. Neue Dateien folgen alphabetisch auf die manuell sortierten.
- **Effekte** – Direkter Wechsel, Überblenden, links oder aufwärts schieben, Zoom, Wischen, über Schwarz oder Zufall. Der Zufallsmodus lässt „Über Schwarz“ aus. Dauer 0 bis 5000 ms, begrenzt auf die Bilddauer bzw. Videolänge. Ken Burns animiert Fotos durch leichten Zoom und Schwenk. Für vollständig sichtbare Texttafeln die Bewegung ausschalten und „Vollständig anzeigen“ wählen.
- **Ausrichtung** – 0°, 90°, 180° oder 270°. Nur die Medienfläche wird gedreht. Wenn der Desktop schon gedreht ist, 0° wählen.

## Gerät und Speicher

Die Mediathek zeigt beiden Rollen die nutzbare Kapazität des lokalen Dateisystems. Systemdateien und temporäre Videokopien zählen bei der Belegung mit. Das Backend begrenzt Medien auf eine Gesamtbelegung von 90 % des Dateisystems. Externe Schreibvorgänge sind von dieser Anwendung unabhängig. Während einer Umwandlung wird Platz für Video und Vorschau vorübergehend reserviert.

Unter **Gerät** erscheinen CPU-Auslastung, RAM, Speicher, Betriebszeit, Temperatur, Lüfterdrehzahl und Netzwerkstatus. Die CPU-Anzeige braucht zwei Messungen. Beim Start, alle sechs Stunden und bei jedem Klick auf den Update-Button ermittelt der Pi mit `git ls-remote` den aktuellen Commit von `main` und liest `VERSION` direkt aus diesem Commit. Zwischenversionen sind nicht erforderlich. Bei Verbindungsfehlern versucht er es nach 15 Minuten erneut. Eine neuere Version wird mit einem roten Punkt gemeldet.

### Automatische Kühlung für den Raspberry Pi 5

Bei bisherigen Installationen einmal **nach dem Dashboard-Update** über SSH `sudo bash /opt/picture-frame/current/install-fan.sh` ausführen. Die Neuinstallation richtet den Helfer bereits ein. Der Helfer erlaubt nur drei feste Firmwareprofile. Das Einrichten des Helfers ändert die aktuelle Kurve nicht. Vorausgesetzt wird ein funktionierender, vom Pi gesteuerter Lüfter am offiziellen Lüfteranschluss. Keine eigene Lüfterkurve oder zusätzliche Lüftersteuerung parallel verwenden.

| Profil | Stufe 1 | Stufe 2 | Stufe 3 | Volle Leistung |
| --- | ---: | ---: | ---: | ---: |
| Leise | 55 °C | 60 °C | 67,5 °C | 75 °C |
| Standard (Systemvorgabe) | 50 °C | 60 °C | 67,5 °C | 75 °C |
| Leistung | 43 °C | 52 °C | 60 °C | 70 °C |

Profil speichern und den Pi anschließend über „Neu starten“ neu booten. Linux regelt die Drehzahl unabhängig von der Webanwendung. Standard entfernt nur den von picture_frame verwalteten Abschnitt in /boot/firmware/config.txt. Die erste Änderung sichert die ursprüngliche Datei als config.txt.before-picture-frame-fan neben der Konfiguration. Nach dem Neustart Temperatur und Drehzahl unter Last prüfen.

## Update und Sicherung

Unter **Gerät** prüft „GitHub-Update starten“ direkt die Versionsnummer des öffentlichen Branches `main`. Nur bei einer höheren Version startet die Installation. Das Fortschrittsfenster bleibt bis zur Rückmeldung des Servers geöffnet. Nur verwenden, wenn diesem Repository vertraut wird. Es ist keine Signaturprüfung eingerichtet. Der Updater prüft Skripte und Tests vor dem Wechsel, startet den Dienst neu und schaltet bei fehlgeschlagenem HTTP-Starttest auf die vorherige Programmversion zurück. Nach dem Wechsel neu anmelden. Der Laufstatus ist unter Gerät sichtbar. Betriebssystem, Pakete, systemd-Einheiten und der privilegierte Helfer werden dadurch nicht ausgetauscht. Bei Änderungen daran die Installationsanleitung der neuen Version beachten und gegebenenfalls `git pull --ff-only && bash install.sh` im ursprünglichen Klon ausführen.

Programm unter `/opt/picture-frame/current`, Originale unter `/var/lib/picture-frame/bilder`, Einstellungen und Konten unter `/var/lib/picture-frame`. Dieses Verzeichnis regelmäßig geschützt sichern. Der Unterordner `cache` enthält nur neu erzeugbare Videokopien und Vorschaubilder. Lokale Daten gehören nicht in Git. Löschen im Dashboard entfernt das Original endgültig.

## Diagnose und Abnahme

```bash
systemctl status picture-frame
systemctl --user status frame-kiosk
journalctl -u picture-frame -n 60 --no-pager
journalctl -u picture-frame-update -n 60 --no-pager
curl -fsS http://127.0.0.1:8080/health
df -h /var/lib/picture-frame
```

Der Kiosk startet aus der Desktop-Sitzung des ersten Benutzers. Bei einem Prozessabbruch starten systemd und der Benutzer-Dienst Server bzw. Chromium neu. Bei einem eingefrorenen Tab hilft `systemctl --user restart frame-kiosk` im Konto des Desktop-Benutzers.

Vor dem Dauerbetrieb auf der Zielhardware testen:

1. Hoch- und Querformatfoto, Samsung-MP4 und iPhone-MOV hochladen. Vorschauen, Farbe, Orientierung und Ton prüfen.
2. User-Konto testen, Vorschau, Ersetzen und Löschen prüfen und den fehlenden Einstellungszugriff kontrollieren.
3. TV drehen, Anpassung und Übergänge prüfen. WLAN trennen, einen kompletten Durchlauf und anschließenden Neustart ohne Netz prüfen.
4. Nach Wiederverbindung Einstellungen und Dateiliste prüfen. Einen längeren Probelauf mit typischen Videodateien durchführen.

## Entwicklung

`app.py` enthält FastAPI, Konten, lokale Dateien und den FFmpeg-Worker. Ein Uvicorn-Worker ist erforderlich. `web/` enthält Dashboard und Kiosk. `deploy/` enthält die Dienste und den Helfer für drei Systemaktionen. Die Installations- und Update-Skripte liegen im Hauptverzeichnis.

Tests mit Python 3.13, FastAPI, HTTPX, Pillow und FFmpeg über `python3 -m unittest -v test_frame test_wifi` (zusätzlich python3-dbus). Mit Node.js zusätzlich `node test_player.js`. Die Simulation prüft Wiedergabeentscheidungen, keine realen HDMI- oder Decoderfunktionen.

Technische Referenzen: [Raspberry Pi Kiosk](https://www.raspberrypi.com/tutorials/how-to-use-a-raspberry-pi-in-kiosk-mode/), [M.2 HAT+](https://www.raspberrypi.com/documentation/accessories/m2-hat-plus.html), [FFmpeg Filter](https://ffmpeg.org/ffmpeg-filters.html).
