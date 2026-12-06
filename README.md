# Semaforizare Piața Romană

Cât timp ar câștiga participanții la trafic din Piața Romană, în București, dacă s-ar schimba **doar programul
semafoarelor existente**, fără nicio lucrare pe stradă? Proiectul caută răspunsul în simulare.
**Răspunsul:** niciun câștig dovedit (mai jos, „Starea proiectului”).

Camera publică din Piața Romană, al cărei flux este difuzat de Webcam România, a ținut loc de senzor. Modulul de viziune
detectează și numără automat vehiculele, bicicliștii și pietonii, cu modelul YOLO11 și cu algoritmul ByteTrack.
Numărătorile calibrează cererea de trafic, adică numărul de participanți care intră în piață și direcțiile în care merg.
Cererea alimentează un geamăn digital al pieței: o simulare în SUMO, replică fidelă după OpenStreetMap, în care
geometria, benzile, sensurile, trecerile și semafoarele rămân cele reale. Pe geamăn s-au comparat planurile clasice de
semaforizare cu agenți de învățare prin întărire (PPO), programe care învață singure, prin încercări în simulare, cum să
comande semaforul. Răspunsul căutat nu este un singur agent AI, ci **cea mai bună combinație implementabilă pe cazuri
reale de trafic**: fiecare caz ar primi strategia care câștigă pe el, aleasă și verificată după reguli fixate dinainte;
nicio strategie nouă n-a trecut de ele (rândul TU-25 al tabelului unic, mai jos).

Un dispecerat web îi permite unui om să urmărească simularea și să preia controlul. Ecranul lui, simplificat la borna
M4, spune ce face semaforul acum, ce verde urmează, peste câte secunde vine și cine conduce (§ 8). Simularea din
spatele ecranului primește cererea estimată din numărătorile camerei pentru 8.11.2026, sfert cu sfert, iar „Detalii”
arată cererea folosită (§ 5.5, § 8). Pentru Internetul lucrurilor, § 4.6 arată cum a lucrat senzorul: colectarea a
mers pe laptop din 1.11, 09:04, până pe 15.11.2026, la 09:08, zi și noapte; dacă fluxul cădea, modulul de viziune se
reconecta singur, un paznic pornea colectarea la loc dacă procesul se oprea sau se bloca, iar o veghe dădea alarma
dacă scădeau cadrele sau dacă imaginea părea înghețată.

> Totul se petrece în simulare: proiectul nu comandă niciun semafor real. Proiectul nu este afiliat cu Webcam România
> sau cu operatorul camerei. Din imaginile camerei, depozitul conține un singur cadru estompat, publicat cu acordul scris
> al Webcam România. Din el sunt făcute cele două imagini din `docs/imagini/`, iar dispeceratul o arată pe prima dintr-o
> copie identică. Același cadru apare și în prezentările bornelor M1, M4 și M5, din `docs/prezentari/`.

Proiect pentru disciplinele *Interfețe om-calculator* și *Internet of Things* · Universitatea Transilvania din Brașov,
Facultatea de Matematică și Informatică, Informatică ID, anul III, grupa 10LD541 · 2026–2027 ·
Autor: **Niunin Matei-Gabriel**.

![Zonele de numărare peste un cadru estompat al camerei din Piața Romană](docs/imagini/camera_zone.jpg)

*Zonele de numărare desenate peste un cadru al camerei din 28.10.2026 (§ 4.3). În aceste zone, programul înregistrează
intrările, ieșirile și traversările. Sursa: Webcam România – https://webcamromania.ro. Persoanele, plăcuțele de
înmatriculare și textul publicitar al camerei sunt estompate. Imaginea nu este licențiată de proiect; este publicată cu
acordul scris al Webcam România (§ 14.1).*

## Starea proiectului

- Colectarea s-a încheiat pe 15.11.2026, la 09:08, și nu se repornește; setul de numărători publicat se încheie cu 14.11.
- Programul real al semaforului e măsurat din cameră (TU-01, TU-02); planul de referință, presupus la începutul
  proiectului, e infirmat (TU-04).
- Geamănul corectat nu e validat față de cameră (TU-17, TU-18): niciun plan nou nu e dovedit mai bun.
- În geamăn rămâne planul observat, dedus din cameră; că el aproximează semaforul real e o ipoteză (TU-05), iar faptul
  că rămâne nu-l face cel mai bun (TU-25).
- Rezultatul arătat la borna M1 e retras (TU-30); dispeceratul are un ecran simplu (§ 8).
- Bornele M1–M5 s-au ținut; ultima, M5, prezentarea cap-coadă, pe 6.12.2026.
- Noutatea bornei M5: geamănul din spatele dispeceratului primește cererea estimată din numărătorile publicate ale
  camerei pentru 8.11.2026, sfert cu sfert, pe fereastra 07:00–09:30, reluată de la capăt, iar „Detalii” arată cererea
  folosită în simulare, cu o bandă a sferturilor (TU-100, § 5.5, § 8). Un clic pe bara unui sfert îi aplică simulării
  cererea acelui sfert, fără să atingă semaforul: intervențiile se pot încerca astfel pe cererea sfertului ales.
  Cozile nu se schimbă pe loc, iar niciun efect al saltului asupra lor nu e măsurat. E o estimare, nu traficul
  pieței, iar simularea nu e validată față de cameră (TU-17).
- Demonstrația merge fără cameră, pe cererea zilei de mai sus. Profilul de referință, un trafic presupus, deci o
  ipoteză, rămâne ieșirea de urgență (TU-23, § 11.5); la o probă pe geamănul corectat, simularea pe profil a avut
  prea multe teleportări (§ 5.5).

## Rezultatele: tabelul unic

Rezultatele și cifrele proiectului nu se repetă aici. Ele stau într-un singur loc, în tabelul
[„Ce e dovedit, ce e retras, ce e ipoteză”](docs/DOCUMENTATIE.md#ce-e-dovedit-ce-e-retras-ce-e-ipoteză), de la
începutul [capitolului 9](docs/DOCUMENTATIE.md#9-rezultate). Fiecare rând are un număr TU, ca cele de mai sus, care
rămâne același și când textul se mută. Rândul spune ce s-a aflat, cifra, pe ce stă (camera, un geamăn, testele ori
altceva), unde e povestit pe larg și fișierul din care se reface, când există unul public (Anexa A). Starea lui e
una dintre acestea: **dovedit** (se reface din fișierele ori din testele publicate și ține), **retras** (a fost arătat
cândva, dar nu mai e valabil), **ipoteză** (o presupunere a modelului ori o concluzie pe care datele nu o pot încă
susține) ori **măsurat, fără comparație** (descrie ceva, dar nu arată că o variantă e mai bună decât alta).

## Documentația

Totul este într-un singur document: **[docs/DOCUMENTATIE.md](docs/DOCUMENTATIE.md)**, disponibil și ca
[PDF](docs/DOCUMENTATIE.pdf), cu pagini numerotate. La începutul lui, o legendă explică notațiile, termenii și
abrevierile. Ce merită citit, după interes:

- pe scurt: tabelul unic, § 6.5, § 9.2 și § 10;
- inginer de trafic: § 5, § 6, § 7.4, § 9, § 10, apoi Anexa B, cu istoricul evaluărilor;
- profesor sau student: § 1–2; pentru Internetul lucrurilor, § 3 și § 4.6, adică arhitectura, camera folosită
  ca senzor, paznicul și veghea; pentru interacțiunea om-calculator, § 8, cu dispeceratul și euristicile lui Nielsen;
  apoi § 12, jurnalul lucrului, și § 13;
- programator: § 4, § 7, § 11, Anexa A;
- drepturi și date personale: § 4.5, § 12.5, § 14.1.

Prezentările bornelor proiectului, comune celor două discipline, *Interfețe om-calculator* și *Internet of Things*:
[M1, 1.11.2026](docs/prezentari/Prezentare_M1.pdf), cu un rezultat retras mai târziu (TU-30);
[M2, 8.11.2026](docs/prezentari/Prezentare_M2.pdf), cu camera publică, ca senzor IoT, și omul care supraveghează prin
dispecerat; [M3, 15.11.2026](docs/prezentari/Prezentare_M3.pdf), cu ecranul care spune ce face comanda și ce face
senzorul; [M4, 22.11.2026](docs/prezentari/Prezentare_M4.pdf), cu ecranul simplu al dispeceratului, anunțul „Ce
urmează” și o pagină „Drumul de până acum”;
[M5, 6.12.2026](docs/prezentari/Prezentare_M5.pdf), prezentarea cap-coadă, cu cererea estimată
din numărătorile camerei, în geamăn.

## Cum se rulează (Windows)

Proiectul cere Windows 10/11, Git și Python 3.11–3.13, cu lansatorul `py`, pe care îl aduce instalatorul de pe
https://www.python.org; a fost testat doar pe Windows 11, cu Python 3.12. SUMO 1.28 se instalează prin
pip, ca pachetul `eclipse-sumo`; dacă `SUMO_HOME` indică o instalare de altă versiune, goliți variabila în fereastra
din care porniți scripturile: `set SUMO_HOME=` în cmd, `Remove-Item Env:SUMO_HOME` în PowerShell. Placa grafică nu
este necesară; cerințele întregi sunt în [§ 11.1](docs/DOCUMENTATIE.md#111-cerințe).

Pentru o copie fără istoric se poate folosi `git clone --depth 1`; pe o asemenea copie, codurile de commit citate în
documentație nu se pot verifica (§ 11.1).

```bat
git clone https://github.com/NiuninMatei/Semaforizare_Piata_Romana.git
cd Semaforizare_Piata_Romana
scripts\0_instalare.bat
```

Scriptul creează mediul virtual `.venv` și instalează în el dependențele. Python-ul îl alege prin lansatorul `py`: întâi
3.12, versiunea testată, apoi 3.13, apoi 3.11. Fără lansator ori fără niciuna dintre aceste versiuni, se oprește cu un
mesaj care trimite la https://www.python.org/downloads/. La o eroare a lui `venv` ori a lui `pip`, se oprește cu
mesajul „Instalarea NU s-a terminat: vedeti mesajele de mai sus.”; „Instalare terminata.” apare doar când toți pașii au
mers. Pentru o instalare făcută mai demult, pașii de aducere la zi sunt în
[§ 11.2](docs/DOCUMENTATIE.md#112-instalare-o-singură-dată).

Drumul cel mai scurt, după instalare:

| Ce doriți să faceți | Comanda |
|---|---|
| Testele automate, la fel în cmd și în PowerShell. Unele au nevoie de Chrome, de Node.js sau de SUMO, iar cele ale buclei geamănului, și de rutele lui candidate, pe care geamănul le scrie la prima pornire ([§ 11.7](docs/DOCUMENTATIE.md#117-probleme-frecvente)); fără ele, sunt sărite ([§ 11.3](docs/DOCUMENTATIE.md#113-verificarea-rapidă-fără-cameră-10-minute)) | `scripts\teste.bat` |
| O comparație în geamăn, pe vârful din 26.10: planul de referință, planul observat și Presiune maximă, 15 simulări. Agentul IA, retras (TU-35), intră doar cu `--cu-agent`, ca istoric. Comparația arată cum se compară strategiile, nu care e mai bună; fișierele de lucru ajung în `outputs\demo`, nu printre rezultatele publicate ([§ 11.3](docs/DOCUMENTATIE.md#113-verificarea-rapidă-fără-cameră-10-minute)) | `scripts\9_demo_comparatie.bat` |
| Demonstrația bornelor M4 și M5, fără cameră: dispeceratul și geamănul, pe cererea estimată din numărătorile camerei pentru 8.11.2026, o ipoteză (TU-100). Cere Windows Terminal, comanda `curl` și Chrome, în care deschide prezentarea M5 ori, dacă ea lipsește, prezentarea M4. La pornire șterge intervenția și saltul la un sfert rămase de la o probă; cu `proba`, nu deschide Chrome ([§ 11.5](docs/DOCUMENTATIE.md#115-demonstrația-în-timp-real-20-de-minute)) | `scripts\M4_demonstratie.bat` |

Restul, de la rularea completă, pas cu pas, la reproducerea rezultatelor și la verificarea cifrelor din text, e în
[§ 11](docs/DOCUMENTATIE.md#11-ghid-de-utilizare), iar harta depozitului, în
[§ 11.6](docs/DOCUMENTATIE.md#116-unde-se-găsesc-lucrurile). Scripturile colectării de la cameră, încheiată
pe 15.11.2026, ale antrenării agenților IA și ale sondării poartă în antet marca „ISTORIC” și nu se pornesc pe o copie
a depozitului (§ 11.4).

## Licențe și drepturi

| Partea | Căile | Licența |
|---|---|---|
| Codul și modelele. Licența AGPL este obligatorie pentru modulul de viziune, care folosește Ultralytics YOLO11, și a fost aleasă pentru tot codul; modelele au aceeași licență, din alegerea autorului | `src/` (fără fotografia de arhivă a camerei, `src/romana/dashboard/static/imagini/camera_arhiva.jpg`), `scripts/`, `tests/`, `config/`, `models/`, `requirements.txt` și pagina sondării, `docs/sondare/` și `docs/.nojekyll`, fără fonturile `.woff2`, pusă în `docs/` doar ca s-o servească GitHub Pages; harta completă, fișier cu fișier, este în `REUSE.toml` | [GNU AGPL v3 sau ulterioară](LICENSE) |
| Extrasul OSM, rețeaua, cererea și scenariile | `data/osm/`, `sumo/` | [ODbL 1.0](LICENSES/ODbL-1.0.txt), © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) |
| Numărătorile și traiectoriile | `data/counts/`, `data/counts_cor/`, `data/trajectories/`, `docs/rezultate/referinta/clip*/traiectorii/` | ODbL 1.0, © 2026 Niunin Matei-Gabriel, în măsura în care există drepturi |
| Documentația, rezultatele și acest README | `docs/`, fără traiectoriile de mai sus, fără pagina sondării, `docs/sondare/`, și fără imaginile camerei, `docs/imagini/camera_*.jpg` și reproducerile lor din PDF-uri; `README.md`, `NOTICE`, `.claude/CLAUDE.md` | [CC BY 4.0](LICENSES/CC-BY-4.0.txt); rezultatele și modelele conțin informații din OpenStreetMap, © OpenStreetMap contributors, ODbL 1.0 |
| Ciorna inițială | `legacy/google_ai_draft/` | codul și arhiva `ai_semafor_romana.zip`: GNU AGPL v3 sau ulterioară; fișierele `osm*`: ODbL 1.0, © OpenStreetMap contributors; `build.bat`, `run.bat` și `output.add.xml`, generate de osmWebWizard: [CC0 1.0](LICENSES/CC0-1.0.txt); `README.md`: CC BY 4.0 |
| Fonturile Barlow și Barlow Semi Condensed, incluse ca dispeceratul și pagina sondării să nu ceară fonturi din afară | `src/romana/dashboard/static/fonturi/*.woff2`, `docs/sondare/fonturi/*.woff2` | [SIL OFL 1.1](LICENSES/OFL-1.1.txt), © 2017 The Barlow Project Authors |
| Bibliotecile folosite și Python, care nu sunt incluse în depozit (`NOTICE`, § 14.2) | – | Eclipse SUMO: EPL-2.0 OR GPL-2.0-or-later; Ultralytics: AGPL-3.0, iar `ultralytics-platform`, cerut de Ultralytics: AGPL-3.0-only; Stable-Baselines3, Gymnasium, pyproj: MIT; PyTorch: BSD-3-Clause, cu componente Apache-2.0, BSD-2-Clause, BSL-1.0 și MIT; NumPy, pandas, SciPy, Flask, Python-Markdown, psutil: BSD-3-Clause; Matplotlib: Matplotlib License, de tip PSF; OpenCV, OpenVINO: Apache-2.0; FFmpeg, prin OpenCV: LGPL-2.1-or-later; Paho MQTT: EPL-2.0 OR EDL-1.0; Python: PSF-2.0 |

Harta completă a licențelor, fișier cu fișier, inclusiv pentru `.gitignore`, `.gitattributes` și `.vscode/`, se află în
`NOTICE` și `REUSE.toml`; motivarea, în [§ 14.1](docs/DOCUMENTATIE.md#141-licențele-proiectului-și-drepturile-de-autor). Licențele
proiectului nu acoperă citatele din surse terțe, subseturile de fonturi Microsoft încorporate în PDF-urile din `docs/` și
mărcile comerciale menționate. Acestea rămân ale titularilor lor.

**Imaginile camerei** nu sunt licențiate de proiect. Drepturile asupra lor aparțin operatorului camerei, care nu este
identificat public; Webcam România declară că nu deține drepturi asupra fluxurilor. Capturile publicate anterior au fost
eliminate din tot istoricul pe 26.10.2026, iar commit-urile au primit coduri noi
(`docs/corespondenta_commituri.txt`); pe 14.11.2026, istoricul public a fost rescris a doua oară, iar de la al 17-lea
commit încolo codurile s-au schimbat încă o dată
([§ 12.5](docs/DOCUMENTATIE.md#125-curățarea-istoricului-2610-și-14112026), § 12.3). Pe 27.10.2026,
Webcam România și-a dat acordul scris pentru analiza automată a fluxului în scop academic și necomercial, cu sursa
indicată („Webcam România – https://webcamromania.ro”), și pentru publicarea a 1–2 capturi cu persoanele estompate
(§ 14.1). Pe baza acestui acord, `docs/imagini/` conține două imagini ale camerei, `camera_piata_romana.jpg` și
`camera_zone.jpg`, dintr-un singur cadru din 28.10.2026. Pe ele sunt estompate persoanele, plăcuțele tuturor vehiculelor
și textul publicitar al camerei (figurile 4.1 și 4.2). Același cadru apare și în prezentările bornelor M1, M4 și M5, din
`docs/prezentari/`. Dispeceratul o arată pe prima dintr-o copie identică,
`src/romana/dashboard/static/imagini/camera_arhiva.jpg`. Aceste două imagini și copia primei nu intră sub nicio licență a
proiectului (`LicenseRef-Toate-drepturile-rezervate`); celelalte figuri din `docs/imagini/` sunt ale proiectului. Butonul
„În direct” al dispeceratului încarcă, la clic, playerul pe care Webcam România îl oferă public pentru încorporare;
imaginea lui nu e estompată, nu trece prin proiect și nu se reproduce nicăieri în depozit (§ 4.5, § 14.1).

## Confidențialitate

Modulul de viziune nu înregistrează video: când rulează, cadrele se prelucrează în memorie, iar pe disc se scrie doar
previzualizarea, cu persoanele estompate, suprascrisă continuu și nepăstrată în git. Numerele de înmatriculare nu se
citesc. Așa a lucrat și colectarea proiectului, încheiată pe 15.11.2026; de la borna M4, pagina dispeceratului nu mai
cere previzualizarea și arată fotografia de arhivă a camerei. Ultimul cadru estompat al previzualizării, din
15.11.2026, a rămas doar pe calculatorul autorului și se șterge odată cu jurnalul local complet. Capturile și
clipurile scurte folosite la calibrarea zonelor și la numărătoarea de referință din 26.10 au fost păstrate doar local
și șterse după folosire. Clipurile din săptămâna 1–7.11, salvate pentru verificarea numărării pe întuneric și pe
ploaie, au rămas doar pe calculatorul autorului și au fost șterse pe 22.11.2026. În aceeași zi s-au șters și foile de
contact și feliile timp-spațiu făcute din ele, împreună cu cadrele micșorate salvate la capturarea clipurilor.
Imaginile citite de asistentul Claude, adică capturile, foile de contact ale clipurilor și feliile timp-spațiu, au
fost însă trimise spre analiză la Anthropic, cele din 1–7.11 în loturi, prin interfața de programare. Copiile celor
citite în sesiunile asistentului au rămas în jurnalele lor locale și se șterg odată cu jurnalul local complet, după
evaluarea academică (§ 4.3, § 4.5).

Singurele imagini ale camerei publicate sunt cele două figuri estompate din `docs/imagini/`, verificate bucată cu bucată
înainte de publicare, și reproducerile aceluiași cadru din PDF-uri și din dispecerat. Butonul „În direct” al
dispeceratului deschide playerul Webcam România, cu imaginea neestompată, pe care proiectul nu o citește și nu o
păstrează; până la acel clic, pagina nu încarcă nimic din afara calculatorului.

Se publică numărătorile agregate și, pentru zilele de până la 7.11, traiectoriile vehiculelor, adică clasa, momentul de
început și pozițiile normalizate, fără imagini și fără identificatori; de la 8.11 până la 14.11, ultima zi a setului,
s-au publicat doar numărătorile. Sunt date **pseudonimizate, nu anonime**: riscul ca un participant să fie recunoscut
după traiectoria lui nu este nul. Pietonii apar doar agregat, în numărători: traiectoriile lor nu se publică, iar
versiunile vechi care le conțineau au fost scoase din istoric; jurnalul brut, complet, rămâne doar local. Informarea
persoanelor vizate, cerută de Regulamentul general privind protecția datelor (art. 14 GDPR), este în
[§ 4.5](docs/DOCUMENTATIE.md#45-confidențialitate).
Contact: [Issues](https://github.com/NiuninMatei/Semaforizare_Piata_Romana/issues).

## Autor și asistență generativă

**Niunin Matei-Gabriel** a definit tema, cerințele și principiile proiectului: replica fidelă a rețelei, includerea
tuturor participanților, cererea calibrată pe datele camerei, schimbarea doar a programului semaforului și lucrul pe
borne, adică pe etape. A coordonat lucrul, a luat deciziile de ansamblu și a verificat rezultatele. Tot de la el
au venit zonele desenate pe imaginea camerei, verificarea rețelei în Street View, auditul numărării, cererea calculată
doar din intrări și testul cu participanți indisciplinați (§ 12.2).

Asistența generativă ([§ 13](docs/DOCUMENTATIE.md#13-asistență-generativă)): până la 18.10.2026, modulul AI Google din
Chrome, cu care s-a făcut ciorna din `legacy/`; din 20.10.2026, **Claude** (Anthropic), prin Claude Code, pe calculatorul
autorului: cu modelul Claude Opus 5.5 până pe 10.11.2026 și cu modelul Claude Fable 5.2 de atunci; instanțe separate, cu
Claude Opus 5.5, citesc și verifică, iar pentru bornele M4 și M5 au scris și o parte din cod și din texte. Claude a
scris aproape tot codul și documentația și a rulat colectarea datelor, antrenarea și evaluarea. Commit-urile lui, adică
versiunile salvate de el în istoric, poartă linia `Co-Authored-By: Claude …`.
