# picture_frame · 0.2.0

Lokale HDMI-Diashow für Raspberry Pi 5 und 4. Die Bedienung erfolgt im Browser des Telefons, Tablets oder PCs. Die Wiedergabe funktioniert ohne WLAN und Internet. Für die Erstinstallation und GitHub-Updates wird Internet benötigt. Keine Abos, keine externen Schriftarten, keine Cloud für Medien.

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

1. Im selben Netz `http://bilderrahmen.local:8080` oder `http://IP-DES-PI:8080` öffnen. Den tatsächlichen Namen zeigt die Installation, die IP liefert `hostname -I`.
2. Einrichtungscode, frei gewählten Admin-Namen und Passwort eingeben. Den Code kann man vor der Einrichtung mit `sudo cat /var/lib/picture-frame/setup-code` nachlesen. Nach erfolgreicher Anlage wird er gelöscht.
3. Benutzernamen bestehen aus 2 bis 32 Kleinbuchstaben, Ziffern, Punkt, Bindestrich oder Unterstrich. Mit Buchstabe oder Ziffer beginnen. Passwortlänge 12 bis 100 Zeichen.
4. Über **Medien hinzufügen** mehrere Dateien auswählen. Die Uploads laufen nacheinander. Videos werden anschließend automatisch vorbereitet.

**Netzwerkgrenze** Das Dashboard verwendet HTTP ohne Transportverschlüsselung. Nur in einem vertrauenswürdigen, abgeschotteten LAN verwenden. Keine Portweiterleitung ins Internet. Für entfernten Zugriff VPN oder HTTPS mit einem geeigneten Reverse Proxy einsetzen. Das lokale Display vertraut ausschließlich auf die Loopback-Verbindung mit dem lokalen Host-Header. Port 8080 nicht über einen Proxy unter diesem Host-Header weiterreichen.

## Rechte und Bedienung

| Funktion | Admin | Upload-Konto |
| --- | --- | --- |
| Neue Dateien hochladen | Ja | Ja |
| Vorhandene Dateien ersetzen oder löschen | Ja | Nein |
| Mediathek und Vorschau öffnen | Ja | Nein |
| Sortieren und Anzeige konfigurieren | Ja | Nein |
| Benutzer anlegen und entfernen | Ja | Nein |
| Neustart, Gerätename, Admin-Passwort, Update | Ja | Nein |

Unter **Upload-Benutzer** zusätzliche Konten anlegen. Neue Dateien erscheinen ohne Freigabeschritt auf dem TV. Nur vertrauenswürdige Personen einladen. Bei Namenskonflikten müssen Upload-Benutzer ihre Datei umbenennen. Entfernen eines Kontos beendet dessen Sitzungen und erhält seine Medien. Es gibt genau einen Administrator. Sitzungen enden spätestens nach zwölf Stunden oder bei Neustart des Servers. Die Übertragung erfolgt ausschließlich im Dashboard. Samba ist nicht erforderlich.

- **Fotos** – JPG/JPEG, PNG und WebP bis 40 MiB und 32 Megapixel. Chromium wertet die EXIF-Ausrichtung aus. Bei HEIC-Fotos vor dem Hochladen als JPEG exportieren.
- **Handyvideos** – MOV, MP4, M4V und 3GP bis 512 MiB pro Datei. FFmpeg prüft den Videostream und erstellt eine H.264/AAC-Kopie mit 30 fps bis Full HD im Quer- oder Hochformat. Die Drehinformation des Videos wird beim Umwandeln berücksichtigt. HEVC kann besonders bei 4K auf dem Pi länger dauern. HDR/Dolby Vision wird nicht farbverbindlich konvertiert. Für vorhersehbare Farben SDR aufnehmen. Für Originale und Kopien ausreichend Platz lassen. Unter 768 MiB freiem Speicher wartet die Konvertierung.
- **Anzeige** – Bilddauer 1 bis 86400 Sekunden. Videos spielen bis zum Ende, Ton ist anfangs aus. Pause 0 bis 60 Sekunden. Eine positive Pause zeigt die Hintergrundfarbe und ersetzt die Überblendung. Dateien per Pfeil verschieben oder Zufall wählen. Neue Dateien folgen alphabetisch auf die manuell sortierten.
- **Effekte** – Direkter Wechsel, Überblenden, links oder aufwärts schieben, Zoom, Wischen, über Schwarz oder Zufall. Dauer 0 bis 5000 ms, begrenzt auf die Bilddauer bzw. Videolänge. Ken Burns animiert Fotos durch leichten Zoom und Schwenk. Für vollständig sichtbare Texttafeln die Bewegung ausschalten und „Vollständig anzeigen“ wählen.
- **Ausrichtung** – 0°, 90°, 180° oder 270°. Nur die Medienfläche wird gedreht. Wenn der Desktop schon gedreht ist, 0° wählen.

## Update und Sicherung

Unter **Gerät und Zugang** wird ein Update vom öffentlichen Branch `main` gestartet. Nur verwenden, wenn diesem Repository vertraut wird. Es ist keine Signaturprüfung eingerichtet. Der Updater prüft Skripte und Tests vor dem Wechsel, startet den Dienst neu und schaltet bei fehlgeschlagenem HTTP-Starttest auf die vorherige Programmversion zurück. Nach dem Wechsel neu anmelden. Der Laufstatus ist unter Gerät und Zugang sichtbar. Betriebssystem, Pakete, systemd-Einheiten und der privilegierte Helfer werden dadurch nicht ausgetauscht. Bei Änderungen daran die Installationsanleitung der neuen Version beachten und gegebenenfalls `git pull --ff-only && bash install.sh` im ursprünglichen Klon ausführen.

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
2. Upload-Konto testen, gleichnamige Datei ablehnen lassen und das Konto im Admin-Dashboard entfernen.
3. TV drehen, Anpassung und Übergänge prüfen. WLAN trennen, einen kompletten Durchlauf und anschließenden Neustart ohne Netz prüfen.
4. Nach Wiederverbindung Einstellungen und Dateiliste prüfen. Einen längeren Probelauf mit typischen Videodateien durchführen.

## Entwicklung

`app.py` enthält FastAPI, Konten, lokale Dateien und den FFmpeg-Worker. Ein Uvicorn-Worker ist erforderlich. `web/` enthält Dashboard und Kiosk. `deploy/` enthält die Dienste und den Helfer für drei Systemaktionen. Die Installations- und Update-Skripte liegen im Hauptverzeichnis.

Tests mit Python 3.13, FastAPI, HTTPX, Pillow und FFmpeg über `python3 -m unittest -v test_frame`. Mit Node.js zusätzlich `node test_player.js`. Die Simulation prüft Wiedergabeentscheidungen, keine realen HDMI- oder Decoderfunktionen.

Technische Referenzen: [Raspberry Pi Kiosk](https://www.raspberrypi.com/tutorials/how-to-use-a-raspberry-pi-in-kiosk-mode/), [M.2 HAT+](https://www.raspberrypi.com/documentation/accessories/m2-hat-plus.html), [FFmpeg Filter](https://ffmpeg.org/ffmpeg-filters.html).
