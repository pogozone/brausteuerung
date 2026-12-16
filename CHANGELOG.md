# Änderungen

## 16. Dezember 2026 · Codequalität

- Hardwareprüfung, Medienverarbeitung und Speicherung aus den HTTP-Routen herausgelöst.
- Bei gesperrten alten Bildern bleibt die neue Datei nach erfolgreichem Speichern verfügbar.
- Suchtexte und Vektorzugriff getrennt, Grenzwerte im Monitoring zusammengeführt.
- Regressionstests und statische Prüfung mit Ruff ergänzt.

## 16. Dezember 2026 · Archivierung und Tests

- Rezeptarchivierung mit Bestätigung und Aktualisierung des Suchindex ergänzt.
- Bei Backendfehlern bleiben die Navigation und eine Fehlermeldung sichtbar.
- Der Verbrauchsbericht zeigt kleine Beträge mit sechs Nachkommastellen.
- Testdatenbank, simulierte Provider und Regressionstests aktualisiert. GitHub Actions führt pytest mit der bisherigen Abdeckungsgrenze aus.

## 16. Dezember 2026 · Installation

- Paketdefinitionen im Projektstamm gebündelt, Python ab 3.12 vorgesehen und geprüfte Paketversionen für pip und uv festgeschrieben.
- Beispielkonfiguration, optionalen MySQL-Treiber und lokalen Start mit `python start_app.py --local` ergänzt.

## 16. Dezember 2026 · Dokumentation des Prototyps

- Projektübersicht und lokale Einrichtung für Windows und Linux aktualisiert.
- Einzelstart der Webanwendungen und Gesamtstart mit Qdrant beschrieben.
- Architektur, Rezeptdaten, Providerkonfiguration und Anlagenanpassung dokumentiert.
- API-Beispiele, Demodurchlauf, Testbefehle und bekannte Einschränkungen ergänzt.

Der Eintrag erfasst die Dokumentationsänderungen. Frühere Funktionsstände sind hier nicht rückwirkend datiert.
