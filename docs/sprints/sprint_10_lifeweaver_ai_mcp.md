# Sprint 10 – Optionale LifeWeaver- und MCP-Vorbereitung

## Ziel

Eine providerneutrale, lokale und ausschließlich synthetische LifeWeaver-
Evaluierung vorbereiten. AI und MCP sind optionale Erweiterungen und keine
Voraussetzung für den LifeLedger-Kern.

## Abhängigkeiten

Sprints 05–08 abgeschlossen; Zweckbestimmung, Bedrohungsmodell, Datenminimierung,
Provider-Vertrag, MCP-Version, Tool-Rechte, Consent, Widerruf und Audit müssen
reviewt und versioniert sein. Externe Datenübertragung bleibt ohne ausdrückliche
Freigabe deaktiviert.

## Sprint Outcome

Ein lokaler Testpfad mit zwei austauschbaren Mock-Providern belegt den
providerneutralen Vertrag und sichere Fehlerbehandlung, ohne reale
Gesundheitsdaten, Geheimnisse oder Netzwerkzugriff. Keine Produktiv-AI und kein
autonomer Agent werden freigegeben.

## Epic 10.1 Sicherheits- und Datenverträge

### Aufgaben

- Prompt-/Kontextminimierung, Speicher- und Löschregeln, Provenienz abgeleiteter
  Daten und Widerruf definieren.
- Vertrauensgrenze für untrusted Dokumentinhalte und Prompt Injection
  spezifizieren.
- MCP-Rollen, erlaubte Tools, Eingabevalidierung, Audit und maximale
  Datenfreigabe festlegen.
- Diagnose, Therapieempfehlung und klinische Entscheidungsunterstützung als
  Nichtziele prüfen; bei unklarer Zweckbestimmung blockieren.

### Abnahme

- Datenzugriff erfolgt ausschließlich über freigegebene VitaFabric-Verträge.
- Widerruf, fehlende Rechte und unbekannte Tools werden fail-closed behandelt.
- Keine Speicherung oder externe Übertragung ohne festgelegte Einwilligung.

## Epic 10.2 Lokaler synthetischer Prototyp

### Aufgaben

- Zwei unabhängige Mock-Provider gegen denselben Vertrag testen.
- Timeout, Providerfehler, lange/feindliche Dokumentinhalte und Tool-Aufruf-
  Ablehnung testen.
- Netzwerkzugriff und stillen Cloud-Fallback technisch verhindern.

### Abnahme

- Providerwechsel verändert keine LifeLedger-Kerndaten oder Datenzugriffsrechte.
- Prompts/Ergebnisse enthalten keine echten Daten; Logs enthalten keine
  vertraulichen Inhalte.
- Quellenbindung und Unsicherheit werden dargestellt, wenn Ergebnisse
  evaluiert werden.

## Risiken und Nichtziele

Lokale Modelle können erhebliche RAM-, CPU-, GPU- und Speicherlast sowie
Antwortlatenz erzeugen. Gerätebudgets und Qualitätsmetriken vor jeder
Produktfunktion messen. Externe Provider, RAG, Embeddings, Health Twin,
autonome Agenten und medizinische Aussagen sind nicht Teil dieses Sprints.

## Sprint-Abnahme

- [ ] Zweckbestimmung und Sicherheitsverträge reviewed
- [ ] Zwei Mock-Provider und Offline-Negativtests bestanden
- [ ] Consent, Widerruf, Tool-Grenzen und Protokollierung geprüft
- [ ] Kein Cloud-Fallback und keine echten Gesundheitsdaten
