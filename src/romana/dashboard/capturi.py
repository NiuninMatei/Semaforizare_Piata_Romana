"""Capturile dispeceratului, în stări fixate, fără server și fără colectare: pentru evaluarea din § 12.3 și pentru figuri.

Pagina reală (versiunile `m1` și `m2`, păstrate neschimbate, sau cea curentă) se încarcă în Chrome fără fereastră, cu cererile către server simulate, ca stările să se poată
repeta: flux normal, cameră veche, server căzut, confirmare și așa mai departe. Imaginea camerei e fotografia publicată, cu persoanele estompate.

Rulare:  python -m romana.dashboard.capturi --versiune m1 --out outputs/evaluare/m1
Prezentarea, ecranul de acum (cu --versiune m2, cel de „înainte”), implicit în outputs/prezentare/surse_m4/capturi_<versiune>:
         python -m romana.dashboard.capturi --versiune curent --prezentare
Cu --prezentare, ceasul paginii e fixat la clipa pornirii (ori la --ceas "AAAA-LL-ZZ HH:MM:SS"), iar --scara 2 dă capturi de două ori mai
mari. A doua versiune se rulează cu ceasul celei dintâi, scris în stari.json:
         python -m romana.dashboard.capturi --versiune m2 --prezentare --ceas "2026-11-10 16:00:00"
Demonstrația, pas cu pas, la 1536 × 730 (pașii din PASI_DEMONSTRATIE, cu saltul la un sfert de la M5; stari.json primește și lista pașilor,
`pasi`, și cutiile din „Detalii” ale pașilor saltului, `cutii`):  python -m romana.dashboard.capturi --versiune curent --demonstratie
Geamănul de acum trimite în stare și cererea pe care o folosește (cheia `cerere`, src/romana/bridge/cerere_zi.py): în capturi, sfertul zilei
redate în care cade ceasul paginii, socotit cu aceleași funcții ca geamănul (`cerere_capturii`); cu --ceas "2026-12-06 08:10:00", sfertul
08:00–08:15 din 8.11.2026. Opțiunea --camera (starea camerei din fișierul colectării) s-a retras la M5: „Detalii” arată cererea folosită în
simulare, nu starea camerei.
Figura 8.1 a documentației (pagina de acum, la 1536 × 730, fără fotografia camerei; ceasul, ca la --demonstratie):
         python -m romana.dashboard.capturi --versiune curent --figura docs/imagini/dispecerat_m5.jpg --ceas "2026-12-06 08:10:00"
Nicio captură nu iese în rețea: Chrome pornește fără proxy și cu numele de gazdă nerezolvate, iar playerul camerei primește about:blank.
"""
from __future__ import annotations

import argparse
import base64
import html
import json
import re
import subprocess
import time
from datetime import datetime
from pathlib import Path

from romana.bridge import cerere_zi as CZ
from romana.bridge import salt_redare as SR
from romana.common import CONFIG_DIR, OUTPUT_DIR, load_json

RADACINA = Path(__file__).resolve().parents[3]
STATIC = Path(__file__).resolve().parent / "static"
VERSIUNI = {"m1": STATIC / "m1" / "index.html", "m2": STATIC / "m2" / "index.html", "curent": STATIC / "index.html"}
FOTOGRAFIE = RADACINA / "docs" / "imagini" / "camera_piata_romana.jpg"
ARHIVA = STATIC / "imagini" / "camera_arhiva.jpg"     # copia identică a fotografiei, arătată de pagina de acum în cartonașul camerei
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
RE_FONTURI = re.compile(r'<link rel="preconnect"[^>]*>\s*<link href="https://fonts\.googleapis\.com[^>]*>|<link href="/static/fonturi/fonturi\.css"[^>]*>')

SIMULARI = r"""
<script>
window.__netOK=true; window.__stare=null; window.__posts=[]; window.__ultimTs=0; window.__cereriSenzor=0;
window.fetch=async(url,opt)=>{
  if(!window.__netOK) throw new TypeError("Failed to fetch");
  if(String(url).includes("/api/state")) return {ok:true,status:200,json:async()=>JSON.parse(JSON.stringify(window.__stare))};
  if(String(url).includes("/api/senzor")){ window.__cereriSenzor++; return {ok:false,status:404,json:async()=>({})}; }   // martor: pagina de acum nu mai cere starea senzorului
  if(String(url).includes("/api/command")){   // ca serverul: comanda, cu `timestamp`-ul ei (crescător), după care pagina o recunoaște în starea simulării
    const corp=JSON.parse(opt.body); window.__posts.push(corp); window.__ultimTs=Math.max(Date.now()/1000,window.__ultimTs+0.001);
    return {ok:true,status:200,json:async()=>({ok:true,...corp,timestamp:window.__ultimTs})}; }
  if(String(url).includes("/api/interventie")){   // ca serverul: intervenția „Ce urmează”, cu `timestamp`-ul ei (crescător)
    const corp=JSON.parse(opt.body); window.__posts.push(corp); window.__ultimTs=Math.max(Date.now()/1000,window.__ultimTs+0.001);
    return {ok:true,status:200,json:async()=>({ok:true,tip:corp.tip,timestamp:window.__ultimTs})}; }
  if(String(url).includes("/api/salt")){   // ca serverul: saltul la un sfert, cu `timestamp`-ul lui (crescător), după care pagina își recunoaște ecoul
    const corp=JSON.parse(opt.body); window.__posts.push(corp); window.__ultimTs=Math.max(Date.now()/1000,window.__ultimTs+0.001);
    return {ok:true,status:200,json:async()=>({ok:true,inceput:corp.inceput,timestamp:window.__ultimTs})}; }
  throw new TypeError("necunoscut");
};
const __FAZE=%FAZE%;
const __CAM={_varsta_s:0.9,fps:5.94,conectat:true,reconectari:0,vehicule_urmarite:12,
  intrari_veh_h:{dacia_vest:142,dacia_est:105,magheru:577,catargiu:231},
  iesiri_veh_h:{mendeleev:52,dacia_vest:47,dacia_est:147,catargiu:514,magheru:283,caderea_bastiliei:37},
  pietoni_h:{dacia_est:283,catargiu:5},secunde_interval:687};
const __SIM={_varsta_s:0.5,timp_sim:500,mod:"program",mod_program:"plan_observat",sursa:"camera live",faza:0,faza_nume:__FAZE[0],etapa:"green",verde_s:9,faze:__FAZE,model_ai:true,
  coada_brate:{magheru:3,catargiu:12,dacia_est:5,dacia_vest:21,pietoni:4},coada_total:41,vehicule_in_retea:123,pietoni_in_retea:8,
  istoric_coada:Array.from({length:40},(_,i)=>[i*5,10+Math.round(8*Math.sin(i/4))])};
// geamănul de acum publică și pașii schimbării de fază (src/romana/control/pasi.py): __SIM_PASI e __SIM cu ei, cu valorile controlerului real
// (faze.SemaforCuPietoni) la timp_sim 500, după 9 s de verde pe Magheru–Catargiu, și cererea pe care o folosește (cheia `cerere`, __CERERE: sfertul
// zilei redate în care cade ceasul capturii, ca în geamăn; cerere_capturii) și starea saltului la un sfert (cheia `salt`: geamănul pe --trafic zi, fără
// --fara-salt, deci `permis`, fără niciun salt cerut). __SIM rămâne fără ei, ca un geamăn mai vechi: așa îl folosesc testele (teste-15).
// __SALTC: cererea sfertului ales pentru saltul din demonstrație, de la începutul lui (cerere_saltului)
const __CERERE=%CERERE%;
const __SALTC=%SALTC%;
const __SIM_PASI=Object.assign(JSON.parse(JSON.stringify(__SIM)),{pas:"verde",pas_ramas_s:null,faza_tinta:0,pana_la_tinta_s:0,verde_min_s:35,verde_max_s:90,cadenta_s:5,
  citire_peste_s:0,pana_la_faza_s:[0,41,35,41,41],durate_s:{galben:3,rosu:2,degajare:6},comanda_citita_ts:1000,cerere:JSON.parse(JSON.stringify(__CERERE)),
  salt:{permis:true,ecou:null}});
const __pasi=o=>{ const s=Object.assign(JSON.parse(JSON.stringify(__SIM_PASI)),o); s.etapa={verde:"green",degajare:"green",galben:"yellow",rosu:"red"}[s.pas]; return s };   // etapa, din pas, ca în geamăn
// setul de date închis, ca în config/set_date.json (serverul trimite doar aceste trei câmpuri)
const __SET={sursa_trafic:"profil de referință (ipoteză)",ultima_zi:"2026-11-14",colectare_incheiata:"2026-11-15T09:08"};
function __st(cam,sim,extra){ window.__stare=Object.assign({camera:cam,simulare:sim,comanda:null,ora_server:0,set_date:JSON.parse(JSON.stringify(__SET))},extra||{}); }   // extra: comanda, comenzi, ora_server, set_date
__st(__CAM,__SIM);
</script>
"""

# starea → codul care o pregătește, după prima încărcare
STARI = {
    "normal": "",
    "confirmare": 'cere("fix");',
    "confirmare_ai": 'cere("ai");',
    "manual": 'const m=JSON.parse(JSON.stringify(__SIM)); m.mod="manual"; m.mod_program=null; __st(__CAM,m); await actualizeaza();',
    "manual_confirmare": 'const m=JSON.parse(JSON.stringify(__SIM)); m.mod="manual"; m.mod_program=null; __st(__CAM,m); await actualizeaza(); cere("manual",3);',
    "galben": 'const m=JSON.parse(JSON.stringify(__SIM)); m.etapa="yellow"; m.verde_s=12; m.faza_tinta=1; __st(__CAM,m); await actualizeaza();',
    "rosu_degajare": 'const m=JSON.parse(JSON.stringify(__SIM)); m.etapa="red"; m.verde_s=14; m.faza_tinta=1; __st(__CAM,m); await actualizeaza();',
    "ai_indisponibil": 'const m=JSON.parse(JSON.stringify(__SIM)); m.model_ai=false; __st(__CAM,m); await actualizeaza();',
    "camera_veche_200s": "__st(Object.assign({},__CAM,{_varsta_s:200}),__SIM); await actualizeaza();",
    "geaman_oprit_50s": "__st(__CAM,Object.assign({},__SIM,{_varsta_s:50})); await actualizeaza();",
    "totul_oprit": "__st(null,null); await actualizeaza();",
    "server_cazut": "window.__netOK=false; await actualizeaza();",
}
# Prezentarea (--prezentare), separat de STARI, ca evaluarea din § 12.3 să rămână pe aceleași stări: ecranul de acum, fără nicio comandă („ecran”),
# apoi comanda de mai jos, pas cu pas.
# Comanda urmărită pas cu pas, într-un caz lung (48 s de la citire până la verde; cel mai lung caz are 60 s: tests/test_pasi.py), cu pașii
# controlerului real (faze.SemaforCuPietoni, în ordinea buclei din live_twin; aceleași valori ies la rejucarea pe controler): Bd. Dacia,
# cerut la 1 s după ce Magheru–Catargiu a primit verde. Clicul vine după starea 502, simularea citește comanda la 503 și dă verde Daciei la 551.
# Pe ceasul paginii, clicul se mută înapoi cu secundele trecute în simulare (__muta): pagina de acum ține termenul pe timp_sim, dar cea de la M2
# (--versiune m2) oprește urmărirea după 30 s pe ceasul ei, deci aceleași stări dau și imaginea de „înainte”. Ceasul paginii stă pe loc (CEAS_FIX),
# deci comanda rămâne în istoric cu 49 s înaintea lui (502 → 551), în amândouă versiunile, iar „Aplicat la” poartă chiar ora ceasului. După
# fiecare mutare, lista „Ultimele comenzi” se scrie din nou (notaIstoric, fără stare nouă): altfel ar arăta ora de dinaintea mutării.
PASI_M3 = ('const __P=o=>__pasi(Object.assign({mod:"manual",mod_program:null},o)); let __t=502; '
           'const __muta=t=>{ const d=(t-__t)*1000; __t=t; if(cerere) cerere.la-=d; const i=istoric[istoric.length-1]; if(i){ i.la-=d; notaIstoric() } }; '
           '__st(__CAM,__P({timp_sim:502,verde_s:1,citire_peste_s:3,pana_la_faza_s:[0,49,43,49,49]})); await actualizeaza(); '
           'document.querySelector(\'[data-faza="1"]\').click(); await new Promise(r=>setTimeout(r,20)); const __ts=__ultimTs; '
           '__muta(503); __st(__CAM,__P({timp_sim:503,verde_s:2,citire_peste_s:2,pana_la_faza_s:[0,48,42,48,48],comanda_citita_ts:__ts})); await actualizeaza(); ')
DEGAJARE = ('__muta(541); __st(__CAM,__P({timp_sim:541,verde_s:40,pas:"degajare",pas_ramas_s:5,faza_tinta:1,pana_la_tinta_s:10,verde_min_s:10,citire_peste_s:4,'
            'pana_la_faza_s:[35,10,29,35,35],comanda_citita_ts:__ts})); await actualizeaza(); ')
GALBEN = ('__muta(546); __st(__CAM,__P({timp_sim:546,verde_s:45,pas:"galben",pas_ramas_s:3,faza_tinta:1,pana_la_tinta_s:5,verde_min_s:10,citire_peste_s:4,'
          'pana_la_faza_s:[30,5,24,30,30],comanda_citita_ts:__ts})); await actualizeaza(); ')
# verdele Daciei se vede la 551; captura arată 552, cu 1 s de verde, ca „e verde de 0 s” să nu apară pe ecran
APLICAT = ('__muta(551); __st(__CAM,__P({timp_sim:551,faza:1,faza_nume:__FAZE[1],verde_s:0,faza_tinta:1,verde_min_s:10,citire_peste_s:4,'
           'pana_la_faza_s:[25,0,19,25,25],comanda_citita_ts:__ts})); await actualizeaza(); '
           '__st(__CAM,__P({timp_sim:552,faza:1,faza_nume:__FAZE[1],verde_s:1,faza_tinta:1,verde_min_s:10,citire_peste_s:3,'
           'pana_la_faza_s:[24,0,18,24,24],comanda_citita_ts:__ts})); await actualizeaza(); ')
PREZENTARE = {"ecran": "", "comanda_citita": PASI_M3, "comanda_degajare": PASI_M3 + DEGAJARE, "comanda_galben": PASI_M3 + DEGAJARE + GALBEN,
              "comanda_aplicata": PASI_M3 + DEGAJARE + GALBEN + APLICAT}
# Demonstrația (--demonstratie), un pas pe stare, la 1536 × 730: geamănul fără cameră, pe cererea zilei redate din numărătorile camerei
# (cheia `cerere` a lui __SIM_PASI, sfertul ceasului capturii; `sursa`, scrisă din ea, ca în live_twin.cererea_secundei), „Planul observat”
# cu cheia `urmeaza` ca în contractul canalului (cele 1 100 ms: butoanele se armează). „Detalii” arată cererea folosită în simulare, din
# starea simulării; starea camerei nu mai intră în pagină.
# Starea de bază e chiar starea de la EFECT_T (EFECT["inainte"]: verde de 36 s pe Magheru–Catargiu, Dacia peste
# 41 s), din care pornesc saltul pasului 2 și clicul pe „Amână” (pasul 4 pornește din pasul 3): altfel „Detalii” ar arăta „e verde de
# 9 s” lângă anunțul scris pentru verdele de 36 s.
# Fiecare stare a demonstrației trece prin __D, care o potrivește ca în geamăn (live_twin): istoricul cozii ține
# același total în timp, deci ultimul lui punct, la timp_sim, e coada_total de acum (suma celor patru brațe), iar
# curba trece pe sub și peste el. Istoricul acoperă toată lățimea graficului din „Detalii” (600 s): 121 de puncte
# la 5 s, de la timp_sim − 600 la timp_sim, deci rândul de sub el spune „în ultimele 10 min”. Sunt aceleași
# clipe pe care le trimite geamănul cu istoricul plin, după zece minute de mers (live_twin.istoric_coada):
# punctele se numără înapoi de la clipa de acum, deci „Acum: …” e totalul cozilor din schemă, pe viu ca în
# captură.
# Ceasul: o singură regulă, ca la geamănul pornit de lansator, la viteza 1: la starea cu timp_sim t, ceasul
# paginii arată ceasul dat (--ceas) plus (t − EFECT_T) s. Clicul de la EFECT_T poartă deci chiar ora dată, iar
# orele de pe ecran cresc odată cu secundele simulate, de la un pas la altul („Aplicat la” 08:10:00 la saltul din pasul 2,
# 08:10:12 la pașii 4–5, 08:10:33 la pașii 6–7, cu ceasul 08:10:00); Date.now() se mută, nu se oprește: fără ceas fixat, pagina are
# ceasul lui Chrome, mutat la fel.
# Saltul la un sfert (pasul 2, SALT_CLIC): clicul pe bara sfertului ales vine pe starea de la EFECT_T, iar geamănul îl citește în aceeași
# secundă simulată ca „Amână” (588); după clic (window.__saltTs, timestamp-ul răspunsului), __D dă fiecărei stări de după EFECT_T cererea
# acelui sfert (__SALTC), cu `ora` = începutul lui + (timp_sim − 589) s, și sursa ei, ca geamănul care și-a mutat ceasul redării; ecoul
# aplicat (cheia `salt.ecou`, ca în src/romana/bridge/salt_redare.py) rămâne în stările t + 1 … t + SALT_ECOU_S, apoi `null`.
EFECT_T = 588
SALT_ECOU_S = SR.ECOU_APLICAT_S
_BAZA = {"timp_sim": EFECT_T, "verde_s": 36, "citire_peste_s": 2, "pana_la_faza_s": [0, 13, 7, 13, 13]}     # ce diferă de __SIM_PASI
DEMO_BAZA = ('const __U=(k,sec)=>({anunt:{verde_urmator:k,pana_la_pornire_s:Math.max(1,sec-10),pana_la_verde_s:sec,amanat_s:0,devreme:false,'
             'amanare:"ok",schimbare:"ok",daca_amana_s:sec+15,daca_schimba_s:Math.max(1,sec-30)},primeste:true,interventie:null,respinsa:null}); '
             'const __N0=Date.now; '
             'const __hms=(x,d)=>{ const v=x.split(":").map(Number), q=v[0]*3600+v[1]*60+v[2]+d; '
             'return [Math.floor(q/3600),Math.floor(q/60)%60,q%60].map(n=>String(n).padStart(2,"0")).join(":") }; '
             'const __SURSA=__CERERE.sursa=="zi"?`cererea zilei ${__CERERE.zi}, sfertul ${__CERERE.inceput}–${__CERERE.sfarsit}`'
             ':__CERERE.motiv=="sfert lipsă"?`profil de referință (sfert lipsă în ${__CERERE.zi})`:"profil de referință"; '
             'const __D=(o,u)=>{ const s=Object.assign(JSON.parse(JSON.stringify(__SIM_PASI)),{sursa:__SURSA},o||{},{urmeaza:u}); '
             's.istoric_coada=Array.from({length:121},'
             '(_,i)=>[s.timp_sim-600+i*5,s.coada_total+Math.round(8*Math.sin((i-120)/4))]); '
             f'if(window.__saltTs!=null&&s.timp_sim>{EFECT_T}){{ s.cerere=JSON.parse(JSON.stringify(__SALTC)); s.cerere.ora=__hms(__SALTC.ora,s.timp_sim-{EFECT_T + 1}); '
             's.sursa=`cererea zilei ${__SALTC.zi}, sfertul ${__SALTC.inceput}–${__SALTC.sfarsit}`; '
             f's.salt={{permis:true,ecou:s.timp_sim-{EFECT_T}<={SALT_ECOU_S}?{{timestamp:window.__saltTs,inceput:__SALTC.inceput,stare:"aplicat",motiv:null,'
             f't:{EFECT_T},citit_la:window.__saltTs}}:null}} }} '
             f'Date.now=()=>__N0()+(s.timp_sim-{EFECT_T})*1000; return s }}; '
             f'__st(null,__D({json.dumps(_BAZA, separators=(",", ":"))},__U(1,41))); await actualizeaza(); await new Promise(r=>setTimeout(r,1100)); ')
# „Amână” și „Schimbă acum”, cu efectul lor (m4_2, m4_3): stările scrise de geamăn, pe „Planul observat” (72/48/3).
# „Amână” vine pe starea cu timp_sim EFECT_T (verde de 36 s pe Magheru–Catargiu: Dacia, în 41 s, ca în DEMO_BAZA) și
# ajunge la geamăn înaintea deciziei acelei secunde. „Schimbă acum” vine după ea, ca pe viu: pe prima stare de după
# amânare (SCHIMBA_T), citit la decizia acelei secunde; o înlocuiește pe cea primită (cheia `inlocuieste` a ecoului).
# Fiecare pereche e (simularea: timp_sim, faza, etapa, verde_s și pașii din pasi.py; cheia `urmeaza`, din canal.py),
# cu valorile ieșite din bucla geamănului rejucată pe controlerul real; tests/test_capturi_prezentare.py
# (TestEfectulInterventiilor) le reface câmp cu câmp. În ecou, ceasul calculatorului (`timestamp`, `citit_la`,
# `aplicat_la`, `inlocuieste`) e None aici și îl pune pagina simulată: `timestamp` e cel din răspunsul la clic, după
# care pagina își recunoaște intervenția; `inlocuieste`, cel al amânării; `aplicat_la` vine după secundele simulate
# dintre citire și aplicare, ca la geamănul pornit de lansator, la viteza 1 (timp real): „Aplicat la” arată ora
# clicului pe „Schimbă acum” (cu 1 s după ora dată) plus 11 s. EFECT_T e definit mai sus, lângă DEMO_BAZA.
SCHIMBA_T = EFECT_T + 1
_PASI_PE_VERDE = {"pas": "verde", "pas_ramas_s": None, "pana_la_tinta_s": 0, "verde_max_s": 90, "cadenta_s": 5,
                  "durate_s": {"galben": 3, "rosu": 2, "degajare": 6}}
_FARA_ECOU = {"anunt": None, "primeste": True, "interventie": None, "respinsa": None}
_ECOU = {"timestamp": None, "stare": "primita", "cod": "ok", "citit_la": None, "citit_t": 588, "verde": 1, "plan_t": 629, "inlocuieste": None,
         "aplicat_t": None, "aplicat_la": None, "fata_de_plan_s": None, "mod_nou": None}
EFECT = {
    "inainte": ({"timp_sim": 588, "faza": 0, "etapa": "green", "verde_s": 36, **_PASI_PE_VERDE, "faza_tinta": 0, "verde_min_s": 35,
                 "citire_peste_s": 2, "pana_la_faza_s": [0, 13, 7, 13, 13]},
                {**_FARA_ECOU, "anunt": {"verde_urmator": 1, "pana_la_pornire_s": 31, "pana_la_verde_s": 41, "amanat_s": 0, "devreme": False,
                                         "amanare": "ok", "schimbare": "ok", "daca_amana_s": 56, "daca_schimba_s": 11}}),
    # „Amână”: la 589, anunțul spune verdele Daciei cu 15 s mai târziu, iar o a doua amânare ar trece de verdele maxim (72 + 15 + 15 > 90)
    "amana": [({"timp_sim": 589, "faza": 0, "etapa": "green", "verde_s": 37, **_PASI_PE_VERDE, "faza_tinta": 0, "verde_min_s": 35,
                "citire_peste_s": 1, "pana_la_faza_s": [0, 12, 6, 12, 12]},
               {**_FARA_ECOU, "anunt": {"verde_urmator": 1, "pana_la_pornire_s": 45, "pana_la_verde_s": 55, "amanat_s": 15, "devreme": False,
                                        "amanare": "verde_maxim", "schimbare": "ok", "daca_amana_s": None, "daca_schimba_s": 11},
                "interventie": {**_ECOU, "tip": "amana", "promis_t": 644, "mutat_s": 15, "amanat_s": 15}})],
    # „Schimbă acum”, după amânare, citit la SCHIMBA_T (589): la 590 a pornit degajarea; anunțul („Se aplică”) spune
    # verdele Daciei cu 44 s mai devreme decât cel amânat (644 → 600); verdele vine la 600, la secunda promisă. Ecoul
    # aplicat socotește depărtarea față de plan, adică față de verdele planului fără intervenții (629, anunțat în
    # pasul 1, „peste ≈41 s”): cu 29 s mai devreme. Captura se oprește la 601, cu 1 s de verde, ecoul aplicat
    # rămânând în stare
    "schimba": [({"timp_sim": 590, "faza": 0, "etapa": "green", "verde_s": 38, **_PASI_PE_VERDE, "pas": "degajare",
                  "pas_ramas_s": 5, "faza_tinta": 1, "pana_la_tinta_s": 10, "verde_min_s": 10, "citire_peste_s": 0,
                  "pana_la_faza_s": [31, 10, 25, 31, 31]},
                 {**_FARA_ECOU,
                  "anunt": {"verde_urmator": 1, "pana_la_pornire_s": 0, "pana_la_verde_s": 10, "amanat_s": 0,
                            "devreme": False, "amanare": "schimbare_pornita", "schimbare": "schimbare_pornita",
                            "daca_amana_s": None, "daca_schimba_s": None},
                  "interventie": {**_ECOU, "tip": "schimba", "citit_t": SCHIMBA_T, "promis_t": 600, "mutat_s": -44,
                                  "amanat_s": 0}}),
                ({"timp_sim": 600, "faza": 1, "etapa": "green", "verde_s": 0, **_PASI_PE_VERDE, "faza_tinta": 1,
                  "verde_min_s": 10, "citire_peste_s": 0, "pana_la_faza_s": [21, 0, 15, 21, 21]},
                 {**_FARA_ECOU,
                  "anunt": {"verde_urmator": 0, "pana_la_pornire_s": 43, "pana_la_verde_s": 61, "amanat_s": 0,
                            "devreme": False, "amanare": "ok", "schimbare": "ok", "daca_amana_s": 76,
                            "daca_schimba_s": 29},
                  "interventie": {**_ECOU, "tip": "schimba", "stare": "aplicata", "citit_t": SCHIMBA_T, "promis_t": 600,
                                  "mutat_s": -44, "amanat_s": 0, "aplicat_t": 600, "fata_de_plan_s": -29}}),
                ({"timp_sim": 601, "faza": 1, "etapa": "green", "verde_s": 1, **_PASI_PE_VERDE, "faza_tinta": 1,
                  "verde_min_s": 10, "citire_peste_s": 4, "pana_la_faza_s": [20, 0, 14, 20, 20]},
                 {**_FARA_ECOU,
                  "anunt": {"verde_urmator": 0, "pana_la_pornire_s": 42, "pana_la_verde_s": 60, "amanat_s": 0,
                            "devreme": False, "amanare": "ok", "schimbare": "ok", "daca_amana_s": 75,
                            "daca_schimba_s": 28},
                  "interventie": {**_ECOU, "tip": "schimba", "stare": "aplicata", "citit_t": SCHIMBA_T, "promis_t": 600,
                                  "mutat_s": -44, "amanat_s": 0, "aplicat_t": 600, "fata_de_plan_s": -29}})],
}
# __E: starea simulării, cu numele fazei ca în geamăn; __C: ceasul ecoului (timestamp-ul răspunsului la clic; aplicarea, după secundele simulate)
EFECT_JS = ('const __E=(s,u)=>__D(Object.assign({faza_nume:__FAZE[s.faza]},s),u); '
            'const __C=u=>{ const v=JSON.parse(JSON.stringify(u)); for(const k of ["interventie","respinsa"]) if(v[k]) '
            'Object.assign(v[k],{timestamp:__ultimTs,citit_la:__ultimTs},v[k].stare=="aplicata"?{aplicat_la:__ultimTs+(v[k].aplicat_t-v[k].citit_t)}:{}); return v }; ')
# „Schimbă acum” după amânare: __tsA, timestamp-ul amânării (ultimul răspuns la clic dinaintea lui „Schimbă acum”);
# __CI, ca __C, plus `inlocuieste` = __tsA, ca în ecoul geamănului, unde intervenția nouă o înlocuiește pe cea primită
SCHIMBA_JS = ('const __tsA=__ultimTs; '
              'const __CI=u=>{ const v=__C(u); if(v.interventie) v.interventie.inlocuieste=__tsA; return v }; ')


def _stare_efect(sim: dict, urm: dict, ceas: str | None) -> str:
    """O stare a geamănului dată paginii; `ceas`: funcția care pune ceasul ecoului (__C ori __CI), ori None."""
    s = json.dumps(sim, ensure_ascii=False, separators=(",", ":"))
    u = json.dumps(urm, ensure_ascii=False, separators=(",", ":"))
    return f'__st(null,__E({s},{f"{ceas}({u})" if ceas else u})); await actualizeaza(); '


def efect(tip: str) -> str:
    """Codul stării m4_2 ori m4_3, după DEMO_BAZA. „amana”: starea de la EFECT_T, clicul (intervenția ajunge la
    geamăn înaintea deciziei secundei EFECT_T), apoi stările geamănului de după citirea ei. „schimba”: tot codul lui
    „amana”, apoi clicul pe „Schimbă acum”, pe ultima stare a amânării (SCHIMBA_T), și stările de după citirea lui.
    După fiecare clic, 1 100 ms, ca butoanele reapărute să se armeze (CU_ARMARE_MS)."""
    if tip not in ("amana", "schimba"):
        raise ValueError(f"efect: tip necunoscut „{tip}”")
    asteapta = 'await new Promise(r=>setTimeout(r,1100)); '
    amana = (EFECT_JS + _stare_efect(*EFECT["inainte"], None) +
             '$("cu-amana").click(); await new Promise(r=>setTimeout(r,60)); ' +
             "".join(_stare_efect(s, u, "__C") for s, u in EFECT["amana"]) + asteapta)
    if tip == "amana":
        return amana
    return (amana + SCHIMBA_JS + '$("cu-schimba").click(); await new Promise(r=>setTimeout(r,60)); ' +
            "".join(_stare_efect(s, u, "__CI") for s, u in EFECT["schimba"]) + asteapta)


# Comanda manuală din Dacia spre Magheru și Lascăr Catargiu (m4_5), ca pe viu: după „Amână” și „Schimbă acum” (m4_3),
# verdele Daciei ține ≈48 s; pe starea de la 601 (verde de 1 s) omul apasă „Comandă manuală” (m4_4) și, fără zăbavă,
# „Da”: serverul scrie în command.json comanda manuală cu faza arătată în confirmare, Dacia (1), iar geamănul o
# citește la decizia MANUAL_T. Pe starea de după, omul apasă direcția fără „● acum”, „Verde pe Magheru și Lascăr
# Catargiu” (0), citită la decizia DIRECTIE_T; comanda manuală cere faza la fiecare 5 s, deci schimbarea pornește la
# 610, după verdele minim al Daciei (10 s, de la 600), cu degajarea pietonilor (6 s), galbenul (3 s) și roșul (2 s):
# verdele cerut vine la 621. Captura se oprește la 622, cu 1 s de verde, ca la APLICAT. Fiecare pereche e (simularea:
# timp_sim, faza, etapa, verde_s și pașii din pasi.py; cheia `urmeaza`), cu valorile ieșite din citirea codului
# (live_twin, canal.py, faze.SemaforCuPietoni, pasi.py); tests/test_capturi_prezentare.py (TestComandaManualaDinDacia)
# le reface câmp cu câmp, pe rândurile adevărate ale buclei geamănului, cu command.json scris la secundele date.
# În comanda manuală nu conduce un plan fix: anunțul lipsește și nu se primesc intervenții, iar ecoul aplicat al lui
# „Schimbă acum” rămâne în stare 30 de secunde simulate de la aplicare (canal.ECOU_APLICAT_S: până la 629), la fel
# ca în ultima stare din m4_3.
MANUAL_T = 601
DIRECTIE_T = 602
_IN_MANUAL = {"anunt": None, "primeste": False, "interventie": EFECT["schimba"][-1][1]["interventie"], "respinsa": None}
MANUAL = {
    # preluarea citită: Dacia rămâne pe verde, în comandă manuală (pagina: „Aplicat la …: Comandă manuală.”)
    "preluare": [({"timp_sim": 602, "faza": 1, "etapa": "green", "verde_s": 2, **_PASI_PE_VERDE, "faza_tinta": 1,
                   "verde_min_s": 10, "citire_peste_s": 3, "pana_la_faza_s": [19, 0, 13, 19, 19]}, _IN_MANUAL)],
    # direcția citită (603), degajarea pietonilor (611), galbenul (616), verdele cerut (621) și o secundă după el (622)
    "directie": [({"timp_sim": 603, "faza": 1, "etapa": "green", "verde_s": 3, **_PASI_PE_VERDE, "faza_tinta": 1,
                   "verde_min_s": 10, "citire_peste_s": 2, "pana_la_faza_s": [18, 0, 12, 18, 18]}, _IN_MANUAL),
                 ({"timp_sim": 611, "faza": 1, "etapa": "green", "verde_s": 11, **_PASI_PE_VERDE, "pas": "degajare",
                   "pas_ramas_s": 5, "faza_tinta": 0, "pana_la_tinta_s": 10, "verde_min_s": 35, "citire_peste_s": 4,
                   "pana_la_faza_s": [10, 60, 54, 60, 60]}, _IN_MANUAL),
                 ({"timp_sim": 616, "faza": 1, "etapa": "yellow", "verde_s": 16, **_PASI_PE_VERDE, "pas": "galben",
                   "pas_ramas_s": 3, "faza_tinta": 0, "pana_la_tinta_s": 5, "verde_min_s": 35, "citire_peste_s": 4,
                   "pana_la_faza_s": [5, 55, 49, 55, 55]}, _IN_MANUAL),
                 ({"timp_sim": 621, "faza": 0, "etapa": "green", "verde_s": 0, **_PASI_PE_VERDE, "faza_tinta": 0,
                   "verde_min_s": 35, "citire_peste_s": 4, "pana_la_faza_s": [0, 50, 44, 50, 50]}, _IN_MANUAL),
                 ({"timp_sim": 622, "faza": 0, "etapa": "green", "verde_s": 1, **_PASI_PE_VERDE, "faza_tinta": 0,
                   "verde_min_s": 35, "citire_peste_s": 3, "pana_la_faza_s": [0, 49, 43, 49, 49]}, _IN_MANUAL)],
}
# __ecouS: ecoul lui „Schimbă acum” din ultima stare arătată, cu ceasul pus de __CI, copiat întocmai
# în stările comenzii manuale (în MANUAL, ceasul lui e None, ca în EFECT); __M: o stare a geamănului în comanda
# manuală, cu `comanda_citita_ts` = timestamp-ul din răspunsul la clic, după care pagina își recunoaște comanda
MANUAL_JS = ('const __ecouS=JSON.parse(JSON.stringify(window.__stare.simulare.urmeaza.interventie)); '
             'const __M=(s,u,ts)=>{ const v=JSON.parse(JSON.stringify(u)); if(v.interventie) v.interventie=JSON.parse(JSON.stringify(__ecouS)); '
             'return __D(Object.assign({faza_nume:__FAZE[s.faza],mod:"manual",mod_program:null,comanda_citita_ts:ts},s),v) }; ')
# clicul pe direcția cerută, după numărul fazei (data-faza): DIRECTIE_FAZA, aceeași în comanda rejucată pe controler
# (tests/test_capturi_prezentare.py, TestComandaManualaDinDacia) și în comanda trimisă de pagină (tests/test_dispecerat.py, TestDemonstratiaM4)
DIRECTIE_FAZA = 0
DIRECTIE_CLIC = f'[...document.querySelectorAll("[data-faza]")].find(b=>b.dataset.faza=="{DIRECTIE_FAZA}").click(); '


def _stare_manual(sim: dict, urm: dict, ts: str) -> str:
    d = lambda x: json.dumps(x, ensure_ascii=False, separators=(",", ":"))
    return f'__st(null,__M({d(sim)},{d(urm)},{ts})); await actualizeaza(); '


def comanda_manuala() -> str:
    """Codul pasului m4_5, după m4_4 (confirmarea preluării, deschisă pe starea de la 601): „Da”, starea de după
    citirea preluării, clicul pe „Verde pe Magheru și Lascăr Catargiu” (direcția fără „● acum”), apoi stările
    geamănului până la verdele cerut și o secundă după el."""
    return (MANUAL_JS + '$("da").click(); await new Promise(r=>setTimeout(r,20)); const __tsP=__ultimTs; ' +
            "".join(_stare_manual(s, u, "__tsP") for s, u in MANUAL["preluare"]) +
            DIRECTIE_CLIC + 'await new Promise(r=>setTimeout(r,20)); const __tsD=__ultimTs; ' +
            "".join(_stare_manual(s, u, "__tsD") for s, u in MANUAL["directie"]))


# Saltul la un sfert, pe starea de la EFECT_T: „Detalii” se deschid, clicul cade pe bara sfertului ales (__SALTC.inceput, ținta lui din
# #banda-sferturi), iar timestamp-ul din răspunsul serverului simulat rămâne în window.__saltTs, de unde îl iau ecoul și cererea din __D.
# Dacă pagina n-a trimis saltul (o singură cerere nouă, cu sfertul ales), ori dacă sfertul lipsește (__SALTC null, vezi `pagina`), scriptul
# stării se oprește: pașii de după nu primesc cererea unui salt care n-a plecat.
DETALII = '$("b-detalii").click(); '
SALT_CLIC = (DETALII + 'await new Promise(r=>setTimeout(r,60)); '
             'if(!__SALTC) throw new Error("capturi: sfertul saltului lipsește (config/redare_zi.json › sfert_demonstratie)"); '
             '{ const n=__posts.length; '
             'document.querySelector(`#banda-sferturi [data-inceput="${__SALTC.inceput}"]`).click(); await new Promise(r=>setTimeout(r,60)); '
             'if(__posts.length!==n+1||__posts[n].inceput!==__SALTC.inceput) throw new Error("capturi: saltul nu a plecat") } '
             'window.__saltTs=__ultimTs; ')
# prima stare de după salt (589), fără nicio intervenție: ca starea de bază, cu o secundă mai târziu (Dacia peste 40 s), cu ecoul aplicat
SALT_ECOU = '__st(null,__D({"timp_sim":589,"verde_s":37,"citire_peste_s":1,"pana_la_faza_s":[0,12,6,12,12]},__U(1,40))); await actualizeaza(); '
# Pașii demonstrației, pe ecranul de acum, înlănțuiți ca pe viu: pașii 3–7 pornesc din saltul pasului 2 („Detalii” se închid după el),
# iar fiecare dintre pașii 4–7, din cel dinainte. În toți, camera e în starea „arhivă” (fotografia publicată); niciun pas nu apasă
# „În direct”: playerul camerei nu se fotografiază niciodată. Ce se vede (PASI_DEMONSTRATIE: numărul pasului, eticheta lui, capturile):
#   1. pornirea: „Planul observat”, verdele Daciei peste ≈41 s, cu „Amână” și „Schimbă acum”; subsolul, sfertul ceasului (08:00–08:15);
#   2. „Detalii” deschise: banda cu țintele sferturilor, „acum” pe sfertul ceasului, îndemnul (m5_2_detalii); apoi clicul pe bara sfertului
#      ales și ecoul: „Aplicat la …: cererea sfertului 09:00–09:15.”, „acum” pe el, tabelul și subsolul lui (m5_2_salt);
#   3. „Amână cu 15 s”: verdele Daciei, cu 15 s mai târziu; în locul butonului folosit, „Nu se mai poate amâna”;
#   4. din pasul 3, „Schimbă acum”: verdele Daciei a venit, „Aplicat la …: „Schimbă acum”, cu 29 s mai devreme
#      decât în plan.” (față de verdele planului, cel anunțat în pasul 1, nu față de cel amânat);
#   5. din pasul 4, „Comandă manuală”: confirmarea „Rămâne faza de acum” (Dacia), cu schema pe Dacia;
#   6. din pasul 5, „Da”, apoi se apasă direcția fără „● acum”, „Verde pe Magheru și Lascăr Catargiu”: pașii schimbării, până la
#      „Aplicat la …: Verde pe Magheru și Lascăr Catargiu.”, cu „Revino la „Planul observat”” în panou;
#   7. din pasul 6, „Revino la „Planul observat””: confirmarea predării, sub rândul „Aplicat la …” al direcției.
# În afara listei, capturi auxiliare din starea de bază, pe sfertul ceasului: camera ascunsă (oblonul) și „Detalii” deschise.
_SALT = DEMO_BAZA + SALT_CLIC + DETALII            # pașii 3–7: saltul pasului 2, apoi „Detalii” se închid
_M4_3 = _SALT + efect("schimba")
_M4_4 = _M4_3 + '$("b-alege").click(); '
_M4_5 = _M4_4 + comanda_manuala()
DEMONSTRATIE = {
    "m4_1_pornire": DEMO_BAZA,
    "m5_2_detalii": DEMO_BAZA + DETALII,
    "m5_2_salt": DEMO_BAZA + SALT_CLIC + SALT_ECOU,
    "m4_2_amana": _SALT + efect("amana"),
    "m4_3_schimba": _M4_3,
    "m4_4_manual_confirmare": _M4_4,
    "m4_5_manual_directie": _M4_5,
    "m4_6_revenire": _M4_5 + '$("revino").click(); ',
    "m4_7_camera_ascunsa": DEMO_BAZA + '$("cam-ascunde").click(); ',
    "m4_8_detalii": DEMO_BAZA + DETALII,
}
# Lista unică a pașilor (prezentarea, P8): (numărul, eticheta, capturile lui, în ordinea din DEMONSTRATIE); capturile auxiliare nu intră.
PASI_DEMONSTRATIE = (
    (1, "Prima vedere", ("m4_1_pornire",)),
    (2, "Cererea unui sfert", ("m5_2_detalii", "m5_2_salt")),
    (3, "„Amână cu 15 s”", ("m4_2_amana",)),
    (4, "„Schimbă acum”", ("m4_3_schimba",)),
    (5, "„Comandă manuală”, cu confirmare", ("m4_4_manual_confirmare",)),
    (6, "O direcție aleasă", ("m4_5_manual_directie",)),
    (7, "Revenirea la „Planul observat”", ("m4_6_revenire",)),
)
# cutiile din stari.json (px CSS, [stânga, sus, lățime, înălțime]), pentru decupajul lupelor prezentării: în pașii saltului
CUTII = ("#p-deb", "#banda-loc", "#deb-nota")
CUTII_PASI = ("m5_2_detalii", "m5_2_salt")
CUTII_JS = (' try{ const e=parent.document.createElement("pre"); e.id="__cutii"; e.hidden=true; parent.document.body.appendChild(e); '
            f'const f=()=>{{ const o={{}}; for(const q of {json.dumps(list(CUTII))}){{ const x=document.querySelector(q), r=x&&x.getClientRects().length?x.getBoundingClientRect():null; '
            'o[q]=r?[r.left,r.top,r.width,r.height].map(v=>Math.round(v*10)/10):null } e.textContent=JSON.stringify(o) }; f(); setInterval(f,200) }catch(_){} ')
RETRASA_CAMERA = ("--camera s-a retras: din M5, „Detalii” arată cererea folosită în simulare (cheia cerere a stării), "
                  "nu starea camerei.")


# fără ceas dat, cererea capturii e cea de la această oră (ca la prezentarea M5, --ceas "2026-12-06 08:10:00"), nu cea a ceasului
# calculatorului: altfel aceleași teste ar da altă pagină dimineața (de la 08:30, cifre de patru cifre) decât seara
ORA_FARA_CEAS = (8, 10)


def cerere_capturii(ceas: float | None = None) -> dict:
    """Cheia `cerere` a geamănului de acum, pentru capturi: sfertul zilei redate (config/redare_zi.json și tabelul publicat) în care cade
    ceasul capturii (`ceas`, secunde de la 1970; fără el, ORA_FARA_CEAS), cu aceleași funcții ca live_twin: ora din fereastră, altfel
    începutul ei (`secunda_de_pornire`, fără --ora-zilei), banda ferestrei cu profilul de referință din config/demand_v2.json, apoi
    `stare_zi`; la un sfert lipsă, profilul de referință cu motivul „sfert lipsă”, ca live_twin.cererea_secundei."""
    redare = CZ.incarca()
    clipa = datetime(2026, 12, 6, *ORA_FARA_CEAS) if ceas is None else datetime.fromtimestamp(ceas)
    secunda = CZ.secunda_de_pornire(redare.fereastra, None, clipa)
    ref = load_json("demand_v2.json")["profil_referinta"]
    banda_f = CZ.banda(redare.tabel, redare.fereastra, sum(ref["intrari_veh_h"].values()))
    sfert = CZ.cerere_sfert(redare.tabel, secunda / 60)
    if sfert is not None:
        return CZ.stare_zi(redare, sfert, secunda, banda_f)
    from romana.bridge.live_twin import turning_ratios            # doar aici: live_twin aduce și modulele controlului
    intrari = {k: float(v) for k, v in ref["intrari_veh_h"].items()}
    return CZ.stare_profil(intrari, turning_ratios(load_json("demand_v2.json"), {}), float(ref.get("pietoni_h", 0)), "sfert lipsă",
                           redare, secunda, banda_f)


def _redare_si_banda() -> tuple:
    redare = CZ.incarca()
    ref = load_json("demand_v2.json")["profil_referinta"]
    return redare, CZ.banda(redare.tabel, redare.fereastra, sum(ref["intrari_veh_h"].values()))


def sfert_demonstratie() -> str:
    """Sfertul ales pentru saltul din demonstrație („HH:MM”): cheia `sfert_demonstratie` din config/redare_zi.json, dacă e; altfel
    sfertul din fereastra redării cu cererea cea mai mare (suma intrărilor, din banda ferestrei; la egalitate, cel dintâi). Pe 8.11.2026,
    amândouă dau „09:00”. ValueError dacă sfertul din config nu e un sfert cu numărători al ferestrei."""
    redare, banda_f = _redare_si_banda()
    cu_numere = [q for q in banda_f["sferturi"] if q["veh_h"] is not None]
    ales = load_json("redare_zi.json").get("sfert_demonstratie")
    if ales is None:
        return max(cu_numere, key=lambda q: q["veh_h"])["inceput"]       # max() ia primul dintre cei egali
    if ales not in [q["inceput"] for q in cu_numere]:
        raise ValueError(f"config/redare_zi.json › sfert_demonstratie = {ales!r}: nu e un sfert cu numărători al ferestrei redate")
    return ales


def cerere_saltului(ceas: float | None = None) -> dict:
    """Cheia `cerere` a geamănului în prima secundă după saltul din demonstrație: sfertul `sfert_demonstratie()`, de la începutul lui
    (`ora` = „HH:MM:00”), cu banda ferestrei, ca `cerere_capturii`. Dacă sfertul ceasului capturii (`ceas`) e chiar el, saltul merge la
    primul sfert cu numărători al ferestrei (ținta sfertului de acum e dezactivată pe pagină)."""
    redare, banda_f = _redare_si_banda()
    ales = sfert_demonstratie()
    if ales == cerere_capturii(ceas).get("inceput"):
        ales = next(q["inceput"] for q in banda_f["sferturi"] if q["veh_h"] is not None)
    secunda = CZ.minut(ales) * 60
    return CZ.stare_zi(redare, CZ.cerere_sfert(redare.tabel, secunda / 60), secunda, banda_f)


# numele stării → lățimea ferestrei, dacă nu e cea implicită
ECRANE = {"telefon_normal": (375, "normal"), "telefon_confirmare": (375, "confirmare"), "tableta_normal": (768, "normal")}
# figura din documentație (§ 8): pagina de acum arată fotografia de arhivă; figura o ascunde, ca figurile din `docs/` să nu conțină imagini ale
# camerei. Pe pagina de acum (#cadru într-un .cam-vedere), eticheta acoperă locul imaginii, fără să-i schimbe mărimea ori felul de așezare; pe m1 și
# m2 (fără .cam-vedere), ca până acum: fără imaginea camerei și fără indicatorii ei, care aici ar fi inventați.
FIGURA = ('const c=document.getElementById("cadru"); if(c){ c.style.visibility="hidden"; const r=c.parentElement; '
          'if(r.classList.contains("cam-vedere")) r.insertAdjacentHTML("beforeend",\'<span style="position:absolute;inset:0;display:flex;'
          'align-items:center;justify-content:center;background:#d9dcd8;color:#4a5560">imaginea camerei: nu apare în figură</span>\'); else { '
          'r.style.cssText+=";background:#d9dcd8;display:flex;align-items:center;justify-content:center;min-height:300px"; '
          'r.insertAdjacentHTML("afterbegin",\'<span style="position:absolute;color:#4a5560">imaginea camerei: nu apare în figură</span>\'); } }')


# Ceasul paginii, fixat (cu --prezentare, --demonstratie ori --figura pe pagina de acum): Date.now() și new Date() fără argumente dau clipa %CEAS%
# (ms de la 1970), aceeași pentru toate stările unei rulări și pentru amândouă trecerile lui Chrome, ca imaginea și textul unei stări să poarte
# aceleași ore, iar cele două versiuni ale paginii, același ceas. Datele făcute din ceva (new Date(ms), Date.parse) rămân cum sunt, iar setTimeout
# merge mai departe: prin stări, timpul trece doar cu __muta (--prezentare) ori cu __D din DEMO_BAZA (--demonstratie, --figura), care mută
# Date.now() după timp_sim; new Date() fără argumente rămâne la %CEAS% (pagina de acum nu-l folosește). E o funcție, nu o clasă: o clasă chemată
# fără new, ca Date(), ar arunca TypeError și ar opri scriptul stării; așa, Date() dă textul aceleiași clipe.
CEAS_FIX = ("<script>{ const __T0=%CEAS%, __D=Date; "
            "const F=function(...a){ if(!new.target) return new __D(__T0).toString(); return a.length?new __D(...a):new __D(__T0) }; "
            "F.prototype=__D.prototype; F.now=()=>__T0; F.parse=__D.parse; F.UTC=__D.UTC; window.Date=F; }</script>")
FORMAT_CEAS = "%Y-%m-%d %H:%M:%S"
# Focusul ca după un clic de maus (doar cu --prezentare, --demonstratie ori --figura, pe pagina de acum): capturile apasă butoanele cu .click()
# din script, fără maus, iar Chrome arată atunci focusul mutat de pagină (pe „Arată”, pe rândul rezultatului) ca la tastatură (:focus-visible),
# cu chenar. Omul apasă cu mausul, iar după un clic de maus aceste elemente n-au chenar: fotografia se face cu focusul scos. Excepția e
# confirmarea (#confirm): pagina îi dă focusul la deschidere, iar chenarul ei e pe :focus (.confirm:focus), deci omul îl vede și după un clic
# de maus; ea își păstrează focusul și chenarul, ca pe viu. Pagina nu ascultă pierderea focusului (nici
# focusout, blur ori :focus-within), iar textul ei nu depinde de focus: starea capturată rămâne aceeași. Focusul se scoate după starea
# pregătită și după cele 300 ms de așezare, înaintea fotografiei.
FARA_FOCUS = 'document.activeElement&&document.activeElement.id!=="confirm"&&document.activeElement.blur(); '


def fazele() -> list[str]:
    return [f["nume"] for f in json.loads((CONFIG_DIR / "network.json").read_text(encoding="utf-8"))["romana_faze"]]


def citeste_ceasul(text: str) -> float:
    """Clipa dată cu --ceas, „AAAA-LL-ZZ HH:MM:SS”, ora locală, în secunde de la 1970."""
    try:
        return datetime.strptime(text.strip(), FORMAT_CEAS).timestamp()
    except (ValueError, OverflowError, OSError):
        raise SystemExit(f"--ceas se dă ca „AAAA-LL-ZZ HH:MM:SS” (ora locală), nu „{text}”.") from None


def pagina(sursa: str, cod_stare: str, ceas: float | None = None, fara_focus: bool = False) -> str:
    """Pagina reală, cu cererile simulate, fonturile locale, fotografia în locul fluxului și starea pregătită după încărcare.
    Cu `ceas` (secunde de la 1970), ceasul paginii e fixat la acea clipă (CEAS_FIX); fără el, pagina are ceasul lui Chrome, ca până acum.
    Cu `fara_focus`, după starea pregătită focusul rămâne doar pe confirmare, dacă ea îl are (FARA_FOCUS); fără el, scriptul stării rămâne cum era."""
    fonturi = (STATIC / "fonturi" / "fonturi.css").as_uri()
    foto = "data:image/jpeg;base64," + base64.b64encode(FOTOGRAFIE.read_bytes()).decode("ascii")
    js = lambda x: json.dumps(x, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")     # fără „</script>”
    try:
        saltc = cerere_saltului(ceas)
    except ValueError:             # un sfert_demonstratie greșit în config: cad doar pașii saltului (SALT_CLIC), nu și celelalte capturi
        saltc = None
    simulari = (SIMULARI.replace("%FAZE%", json.dumps(fazele(), ensure_ascii=False)).replace("%CERERE%", js(cerere_capturii(ceas)))
                .replace("%SALTC%", js(saltc)))
    if ceas is not None:
        simulari = CEAS_FIX.replace("%CEAS%", str(round(ceas * 1000))) + simulari
    if "<script>\nconst NUME=" not in sursa:
        raise SystemExit("Pagina nu mai are punctul de injectare `const NUME=`: actualizați capturi.py.")
    p = sursa.replace("<script>\nconst NUME=", simulari + "<script>\nconst NUME=", 1)
    p = RE_FONTURI.sub(f'<link href="{fonturi}" rel="stylesheet">', p)
    # pagina de acum: fotografia de arhivă din fișierul ei (într-o pagină file://, adresa /static/… ar duce la rădăcina discului)
    p = p.replace('src="/static/imagini/camera_arhiva.jpg"', f'src="{ARHIVA.as_uri()}"')
    p = p.replace('"/api/video"', json.dumps(foto))                   # m1 și m2: fluxul camerei, înlocuit de fotografie
    # pagina de acum: orice clic pe „În direct” dintr-o captură ori dintr-un test încarcă about:blank, nu playerul din rețea
    camera = 'CAM_ADRESA="about:blank"; ' if "let CAM_ADRESA=" in sursa else ""
    final = ("<script>(async()=>{ " + camera + "await document.fonts.ready; await actualizeaza(); " + cod_stare +
             ' await new Promise(r=>setTimeout(r,300)); ' + (FARA_FOCUS if fara_focus else "") + 'document.title="gata"; })();</script>')
    return p.replace("</body>", final + "</body>", 1)


# textul vizibil al paginii, ținut la zi într-un element ascuns al ramei, de unde îl ia a doua trecere a lui Chrome (--dump-dom)
TEXT_VIZIBIL = (' try{ const e=parent.document.createElement("pre"); e.id="__text"; e.hidden=true; parent.document.body.appendChild(e); '
                'const f=()=>{ e.textContent=document.body.innerText }; f(); setInterval(f,200) }catch(_){} ')


def randeaza(sursa: str, cod_stare: str, cale: Path, latime: int = 1366, inaltime: int = 1500, profil: Path | None = None,
             text: Path | None = None, ceas: float | None = None, scara: int = 1, fara_focus: bool = False) -> bool:
    """O captură PNG cu Chrome fără fereastră, la prioritate scăzută, ca să nu încurce colectarea. Pagina stă într-o ramă de lățimea cerută:
    fereastra fără cadru are cel puțin 500 px, deci sub această lățime pagina s-ar așeza la 500 px, iar captura ar tăia-o.
    Cu `text`, o a doua trecere scrie acolo textul vizibil al aceleiași stări: verificarea frazelor nu poate citi textul din imagini.
    Cu `ceas`, pagina are ceasul fixat (vezi `pagina`), același în amândouă trecerile. `scara` 2 ori 3: captura iese de atâtea ori mai mare,
    cu același așezat al paginii (Chrome desenează fiecare pixel al paginii pe 2×2 ori 3×3 pixeli ai imaginii). Cu `fara_focus`, fotografia
    (și textul) se fac cu focusul ca după un clic de maus: niciun element în focus, în afara confirmării deschise, cu chenarul ei (FARA_FOCUS)."""
    cale = cale.resolve()            # Chrome se blochează cu un dosar de profil dat relativ
    temp = cale.with_suffix(".html")
    if text is not None:
        cod_stare += TEXT_VIZIBIL
    rama = f"<!doctype html><meta charset='utf-8'><style>body{{margin:0}}iframe{{border:0;display:block}}</style><iframe width='{latime}' height='{inaltime}' srcdoc=\"{html.escape(pagina(sursa, cod_stare, ceas, fara_focus), quote=True)}\"></iframe>"
    temp.write_text(rama, encoding="utf-8")
    # fără cererile de fundal ale lui Chrome (actualizări de componente și altele): captura nu iese în rețea și nu se lungește din cauza lor;
    # în plus, fără proxy și cu orice nume de gazdă nerezolvat, ca nicio cerere a paginii să nu plece din calculator (file: și data: merg)
    cmd = [CHROME, "--headless=new", "--disable-gpu", f"--user-data-dir={profil or cale.parent / 'profil'}", "--hide-scrollbars", "--no-first-run",
           "--no-default-browser-check", "--disable-background-networking", "--disable-component-update", "--allow-file-access-from-files",
           "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND",
           "--virtual-time-budget=6000", f"--window-size={max(latime, 500)},{inaltime}"]
    if scara != 1:
        cmd.append(f"--force-device-scale-factor={scara}")
    incet = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
    subprocess.run(cmd + [f"--screenshot={cale}", temp.as_uri()], capture_output=True, timeout=120, creationflags=incet)
    if text is not None:
        text.unlink(missing_ok=True)
        dom = subprocess.run(cmd + ["--dump-dom", temp.as_uri()], capture_output=True, timeout=120, creationflags=incet).stdout.decode("utf-8", "replace")
        gasit = re.search(r'<pre id="__text"[^>]*>(.*?)</pre>', dom, re.S)
        if gasit:                    # pe Windows, ieșirea lui Chrome are deja CR LF, iar write_text ar mai pune un CR la fiecare rând
            text.write_text(html.unescape(gasit.group(1)).replace(chr(13) + chr(10), chr(10)), encoding="utf-8")
        cutii = re.search(r'<pre id="__cutii"[^>]*>(.*?)</pre>', dom, re.S)     # CUTII_JS, dacă e în codul stării
        if cutii:
            cale.with_suffix(".cutii.json").write_text(html.unescape(cutii.group(1)), encoding="utf-8")
    temp.unlink(missing_ok=True)
    return cale.exists()


def main(argv=None) -> None:
    import shutil

    import cv2

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--versiune", choices=sorted(VERSIUNI), default="curent", help="implicit, pagina de acum (curent)")
    ap.add_argument("--out", default=None, help="implicit outputs/evaluare/<versiune>; cu --prezentare, outputs/prezentare/surse_m4/capturi_<versiune>")
    ap.add_argument("--inaltime", type=int, default=1500, help="nu se folosește cu --demonstratie ori cu --figura pe pagina de acum, care au mereu 730")
    ap.add_argument("--figura", default=None, help="doar figura din documentație, în acest fișier JPEG, și nimic altceva; cu --versiune curent, "
                                                   "starea m4_1_pornire la 1536 × 730, fără fotografia camerei "
                                                   "(figura 8.1, docs/imagini/dispecerat_m5.jpg)")
    ap.add_argument("--prezentare", action="store_true", help="doar stările prezentării (PREZENTARE), fără ecranele mici")
    ap.add_argument("--demonstratie", action="store_true", help="doar pașii demonstrației (DEMONSTRATIE), la 1536 × 730, cu textul fiecărei stări")
    ap.add_argument("--ceas", default=None, help="cu --prezentare, --demonstratie ori --figura pe pagina de acum: ceasul paginii, „AAAA-LL-ZZ HH:MM:SS”; implicit, clipa pornirii. A doua versiune "
                                                 "se rulează cu ceasul celei dintâi (cheia „ceas” din stari.json)")
    ap.add_argument("--scara", type=int, choices=(1, 2, 3), default=1, help="cu --prezentare ori --demonstratie: capturi de atâtea ori mai mari, cu același așezat al paginii")
    ap.add_argument("--camera", default=None, metavar="FIȘIER.json", help="retrasă la M5: „Detalii” arată cererea folosită în simulare, "
                                                                         "nu starea camerei")
    a = ap.parse_args(argv)
    if a.camera is not None:
        raise SystemExit(RETRASA_CAMERA)
    if a.prezentare and a.demonstratie:
        raise SystemExit("--prezentare și --demonstratie nu merg împreună.")
    if a.demonstratie and a.versiune != "curent":
        raise SystemExit("--demonstratie merge doar cu --versiune curent: paginile M1 și M2 n-au „Ce urmează”.")
    ceas = None
    figura_noua = bool(a.figura) and a.versiune == "curent"     # figura 8.1: pagina de acum, la 1536 × 730, cu ceasul fixat
    if not (a.prezentare or a.demonstratie) and (a.scara != 1 or (a.ceas is not None and not figura_noua)):
        raise SystemExit("--ceas și --scara merg doar cu --prezentare ori --demonstratie (--ceas, și cu --figura pe pagina de acum): "
                         "stările evaluării rămân cum au fost.")
    if a.prezentare or a.demonstratie or figura_noua:
        if a.prezentare and a.versiune == "m1":
            raise SystemExit("Pagina M1 nu urmărește comenzile: --prezentare merge cu --versiune curent sau m2.")
        acum = time.time()
        ceas = citeste_ceasul(a.ceas) if a.ceas is not None else float(int(acum))     # o singură clipă pentru toată rularea, la secundă
        print(f"ceasul paginii: {datetime.fromtimestamp(ceas).strftime(FORMAT_CEAS)}")
    implicit = OUTPUT_DIR / "prezentare" / "surse_m4" / f"capturi_{a.versiune}" if a.prezentare else OUTPUT_DIR / "evaluare" / a.versiune
    if a.demonstratie:
        implicit = OUTPUT_DIR / "prezentare" / "surse_m4" / "demonstratie"
    dosar = Path(a.out) if a.out else implicit
    dosar.mkdir(parents=True, exist_ok=True)
    sursa = VERSIUNI[a.versiune].read_text(encoding="utf-8")
    if a.figura:
        png = dosar / "figura.png"
        if figura_noua:                  # starea m4_1_pornire, fără fotografie, cum o vede operatorul pe laptop
            ok = randeaza(sursa, DEMO_BAZA + FIGURA, png, 1536, 730, ceas=ceas, fara_focus=True)
        else:                            # m1 și m2, ca până acum
            ok = randeaza(sursa, FIGURA, png, 1366, a.inaltime)
        if not ok:
            raise SystemExit("Captura figurii n-a reușit.")
        imagine = cv2.imread(str(png))
        randuri = (imagine.astype(int) - imagine[-1, -1].astype(int)).any(axis=2).any(axis=1).nonzero()[0]     # taie fundalul gol de jos
        cv2.imwrite(a.figura, imagine[: randuri[-1] + 16], [cv2.IMWRITE_JPEG_QUALITY, 88])
        png.unlink()
        shutil.rmtree(dosar / "profil", ignore_errors=True)
        print(f"figura: {a.figura}")
        return
    if a.demonstratie:
        lista = [(n, 1536, cod, 730) for n, cod in DEMONSTRATIE.items()]
    elif a.prezentare:
        lista = [(n, 1366, cod, a.inaltime) for n, cod in PREZENTARE.items()]
    else:
        lista = [(n, 1366, cod, a.inaltime) for n, cod in STARI.items()] + [(n, w, STARI[s], 2400 if w < 500 else 1800) for n, (w, s) in ECRANE.items()]
    cutii = {}
    for nume, latime, cod, inaltime in lista:
        png = dosar / f"{nume}.png"
        png.unlink(missing_ok=True)
        if a.demonstratie and nume in CUTII_PASI:         # cutiile pentru lupe, din aceeași stare, în trecerea a doua
            cod += CUTII_JS
            png.with_suffix(".cutii.json").unlink(missing_ok=True)
        if a.prezentare or a.demonstratie:
            ok = randeaza(sursa, cod, png, latime, inaltime, text=dosar / f"{nume}.txt", ceas=ceas, scara=a.scara,
                          fara_focus=a.versiune == "curent")     # paginile vechi (m2), fotografiate ca până acum
        else:
            ok = randeaza(sursa, cod, png, latime, inaltime)
        if ok:                                   # evaluatorii primesc JPEG, mai mic; PNG-ul nu mai trebuie
            cv2.imwrite(str(dosar / f"{nume}.jpg"), cv2.imread(str(png)), [cv2.IMWRITE_JPEG_QUALITY, 88])
            png.unlink()
        f = png.with_suffix(".cutii.json")
        if a.demonstratie and nume in CUTII_PASI and f.exists():
            cutii[nume] = json.loads(f.read_text(encoding="utf-8"))
            f.unlink()
        print(f"{nume}: {'gata' if ok else 'EȘEC'}")
    shutil.rmtree(dosar / "profil", ignore_errors=True)
    rezumat = {"versiune": a.versiune, "stari": html.escape(", ".join(n for n, *_ in lista))}
    if a.prezentare or a.demonstratie:           # ceasul, în forma lui --ceas, ca a doua versiune să fie rulată cu același
        rezumat.update(ceas=datetime.fromtimestamp(ceas).strftime(FORMAT_CEAS), scara=a.scara)
    if a.demonstratie:                           # lista pașilor (prezentarea) și cutiile lupelor, în px CSS
        rezumat.update(pasi=[{"pas": n, "eticheta": e, "stari": list(s)} for n, e, s in PASI_DEMONSTRATIE], cutii=cutii)
    (dosar / "stari.json").write_text(json.dumps(rezumat, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
