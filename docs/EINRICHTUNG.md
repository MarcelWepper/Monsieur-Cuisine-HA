# Einrichtung – Monsieur Cuisine für Home Assistant (Alpha)

🌐 [English](SETUP.md) · **Deutsch**

> **Inoffiziell.** Keine Verbindung zu Lidl, SilverCrest oder Tecpal. Nutzt die nicht
> dokumentierte Cloud-Schnittstelle der Monsieur-Cuisine-App – nur für dein **eigenes Konto**.
> Kann durch Änderungen des Herstellers jederzeit brechen. Alpha-Test – Rückmeldungen willkommen.

## Was du brauchst
- Home Assistant (aktuell), mit [HACS](https://hacs.xyz).
- Ein **Monsieur-Cuisine-Konto** und einen **Monsieur Cuisine Smart**. Ohne Konto wählst
  du als Region **Local Kitchen**: Rezepte, Listen und Planer bleiben dann in Home
  Assistant, und Schritt 3 entfällt.
- **Einen Browser am Computer** für die einmalige Anmeldung. Auf iPhone, iPad
  oder Android klappt sie nicht: Dort schnappt sich die Monsieur-Cuisine-App den
  Anmelde-Code. Der Anmelde-Link aus dem Einrichtungsdialog prüft das und sagt Bescheid.
- Optional: den kleinen **Browser-Helfer** aus `browser-helper/` (Chrome, Edge oder Brave).
  Mit ihm läuft die Anmeldung von allein durch, ohne ihn fügst du eine Adresse ein (Schritt 3).

## 1. Installation über HACS (benutzerdefiniertes Repository)
1. HACS → oben rechts **⋮** → **Benutzerdefinierte Repositorys**.
2. Repository: `https://github.com/MarcelWepper/Monsieur-Cuisine-HA`, Kategorie **Integration**, hinzufügen.
3. In HACS **„Monsieur Cuisine"** suchen und **herunterladen**.
4. **Home Assistant neu starten**.

## 2. Integration hinzufügen
1. Einstellungen → **Geräte & Dienste** → **Integration hinzufügen**.
2. Nach **„Monsieur Cuisine"** suchen und auswählen.

## 3. Bei Lidl anmelden
Lidl schickt den Anmelde-Code nur an eine Adresse, die in der Hersteller-App
steckt (`lidl-com.monsieur-cuisine.Companion://login/prod?code=…`). Ein Browser
kann sie nicht öffnen, also muss der Code anders zu Home Assistant. Wähle die
Region deines Kontos, klicke auf **Absenden** und dann einen von zwei Wegen.
Beide brauchen einen Computer: Auf iPhone, iPad oder Android schnappt sich die
Monsieur-Cuisine-App den Code.

### Ohne Erweiterung (Adresse einfügen)
1. **Ohne Erweiterung** wählen und den Link **Lidl-Anmeldung** im Dialog öffnen.
2. Im neuen Tab die Entwicklertools öffnen (Chrome **⌥⌘I** / **F12**; Safari:
   Entwickler → Webinformationen einblenden) und **Konsole** wählen.
3. Mit **E-Mail, Passwort und Captcha** anmelden. Bietet der Browser an, die
   Monsieur-Cuisine-App zu öffnen: **Abbrechen**.
4. Die rote Zeile `Failed to launch 'lidl-com.monsieur-cuisine.Companion://…'`
   (oder nur die Adresse darin) kopieren und in den Dialog einfügen. Keine rote
   Zeile? Im Reiter **Netzwerk** **Protokoll beibehalten** setzen, neu anmelden
   und beim letzten Eintrag von `accounts.lidl.com` den Antwort-Header
   **location** kopieren.
5. Der Code gilt nur einmal und nur wenige Minuten, also gleich einfügen.

### Mit dem Browser-Helfer (läuft von allein durch)
1. Einmalig den **Browser-Helfer** installieren – Anleitung in
   [`../browser-helper/README.md`](../browser-helper/README.md), etwa eine Minute.
2. Die im Dialog angezeigte Home-Assistant-Adresse in den Optionen des Helfers speichern.
3. **Mit dem Browser-Helfer** wählen. Ein Fenster mit der Lidl-Anmeldung öffnet
   sich (blockiert der Browser das Pop-up, den Link im Dialog anklicken). Anmelden.
4. Der Helfer übergibt den Code an Home Assistant, der Dialog **schließt sich von allein**.

Der Helfer darf ausschließlich Weiterleitungen von `accounts.lidl.com` mitlesen
und sonst nichts. Passwort und Captcha bleiben vollständig bei dir und bei Lidl.

### Vorhandenes Konto auf Zypern umstellen

Behalte deinen bestehenden Integrationseintrag und wähle **Neu konfigurieren**, anschließend **Cyprus (English)**. Vergleiche einen bekannten Einkaufslisteneintrag und ein geplantes Rezept mit der Hersteller-App. Der Kalender verwendet die in Home Assistant eingestellte Zeitzone, für Zypern **Asia/Nicosia**. Englische Rezeptimporte kannst du mit **dry_run: true** als Vorschau prüfen.

## 4. Was du bekommst
- **Gerät „Monsieur Cuisine Smart"** mit:
  - **Live-Status beim Kochen** (MC Smart): Kochzustand, Betriebsart,
    Ziel-Temperatur, Stufe, Restzeit, Rezept (Name/Bild/ID) und Schritt-Nummer,
    dazu die Binärsensoren **Vorheizen** und **Waage aktiv**. Während das Gerät aus
    ist, stehen die Live-Sensoren auf „nicht verfügbar".
    *(Ist-Temperatur, Deckel und Fehlercode sind beim MC3.0 **nicht** über die
    Cloud verfügbar – siehe [Funktionsweise](FUNKTIONSWEISE.md).)*
  - Diagnose **Cloud-Verbindung** (verbunden/getrennt).
  - Sensor **Eigene Rezepte** (Anzahl).
- **Einkaufsliste** als To-do-Liste und **Wochenplaner** als Kalender aus deinem
  Konto. Einträge lassen sich abhaken, freie Einträge löschen; im Wochenplaner
  kannst du Rezepte eintragen, verschieben und entfernen.
- **Aktion „Rezept an Monsieur Cuisine senden"** (`monsieur_cuisine_cloud.send_recipe`):
  wandelt eine Rezept-Webseite (schema.org, z. B. Chefkoch/Mealie) in ein Gerät-Rezept
  mit Maschinenschritten um.

## Problemlösung
- **„Anmeldung fehlgeschlagen":** Der `code` gilt nur kurz. Den Dialog abbrechen
  und die Anmeldung neu starten.
- **Dialog bleibt beim Anmelde-Schritt stehen:** Falls du den Browser-Helfer
  gewählt hast, ist er nicht installiert oder nicht aktiv. Installiere ihn oder starte neu und
  wähle **Ohne Erweiterung**.
- **„Verbindung fehlgeschlagen":** Netz/Cloud gerade nicht erreichbar – später erneut.
- **Cloudverbindung zeigt „getrennt“, obwohl aktuelle Kochwerte eintreffen.** Vergleiche den Zeitpunkt der Gerätemeldung mit der letzten Abfrage der Cloud-Geräteliste. Beide Quellen aktualisieren sich unabhängig voneinander.

## Datenschutz
- Es werden **keine Zugangsdaten** gespeichert – nur die Sitzungs-Tokens der Cloud (im HA-Eintrag).
  Jeder Nutzer verwendet sein **eigenes Konto**. Das Captcha wird nie umgangen.

## Rezepte in Home Assistant auswählen

Öffne **Monsieur Cuisine** in der HA-Seitenleiste. Bei mehreren Konten oder Geräten wählst du das gewünschte Ziel. Suche nach einem eigenen Rezept, wähle es anhand von Titel und Bild und tippe auf **Auf dem Smart öffnen**. Bestätige am Gerät mit **Open**. Die Rückmeldung erscheint bei der Rezeptauswahl. Ist dein Telefon gerade verbunden, kannst du die Übernahme der Verbindung durch HA ausdrücklich zulassen.

Für einen neuen Entwurf füge einen Rezeptlink ein und prüfe die Vorschau. **Als Entwurf speichern** speichert die geprüfte Fassung als Entwurf. **Privat speichern** legt sie gleich so ab, dass der Smart sie öffnen kann, mit eigenem Foto oder einem schlichten erzeugten Titelbild.

## Rezept aus dem Teilen-Menü des iPhones prüfen

Erstelle unter iOS 17 oder neuer einen Kurzbefehl für das Teilen von URLs. In einem Wörterbuch erhält `url` die geteilte Adresse und `dry_run` den Wahrheitswert „Wahr“. Wähle in der Companion-Aktion **Aktion ausführen** den HA-Server und `monsieur_cuisine_cloud.send_recipe`. Übergib das Wörterbuch als Aktionsdaten. Bei mehreren Konten gehört die `config_entry_id` des gewünschten Kontos dazu. Mit **Ergebnis anzeigen** liest du Schritte und Warnungen vor dem Speichern. [Kurzbefehle der HA-Companion-App](https://companion.home-assistant.io/docs/integrations/siri-shortcuts/)
