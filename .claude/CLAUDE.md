# Instrucțiuni pentru Claude – proiectul „Semaforizare Piața Romană”

Acest fișier (`.claude/CLAUDE.md`) este citit automat de Claude Code la deschiderea proiectului; nu face parte din documentație (singura documentație: `docs/DOCUMENTATIE.md`). Conține regulile
autorului și o stare scurtă a lucrului (secțiunea „Stare curentă”, adusă la zi la fiecare bornă); starea amănunțită a
lucrului stă într-un fișier local, neversionat.

## Regulile autorului (Niunin Matei-Gabriel)

- Limba proiectului, a documentației, a comentariilor și a mesajelor de commit: **română**.
- **Commit după fiecare modificare de impact, push grupat, de câteva ori pe zi** (profesorul coordonator urmărește
  istoricul; cum se face push-ul scrie la „Reguli operative”).
  Mesajele încep cu „Borna N: …” pentru pașii de bornă. Încheiați mesajele cu linia
  `Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>` (din 10.11.2026, la cererea autorului: modelul nou se notează
  drept contributor; până atunci, cu Opus 5.5, linia a fost `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` pe
  20–26.10, în 96 de commit-uri, apoi `Co-Authored-By: Claude <noreply@anthropic.com>`, în 156).
- Lucrul este organizat pe **borne** (vezi `docs/DOCUMENTATIE.md` § 12); nu se deviază de la ideea principală.
- **Rețeaua rutieră trebuie să fie replica fidelă a realității** (OpenStreetMap): nu se modifică
  geometria, benzile, sensurile, trecerile sau pozițiile semafoarelor. Se schimbă DOAR modul în care
  semafoarele existente răspund traficului (programul/fazele/durata) – singurul lucru implementabil real.
- În simulare intră **toți participanții observabili pe cameră**: autoturisme, autobuze/troleibuze,
  camioane, motociclete, bicicliști, pietoni (și orice altă categorie care apare).
- Cererea de trafic se calibrează pe datele camerei, nu trafic aleatoriu; ipotezele se declară explicit.
- Bibliografia: note de subsol cu licențe. Asistent generativ: modulul AI Google din Chrome (ciorna, până la
  18.10.2026), apoi Claude (Anthropic) de la 20.10.2026: cu modelul Opus 5.5 până pe 10.11.2026, cu Fable 5.2 de atunci
  (declarat în § 13, § 14 și README).
- **Consumul (cererea autorului din 10.11.2026):** munca se eșalonează, iar limita săptămânală se atinge cel mult vineri,
  la 23:00, niciodată înainte (un blocaj oprește lucrul); cele mai bune rezultate la consumurile cele mai mici, cu consum
  mai mare doar unde aduce rezultate net superioare. Detaliile și măsurătorile: memoria buget-tokeni.
- Lucrați **local, pe calculatorul autorului** cât timp e posibil; cloud doar dacă local nu se poate.
- **Lucrul greu pe laptop (din 22.11.2026):** testele, SUMO, capturile, exporturile și Chrome fără fereastră rulează în
  fundal, câte o rulare grea deodată, la prioritate scăzută, cu capăt și fără nimic pe ecran, și cât autorul lucrează la
  calculator (hotărârea lui din 22.11.2026; între 13.11 și 22.11 rulau doar cât calculatorul stătea nefolosit). Colectarea
  continuă s-a încheiat duminică, 15.11.2026, după borna M3; de atunci, nimic al proiectului nu mai rulează de la sine.
  Hotărârile de după o analiză le ia asistentul și le spune scurt.
- **Prezentările (din 22.11.2026):** cât mai vizuale, cu cât mai puțin text, în registru obiectiv și profesional, fără
  adresare directă și fără text de rostit pe pagini; fiecare bornă arată ceva nou în folosire față de cea dinainte;
  înainte de a ajunge la autor, o prezentare trece prin corectori independenți de limbă.
- **Doar proiectul (regulă din 14.11.2026):** în depozit intră doar proiectul. Despre autor apar numele, calitatea de autor
  și de student și hotărârile lui despre proiect; nimic despre viața cuiva din afara proiectului. Regula privește fișierele,
  mesajele de commit, documentația, prezentările și orice alt loc public. Starea amănunțită a lucrului și arhiva ei stau
  doar local, neversionate, iar un control la commit și la push refuză ce o încalcă.

## Mediul local (Windows)

- Repository: `C:\Users\Matei\Documents\GitHub\Semaforizare_Piata_Romana` (GitHub Desktop + git).
- Python 3.12 în `.venv` (creat de `scripts\0_instalare.bat`); rulați modulele cu
  `.venv\Scripts\python -m romana.<modul>` și `PYTHONPATH=src` (vezi `scripts\_mediu.bat`).
- SUMO 1.28 instalat și în `C:\Program Files (x86)\sumo`; pachetul pip `eclipse-sumo` e în `.venv`.
- `libsumo` (antrenare rapidă) trebuie instalat în `.venv`: `pip install libsumo==1.28.0`.
- Microsoft Visual C++ Redistributable este instalat (necesar pentru PyTorch / YOLO).

## Arhitectura (pe scurt)

`src/romana/vision` (cameră HLS → YOLO11 + ByteTrack → numărători O–D, CSV în `data/counts`) →
`src/romana/bridge` (Furness + `routeSampler.py` → `sumo/scenarios/*.sumocfg`; `live_twin.py` = SUMO live) →
`src/romana/control` (SignalController sigur, mediu Gymnasium, PPO, Webster/actuated/Max-Pressure, evaluare) →
`src/romana/dashboard` (Flask, http://localhost:8050). Config în `config/*.json`.

## Stare curentă (6.12.2026)

- Bornele M1 (01.11), M2 (08.11), M3 (15.11), M4 (22.11) și M5 (06.12) s-au ținut; M5, ultima, ținută online, a fost
  prezentarea cap-coadă, cu proiectul în forma lui finală (observația C3 din `docs/DOCUMENTATIE.md` § 12.2).
- Noutatea bornei M5, doar în simulare: geamănul primește cererea estimată din numărătorile publicate ale camerei pentru
  8.11.2026, sfert cu sfert, în locul profilului de referință presupus, iar în „Detalii” un clic pe bara unui sfert îi
  aplică simulării cererea acelui sfert („saltul la un sfert”), fără să atingă semaforul (§ 5.5, § 8, § 11.5; rândul
  TU-100 din § 9, cu starea „ipoteză”). Simularea rămâne nevalidată față de cameră.
- Lucrul pentru M5 s-a pregătit pe o ramură locală, încheiată pe 23.11.2026, la termenul pus de autor, și s-a publicat în
  ziua bornei, ca la M4. Prezentarea M5 (`docs/prezentari/Prezentare_M5.pdf`) a intrat în depozit după bornă.
- Colectarea continuă de la cameră s-a încheiat duminică, 15.11, la 09:08, după M3, printr-o oprire anunțată; setul de
  numărători s-a închis cu ziua de 14.11 și e publicat întreg. Ziua de 15.11, neîncheiată, a rămas nepublicată.
- Clipurile de verificare ale camerei și imaginile făcute din ele au fost șterse pe 22.11.2026, la hotărârea autorului:
  acordul cu Webcam România acoperă analiza automată a fluxului și 1–2 capturi estompate (§ 4.5, § 14.1).
- Pe 14.11.2026, istoricul public a fost rescris: versiunile mai vechi ale acestui fișier și arhiva stărilor de lucru au
  fost retrase, iar nouă mesaje de commit au fost reformulate. De aceea, codurile commit-urilor s-au schimbat începând cu
  al 17-lea, din 21.10.2026 (primele 16 au rămas aceleași); conținutul celorlalte fișiere a rămas același, la fiecare pas.
  Documentația și README citează, din 15.11.2026, codurile noi.
- **Încheierea lucrului local (6.12.2026).** După borna M5, ultima, și după predarea documentației, la hotărârea
  autorului, proiectul se retrage de pe calculatorul lui și rămâne, în forma lui finală, în acest depozit. Pe 6.12.2026
  au fost șterse jurnalul local complet al traiectoriilor (`data/trajectories_brute`), răspunsurile sondării
  (`outputs/sondare`, cu formularul și foaia lor de calcul din contul Google), dosarele `outputs/referinta` și
  `outputs/copie_scratchpad_*`, copia istoricului original din 26.10 și copiile de lucru ale depozitului. Odată cu copia
  locală a depozitului se șterg jurnalul vehiculelor pentru 8–14.11 și numărătorile zilei neîncheiate de 15.11,
  nepublicate, ultimul cadru estompat al previzualizării și ieșirile de lucru (`outputs/`), iar odată cu conversația de
  lucru a asistentului, jurnalele locale ale sesiunilor lui. § 4.5 din documentație prevedea păstrarea acestor date pe
  durata proiectului și a evaluării academice; ștergerea s-a făcut după ultima bornă și după predarea documentației. De
  la această dată rămân doar datele publicate în depozit: o renumărare pe jurnalul brut ori pe zilele 8–14.11 nu mai e
  posibilă. SUMO, instalat pentru proiect, a fost dezinstalat; GitHub CLI se dezinstalează la încheiere. Secțiunile
  „Mediul local” și „Reguli operative” descriu mediul de lucru de până la această dată: într-o clonă nouă lipsesc
  `.venv`, `outputs/`, starea locală și paza locală de la commit și push.
- Starea amănunțită a lucrului (procese, sarcini programate, pașii zilei) stă local, în `.claude/stare_locala.md`,
  neversionat, și se citește la începutul fiecărei sesiuni:

@stare_locala.md

## Reguli operative

- **Git:** în Git Bash, `git` (Git for Windows, cu Git Credential Manager, care are deja conectarea contului).
  Mesajul de commit într-un fișier nou, UTF-8 fără BOM, cu `git commit -F`; commit doar pe fișiere numite, fără `git add -A`.
  Push: `GCM_INTERACTIVE=never GIT_TERMINAL_PROMPT=0 git -c credential.username=NiuninMatei push origin main` (fără numele contului,
  git se oprește să întrebe ce cont folosește); grupat, niciodată în timpul simulărilor, fără să cer voie; înainte verific ce ajunge
  public (memoria push-prin-github-desktop).
- **GitHub CLI:** `C:\Users\Matei\AppData\Local\Programs\GitHubCLI\bin\gh.exe` (2.103.3), conectat pe 03.11 ca NiuninMatei, cheia în
  Windows: depozite, issues, versiuni, Actions, Pages, gists, proiecte, discuții, pachete, profil, organizații, webhook-uri, Codespaces;
  fără ștergerea depozitelor sau a pachetelor și fără cheile de securitate ale contului (memoria github-cli-acces).
- **Colectarea, încheiată pe 15.11.2026:** nu se repornește (lacătul `outputs/live/fara_repornire` rămâne pus); corecturile
  de zone se fac prin renumărare pe traiectoriile păstrate, fără colectare nouă. `signals.py` nu se schimbă. Scenariile
  `zi_2026-10-2[89]_*` nu se regenerează sub același nume. Calculele grele merg la prioritate scăzută.
- **Date și imagini:** pietonii doar agregat; traiectoriile brute rămân local, public doar vehiculele. Imaginile camerei:
  cel mult 1–2 capturi estompate, cu sursa „Webcam România – https://webcamromania.ro”. Nu se salvează clipuri ale
  camerei: ce nu e prevăzut de acordul cu Webcam România nu se păstrează (clipurile de verificare din 1–2.11 și imaginile
  făcute din ele au fost șterse pe 22.11.2026).
- **Rămase pentru autor (din 6.12.2026):** închiderea conversației de lucru a asistentului, cu ștergerea jurnalelor și a
  dosarului ei de lucru (în ele sunt imaginile și textele sondării citite de asistent și copiile de lucru ale sondării)
  și a ce a mai rămas din copia locală a depozitului. Celelalte ștergeri prevăzute de § 4.5 (data/trajectories_brute,
  outputs/referinta, outputs/sondare, outputs/copie_scratchpad_*, copia istoricului original din 26.10) și ștergerea
  formularului și a foii de calcul ale sondării din contul Google s-au făcut pe 6.12.2026 (vezi „Stare curentă”).
- **Portul dispeceratului:** se verifică cu `curl -s -o /dev/null -m 3 http://127.0.0.1:8050/` (codul 7 = liber) ori
  după procese; `Get-NetTCPConnection -LocalPort 8050 -State Listen` a dat 0 pe 14.11, cât serverul răspundea cu 200.
- **Workflow-uri întrerupte:** se reiau cu `resumeFromRunId` (merge și după repornirea aplicației); înainte de a șterge
  ceva rămas de la ele, citesc `journal.jsonl` din dosarul lor: un agent cu rând „result” nu mai rulează la reluare.
- **Istoricul stărilor de lucru:** `.claude/stare_arhiva.md`, local, neversionat din 14.11.2026; nu se încarcă automat, se
  citește la nevoie.
- **Paza de la commit și push (din 14.11.2026):** `.git/hooks/pre-commit`, `commit-msg` și `pre-push` (locale) refuză
  fișierele locale de stare și orice formulare despre viața cuiva din afara proiectului, în text și în PDF-uri, iar la
  push, orice altă ramură decât `main`; nu se ocolesc (`--no-verify` e interzis). Istoricul public dinaintea rescrierii
  din 14.11 nu mai există nici pe GitHub, nici local.

# Compact instructions

La rezumare, păstrează: mesajele autorului cu decizii, cuvânt cu cuvânt; lucrările în curs, cu PID-urile, ID-urile și căile
fișierelor; ce e comis și ce nu; cifrele verificate, cu sursa lor; ce am promis și până când. Deciziile durabile sunt deja în
memorie și în acest fișier, deci nu le repeta pe larg. Renunță la ieșirile lungi de comenzi și la conținutul fișierelor, care
se pot reciti.
