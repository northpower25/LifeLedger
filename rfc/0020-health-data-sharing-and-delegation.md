# RFC 0020: Health Data Sharing & Delegation

- Status: Draft / Reserved
- Type: Security and Product RFC
- Owner: Identity & Consent Domain
- Depends On: RFC-0003 Identity & Consent Framework
- Depends On: RFC-0004 Capability & Permission Model
- Depends On: RFC-0008 Family & Delegation Model
- Depends On: RFC-0010 / RFC-0010A stable Own-Device Trust and Sync

---

## 1. Zweck

Dieses RFC reserviert und begrenzt den späteren Bereich `Sharing`. Es umfasst
zugriffsspezifische Freigaben an andere Personen, insbesondere Familie,
Guardians, Proxy, Pflegekräfte, Betreuer, Ärzte und Notfallkontakte.

Die vollständige Sharing-Architektur ist ausdrücklich noch nicht festgelegt.
Dieses RFC verhindert jedoch, dass personenbezogene Freigaben in
Device Pairing, Device Recovery oder den Phase-1-Multi-Device-Sync aufgenommen
werden.

---

## 2. Geltungsbereich

```text
Owner -> Consent -> Dritte
```

Mögliche spätere Themen:

- Zweck-, Zeit- und Personenbindung
- ressourcenspezifische oder feldspezifische Freigaben
- Delegation und Vertretung
- Widerruf und Ablauf
- externe Dokumentfreigaben
- Audit und Nachvollziehbarkeit
- Fach-, Pflege- und Notfallkontexte
- Recovery eines freigegebenen Zugriffs

Dieses RFC beschreibt keine der Varianten als bereits freigegeben oder
implementiert.

---

## 3. Nichtziele

```text
Device Pairing
Device Revocation
Owner-Multi-Device-Sync
automatische Dokumentfreigabe zwischen eigenen Geräten
```

Geräte desselben Besitzers werden über `Device Trust` gemäß RFC-0010 und
RFC-0010A gekoppelt. Sie erhalten im Phase-1-Modell keine granulare
Personenfreigabe und keinen Ressourcen-Consent. Das Pairing erzeugt keinen
Consent-Eintrag.

---

## 4. Begriffliche Trennung

```text
Device Trust
= eigenes, verifiziertes Gerät desselben Besitzers

Sharing
= Datenfreigabe an eine andere Person oder Organisation
```

Device Trust darf niemals als Sharing-Wirksamkeit oder Delegation wiederverwendet
werden. Sharing darf kein normal vertrauenswürdiges Owner-Gerät stillschweigend
in eine externe Rolle umwandeln.

---

## 5. Voraussetzung

Vor einer detaillierten Ausarbeitung oder Implementierung dieses RFC muss der
stabile Multi-Device-Nachweis aus RFC-0010/RFC-0010A abgeschlossen sein:

- gerätespezifische Schlüssel
- widerrufbare Geräte-Epochen
- vollständiger oder neuer Initialsync
- Recovery und Wiederanlauf
- Dokumenttransport
- Konflikt- und Kausalitätsnachweis
- getesteter Gerätewiderruf
- Security Review der implementierten Pfade

Erst danach dürfen externe Rollen, Delegationen und Consent-Modelle dieses
Gerätesystem als technische Basis verwenden.

---

## 6. Offene Arbeit

- Bedrohungsmodell für Drittzugriffe
- normative Consent- und Delegationszustände
- Granularität und Zweckbindung
- Identitätsnachweis Dritter
- Ablauf, Widerruf und Quorum
- Notfall- und Break-Glass-Regeln
- Datenschutz-, Rechts- und Interoperabilitätsprüfung
- UX für Freigabe, Einsicht und Widerruf

Diese Punkte sind nicht durch Device Trust beantwortet.
