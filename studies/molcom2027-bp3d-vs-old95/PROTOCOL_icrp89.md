> Note (restructuring 18.12.2026): paths in this protocol refer to the layout before the restructuring (`mehlissa2.0/`, `tools/`, `bp3d_import/`). Mapping: `mehlissa2.0/` = `simulator/`, `mehlissa2.0/data/` = `models/old95/`, `bp3d_import/model/` = `models/bp3d/`, `bp3d_import/*.py` = `model-generation/`, `tools/` = `simulator/evaluation/`, `model-generation/hemodynamics/` or `analysis/` of this study.

# MEHLISSA 2.0 mit BP3D-Modell: festes Parameterprotokoll und Dokumentation fürs Paper

Stand 17.12.2026. Branch `claude/project-thread-7dbog2` (Repo RegineWendt/MEHLISSA), alle Pfade relativ zu `mehlissa2.0/`.
Protokoll von Regine am 17.12. um 16:24 angenommen. Die Parameter sind seitdem eingefroren. Commits: Configs/Zeiten 05bdd0e, Auswertung siehe unten.

## 1. Das Protokoll (wie es im Paper stehen kann)

1. **Eingaben nur aus ICRP 89, für beide Modelle gleich.** Referenzmann (ICRP Publication 89, 2002): Blut 5600 g (5283 ml), Herzzeitvolumen 6,5 l/min.
   - Flussanteile je Organ: Tab. 2.40.
   - Blutverteilung: Tab. 2.13.
   - Regionale Blutvolumina: Tab. 2.14.
   - Organmassen für Rumpfanteile: Tab. 2.8.
   - Segmentmassen: Plagenhoef 1983.
2. **Prüfung an unabhängigen Messungen.** Monahan 2024 (Organtransit, CEUS), Skrok 2012 (Lungentransit, MRT) und gemessene Arterienflüsse. Treffer und Abweichungen werden berichtet, es wird nicht nachgedreht.
3. **Sensitivität statt Anpassung.** Folgende Varianten werden zusätzlich gerechnet:
   - das alte Modell mit den veröffentlichten Parametern,
   - eine Monahan-Variante (Organzeiten für Hirn, Darm und Niere aus den Messbereichen),
   - γ = 2,7,
   - α = 2,
   - d² statt d³ innerhalb der Gruppen.
4. **Kernaussagen nach Robustheit geordnet.** Zuerst die Aussagen, die über alle Varianten stabil sind (Abschnitt 5).
5. **Ein sauberer Endlauf.** 10 Seeds × 1800 s mit `--fixSkip 1`. Danach werden keine Parameter mehr geändert.

## 2. Methoden: was im Code steckt

### 2.1 Modelle

- **Altes Modell.** 95 Segmente (`data/95_vasculature.csv`) mit 25 Organsegmenten (Kind 2). Es ist unverändert. Mit `configs/transport_old95.cfg` reproduziert es den veröffentlichten Stand byte-gleich (Regressionstest `tests/regression`, ctest).
- **BP3D-Modell.** `bp3d_import/model/vessels_closed.csv`, Modell-Commit 5ee8230.
  - 5630 Segmente, 4449 Knoten, eine stark zusammenhängende Komponente (seit dem Neubau vom 22.12.2026: 5636 Segmente, 4453 Knoten, siehe CHANGES_rebuild_acoa.md).
  - 116,8 m Länge in der Simulation, einschließlich der Pseudolängen der Kapillarübergänge und des Herzens.
  - 933 Kind-2-Segmente.

### 2.2 Erweiterungen von MEHLISSA (alle opt-in, Default = altes Verhalten)

| Schritt | Commit | Inhalt |
|---|---|---|
| S1 | cb4b164 | Kommazahlen und Validierung beim Einlesen |
| S2/S3 | ab7ac86 | beliebig viele Nachfolger; Übergangsdatei `from_id,to_id,probability` |
| S4 | 56f09e0 | 3D-Bewegung entlang der Segmente |
| S5 | f6bb9c8 | `--config`, `--heartVessels`, `--heartTransitTime`, `--kind2TransitTime` |
| S6 | 25a3057 | `--seed` wirkt jetzt (vorher wurde der RNG überschattet und jeder Lauf war gleich) |
| S7 | 3127e86 | `--flowLog`: Halbkreisläufe, Ersteintritte je Segment |
| Fix | 263982c | `--fixSkip 1`: Überspring-Fehler im Bewegungscode behoben (siehe 2.5) |
| S9 | 03fbacb | `--transitTimeFile`: Transitzeit je Segment aus CSV |

Das Ausgabeformat (`simFile`) ist unverändert.

### 2.3 Flussverteilung (Übergangswahrscheinlichkeiten)

- **BP3D.** Jedes Kapillarübergangssegment bekommt eine ICRP-Gruppe:
  - Hirn, Schilddrüse, Koronar, Nieren, Leber, Milz, Pankreas, Magen/Ösophagus, Dünndarm, Dickdarm, Gonaden/Blase;
  - somatische Gruppen je Körpersegment und Seite.
  - Werkzeuge: `bp3d_import/make_flow_groups.py`, Ziele in `model/flow_icrp89_targets.csv`.
- **Somatischer Rest** (37,6 % des Herzzeitvolumens): wird nach Segmentmassen (Plagenhoef 1983) verteilt. Im Rumpf werden die Organmassen nach ICRP Tab. 2.8 abgezogen. Der Bronchialfluss (2,5 %) geht zur Thoraxwand. Links und rechts sind symmetrisch.
- **Innerhalb einer Gruppe** wird nach Murray d³ verteilt (Sensitivität d²). Hybridregel in `make_transitions.py --groups`. Dateien: `vessels_closed_transitions_icrp89_d3.csv` und `_d2.csv`.
- **Altes Modell, ICRP-Variante.** Die Organanteile werden auf ICRP 89 umgerechnet (`tools/old95_icrp89.py`, Datei `data/95_transitions_icrp89.csv`). Die größten Änderungen gegenüber dem veröffentlichten Stand:
  - Milz 10,5 → 3 %
  - Leber 10,5 → 6,5 %
  - Brust und Rücken 1,8 → 16,1 %
  - Nieren 21 → 19,3 %

### 2.4 Transitzeiten (Zentralvolumenprinzip T = V/Q, `tools/icrp_times.py`)

**Abschnittszeiten aus ICRP 89** (Tab. 2.13; T_gesamt = 5283 ml / 108,3 ml/s = 48,8 s):

| Abschnitt | Anteil am Blutvolumen | Zeit pro Umlauf |
|---|---|---|
| Aorta und große Arterien | 6 % | 2,93 s |
| große Venen | 18 % | 8,78 s |
| Lunge (Gefäße und Kapillaren) | 10,5 % | 5,12 s |
| Herzkammern | 9 % | 4,39 s |
| Organe/Gewebe (Rest) | 56,5 % | T_g je Organ |

**Organzeit:** T_g = Blutvolumenanteil (Tab. 2.14) / Flussanteil (Tab. 2.40) × 48,8 s. Beispiele:

| Organ | T_g |
|---|---|
| Schilddrüse | 1,95 s |
| Hirn | 4,88 s |
| Niere | 5,21 s |
| Koronar | 12,2 s |
| Dünndarm | 18,5 s |
| Leber | 19,1 s |
| Milz | 22,8 s |
| Dickdarm | 26,8 s |
| Pankreas | 29,3 s |
| Thoraxwand | 42,1 s |
| somatisch | 43,2 s |
| Magen/Ösophagus | 48,8 s |

**Umsetzung je Modell.** π ist der stationäre Fluss des Übergangsmodells, gerechnet pro Durchgang durch die linke Pumpe.

- Arterien: eine Geschwindigkeit v_A = Σ π·L / 2,93 s.
- Venen inklusive Pfortader: v_V = Σ π·L / 8,78 s.
- Lungengefäße: v_A bzw. v_V. Die Lungenkapillaren bekommen den Rest der 5,12 s.
- Herz: 4,39 s geteilt durch die Zahl der Herzsegmente pro Umlauf.
- BP3D-Kapillarübergänge: t_v = 0,5 s + k_g · S_v.
  - S_v ist die Laufzeit durch einen symmetrischen Murray-Baum vom Austritts- bis zum Eintrittsdurchmesser (`make_kind2_times.side_time`, Exponenten γ = 3, α = 1, Kapillare 10 µm). Das erfüllt Regines Bedingung, dass die Zeit von Ein- und Austrittsdurchmesser abhängt.
  - k_g ist je Gruppe so gewählt, dass das flussgewichtete Mittel T_g ergibt.
  - Für die Lunge ist der Boden 0,75 s statt 0,5 s (Nunn 1993).

**Ergebnis der Kalibrierung** (`results/s10_icrp_times/report_*.json`):

| | altes Modell | BP3D |
|---|---|---|
| v_A | 18,6 cm/s | 19,3 cm/s |
| v_V | 4,6 cm/s | 5,8 cm/s |
| Herz pro Segment | 2,25 s | 1,10 s |
| Summe pro Umlauf | 43,9 s | 48,7 s |

- Arterien sind in beiden Modellen etwa 3,3–4× schneller als Venen. Damit ist Regines Einwand erfüllt.
- **Warum das alte Modell nur 43,9 s erreicht:** Es hat kein Pfortadersystem. Das Blut aus Darm und Milz passiert die Leber nicht ein zweites Mal, deshalb fehlen etwa 4,8 s Organzeit. Das ist ein Strukturunterschied, kein Kalibrierfehler.
- **Monahan-Variante:** Hirn 8,35 s, Darm 6,75 s, Niere 5,6 s (Mitten der Monahan-Bereiche) statt der ICRP-Werte. Summe BP3D 47,2 s, alt 42,5 s.

### 2.5 Überspring-Fehler (wichtig für die Methodik)

- **Fehler:** In `BloodVessel::TranslatePosition` wurde nach jedem Gefäßwechsel eines Partikels das nächste Partikel im selben Strom in diesem Zeitschritt nicht bewegt.
- **Folge:** Die Geschwindigkeit hing von der Partikeldichte ab. Beispiel altes Modell, 1000 Partikel: der Körperhalbkreislauf dauerte 27 s statt 22 s.
- **Behebung:** opt-in über `--fixSkip 1`, alle Läufe des Protokolls nutzen ihn. Ohne die Option bleibt das Verhalten byte-gleich zum veröffentlichten Stand.

## 3. Endlauf

- Skript: `tools/run_comparison.sh` mit `EXTRA="--fixSkip 1"`, Seeds 1–10, 1800 s Simulationszeit.
- Teilchenzahl:
  - 1000 Partikel in allen Varianten (gleiche Dosis);
  - für den BP3D-Hauptlauf zusätzlich 8200 Partikel (gleiche Dichte, Länge × 8,2).
- Ergebnisse im Repo:
  - `results/s11_protocol/p1000/` und `p8200/`, jeweils mit `per_run.csv`, `coverage_curves.csv`, `summary.json`, `compare.txt`, `manifest.txt` und Laufzeiten;
  - Organprüfung: `results/s11_protocol/organ_check_*.json`.
- Rohdaten (Flow-Logs, 418 MB):
  - lokal `bp3d_test/claude_runs/mehlissa_runs/s11/`;
  - Archiv in `/mnt/project-files/mehlissa-integration/rohdaten/s11_rohdaten.tgz.part_*` (md5 9746b6ff…).
- Abbildungen: `tools/fig_protocol.py`, Bilder 44 und 45.

| Variante (Config `transport_*.cfg`) | Umlauf Mittel [s] | Umlauf Median [s] | Lunge Pumpe→Pumpe Median [s] | über Pfortader [%] | Abdeckung Länge 1800 s [%] |
|---|---|---|---|---|---|
| old95 (veröffentlicht) | 35,9 | 34,0 | 10,9 | 0 | 97,7 |
| old95_icrpT | 49,8 | 46,1 | 8,0 | 0 | 97,7 |
| old95_monahanT | 48,1 | 40,7 | 8,0 | 0 | 97,7 |
| **bp3d_icrpT_d3 (Haupt)** | **52,7** | **52,5** | **8,0** | **18,5** | **87,3** (8200 P.: 94,4) |
| bp3d_icrpT_d2 | 52,7 | 51,0 | 8,0 | 18,3 | 90,6 |
| bp3d_icrpT_g27 | 52,6 | 53,8 | 8,0 | 18,5 | 87,5 |
| bp3d_icrpT_a2 | 52,5 | 43,5 | 8,0 | 18,6 | 86,9 |
| bp3d_monahanT_d3 | 51,1 | 45,5 | 8,0 | 18,5 | 87,5 |

- Standardabweichungen über die Seeds: Mittelwerte ≤ 0,2 s, Abdeckung ≤ 0,7 Prozentpunkte (Details in `compare.txt`).
- Der Median des Umlaufs ist bei mehrgipfligen Verteilungen instabil (Pfortader-Doppelbett). Für das Paper deshalb den Mittelwert verwenden.

**Regionsanteile** (systemische Halbkreisläufe nach erstem Kapillarbett, Mittel aus 10 Seeds):

| | Kopf/Hals | Nieren | Bauchorgane | Arme | Becken/Beine | Rumpfwand/Herz |
|---|---|---|---|---|---|---|
| alt veröffentlicht | 15,8 | 21,1 | 37,0 | 10,5 | 13,9 | 1,7 |
| alt ICRP | 16,1 | 19,7 | 25,5 | 4,6 | 18,2 | 15,9 |
| BP3D ICRP d³ | 16,1 | 19,7 | 25,0 | 4,5 | 18,6 | 16,1 |

Alle BP3D-Varianten liegen innerhalb von ±0,3 Prozentpunkten der ICRP-Werte.

## 4. Unabhängige Prüfung (nicht zur Kalibrierung benutzt)

**Organtransit**, virtueller Indikator mit `tools/virtual_transit.py --times`. Messgrößen werden nicht gleichgesetzt: Monahan wird mit dem Mittelwert verglichen, Skrok mit dem Gipfel.

| Messung | Messbereich | BP3D Haupt | Spanne der Sensitivitätsvarianten | Urteil |
|---|---|---|---|---|
| Niere re/li (Monahan, A. renalis → V. renalis) | 2,2–9,0 s | 6,4 / 5,7 s | 5,4–6,9 s | im Bereich |
| Lunge CEUS (Monahan, RV → LV) | 2,6–9,5 s | 8,0 s | 8,0 s | im Bereich |
| Lunge MRT (Skrok 2012, Gipfel RV–LV, Median 6,4, IQR 5,7–7,1) | 5,7–7,1 s | 7,9 s | 7,6–8,1 s | ~0,8 s zu lang |
| Hirn (Monahan, ICA → V. jugularis interna) | 4,2–12,5 s | Mittel 24,3 s, Median 13,1 s | 24–27 s | zu lang |
| Darm (Monahan, A. mesenterica sup. → Pfortader) | 2,6–10,9 s | 27,1 s | 13,2 s (Monahan-Variante) bis 27,9 s | zu lang |

**Mögliche Gründe für die Abweichungen** (Annahmen, nicht abschließend geprüft):

- **Definitionen unterscheiden sich.** ICRP T = V/Q ist die mittlere Verweilzeit im gesamten Organblutvolumen. CEUS misst einen Bolus zwischen zwei Messstellen mit einem Wendepunkt-Algorithmus. Der Unterschied ist beim Darm am größten (ICRP 18,5–26,8 s gegen gemessen ≤ 10,9 s).
- **Hirn.** Der Weg führt über etwa 31 cm Sinus mit der einheitlichen Venengeschwindigkeit von 5,8 cm/s. Außerdem fließt ein Teil des ICA-Stroms in somatische Kopfgruppen mit T = 43 s ab.
- **Darm.** Selbst mit Monahan-Organzeiten bleiben 13 s, weil die Pfortaderwege mit v_V langsam sind.

**Flüsse** (BP3D, ICRP d³, Fluss = π · Herzzeitvolumen):

| Gefäß | Modell | Messung | Urteil |
|---|---|---|---|
| Nierenarterien | 554 / 600 ml/min | 413 ± 122 ml/min (Keegan 2015) | eher hoch; der ICRP-Nierenanteil von 19 % liegt über MRT-Einzelmessungen |
| Leber gesamt | 25,2 % des HZV | 25,5 % (ICRP) | passt |
| A. carotis interna | 396 / 463 ml/min | ~216 ml/min (Oktar 2006) | zu hoch |
| A. mesenterica sup. | 266 ml/min | — | zu niedrig: nur 3 Dünndarmübergänge im Modell |

**Laufzeit** bei 1000 Partikeln und 1800 s: alt 0,7 s, BP3D 9–10 s (4 parallel).

## 5. Kernaussagen nach Robustheit

1. **Sehr robust.** Nur das anatomische Modell bildet das Pfortader-Doppelbett ab.
   - 18,3–18,6 % der systemischen Kreisläufe passieren zwei Kapillarbetten, in allen BP3D-Varianten.
   - Das entspricht dem ICRP-Pfortaderanteil (Magen, Darm, Milz, Pankreas ≈ 19 % des HZV).
   - Im alten Modell sind es 0 %.
2. **Robust.** Bei gleicher Dosis erreichen Partikel im anatomischen Modell nach 30 min einen deutlich kleineren Teil des Gefäßbaums.
   - BP3D 87–91 % der Länge gegen 97,7 % im alten Modell.
   - Bei gleicher Dichte (8200 Partikel) 94 %.
   - Die Abdeckung hängt also von der Gefäßzahl und von der Partikelzahl ab. Die Ungleichverteilung entsteht durch viele kleine, schwach durchflossene Äste.
3. **Robust, folgt aber aus den Eingaben.** Mit identischen ICRP-Eingaben verteilen beide Modelle gleich auf die Regionen (±0,5 Prozentpunkte). Die Regionsunterschiede zum veröffentlichten Stand stammen aus den Parametern, nicht aus der Anatomie. Das sollte im Paper klar getrennt werden.
4. **Mittel robust.** Mittlere Umlaufzeit:
   - BP3D 51–53 s, alt mit ICRP 48–50 s; ICRP-Sollwert 48,8 s.
   - Der Unterschied BP3D gegen alt (etwa 3 s) ist strukturell: Pfortader.
   - Der Medianwert schwankt je nach Variante zwischen 43 und 54 s.
5. **Nicht robust, nur als Prüfung berichten.** Organtransitzeiten für Hirn und Darm (Abschnitt 4).

## 6. Limitationen (fürs Paper)

- **Systematischer Versatz von etwa 8 % in der Umlaufzeit (52,7 statt 48,7 s, beim alten Modell 49,8 statt 43,9 s).**
  - Ursache 1: Die Kalibrierung rechnet mit der Basisgeschwindigkeit. MEHLISSA bewegt Partikel aber in 21 Strömen mit den Faktoren 1,00/0,99/0,86 (Mittel 0,92, übernommen aus BVS).
  - Ursache 2: die 1-s-Zeitauflösung.
  - Beide Modelle sind gleich betroffen. Laut Protokoll wird nicht nachkalibriert. Eine Korrektur wäre die Division durch den mittleren Stromfaktor; das ist eine methodische Entscheidung für Regine.
- **Zeitauflösung 1 s.** Der Lungen-Pumpe-Pumpe-Wert ist in allen ICRP-Varianten auf 8,0 s quantisiert.
- **Altes Modell:**
  - kein Pfortadersystem;
  - Gefäß 9 hat keine Übergänge, deshalb wird Vene 83 nie besucht (unverändert gelassen).
- **BP3D-Modell:**
  - Meshes sind dünner als in der Literatur (siehe Paper-Abschnitt II);
  - Kapillarübergänge sind geometrisch, keine echten Kapillarbetten;
  - linke Hirnvenen gespiegelt;
  - fehlende Gefäße (A. profunda femoris, A. pudenda interna, tiefe Hirnvenen).
- **Flüsse innerhalb der Regionen** folgen nur d³/d². ICA ist zu hoch und SMA zu niedrig; Links/Rechts-Unterschiede kommen aus der Mesh-Geometrie.
- **Organtransit Hirn und Darm** liegt außerhalb der CEUS-Messbereiche, vermutlich wegen unterschiedlicher Definitionen und der einheitlichen Venengeschwindigkeit.
- **Eine Geschwindigkeit je Gefäßtyp.** Es gibt keine Abhängigkeit vom Durchmesser in den explizit modellierten Gefäßen.
- **Modellperson.** ICRP-Referenzmann (176 cm, 73 kg) gegen BP3D-Freiwilligen (TARO, 173 cm, 65 kg); die Geometrie wird nicht skaliert.

## 7. Abbildungen

**Bild 44: `44_s11_protokoll_ergebnisse.{png,pdf,svg}`**

> **Caption:** Transport scenario under the fixed parameter protocol (10 seeds × 1800 s, 1000 particles; dashed: 8200 particles). Grey: 95-vessel model with its published parameters; blue: 95-vessel model with ICRP 89 inputs; red: BP3D model with ICRP 89 inputs. (a) Circulation time left heart → left heart; dashed vertical line: ICRP 89 blood volume / cardiac output (48.8 s). (b) Share of vessel length entered at least once. (c) Systemic half circuits by first capillary bed (error bars: SD over seeds).

**Bild 45: `45_s11_pruefung_sensitivitaet.{png,pdf,svg}`**

> **Caption:** (a) Virtual indicator transit times of the BP3D variants compared with independent measurement ranges (grey; Monahan et al. 2024 CEUS, compared via the mean; Skrok et al. 2012 MRI, compared via the peak). (b–d) Sensitivity of mean circulation time, coverage after 1800 s and share of systemic circuits passing the portal system. Grey/blue: 95-vessel model, red: BP3D; open circle: primary BP3D variant with 8200 particles. Error bars: SD over 10 seeds.

**Frühere, für die Methodik relevante Bilder:**

- 42: Effekt des Skip-Fixes.
- 43: frühere λ-Kalibrierung, überholt; nur als Entwicklungsweg dokumentiert.

## 8. Literatur (geprüft)

- ICRP Publication 89 (2002), Basic anatomical and physiological data for use in radiological protection. Tabellen 2.8, 2.13, 2.14, 2.39, 2.40.
- Monahan et al., Ultrasound Q 40:e00687 (2024), PMC11410340.
- Skrok et al., Radiology 263:678 (2012), PMC3359516.
- Plagenhoef et al., Res Q Exerc Sport 54:169 (1983).
- Nunn, Applied Respiratory Physiology (1993); 0,75 s Lungenkapillare, zitiert über BioNumbers 101731.
- Murray, PNAS 12:207 (1926), Verzweigungsgesetz.
- Keegan et al., JCMR 17:58 (2015), Nierenarterie.
- Oktar et al., AJNR 27:363 (2006), ICA.
- Geyer et al., NANOCOM 2018 (BloodVoyagerS).
- Wendt & Fischer 2020 (MEHLISSA).

Bibliografische Details von Murray, Keegan und Oktar vor dem Einreichen noch gegen die Originale prüfen.
