# Kurzreport: Lokale Sprachmodelle für den Brauknecht

## Ziel und Testumgebung

Gesucht wurde ein lokal betriebener, deutschsprachiger Brauassistent für
das Projekt Brausteuerung.

Testrechner:
- 16 GB DDR5-RAM
- AMD-Radeon-Grafik; genaues Modell und verfügbarer Grafikspeicher ungeklärt
- Windows und Ollama; GPT-Neo wurde direkt mit Python/Transformers getestet

## Getestete Modelle

### Qwen3 4B

**Beobachtung:** Gab ausführliche englische Gedankengänge aus und
verwechselte Hauptguss und Nachguss unter anderem mit Gärungsphasen.
`--think=false` beseitigte das Problem im Test nicht.

**Bewertung:** Grundlegende fachliche Fehler und unbrauchbare
Antwortdarstellung.

### Qwen2.5 3B

**Beobachtung:** Nach der Empfehlung dieses Modells folgte eine sprachlich
kaum verständliche und fachlich falsche Erklärung zu Hauptguss und
Nachguss. Die tatsächlich verwendete Modellkennung wurde dabei nicht
nochmals bestätigt.

**Bewertung:** Kein Nachweis ausreichender deutscher Sprach- und
Braukompetenz. Die Zuordnung des Ergebnisses zum Modell ist nicht
abschließend gesichert.

### BeerLLM v1 – Basis Qwen3 4B

**Beobachtung:** Nach Konvertierung in GGUF unter Ollama gestartet.
Beschrieb Hauptguss als fertiges Bier und Nachguss als Grundlage für
Bockspezialitäten oder Weißbier.

**Bewertung:** Bereits eine elementare Braufrage wurde vollständig falsch
beantwortet. Ob Modelltraining, Sprache oder Konvertierung die Ursache
waren, blieb ungeklärt.

### GPT-Neo 125M – finetuned-beer-recipes

Modellkennung: `b3ck1/gpt-neo-125M-finetuned-beer-recipes`

**Beobachtung:** Erzeugte ein strukturiertes Rezept mit Vorgabe „Pilsner“,
verwendete jedoch US-05, Cascade und eine eher zu einem amerikanischen
Pale Ale passende Schüttung. Einheiten und konkrete Gärtemperatur fehlten.

**Bewertung:** Rezeptstruktur vorhanden, fachliche Vorgaben wurden nicht
zuverlässig eingehalten. Das Modell ist außerdem ein englischsprachiger
Rezeptgenerator und kein deutschsprachiger Chatassistent.

### Gemma 3 12B

**Beobachtung:** Erfand, Hüll Melon sei ein nach Randy Mosher benannter
IPA-Trend. Zusätzlich wurde der Rechner unakzeptabel langsam.

**Bewertung:** Selbstsicher vorgetragene Falschinformationen und zu hohe
Ressourcenbelastung im praktischen Einsatz.

## Ergebnis

Keines der getesteten Modelle erfüllte in diesen Versuchen die
Anforderungen an den Brauknecht. Besonders problematisch waren plausibel
formulierte Falschaussagen zu grundlegenden Brauthemen.

Die Tests waren Stichproben, kein umfassender Benchmark. Sie rechtfertigen,
die getesteten Konfigurationen vorerst auszuschließen. Sie belegen nicht,
dass lokale Sprachmodelle grundsätzlich ungeeignet sind.

Für den aktuellen Prototyp wird empfohlen, die vorhandene externe
KI-Anbindung weiterzuverwenden und durch geprüfte Wissensquellen sowie
deterministische Brauwerkzeuge abzusichern.