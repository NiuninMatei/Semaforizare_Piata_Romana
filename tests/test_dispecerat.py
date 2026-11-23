"""Dispeceratul: serverul, cu clientul de test Flask, și pagina reală, în Chrome fără fereastră, cu cererile simulate (ca în `capturi`).

Pagina nu are alte teste, iar ea e cea pe care o vede un om, deci aici se verifică ce promite: nu arată ca proaspete date vechi, spune dacă o comandă a mers.

Rulare:  set PYTHONPATH=src && python -m unittest tests.test_dispecerat
"""
import html
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from romana.bridge import cerere_zi as CZ
from romana.bridge.live_twin import turning_ratios
from romana.common import load_json
from romana.dashboard import capturi as C


def _cereri() -> dict:
    """Cheile `cerere` ale geamănului de acum (schema din src/romana/bridge/cerere_zi.py), fixate pentru pagină, din aceleași fișiere și
    cu aceleași funcții ca geamănul: ziua redată la 08:10 (sfertul 08:00–08:15), la 08:14:59 și la 08:15:00 (marginea sfertului), la
    ultima secundă a ferestrei din config (ultimul ei sfert) și la secunda de după (reluarea: 07:00, cu ceasul redării, `ceas_redarii`); profilul de referință
    cu --trafic profil (fără zi, fără fereastră) și la un sfert lipsă (11:05, în afara ferestrei, deci fără bara „acum”)."""
    redare = CZ.incarca()
    cfg = load_json("demand_v2.json")
    ref = cfg["profil_referinta"]
    banda_f = CZ.banda(redare.tabel, redare.fereastra, sum(ref["intrari_veh_h"].values()))

    def zi(secunda: int) -> dict:
        return CZ.stare_zi(redare, CZ.cerere_sfert(redare.tabel, secunda / 60), secunda, banda_f)

    intrari = {k: float(v) for k, v in ref["intrari_veh_h"].items()}
    viraje, pietoni = turning_ratios(cfg, {}), float(ref.get("pietoni_h", 0))
    capat = redare.fereastra[1] - 1                  # ultima secundă a ferestrei din config/redare_zi.json (capătul nu intră)
    return {"zi": zi(8 * 3600 + 10 * 60), "zi_1459": zi(8 * 3600 + 14 * 60 + 59), "zi_1500": zi(8 * 3600 + 15 * 60),
            "capat": zi(CZ.ceas_redarii(0, capat, redare.fereastra)), "reluare": zi(CZ.ceas_redarii(1, capat, redare.fereastra)),
            "profil": CZ.stare_profil(intrari, viraje, pietoni, "--trafic profil"),
            "lipsa": CZ.stare_profil(intrari, viraje, pietoni, "sfert lipsă", redare, 11 * 3600 + 5 * 60, banda_f)}


CERERI = _cereri()
# fereastra redării, din config/redare_zi.json (capătul îl pune poarta): textele așteptate se compun din ea, nu se scriu de mână
_A, _B = CZ.incarca().fereastra
FER = f"{CZ._hhmm(_A)}–{CZ._hhmm(_B)}"                 # „07:00–09:30” înaintea porții
N_SFERTURI = (_B - _A) // 900
ULTIMUL = f"{CZ._hhmm(_B - 900)}–{CZ._hhmm(_B)}"
CERERI_JS = "const __CER=" + json.dumps(CERERI, ensure_ascii=False).replace("</", "<\\/") + ";\n"
NUME_BRATE = {"magheru": "Magheru", "catargiu": "Lascăr Catargiu", "dacia_est": "Dacia est", "dacia_vest": "Dacia vest",
              "mendeleev": "Mendeleev", "caderea_bastiliei": "Căderea Bastiliei"}     # în ordinea tabelului din „Detalii”


# Saltul la un sfert (borna M5): textele paginii, în „Detalii” (#deb-nota) și în „Ajutor”; geamănul de acum (__SIM_PASI) are `salt.permis`
SALT_INDEMN = "Clic pe bara unui sfert: simularea primește cererea lui."
SALT_AJUTOR = "; în „Detalii”, un clic pe o bară aplică simulării cererea acelui sfert."
SALT_GRUP = "Sferturile ferestrei: un clic aplică simulării cererea sfertului ales."
SALT_ASTEAPTA = "Se aplică cererea sfertului 09:00–09:15…"
SALT_APLICAT = "Aplicat la 08:10:00: cererea sfertului 09:00–09:15."
SALT_RESPINS = {"fereastra": "Nu s-a aplicat: sfertul nu e în fereastra redată.", "lipsa": "Nu s-a aplicat: sfertul nu are numărători.",
                **{m: "Nu s-a aplicat: simularea nu primește acum alt sfert." for m in ("profil", "oprit", "prea_veche", "ceas")}}
SALT_REFUZAT = "Nu s-a aplicat: serverul a refuzat cererea."
SALT_FARA_SERVER = "Nu s-a aplicat: serverul nu răspunde."
SALT_FARA_ECOU = "Simularea nu a răspuns."


def nr_ro(v) -> str:
    """Un număr întreg cum îl scrie pagina (`nr`, ro-RO): cu punctul miilor."""
    return f"{round(v):,}".replace(",", ".")


SCENARII = r"""
const rez={};
try{
const text=id=>$(id).textContent, vizibil=el=>!!(el.offsetWidth||el.offsetHeight||el.getClientRects().length);
const bt=m=>m=="manual"?$("b-alege"):m=="program"?$("revino"):null, mods=()=>[$("b-alege"),$("revino")];   // butonul la vedere pentru comanda cerută
const titluri=()=>[...document.querySelectorAll("#schema title")].map(t=>t.textContent);
function instantaneu(){ return {alerte:[...document.querySelectorAll(".alerta")].map(a=>a.textContent),cine:text("cine-acum"),faza:text("faza"),det:text("faza-det"),
  dezactivate:mods().filter(b=>b.disabled).map(b=>b.id),vizibile:mods().filter(b=>!b.hidden).map(b=>b.id),
  schema_veche:document.querySelector(".schema").classList.contains("vechi"),debite_vechi:$("p-deb").classList.contains("vechi"),nota:text("deb-nota"),blocat:$("blocat").hidden?null:text("blocat"),
  lumini:titluri(),sursa:text("sursa"),rezultat:text("rezultat"),rez_cls:$("rezultat").className,grafic:text("grafic-rez"),confirm:$("confirm").classList.contains("vizibil"),coada_max:text("max-coada")} }
await actualizeaza(); rez.normal=instantaneu(); rez.text_pagina=document.body.innerText; rez.text_detalii=$("detalii").textContent;   // „Detalii”, închis: nu intră în innerText
const nou=(f)=>{ const s=JSON.parse(JSON.stringify(__SIM)); f(s); return s };
__st(__CAM,nou(s=>{s.etapa="yellow";s.verde_s=12})); await actualizeaza(); rez.galben=instantaneu();
__st(__CAM,nou(s=>{s.etapa="red";s.verde_s=14;s.faza_tinta=1})); await actualizeaza(); rez.rosu=instantaneu();
__st(__CAM,nou(s=>{s.faza=2})); await actualizeaza(); rez.pietoni=instantaneu();
__st(__CAM,nou(s=>{s.model_ai=false})); await actualizeaza(); rez.fara_ai=instantaneu();
__st(__CAM,__SIM); await actualizeaza();
// B13: eticheta schemei, pentru cititorul de ecran, acordă numărul: „1 vehicul oprit”, „20 de vehicule oprite”
__st(__CAM,nou(s=>{s.coada_brate.magheru=1;s.coada_brate.dacia_vest=20})); await actualizeaza(); rez.eticheta_cozi=$("svg-schema").getAttribute("aria-label"); __st(__CAM,__SIM); await actualizeaza();
// M5: „Detalii” arată cererea folosită în simulare, din cheia `cerere` a geamănului de acum (__SIM_PASI); __SIM, geamănul mai vechi, n-o are.
// Cererile fixate (__CER, din CERERI_JS): ziua redată la 08:10, la marginea sfertului, la capătul ferestrei și la reluare; profilul (--trafic
// profil); un sfert lipsă (11:05, în afara ferestrei: fără bara „acum”)
const cuCerere=(c,o)=>Object.assign(JSON.parse(JSON.stringify(__SIM_PASI)),{cerere:JSON.parse(JSON.stringify(c))},o||{});
const bandaC=()=>{ const b=$("banda-cerere"), r=[...b.querySelectorAll("rect")], l=b.querySelector("line");
  return {ascunsa:b.hasAttribute("hidden"),bare:r.length,acum:r.findIndex(x=>x.getAttribute("fill")=="#1d5fa8"),lipsa:r.map((x,i)=>x.getAttribute("height")=="1"?i:-1).filter(i=>i>=0),
    linie:l?{y1:+l.getAttribute("y1"),y2:+l.getAttribute("y2"),x1:+l.getAttribute("x1"),x2:+l.getAttribute("x2"),dash:l.getAttribute("stroke-dasharray")}:null,
    etichete:[...b.querySelectorAll("text")].map(x=>({t:x.textContent,x:+x.getAttribute("x"),y:+x.getAttribute("y"),ancora:x.getAttribute("text-anchor")||"start",marime:x.getAttribute("font-size"),culoare:x.getAttribute("fill")})),
    bare_cutii:r.map(x=>({x:+x.getAttribute("x"),y:+x.getAttribute("y"),w:+x.getAttribute("width"),h:+x.getAttribute("height"),culoare:x.getAttribute("fill")})),
    aria:b.getAttribute("aria-label"),html:b.innerHTML} };
const detalii=()=>({titlu:text("t-deb"),sfert:text("deb-sfert"),debite:[...$("debite").querySelectorAll("tr")].map(r=>[...r.cells].map(c=>c.textContent)),
  pietoni:[...$("pietoni").querySelectorAll("tr")].map(r=>[...r.cells].map(c=>c.textContent)),pietoni_ascuns:$("t-pietoni").hidden,
  pietoni_antet:[...$("t-pietoni").querySelectorAll("th")].map(x=>x.textContent),banda:bandaC(),vechi:$("p-deb").classList.contains("vechi"),
  nesigur:$("p-deb").classList.contains("nesigur"),nota:text("deb-nota"),subsol:text("sursa-trafic"),subsol_ascuns:$("sursa-trafic").hidden,
  ajutor:text("ajutor-trafic"),eticheta:$("t-deb").getAttribute("data-eticheta"),camera:!$("deb-camera").hidden});
rez.cerere={};
for(const [k,c] of [["zi",__CER.zi],["profil",__CER.profil],["lipsa",__CER.lipsa],["capat",__CER.capat],["reluare",__CER.reluare]]){ __st(__CAM,cuCerere(c)); await actualizeaza(); rez.cerere[k]=detalii() }
const cuGol=JSON.parse(JSON.stringify(__CER.zi)); cuGol.fereastra.sferturi[2].veh_h=null; __st(__CAM,cuCerere(cuGol)); await actualizeaza(); rez.cerere.bara_lipsa=detalii();
const laCapat=JSON.parse(JSON.stringify(__CER.capat)); laCapat.fereastra.sferturi[0].veh_h=9000; __st(__CAM,cuCerere(laCapat)); await actualizeaza(); rez.cerere.inalta=detalii();   // o bară peste profil: scara o urmează
__st(__CAM,cuCerere({sursa:"zi",zi:"8.11",inceput:"8:00",sfarsit:"8:15",intrari:{magheru:1}})); await actualizeaza(); rez.cerere.stricata=detalii();
__st(__CAM,cuCerere(Object.assign(JSON.parse(JSON.stringify(__CER.zi)),{inceput:"8:00",sfarsit:"8:15"}))); await actualizeaza(); rez.cerere.ore_stricate=detalii();
for(const [k,f] of [["banda_text",q=>q.veh_h="abc"],["banda_fara_cheie",q=>delete q.veh_h],["banda_negativa",q=>q.veh_h=-5]]){
  const c=JSON.parse(JSON.stringify(__CER.zi)); f(c.fereastra.sferturi[3]); __st(__CAM,cuCerere(c)); await actualizeaza(); rez.cerere[k]=detalii() }
__st(__CAM,cuCerere(null)); await actualizeaza(); rez.cerere.nula=detalii();   // ramura istorică „camera live” a geamănului: cerere null
__st(__CAM,cuCerere(__CER.zi)); await actualizeaza(); __st(__CAM,__SIM); await actualizeaza(); rez.cerere.geaman_vechi=detalii();   // după o cerere, geamănul fără ea
__st(__CAM,cuCerere(__CER.zi),{set_date:null}); await actualizeaza(); rez.cerere.fara_set=detalii();   // subsolul vine din cerere, nu din setul de date
__st(__CAM,__SIM,{set_date:null}); await actualizeaza(); rez.cerere.fara_nimic=detalii();
// subsolul trece singur la sfertul următor: aceeași stare, cu cererea de la 08:14:59, apoi cu cea de la 08:15:00
__st(__CAM,cuCerere(__CER.zi_1459)); await actualizeaza(); const t1459=document.body.innerText.split("\n"), s1459=text("sursa-trafic");
__st(__CAM,cuCerere(__CER.zi_1500)); await actualizeaza(); const t1500=document.body.innerText.split("\n");
rez.cerere.sfert_urmator={inainte:s1459,dupa:text("sursa-trafic"),randuri:[t1459.length,t1500.length],schimbate:t1459.map((x,i)=>x!==t1500[i]?[x,t1500[i]]:null).filter(Boolean)};
// cu simularea veche ori fără legătură: ultimele valori, ca date vechi, cu vechimea lor
__st(__CAM,cuCerere(__CER.zi,{_varsta_s:40})); await actualizeaza(); rez.cerere_40=Object.assign(instantaneu(),{detalii:detalii()});
__st(__CAM,cuCerere(__CER.profil,{_varsta_s:200})); await actualizeaza(); rez.cerere_200=Object.assign(instantaneu(),{detalii:detalii()});
__st(__CAM,cuCerere(__CER.zi)); await actualizeaza(); window.__netOK=false; await actualizeaza(); rez.server_cerere=detalii(); window.__netOK=true;
__st(__CAM,__SIM); await actualizeaza();
__st(__CAM,Object.assign({},__SIM,{_varsta_s:50})); await actualizeaza(); rez.geaman_50=instantaneu();
__st(__CAM,__SIM); await actualizeaza();
window.__netOK=false; await actualizeaza(); rez.server=instantaneu(); window.__netOK=true; await actualizeaza(); rez.revenit=instantaneu();
// confirmarea: focusul nu cade pe „Confirm” și se întoarce la buton
bt("manual").focus(); bt("manual").click(); rez.dialog={text:text("confirm-text"),focus:document.activeElement.id,labelledby:$("confirm").getAttribute("aria-labelledby"),describedby:$("confirm").getAttribute("aria-describedby")};
$("nu").click(); rez.dialog.dupa_renunt=document.activeElement.id; rez.dialog.mesaj=text("rezultat");
bt("manual").focus(); bt("manual").click(); document.dispatchEvent(new KeyboardEvent("keydown",{key:"Escape"})); rez.dialog.dupa_esc=document.activeElement.id; rez.dialog.inchis_esc=!$("confirm").classList.contains("vizibil");
bt("program").click(); rez.modul_activ={mesaj:text("rezultat"),confirm:$("confirm").classList.contains("vizibil")};   // „Revino…”, ascuns sub program, apăsat din script: „conduce deja”
document.dispatchEvent(new KeyboardEvent("keydown",{key:"2"})); rez.tasta={confirm:$("confirm").classList.contains("vizibil"),text:text("confirm-text")}; $("nu").click();
// comanda eșuată
bt("manual").click(); window.__netOK=false; await $("da").onclick(); window.__netOK=true; rez.esuata=instantaneu(); rez.esuata.istoric=text("istoric-lista"); await actualizeaza();
// comanda aplicată
const n0=__posts.length; bt("manual").click(); await $("da").onclick(); rez.primita={mesaj:text("rezultat"),trimise:__posts.length-n0,corp:__posts[__posts.length-1]};
__st(__CAM,nou(s=>{s.mod="manual";s.mod_program=null})); await actualizeaza(); rez.aplicata=instantaneu(); rez.aplicata.istoric=text("istoric-lista"); rez.aplicata.revino=$("revino").hidden?null:text("revino");
// comanda primită, dar neaplicată: revenirea, cât simularea rămâne pe manual
bt("program").click(); await $("da").onclick(); cerere.la-=20000; await actualizeaza(); rez.neaplicata=instantaneu();
__st(__CAM,__SIM); await actualizeaza();   // înapoi pe program, ca „Comandă manuală” să ceară confirmare
// manual: intrarea cere confirmare, fazele obișnuite nu, cele cu risc da
bt("manual").click(); rez.manual_intrare=text("confirm-text"); await $("da").onclick(); rez.manual_corp=__posts[__posts.length-1];
__st(__CAM,nou(s=>{s.mod="manual";s.mod_program=null})); await actualizeaza(); rez.manual=instantaneu();
rez.faze={obisnuite:[...document.querySelectorAll("#faze button")].map(b=>b.textContent),risc:[...document.querySelectorAll("#faze-risc button")].map(b=>b.textContent)};
const n1=__posts.length; document.querySelector('[data-faza="1"]').click(); await new Promise(r=>setTimeout(r,10)); rez.faza_directa={trimise:__posts.length-n1,corp:__posts[__posts.length-1],confirm:$("confirm").classList.contains("vizibil")};
__st(__CAM,nou(s=>{s.mod="manual";s.mod_program=null;s.etapa="yellow";s.faza_tinta=1})); await actualizeaza(); rez.faza_trece=instantaneu();
__st(__CAM,nou(s=>{s.mod="manual";s.mod_program=null;s.faza=1;s.etapa="green";s.verde_s=3})); await actualizeaza(); rez.faza_gata=instantaneu();
document.querySelector('[data-faza="3"]').click(); rez.faza_risc={text:text("confirm-text"),confirm:$("confirm").classList.contains("vizibil")}; $("nu").click();
__st(__CAM,nou(s=>{s.mod="manual";s.mod_program=null;s.faza=1;s.etapa="green";s.verde_s=70})); await actualizeaza(); rez.verde_lung=instantaneu();
// cele găsite la a doua evaluare
bt("program").click(); rez.buton_da=text("da"); $("nu").click();   // simularea e pe manual: „Revino…” e la vedere
__st(null,cuCerere(__CER.zi)); await actualizeaza(); rez.fara_camera={vechi:$("p-deb").classList.contains("vechi"),nota:text("deb-nota"),titlu:text("t-deb")};   // fără cameră: „Detalii” arată tot cererea simulării, la zi
__st(null,__SIM); await actualizeaza();
__st(Object.assign({},__CAM,{_varsta_s:40}),__SIM); await actualizeaza(); __st(__CAM,__SIM); await actualizeaza();
__st(__CAM,nou(s=>{s.mod="manual";s.mod_program=null;s.etapa="yellow";s.faza_tinta=2})); await actualizeaza(); rez.faza_urmeaza=document.querySelector('[data-faza="2"]').className;
__st(__CAM,__SIM); await actualizeaza();
$("taste").checked=false; document.dispatchEvent(new KeyboardEvent("keydown",{key:"2"})); rez.taste_oprite=$("confirm").classList.contains("vizibil"); $("taste").checked=true;
// ajutorul
rez.ajutor_inainte=vizibil($("ajutor")); document.dispatchEvent(new KeyboardEvent("keydown",{key:"?"})); rez.ajutor=vizibil($("ajutor"));
// cazuri de margine: legătura cu serverul pierdută, apoi refăcută, și cele de după ea
__st(__CAM,cuCerere(__CER.zi)); await actualizeaza();   // vechimea din „Detalii” e a cererii primite odată cu simularea
const stilul=(el,p)=>getComputedStyle(el,p||null);
window.__netOK=false; await actualizeaza(); const inainte=text("deb-nota"); await new Promise(r=>setTimeout(r,3000));
rez.fara_legatura={inainte,dupa:text("deb-nota"),blocat:text("blocat"),faza:text("faza"),revino_blocat:$("revino").disabled}; window.__netOK=true; await actualizeaza(); rez.fara_legatura.revino_dupa=$("revino").disabled;
__st(__CAM,__SIM); await actualizeaza();
const retea=window.fetch, raspunde=(parte,raspuns)=>{ window.fetch=async(u,o)=>String(u).includes(parte)?raspuns:retea(u,o) };
raspunde("/api/state",{ok:false,status:500,json:async()=>({})}); await actualizeaza(); rez.eroare_500=instantaneu(); rez.eroare_500.tehnic=document.querySelector(".alerta details").textContent; window.fetch=retea; await actualizeaza();
raspunde("/api/command",{ok:false,status:400,json:async()=>({eroare:"mod necunoscut"})}); bt("manual").click(); await $("da").onclick(); window.fetch=retea; rez.refuzata=instantaneu(); rez.refuzata.istoric=text("istoric-lista"); rez.refuzata.urmarita=!!cerere;
bt("manual").click(); __st(__CAM,nou(s=>{s.mod="max_pressure";s.mod_program=null})); await actualizeaza(); rez.confirmare_depasita=instantaneu(); __st(__CAM,__SIM); await actualizeaza();
__st(__CAM,Object.assign({},__SIM,{_varsta_s:50})); await actualizeaza(); rez.simulare_veche=instantaneu();
Object.assign(rez.simulare_veche,{eticheta:$("svg-schema").getAttribute("aria-label"),opacitate:[".schema svg","#grafic","#faza"].map(q=>stilul(document.querySelector(q)).opacity),contur:stilul(document.querySelector(".schema")).borderTopStyle,semne:$("schema").innerHTML}); __st(__CAM,__SIM); await actualizeaza();
__st(Object.assign({},__CAM,{conectat:false}),cuCerere(__CER.zi)); await actualizeaza();   // starea camerei nu mai intră în „Detalii”
rez.reconectare={nesigur:$("p-deb").classList.contains("nesigur"),vechi:$("p-deb").classList.contains("vechi"),nota:text("deb-nota")}; __st(__CAM,__SIM); await actualizeaza();
__st(Object.assign({},__CAM,{_varsta_s:200}),Object.assign({},__SIM,{_varsta_s:50})); await actualizeaza(); rez.ambele=document.body.innerText;
await actualizeaza(); cheieAlerte=""; alerte(); rez.ambele_din_nou={text:document.body.innerText,alerte:document.querySelectorAll(".alerta").length};   // aceeași alertă, desenată din nou
__st(__CAM,__SIM); await actualizeaza();
let gata; window.fetch=async(u,o)=>{ if(String(u).includes("/api/command")) await new Promise(r=>gata=r); return retea(u,o) };
bt("manual").click(); const pe_drum=$("da").onclick(); rez.se_trimite={active:[...document.querySelectorAll("#b-alege,[data-faza],#revino")].filter(b=>!b.disabled).length,istoric:text("istoric-lista")}; gata(); await pe_drum; window.fetch=retea;
rez.se_trimite.dezactivate_dupa=[...document.querySelectorAll("#b-alege,#revino")].filter(b=>b.disabled).length;
bt("manual").click(); await $("da").onclick(); rez.inlocuita=text("istoric-lista"); cerere.la-=20000; await actualizeaza();   // o comandă nouă o înlocuiește pe cea în curs
const man=s=>{s.mod="manual";s.mod_program=null}; __st(__CAM,nou(man)); await actualizeaza();
document.querySelector('[data-faza="1"]').click(); await new Promise(r=>setTimeout(r,10)); await actualizeaza(); rez.faza_in_curs=text("rezultat");
cerere.la-=40000; await actualizeaza(); rez.faza_in_curs_40=text("rezultat"); cerere.la-=30000; await actualizeaza(); await actualizeaza();   // geamăn fără pașii publicați: termenul fix, de 65 s
rez.faza_expirata=Object.assign(instantaneu(),{istoric:text("istoric-lista"),clasa:document.querySelector('[data-faza="1"]').className});
__st(__CAM,nou(s=>{man(s);s.faza=3})); await actualizeaza(); rez.risc_3={lumini:titluri(),legenda:!$("leg-plus").hidden}; document.querySelector('[data-faza="4"]').click(); rez.risc_3.confirmare=text("confirm-text"); $("nu").click();
__st(__CAM,nou(s=>{man(s);s.faza=4})); await actualizeaza(); rez.risc_4={lumini:titluri()};
__st(__CAM,nou(man)); await actualizeaza(); rez.manual_text=$("ajutor-manual").textContent; rez.legenda_fara_risc=$("leg-plus").hidden;
__st(__CAM,__SIM); await actualizeaza();
__st(__CAM,nou(s=>{s.etapa="green";s.faza=5})); await actualizeaza(); rez.preluare=[fazaDePreluat(sim)];
__st(__CAM,nou(s=>{s.etapa="yellow";s.faza=1;s.faza_tinta=5})); await actualizeaza(); rez.preluare.push(fazaDePreluat(sim));
__st(__CAM,nou(s=>{s.etapa="yellow";s.faza=0;s.faza_tinta=1})); await actualizeaza(); rez.preluare.push(fazaDePreluat(sim));
__st(__CAM,nou(s=>{s.etapa="green";s.faza=2})); await actualizeaza(); rez.preluare.push(fazaDePreluat(sim));
// pașii publicați de geamăn (src/romana/control/pasi.py): termenul pe timp_sim, ținta reală în degajare, comanda înlocuită, simularea repornită
const cuPasi=o=>nou(s=>{ Object.assign(s,{mod:"manual",mod_program:null,pas:"verde",pas_ramas_s:null,faza_tinta:o&&o.faza!==undefined?o.faza:0,pana_la_tinta_s:0,verde_min_s:35,
  verde_max_s:90,cadenta_s:5,citire_peste_s:0,pana_la_faza_s:[0,50,44,50,50],durate_s:{galben:3,rosu:2,degajare:6},comanda_citita_ts:1000},o); s.etapa={verde:"green",degajare:"green",galben:"yellow",rosu:"red"}[s.pas] });   // etapa controlerului, ca în geamăn
const faza=i=>document.querySelector(`[data-faza="${i}"]`), clic=async i=>{ faza(i).click(); await new Promise(r=>setTimeout(r,10)) }, ultima=()=>document.querySelector("#istoric-lista li").textContent;
__st(__CAM,cuPasi({timp_sim:500,verde_s:9})); await actualizeaza(); cerere=null;
await clic(1); const ts1=__ultimTs; rez.pasi_trimis=text("rezultat");
__st(__CAM,cuPasi({timp_sim:501,verde_s:10,citire_peste_s:4,pana_la_faza_s:[0,49,43,49,49],comanda_citita_ts:ts1})); await actualizeaza();
rez.pasi_citit={rezultat:text("rezultat"),termen:cerere&&cerere.termen};
cerere.la-=40000;   // 40 s pe ceasul paginii: termenul e pe timp_sim, deci comanda e încă în termen
__st(__CAM,cuPasi({timp_sim:541,verde_s:44,pas:"degajare",pas_ramas_s:5,faza_tinta:1,pana_la_tinta_s:10,citire_peste_s:4,pana_la_faza_s:[60,10,60,60,60],comanda_citita_ts:ts1})); await actualizeaza();
rez.pasi_40={rezultat:text("rezultat"),faza:text("faza"),det:text("faza-det"),urmeaza:faza(1).className,apasat:faza(0).getAttribute("aria-pressed")};
__st(__CAM,cuPasi({timp_sim:554,verde_s:57,comanda_citita_ts:ts1})); await actualizeaza(); rez.pasi_expirat=Object.assign(instantaneu(),{istoric:ultima()});
await clic(1); const ts2=__ultimTs;
__st(__CAM,cuPasi({timp_sim:560,verde_s:63,comanda_citita_ts:ts2,pana_la_faza_s:[0,11,5,11,11]})); await actualizeaza(); rez.pasi_porneste=text("rezultat");
__st(__CAM,cuPasi({timp_sim:571,faza:1,verde_s:0,verde_min_s:10,comanda_citita_ts:ts2,pana_la_faza_s:[25,0,19,25,25]})); await actualizeaza();
rez.pasi_aplicat={rezultat:text("rezultat"),cls:$("rezultat").className,istoric:ultima()};
// în degajarea pietonilor: ținta e faza următoare, la preluare și pe butoane
__st(__CAM,cuPasi({mod:"program",mod_program:"plan_observat",timp_sim:600,faza:1,faza_tinta:0,pas:"degajare",pas_ramas_s:4,verde_s:44,pana_la_tinta_s:9})); await actualizeaza();
rez.degajare={faza:text("faza"),det:text("faza-det"),preluare:fazaDePreluat(sim)};
bt("manual").click(); rez.degajare.confirmare=text("confirm-text"); await $("da").onclick(); rez.degajare.corp=__posts[__posts.length-1];
__st(__CAM,cuPasi({timp_sim:601,faza:1,faza_tinta:0,pas:"degajare",pas_ramas_s:3,verde_s:45,comanda_citita_ts:__ultimTs})); await actualizeaza();
Object.assign(rez.degajare,{preluata:text("rezultat"),urmeaza:faza(0).className,apasat1:faza(1).getAttribute("aria-pressed")});
const n2=__posts.length; await clic(1); rez.degajare.trimise=__posts.length-n2;
const ts4=__ultimTs; window.__ultimTs=ts4+5; __st(__CAM,cuPasi({timp_sim:602,faza:1,faza_tinta:0,pas:"degajare",pas_ramas_s:2,verde_s:46,comanda_citita_ts:ts4+5})); await actualizeaza();
rez.inlocuita_alt={rezultat:text("rezultat"),ultima:ultima(),urmarita:!!cerere};
__st(__CAM,cuPasi({timp_sim:603,verde_s:0,comanda_citita_ts:ts4+5})); await actualizeaza();
await clic(1); const ts5=__ultimTs;
__st(__CAM,cuPasi({timp_sim:604,verde_s:1,comanda_citita_ts:ts5})); await actualizeaza();
__st(__CAM,cuPasi({timp_sim:3,verde_s:3,comanda_citita_ts:ts5})); await actualizeaza(); rez.repornita={rezultat:text("rezultat"),ultima:ultima()};
__st(__CAM,cuPasi({timp_sim:501,faza:1,verde_s:70,verde_min_s:10})); await actualizeaza(); rez.verde_lung_pasi=text("faza-det");
const cuScurta=o=>Object.assign(cuPasi(o),{faze:[...__FAZE,"Golirea centrului, fără pietoni"]});
__st(__CAM,cuScurta({mod:"program",timp_sim:700,faza:5,faza_nume:"Golirea centrului, fără pietoni",faza_tinta:5,verde_s:1,verde_min_s:3})); await actualizeaza(); rez.preluare_pasi=[fazaDePreluat(sim)]; rez.in_scurta=text("faza");
__st(__CAM,cuScurta({mod:"program",timp_sim:701,faza:1,faza_tinta:5,pas:"galben",pas_ramas_s:2})); await actualizeaza(); rez.preluare_pasi.push(fazaDePreluat(sim)); rez.spre_scurta={faza:text("faza"),det:text("faza-det")};
__st(__CAM,cuScurta({mod:"program",timp_sim:702,faza:1,faza_tinta:0,pas:"degajare",pas_ramas_s:5})); await actualizeaza(); rez.preluare_pasi.push(fazaDePreluat(sim));
__st(__CAM,cuScurta({mod:"program",timp_sim:703,faza:2,faza_tinta:2})); await actualizeaza(); rez.preluare_pasi.push(fazaDePreluat(sim));
// reîncărcarea, refăcută pe loc: ca la o pagină nouă, fără istoric, fără cerere și fără mod văzut
cerere=null; istoric.length=0; refacut=false; modAnterior=null; modVazut=null;
const acum_s=Date.now()/1000;
__st(__CAM,cuPasi({timp_sim:800,verde_s:20,comanda_citita_ts:acum_s-8}),{comanda:{mod:"manual",faza:1,timestamp:acum_s-8,_varsta_s:8},
  comenzi:[{mod:"program",timestamp:acum_s-200},{mod:"manual",faza:0,timestamp:acum_s-60},{mod:"manual",faza:1,timestamp:acum_s-8},{stricat:true}],ora_server:acum_s});
await actualizeaza();
rez.reincarcare={istoric:[...document.querySelectorAll("#istoric-lista li")].map(l=>l.textContent),vizibil:!$("istoric-parte").hidden,rezultat:text("rezultat"),faza:cerere?cerere.faza:null,revino:$("revino").hidden?null:text("revino")};
cerere=null; istoric.length=0; refacut=false;
__st(__CAM,cuPasi({timp_sim:900,verde_s:20}),{comanda:{mod:"manual",faza:1,timestamp:acum_s-100,_varsta_s:100},comenzi:[{mod:"manual",faza:1,timestamp:acum_s-100}],ora_server:acum_s});
await actualizeaza(); rez.reincarcare_veche={istoric:text("istoric-lista"),urmarita:!!cerere};
cerere=null; istoric.length=0; refacut=false;
__st(__CAM,cuPasi({timp_sim:950,verde_s:20}),{comanda:{mod:"manual",faza:0,timestamp:acum_s-5,_varsta_s:5}}); await actualizeaza(); rez.reincarcare_aplicata={urmarita:!!cerere};
// după revizia din 8.11: blocuri separate, fiecare de la o stare fără cerere și cu timp_sim nou; ecourile „din altă parte” rămân mai vechi decât comenzile de după ele
const urm=()=>({rezultat:text("rezultat"),cls:$("rezultat").className,urmarita:!!cerere,ultima:document.querySelector("#istoric-lista li")?.textContent??null});
window.__ultimTs=Math.max(window.__ultimTs,Date.now()/1000);
// cerută din nou în degajarea din chiar faza ei: nu „Aplicat”, ci „Întâi se încheie schimbarea…”; apoi înlocuită după citire, din altă parte
__st(__CAM,cuPasi({timp_sim:2000,faza:1,faza_tinta:1,verde_s:90,verde_min_s:10,comanda_citita_ts:__ultimTs})); await actualizeaza(); cerere=null;
__st(__CAM,cuPasi({timp_sim:2001,faza:1,faza_tinta:0,pas:"degajare",pas_ramas_s:5,verde_s:91,verde_min_s:35,pana_la_tinta_s:10,pana_la_faza_s:[10,60,54,60,60],comanda_citita_ts:__ultimTs})); await actualizeaza();
const nA=__posts.length; await clic(1); const tA=__ultimTs;
__st(__CAM,cuPasi({timp_sim:2002,faza:1,faza_tinta:0,pas:"degajare",pas_ramas_s:4,verde_s:92,verde_min_s:35,pana_la_tinta_s:9,pana_la_faza_s:[9,59,53,59,59],comanda_citita_ts:tA})); await actualizeaza();
rez.ceruta_in_degajare=Object.assign(urm(),{trimise:__posts.length-nA,citita:!!(cerere&&cerere.citita)});
__st(__CAM,cuPasi({timp_sim:2003,faza:1,faza_tinta:0,pas:"degajare",pas_ramas_s:3,verde_s:93,verde_min_s:35,pana_la_tinta_s:8,pana_la_faza_s:[8,58,52,58,58],comanda_citita_ts:tA+5})); await actualizeaza();
rez.inlocuita_dupa_citire=urm(); window.__ultimTs=Math.max(window.__ultimTs,tA+5);
// la fel, după o reîncărcare a paginii: comanda de acum 5 s, încă neaplicată, se urmărește mai departe
cerere=null; istoric.length=0; refacut=false; modAnterior=null; modVazut=null;
const aG=Date.now()/1000;
__st(__CAM,cuPasi({timp_sim:2100,faza:1,faza_tinta:0,pas:"degajare",pas_ramas_s:3,verde_s:91,verde_min_s:35,pana_la_tinta_s:8,pana_la_faza_s:[8,58,52,58,58],comanda_citita_ts:aG-5}),
  {comanda:{mod:"manual",faza:1,timestamp:aG-5,_varsta_s:5},comenzi:[{mod:"manual",faza:1,timestamp:aG-5}],ora_server:aG});
await actualizeaza(); rez.reincarcare_degajare=urm();
// simularea nu citește comanda: după 10 s, pe calea cu pași, „n-a citit”
__st(__CAM,cuPasi({timp_sim:2200,faza:0,verde_s:20,comanda_citita_ts:__ultimTs})); await actualizeaza(); cerere=null;
await clic(1); cerere.la-=11000; await actualizeaza(); rez.necitita=urm();
// anularea: altă fază cerută și citită, încă neaplicată; clicul pe faza de acum se trimite, nu e „deja activă”
__st(__CAM,cuPasi({timp_sim:2300,faza:0,verde_s:20,comanda_citita_ts:__ultimTs})); await actualizeaza(); cerere=null;
await clic(1); const tC=__ultimTs;
__st(__CAM,cuPasi({timp_sim:2301,faza:0,verde_s:21,citire_peste_s:4,pana_la_faza_s:[0,29,23,29,29],comanda_citita_ts:tC})); await actualizeaza();
const nC=__posts.length; await clic(0); rez.anulare={trimise:__posts.length-nC,corp:__posts[__posts.length-1],rezultat:text("rezultat")};
// textele pașilor, spre o fază fără intrări care rămân pe verde: următoarea decizie, galbenul și roșul
__st(__CAM,cuPasi({timp_sim:2400,faza:0,verde_s:40,comanda_citita_ts:__ultimTs})); await actualizeaza(); cerere=null;
await clic(1); const tD=__ultimTs;
__st(__CAM,cuPasi({timp_sim:2402,faza:0,verde_s:42,citire_peste_s:3,pana_la_faza_s:[0,14,8,14,14],comanda_citita_ts:tD})); await actualizeaza(); rez.pasi_decizie=text("rezultat");
__st(__CAM,cuPasi({timp_sim:2412,faza:0,faza_tinta:1,pas:"galben",pas_ramas_s:2,verde_s:52,pana_la_tinta_s:4,pana_la_faza_s:[30,4,30,30,30],comanda_citita_ts:tD})); await actualizeaza();
rez.pasi_galben={rezultat:text("rezultat"),det:text("faza-det"),lumini:titluri()};
__st(__CAM,cuPasi({timp_sim:2415,faza:0,faza_tinta:1,pas:"rosu",pas_ramas_s:1,verde_s:52,pana_la_tinta_s:1,pana_la_faza_s:[30,1,30,30,30],comanda_citita_ts:tD})); await actualizeaza();
rez.pasi_rosu={rezultat:text("rezultat"),det:text("faza-det"),lumini:titluri()};
// răspunsul serverului fără `timestamp`: comanda se recunoaște după primul ecou mai nou
__st(__CAM,cuPasi({timp_sim:2500,faza:0,verde_s:40,comanda_citita_ts:777})); await actualizeaza(); cerere=null;
const fE=window.fetch; window.fetch=async(u,o)=>{ const r=await fE(u,o); if(!String(u).includes("/api/command")) return r; const j=await r.json(); delete j.timestamp; return {ok:true,status:200,json:async()=>j} };
await clic(1); window.fetch=fE; rez.fara_ts={ts:cerere?String(cerere.ts):"fără cerere",inainte:cerere?cerere.inainte:null};
__st(__CAM,cuPasi({timp_sim:2501,faza:0,verde_s:41,comanda_citita_ts:888,pana_la_faza_s:[0,14,8,14,14]})); await actualizeaza();
Object.assign(rez.fara_ts,urm(),{citita:!!(cerere&&cerere.citita)});
// B1: o singură stare fără simulare în timpul urmăririi (serverul n-a putut citi fișierul chiar atunci) nu încheie urmărirea
__st(__CAM,cuPasi({timp_sim:2600,verde_s:9,comanda_citita_ts:__ultimTs})); await actualizeaza(); cerere=null;
await clic(1); const tB1=__ultimTs;
__st(__CAM,cuPasi({timp_sim:2601,verde_s:10,citire_peste_s:4,pana_la_faza_s:[0,49,43,49,49],comanda_citita_ts:tB1})); await actualizeaza();
cerere.la-=15000;   // 15 s pe ceasul paginii de la clic, iar verdele cerut vine abia peste ≈49 s
// o citire goală la o clipă de sosirea ultimei stări bune: starea se ține (SIM_GOL_MS), fără alertă
__st(__CAM,null); await actualizeaza(); rez.o_stare_lipsa={lipsa:urm(),alerte:document.querySelectorAll(".alerta").length};
simPrimitLa-=SIM_GOL_MS; await actualizeaza();   // citirile goale țin de cel puțin SIM_GOL_MS: simularea lipsește
// B1: fără stare, butonul rămâne cel al ultimului mod știut
rez.o_stare_lipsa.butoane={vizibile:mods().filter(b=>!b.hidden).map(b=>b.id),dezactivate:mods().filter(b=>b.disabled).map(b=>b.id)};
__st(__CAM,cuPasi({timp_sim:2603,verde_s:12,citire_peste_s:2,pana_la_faza_s:[0,47,41,47,47],comanda_citita_ts:tB1})); await actualizeaza(); rez.o_stare_lipsa.dupa=urm();
// controlul: simularea chiar s-a oprit (ultima ei stare e veche de 12 s), deci urmărirea se încheie
__st(__CAM,Object.assign(cuPasi({timp_sim:2603,verde_s:12,comanda_citita_ts:tB1}),{_varsta_s:12})); await actualizeaza(); rez.o_stare_lipsa.oprita=urm();
// B2: comanda în vigoare cere N–S, dar după verdele maxim semaforul a dat singur verde pe Dacia: clicul pe Dacia se trimite
const aB2=Date.now()/1000;
__st(__CAM,cuPasi({timp_sim:2700,faza:1,faza_tinta:1,verde_s:4,verde_min_s:10,pana_la_faza_s:[17,0,17,17,17],comanda_citita_ts:aB2-100}),{comanda:{mod:"manual",faza:0,timestamp:aB2-100,_varsta_s:100}});
await actualizeaza(); cerere=null; await actualizeaza();
rez.alternanta={urmeaza0:faza(0).className,apasat1:faza(1).getAttribute("aria-pressed")};
let nB2=__posts.length; await clic(1); Object.assign(rez.alternanta,{trimise:__posts.length-nB2,corp:__posts[__posts.length-1],rezultat:text("rezultat")});
// controlul: comanda în vigoare chiar cere Dacia, sau nu se poate citi: „deja activă”, fără trimitere
__st(__CAM,cuPasi({timp_sim:2720,faza:1,faza_tinta:1,verde_s:19,verde_min_s:10,pana_la_faza_s:[11,0,11,11,11],comanda_citita_ts:aB2-5}),{comanda:{mod:"manual",faza:1,timestamp:aB2-5,_varsta_s:5}});
await actualizeaza(); cerere=null; nB2=__posts.length; await clic(1); rez.alternanta.ceruta={rezultat:text("rezultat"),trimise:__posts.length-nB2};
__st(__CAM,cuPasi({timp_sim:2721,faza:1,faza_tinta:1,verde_s:20,verde_min_s:10,pana_la_faza_s:[10,0,10,10,10],comanda_citita_ts:aB2-5})); await actualizeaza(); cerere=null;
nB2=__posts.length; await clic(1); rez.alternanta.necitita={rezultat:text("rezultat"),trimise:__posts.length-nB2};
// B3: un răspuns /api/state mai vechi, sosit după unul mai nou, se ignoră; la fel o eroare veche, sosită după un răspuns bun
let tine=null; const eliberari=[], fB3=window.fetch;
window.fetch=async(u,o)=>{ const fel=String(u).includes("/api/state")?tine:null; if(!fel) return fB3(u,o); tine=null;
  const st=JSON.parse(JSON.stringify(window.__stare)); await new Promise(r=>eliberari.push(r)); if(fel=="eroare") throw new TypeError("Failed to fetch"); return {ok:true,status:200,json:async()=>st} };
__st(__CAM,cuPasi({timp_sim:2800,verde_s:9,comanda_citita_ts:__ultimTs})); await actualizeaza(); cerere=null;
await clic(1); const tB3=__ultimTs;
tine="lent"; const lenta=actualizeaza();          // citirea stării 2800, încă fără ecoul comenzii, rămâne pe drum
__st(__CAM,cuPasi({timp_sim:2801,verde_s:10,citire_peste_s:4,pana_la_faza_s:[0,49,43,49,49],comanda_citita_ts:tB3})); await actualizeaza();
rez.ordine={citita:!!(cerere&&cerere.citita)};
eliberari.shift()(); await lenta; Object.assign(rez.ordine,urm(),{timp_sim:sim&&sim.timp_sim});
tine="eroare"; const lenta2=actualizeaza(); await actualizeaza(); eliberari.shift()(); await lenta2;
rez.ordine.eroare_veche={legatura,alerte:document.querySelectorAll(".alerta").length};
window.fetch=fB3;
// B4: două comenzi repede, iar răspunsul celei de-a doua nu vine (oprit la 4 s): ecoul primeia nu e luat drept al celei de-a doua
__st(__CAM,cuPasi({timp_sim:2900,verde_s:40,verde_min_s:35,comanda_citita_ts:1000})); await actualizeaza(); cerere=null;
await clic(1); const tA4=__ultimTs;
const fB4=window.fetch; window.fetch=async(u,o)=>{ if(!String(u).includes("/api/command")) return fB4(u,o); window.fetch=fB4; window.__posts.push(JSON.parse(o.body));
  window.__ultimTs=Math.max(Date.now()/1000,window.__ultimTs+0.001); throw new DOMException("The user aborted a request.","AbortError") };   // a ajuns la server, dar răspunsul nu
await clic(2); const tB4=__ultimTs; rez.fara_raspuns={inainte:!!cerere&&cerere.inainte===tA4,fara_ts:!!cerere&&cerere.ts===undefined};
__st(__CAM,cuPasi({timp_sim:2901,verde_s:41,citire_peste_s:4,pana_la_faza_s:[0,10,10,10,10],comanda_citita_ts:tA4})); await actualizeaza();
rez.fara_raspuns.ecou_vechi=Object.assign(urm(),{citita:!!(cerere&&cerere.citita)});
__st(__CAM,cuPasi({timp_sim:2902,verde_s:42,citire_peste_s:3,pana_la_faza_s:[0,9,9,9,9],comanda_citita_ts:tB4})); await actualizeaza();
rez.fara_raspuns.ecou_nou=Object.assign(urm(),{pe_al_ei:!!cerere&&cerere.ts_citit===tB4});
// B5: confirmarea preluării, deschisă pe verdele N–S; planul pornește apoi schimbarea spre Dacia: confirmarea se închide, fără trimitere
const plan=o=>cuPasi(Object.assign({mod:"program",mod_program:"plan_observat"},o));
__st(__CAM,plan({timp_sim:3000,faza:0,verde_s:65})); await actualizeaza(); cerere=null;
let nB5=__posts.length; bt("manual").click(); rez.preluare_schimbata={deschisa:text("confirm-text")};
__st(__CAM,plan({timp_sim:3001,faza:0,faza_tinta:1,pas:"degajare",pas_ramas_s:5,verde_s:66,pana_la_tinta_s:10,pana_la_faza_s:[60,10,54,60,60]})); await actualizeaza();
Object.assign(rez.preluare_schimbata,{confirm:$("confirm").classList.contains("vizibil"),rezultat:text("rezultat"),cls:$("rezultat").className,trimise:__posts.length-nB5});
// „Da” al confirmării retrase nu mai trimite nimic, nici apăsat din script
await $("da").onclick(); rez.preluare_schimbata.trimise_retrasa=__posts.length-nB5;
// „Da” trimite faza arătată în confirmare, chiar dacă starea s-a schimbat între două citiri ale paginii
bt("manual").click(); rez.preluare_schimbata.a_doua=text("confirm-text");
sim=Object.assign({},sim,{faza:1,faza_tinta:0,pas:"degajare"});   // fără o citire nouă, deci fără verificarea care închide confirmarea
nB5=__posts.length; await $("da").onclick(); Object.assign(rez.preluare_schimbata,{corp:__posts[__posts.length-1],trimise_da:__posts.length-nB5});
// B6: spre o fază cu risc, intrările verzi în amândouă fazele rămân pe verde, în schemă și în texte
__st(__CAM,cuPasi({timp_sim:3100,faza:0,verde_s:40})); await actualizeaza(); cerere=null;
faza(3).click(); await $("da").onclick(); const t3=__ultimTs;
__st(__CAM,cuPasi({timp_sim:3106,faza:0,faza_tinta:3,pas:"galben",pas_ramas_s:3,verde_s:46,pana_la_tinta_s:5,pana_la_faza_s:[60,60,60,5,60],comanda_citita_ts:t3})); await actualizeaza();
rez.spre_risc={galben:{rezultat:text("rezultat"),det:text("faza-det"),lumini:titluri()}};
__st(__CAM,cuPasi({timp_sim:3109,faza:0,faza_tinta:3,pas:"rosu",pas_ramas_s:2,verde_s:46,pana_la_tinta_s:2,pana_la_faza_s:[60,60,60,2,60],comanda_citita_ts:t3})); await actualizeaza();
rez.spre_risc.rosu={rezultat:text("rezultat"),det:text("faza-det"),lumini:titluri()};
// între cele două faze cu risc rămân pe verde toate intrările
cerere=null; __st(__CAM,cuPasi({timp_sim:3120,faza:3,faza_tinta:4,pas:"rosu",pas_ramas_s:1,verde_s:20,verde_min_s:10,pana_la_tinta_s:1,pana_la_faza_s:[60,60,60,60,1]})); await actualizeaza();
rez.spre_risc.intre={det:text("faza-det"),lumini:titluri()};
// B7: numărătoarea până la schimbarea automată nu se arată cât e cerută de aici altă fază
__st(__CAM,cuPasi({timp_sim:3202,faza:0,verde_s:62,citire_peste_s:3,pana_la_faza_s:[0,14,8,14,14]})); await actualizeaza(); cerere=null; await actualizeaza();
rez.numaratoare={inainte:text("faza-det")};
await clic(1); const t7=__ultimTs;
__st(__CAM,cuPasi({timp_sim:3203,faza:0,verde_s:63,citire_peste_s:2,pana_la_faza_s:[0,13,7,13,13],comanda_citita_ts:t7})); await actualizeaza();
Object.assign(rez.numaratoare,{dupa:text("faza-det"),rezultat:text("rezultat")});
// un geamăn fără câmpurile pașilor, dar cu faza_tinta, spre o fază cu risc: textul de sub butoane spune, ca schema, cine rămâne pe verde
const faraPasi=o=>nou(s=>Object.assign(s,{mod:"manual",mod_program:null},o));
__st(__CAM,faraPasi({timp_sim:3300,faza:0,etapa:"green",verde_s:40})); await actualizeaza(); cerere=null;
faza(3).click(); await $("da").onclick();
__st(__CAM,faraPasi({timp_sim:3306,faza:0,etapa:"yellow",faza_tinta:3,verde_s:46})); await actualizeaza(); rez.fara_pasi_spre_risc={galben:text("rezultat")};
__st(__CAM,faraPasi({timp_sim:3309,faza:0,etapa:"red",faza_tinta:3,verde_s:46})); await actualizeaza(); rez.fara_pasi_spre_risc.rosu={rezultat:text("rezultat"),lumini:titluri()};
__st(__CAM,faraPasi({timp_sim:3310,faza:0,etapa:"red",verde_s:46})); await actualizeaza(); rez.fara_pasi_spre_risc.fara_tinta=text("rezultat");   // fără faza_tinta, textul de până acum
// nota cererii vechi de minute, capul tabelului pietonilor și textul rar, cerut în galbenul schimbării spre alta
cerere=null; __st(__CAM,cuCerere(__CER.zi,{_varsta_s:200})); await actualizeaza(); rez.nota_devreme=text("deb-nota");
rez.pietoni_antet=[...$("t-pietoni").querySelectorAll("th")].map(x=>x.textContent); rez.titlu_ist=text("t-ist"); __st(__CAM,__SIM); await actualizeaza();
__st(__CAM,cuPasi({timp_sim:3400,faza:0,verde_s:44,pas:"galben",pas_ramas_s:2,faza_tinta:1,pana_la_tinta_s:4,pana_la_faza_s:[60,4,60,60,60]})); await actualizeaza(); cerere=null;
await clic(2); const t8=__ultimTs;
__st(__CAM,cuPasi({timp_sim:3401,faza:0,verde_s:44,pas:"galben",pas_ramas_s:1,faza_tinta:1,pana_la_tinta_s:3,pana_la_faza_s:[60,3,50,60,60],comanda_citita_ts:t8})); await actualizeaza();
rez.rar={rezultat:text("rezultat"),urmarita:!!cerere};
const s9=cuPasi({timp_sim:3402,faza:0,verde_s:44,pas:"rosu",pas_ramas_s:2,faza_tinta:1,pana_la_faza_s:[60,2,49,60,60],comanda_citita_ts:t8}); delete s9.pana_la_tinta_s;
__st(__CAM,s9); await actualizeaza(); rez.rar.fara_tinta_s=text("rezultat");   // un geamăn fără pana_la_tinta_s: fără secunde
// întâi se încheie schimbarea spre o fază cu risc; în bandă, doar numele ei scurt (întreg, sub fază)
__st(__CAM,cuPasi({timp_sim:3500,faza:0,verde_s:44,pas:"galben",pas_ramas_s:2,faza_tinta:4,pana_la_tinta_s:4,pana_la_faza_s:[60,60,60,60,4]})); await actualizeaza(); cerere=null;
await clic(2); const t10=__ultimTs;
__st(__CAM,cuPasi({timp_sim:3501,faza:0,verde_s:44,pas:"galben",pas_ramas_s:1,faza_tinta:4,pana_la_tinta_s:3,pana_la_faza_s:[60,60,50,60,3],comanda_citita_ts:t10})); await actualizeaza();
rez.rar.risc=text("rezultat");
}catch(e){ rez.__eroare=String(e&&e.stack||e) }   // o eroare ajunge în rezultat, cu locul ei, iar ruleaza_pagina o arată
const pre=document.createElement("pre"); pre.id="rez"; pre.textContent=JSON.stringify(rez); document.body.appendChild(pre);
"""

# reîncărcarea adevărată: starea cu o comandă încă în curs e gata înaintea primei citiri a paginii
INCARCARE = r"""
const __acum=Date.now()/1000;
__st(__CAM,Object.assign(JSON.parse(JSON.stringify(__SIM)),{mod:"manual",mod_program:null,timp_sim:700,faza:0,verde_s:20,pas:"verde",pas_ramas_s:null,faza_tinta:0,
  pana_la_tinta_s:0,verde_min_s:35,verde_max_s:90,cadenta_s:5,citire_peste_s:0,pana_la_faza_s:[0,50,44,50,50],durate_s:{galben:3,rosu:2,degajare:6},comanda_citita_ts:__acum-8}),
  {comanda:{mod:"manual",faza:1,timestamp:__acum-8,_varsta_s:8},comenzi:[{mod:"program",timestamp:__acum-300},{mod:"manual",faza:0,timestamp:__acum-60},{mod:"manual",faza:1,timestamp:__acum-8}],ora_server:__acum});
"""
DUPA_INCARCARE = r"""
const rez={};
try{
const text=id=>$(id).textContent;
rez.dupa={istoric:[...document.querySelectorAll("#istoric-lista li")].map(l=>l.textContent),vizibil:!$("istoric-parte").hidden,rezultat:text("rezultat"),faza:cerere?cerere.faza:null,revino:$("revino").hidden?null:text("revino")};
window.__stare.simulare=Object.assign(JSON.parse(JSON.stringify(window.__stare.simulare)),{timp_sim:751,faza:1,faza_tinta:1,verde_s:0,verde_min_s:10,pana_la_faza_s:[25,0,19,25,25]}); await actualizeaza();
rez.aplicata={rezultat:text("rezultat"),cls:$("rezultat").className,istoric:text("istoric-lista")};
}catch(e){ rez.__eroare=String(e&&e.stack||e) }   // o eroare ajunge în rezultat, cu locul ei, iar ruleaza_pagina o arată
const pre=document.createElement("pre"); pre.id="rez"; pre.textContent=JSON.stringify(rez); document.body.appendChild(pre);
"""

# panoul comenzilor (#banda), cu un mod ales din afara ecranului („Plan de referință”, deci și „Revino la …”), la 1366 px, fără ramă: primul în
# `main`, în coloanele din dreapta schemei (schema e coloana lată, D1), nelipit, cu blocurile lui în ordine; eticheta agentului IA; duratele scrise de pagină.
PANOU = r"""
const rez={};
try{
const text=id=>$(id).textContent, asteapta=ms=>new Promise(r=>setTimeout(r,ms)), r=el=>el.getBoundingClientRect();
await actualizeaza(); await asteapta(50);
__st(__CAM,Object.assign(JSON.parse(JSON.stringify(__SIM)),{mod:"fix",mod_program:null})); await actualizeaza(); await asteapta(100);
const banda=$("banda"), sb=getComputedStyle(banda), harta=document.querySelector(".col.harta"), ID=["faza","cu-rand","cu-butoane","rezultat","cine-acum","b-alege","revino","blocat","confirm","manual"];
rez.banda={parinte:banda.parentElement.tagName,primul:banda.parentElement.firstElementChild===banda,are:ID.map(id=>banda.contains($(id))),
  ordine:[...banda.querySelectorAll("[id]")].map(e=>e.id).filter(i=>ID.includes(i)),faza_prima:banda.firstElementChild===$("faza"),
  pozitie:sb.position,rol:banda.getAttribute("role"),rol_rezultat:$("rezultat").getAttribute("role"),revino:$("revino").hidden?null:text("revino"),
  rezultat:text("rezultat"),latime:innerWidth,in_dreapta:r(banda).left>=r(harta).right,lat:r(banda).width>r(harta).width,sus:Math.round(r(banda).top),harta_sus:Math.round(r(harta).top),
  in_ecran:["rezultat","revino","cine-acum"].every(id=>$(id).getClientRects().length>0&&r($(id)).top>=0&&r($(id)).bottom<=innerHeight),   // doar ce are cutie: „Comandă manuală” e ascuns sub un mod din afară
  schema_are_faza:!!document.querySelector(".schema #faza"),
  cine:text("cine-acum"),alege_ascuns:$("b-alege").hidden};
// agentul IA: antrenat pe simularea veche
rez.agent={moduri:MODURI.ai.text}; cere("ai"); rez.agent.confirmare=text("confirm-text"); $("nu").click();
rez.durate=[75,89,90,120,3599,3600,3629,3630,7170,7199,7200,7320].map(durata);
rez.durate_jos=[0.4,59.99,89.6,3659.9,7199.9,-3].map(durata);   // și secundele cu zecimale se rotunjesc în jos
}catch(e){ rez.__eroare=String(e&&e.stack||e) }   // o eroare ajunge în rezultat, cu locul ei, iar ruleaza_pagina o arată
const pre=document.createElement("pre"); pre.id="rez"; pre.textContent=JSON.stringify(rez); document.body.appendChild(pre);
"""

# așezarea pe ecranul unui laptop, 1366×641 (în ramă): panoul comenzilor în timpul unei comenzi urmărite; după o reîncărcare, sub program,
# „Revino la „Planul observat”” rămâne ascuns, oricare ar fi comenzile din jurnal
ASEZARE = r"""
const rez={};
try{
const asteapta=ms=>new Promise(r=>setTimeout(r,ms)), r=el=>el.getBoundingClientRect(), text=id=>$(id).textContent, banda=$("banda");
const nou=f=>{ const s=JSON.parse(JSON.stringify(__SIM)); f(s); return s };
const cuPasi=o=>nou(s=>{ Object.assign(s,{mod:"manual",mod_program:null,pas:"verde",pas_ramas_s:null,faza_tinta:0,pana_la_tinta_s:0,verde_min_s:35,verde_max_s:90,cadenta_s:5,citire_peste_s:0,
  pana_la_faza_s:[0,50,44,50,50],durate_s:{galben:3,rosu:2,degajare:6},comanda_citita_ts:1000},o); s.etapa={verde:"green",degajare:"green",galben:"yellow",rosu:"red"}[s.pas] });
await actualizeaza(); await asteapta(50); rez.ecran=[innerWidth,innerHeight];
// comanda urmărită pas cu pas, cu pagina sus: banda crește o dată, la clic, apoi nu mai sare
const m=[], aria=[], masura=et=>{ window.scrollTo(0,0); m.push([et,banda.offsetHeight,Math.round(r(document.querySelector("main")).top),text("rezultat")]); aria.push([et,$("rezultat").getAttribute("aria-busy")]) };   // A5: și starea „ocupată” a zonei
__st(__CAM,cuPasi({timp_sim:500,verde_s:20})); await actualizeaza(); cerere=null;
masura("inainte");   // deja în comanda manuală, chiar înaintea clicului: creșterea de la clic e doar a clicului
document.querySelector('[data-faza="1"]').click(); masura("se_trimite"); await asteapta(20); masura("primita"); const ts=__ultimTs;
for(const [o,e] of [[{timp_sim:501,verde_s:21,citire_peste_s:4,pana_la_faza_s:[0,29,23,29,29]},"citit"],[{timp_sim:516,verde_s:36,citire_peste_s:4,pana_la_faza_s:[0,14,8,14,14]},"decizie"],
  [{timp_sim:520,verde_s:40,pas:"degajare",pas_ramas_s:5,faza_tinta:1,pana_la_tinta_s:10,pana_la_faza_s:[60,10,60,60,60]},"degajare"],
  [{timp_sim:526,verde_s:46,pas:"galben",pas_ramas_s:2,faza_tinta:1,pana_la_tinta_s:4,pana_la_faza_s:[60,4,60,60,60]},"galben"],
  [{timp_sim:529,verde_s:46,pas:"rosu",pas_ramas_s:1,faza_tinta:1,pana_la_tinta_s:1,pana_la_faza_s:[60,1,60,60,60]},"rosu"],
  [{timp_sim:531,faza:1,verde_s:0,verde_min_s:10,pana_la_faza_s:[25,0,19,25,25]},"aplicat"]]){ __st(__CAM,cuPasi(Object.assign({comanda_citita_ts:ts},o))); await actualizeaza(); masura(e) }
rez.pasi=m; rez.aria=aria;
// după o reîncărcare, sub program: istoricul arată comenzile, iar „Revino la „Planul observat”” stă ascuns (nu mai există „modul de dinainte”)
const reincarca=async(o,comenzi)=>{ cerere=null; istoric.length=0; refacut=false; modAnterior=null; modVazut=null; const t=Date.now()/1000;
  __st(__CAM,nou(s=>Object.assign(s,o)),{comenzi:comenzi.map(([mod,varsta])=>Object.assign({mod,timestamp:t-varsta},mod=="manual"?{faza:0}:{})),ora_server:t}); await actualizeaza();
  return {revino:$("revino").hidden?null:text("revino"),istoric:document.querySelectorAll("#istoric-lista li").length} };
rez.revino={ieri:await reincarca({timp_sim:500},[["manual",86460],["program",86430]]),acum_60s:await reincarca({timp_sim:500},[["manual",60],["program",30]]),
  inaintea_simularii:await reincarca({timp_sim:500},[["manual",600],["program",30]]),fara_timp_ieri:await reincarca({timp_sim:null},[["manual",86460],["program",86430]]),
  fara_timp_10min:await reincarca({timp_sim:null},[["manual",600],["program",30]])};
}catch(e){ rez.__eroare=String(e&&e.stack||e) }   // o eroare ajunge în rezultat, cu locul ei, iar ruleaza_pagina o arată
const pre=document.createElement("pre"); pre.id="rez"; pre.textContent=JSON.stringify(rez); document.body.appendChild(pre);
"""

# un ecran îngust, 700×900 (în ramă): panoul comenzilor e primul copil al lui `main` (în DOM), dar pe ecran stă sub schemă (D9) și spune cine
# conduce; după o comandă dată de jos din panou (o direcție a comenzii manuale), rezultatul și „Revino la …” se văd, fără ca pagina să sară;
# la sfârșit, „Detalii” deschise se văd în fereastră
INGUST = r"""
const rez={};
try{
const asteapta=ms=>new Promise(r=>setTimeout(r,ms)), r=el=>el.getBoundingClientRect(), text=id=>$(id).textContent, banda=$("banda");
const inEcran=el=>{ const b=r(el); return b.height>0&&b.top>=0&&b.bottom<=innerHeight }, nou=f=>{ const s=JSON.parse(JSON.stringify(__SIM)); f(s); return s };
await actualizeaza(); await asteapta(50);
rez.inainte={ecran:[innerWidth,innerHeight],pozitie:getComputedStyle(banda).position,cine:getComputedStyle($("cine-acum")).display,
  primul:document.querySelector("main").firstElementChild===banda,banda_jos:r(banda).bottom,schema_sus:r(document.querySelector(".schema")).top,
  schema_jos:r(document.querySelector(".schema")).bottom,banda_sus:r(banda).top};
// comanda manuală: o direcție obișnuită, dată de jos din panou
__st(__CAM,nou(s=>{s.mod="manual";s.mod_program=null})); await actualizeaza(); await asteapta(30);
const d=document.querySelector('[data-faza="1"]'); d.scrollIntoView({block:"nearest"}); await asteapta(20);
document.body.style.paddingBottom=innerHeight+"px"; window.scrollBy(0,24); await asteapta(20); const y0=scrollY;   // pagina derulată puțin (y0 > 0), ca o săritură spre rezultat să se vadă
d.focus(); d.click(); await asteapta(20);
rez.trimisa={y0,y:scrollY,rezultat:text("rezultat"),in_ecran:inEcran($("rezultat")),buton_in_ecran:inEcran(d),revino:$("revino").hidden?null:text("revino"),revino_in_ecran:inEcran($("revino"))};
__st(__CAM,nou(s=>{s.mod="manual";s.mod_program=null;s.faza=1;s.faza_nume=__FAZE[1]})); await actualizeaza(); await asteapta(30);
rez.aplicata={rezultat:text("rezultat"),in_ecran:inEcran($("rezultat")),buton_in_ecran:inEcran(d)};
rez.ajutor=[...$("ajutor").querySelectorAll("li")].map(li=>li.textContent).find(t=>t.includes("în panoul comenzilor"))||null;
$("b-detalii").click(); await asteapta(50); const dt=r($("detalii"));   // pe îngust, panoul „Detalii” e departe de buton: pagina îl aduce în fereastră
rez.detalii={deschis:!$("detalii").hidden,expanded:$("b-detalii").getAttribute("aria-expanded"),sus:dt.top,inaltime:dt.height,vh:innerHeight};
}catch(e){ rez.__eroare=String(e&&e.stack||e) }
const pre=document.createElement("pre"); pre.id="rez"; pre.textContent=JSON.stringify(rez); document.body.appendChild(pre);
"""

# un ecran mai înalt, 1536×1030 (în ramă), în comanda manuală: lista fazelor cu risc, deschisă, lungește panoul, iar butoanele ei se văd
# întregi în fereastră; închisă, pagina revine la starea de dinainte (se așteaptă 1,1 s după fiecare gest, ca desenarea de la fiecare secundă)
INALT = r"""
const rez={};
try{
const banda=$("banda"), d=document.querySelector(".manual details"), asteapta=ms=>new Promise(r=>setTimeout(r,ms));
const stare=()=>({h:banda.offsetHeight,sh:document.documentElement.scrollHeight,vh:innerHeight,
  risc:[...document.querySelectorAll("#faze-risc button")].map(b=>{ const q=b.getBoundingClientRect(); return q.height>0&&q.top>=0&&q.bottom<=innerHeight })});
const m=JSON.parse(JSON.stringify(__SIM)); m.mod="manual"; m.mod_program=null; __st(__CAM,m); await actualizeaza();
await asteapta(50); rez.ecran=[innerWidth,innerHeight]; rez.inchisa=stare();
d.open=true; await asteapta(1100); rez.deschisa=stare();
d.open=false; await asteapta(1100); rez.inchisa_iar=stare();
}catch(e){ rez.__eroare=String(e&&e.stack||e) }   // o eroare ajunge în rezultat, cu locul ei, iar ruleaza_pagina o arată
const pre=document.createElement("pre"); pre.id="rez"; pre.textContent=JSON.stringify(rez); document.body.appendChild(pre);
"""

# ecranele de laptop (în ramă): ciclul obișnuit al semaforului, în planul observat și în comanda manuală; la fiecare pas,
# înălțimea și locul panoului comenzilor; apoi textul rar din panou
CICLU = r"""
const rez={};
try{
const asteapta=ms=>new Promise(r=>setTimeout(r,ms)), col=$("banda"), banda=$("banda"), r=el=>el.getBoundingClientRect();
const nou=f=>{ const s=JSON.parse(JSON.stringify(__SIM)); f(s); return s };
const cuPasi=o=>nou(s=>{ Object.assign(s,{mod:"manual",mod_program:null,pas:"verde",pas_ramas_s:null,faza:1,faza_tinta:1,pana_la_tinta_s:0,verde_min_s:35,verde_max_s:90,cadenta_s:5,citire_peste_s:0,
  pana_la_faza_s:[0,50,44,50,50],durate_s:{galben:3,rosu:2,degajare:6},comanda_citita_ts:1000,debit_echilibrat_veh_h:1854,varsta_debite_s:1},o);   // debitul, ca geamănul în timp real (live_twin)
  s.etapa={verde:"green",degajare:"green",galben:"yellow",rosu:"red"}[s.pas] });
await actualizeaza(); await asteapta(50); rez.ecran=[innerWidth,innerHeight];
window.scrollTo(0,0); await asteapta(20);
const PASI=[["verde",{timp_sim:701,verde_s:23}],["degajare",{timp_sim:750,verde_s:47,pas:"degajare",pas_ramas_s:5,faza_tinta:0}],
  ["galben",{timp_sim:756,verde_s:47,pas:"galben",pas_ramas_s:2,faza_tinta:0}],["rosu",{timp_sim:759,verde_s:47,pas:"rosu",pas_ramas_s:1,faza_tinta:0}],
  ["verde_nou",{timp_sim:761,verde_s:1,faza:0,faza_tinta:0}],["verde_70",{timp_sim:830,verde_s:70,faza:0,faza_tinta:0}],
  ["degajare_spre_1",{timp_sim:852,verde_s:72,faza:0,pas:"degajare",pas_ramas_s:6}],["galben_spre_1",{timp_sim:858,verde_s:72,faza:0,pas:"galben",pas_ramas_s:3}],
  ["rosu_spre_1",{timp_sim:861,verde_s:72,faza:0,pas:"rosu",pas_ramas_s:2}],["verde_1",{timp_sim:863,verde_s:1}]];
const ciclu=async program=>{ const out=[]; for(const [pas,o] of PASI){ const s=cuPasi(o); if(program) Object.assign(s,{mod:"program",mod_program:"plan_observat"});
  __st(__CAM,s); await actualizeaza();
  out.push({pas,h:col.offsetHeight,sus:Math.round(col.getBoundingClientRect().top),det:$("faza-det").textContent}) }
  return out };
rez.program=await ciclu(true); rez.manual=await ciclu(false); rez.program_iar=await ciclu(true);
// textul rar, cerut în galbenul schimbării spre Dacia, în comanda manuală venită din planul observat (deci și cu „Revino la …” în bandă)
cerere=null; __st(__CAM,cuPasi({timp_sim:900,faza:0,verde_s:44,pas:"galben",pas_ramas_s:2,faza_tinta:1,pana_la_tinta_s:4,pana_la_faza_s:[60,4,60,60,60]})); await actualizeaza(); cerere=null;
document.querySelector('[data-faza="2"]').click(); await asteapta(20); const t=__ultimTs;
__st(__CAM,cuPasi({timp_sim:901,faza:0,verde_s:44,pas:"galben",pas_ramas_s:1,faza_tinta:1,pana_la_tinta_s:3,pana_la_faza_s:[60,3,50,60,60],comanda_citita_ts:t})); await actualizeaza();
const g=document.createRange(); g.selectNodeContents($("rezultat"));
rez.rar={text:$("rezultat").textContent,linii:new Set([...g.getClientRects()].map(x=>Math.round(x.top))).size,revino:!$("revino").hidden,banda:banda.offsetHeight};
}catch(e){ rez.__eroare=String(e&&e.stack||e) }   // o eroare ajunge în rezultat, cu locul ei, iar ruleaza_pagina o arată
const pre=document.createElement("pre"); pre.id="rez"; pre.textContent=JSON.stringify(rez); document.body.appendChild(pre);
"""

# fereastra mărită a lui Chrome pe laptopul prezentării, 1536×730 și 1536×700 (în ramă): drumul din demonstrație, fără nicio
# derulare făcută de scenariu (pagina se derulează doar singură, când mută focusul): tasta 2, „Da, preiau comanda”, „Revino la …” din panou;
# apoi butoanele și confirmarea, ca înainte: o direcție obișnuită dintr-un clic, o fază cu risc cu confirmare, Esc, întoarcerea la program.
# La faza cu risc, scenariul derulează ca omul, până la buton: confirmarea se deschide deasupra butoanelor și le coboară sub cursor, deci se
# apasă din nou în locul clicului (sus, la mijloc și jos pe buton), ca la un dublu clic. La sfârșit, același drum a doua oară, pe aceeași pagină:
# panoul ține de la prima comandă loc pentru două rânduri în #rezultat (.urmarire).
# Explicația comenzii manuale stă în Ajutor (#ajutor-manual): comanda manuală se încheie cu lista fazelor cu risc
LAPTOP = r"""
const rez={};
try{
const asteapta=ms=>new Promise(r=>setTimeout(r,ms)), text=id=>$(id).textContent, banda=$("banda"), fz=f=>document.querySelector(`[data-faza="${f}"]`);
const loc=el=>{ const b=el.getBoundingClientRect(); return {sus:b.top,jos:b.bottom} }, inainte=(a,b)=>!!(a.compareDocumentPosition(b)&Node.DOCUMENT_POSITION_FOLLOWING);
const focus=()=>{ const a=document.activeElement; return a.id||(a.dataset.mod?"mod:"+a.dataset.mod:a.dataset.faza!==undefined?"faza:"+a.dataset.faza:a.tagName) };
const stare=()=>({y:scrollY,vh:innerHeight,banda:loc(banda),faza:loc($("faza")),faze:[...document.querySelectorAll("#faze button")].map(loc),
  confirm:loc($("confirm")),da:loc($("da")),deschisa:$("confirm").classList.contains("vizibil"),risc:$("confirm").classList.contains("risc"),focus:focus(),text:text("confirm-text"),buton:text("da")});
const debit={debit_echilibrat_veh_h:1854,varsta_debite_s:1};   // ca geamănul în timp real (live_twin)
__st(__CAM,Object.assign(JSON.parse(JSON.stringify(__SIM_PASI)),debit)); await actualizeaza(); await asteapta(50); rez.ecran=[innerWidth,innerHeight];
await asteapta(1100); window.scrollTo(0,0); await asteapta(20);
const ex=$("ajutor-manual");
rez.ordine={blocat_confirm:inainte($("blocat"),$("confirm")),confirm_manual:inainte($("confirm"),$("manual")),faze_risc:inainte($("faze"),$("faze-risc")),
  manual_incheie:$("manual").lastElementChild.tagName,explicatie_in_ajutor:!!ex.closest("#ajutor"),istoric_in_detalii:!!$("istoric").closest("#detalii"),explicatie:ex.textContent,
  pagina:document.querySelector("main").textContent.includes("Alegeți direcția"),
  faza_prima:banda.firstElementChild===$("faza"),in_panou:[$("confirm"),$("manual")].map(e=>banda.contains(e))};
document.dispatchEvent(new KeyboardEvent("keydown",{key:"2"})); await asteapta(1100); rez.preluare=stare();
let n=__posts.length; $("da").click(); await asteapta(50); const ts=__ultimTs; rez.preluare.trimise=__posts.slice(n);
__st(__CAM,__pasi(Object.assign({mod:"manual",mod_program:null,timp_sim:503,verde_s:12,comanda_citita_ts:ts},debit)),{comanda:{mod:"manual",faza:0,timestamp:ts,_varsta_s:1}});
await actualizeaza(); await asteapta(1100); rez.manual=Object.assign(stare(),{rezultat:text("rezultat"),revino:$("revino").hidden?null:text("revino")});
$("revino").click(); await asteapta(1100); rez.revenire=stare();
$("nu").click(); await asteapta(50); rez.renuntat={deschisa:$("confirm").classList.contains("vizibil"),focus:focus()};
n=__posts.length; fz(1).click(); await asteapta(50); rez.directa={trimise:__posts.slice(n),deschisa:$("confirm").classList.contains("vizibil")};
document.querySelector("#manual details").open=true; await asteapta(50);   // butoanele fazelor cu risc se pot apăsa doar cu lista deschisă
const rb=fz(3), maus=()=>[fz(0),fz(1),fz(3),document.querySelector("#manual summary")].map(e=>getComputedStyle(e).pointerEvents);
rb.scrollIntoView({block:"end"}); await asteapta(50); const q=rb.getBoundingClientRect(), cx=q.left+q.width/2, puncte=[q.top+4,q.top+q.height/2,q.bottom-4];
n=__posts.length; rb.focus(); rb.click(); await asteapta(50); rez.risc=Object.assign(stare(),{trimise:__posts.length-n,derulat_de_om:scrollY,mutat:rb.getBoundingClientRect().top-q.top,maus:maus()});
// câte dintre punctele clicului cad acum, ca loc, peste un buton al direcțiilor; apoi clicul din nou, pe ce găsește mausul acolo
rez.risc.peste_directii=puncte.filter(y=>[...document.querySelectorAll("#faze button")].some(b=>{ const r=b.getBoundingClientRect(); return y>=r.top&&y<=r.bottom&&cx>=r.left&&cx<=r.right })).length;
rez.risc.sub_cursor=puncte.map(y=>{ const e=document.elementFromPoint(cx,y), b=e&&e.closest("button,summary"); if(e) e.click(); return b?(b.id||(b.dataset.faza!==undefined?"faza:"+b.dataset.faza:b.tagName)):"" });
await asteapta(50); rez.risc.dupa_clicuri={trimise:__posts.length-n,deschisa:$("confirm").classList.contains("vizibil"),risc:$("confirm").classList.contains("risc"),focus:focus()};
document.dispatchEvent(new KeyboardEvent("keydown",{key:"Escape"})); await asteapta(50); rez.risc_esc={deschisa:$("confirm").classList.contains("vizibil"),focus:focus(),trimise:__posts.length-n,maus:maus()};
$("revino").click(); await asteapta(50); rez.intoarcere_maus=maus(); n=__posts.length; $("da").click(); await asteapta(50); rez.intoarcere={trimise:__posts.slice(n),deschisa:$("confirm").classList.contains("vizibil")};
// a doua oară, pe aceeași pagină: simularea e din nou pe program, lista fazelor cu risc e închisă, pagina e sus
const ts2=__ultimTs; document.querySelector("#manual details").open=false;
__st(__CAM,Object.assign(JSON.parse(JSON.stringify(__SIM_PASI)),debit,{timp_sim:520,verde_s:29,comanda_citita_ts:ts2}),{comanda:{mod:"program",timestamp:ts2,_varsta_s:1}});
await actualizeaza(); await asteapta(1100); window.scrollTo(0,0); await asteapta(20); rez.program2={banda:loc(banda),loc_de_doua_randuri:banda.classList.contains("urmarire"),rezultat:text("rezultat"),
  rez_h:Math.round($("rezultat").getBoundingClientRect().height*10)/10,rez_min:parseFloat(getComputedStyle($("rezultat")).minHeight)};
document.dispatchEvent(new KeyboardEvent("keydown",{key:"2"})); await asteapta(1100); rez.preluare2=stare();
$("da").click(); await asteapta(50); const ts3=__ultimTs;
__st(__CAM,__pasi(Object.assign({mod:"manual",mod_program:null,timp_sim:523,verde_s:32,comanda_citita_ts:ts3},debit)),{comanda:{mod:"manual",faza:0,timestamp:ts3,_varsta_s:1}});
await actualizeaza(); await asteapta(1100); rez.manual2=Object.assign(stare(),{rezultat:text("rezultat")});
$("revino").click(); await asteapta(1100); rez.revenire2=stare(); $("nu").click(); await asteapta(50);
// dublul clic pe „Da” al întoarcerii la program, din comanda manuală (a doua oară pe aceeași pagină): confirmarea se închide, iar butoanele
// direcțiilor urcă în locul lui „Da”. Fiecare clic merge, ca la mausul adevărat, la elementul pe care îl dă `document.elementFromPoint` în
// locul lui (funcția ține seama de pointer-events), nu direct la un buton: primul, la mijlocul lui „Da”; apoi, ca al doilea clic al unui dublu
// clic, în trei locuri ale lui „Da” (sus, la mijloc, jos), la 150 ms și din nou la 450 ms (dublul clic din Windows are 500 ms); la ≈1,5 s, încă
// un clic, în primul dintre locuri care a ajuns peste o direcție: acum clicurile merg din nou
const numeEl=e=>{ const b=e&&e.closest("button,summary"); return b?(b.id||(b.dataset.faza!==undefined?"faza:"+b.dataset.faza:b.dataset.mod?"mod:"+b.dataset.mod:b.tagName)):"" };
const clicIn=(x,y)=>{ const e=document.elementFromPoint(x,y); if(e) e.click(); return numeEl(e) };
const peDirectie=(x,y)=>[...document.querySelectorAll("#faze button")].find(b=>{ const q=b.getBoundingClientRect(); return y>=q.top&&y<=q.bottom&&x>=q.left&&x<=q.right });
$("revino").click(); await asteapta(1100);
const qd=$("da").getBoundingClientRect(), dx=qd.left+qd.width/2, locuri=[qd.top+4,qd.top+qd.height/2,qd.bottom-4];
n=__posts.length; rez.dublu={deschisa:$("confirm").classList.contains("vizibil"),buton:text("da"),primul:clicIn(dx,locuri[1])};
await asteapta(150); const peste=locuri.map(y=>{ const b=peDirectie(dx,y); return b?"faza:"+b.dataset.faza:"" });
Object.assign(rez.dublu,{inchisa:!$("confirm").classList.contains("vizibil"),peste,maus:getComputedStyle($("manual")).pointerEvents,al_doilea:locuri.map(y=>clicIn(dx,y))});
await asteapta(300); rez.dublu.al_treilea=locuri.map(y=>clicIn(dx,y)); await asteapta(50); rez.dublu.trimise=__posts.slice(n);
await asteapta(1000); n=__posts.length; rez.dublu.maus_dupa=getComputedStyle($("manual")).pointerEvents;
const yd=locuri[peste.findIndex(Boolean)]; rez.dublu.dupa=yd===undefined?null:clicIn(dx,yd); await asteapta(50); rez.dublu.trimise_dupa=__posts.slice(n);
}catch(e){ rez.__eroare=String(e&&e.stack||e) }   // o eroare ajunge în rezultat, cu locul ei, iar ruleaza_pagina o arată
const pre=document.createElement("pre"); pre.id="rez"; pre.textContent=JSON.stringify(rez); document.body.appendChild(pre);
"""


def ruleaza_pagina(d: Path, pagina: str, cautare: str = "", buget_ms: int = 30000, ecran: tuple[int, int] | None = None) -> dict:
    """Pagina, în Chrome fără fereastră, cu un profil separat și fără cererile de fundal ale lui Chrome; întoarce rezultatele scenariului
    din `<pre id="rez">`. Dacă scenariul a aruncat o eroare, ea apare aici, cu locul ei, nu ca un scenariu neîncheiat.
    `cautare` se adaugă la adresa paginii (de exemplu ?a=1); același `d` înseamnă același profil, deci același localStorage.
    `ecran` (lățime, înălțime): pagina stă într-o ramă de exact atâția pixeli, ca fereastra unui laptop (1366×641). Fără ramă, fereastra
    fără cadru a lui Chrome păstrează sus o margine a ei: la 641 px, pagina ar vedea doar ≈545. În ramă, adresa paginii nu are `cautare`."""
    f = d / "pagina.html"
    latime, inaltime = 1366, 1500
    if ecran:
        if cautare:
            raise ValueError("în ramă, pagina nu are adresa ei: `cautare` nu ajunge la ea")
        latime, inaltime = ecran[0] + 40, ecran[1] + 200     # rama încape toată în fereastră
        pagina = ("<!doctype html><meta charset='utf-8'><style>body{margin:0}iframe{border:0;display:block}</style>"
                  f"<iframe id='rama' width='{ecran[0]}' height='{ecran[1]}' srcdoc=\"{html.escape(pagina, quote=True)}\"></iframe>"
                  # rezultatul scenariului, copiat din ramă în pagina de afară, pe care o scrie --dump-dom
                  "<script>const t=setInterval(()=>{ const p=document.getElementById('rama').contentDocument?.getElementById('rez'); if(!p) return;"
                  " clearInterval(t); const q=document.createElement('pre'); q.id='rez'; q.textContent=p.textContent; document.body.appendChild(q) },100)</script>")
    f.write_text(pagina, encoding="utf-8")
    cmd = [C.CHROME, "--headless=new", "--disable-gpu", f"--user-data-dir={d / 'profil'}", "--no-first-run", "--no-default-browser-check",
           "--disable-background-networking", "--disable-component-update", "--allow-file-access-from-files",
           "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND",   # nicio cerere nu iese din calculator
           f"--virtual-time-budget={buget_ms}", f"--window-size={latime},{inaltime}", "--dump-dom", f.as_uri() + cautare]
    r = subprocess.run(cmd, capture_output=True, timeout=120, creationflags=getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))   # ca să nu încurce colectarea
    m = re.search(r'<pre id="rez">(.*?)</pre>', r.stdout.decode("utf-8", "replace"), re.S)
    if not m:
        raise AssertionError("Scenariul din pagină nu s-a încheiat: " + r.stderr.decode("utf-8", "replace")[-400:])
    rez = json.loads(html.unescape(m.group(1)))
    if "__eroare" in rez:
        raise AssertionError("Scenariul din pagină a aruncat: " + rez["__eroare"])
    return rez


@unittest.skipUnless(Path(C.CHROME).exists(), "Chrome nu e instalat aici")
class TestPagina(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)      # și când scenariul eșuează în setUpClass
        cls.r = ruleaza_pagina(cls.d, C.pagina(C.VERSIUNI["curent"].read_text(encoding="utf-8"), CERERI_JS + SCENARII))

    def test_la_preluare_se_trimite_o_faza_care_se_poate_cere(self):
        self.assertEqual(self.r["preluare"], [0, 0, 1, 2])      # din etapa scurtă și spre ea: N–S; în tranziție, ținta; altfel, faza de acum

    def test_starea_normala_spune_cine_conduce(self):
        n = self.r["normal"]
        self.assertEqual(n["alerte"], [])
        self.assertIn("un calculator", n["cine"])
        self.assertEqual(n["vizibile"], ["b-alege"])
        self.assertEqual(n["dezactivate"], [])
        self.assertIn("Magheru: verde", n["lumini"])
        self.assertIn("Dacia vest: roșu", n["lumini"])
        self.assertIn("Acum: 7 vehicule", n["grafic"])

    def test_fara_agent_comanda_manuala_ramane(self):
        """Fără modelul agentului IA, ecranul nu pierde nimic: „Comandă manuală” rămâne la vedere și activă (agentul nu mai are buton aici)."""
        s = self.r["fara_ai"]
        self.assertEqual(s["vizibile"], ["b-alege"])
        self.assertEqual(s["dezactivate"], [])
        self.assertEqual(s["alerte"], [])

    def test_pagina_nu_mai_are_termenii_vechi(self):
        t = self.r["text_pagina"]
        for vechi in ("live", "dashboard", "Max-Pressure", "PPO", "models/", "5.94", "Debite", "~5"):
            self.assertNotIn(vechi, t, vechi)
            self.assertNotIn(vechi, self.r["text_detalii"], vechi)        # și în „Detalii”, închis: nu intră în innerText
        self.assertIn("doar semaforul din simulare", t)

    def test_galbenul_si_rosul_nu_arata_durata_verdelui(self):
        for k, cuvant, lumina in (("galben", "galben", "Magheru: galben"), ("rosu", "roșu pentru toți", "Magheru: roșu de degajare")):
            s = self.r[k]
            self.assertIn(cuvant, s["det"])
            self.assertNotRegex(s["det"], r"de 1[24]\s")
            self.assertIn(lumina, s["lumini"])
        self.assertIn("Se schimbă spre: Verde pe Bd. Dacia", self.r["rosu"]["faza"])

    def test_faza_de_pietoni_are_explicatie(self):
        self.assertIn("pietoni", self.r["pietoni"]["faza"])

    def test_cererea_veche_nu_pare_proaspata(self):
        """Cererea din „Detalii” vine odată cu simularea: cu simularea veche, ultimele valori se arată ca vechi, cu vechimea lor (ca #faza-det);
        cu ea la zi, fără chenar și fără notă. Nicio alertă de cameră: alerta e a simulării."""
        s = self.r["cerere_40"]
        self.assertTrue(s["debite_vechi"])
        self.assertEqual(s["detalii"]["nota"], "Ultimele valori, vechi de 40\u00a0s.")      # numărul și unitatea, nedespărțite pe rânduri
        self.assertEqual(s["detalii"]["titlu"], "Trafic din numărătorile camerei, folosit în simulare")   # titlul rămâne al cererii
        l = self.r["cerere_200"]
        self.assertTrue(l["debite_vechi"])
        self.assertEqual(l["detalii"]["nota"], "Ultimele valori, vechi de 3\u00a0min 20\u00a0s.")
        self.assertEqual(l["detalii"]["titlu"], "Trafic folosit în simulare: profil de referință")
        for x in (s, l):
            self.assertEqual(len(x["alerte"]), 1, x["alerte"])
            self.assertIn("Simularea nu mai trimite date", x["alerte"][0])
            self.assertNotIn("camer", x["alerte"][0].lower())
        z = self.r["cerere"]["zi"]
        self.assertEqual((z["vechi"], z["nesigur"], z["nota"]), (False, False, SALT_INDEMN))     # la zi: doar îndemnul saltului
        # subsolul urmează ultima stare primită, și când e veche ori legătura a căzut: tot cererea zilei, nu setul de date
        for x in (s["detalii"], self.r["server_cerere"]):
            self.assertEqual((x["subsol"], x["subsol_ascuns"]), ("Trafic: după numărătorile camerei, 8.11.2026, 08:00–08:15.", False))
        self.assertEqual(l["detalii"]["subsol"], "Trafic: profil de referință (ipoteză).")

    def test_cererea_zilei_in_detalii(self):
        """Cu ziua redată: titlul, nota sfertului, cele șase brațe în ordinea schemei (intrările și ieșirile cererii, „doar ieșire” la
        Mendeleev și Căderea Bastiliei), pietonii pe toate trecerile, subsolul și „Ajutor”-ul cu ziua și fereastra."""
        z, c = self.r["cerere"]["zi"], CERERI["zi"]
        self.assertEqual(z["titlu"], "Trafic din numărătorile camerei, folosit în simulare")
        self.assertEqual(z["sfert"], "Sfertul 08:00–08:15 din 8.11.2026, cu factorii de corecție. Simularea nu e validată față de cameră.")
        self.assertEqual(z["debite"], [[NUME_BRATE[b], "doar ieșire" if b in ("mendeleev", "caderea_bastiliei") else nr_ro(c["intrari"][b]),
                                        nr_ro(c["iesiri"][b])] for b in NUME_BRATE])
        self.assertEqual((z["pietoni"], z["pietoni_ascuns"]), ([["pe toate trecerile", nr_ro(c["pietoni_h"])]], False))
        self.assertEqual(z["pietoni_antet"], ["Pietoni în simulare", "pe oră"])
        self.assertEqual((z["subsol"], z["subsol_ascuns"]), ("Trafic: după numărătorile camerei, 8.11.2026, 08:00–08:15.", False))
        self.assertEqual(z["ajutor"], f"e cererea estimată din numărătorile camerei din 8.11.2026, fereastra {FER}, reluată; "
                                      "simularea nu e validată față de cameră" + SALT_AJUTOR)      # cu salt.permis: și saltul
        self.assertTrue(z["camera"])                                          # „Numărătorile: camera …”, doar cu ziua redată
        self.assertIsNone(z["eticheta"])                                      # eticheta „până pe …” a ieșit odată cu traficul camerei
        for nu in ("traficul real", "reproduce", "traficul de acum", "Numărări brute"):
            self.assertNotIn(nu, json.dumps(z, ensure_ascii=False))

    def test_profilul_si_sfertul_lipsa(self):
        """Profilul de referință: cu --trafic profil, fără zi și fără bandă; la un sfert lipsă al redării, tot profilul, cu banda ferestrei
        (fără „acum”: sfertul de acum nu e în ea). Titlul, nota și subsolul spun că e o ipoteză; „Ajutor”, textul static."""
        p, lipsa = self.r["cerere"]["profil"], self.r["cerere"]["lipsa"]
        ref = load_json("demand_v2.json")["profil_referinta"]
        for x in (p, lipsa):
            self.assertEqual(x["titlu"], "Trafic folosit în simulare: profil de referință")
            self.assertEqual(x["sfert"], "Profilul de referință e o ipoteză, nu o numărătoare a camerei.")
            self.assertEqual(x["subsol"], "Trafic: profil de referință (ipoteză).")
            self.assertEqual(x["ajutor"], "e un profil de referință, o ipoteză, nu o numărătoare a camerei.")
            self.assertFalse(x["camera"])                                     # cifrele profilului nu vin de la cameră
            self.assertEqual([r[1] for r in x["debite"][:4]], [nr_ro(round(ref["intrari_veh_h"][b])) for b in list(NUME_BRATE)[:4]])
            self.assertEqual(x["pietoni"], [["pe toate trecerile", nr_ro(round(ref.get("pietoni_h", 0)))]])
            self.assertFalse(x["vechi"])
        self.assertTrue(p["banda"]["ascunsa"])
        self.assertEqual((p["banda"]["bare"], p["banda"]["aria"]), (0, None))
        self.assertFalse(lipsa["banda"]["ascunsa"])
        self.assertEqual((lipsa["banda"]["bare"], lipsa["banda"]["acum"]), (N_SFERTURI, -1))
        self.assertEqual([e["t"] for e in lipsa["banda"]["etichete"]], [FER, "profilul"])
        self.assertEqual(lipsa["banda"]["aria"], f"Cererea pe sferturi de oră, {FER}: profilul de referință: {nr_ro(2060)}.")

    def test_banda_cererii(self):
        """Banda din „Detalii”: o bară pe sfertul ferestrei din config (10, pe 07:00–09:30), sfertul de acum în albastru (al cincilea, la 08:10), linia
        punctată a profilului pe toată lățimea, trei etichete de 12 unități, înăuntrul desenului de 250 × 58, și `aria-label` cu cifrele (M5:
        desenul a crescut de la 240 × 40, cu etichete de 10, ca țintele saltului să aibă cel puțin 24 × 24 px, iar literele, cel puțin 12 px)."""
        b, f = self.r["cerere"]["zi"]["banda"], CERERI["zi"]["fereastra"]
        self.assertFalse(b["ascunsa"])
        self.assertEqual((b["bare"], b["acum"], b["lipsa"]), (N_SFERTURI, 4, []))
        self.assertEqual([x["culoare"] for x in b["bare_cutii"]], ["#c9cec7"] * 4 + ["#1d5fa8"] + ["#c9cec7"] * (N_SFERTURI - 5))
        self.assertEqual(b["linie"]["dash"], "3 3")
        self.assertEqual((b["linie"]["x1"], b["linie"]["x2"], b["linie"]["y1"]), (0, 250, b["linie"]["y2"]))
        self.assertEqual([e["t"] for e in b["etichete"]], [FER, "acum", "profilul"])
        self.assertEqual({e["marime"] for e in b["etichete"]}, {"12"})
        self.assertEqual(b["etichete"][1]["culoare"], "#1d5fa8")
        acum = b["bare_cutii"][4]
        self.assertAlmostEqual(b["etichete"][1]["x"], acum["x"] + acum["w"] / 2, delta=1.01)    # „acum”, centrat deasupra barei ei
        self.assertLess(b["etichete"][1]["y"], acum["y"])
        self.assertEqual(b["aria"], f"Cererea pe sferturi de oră, {FER}: acum 08:00–08:15, {nr_ro(f['sferturi'][4]['veh_h'])} vehicule/oră; "
                                    f"profilul de referință: {nr_ro(2060)}.")
        vmax = 1.05 * max(f["profil_veh_h"], *(q["veh_h"] for q in f["sferturi"]))
        for q, x in zip(f["sferturi"], b["bare_cutii"]):
            self.assertAlmostEqual(x["y"] + x["h"], 44, delta=0.11)          # baza comună
            self.assertAlmostEqual(x["h"], 28 * q["veh_h"] / vmax, delta=0.11)   # înălțimea, după vmax
            self.assertAlmostEqual(x["w"], round(250 / N_SFERTURI - 4, 1), delta=0.01)   # 250 / n, cu 4 mai îngustă
        self.assertAlmostEqual(b["linie"]["y1"], 44 - 28 * 2060 / vmax, delta=0.11)
        for k in ("zi", "capat", "reluare", "lipsa", "bara_lipsa", "inalta"):
            for e in self.r["cerere"][k]["banda"]["etichete"]:
                self.assertTrue(12 <= e["y"] <= 55 and 0 <= e["x"] <= 250, (k, e))   # înăuntrul desenului de 250 × 58 (litere de 12)
            for x in self.r["cerere"][k]["banda"]["bare_cutii"]:
                self.assertTrue(x["y"] >= 16 - 0.11 and x["y"] + x["h"] <= 44.11 and 0 <= x["x"] and x["x"] + x["w"] <= 250, (k, x))
        for k in ("banda_text", "banda_fara_cheie", "banda_negativa"):        # un veh_h care nu e număr ≥ 0 ori null: banda se ascunde
            x = self.r["cerere"][k]["banda"]
            self.assertEqual((x["ascunsa"], x["bare"], x["aria"], x["html"]), (True, 0, None, ""), k)
            self.assertEqual(self.r["cerere"][k]["titlu"], "Trafic din numărătorile camerei, folosit în simulare", k)   # tabelul rămâne
        g = self.r["cerere"]["bara_lipsa"]["banda"]                           # un sfert fără date: doar linia de bază, gri
        self.assertEqual((g["lipsa"], g["bare_cutii"][2]["culoare"], g["bare_cutii"][2]["y"]), ([2], "#5d6873", 43))
        self.assertNotIn("NaN", json.dumps(self.r["cerere"], ensure_ascii=False))
        self.assertNotIn(chr(160), b["html"])

    def test_profilul_nu_se_scrie_peste_bare(self):
        """Eticheta „profilul” stă la capătul cu barele mai scunde (la 08:10, în stânga: 07:00 și 07:15 sunt sub profil), la dreapta când
        sfertul de acum e unul dintre primele două și la stânga când e unul dintre ultimele două; niciodată deasupra sfertului de acum, iar
        barele de sub ea nu urcă în ea (dacă trec de linie, eticheta urcă deasupra lor, cu 5, cel mult până la 12)."""
        for k, partea in (("zi", "start"), ("capat", "start"), ("reluare", "end"), ("inalta", "start")):
            b = self.r["cerere"][k]["banda"]
            (p,) = [e for e in b["etichete"] if e["t"] == "profilul"]
            self.assertEqual(p["ancora"], partea, k)
            # „profilul” are ≈43 de unități la 12: de la x spre dreapta (start) ori spre stânga (end)
            st, dr = (p["x"], p["x"] + 46) if partea == "start" else (p["x"] - 46, p["x"])
            if b["acum"] >= 0:
                acum = b["bare_cutii"][b["acum"]]
                self.assertTrue(dr <= acum["x"] or st >= acum["x"] + acum["w"], (k, p, acum))
            sub = [x for x in b["bare_cutii"] if x["x"] < dr and x["x"] + x["w"] > st]
            self.assertTrue(p["y"] == 12 or all(x["y"] >= p["y"] + 5 - 0.11 for x in sub), (k, p, sub))   # coada literelor, plus 2 liberi
            self.assertLessEqual(p["y"], b["linie"]["y1"] - 3 + 0.11, k)       # deasupra liniei profilului

    def test_reluarea_ferestrei(self):
        """La ultima secundă a ferestrei din config, ultimul sfert; o secundă mai târziu, redarea se reia de la 07:00: subsolul și bara „acum” o urmează."""
        a, b = self.r["cerere"]["capat"], self.r["cerere"]["reluare"]
        self.assertEqual(a["subsol"], f"Trafic: după numărătorile camerei, 8.11.2026, {ULTIMUL}.")
        self.assertEqual(b["subsol"], "Trafic: după numărătorile camerei, 8.11.2026, 07:00–07:15.")
        self.assertEqual((a["banda"]["acum"], b["banda"]["acum"]), (N_SFERTURI - 1, 0))
        self.assertIn("Sfertul 07:00–07:15 din 8.11.2026", b["sfert"])
        self.assertEqual(a["ajutor"], b["ajutor"])

    def test_subsolul_trece_singur_la_sfertul_urmator(self):
        """Două stări, la 08:14:59 și la 08:15:00: în textul vizibil se schimbă un singur rând, subsolul."""
        s = self.r["cerere"]["sfert_urmator"]
        self.assertEqual(s["inainte"], "Trafic: după numărătorile camerei, 8.11.2026, 08:00–08:15.")
        self.assertEqual(s["dupa"], "Trafic: după numărătorile camerei, 8.11.2026, 08:15–08:30.")
        self.assertEqual(s["randuri"][0], s["randuri"][1])
        self.assertEqual(len(s["schimbate"]), 1, s["schimbate"])
        self.assertIn(s["inainte"], s["schimbate"][0][0])
        self.assertIn(s["dupa"], s["schimbate"][0][1])

    def test_geamanul_vechi_fara_cerere(self):
        """Un geamăn fără cheia `cerere` (ori cu `cerere` null, ramura istorică „camera live”, ori cu o cerere stricată, și cu ziua bună,
        dar cu orele stricate): „Detalii” n-au ce arăta. Doar fără cheie (un geamăn mai vechi) subsolul rămâne pe setul de date închis, iar
        „Ajutor” pe textul static; cu cheia nulă ori stricată, subsolul tace, iar „Ajutor” are un text neutru (nu spune „profil”)."""
        gol = [["Nu sunt date ale simulării de arătat aici."]]
        for k in ("geaman_vechi", "nula", "stricata", "ore_stricate", "fara_nimic"):
            x = self.r["cerere"][k]
            self.assertEqual((x["titlu"], x["sfert"], x["debite"], x["pietoni"], x["pietoni_ascuns"]),
                             ("Trafic folosit în simulare", "", gol, [], True), k)
            self.assertTrue(x["banda"]["ascunsa"], k)
            self.assertEqual((x["vechi"], x["nota"], x["camera"]), (False, "", False), k)
        for k in ("geaman_vechi", "fara_nimic"):
            self.assertEqual(self.r["cerere"][k]["ajutor"], "e un profil de referință, o ipoteză, nu o numărătoare a camerei.", k)
        x = self.r["cerere"]["geaman_vechi"]
        self.assertEqual((x["subsol"], x["subsol_ascuns"]), ("Trafic: profil de referință (ipoteză).", False))
        for k in ("nula", "stricata", "ore_stricate"):
            x = self.r["cerere"][k]
            self.assertEqual((x["subsol"], x["subsol_ascuns"]), ("", True), k)
            self.assertEqual(x["ajutor"], "vine din geamănul digital; sursa lui apare aici când geamănul o trimite.", k)
        x = self.r["cerere"]["fara_nimic"]
        self.assertEqual((x["subsol"], x["subsol_ascuns"]), ("", True))
        f = self.r["cerere"]["fara_set"]                                      # cu cererea zilei, subsolul nu mai are nevoie de set
        self.assertEqual((f["subsol"], f["subsol_ascuns"]), ("Trafic: după numărătorile camerei, 8.11.2026, 08:00–08:15.", False))

    def test_geamanul_oprit_blocheaza_comenzile(self):
        s = self.r["geaman_50"]
        self.assertIn("Simularea nu mai trimite date", s["alerte"][0])
        self.assertTrue(s["schema_veche"])
        self.assertEqual(len(s["dezactivate"]), 2)
        self.assertIn("vechi de", s["det"])
        self.assertIn("Comenzile sunt blocate", s["blocat"])
        self.assertEqual(s["vizibile"], ["b-alege"])                 # fără date: „Comandă manuală” la vedere, dezactivat
        self.assertEqual(s["sursa"], "")

    def test_serverul_cazut_nu_pare_activ_si_revine(self):
        s = self.r["server"]
        self.assertIn("Nu mai e legătură cu calculatorul dispeceratului", s["alerte"][0])
        self.assertTrue(s["schema_veche"])
        self.assertFalse(s["debite_vechi"])                          # geamănul fără cerere (__SIM): cartonașul traficului e gol, nu „vechi”
        self.assertEqual(len(s["dezactivate"]), 2)
        c = self.r["server_cerere"]                                  # cu cererea primită: ultimele valori, ca date vechi
        self.assertTrue(c["vechi"], c)
        self.assertTrue(c["nota"].startswith("Ultimele valori, vechi de "), c["nota"])
        r = self.r["revenit"]
        self.assertEqual(r["alerte"], [])
        self.assertEqual(r["dezactivate"], [])
        self.assertFalse(r["schema_veche"])

    def test_confirmarea(self):
        d = self.r["dialog"]
        self.assertIn("Preluați comanda manuală de la „Planul observat”", d["text"])
        self.assertEqual(d["focus"], "confirm")      # nu „da”: un Enter din reflex nu confirmă
        self.assertTrue(d["labelledby"] and d["describedby"])
        self.assertEqual(d["dupa_renunt"], "b-alege")
        self.assertEqual(d["dupa_esc"], "b-alege")
        self.assertTrue(d["inchis_esc"])
        self.assertIn("Nu s-a schimbat nimic", d["mesaj"])

    def test_modul_activ_nu_cere_confirmare_si_tasta_deschide(self):
        self.assertFalse(self.r["modul_activ"]["confirm"])
        self.assertIn("conduce deja", self.r["modul_activ"]["mesaj"])
        self.assertTrue(self.r["tasta"]["confirm"])
        self.assertIn("Preluați comanda manuală", self.r["tasta"]["text"])     # tasta 2: „Comandă manuală”

    def test_comanda_esuata_spune_si_ce_ramane(self):
        s = self.r["esuata"]
        self.assertIn("nu a ajuns la calculatorul dispeceratului", s["rezultat"])
        self.assertIn("Conduce în continuare „Planul observat”", s["rezultat"])
        self.assertEqual(s["rez_cls"], "rau")
        self.assertFalse(s["confirm"])
        self.assertIn("eșuată", s["istoric"])

    def test_comanda_aplicata_se_confirma_si_se_poate_reveni(self):
        self.assertIn("Așteptăm simularea", self.r["primita"]["mesaj"])
        self.assertEqual(self.r["primita"]["trimise"], 1)
        self.assertEqual(self.r["primita"]["corp"]["mod"], "manual")
        self.assertIn("faza", self.r["primita"]["corp"])
        s = self.r["aplicata"]
        self.assertIn("Aplicat", s["rezultat"])
        self.assertEqual(s["rez_cls"], "bun")
        self.assertIn("aplicată", s["istoric"])
        self.assertIn("Planul observat", s["revino"])

    def test_comanda_neaplicata_nu_trece_neobservata(self):
        s = self.r["neaplicata"]
        self.assertIn("n-a aplicat", s["rezultat"])
        self.assertEqual(s["rez_cls"], "rau")

    def test_manualul(self):
        self.assertIn("Rămâne faza de acum", self.r["manual_intrare"])
        self.assertNotIn("Agent", self.r["manual_intrare"])
        self.assertEqual(self.r["manual_corp"], {"mod": "manual", "faza": 0})
        self.assertIn("un om", self.r["manual"]["cine"])
        self.assertEqual(len(self.r["faze"]["obisnuite"]), 3)
        self.assertEqual(len(self.r["faze"]["risc"]), 2)
        d = self.r["faza_directa"]
        self.assertEqual(d["trimise"], 1)
        self.assertEqual(d["corp"], {"mod": "manual", "faza": 1})
        self.assertFalse(d["confirm"])
        self.assertIn("Se schimbă spre: Verde pe Bd. Dacia", self.r["faza_trece"]["rezultat"])
        self.assertIn("Aplicat", self.r["faza_gata"]["rezultat"])
        self.assertTrue(self.r["faza_risc"]["confirm"])
        self.assertIn("se poate bloca", self.r["faza_risc"]["text"])
        self.assertIn("mai sunt 20\u00a0s", self.r["verde_lung"]["det"])

    def test_cele_gasite_la_a_doua_evaluare(self):
        s = self.r["geaman_50"]
        self.assertIn("Ultimul mod cunoscut: „Planul observat”", s["cine"])
        self.assertIn("Ultima valoare primită", s["grafic"])
        self.assertNotIn("Acum:", s["grafic"])
        self.assertIn("Dacă nu revine în 2 minute, anunțați autorul proiectului", s["alerte"][0])
        self.assertIn("123 de vehicule", self.r["normal"]["det"])
        self.assertIn("e verde de 9\u00a0s", self.r["normal"]["det"])
        self.assertIn("Pietonii: roșu", " ".join(self.r["normal"]["lumini"]))
        self.assertIn("Pietonii: verde", " ".join(self.r["pietoni"]["lumini"]))
        self.assertIn("Da, trec la „Planul observat”", self.r["buton_da"])
        self.assertEqual((self.r["fara_camera"]["vechi"], self.r["fara_camera"]["nota"]), (False, SALT_INDEMN))   # fără cameră: cererea simulării, la zi
        self.assertEqual(self.r["fara_camera"]["titlu"], "Trafic din numărătorile camerei, folosit în simulare")
        self.assertIn("urmeaza", self.r["faza_urmeaza"])
        self.assertEqual(self.r["taste_oprite"], False)

    def test_vechimea_creste_fara_legatura_si_revenirea_e_blocata(self):
        s = self.r["fara_legatura"]
        secunde = lambda t: int(re.search(r"(\d+)\u00a0s", t)[1])
        self.assertGreaterEqual(secunde(s["dupa"]), secunde(s["inainte"]) + 2)
        self.assertIn("calculatorul dispeceratului", s["blocat"])
        self.assertIn("Ultima fază cunoscută", s["faza"])
        self.assertTrue(s["revino_blocat"])
        self.assertFalse(s["revino_dupa"])

    def test_eroarea_serverului_nu_da_vina_pe_simulare_si_camera(self):
        s = self.r["eroare_500"]
        self.assertEqual(len(s["alerte"]), 1)
        self.assertIn("calculatorul dispeceratului", s["alerte"][0])
        self.assertIn("500", s["tehnic"])
        self.assertIn("7_dashboard", s["tehnic"])
        self.assertEqual(len(s["dezactivate"]), 2)

    def test_comanda_refuzata_spune_motivul(self):
        s = self.r["refuzata"]
        self.assertIn("a refuzat", s["rezultat"])
        self.assertIn("mod necunoscut", s["rezultat"])
        self.assertNotIn("nu a ajuns", s["rezultat"])
        self.assertNotIn("Încercați din nou", s["rezultat"])
        self.assertEqual(s["rez_cls"], "rau")
        self.assertIn("refuzată", s["istoric"])
        self.assertFalse(s["urmarita"])

    def test_confirmarea_se_inchide_daca_modul_se_schimba(self):
        s = self.r["confirmare_depasita"]
        self.assertFalse(s["confirm"])
        self.assertIn("Între timp a preluat „Presiune maximă”", s["rezultat"])

    def test_simularea_veche_nu_pare_actuala(self):
        s = self.r["simulare_veche"]
        self.assertTrue(s["faza"].startswith("Ultima fază cunoscută (acum 50\u00a0s): Verde pe Magheru"), s["faza"])
        self.assertIn("Magheru: necunoscut; ultima culoare primită: verde", s["lumini"])
        self.assertIn("#5d6873", s["semne"])
        self.assertNotIn("#8a948c", s["semne"])
        self.assertTrue(s["eticheta"].startswith("Ultimele valori primite, vechi de 50\u00a0s"), s["eticheta"])
        self.assertIn("Magheru verde", s["eticheta"])
        self.assertEqual(s["opacitate"], ["1", "1", "1"])
        self.assertEqual(s["contur"], "dashed")                      # conturul punctat al schemei vechi (titlul ei, cu eticheta „date vechi”, e ascuns)
        self.assertEqual(s["coada_max"], "La ultima valoare primită, cea mai lungă coadă: Dacia vest (21).")

    def test_starea_camerei_nu_mai_intra_in_detalii(self):
        """Camera în reconectare, cu cererea zilei la zi: „Detalii” arată cererea folosită în simulare, fără chenarul „valori nesigure” și
        fără notă despre cameră (starea camerei nu mai e a cartonașului traficului): doar îndemnul saltului, ca la orice cerere a zilei la zi."""
        s = self.r["reconectare"]
        self.assertEqual((s["nesigur"], s["vechi"], s["nota"]), (False, False, SALT_INDEMN))

    def test_ce_aveti_de_facut_se_spune_o_singura_data(self):
        # pe ecran stă cel mult o alertă (serverul ori simularea), deci paza e ca îndemnul să nu se adauge a doua oară la o nouă desenare
        t, d = self.r["ambele"], self.r["ambele_din_nou"]
        self.assertEqual(d["alerte"], 1)
        for x in (t, d["text"]):
            self.assertEqual(x.count("anunțați autorul proiectului"), 1)
            self.assertIn("în 2 minute", x)
        self.assertNotIn("administrează", t)

    def test_comenzile_nu_se_incurca(self):
        s = self.r["se_trimite"]
        self.assertEqual(s["active"], 0)
        self.assertIn("se trimite", s["istoric"])
        self.assertNotIn("undefined", s["istoric"])
        self.assertEqual(s["dezactivate_dupa"], 0)
        self.assertIn("înlocuită", self.r["inlocuita"])
        self.assertIn("se aplică", self.r["inlocuita"])

    def test_schimbarea_de_faza_expira(self):
        # un geamăn fără pașii publicați: termenul fix, de 65 s, acoperă cazul cel mai lung (60 s simulate), deci la 40 s comanda e încă în curs
        self.assertIn("Se schimbă spre", self.r["faza_in_curs"])
        self.assertIn("Se schimbă spre", self.r["faza_in_curs_40"])
        self.assertIn("35\u00a0s pe Magheru și Lascăr Catargiu", self.r["faza_in_curs"])
        s = self.r["faza_expirata"]
        self.assertIn("n-a aplicat", s["rezultat"])
        self.assertEqual(s["rez_cls"], "rau")
        self.assertIn("neaplicată", s["istoric"])
        self.assertNotIn("urmeaza", s["clasa"])

    def test_termenul_vine_din_pasii_simularii(self):
        self.assertIn("Așteptăm simularea", self.r["pasi_trimis"])
        c = self.r["pasi_citit"]
        self.assertEqual(c["termen"], 501 + 49 + 3)                    # prima stare cu comanda citită + pana_la_faza_s + marja
        self.assertIn("mai ține cel puțin 25\u00a0s", c["rezultat"])
        self.assertIn("vine peste ≈49\u00a0s", c["rezultat"])
        p = self.r["pasi_40"]                                          # 40 s pe ceasul paginii, dar încă în termen pe timp_sim
        self.assertIn("Se schimbă spre: Verde pe Bd. Dacia", p["rezultat"])
        self.assertIn("pietonii își termină traversarea, încă 5\u00a0s", p["rezultat"])
        self.assertIn("vine peste ≈10\u00a0s", p["rezultat"])
        self.assertTrue(p["faza"].startswith("Se schimbă spre: Verde pe Bd. Dacia"), p["faza"])
        self.assertIn("vehiculele mai au verde", p["det"])
        self.assertIn("urmeaza", p["urmeaza"])
        self.assertEqual(p["apasat"], "false")
        e = self.r["pasi_expirat"]
        self.assertIn("n-a aplicat", e["rezultat"])
        self.assertIn("52\u00a0s cu tot cu marja", e["rezultat"])
        self.assertEqual(e["rez_cls"], "rau")
        self.assertIn("neaplicată", e["istoric"])
        self.assertIn("Schimbarea pornește acum", self.r["pasi_porneste"])
        self.assertIn("vine peste ≈11\u00a0s", self.r["pasi_porneste"])
        a = self.r["pasi_aplicat"]
        self.assertIn("Aplicat", a["rezultat"])
        self.assertEqual(a["cls"], "bun")
        self.assertIn("aplicată", a["istoric"])

    def test_in_degajare_tinta_e_faza_urmatoare(self):
        d = self.r["degajare"]
        self.assertEqual(d["faza"], "Se schimbă spre: Verde pe Magheru și Lascăr Catargiu")
        self.assertIn("pietonii își termină traversarea, încă 4\u00a0s", d["det"])
        self.assertEqual(d["preluare"], 0)
        self.assertIn("Rămâne „Verde pe Magheru și Lascăr Catargiu”, spre care se schimbă acum semaforul", d["confirmare"])
        self.assertEqual(d["corp"], {"mod": "manual", "faza": 0})
        self.assertIn("Aplicat", d["preluata"])
        self.assertIn("urmeaza", d["urmeaza"])
        self.assertEqual(d["apasat1"], "false")
        self.assertEqual(d["trimise"], 1)          # în degajare, faza care se încheie nu mai e „deja activă”

    def test_comanda_inlocuita_si_simularea_repornita(self):
        i = self.r["inlocuita_alt"]
        self.assertIn("înlocuită de o comandă mai nouă", i["rezultat"])
        self.assertIn("înlocuită", i["ultima"])
        self.assertFalse(i["urmarita"])
        r = self.r["repornita"]
        self.assertIn("a pornit din nou", r["rezultat"])
        self.assertIn("neconfirmată", r["ultima"])

    def test_verdele_maxim_si_etapa_scurta_cu_pasi(self):
        self.assertIn("mai sunt 24\u00a0s", self.r["verde_lung_pasi"])      # verdele maxim la 521, prima decizie la 525
        self.assertEqual(self.r["preluare_pasi"], [0, 0, 0, 2])
        self.assertEqual(self.r["in_scurta"], "Golirea centrului, fără pietoni")
        self.assertEqual(self.r["spre_scurta"]["faza"], "Se schimbă spre: Golirea centrului, fără pietoni")
        self.assertIn("galben, încă 2\u00a0s", self.r["spre_scurta"]["det"])

    def test_reincarcarea_reface_comenzile(self):
        r = self.r["reincarcare"]
        self.assertEqual(len(r["istoric"]), 3)                          # linia stricată din jurnal se sare
        self.assertIn("Verde pe Bd. Dacia, est și vest: se aplică", r["istoric"][0])
        self.assertIn("Verde pe Magheru și Lascăr Catargiu: trimisă", r["istoric"][1])
        self.assertIn("Planul observat: trimisă", r["istoric"][2])
        self.assertTrue(r["vizibil"])
        self.assertIn("Se schimbă spre: Verde pe Bd. Dacia", r["rezultat"])
        self.assertEqual(r["faza"], 1)
        self.assertIn("Planul observat", r["revino"])
        self.assertIn("trimisă", self.r["reincarcare_veche"]["istoric"])
        self.assertFalse(self.r["reincarcare_veche"]["urmarita"])     # mai veche de 70 s: doar în istoric
        self.assertFalse(self.r["reincarcare_aplicata"]["urmarita"])  # deja aplicată: nimic de urmărit

    def test_fazele_cu_risc_se_deosebesc(self):
        a, b = self.r["faze"]["risc"]
        self.assertIn("prin centru", a)
        self.assertIn("în jurul insulei", b)
        self.assertIn("Magheru: verde", self.r["risc_3"]["lumini"])
        self.assertIn("Dacia est: verde, deschisă în plus", self.r["risc_3"]["lumini"])
        self.assertIn("Dacia est: verde", self.r["risc_4"]["lumini"])
        self.assertIn("Magheru: verde, deschisă în plus", self.r["risc_4"]["lumini"])
        self.assertTrue(self.r["risc_3"]["legenda"])
        self.assertTrue(self.r["legenda_fara_risc"])
        self.assertIn("Verdele principal e pe Dacia", self.r["risc_3"]["confirmare"])
        for bucata in ("≈20\u00a0s pe Dacia", "≈40–45\u00a0s", "≈100\u00a0s", "6\u00a0s", "Magheru și Lascăr Catargiu, cel puțin 35\u00a0s", "la fiecare 5\u00a0s",
                       "roșu 2\u00a0s pentru cine trebuie să oprească"):   # duratele măsurate pe controler, ținând fiecare fază
            self.assertIn(bucata, self.r["manual_text"])
        self.assertNotIn("toate direcțiile", self.r["manual_text"])     # spre fazele cu risc, unele intrări rămân pe verde

    def test_schema_raspunde_unde_asteapta_cele_mai_multe(self):
        n = self.r["normal"]
        self.assertEqual(n["coada_max"], "Cea mai lungă coadă: Dacia vest (21).")      # textul scurt, pe un rând
        self.assertIn("pe toate străzile", n["grafic"])
        self.assertIn("schema", n["grafic"])
        self.assertIn("intră în piață", self.r["text_detalii"])          # capul tabelului traficului măsurat, în „Detalii”
        self.assertIn("ies din piață", self.r["text_detalii"])

    def test_eticheta_schemei_acorda_numarul(self):
        """(B13) Eticheta schemei, citită de cititorul de ecran: „1 vehicul oprit” la o coadă de 1, „20 de vehicule oprite” la 20."""
        e = self.r["eticheta_cozi"]
        self.assertIn("Magheru verde, 1 vehicul oprit", e)
        self.assertIn("20 de vehicule oprite", e)
        self.assertNotIn("1 vehicule", e)

    def test_sursa_camerei_in_detalii(self):
        """(B11) „Detalii” numesc sursa numărătorilor și a cui sunt drepturile imaginii (rândul se arată doar cu ziua redată)."""
        self.assertIn("Numărătorile: camera Webcam România – https://webcamromania.ro; drepturile imaginii aparțin operatorului camerei.",
                      self.r["text_detalii"])

    def test_ajutorul_se_deschide_cu_tasta(self):
        self.assertFalse(self.r["ajutor_inainte"])        # închis la pornire
        self.assertTrue(self.r["ajutor"])                 # deschis de tasta „?”

    # blocurile de după revizia din 8.11
    def test_ceruta_in_degajarea_din_faza_ei_si_inlocuita_dupa_citire(self):
        c = self.r["ceruta_in_degajare"]
        self.assertEqual(c["trimise"], 1)                         # în degajare, faza care se încheie nu mai e „deja activă”
        self.assertTrue(c["urmarita"] and c["citita"])
        self.assertIn("Întâi se încheie schimbarea spre „Verde pe Magheru și Lascăr Catargiu”", c["rezultat"])
        self.assertNotIn("Aplicat", c["rezultat"])
        i = self.r["inlocuita_dupa_citire"]
        self.assertTrue(i["rezultat"].startswith("Comanda „Verde pe Bd. Dacia, est și vest” a fost înlocuită de o comandă mai nouă, dată din altă parte."), i["rezultat"])
        self.assertIn("înlocuită", i["ultima"])
        self.assertFalse(i["urmarita"])
        g = self.r["reincarcare_degajare"]                       # la fel, după o reîncărcare a paginii
        self.assertTrue(g["urmarita"])
        self.assertIn("Întâi se încheie schimbarea spre „Verde pe Magheru și Lascăr Catargiu”", g["rezultat"])
        self.assertNotIn("Aplicat", g["rezultat"])

    def test_necitita_in_10_s_pe_calea_cu_pasi(self):
        n = self.r["necitita"]
        self.assertIn("Simularea n-a citit comanda „Verde pe Bd. Dacia, est și vest” în 10\u00a0s", n["rezultat"])
        self.assertEqual(n["cls"], "rau")
        self.assertIn("neaplicată", n["ultima"])
        self.assertFalse(n["urmarita"])

    def test_clicul_pe_faza_de_acum_anuleaza_alta_faza_ceruta(self):
        a = self.r["anulare"]
        self.assertEqual(a["trimise"], 1)
        self.assertEqual(a["corp"], {"mod": "manual", "faza": 0})
        self.assertNotIn("deja activă", a["rezultat"])

    def test_textele_pasilor_cand_nicio_intrare_nu_ramane_pe_verde(self):
        self.assertIn("Semaforul hotărăște la fiecare 5\u00a0s: următoarea dată, peste 3\u00a0s.", self.r["pasi_decizie"])
        g, r = self.r["pasi_galben"], self.r["pasi_rosu"]
        self.assertIn("Acum: galben, încă 2\u00a0s; apoi roșu 2\u00a0s pentru toți.", g["rezultat"])
        self.assertIn("Acum: roșu pentru toți, încă 1\u00a0s.", r["rezultat"])
        self.assertTrue(g["det"].startswith("galben, încă 2\u00a0s · "), g["det"])
        self.assertTrue(r["det"].startswith("roșu pentru toți, încă 1\u00a0s, cât se eliberează intersecția · "), r["det"])
        self.assertIn("Magheru: galben", g["lumini"])
        self.assertIn("Magheru: roșu de degajare", r["lumini"])

    def test_raspunsul_serverului_fara_timestamp(self):
        e = self.r["fara_ts"]
        self.assertEqual((e["ts"], e["inainte"]), ("undefined", 777))
        self.assertTrue(e["urmarita"] and e["citita"])
        self.assertIn("Se schimbă spre: Verde pe Bd. Dacia", e["rezultat"])

    def test_o_stare_lipsa_nu_incheie_urmarirea(self):
        o = self.r["o_stare_lipsa"]
        self.assertTrue(o["lipsa"]["urmarita"])                 # 15 s de la clic, dar ultima stare bună e de acum o clipă
        self.assertIn("Se schimbă spre: Verde pe Bd. Dacia", o["lipsa"]["rezultat"])
        self.assertEqual(o["alerte"], 0)                        # (P-a) o singură citire goală nu aduce alerta: starea se ține
        self.assertTrue(o["dupa"]["urmarita"])
        self.assertIn("Se schimbă spre: Verde pe Bd. Dacia", o["dupa"]["rezultat"])
        self.assertIn("Nu știm dacă „Verde pe Bd. Dacia, est și vest” s-a aplicat: simularea nu trimite date.", o["oprita"]["rezultat"])
        self.assertFalse(o["oprita"]["urmarita"])

    def test_fara_stare_butonul_ramane_al_ultimului_mod(self):
        """(B1) În comanda manuală, simularea lipsă (citiri goale de cel puțin SIM_GOL_MS) nu aduce „Comandă manuală” în locul lui
        „Revino…”: rămâne butonul ultimului mod știut, dezactivat cât lipsesc datele."""
        b = self.r["o_stare_lipsa"]["butoane"]
        self.assertEqual(b["vizibile"], ["revino"], b)
        self.assertIn("revino", b["dezactivate"], b)

    def test_in_alternanta_clicul_pe_faza_verde_se_trimite(self):
        a = self.r["alternanta"]
        self.assertEqual(a["apasat1"], "true")
        self.assertIn("urmeaza", a["urmeaza0"])                  # faza comenzii în vigoare, la care revine semaforul
        self.assertEqual((a["trimise"], a["corp"]), (1, {"mod": "manual", "faza": 1}))
        self.assertNotIn("deja activă", a["rezultat"])
        for k in ("ceruta", "necitita"):                           # comanda în vigoare cere chiar Dacia, sau nu se poate citi
            self.assertEqual(a[k]["rezultat"], "„Verde pe Bd. Dacia, est și vest” e deja activă.")
            self.assertEqual(a[k]["trimise"], 0)

    def test_raspunsurile_vechi_sosite_tarziu_se_ignora(self):
        o = self.r["ordine"]
        self.assertTrue(o["citita"])
        self.assertEqual(o["timp_sim"], 2801)
        self.assertTrue(o["urmarita"])
        self.assertIn("Se schimbă spre: Verde pe Bd. Dacia", o["rezultat"])
        self.assertEqual(o["eroare_veche"], {"legatura": True, "alerte": 0})

    def test_ecoul_comenzii_dinainte_nu_e_luat_drept_al_ei(self):
        f = self.r["fara_raspuns"]
        self.assertTrue(f["inainte"] and f["fara_ts"])
        v = f["ecou_vechi"]
        self.assertFalse(v["citita"])
        self.assertTrue(v["urmarita"])
        self.assertIn("Nu știm încă dacă „Verde pentru pietoni, pe toate trecerile” a ajuns", v["rezultat"])
        n = f["ecou_nou"]
        self.assertTrue(n["pe_al_ei"] and n["urmarita"])
        self.assertIn("Se schimbă spre: Verde pentru pietoni", n["rezultat"])

    def test_preluarea_trimite_faza_aratata(self):
        p = self.r["preluare_schimbata"]
        self.assertIn("Rămâne faza de acum", p["deschisa"])
        self.assertFalse(p["confirm"])
        self.assertEqual(p["rezultat"], "Între timp semaforul a pornit schimbarea spre „Verde pe Bd. Dacia, est și vest”. Comanda nu s-a trimis; "
                                        "dacă vreți să preluați, apăsați din nou „Comandă manuală”.")
        self.assertEqual((p["cls"], p["trimise"]), ("rau", 0))
        self.assertEqual(p["trimise_retrasa"], 0)                                # nici „Da”, apăsat din script după retragere, nu trimite
        self.assertIn("Rămâne „Verde pe Bd. Dacia, est și vest”, spre care se schimbă acum semaforul", p["a_doua"])
        self.assertEqual((p["trimise_da"], p["corp"]), (1, {"mod": "manual", "faza": 1}))

    def test_spre_o_faza_cu_risc_unele_intrari_raman_pe_verde(self):
        g, r, i = (self.r["spre_risc"][k] for k in ("galben", "rosu", "intre"))
        self.assertIn("Acum: galben, încă 3\u00a0s, apoi roșu 2\u00a0s pentru cine trebuie să oprească; Magheru și Lascăr Catargiu rămân pe verde.", g["rezultat"])
        self.assertIn("Acum: roșu pentru cine trebuie să oprească, încă 2\u00a0s; Magheru și Lascăr Catargiu rămân pe verde.", r["rezultat"])
        self.assertTrue(g["det"].startswith("galben, încă 3\u00a0s; Magheru și Lascăr Catargiu rămân pe verde · "), g["det"])
        self.assertTrue(r["det"].startswith("roșu pentru cine trebuie să oprească, încă 2\u00a0s, cât se eliberează intersecția; Magheru și Lascăr Catargiu rămân pe verde · "), r["det"])
        for s in (g, r):
            self.assertNotIn("pentru toți", s["rezultat"] + s["det"])
            self.assertTrue(s["rezultat"].startswith("Se schimbă spre: Verde pe Magheru–Catargiu, prin centru. Acum: "), s["rezultat"])
            self.assertNotIn("rămân deschise", s["rezultat"])          # în bandă, numele scurt: banda spune cine rămâne pe verde
            for lumina in ("Magheru: verde", "Lascăr Catargiu: verde", "Dacia est: roșu", "Dacia vest: roșu"):
                self.assertIn(lumina, s["lumini"])
        self.assertTrue(i["det"].startswith("roșu pentru cine trebuie să oprească, încă 1\u00a0s, cât se eliberează intersecția; toate intrările rămân pe verde · "), i["det"])
        self.assertEqual(sorted(l for l in i["lumini"] if not l.startswith("Pietonii")),
                         sorted(["Magheru: verde", "Lascăr Catargiu: verde", "Dacia est: verde", "Dacia vest: verde"]))

    def test_numaratoarea_se_ascunde_cat_e_ceruta_alta_faza(self):
        n = self.r["numaratoare"]
        self.assertIn("mai sunt 28\u00a0s până la schimbarea automată", n["inainte"])
        self.assertNotIn("mai sunt", n["dupa"])
        self.assertIn("Se schimbă spre: Verde pe Bd. Dacia", n["rezultat"])

    def test_geamanul_fara_pasi_spune_cine_ramane_pe_verde(self):
        v = self.r["fara_pasi_spre_risc"]
        r = v["rosu"]
        self.assertIn("Acum: galben; Magheru și Lascăr Catargiu rămân pe verde.", v["galben"])
        self.assertIn("Acum: roșu pentru cine trebuie să oprească; Magheru și Lascăr Catargiu rămân pe verde.", r["rezultat"])
        for text in (v["galben"], r["rezultat"]):
            self.assertNotIn("pentru toți", text)
            self.assertTrue(text.startswith("Se schimbă spre: Verde pe Magheru–Catargiu, prin centru. Acum: "), text)
            self.assertNotIn("rămân deschise", text)
        for lumina in ("Magheru: verde", "Lascăr Catargiu: verde", "Dacia est: roșu", "Dacia vest: roșu"):   # la fel ca schema
            self.assertIn(lumina, r["lumini"])
        self.assertIn("Acum: roșu pentru toți.", v["fara_tinta"])      # un geamăn fără faza_tinta: textul de până acum

    # numerele nedespărțite de unitatea lor, coloana pietonilor, textul rar și titlul graficului
    def test_numarul_nu_se_desparte_de_unitate(self):
        """Între număr și unitate, un spațiu care nu se rupe pe rânduri: în textul comenzii manuale, în bandă, sub fază și în nota traficului."""
        simplu = r"\d (s|min|h)\b"
        for text in (self.r["manual_text"], self.r["necitita"]["rezultat"], self.r["pasi_expirat"]["rezultat"], self.r["faza_in_curs"], self.r["normal"]["det"],
                     self.r["degajare"]["det"], self.r["verde_lung"]["det"], self.r["pasi_galben"]["det"], self.r["normal"]["nota"], self.r["nota_devreme"]):
            self.assertNotRegex(text, simplu)
        self.assertIn("Verdele de acum ține cel puțin 10\u00a0s, sau 35\u00a0s pe Magheru și Lascăr Catargiu", self.r["faza_in_curs"])
        self.assertEqual(self.r["normal"]["nota"], "")                       # geamănul fără cerere: nicio notă
        self.assertEqual(self.r["nota_devreme"], "Ultimele valori, vechi de 3\u00a0min 20\u00a0s.")

    def test_coloana_pietonilor_spune_simularea(self):
        """Pietonii, doar agregat: capul tabelului din „Detalii” spune că sunt pietonii din simulare, pe oră (din cerere, nu o numărătoare
        a camerei pe zone)."""
        self.assertEqual(self.r["cerere"]["zi"]["pietoni_antet"], ["Pietoni în simulare", "pe oră"])
        self.assertIn("Pietoni în simulare", self.r["text_detalii"])
        for vechi in ("numărări/oră", "persoane/oră", "Pietoni care traversează"):
            self.assertNotIn(vechi, self.r["text_detalii"])

    def test_textul_rar_e_scurt_si_adevarat(self):
        """Cerută altă fază în galbenul schimbării spre Dacia: întâi se încheie acea schimbare, în câte secunde, apoi vine verdele cerut;
        fără „care nu se mai poate opri” și fără pașii schimbării, care se văd sub fază (cât loc ocupă în bandă: TestLaptopMic)."""
        r = self.r["rar"]
        self.assertTrue(r["urmarita"])
        self.assertEqual(r["rezultat"], "Se schimbă spre: Verde pentru pietoni, pe toate trecerile. Întâi se încheie schimbarea spre „Verde pe Bd. Dacia, est și vest”, "
                                        "în 3\u00a0s. Verdele cerut vine peste ≈50\u00a0s.")
        self.assertEqual(r["fara_tinta_s"], "Se schimbă spre: Verde pentru pietoni, pe toate trecerile. Întâi se încheie schimbarea spre „Verde pe Bd. Dacia, est și vest”. "
                                            "Verdele cerut vine peste ≈49\u00a0s.")     # un geamăn fără pana_la_tinta_s: fără secunde
        self.assertIn("Întâi se încheie schimbarea spre „Verde pe Dacia, în jurul insulei”, în 3\u00a0s.", r["risc"])   # o fază cu risc: numele scurt
        self.assertNotIn("rămân deschise", r["risc"])                       # numele întreg stă sub fază, nu în bandă (N-RV-2)

    def test_titlul_graficului_nu_rupe_numarul_de_unitate(self):
        self.assertEqual(self.r["titlu_ist"], "Totalul vehiculelor oprite la semafoarele din simulare, ultimele 10\u00a0minute")   # N-RV-1


@unittest.skipUnless(Path(C.CHROME).exists(), "Chrome nu e instalat aici")
class TestReincarcare(unittest.TestCase):
    """Pagina deschisă din nou, cu o comandă încă în curs: „Ultimele comenzi” și urmărirea revin, din `/api/state`."""

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)      # și când scenariul eșuează în setUpClass
        p = C.pagina(C.VERSIUNI["curent"].read_text(encoding="utf-8"), DUPA_INCARCARE)
        p = p.replace("<script>\nconst NUME=", "<script>" + INCARCARE + "</script>\n<script>\nconst NUME=", 1)   # după simulări, înaintea paginii
        cls.r = ruleaza_pagina(cls.d, p)

    def test_comanda_in_curs_se_urmareste_dupa_reincarcare(self):
        r = self.r["dupa"]
        self.assertEqual(len(r["istoric"]), 3)
        self.assertIn("Verde pe Bd. Dacia, est și vest: se aplică", r["istoric"][0])
        self.assertIn("Planul observat: trimisă", r["istoric"][2])
        self.assertTrue(r["vizibil"])
        self.assertIn("Se schimbă spre: Verde pe Bd. Dacia", r["rezultat"])
        self.assertEqual(r["faza"], 1)
        self.assertIn("Planul observat", r["revino"])
        a = self.r["aplicata"]
        self.assertIn("Aplicat", a["rezultat"])
        self.assertEqual(a["cls"], "bun")
        self.assertIn("aplicată", a["istoric"])


@unittest.skipUnless(Path(C.CHROME).exists(), "Chrome nu e instalat aici")
class TestAsezare(unittest.TestCase):
    """Pe ecranul unui laptop, 1366×641: panoul comenzilor nu sare în timpul unei comenzi urmărite, iar după o reîncărcare, sub program,
    „Revino la „Planul observat”” rămâne ascuns (revenirea duce mereu la „Planul observat”, deci nu ține minte un mod de dinainte)."""

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)      # și când scenariul eșuează în setUpClass
        cls.r = ruleaza_pagina(cls.d, C.pagina(C.VERSIUNI["curent"].read_text(encoding="utf-8"), ASEZARE), buget_ms=60000, ecran=(1366, 641))

    def test_ecranul_unui_laptop(self):
        self.assertEqual(self.r["ecran"], [1366, 641])

    def test_banda_nu_sare_in_timpul_comenzii_urmarite(self):
        pasi = {et: (h, sus, text) for et, h, sus, text in self.r["pasi"]}
        inainte = pasi.pop("inainte")
        self.assertIn("Se trimite: Verde pe Bd. Dacia", pasi["se_trimite"][2])
        self.assertIn("Cerere primită", pasi["primita"][2])
        for et in ("citit", "decizie", "degajare", "galben", "rosu"):
            self.assertIn("Se schimbă spre: Verde pe Bd. Dacia", pasi[et][2], et)
        self.assertIn("Aplicat", pasi["aplicat"][2])
        self.assertEqual(len({h for h, _, _ in pasi.values()}), 1, pasi)          # aceeași înălțime la fiecare pas...
        self.assertEqual(len({sus for _, sus, _ in pasi.values()}), 1, pasi)      # ...iar `main` stă pe loc
        self.assertGreater(pasi["se_trimite"][0], inainte[0])                     # panoul a crescut o dată, la clic
        self.assertEqual(pasi["se_trimite"][1], inainte[1])                       # panoul e în `main`, nelipit: `main` nu se mută nici la clic

    def test_dupa_primul_se_schimba_zona_e_ocupata(self):
        """(A5) Primul „Se schimbă spre” al comenzii se rostește (zona de stare nu e „ocupată”); pașii de după el, la fiecare stare nouă,
        au `aria-busy="true"`, deci cititorul de ecran nu-i mai rostește în fiecare secundă; „Aplicat” scoate atributul și se rostește."""
        aria = dict(self.r["aria"])
        self.assertEqual(list(aria), ["inainte", "se_trimite", "primita", "citit", "decizie", "degajare", "galben", "rosu", "aplicat"])
        for et in ("inainte", "se_trimite", "primita", "citit", "aplicat"):
            self.assertIsNone(aria[et], (et, aria))
        for et in ("decizie", "degajare", "galben", "rosu"):
            self.assertEqual(aria[et], "true", (et, aria))

    def test_revino_ascuns_sub_program_dupa_reincarcare(self):
        v = self.r["revino"]
        self.assertEqual(len(v), 5)
        for k in v:
            self.assertEqual(v[k]["istoric"], 2, k)                   # „Ultimele comenzi” le arată pe toate
            self.assertIsNone(v[k]["revino"], k)                      # sub program, „Revino…” nu se arată


@unittest.skipUnless(Path(C.CHROME).exists(), "Chrome nu e instalat aici")
class TestIngust(unittest.TestCase):
    """Pe un ecran îngust, 700×900: panoul comenzilor e primul copil al lui `main`, dar pe ecran stă sub schemă (D9), nelipit, și spune cine
    conduce; după o comandă dată de jos din panou, rezultatul și „Revino la …” se văd fără ca pagina să sară, ajutorul spune unde se scrie
    rezultatul, iar „Detalii”, deschise, se văd în fereastră."""

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)      # și când scenariul eșuează în setUpClass
        cls.r = ruleaza_pagina(cls.d, C.pagina(C.VERSIUNI["curent"].read_text(encoding="utf-8"), INGUST), ecran=(700, 900))

    def test_panoul_e_primul_si_spune_cine_conduce(self):
        i = self.r["inainte"]
        self.assertEqual(i["ecran"], [700, 900])
        self.assertTrue(i["primul"])                                  # panoul, primul copil din `main` (ordinea DOM și a tastaturii)
        self.assertLessEqual(i["schema_jos"], i["banda_sus"] + 0.5)   # pe ecran, schema stă deasupra panoului (D9)
        self.assertNotEqual(i["cine"], "none")                        # cine conduce rămâne scris
        self.assertEqual(i["pozitie"], "static")                      # nelipit

    def test_dupa_o_comanda_de_jos_rezultatul_se_vede(self):
        t = self.r["trimisa"]
        self.assertIn("Verde pe Bd. Dacia", t["rezultat"])
        self.assertTrue(t["in_ecran"])
        self.assertTrue(t["buton_in_ecran"])
        self.assertGreater(t["y0"], 0)                                # pagina era derulată înaintea clicului
        self.assertEqual(t["y"], t["y0"])                             # pagina nu sare ca să arate rezultatul
        self.assertEqual(t["revino"], "Revino la „Planul observat”")
        self.assertTrue(t["revino_in_ecran"])
        a = self.r["aplicata"]
        self.assertIn("Aplicat", a["rezultat"])
        self.assertTrue(a["in_ecran"])
        self.assertTrue(a["buton_in_ecran"])

    def test_ajutorul_spune_ce_face_panoul(self):
        self.assertIn("în panoul comenzilor, sub faza de acum, scrie dacă s-a aplicat", self.r["ajutor"])

    def test_detaliile_deschise_se_vad(self):
        """Pe îngust, „Detalii” stau sub cameră, departe de buton: la deschidere, pagina le aduce în fereastră."""
        d = self.r["detalii"]
        self.assertTrue(d["deschis"], d)
        self.assertEqual(d["expanded"], "true", d)
        self.assertGreater(d["inaltime"], 0, d)
        self.assertGreaterEqual(d["sus"], -0.5, d)
        self.assertLess(d["sus"], d["vh"], d)


@unittest.skipUnless(Path(C.CHROME).exists(), "Chrome nu e instalat aici")
class TestEcranInalt(unittest.TestCase):
    """Pe un ecran mai înalt, 1536×1030, în comanda manuală: lista fazelor cu risc, deschisă, lungește panoul comenzilor, iar butoanele ei
    se văd întregi în fereastră; închisă, pagina revine la starea de dinainte."""

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)      # și când scenariul eșuează în setUpClass
        cls.r = ruleaza_pagina(cls.d, C.pagina(C.VERSIUNI["curent"].read_text(encoding="utf-8"), INALT), ecran=(1536, 1030))

    def test_lista_fazelor_cu_risc(self):
        self.assertEqual(self.r["ecran"], [1536, 1030])
        a, b = self.r["inchisa"], self.r["deschisa"]
        self.assertGreater(b["h"], a["h"])                            # lista deschisă lungește panoul
        self.assertEqual(b["risc"], [True, True], b)                  # cele două faze cu risc, întregi în fereastră
        self.assertEqual(self.r["inchisa_iar"], a)


@unittest.skipUnless(Path(C.CHROME).exists(), "Chrome nu e instalat aici")
class TestLaptopMic(unittest.TestCase):
    """Pe ecranele de laptop, 1280×720, 1366×641 și 1536×730 (în ramă): în ciclul obișnuit al semaforului (verde, degajarea pietonilor, galben,
    roșu), în planul observat și în comanda manuală, panoul comenzilor are aceeași înălțime și stă în același loc la fiecare pas;
    textul rar din panou are cel mult două rânduri la fereastra demonstrației (1536 px) și cel mult trei sub ea, unde comanda, în coloanele
    8–12, e mai îngustă și locul rezultatului e de trei rânduri (panoul tot nu sare: `test_panoul_nu_sare_in_ciclul_semaforului`)."""

    ECRANE = ((1280, 720), (1366, 641), (1536, 730))

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)      # și când scenariul eșuează în setUpClass
        pagina = C.pagina(C.VERSIUNI["curent"].read_text(encoding="utf-8"), CICLU)
        cls.r = {}
        for w, h in cls.ECRANE:                              # câte un profil pentru fiecare ecran: nimic ținut minte nu trece de la unul la altul
            (cls.d / str(w)).mkdir()
            cls.r[(w, h)] = ruleaza_pagina(cls.d / str(w), pagina, ecran=(w, h))

    def test_panoul_nu_sare_in_ciclul_semaforului(self):
        for ecran, r in self.r.items():
            self.assertEqual(r["ecran"], list(ecran))
            for mod in ("program", "manual", "program_iar"):
                with self.subTest(ecran=ecran, mod=mod):
                    self.assertEqual(len({(x["h"], x["sus"]) for x in r[mod]}), 1, r[mod])   # pe tot ciclul: aceeași înălțime, același loc

    def test_textul_rar_incape_in_locul_lui(self):
        """Textul rar din panou încape în locul lui #rezultat: cel mult două rânduri la fereastra demonstrației (1536 px) și cel mult trei
        sub ea, unde comanda e mai îngustă și locul lui e de trei rânduri."""
        for ecran, r in self.r.items():
            with self.subTest(ecran=ecran):
                x = r["rar"]
                self.assertTrue(x["revino"])
                self.assertTrue(x["text"].startswith("Se schimbă spre: Verde pentru pietoni, pe toate trecerile. Întâi se încheie schimbarea spre „Verde pe Bd. Dacia"), x)
                self.assertLessEqual(x["linii"], 2 if ecran[0] >= 1536 else 3, x)


@unittest.skipUnless(Path(C.CHROME).exists(), "Chrome nu e instalat aici")
class TestComandaPeLaptop(unittest.TestCase):
    """Pe laptopul prezentării, în fereastra mărită a lui Chrome (1536×730 și 1536×700, în ramă): confirmarea stă înaintea comenzii manuale,
    iar explicația comenzii manuale stă în Ajutor. Așa, în comanda manuală, primele două butoane de direcție și faza de acum (primul rând al
    panoului comenzilor) se văd deodată, iar confirmarea întoarcerii la program se deschide pe ecran, fără să scoată faza din vedere, și la prima
    comandă, și a doua oară pe aceeași pagină. Butoanele și confirmarea merg ca înainte; cât e deschisă
    confirmarea unei faze cu risc, butoanele coborâte sub cursor nu se apasă cu mausul, iar după „Da”, al doilea clic al unui dublu clic nu
    nimerește o direcție."""

    ECRANE = ((1536, 730), (1536, 700))
    DERULARE = 70            # cât are voie pagina să coboare singură, în px: ținta e ≈60

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)      # și când scenariul eșuează în setUpClass
        pagina = C.pagina(C.VERSIUNI["curent"].read_text(encoding="utf-8"), LAPTOP)
        cls.r = {}
        for w, h in cls.ECRANE:
            (cls.d / str(h)).mkdir()
            cls.r[(w, h)] = ruleaza_pagina(cls.d / str(h), pagina, ecran=(w, h))

    def pe_ecran(self, s, *locuri):
        """Fiecare loc e întreg în fereastră (cu o toleranță de 1 px, pentru rotunjirile așezării)."""
        for x in locuri:
            self.assertGreater(x["jos"], x["sus"], s)                     # se vede, nu e ascuns
            self.assertGreaterEqual(x["sus"], -1, s)
            self.assertLessEqual(x["jos"], s["vh"] + 1, s)

    def test_ordinea_blocurilor(self):
        for ecran, r in self.r.items():
            with self.subTest(ecran=ecran):
                self.assertEqual(r["ecran"], list(ecran))
                o = r["ordine"]
                self.assertTrue(o["blocat_confirm"] and o["confirm_manual"], o)      # confirmarea, sub rândul „Culorile le schimbă…”, înaintea direcțiilor
                self.assertTrue(o["istoric_in_detalii"], o)                          # ultimele comenzi, în „Detalii” (a doua coloană)
                self.assertTrue(o["faze_risc"], o)                                   # butoanele, apoi fazele cu risc...
                self.assertEqual(o["manual_incheie"], "DETAILS", o)                  # ...cu care se încheie comanda manuală
                self.assertTrue(o["explicatie_in_ajutor"], o)                        # explicația, în Ajutor
                self.assertTrue(o["explicatie"].startswith("Schimbarea se face singură, pe pași, iar panoul comenzilor spune unde a ajuns"), o)
                self.assertFalse(o["pagina"])                # „Alegeți direcția.” ar trimite la butoane aflate acum deasupra
                self.assertTrue(o["faza_prima"], o)                                  # faza de acum, primul rând al panoului
                self.assertEqual(o["in_panou"], [True, True], o)                     # confirmarea și direcțiile, în panou

    def test_in_comanda_manuala_butoanele_banda_si_faza_se_vad_deodata(self):
        for ecran, r in self.r.items():
            with self.subTest(ecran=ecran):
                p = r["preluare"]                            # tasta 2: confirmarea preluării, pe ecran
                self.assertTrue(p["deschisa"])
                self.assertEqual(p["focus"], "confirm")
                self.assertEqual(p["buton"], "Da, preiau comanda")
                self.assertEqual(p["trimise"], [{"mod": "manual", "faza": 0}])
                self.assertLessEqual(p["y"], self.DERULARE)
                self.pe_ecran(p, p["confirm"], p["da"], p["faza"])
                m = r["manual"]
                self.assertFalse(m["deschisa"])
                self.assertEqual(m["focus"], "rezultat")     # după „Da” la o schimbare de mod, focusul trece pe rezultat (`trimite`)
                self.assertIn("Aplicat", m["rezultat"])
                self.assertEqual(m["revino"], "Revino la „Planul observat”")
                self.assertEqual(len(m["faze"]), 3)
                self.assertLessEqual(m["y"], self.DERULARE)
                self.pe_ecran(m, m["faze"][0], m["faze"][1], m["faza"])

    def test_a_doua_oara_pe_aceeasi_pagina_tot_incap(self):
        """După prima comandă, #rezultat păstrează loc pentru două rânduri, iar la tasta 2 pagina coboară cel puțin la fel de mult ca prima
        oară (pagina e scurtă, deci poate să nu coboare deloc). Butoanele, confirmarea și faza se văd tot deodată."""
        for ecran, r in self.r.items():
            with self.subTest(ecran=ecran):
                g = r["program2"]
                self.assertTrue(g["loc_de_doua_randuri"], g)
                self.assertGreaterEqual(g["rez_min"], 43, g)                 # 2,9em la 15 px = 43,5 px
                self.assertGreaterEqual(g["rez_h"], g["rez_min"] - 0.5, g)
                p, m, v = r["preluare2"], r["manual2"], r["revenire2"]
                self.assertTrue(p["deschisa"])
                self.assertEqual(p["buton"], "Da, preiau comanda")
                self.assertGreaterEqual(p["y"], r["preluare"]["y"])          # banda mai înaltă: pagina nu coboară mai puțin decât prima oară
                self.pe_ecran(p, p["confirm"], p["da"], p["faza"])
                self.assertFalse(m["deschisa"])
                self.assertIn("Aplicat", m["rezultat"])
                self.pe_ecran(m, m["faze"][0], m["faze"][1], m["faza"])
                self.assertTrue(v["deschisa"])
                self.assertIn("către „Planul observat”", v["text"])
                self.pe_ecran(v, v["confirm"], v["da"], v["faza"])
                for s in (p, m, v):
                    self.assertLessEqual(s["y"], self.DERULARE, s)

    def test_confirmarea_intoarcerii_se_deschide_pe_ecran(self):
        for ecran, r in self.r.items():
            with self.subTest(ecran=ecran):
                v = r["revenire"]
                self.assertTrue(v["deschisa"])
                self.assertEqual(v["focus"], "confirm")
                self.assertIn("către „Planul observat”", v["text"])
                self.assertLessEqual(v["y"], self.DERULARE)
                self.pe_ecran(v, v["confirm"], v["da"], v["faza"])          # faza de acum nu iese din vedere
                self.assertEqual(r["renuntat"], {"deschisa": False, "focus": "revino"})

    def test_butoanele_si_confirmarea_merg_ca_inainte(self):
        for ecran, r in self.r.items():
            with self.subTest(ecran=ecran):
                self.assertEqual(r["directa"], {"trimise": [{"mod": "manual", "faza": 1}], "deschisa": False})   # o direcție obișnuită, dintr-un clic
                k = r["risc"]                                # o fază cu risc cere confirmare și nu trimite nimic până atunci
                self.assertTrue(k["deschisa"] and k["risc"], k)
                self.assertEqual((k["focus"], k["buton"], k["trimise"]), ("confirm", "Da, cu risc de blocare", 0))
                e = r["risc_esc"]                            # Esc: focusul, înapoi pe butonul fazei
                self.assertEqual((e["deschisa"], e["focus"], e["trimise"]), (False, "faza:3", 0))
                self.assertEqual(r["intoarcere"], {"trimise": [{"mod": "program"}], "deschisa": False})

    def test_la_confirmarea_unei_faze_cu_risc_butoanele_coborate_sub_cursor_nu_se_apasa(self):
        """Confirmarea se deschide deasupra butoanelor și le coboară cu înălțimea ei: în locul clicului ajung butoanele direcțiilor, care
        se trimit dintr-un clic. Al doilea clic al unui dublu clic nu trimite nimic, nu închide confirmarea și nu nimerește „Da”."""
        for ecran, r in self.r.items():
            with self.subTest(ecran=ecran):
                k = r["risc"]
                self.assertGreater(k["mutat"], 100, k)                       # butonul apăsat a coborât cu înălțimea confirmării
                self.assertEqual(k["maus"], ["none"] * 4, k)                 # direcțiile, fazele cu risc și titlul listei: fără maus
                self.assertEqual(k["sub_cursor"], ["", "", ""], k)           # nici „Da”, nici „Renunț”, nici alt buton
                self.assertEqual(k["dupa_clicuri"], {"trimise": 0, "deschisa": True, "risc": True, "focus": "confirm"})
                self.assertEqual(r["risc_esc"]["maus"], ["auto"] * 4)        # Esc le redă
                self.assertEqual(r["intoarcere_maus"], ["auto"] * 4)         # o confirmare obișnuită nu oprește nimic

    def test_al_doilea_clic_al_unui_dublu_clic_pe_da_nu_trimite_o_directie(self):
        """După „Da, trec la „Planul observat””, confirmarea se închide și butoanele direcțiilor urcă în locul lui „Da”, iar cât simularea e
        încă în comanda manuală, un clic pe o direcție o trimite fără confirmare. Clicurile trec prin `document.elementFromPoint`, ca mausul
        adevărat: al doilea și al treilea clic, la 150 ms și la 450 ms, în trei locuri ale lui „Da”, nu trimit nimic în afara întoarcerii la
        program (700 ms comanda manuală nu primește clicuri de maus), iar după ≈1,5 s un clic în același loc trimite direcția de acolo."""
        for ecran, r in self.r.items():
            with self.subTest(ecran=ecran):
                d = r["dublu"]
                self.assertEqual((d["deschisa"], d["buton"], d["primul"], d["inchisa"]), (True, "Da, trec la „Planul observat”", "da", True), d)
                self.assertTrue(any(d["peste"]), d)            # măcar un loc al lui „Da” a ajuns peste o direcție: fără pază, clicul de acolo o trimite
                self.assertEqual(d["maus"], "none", d)
                for clicuri in (d["al_doilea"], d["al_treilea"]):
                    self.assertFalse([c for c in clicuri if c.startswith("faza:")], d)   # nicio direcție sub cursor
                self.assertEqual(d["trimise"], [{"mod": "program"}], d)                  # doar întoarcerea la program
                self.assertEqual(d["maus_dupa"], "auto", d)
                f = next(p for p in d["peste"] if p)
                self.assertEqual(d["dupa"], f, d)
                self.assertEqual(d["trimise_dupa"], [{"mod": "manual", "faza": int(f.split(":")[1])}], d)


# ---------------------------------------------------------------- „Ce urmează” (borna M4): anunțul și cele două intervenții, în panoul comenzilor
# Uneltele scenariilor: serverul intervențiilor (un înveliș peste `fetch` pentru /api/interventie, cu modurile ok, 503x1, 503, 400, 413, retea, mut,
# fara_ts, lent, null200, null409; o citire ratată a stării; o comandă nereușită), stările (URM, URM_NU, ECOU, ca în contractul canalului), cutiile urmărite și clicul
# „la punct”: mousedown, mouseup și click pe ce găsește `document.elementFromPoint` sub cursor (funcția ține seama de pointer-events), nu `.click()`.
# %VAR%: "cu" (starea are cheia `urmeaza`, cu anunț) ori "fara" (starea nu are cheia: pagina de până acum).
CU_COMUN = r"""
const rez={};
try{
const VAR=%VAR%, NB=String.fromCharCode(160);
const asteapta=ms=>new Promise(r=>setTimeout(r,ms)), banda=$("banda"), col=document.querySelector(".col.harta"), fz=f=>document.querySelector(`[data-faza="${f}"]`);
const z=x=>Math.round(x*10)/10, R=el=>el.getBoundingClientRect();
const loc=el=>{ const b=R(el); return {sus:z(b.top),jos:z(b.bottom),st:z(b.left),dr:z(b.right)} };
const arata=el=>!!el&&el.getClientRects().length>0&&getComputedStyle(el).visibility!="hidden";
const randuri=el=>{ if(!el||!el.textContent) return 0; const r=document.createRange(); r.selectNodeContents(el); return new Set([...r.getClientRects()].filter(q=>q.width>0).map(q=>Math.round(q.bottom))).size };
const focus=()=>{ const a=document.activeElement; return a.id||(a.dataset.mod?"mod:"+a.dataset.mod:a.dataset.faza!==undefined?"faza:"+a.dataset.faza:a.tagName) };
const cutie=id=>{ const e=$(id); return e&&arata(e)?Object.assign(loc(e),{h:z(R(e).height),w:z(R(e).width)}):null };
const tab=n=>[...document.querySelectorAll('button,[href],input,select,textarea,summary,[tabindex]')].filter(e=>e.tabIndex>=0&&!e.disabled&&arata(e)).map(e=>e.id||(e.dataset.mod?"mod:"+e.dataset.mod:e.tagName)).slice(0,n);
window.__intv=[]; window.__iv="ok"; window.__cmdRau=null; window.__stareRea=false; const _fetch=window.fetch;
window.fetch=async(url,opt)=>{ const u=String(url);
  if(u.includes("/api/state")&&window.__stareRea) throw new TypeError("Failed to fetch");
  if(u.includes("/api/interventie")){ const c=JSON.parse(opt.body), mod=window.__iv; __intv.push(Object.assign({},c,{la:performance.now(),mod}));
    if(mod=="503x1"){ window.__iv="ok"; return {ok:false,status:503,json:async()=>({eroare:"intervenția nu s-a putut scrie"})} }
    if(mod=="503") return {ok:false,status:503,json:async()=>({eroare:"intervenția nu s-a putut scrie"})};
    if(mod=="400") return {ok:false,status:400,json:async()=>({eroare:"intervenție necunoscută"})};
    if(mod=="413") return {ok:false,status:413,json:async()=>({eroare:"cerere prea mare"})};
    if(mod=="retea") throw new TypeError("Failed to fetch");
    if(mod=="null200"||mod=="null409") return {ok:mod=="null200",status:mod=="null200"?200:409,json:async()=>null};   // corpul e JSON-ul `null` (un proxy, un defect)
    if(mod=="mut") return new Promise((_,rej)=>opt.signal.addEventListener("abort",()=>rej(Object.assign(new Error("oprit"),{name:"AbortError"}))));
    window.__ultimTs=Math.max(Date.now()/1000,window.__ultimTs+0.001); const t=window.__ultimTs; __intv[__intv.length-1].timestamp=t;
    if(mod=="lent") await new Promise(q=>setTimeout(q,600));
    return {ok:true,status:200,json:async()=>mod=="fara_ts"?{ok:true,tip:c.tip}:{ok:true,tip:c.tip,timestamp:t}} }
  if(u.includes("/api/command")&&window.__cmdRau){ __posts.push(JSON.parse(opt.body)); if(window.__cmdRau=="retea") throw new TypeError("Failed to fetch");
    return {ok:false,status:400,json:async()=>({eroare:"mod necunoscut"})} }
  return _fetch(url,opt) };
const URM=(k,sec,extra)=>({anunt:Object.assign({verde_urmator:k,pana_la_pornire_s:Math.max(1,sec-10),pana_la_verde_s:sec,amanat_s:0,devreme:false,amanare:"ok",schimbare:"ok",
  daca_amana_s:sec+15,daca_schimba_s:Math.max(1,sec-30)},extra||{}),primeste:true,interventie:null,respinsa:null});
const URM_NU={anunt:null,primeste:false,interventie:null,respinsa:null};
const debit={debit_echilibrat_veh_h:1854,varsta_debite_s:1};
const SIMP=(o,u)=>{ const s=Object.assign(JSON.parse(JSON.stringify(__SIM_PASI)),debit,o||{}); if(VAR=="cu") s.urmeaza=u||URM(1,41); return s };
const SIMM=o=>{ const s=__pasi(Object.assign({mod:"manual",mod_program:null},debit,o)); if(VAR=="cu") s.urmeaza=URM_NU; return s };
const ECOU=o=>Object.assign({timestamp:1,tip:"amana",stare:"primita",cod:"ok",citit_la:1,citit_t:541,verde:1,promis_t:597,plan_t:582,mutat_s:15,amanat_s:15,inlocuieste:null,aplicat_t:null,aplicat_la:null,fata_de_plan_s:null,mod_nou:null},o);
const cuEc=(u,cheie,e)=>Object.assign(u,{[cheie]:e});
const oreFixe=()=>{ if(!istoric.length) return; const t0=new Date(2026,10,15,20,0,8).getTime(); istoric.forEach((i,j)=>i.la=t0+j*120000); notaIstoric() };   // ora din „Ultimele comenzi” nu are cifre de lățime egală
const grup=()=>{ if(!$("cu-rand")) return null; const an=$("cu-anunt");
  const b=id=>{ const x=$(id), v=arata(x); return Object.assign({arata:v,dis:x.getAttribute("aria-disabled"),text:x.textContent},v?Object.assign(loc(x),{w:z(R(x).width),h:z(R(x).height)}):{}) };
  const nota=id=>{ const x=$(id); return arata(x)?Object.assign({text:x.textContent,randuri:randuri(x),w:z(R(x).width)},loc(x)):null };
  return {vizibil:arata($("cu-rand")),clasa:banda.classList.contains("cu-vizibil"),fara_butoane:banda.classList.contains("cu-fara-butoane"),
    anunt:arata(an)?Object.assign(loc(an),{text:an.textContent,gri:an.classList.contains("gri"),randuri:randuri(an),w:z(R(an).width)}):null,
    amana:b("cu-amana"),schimba:b("cu-schimba"),loc_amana:cutie("cu-loc-amana"),loc_schimba:cutie("cu-loc-schimba"),butoane:cutie("cu-butoane"),
    note:{amana:nota("cu-nota-amana"),schimba:nota("cu-nota-schimba"),grup:nota("cu-nota-grup"),rand:nota("cu-nota-rand")}} };
const stare=()=>{ oreFixe(); const r=$("rezultat"); return {y:z(scrollY),vh:innerHeight,
  banda:Object.assign(loc(banda),{h:z(R(banda).height)}),cine:cutie("cine-acum"),alege:cutie("b-alege"),rezultat:Object.assign(loc(r),{text:r.textContent,randuri:randuri(r)}),revino:cutie("revino"),
  col:loc(col),confirm:Object.assign(loc($("confirm")),{deschisa:$("confirm").classList.contains("vizibil")}),da:loc($("da")),nu:loc($("nu")),
  faze:[...document.querySelectorAll("#faze button")].map(loc),istoric:loc($("istoric")),svg:loc($("svg-schema")),
  doc:{sw:document.documentElement.scrollWidth,cw:document.documentElement.clientWidth},cu:grup(),focus:focus()} };
const clicLa=(x,y)=>{ const e=document.elementFromPoint(x,y); if(e) for(const tip of ["mousedown","mouseup","click"]) e.dispatchEvent(new MouseEvent(tip,{bubbles:true,cancelable:true,clientX:x,clientY:y,view:window}));
  const b=e&&e.closest("button"); return b?b.id||(b.dataset.mod?"mod:"+b.dataset.mod:b.tagName):(e?(e.id||e.tagName):"") };
const mijloc=el=>{ const q=R(el); return [q.left+q.width/2,q.top+q.height/2] };
const tasta=k=>document.dispatchEvent(new KeyboardEvent("keydown",{key:k}));
const A=$("cu-amana"), S=$("cu-schimba"), dis=()=>[A.getAttribute("aria-disabled"),S.getAttribute("aria-disabled")], txt=()=>$("rezultat").textContent, cls=()=>$("rezultat").className, viz=()=>arata($("cu-rand"));
const scurt=()=>({banda_h:z(R(banda).height),col_sus:z(R(col).top),y:z(scrollY),dis:dis(),rezultat:txt(),cls:cls(),vizibil:viz(),butoane:[arata(A),arata(S)],amana_st:arata(A)?z(R(A).left):null});
const pune_=async(o,u,ms)=>{ __st(__CAM,SIMP(o,u)); await actualizeaza(); await asteapta(ms===undefined?40:ms) };
__st(__CAM,SIMP()); await actualizeaza(); await asteapta(50); rez.ecran=[innerWidth,innerHeight];
await asteapta(1100); window.scrollTo(0,0); await asteapta(20);
"""

CU_SFARSIT = r"""
}catch(e){ rez.__eroare=String(e&&e.stack||e) }   // o eroare ajunge în rezultat, cu locul ei, iar ruleaza_pagina o arată
const pre=document.createElement("pre"); pre.id="rez"; pre.textContent=JSON.stringify(rez); document.body.appendChild(pre);
"""

# Purtarea, la 1536×730. Citirile de fundal ale paginii (o dată pe secundă) sunt oprite: fiecare stare o dă scenariul, deci pașii nu depind de clipa
# în care ar fi căzut o citire. `curat` aduce pagina la „nimic pe drum, butoanele active”; `apasa` dă un clic la punct și așteaptă răspunsul.
CU_PURTARE = r"""
{ const ultim=setTimeout(()=>{},0); for(let i=1;i<=ultim;i++) clearInterval(i) }
rez.h={cu:z(R(banda).height)};   // H_CU: „Planul observat”, URM(1,41), nicio comandă dată
let T0=1000; const tic=()=>({timp_sim:++T0,verde_s:10}), AP=new Date(2026,10,15,20,1,45).getTime()/1000;
const curat=async u=>{ cuRenunta(); window.__iv="ok"; window.__stareRea=false; rezultat(""); await pune_(tic(),u||URM(1,40)); await asteapta(1100) };
const apasa=async(el,mod)=>{ if(mod) window.__iv=mod; const [x,y]=mijloc(el), t=clicLa(x,y); await asteapta(60); return t };
const ts=()=>__intv[__intv.length-1].timestamp;
// --- fără cheia `urmeaza` (și cu `primeste` care nu e chiar `true`, cu alt plan): pagina de până acum
{ const o={}; const caz=async(nume,f)=>{ const s=SIMP(tic()); f(s); __st(__CAM,s); await actualizeaza(); await asteapta(20);
    o[nume]={rand:cutie("cu-rand"),butoane:cutie("cu-butoane"),clasa:banda.classList.contains("cu-vizibil"),banda_h:z(R(banda).height),eticheta:banda.getAttribute("aria-label"),tab:tab(3)} };
  await caz("fara_cheie",s=>{ delete s.urmeaza }); await caz("primeste_fals",s=>{ s.urmeaza=URM_NU }); await caz("primeste_text",s=>{ s.urmeaza.primeste="da" }); await caz("primeste_unu",s=>{ s.urmeaza.primeste=1 });
  await caz("nu_e_obiect",s=>{ s.urmeaza="da" }); await caz("alt_plan",s=>{ s.mod_program="plan_60_40" }); o.interventii=__intv.length; rez.fara=o; await pune_(tic(),URM(1,41)) }
// --- rolurile, etichetele, ordinea la Tab
rez.tab=tab(5);
rez.aria={banda:[banda.getAttribute("role"),banda.getAttribute("aria-label"),z(R(banda).height)],anunt:[$("cu-anunt").getAttribute("aria-live"),$("cu-anunt").tabIndex,$("cu-anunt").textContent],grup:[$("cu-butoane").getAttribute("role"),$("cu-butoane").getAttribute("aria-label")],
  amana:[A.getAttribute("aria-describedby"),$("cu-amana-d").textContent,A.title,A.type,A.textContent,A.disabled],schimba:[S.getAttribute("aria-describedby"),$("cu-schimba-d").textContent,S.title,S.type,S.textContent,S.disabled],
  voce:[$("cu-voce").getAttribute("role"),$("cu-voce").className],rezultat:$("rezultat").getAttribute("role")};
// --- armarea: la apariția grupului și la revenirea unui buton după notă, clicul din prima secundă nu trimite nimic
{ await pune_(tic(),URM_NU); const ascuns={vizibil:viz(),banda_h:z(R(banda).height)}; await pune_(tic(),URM(1,41),0); const [ax,ay]=mijloc(A), o={ascuns,la_aparitie:dis()};
  o.tinta=clicLa(ax,ay); A.focus(); A.dispatchEvent(new KeyboardEvent("keydown",{key:"Enter",bubbles:true})); A.click(); o.trimise_0=__intv.length;
  await asteapta(900); o.la_900=dis(); clicLa(ax,ay); o.trimise_900=__intv.length; await asteapta(200); o.la_1100=dis(); document.activeElement.blur();
  await pune_(tic(),URM(1,40,{amanare:"verde_maxim",daca_amana_s:null})); o.nota=[arata(A),arata($("cu-nota-amana")),arata(S)]; await pune_(tic(),URM(1,39),0); o.dupa_nota=dis(); clicLa(ax,ay); o.trimise_dupa_nota=__intv.length;
  await asteapta(1100); o.dupa_nota_1s=dis(); rez.armare=o }
// --- ecourile, fiecare pe drumul adevărat: clic, răspunsul 200, starea cu ecoul; apoi trei stări cu același ecou (treapta nu se scrie din nou)
{ const E=[];
  const caz=async(nume,tip,cheie,e)=>{ await curat(); await apasa(tip=="amana"?A:S); const t=ts(), U=i=>cuEc(URM(1,39-i),cheie,ECOU(Object.assign({timestamp:t,tip},e))); await pune_(tic(),U(0));
    const o={nume,text:txt(),cls:cls()}; $("rezultat").textContent="·"; for(let i=1;i<4;i++) await pune_(tic(),U(i),0); o.rescris=txt()!="·"; E.push(o) };
  await caz("primita_amana","amana","interventie",{}); await caz("primita_schimba","schimba","interventie",{mutat_s:-20});
  await caz("aplicata_tarziu","amana","interventie",{stare:"aplicata",aplicat_la:AP,fata_de_plan_s:15}); await caz("aplicata_devreme","schimba","interventie",{stare:"aplicata",aplicat_la:AP,fata_de_plan_s:-20,mutat_s:-20});
  await caz("aplicata_la_secunda","amana","interventie",{stare:"aplicata",aplicat_la:AP,fata_de_plan_s:0});
  await caz("depasita_manual","amana","interventie",{stare:"depasita",cod:"mod_schimbat",mod_nou:"manual"}); await caz("depasita_plan","amana","interventie",{stare:"depasita",cod:"mod_schimbat",mod_nou:"program"});
  await caz("depasita_ratata","amana","interventie",{stare:"depasita",cod:"secunda_ratata"});
  for(const [tip,cod] of [["amana","schimbare_pornita"],["schimba","schimbare_ceruta"],["amana","schimbare_ceruta"],["schimba","oricum"],["amana","etapa_scurta"],["schimba","in_afara_planului"],["amana","verde_maxim"],
      ["schimba","fara_efect"],["amana","prea_departe"],["amana","alt_mod"],["schimba","prea_veche"],["amana","eroare"],["amana","ceva_nou"]]) await caz(`respinsa_${cod}_${tip}`,tip,"respinsa",{stare:"respinsa",cod});
  rez.ecouri=E;
  // a doua „Amână”, peste prima: „din nou”, nu „înlocuită”; după fiecare ecou, butoanele se armează din nou
  await curat(); await apasa(A); const t1=ts(); await pune_(tic(),cuEc(URM(1,54),"interventie",ECOU({timestamp:t1})),0); const o={prima:txt(),dis_0:dis()}; await asteapta(1100); o.dis_1s=dis();
  await apasa(A); const t2=ts(); await pune_(tic(),cuEc(URM(1,69),"interventie",ECOU({timestamp:t2,inlocuieste:t1,amanat_s:30}))); o.a_doua=txt(); o.trimise=[t1,t2].length; rez.din_nou=o }
// --- răspunsul 200, dar niciun ecou: „n-a citit” la 12 s de la răspuns, pe ceasul paginii
{ await curat(); const n=__intv.length; await apasa(A); const o={dupa_200:txt()};
  for(let i=0;i<11;i++) await pune_(tic(),URM(1,39-i),1000); o.la_11=txt(); o.dis_11=dis(); await pune_(tic(),URM(1,27),1000); await pune_(tic(),URM(1,26),300); o.la_12_4=txt(); o.cls=cls(); o.trimise=__intv.length-n; await asteapta(1100); o.dupa=dis(); rez.fara_ecou=o }
// --- starea veche (3 s ori mai mult): ecoul nu se citește, textul scris de aici trece pe gri, iar cele 12 s nu curg
{ await curat(); await apasa(A); const t=ts(), o={}, V=async e=>{ __st(__CAM,Object.assign(SIMP(tic(),e?cuEc(URM(1,39),"interventie",ECOU({timestamp:t})):URM(1,39)),{_varsta_s:3.2})); await actualizeaza() };
  const culoare=()=>getComputedStyle($("rezultat")).color; o.culoare_vie=culoare(); await V(true); await asteapta(40);
  o.vechi={text:txt(),anunt:$("cu-anunt").textContent,tace:banda.classList.contains("cu-tace"),culoare:culoare(),culoare_anunt:getComputedStyle($("cu-anunt")).color,banda_h:z(R(banda).height)};
  for(let i=0;i<13;i++){ await V(false); await asteapta(1000) } o.dupa_13s=txt();
  await pune_(tic(),URM(1,38)); o.revenit={text:txt(),tace:banda.classList.contains("cu-tace"),culoare:culoare()};
  await pune_(tic(),cuEc(URM(1,54),"interventie",ECOU({timestamp:t}))); o.ecou=txt(); rez.vechi_ecou=o }
// --- cererea fără răspuns: la 4 s, „Nu știm încă”; butoanele rămân inactive; fără ecou, „n-a citit” după încă 12 s; cu ecou, e recunoscut „orbește”
{ await curat(); const n=__intv.length; await apasa(A,"mut"); const o={imediat:txt()}; await asteapta(3800); o.la_3_9=txt(); await asteapta(340); o.la_4_2=txt(); o.dis_4_2=dis(); window.__iv="ok";
  for(let i=0;i<11;i++) await pune_(tic(),URM(1,39-i),1000); o.la_15=txt(); o.dis_15=dis(); await pune_(tic(),URM(1,27),1000); await pune_(tic(),URM(1,26),300); o.la_16_5=txt(); o.cls_16_5=cls(); await asteapta(1100); o.dupa=dis(); o.trimise=__intv.length-n; rez.mut=o }
{ await curat(); await apasa(A,"mut"); await asteapta(4100); window.__iv="ok"; const o={la_4_2:txt()}; await pune_(tic(),cuEc(URM(1,54),"interventie",ECOU({timestamp:__ultimTs+5}))); o.ecou=txt(); rez.mut_orb=o }
// --- 503 o dată (o singură reîncercare, după 0,2 s), 503 de două ori, 400, 413, eroare de rețea, răspuns fără timestamp
const proba=async mod=>{ await curat(); const n=__intv.length; window.__iv=mod; const [x,y]=mijloc(A); clicLa(x,y); const imediat=txt(); await asteapta(400);
  const o={trimise:__intv.length-n,la:__intv.slice(n).map(q=>z(q.la-__intv[n].la)),imediat,rezultat:txt(),cls:cls(),dis:dis()}; window.__iv="ok"; await asteapta(1100); o.dupa_1s=dis(); return o };
rez.r503x1=await proba("503x1"); rez.r503=await proba("503"); rez.r400=await proba("400"); rez.r413=await proba("413"); rez.retea=await proba("retea");
{ await curat(); await apasa(A,"fara_ts"); window.__iv="ok"; const o={dupa_200:txt()}; await pune_(tic(),cuEc(URM(1,54),"interventie",ECOU({timestamp:__ultimTs+5}))); o.ecou=txt(); rez.fara_ts=o }
// --- S3: modul se schimbă din altă parte cu intervenția pe drum: mesajul adevărat, o singură dată; la întoarcere, fără „n-a citit”
{ await curat(URM(1,30)); await apasa(A); const o={dupa_200:txt()};
  __st(__CAM,SIMM(tic())); await actualizeaza(); await asteapta(40); o.manual=txt(); o.manual_cls=cls(); o.vizibil=viz();
  let nr=0; const ob=new MutationObserver(()=>nr++); ob.observe($("rezultat"),{childList:true,characterData:true,subtree:true});
  for(let i=0;i<14;i++){ __st(__CAM,SIMM(tic())); await actualizeaza(); await asteapta(1000) } o.manual_14s=txt(); o.rescrieri=nr; ob.disconnect();
  await pune_(tic(),URM(1,70)); o.inapoi=txt(); o.inapoi_dis=dis(); await asteapta(1100); o.inapoi_dis_1s=dis(); const vazute=new Set(); for(let i=0;i<13;i++){ await pune_(tic(),URM(1,68-i),1000); vazute.add(txt()) } o.inapoi_texte=[...vazute];
  rez.s3=o; modAnterior=null; $("revino").hidden=true }
// --- K1: o singură citire ratată a stării nu încheie intervenția; abia 10 s fără date
{ await curat(); const n=__intv.length; await apasa(A); const o={dupa_200:txt()};
  window.__stareRea=true; await actualizeaza(); await asteapta(40); o.ratata={rezultat:txt(),cls:cls(),vizibil:viz(),pe_drum:!!cu.trimis}; window.__stareRea=false;
  await pune_(tic(),cuEc(URM(1,54),"interventie",ECOU({timestamp:ts()}))); o.dupa={rezultat:txt(),vizibil:viz(),dis:dis()}; o.trimise=__intv.length-n; await asteapta(1100); o.dupa_1s=dis(); rez.k1=o }
{ await curat(); await apasa(A); const o={};
  window.__stareRea=true; for(let i=0;i<9;i++){ await actualizeaza(); await asteapta(1000) } o.la_9=txt(); for(let i=0;i<3;i++){ await actualizeaza(); await asteapta(1000) } o.la_12=txt(); o.cls=cls(); o.pe_drum=!!(cu.trimis||cu.urm);
  window.__stareRea=false; await pune_(tic(),URM(1,40)); o.revenit={rezultat:txt(),vizibil:viz()}; rez.k1_10s=o }
// --- P-a: o citire cu `simulare: null` (serverul n-a putut citi fișierul chiar atunci), între două stări bune: fără alertă și
// fără blocare, „Ce urmează” rămâne, cu butoanele active; abia citirile goale de cel puțin SIM_GOL_MS de la sosirea ultimei
// stări bune aduc alerta și blocarea
{ await curat(); const o={};
  const cit=()=>({alerte:[...document.querySelectorAll(".alerta b")].map(b=>b.textContent),vizibil:viz(),
    butoane:[arata(A),arata(S)],dis:dis(),blocat:$("blocat").hidden?null:$("blocat").textContent,alege:$("b-alege").disabled});
  await pune_(tic(),URM(1,39),0); __st(__CAM,null); await actualizeaza(); await asteapta(40); o.goala=cit();
  await pune_(tic(),URM(1,38)); o.dupa=cit();
  __st(__CAM,null);   // citirile goale, la ≈0, 1, 2 și 3 s de la sosirea ultimei stări bune (simPrimitLa)
  for(let i=0;i<4;i++){ await actualizeaza(); await asteapta(1000) } o.goale_3s=cit();
  await pune_(tic(),URM(1,40)); await asteapta(1100); o.revenit=cit(); rez.citire_goala=o }
// --- K2: când „Planul observat” nu mai primește intervenții, întâi ecoul simulării (eroarea canalului; „aplicată”, cu starea ei lipsă), abia apoi un mesaj al paginii
{ await curat(); await apasa(A); const t=ts(), AN=Object.assign(URM(1,39).anunt,{amanare:"alt_mod",schimbare:"alt_mod",daca_amana_s:null,daca_schimba_s:null}), o={};
  await pune_(tic(),{anunt:AN,primeste:false,interventie:null,respinsa:ECOU({timestamp:t,stare:"respinsa",cod:"eroare"})}); o.eroare={rezultat:txt(),cls:cls(),vizibil:viz()};
  await pune_(tic(),cuEc(URM(1,38),"respinsa",ECOU({timestamp:t,stare:"respinsa",cod:"eroare"}))); o.dupa={rezultat:txt(),vizibil:viz()}; rez.k2_eroare=o }
{ await curat(); await apasa(A); const t=ts(), o={}; await pune_(tic(),cuEc(URM(1,54),"interventie",ECOU({timestamp:t}))); o.primita=txt();
  const m=SIMM(tic()); m.urmeaza={anunt:null,primeste:false,interventie:ECOU({timestamp:t,stare:"aplicata",aplicat_la:AP,fata_de_plan_s:15}),respinsa:null}; __st(__CAM,m); await actualizeaza(); await asteapta(40);
  o.manual={rezultat:txt(),cls:cls()}; rez.k2_aplicata=o; await pune_(tic(),URM(1,40)); modAnterior=null; $("revino").hidden=true }
{ await curat(); await apasa(A); const o={}; await pune_(tic(),URM_NU); o.rezultat=txt(); o.cls=cls(); rez.k2_neutru=o }
// --- K3: confirmarea ținută deschisă peste 12 s; ecoul „respinsă” vine și pleacă între timp; la „Renunț” rămâne mesajul comenzii, iar ecoul se scrie la starea următoare
{ await curat(); const n=__intv.length; await apasa(A); const t=ts(), o={dupa_200:txt()}; tasta("2"); await asteapta(100); o.deschisa=$("confirm").classList.contains("vizibil");
  for(let i=0;i<13;i++){ const u=URM(1,39-i); if(i<10) u.respinsa=ECOU({timestamp:t,stare:"respinsa",cod:"schimbare_pornita"}); await pune_(tic(),u,1000); if(i==5) o.cat_e_deschisa=txt() }
  $("nu").click(); await asteapta(40); o.dupa_renunt={rezultat:txt(),cls:cls(),vizibil:viz()}; await pune_(tic(),URM(1,25)); o.starea_urmatoare={rezultat:txt(),cls:cls()}; o.trimise=__intv.length-n; rez.k3=o }
{ await curat(); await apasa(A); const o={}; tasta("2"); await asteapta(100); for(let i=0;i<13;i++) await pune_(tic(),URM(1,39-i),1000);
  $("nu").click(); await asteapta(40); o.dupa_renunt=txt(); for(let i=0;i<3;i++) await pune_(tic(),URM(1,25-i),1000); o.la_3s=txt(); for(let i=0;i<10;i++) await pune_(tic(),URM(1,22-i),1000); o.la_13s=txt(); o.cls=cls(); rez.k3_fara_ecou=o }
// --- K6: a doua „Amână” fără răspuns de la server; ecoul ei vine întâi: prima nu e „înlocuită din altă parte”
{ await curat(); await apasa(A); const tA=ts(), o={}; await pune_(tic(),cuEc(URM(1,54),"interventie",ECOU({timestamp:tA}))); o.primita=txt(); await asteapta(1100);
  await apasa(A,"mut"); o.trimisa=txt(); const U=()=>cuEc(URM(1,69),"interventie",ECOU({timestamp:tA+3,inlocuieste:tA,amanat_s:30})); await pune_(tic(),U()); o.dupa_ecoul_ei=txt();
  await asteapta(4100); window.__iv="ok"; o.la_4_2=txt(); await pune_(tic(),U()); o.orb=txt(); rez.k6=o }
// --- înlocuită din altă parte: ecoul altei intervenții poartă timestamp-ul nostru în `inlocuieste`
{ await curat(); await apasa(A); const t=ts(), o={}; await pune_(tic(),cuEc(URM(1,52),"interventie",ECOU({timestamp:t}))); o.primita=txt();
  const U=()=>cuEc(URM(1,21),"interventie",ECOU({timestamp:t+3,tip:"schimba",inlocuieste:t,mutat_s:-30})); await pune_(tic(),U()); o.rezultat=txt(); o.cls=cls(); $("rezultat").textContent="·"; await pune_(tic(),U()); await pune_(tic(),U()); o.rescris=txt()!="·"; rez.inlocuita=o }
// --- S4 și focusul: cu focusul pe „Amână”, numele și descrierea nu se rescriu; fără focus, numele se schimbă doar când se schimbă N
{ await curat(URM(0,43)); A.focus(); let nr=0; const ob=new MutationObserver(()=>nr++); for(const e of [A,S,$("cu-amana-d"),$("cu-schimba-d")]) ob.observe(e,{childList:true,characterData:true,subtree:true,attributes:true,attributeFilter:["title"]});
  const e0=[A.textContent,$("cu-amana-d").textContent,A.title]; for(let i=0;i<5;i++) await pune_(tic(),URM(0,42-i,{daca_amana_s:50})); await asteapta(0); const e1=[A.textContent,$("cu-amana-d").textContent,A.title], sub_focus=nr;
  A.blur(); await pune_(tic(),URM(0,37,{daca_amana_s:50})); await asteapta(0); const e2=[A.textContent,$("cu-amana-d").textContent,A.title]; nr=0; await pune_(tic(),URM(0,36,{daca_amana_s:49})); await asteapta(0); const fara_schimbare=nr; ob.disconnect();
  A.focus(); const p0=__posts.length, i0=__intv.length; for(const k of ["0","6","7","8","9","+","-"]) tasta(k); const taste={deschisa:$("confirm").classList.contains("vizibil"),comenzi:__posts.length-p0,interventii:__intv.length-i0,focus:focus()};
  A.click(); await asteapta(60); const enter={trimise:__intv.length-i0,rezultat:txt()};   // Enter și Spațiu pe un buton dau același `click`
  await curat(URM(0,39)); A.focus(); await pune_(tic(),URM(0,38,{amanare:"verde_maxim",daca_amana_s:null})); const f1=focus(); await pune_(tic(),URM(0,37)); await asteapta(1100); S.focus(); await pune_(tic(),URM_NU); const f2=focus();
  rez.focus={e0,e1,sub_focus,e2,fara_schimbare,taste,enter,buton_stins:f1,grup_stins:f2}; document.activeElement.blur() }
{ await curat(URM(1,40)); let nr=0; const ob=new MutationObserver(()=>nr++); ob.observe($("cu-voce"),{childList:true,characterData:true,subtree:true});
  await pune_(tic(),URM(0,53)); await asteapta(0); const t1=$("cu-voce").textContent, n1=nr; for(let i=0;i<3;i++) await pune_(tic(),URM(0,52-i)); await asteapta(0); rez.voce={text:t1,la_schimbare:n1,dupa:nr}; ob.disconnect() }
// --- starea veche și anunțul lipsă ori nevalid; înălțimea panoului se compară cu H_CU
{ await curat(URM(0,38)); const o={};
  const cuV=async(v,u)=>{ __st(__CAM,Object.assign(SIMP(tic(),u||URM(0,38)),{_varsta_s:v})); await actualizeaza(); await asteapta(20); return Object.assign(scurt(),{anunt:$("cu-anunt").textContent,gri:$("cu-anunt").classList.contains("gri")}) };
  o.la_2_5=await cuV(2.5); o.la_3_2=await cuV(3.2); o.fara_anunt=await cuV(0.5,Object.assign(URM(0,37),{anunt:null})); o.indice_rau=await cuV(0.5,URM(9,37)); o.secunde_rele=await cuV(0.5,URM(0,"x")); o.inapoi=await cuV(0.5); rez.vechi=o }
// --- S1: după o comandă de la M3 nereușită (n-a ajuns; refuzată; necitită 10 s), „Ce urmează” revine, armat, apoi activ
{ modAnterior=null; $("revino").hidden=true; await curat(URM(1,60)); const o={inainte:scurt()};
  tasta("2"); await asteapta(300); window.__cmdRau="retea"; $("da").click(); o.imediat={vizibil:viz(),clasa:banda.classList.contains("cu-vizibil")}; await asteapta(80); window.__cmdRau=null; o.retea=scurt(); await asteapta(1100); o.retea_1s=scurt();
  tasta("2"); await asteapta(300); window.__cmdRau="refuz"; $("da").click(); await asteapta(80); window.__cmdRau=null; o.refuz=scurt(); await asteapta(1100); o.refuz_1s=scurt();
  tasta("2"); await asteapta(300); $("da").click(); await asteapta(80); o.in_curs={vizibil:viz(),rezultat:txt()};
  for(let i=0;i<11;i++) await pune_(tic(),URM(1,54-i),1000); o.necitita=scurt(); await pune_(tic(),URM(1,40)); o.necitita_stare=scurt(); await asteapta(1100); o.necitita_1s=scurt(); rez.s1=o }
// --- după verificare. R1: corpul răspunsului e JSON-ul `null`: la 200, urmărirea „oarbă”, ca la un răspuns fără timestamp; la 409, refuzul, cu codul
const laFix=async()=>{ __st(__CAM,SIMP(Object.assign(tic(),{mod:"fix",mod_program:null}),URM_NU)); await actualizeaza(); await asteapta(40) };
const inapoi=async()=>{ modAnterior=null; $("revino").hidden=true; await pune_(tic(),URM(1,40)); modAnterior=null; $("revino").hidden=true; cuRenunta(); rezultat("") };
for(const cod of ["200","409"]){ modAnterior=null; $("revino").hidden=true; await curat(); const n=__intv.length; await apasa(A,"null"+cod); window.__iv="ok";
  const o={dupa_clic:txt(),cls:cls(),pe_drum:!!cu.trimis};
  if(cod=="200") await pune_(tic(),cuEc(URM(1,54),"interventie",ECOU({timestamp:__ultimTs+5}))); o.ecou=txt(); await asteapta(1100); o.dupa_1s=dis(); o.trimise=__intv.length-n; rez["nul"+cod]=o }
// --- R2: un sfârșit ținut deoparte cât e deschisă confirmarea, apoi pagina închide singură confirmarea (alt mod a preluat): rămâne mesajul comenzii
{ await curat(); await apasa(A); const t=ts(), o={}; tasta("2"); await asteapta(100); o.deschisa=cuConf();
  const u=URM(1,39); u.respinsa=ECOU({timestamp:t,stare:"respinsa",cod:"schimbare_pornita"}); await pune_(tic(),u,1000); o.tinut=!!cu.tinut;
  await laFix(); o.la_inchidere={rezultat:txt(),cls:cls(),deschisa:cuConf()}; await laFix(); o.starea_urmatoare=txt(); await laFix(); o.a_doua=txt(); rez.r2=o; await inapoi() }
// --- R3: răspunsul 200 vine după ce modul s-a schimbat din altă parte (cererea lentă, 600 ms): nu mai scrie nimic
{ await curat(); const n=__intv.length, o={}; await apasa(A,"lent"); window.__iv="ok"; o.dupa_clic=txt(); await laFix(); o.dupa_schimbare=txt();
  await asteapta(800); o.dupa_raspuns=txt(); await asteapta(1000); await laFix(); o.la_1s=txt(); o.trimise=__intv.length-n; rez.r3=o; await inapoi() }
// --- R4 (M1): paza laterală ascunde butoanele pe un panou îngustat la 200 px, apoi, cu lățimea redată, le redă prin rezultat(): armate pe loc,
// o secundă, apoi active, o singură dată
{ modAnterior="manual"; await curat(URM(0,61)); const n=__intv.length, o={};
  banda.style.width="200px"; rezultat("Ați renunțat. Nu s-a schimbat nimic.");
  await asteapta(5); o.ascunse={fara:banda.classList.contains("cu-fara-butoane"),butoane:[arata(A),arata(S)]};
  const sir=[], ob=new MutationObserver(()=>{ const v=A.getAttribute("aria-disabled"); if(sir[sir.length-1]!==v) sir.push(v) }); ob.observe(A,{attributes:true,attributeFilter:["aria-disabled"]});
  banda.style.width="";
  rezultat("Ați renunțat. Nu s-a schimbat nimic."); o.revenit={fara:banda.classList.contains("cu-fara-butoane"),butoane:[arata(A),arata(S)],dis:dis()};
  const [x,y]=mijloc(A); o.tinta=clicLa(x,y); await asteapta(5); o.trimise_0=__intv.length-n;
  await asteapta(700); o.la_700=dis(); clicLa(x,y); await asteapta(5); o.trimise_700=__intv.length-n;
  await asteapta(450); o.la_1150=dis(); o.schimbari=sir.slice(); ob.disconnect(); clicLa(x,y); await asteapta(60); o.trimise_1150=__intv.length-n; rez.r4=o; await inapoi() }
// --- „Da” pe o confirmare, cu intervenția pe drum: mesajele sunt doar ale comenzii; răspunsul întârziat al intervenției nu scrie nimic
{ await curat(URM(1,60)); const n=__intv.length, p=__posts.length; await apasa(A,"lent"); window.__iv="ok"; const o={trimisa:txt()}; tasta("2"); await asteapta(100); $("da").click(); await asteapta(50); const tc=__ultimTs; o.dupa_da=txt();
  await asteapta(700); o.dupa_raspuns=txt(); o.pe_drum=!!(cu.trimis||cu.urm);
  const M=async()=>{ __st(__CAM,SIMM(Object.assign(tic(),{comanda_citita_ts:tc})),{comanda:{mod:"manual",faza:0,timestamp:tc,_varsta_s:1}}); await actualizeaza() }; await M(); await asteapta(40); o.aplicat=txt();
  const vazute=new Set(); for(let i=0;i<14;i++){ await M(); await asteapta(1000); vazute.add(txt()) } o.texte=[...vazute]; o.interventii=__intv.length-n; o.comenzi=__posts.slice(p); rez.da_pe_drum=o }
// --- K5: cu funcțiile „Ce urmează” stricate (aruncă), drumul comenzii merge ca înainte
{ __st(__CAM,SIMP(tic(),URM(1,60)),{comanda:{mod:"program",timestamp:1,_varsta_s:50}}); await actualizeaza(); await asteapta(1100); modAnterior=null; $("revino").hidden=true;
  const bune=[window.cuDeseneaza,window.cuPaza,window.cuAscunde]; let aruncat=0; window.cuDeseneaza=window.cuPaza=window.cuAscunde=()=>{ aruncat++; throw new Error("stricat") };
  const p=__posts.length; tasta("2"); await asteapta(100); const o={deschisa:$("confirm").classList.contains("vizibil")}; $("da").click(); await asteapta(50); const tc=__ultimTs; o.trimise=__posts.slice(p); o.dupa_da=txt();
  __st(__CAM,SIMM(Object.assign(tic(),{comanda_citita_ts:tc})),{comanda:{mod:"manual",faza:0,timestamp:tc,_varsta_s:1}}); await actualizeaza(); await asteapta(40); o.aplicat=txt(); o.clasa=banda.classList.contains("cu-vizibil"); o.aruncat=aruncat;
  o.manual=$("manual").classList.contains("vizibil"); [window.cuDeseneaza,window.cuPaza,window.cuAscunde]=bune; rez.k5=o }
"""

# Drumul comenzii de la borna M3, la mărimea ferestrei: aceleași gesturi cu și fără cheia `urmeaza`. Cu ea, la început (pagina abia deschisă): prima
# intervenție, cu dublu clic la punct (S2); confirmarea care ascunde grupul; dublul clic pe „Comandă manuală”, cât butonul urcă (K4). La sfârșit:
# cele cinci nume, notele din locul butoanelor și paza la mesajele lungi.
CU_DRUM = r"""
rez.inceput=stare();
rez.h1={rand:cutie("cu-rand"),butoane:cutie("cu-butoane")};
if(VAR=="cu"){
  const [ax,ay]=mijloc(A), [sx,sy]=mijloc(S), pasi=[scurt()], t1=clicLa(ax,ay); pasi.push(scurt()); await asteapta(10); const t2=clicLa(ax,ay), sub=document.elementFromPoint(ax,ay); await asteapta(60); pasi.push(scurt());
  const t3=clicLa(sx,sy); await asteapta(30); const pe_drum=__intv.length, t=__intv[0].timestamp;
  await pune_({timp_sim:502,verde_s:11},cuEc(URM(1,54,{amanat_s:15,daca_amana_s:69}),"interventie",ECOU({timestamp:t}))); pasi.push(scurt());
  rezultat(CU_T.modSchimbat("schimba","manual"),"rau"); await asteapta(40); pasi.push(scurt()); rezultat(CU_T.refuzata("schimba","intervenție necunoscută"),"rau"); await asteapta(40); pasi.push(Object.assign(scurt(),{randuri:randuri($("rezultat"))}));
  rez.s2={pasi,tinte:[t1,t2,t3],sub_cursor:sub&&(sub.id||sub.tagName),pe_drum,corp:__intv.map(q=>Object.keys(q).filter(k=>!["la","mod","timestamp"].includes(k)).concat([q.tip]))};
  cuRenunta(); rezultat(""); await pune_({timp_sim:503,verde_s:12}); await asteapta(1100);
  // confirmarea deschisă ascunde grupul; un clic unde era butonul nu trimite nimic; după „Renunț”, grupul revine, armat
  const [bx,by]=mijloc(A), n0=__intv.length, inainte=scurt(); tasta("2"); await asteapta(1100);
  const c={inainte,rand:cutie("cu-rand"),butoane:cutie("cu-butoane"),banda_h:z(R(banda).height),stare:stare()}; clicLa(bx,by); await asteapta(30); c.trimise=__intv.length-n0;
  $("nu").click(); await asteapta(5); c.inchisa={vizibil:viz(),dis:dis(),banda_h:z(R(banda).height)}; const [cx,cy]=mijloc(A); clicLa(cx,cy); c.trimise_imediat=__intv.length-n0; await asteapta(1100); c.dupa_1s=dis(); rez.confirmare=c; rezultat("");
  // K4: dublu clic la punct pe „Comandă manuală” (sub „Planul observat”, singurul buton de mod la vedere), pe pagina pe care încă nu s-a dat
  // nicio comandă: la deschiderea confirmării, anunțul și butoanele se ascund, deci rândul „Culorile le schimbă…” și butonul urcă sub cursor
  const k4=[];
  for(const k of ["manual"]) for(const f of [0.08,0.25,0.42,0.58,0.75,0.92]){
    window.scrollTo(0,0); await asteapta(760); const b=$("b-alege"), q=R(b), x=q.left+q.width/2, y=q.top+q.height*f, banda0=z(R(banda).height), sus0=z(q.top);
    const t1=clicLa(x,y), c1=modCerut, d1=$("confirm").classList.contains("vizibil"); await asteapta(10); const sus1=z(R(b).top), banda1=z(R(banda).height), pe=getComputedStyle(b).pointerEvents, t2=clicLa(x,y), c2=modCerut;
    k4.push({k,f,banda0,banda1,sus0,sus1,t1,c1,d1,pe,pe_confirm:getComputedStyle($("confirm")).pointerEvents,t2,c2,deschisa:$("confirm").classList.contains("vizibil")}); inchide(); rezultat("") }
  await asteapta(760); const pe=e=>getComputedStyle(e).pointerEvents; rez.k4={lista:k4,dupa:pe($("b-alege")),revino:pe($("revino")),confirm:pe($("confirm")),comenzi:__posts.length};
}
document.activeElement.blur(); window.scrollTo(0,0); await asteapta(20);
rez.program=stare();
tasta("2"); await asteapta(1100); rez.preluare=stare();
// între „Renunț” și a doua confirmare, două cadre randate, ca la orice gest al unui om: fără ele (50 ms de timp virtual, fără niciun cadru), Chrome
// nu alege încă ancora derulării, deci nu poate ține pagina pe loc când banda se strânge (la 1366 × 641 și 1280 × 720, ≈1 rulare din 8: +21 px)
$("nu").click(); await asteapta(50); rez.renuntat=stare(); await new Promise(q=>requestAnimationFrame(()=>requestAnimationFrame(q))); tasta("2"); await asteapta(1100); rez.preluare_iar=stare();
let n=__posts.length; $("da").click(); rez.dupa_da_imediat=stare(); await asteapta(50); const ts0=__ultimTs; rez.dupa_da=Object.assign(stare(),{trimise:__posts.slice(n)});
__st(__CAM,SIMM({timp_sim:505,verde_s:14,comanda_citita_ts:ts0}),{comanda:{mod:"manual",faza:0,timestamp:ts0,_varsta_s:1}}); await actualizeaza(); await asteapta(1100); rez.manual=stare();
n=__posts.length; fz(1).click(); await asteapta(50); const ts1=__ultimTs;
__st(__CAM,SIMM({timp_sim:507,verde_s:16,comanda_citita_ts:ts1,pana_la_faza_s:[0,30,24,30,30],citire_peste_s:3}),{comanda:{mod:"manual",faza:1,timestamp:ts1,_varsta_s:1}}); await actualizeaza(); await asteapta(300);
rez.directie_in_curs=Object.assign(stare(),{trimise:__posts.slice(n)});
__st(__CAM,SIMM({timp_sim:537,faza:1,faza_nume:__FAZE[1],faza_tinta:1,verde_s:0,comanda_citita_ts:ts1,pana_la_faza_s:[41,0,35,41,41]}),{comanda:{mod:"manual",faza:1,timestamp:ts1,_varsta_s:31}}); await actualizeaza(); await asteapta(1100);
rez.directie=stare();
$("revino").click(); await asteapta(1100); rez.revenire=stare();
n=__posts.length; $("da").click(); await asteapta(50); const ts2=__ultimTs; rez.revenire_dupa_da=Object.assign(stare(),{trimise:__posts.slice(n)});
__st(__CAM,SIMP({timp_sim:560,verde_s:5,comanda_citita_ts:ts2}),{comanda:{mod:"program",timestamp:ts2,_varsta_s:1}}); await actualizeaza(); await asteapta(1100); window.scrollTo(0,0); await asteapta(20); rez.program2=stare();
tasta("2"); await asteapta(1100); rez.esec_confirm=stare();
window.__cmdRau="refuz"; n=__posts.length; $("da").click(); await asteapta(80); rez.esec=Object.assign(stare(),{trimise:__posts.slice(n)}); window.__cmdRau=null; await asteapta(1100); rez.esec_1s=stare();
if(VAR=="cu"){
  modAnterior=null; $("revino").hidden=true; cuRenunta(); rezultat(""); window.scrollTo(0,0);
  // cele cinci nume, cu 399 s
  rez.nume=[]; for(let k=0;k<FAZE_CLARE.length;k++){ await pune_({timp_sim:710,verde_s:1},URM(k,399)); const g=grup(); rez.nume.push({k,banda_h:z(R(banda).height),text:g.anunt.text,randuri:g.anunt.randuri,w:g.anunt.w,amana_st:g.loc_amana.st,cine_dr:cutie("cine-acum").dr,dr:g.anunt.dr,banda_dr:z(R(banda).right)}) }
  // codurile: butonul ori nota din locul lui
  rez.coduri=[];
  for(const [ca,cs] of [["ok","ok"],["verde_maxim","ok"],["ok","oricum"],["fara_efect","fara_efect"],["prea_departe","ok"],["ok","prea_departe"],["verde_maxim","oricum"],["schimbare_pornita","schimbare_pornita"],
      ["etapa_scurta","etapa_scurta"],["in_afara_planului","in_afara_planului"],["schimbare_ceruta","schimbare_ceruta"],["ceva_nou","ok"],["schimbare_ceruta","ok"],["ok","ok"]]){
    await pune_({timp_sim:580,verde_s:9},URM(0,44,{amanare:ca,schimbare:cs,daca_amana_s:ca=="ok"?59:null,daca_schimba_s:cs=="ok"?14:null})); const g=grup(), t=x=>x&&x.text, rd=x=>x?x.randuri:0;
    rez.coduri.push({ca,cs,banda_h:z(R(banda).height),rez_st:z(R($("rezultat")).left),amana:g.amana.arata?g.amana.text:null,schimba:g.schimba.arata?g.schimba.text:null,
      note:{amana:t(g.note.amana),schimba:t(g.note.schimba),grup:t(g.note.grup)},randuri:Math.max(rd(g.note.amana),rd(g.note.schimba),rd(g.note.grup)),loc_amana:g.loc_amana&&g.loc_amana.w,loc_schimba:g.loc_schimba&&g.loc_schimba.w,butoane:g.butoane&&g.butoane.w}) }
  rez.texte={nota:CU_T.nota,grup:CU_T.notaGrup,rand:CU_T.notaRand};
  // paza: fiecare mesaj al intervențiilor și al comenzii de la M3, în #rezultat, sub „Planul observat” (deci fără „Revino la …”)
  const E=o=>ECOU(Object.assign({stare:"respinsa"},o)), L=[];
  for(const t of ["amana","schimba"]){ L.push(["cu_se_trimite_"+t,CU_T.seTrimite(t)],["cu_primita_server_"+t,CU_T.primitaServer(t)],["cu_nescris_"+t,CU_T.nescris(t)],["cu_fara_ecou_"+t,CU_T.faraEcou(t)],["cu_fara_ecou_orb_"+t,CU_T.faraEcouOrb(t)],["cu_inlocuita_"+t,CU_T.inlocuita(t)],["cu_nu_stim_"+t,CU_T.nuStim(t)],
      ["cu_nu_primeste_"+t,CU_T.nuPrimeste(t)],["cu_refuzata_"+t,CU_T.refuzata(t,"intervenție necunoscută")],["cu_fara_raspuns_"+t,CU_T.faraRaspuns(t)]);
    L.push(["cu_primita_"+t,CU_T.ecou(ECOU({tip:t,mutat_s:t=="amana"?15:-119}))]); if(t=="amana") L.push(["cu_primita_din_nou",CU_T.ecou(ECOU({tip:t,mutat_s:15,inlocuieste:0.5}))]);
    for(const [id,f] of [["tarziu",115],["devreme",-119],["zero",0]]) L.push([`cu_aplicata_${id}_${t}`,CU_T.ecou(ECOU({tip:t,stare:"aplicata",aplicat_la:new Date(2026,10,15,20,1,45).getTime()/1000,fata_de_plan_s:f}))]);
    for(const m of Object.keys(MODURI)) L.push([`cu_depasita_${m}_${t}`,CU_T.ecou(ECOU({tip:t,stare:"depasita",cod:"mod_schimbat",mod_nou:m}))]); L.push(["cu_ratata_"+t,CU_T.ecou(ECOU({tip:t,stare:"depasita",cod:"secunda_ratata"}))]);
    for(const c of ["schimbare_pornita","etapa_scurta","in_afara_planului","schimbare_ceruta","verde_maxim","oricum","prea_departe","fara_efect","alt_mod","prea_veche","eroare","necunoscut"]) L.push([`cu_respinsa_${c}_${t}`,CU_T.ecou(E({tip:t,cod:c}),sim)]) }
  const M3=[["m3_deja","„Planul observat” conduce deja."],["m3_renuntat","Ați renunțat. Nu s-a schimbat nimic."],["m3_a_trecut","Conducerea a trecut la „Planul observat”."],["m3_indisponibil","„Agent IA” nu e disponibil acum."],
    ["m3_intre_timp","Între timp a preluat „Planul observat”. Comanda nu s-a trimis; alegeți din nou, dacă mai e nevoie."],["m3_a_citit","Simularea a citit „Presiune maximă”, dar conduce „Planul observat”. Încercați din nou."],
    ["m3_n_a_citit","Simularea n-a citit comanda „Presiune maximă” în 10"+NB+"s; conduce „Planul observat”. Încercați din nou."],
    ["m3_n_a_ajuns","Comanda „Presiune maximă” nu a ajuns la calculatorul dispeceratului. Conduce în continuare „Planul observat”. Încercați din nou."],
    ["m3_refuzata","Calculatorul dispeceratului a refuzat comanda „Presiune maximă”: mod necunoscut. Conduce în continuare „Planul observat”. Alegeți altă comandă sau, dacă se repetă, anunțați autorul proiectului."],
    ["m3_inlocuita","Comanda „Presiune maximă” a fost înlocuită de o comandă mai nouă, dată din altă parte."],["m3_a_pornit","Nu știm dacă „Presiune maximă” s-a aplicat: simularea a pornit din nou."],
    ["m3_preluare","Între timp semaforul a pornit schimbarea spre „Verde pe Magheru–Catargiu, prin centru; rămân deschise și intrările Dacia”. Comanda nu s-a trimis; dacă vreți să preluați, apăsați din nou „Comandă manuală”."]];
  rez.mesaje={};
  { modAnterior=null; await pune_({timp_sim:720,verde_s:11},URM(0,61)); await asteapta(1100); const lista=[];
    for(const [id,t] of [...L,...M3]){ rezultat(t,""); await asteapta(5);
      const o={id,h:z(R(banda).height),randuri:randuri($("rezultat")),fara_butoane:banda.classList.contains("cu-fara-butoane"),vizibil:viz(),butoane:[arata(A),arata(S)],nota:arata($("cu-nota-rand"))?$("cu-nota-rand").textContent:null,
        lat:banda.scrollWidth>banda.clientWidth+1}, avea=banda.classList.contains("cu-vizibil");
      banda.classList.remove("cu-vizibil"); o.h_fara=z(R(banda).height); banda.classList.toggle("cu-vizibil",avea);
      rezultat(""); await pune_({timp_sim:721,verde_s:12},URM(0,60),0); o.revin=[arata(A),arata(S)]; o.revin_dis=dis(); lista.push(o) }
    rez.mesaje.fara_revino={revino:$("revino").hidden?null:$("revino").textContent,lista} }
  modAnterior=null;
}
"""

# ferestrele mici: pagina abia deschisă, confirmarea deschisă, „Renunț”, o intervenție
CU_MICI = r"""
rez.program=stare();
tasta("2"); await asteapta(1100); rez.preluare=stare();
$("nu").click(); await asteapta(50); rez.renuntat=stare();
if(VAR=="cu"){ await asteapta(1100); $("banda").scrollIntoView({block:"start"}); await asteapta(20); const [x,y]=mijloc(A); rez.tinta=clicLa(x,y); await asteapta(60); rez.trimise=__intv.length } rez.interventie=stare();
"""

# pentru clicurile adevărate (protocolul de depanare al lui Chrome): pagina ține minte fiecare eveniment de maus și dă uneltele scenariului pe `window.__H`
CU_MAUS = r"""
window.__clk=[]; for(const tip of ["mousedown","mouseup","click","dblclick"]) document.addEventListener(tip,e=>__clk.push({tip,adevarat:e.isTrusted,tinta:e.target.id||e.target.tagName}),true);
window.__H={mijloc,URM,URM_NU,ECOU,cuEc,pune:async(o,u)=>{ __st(__CAM,SIMP(o,u)); await actualizeaza() },
  scurt:()=>Object.assign(scurt(),{trimise:__intv.map(q=>Object.keys(q).filter(k=>!["la","mod","timestamp"].includes(k)).concat([q.tip])),ecran:[innerWidth,innerHeight]})};
"""


def pagina_cu(scenariu: str, varianta: str = "cu") -> str:
    """Pagina de acum, cu uneltele „Ce urmează” și cu scenariul dat; `varianta`: "cu" (starea are cheia `urmeaza`) ori "fara"."""
    return C.pagina(C.VERSIUNI["curent"].read_text(encoding="utf-8"), (CU_COMUN + scenariu + CU_SFARSIT).replace("%VAR%", json.dumps(varianta)))


# drumul comenzii de la M3, cutie cu cutie; fără „istoric”: din treapta 1 stă în „Detalii”, închis, deci n-are cutie și n-ar păzi nimic
# „alege” = butonul „Comandă manuală”: ține locul listei modurilor, ieșită din panou (lista „faze” rămâne)
CUTII_H1 = ("banda", "cine", "alege", "rezultat", "revino", "col", "confirm", "da", "nu", "svg")
LISTE_H1 = ("faze",)


def mutari(a: dict, b: dict) -> dict:
    """Cu cât se mută, între două stări ale paginii, fiecare cutie a drumului comenzii și `scrollY` (px); 99999 = cutia există doar într-una."""
    d = {"scrollY": abs(a["y"] - b["y"])}
    for c in CUTII_H1:
        x, y = a.get(c), b.get(c)
        if x is None and y is None:
            continue
        d[c] = 99999.0 if x is None or y is None else max(abs(x[k] - y[k]) for k in ("sus", "jos", "st", "dr"))
    for c in LISTE_H1:
        x, y = a.get(c) or [], b.get(c) or []
        d[c] = 99999.0 if len(x) != len(y) else max((abs(p[k] - q[k]) for p, q in zip(x, y) for k in ("sus", "jos", "st", "dr")), default=0.0)
    return d


class _Depanare:
    """Un client WebSocket cât pentru protocolul de depanare al lui Chrome (mesaje text, fără extensii): prin el se dau clicuri de maus adevărate
    (`Input.dispatchMouseEvent`, evenimente cu `isTrusted`), ca ale omului, nu evenimente făcute în pagină."""

    def __init__(self, url: str):
        import base64, os, socket, urllib.parse
        u = urllib.parse.urlparse(url)
        self.s = socket.create_connection((u.hostname, u.port), timeout=30)
        cheie = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall((f"GET {u.path} HTTP/1.1\r\nHost: {u.hostname}:{u.port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                        f"Sec-WebSocket-Key: {cheie}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            buf += self.s.recv(4096)
        if b" 101 " not in buf.split(b"\r\n")[0]:
            raise RuntimeError("Chrome a refuzat legătura: " + buf[:200].decode("latin-1"))
        self.rest = buf.split(b"\r\n\r\n", 1)[1]
        self.nr = 0

    def inchide(self) -> None:
        try:
            self.s.close()
        except OSError:
            pass

    def _citeste(self, n: int) -> bytes:
        while len(self.rest) < n:
            b = self.s.recv(65536)
            if not b:
                raise EOFError
            self.rest += b
        out, self.rest = self.rest[:n], self.rest[n:]
        return out

    def _trimite(self, text: str) -> None:
        import os, struct
        p, masca = text.encode(), os.urandom(4)
        cap = bytearray([0x81])
        if len(p) < 126:
            cap.append(0x80 | len(p))
        elif len(p) < 65536:
            cap.append(0x80 | 126)
            cap += struct.pack(">H", len(p))
        else:
            cap.append(0x80 | 127)
            cap += struct.pack(">Q", len(p))
        self.s.sendall(bytes(cap) + masca + bytes(b ^ masca[i % 4] for i, b in enumerate(p)))

    def _primeste(self) -> str:
        import struct
        date = b""
        while True:
            b1, b2 = self._citeste(2)
            n = b2 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._citeste(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._citeste(8))[0]
            p = self._citeste(n)
            op = b1 & 0x0F
            if op == 8:
                raise EOFError
            if op in (0, 1, 2):
                date += p
                if b1 & 0x80:
                    return date.decode("utf-8")

    def cere(self, metoda: str, **parametri):
        self.nr += 1
        self._trimite(json.dumps({"id": self.nr, "method": metoda, "params": parametri}))
        while True:
            m = json.loads(self._primeste())
            if m.get("id") == self.nr:
                if "error" in m:
                    raise RuntimeError(f"{metoda}: {m['error']}")
                return m.get("result", {})

    def js(self, expr: str):
        r = self.cere("Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in r:
            raise RuntimeError("În pagină: " + json.dumps(r["exceptionDetails"], ensure_ascii=False)[:600])
        return r["result"].get("value")

    def clic(self, x: float, y: float, numar: int = 1) -> None:
        """`numar` apăsări și eliberări ale butonului stâng, în același punct: 2 = un dublu clic, cum îl dă mausul."""
        self.cere("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y)
        for k in range(1, numar + 1):
            self.cere("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="left", buttons=1, clickCount=k)
            self.cere("Input.dispatchMouseEvent", type="mouseReleased", x=x, y=y, button="left", buttons=0, clickCount=k)


def ruleaza_cu_maus(d: Path, pagina: str, ecran: tuple[int, int], gesturi) -> dict:
    """Pagina, încărcată direct într-un Chrome fără fereastră cu portul de depanare deschis (ales de sistem), la exact mărimea `ecran`, cu ceasul
    adevărat; `gesturi(ws)` dă clicurile și întoarce ce a măsurat. Chrome e pornit aici, la prioritate scăzută, și tot aici e închis
    (`Browser.close`, apoi procesul pornit de noi), cu orice rezultat."""
    import time, urllib.request
    f = d / "pagina.html"
    f.write_text(pagina, encoding="utf-8")
    cmd = [C.CHROME, "--headless=new", "--disable-gpu", f"--user-data-dir={d / 'profil'}", "--no-first-run", "--no-default-browser-check",
           "--disable-background-networking", "--disable-component-update", "--allow-file-access-from-files", "--remote-debugging-port=0",
           "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND",   # nicio cerere nu iese din calculator
           f"--window-size={ecran[0] + 40},{ecran[1] + 200}", "about:blank"]
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))
    ws = None
    try:
        port_f, t0 = d / "profil" / "DevToolsActivePort", time.time()
        port_text = ""
        while not port_text:
            try:                    # Chrome scrie fișierul chiar când e citit: pe Windows, citirea poate da atunci PermissionError
                port_text = port_f.read_text().strip()
            except OSError:         # fișierul încă lipsește ori e ținut de Chrome: se reîncearcă
                port_text = ""
            if not port_text:
                if time.time() - t0 > 30:
                    raise AssertionError("Chrome n-a deschis portul de depanare în 30 s")
                time.sleep(0.2)
        port = int(port_text.splitlines()[0])
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=10) as r:
            tinte = json.loads(r.read().decode("utf-8"))
        ws = _Depanare(next(t for t in tinte if t.get("type") == "page")["webSocketDebuggerUrl"])
        ws.cere("Emulation.setDeviceMetricsOverride", width=ecran[0], height=ecran[1], deviceScaleFactor=1, mobile=False)
        ws.cere("Page.enable")
        ws.cere("Page.navigate", url=f.as_uri())
        t0 = time.time()
        while ws.js("document.title") != "gata":
            if time.time() - t0 > 60:
                raise AssertionError("Pagina nu a ajuns la „gata” în 60 s")
            time.sleep(0.2)
        eroare = ws.js("JSON.parse(document.getElementById('rez').textContent).__eroare||null")
        if eroare:
            raise AssertionError("Scenariul din pagină a aruncat: " + eroare)
        rez = gesturi(ws)
        try:
            ws.cere("Browser.close")
        except Exception:
            pass
        return rez
    finally:
        if ws is not None:
            ws.inchide()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except Exception:
                proc.kill()
                proc.wait(timeout=10)


NB = "\u00a0"
CU_PRIMITA = "Cerere primită: „Amână”. Așteptăm simularea…"
CU_SE_APLICA = f"Se aplică „Amână”: verdele următor vine cu 15{NB}s mai târziu."
CU_DIN_NOU = f"Se aplică din nou „Amână”: verdele următor vine cu încă 15{NB}s mai târziu."
CU_N_A_CITIT = f"Simularea n-a citit „Amână” în 12{NB}s. Încercați din nou."
CU_N_A_CITIT_ORB = "Simularea n-a citit „Amână”. Încercați din nou."     # după cererea fără răspuns: cele 12 s nu curg de la clic, deci fără cifră
CU_NU_STIM_INCA = "Nu știm încă dacă „Amână” a ajuns; urmărim ce face simularea."
CU_RENUNTAT = "Ați renunțat. Nu s-a schimbat nimic."
CU_ETICHETA = "Cine conduce acum, ce urmează și ultima comandă"
CU_ETICHETA_FARA = "Cine conduce acum și ultima comandă"
# fiecare rând al tabelului ecourilor (specificația feliei, § 3.1): textul exact și clasa lui #rezultat
CU_ECOURI = {
    "primita_amana": (CU_SE_APLICA, ""),
    "primita_schimba": (f"Se aplică „Schimbă acum”: verdele următor vine cu 20{NB}s mai devreme.", ""),
    "aplicata_tarziu": (f"Aplicat la 20:01:45: „Amână”, cu 15{NB}s mai târziu decât în plan.", "bun"),
    "aplicata_devreme": (f"Aplicat la 20:01:45: „Schimbă acum”, cu 20{NB}s mai devreme decât în plan.", "bun"),
    "aplicata_la_secunda": ("Aplicat la 20:01:45: „Amână”, la secunda din plan.", "bun"),
    "depasita_manual": ("„Amână” nu s-a mai aplicat: între timp a preluat „Comandă manuală”.", "rau"),
    "depasita_plan": ("„Amână” nu s-a mai aplicat: între timp s-a schimbat planul.", "rau"),
    "depasita_ratata": ("„Amână” nu s-a aplicat la timp; planul merge mai departe.", "rau"),
    "respinsa_schimbare_pornita_amana": ("Prea târziu pentru „Amână”: schimbarea pornise deja.", "rau"),
    "respinsa_schimbare_ceruta_schimba": ("„Schimbă acum” e deja cerut; se aplică după verdele minim.", "rau"),
    "respinsa_schimbare_ceruta_amana": ("„Amână” nu se poate: „Schimbă acum” e deja cerut.", "rau"),
    "respinsa_oricum_schimba": ("Nu e nevoie de „Schimbă acum”: semaforul schimbă singur, curând.", "rau"),
    "respinsa_etapa_scurta_amana": ("„Amână” nu se poate: etapa de acum e prea scurtă.", "rau"),
    "respinsa_in_afara_planului_schimba": ("„Schimbă acum” nu se poate: faza de acum nu e din plan.", "rau"),
    "respinsa_verde_maxim_amana": (f"„Amână” nu se poate: verdele ar trece de 90{NB}s, cât e voie.", "rau"),
    "respinsa_fara_efect_schimba": ("„Schimbă acum” nu se poate: n-ar schimba nimic.", "rau"),
    "respinsa_prea_departe_amana": ("„Amână” nu se poate: verdele următor e prea departe.", "rau"),
    "respinsa_alt_mod_amana": ("„Amână” nu se poate: nu mai conduce „Planul observat”.", "rau"),
    "respinsa_prea_veche_schimba": ("„Schimbă acum” nu se poate: a ajuns prea târziu la simulare.", "rau"),
    "respinsa_eroare_amana": ("„Amână” nu se poate: simularea a dat o eroare.", "rau"),
    "respinsa_ceva_nou_amana": ("„Amână” nu se poate: motivul nu se știe.", "rau"),
}


@unittest.skipUnless(Path(C.CHROME).exists(), "Chrome nu e instalat aici")
class TestCeUrmeaza(unittest.TestCase):
    """„Ce urmează” (borna M4), cu stările și răspunsurile serverului simulate în pagină: cât conduce „Planul observat” și simularea spune că
    primește intervenții (`urmeaza.primeste === true`), panoul comenzilor are anunțul „Urmează: verde pe …, peste ≈N s.” și două butoane, „Amână cu
    15 s” și „Schimbă acum” (POST /api/interventie), iar ecoul se scrie în #rezultat. Fără cheia `urmeaza`, pagina e cea de până acum, iar
    drumul comenzii de la borna M3 nu se mută (H1). Numerele testelor sunt cele din specificația feliei; K1–K6 sunt îndreptările scepticului."""

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)      # și când scenariul eșuează în setUpClass
        (cls.d / "purtare").mkdir()
        cls.r = ruleaza_pagina(cls.d / "purtare", pagina_cu(CU_PURTARE), buget_ms=600000, ecran=(1536, 730))

    def test_fara_cheia_urmeaza_pagina_e_cea_de_azi(self):
        """(1) Fără cheia `urmeaza`, cu `primeste` fals ori care nu e chiar `true` („da”, 1), cu `urmeaza` care nu e obiect și cu alt plan."""
        f = self.r["fara"]
        h_fara, h_cu = f["fara_cheie"]["banda_h"], self.r["h"]["cu"]     # H_FARA: primul caz, înaintea oricărei comenzi; H_CU: la pornire, cu „Ce urmează”
        self.assertLess(h_fara, h_cu)
        for nume in ("fara_cheie", "primeste_fals", "primeste_text", "primeste_unu", "nu_e_obiect", "alt_plan"):
            with self.subTest(stare=nume):
                s = f[nume]
                self.assertIsNone(s["rand"], s)                       # anunțul și butoanele nu au cutie
                self.assertIsNone(s["butoane"], s)
                self.assertFalse(s["clasa"], s)
                self.assertEqual(s["banda_h"], h_fara, s)             # panoul fără „Ce urmează”, același în toate cazurile
                self.assertEqual(s["eticheta"], CU_ETICHETA_FARA, s)
                self.assertEqual(s["tab"][:2], ["b-ajutor", "b-alege"], s)
        self.assertEqual(f["interventii"], 0)

    def test_aria_si_tastatura(self):
        """(15) Rolurile, etichetele, ordinea la Tab, focusul care nu rămâne pe un buton stins, tastele fără rost și clicul tastaturii."""
        a = self.r["aria"]
        self.assertEqual(a["banda"][:2], ["region", CU_ETICHETA])
        self.assertEqual(a["banda"][2], self.r["h"]["cu"])          # H_CU: aceeași înălțime ca la pornire
        self.assertEqual(a["anunt"][:2], ["off", -1])
        self.assertEqual(a["anunt"][2], f"Urmează: verde pe Bd. Dacia, est și vest, peste ≈41{NB}s.")
        self.assertEqual(a["grup"], ["group", "Intervenții pe „Planul observat”"])
        self.assertEqual(a["amana"], ["cu-amana-d", "Amână verdele următor.", "Amână verdele următor.", "button", f"Amână cu 15{NB}s", False])
        self.assertEqual(a["schimba"], ["cu-schimba-d", "Aduce verdele următor mai devreme.", "Aduce verdele următor mai devreme.", "button", "Schimbă acum", False])
        self.assertEqual(a["voce"], ["status", "ascuns"])
        self.assertEqual(a["rezultat"], "status")
        self.assertEqual(self.r["tab"], ["b-ajutor", "cu-amana", "cu-schimba", "b-alege", "b-detalii"])     # butoanele rămân în ordinea tastaturii
        f = self.r["focus"]
        self.assertEqual(f["taste"], {"deschisa": False, "comenzi": 0, "interventii": 0, "focus": "cu-amana"})   # 0, 6–9, + și −: nimic
        self.assertEqual(f["enter"], {"trimise": 1, "rezultat": CU_PRIMITA})
        self.assertEqual(f["buton_stins"], "cu-anunt")              # butonul în focus dispare: focusul trece pe anunț
        self.assertEqual(f["grup_stins"], "rezultat")               # dispare tot grupul: pe #rezultat

    def test_armarea_la_fiecare_reaparitie(self):
        """(10) În prima secundă după orice reapariție, butonul e inactiv, iar clicul, Enter și `click()` nu trimit nimic."""
        a = self.r["armare"]
        self.assertEqual(a["ascuns"], {"vizibil": False, "banda_h": self.r["fara"]["fara_cheie"]["banda_h"]})   # H_FARA
        self.assertEqual(a["la_aparitie"], ["true", "true"])
        self.assertEqual(a["tinta"], "cu-amana")                    # clicul a nimerit butonul
        self.assertEqual((a["trimise_0"], a["la_900"], a["trimise_900"]), (0, ["true", "true"], 0))
        self.assertEqual(a["la_1100"], ["false", "false"])
        self.assertEqual(a["nota"], [False, True, True])            # „Amână” lasă locul notei, „Schimbă acum” rămâne
        self.assertEqual((a["dupa_nota"], a["trimise_dupa_nota"]), (["true", "false"], 0))     # butonul revenit se armează din nou; celălalt rămâne activ
        self.assertEqual(a["dupa_nota_1s"], ["false", "false"])
        d = self.r["din_nou"]                                       # după încheierea unei trepte a intervenției
        self.assertEqual((d["dis_0"], d["dis_1s"]), (["true", "true"], ["false", "false"]))
        for nume in ("r503", "r400", "r413", "retea"):              # după o cerere nereușită
            with self.subTest(raspuns=nume):
                self.assertEqual((self.r[nume]["dis"], self.r[nume]["dupa_1s"]), (["true", "true"], ["false", "false"]))

    def test_ecourile_au_textele_lor(self):
        """(11) Fiecare rând al tabelului ecourilor: textul exact și clasa; treapta se scrie o singură dată, deși ecoul rămâne în stare."""
        vazute = {e["nume"]: e for e in self.r["ecouri"]}
        self.assertEqual(sorted(vazute), sorted(CU_ECOURI))
        for nume, (text, clasa) in CU_ECOURI.items():
            with self.subTest(ecou=nume):
                self.assertEqual((vazute[nume]["text"], vazute[nume]["cls"]), (text, clasa))
                self.assertFalse(vazute[nume]["rescris"])
        d = self.r["din_nou"]
        self.assertEqual((d["prima"], d["a_doua"]), (CU_SE_APLICA, CU_DIN_NOU))     # a doua „Amână”: „din nou”, nu „a fost înlocuită”

    def test_fara_ecou_la_12_s_pe_ceasul_paginii(self):
        """(12) După răspunsul 200, fără ecou: „n-a citit” la 12 s, pe ceasul paginii. Cât starea e veche, ecoul nu se citește, textul scris de
        „Ce urmează” trece pe gri (K8), iar cele 12 s nu curg."""
        f = self.r["fara_ecou"]
        self.assertEqual((f["dupa_200"], f["la_11"], f["dis_11"]), (CU_PRIMITA, CU_PRIMITA, ["true", "true"]))
        self.assertEqual((f["la_12_4"], f["cls"], f["trimise"]), (CU_N_A_CITIT, "rau", 1))
        self.assertEqual(f["dupa"], ["false", "false"])
        v = self.r["vechi_ecou"]
        self.assertEqual(v["vechi"]["text"], CU_PRIMITA)            # ecoul din starea veche nu s-a citit
        self.assertEqual(v["vechi"]["anunt"], "Simularea nu răspunde de câteva secunde.")
        self.assertTrue(v["vechi"]["tace"])
        self.assertEqual(v["vechi"]["culoare"], v["vechi"]["culoare_anunt"])        # griul notei
        self.assertNotEqual(v["vechi"]["culoare"], v["culoare_vie"])
        self.assertEqual(v["vechi"]["banda_h"], self.r["h"]["cu"])  # H_CU: grupul rămâne, cu locurile butoanelor
        self.assertEqual(v["dupa_13s"], CU_PRIMITA)                 # 13 s de stare veche: nici „n-a citit”, nici altceva
        self.assertEqual(v["revenit"], {"text": CU_PRIMITA, "tace": False, "culoare": v["culoare_vie"]})
        self.assertEqual(v["ecou"], CU_SE_APLICA)

    def test_s3_cererea_are_termen(self):
        """(6) Cererea fără răspuns se oprește la 4 s, cu mesajul adevărat; butoanele rămân inactive; un ecou e recunoscut și fără timestamp."""
        m = self.r["mut"]
        self.assertEqual((m["imediat"], m["la_3_9"]), ("Se trimite: „Amână”…", "Se trimite: „Amână”…"))
        self.assertEqual((m["la_4_2"], m["dis_4_2"]), (CU_NU_STIM_INCA, ["true", "true"]))
        self.assertEqual((m["la_15"], m["dis_15"]), (CU_NU_STIM_INCA, ["true", "true"]))
        self.assertEqual((m["la_16_5"], m["cls_16_5"]), (CU_N_A_CITIT_ORB, "rau"))     # M4: fără „în 12 s”, care s-ar socoti de la clic
        self.assertEqual((m["dupa"], m["trimise"]), (["false", "false"], 1))
        self.assertEqual(self.r["mut_orb"], {"la_4_2": CU_NU_STIM_INCA, "ecou": CU_SE_APLICA})
        self.assertEqual(self.r["fara_ts"], {"dupa_200": CU_PRIMITA, "ecou": CU_SE_APLICA})     # răspunsul 200 fără timestamp

    def test_503_o_singura_reincercare(self):
        """(7) 503 înseamnă „nu s-a scris nimic”: o singură reîncercare, după ≈0,2 s."""
        a, b = self.r["r503x1"], self.r["r503"]
        self.assertEqual(a["trimise"], 2)
        self.assertEqual(a["la"][0], 0)
        self.assertTrue(190 <= a["la"][1] <= 260, a)
        self.assertEqual((a["imediat"], a["rezultat"], a["cls"]), ("Se trimite: „Amână”…", CU_PRIMITA, ""))
        self.assertEqual(b["trimise"], 2)
        self.assertEqual((b["rezultat"], b["cls"]), ("„Amână” nu s-a putut trimite. Încercați din nou.", "rau"))

    def test_raspunsuri_refuzate(self):
        """(8) 400 și 413: fără reîncercare, cu motivul serverului; eroarea de rețea: „nu s-a putut trimite”."""
        for nume, text in (("r400", "„Amână” a fost refuzată: intervenție necunoscută. Anunțați autorul proiectului."),
                           ("r413", "„Amână” a fost refuzată: cerere prea mare. Anunțați autorul proiectului."),
                           ("retea", "„Amână” nu s-a putut trimite. Încercați din nou.")):
            with self.subTest(raspuns=nume):
                r = self.r[nume]
                self.assertEqual((r["trimise"], r["rezultat"], r["cls"]), (1, text, "rau"))
    def test_r1_raspunsul_null(self):
        """(R1, după verificare) Corpul răspunsului e JSON-ul `null`: la 200, urmărirea „oarbă”, recunoscută la ecou; la 409, refuzul, cu
        codul; în ambele cazuri butoanele revin, iar pagina nu rămâne pe „Se trimite …”."""
        a = self.r["nul200"]
        self.assertEqual((a["dupa_clic"], a["cls"], a["pe_drum"]), (CU_PRIMITA, "", True))
        self.assertEqual((a["ecou"], a["dupa_1s"], a["trimise"]), (CU_SE_APLICA, ["false", "false"], 1))
        b = self.r["nul409"]
        self.assertEqual((b["dupa_clic"], b["cls"], b["pe_drum"]), ("„Amână” a fost refuzată: răspuns 409. Anunțați autorul proiectului.", "rau", False))
        self.assertEqual((b["dupa_1s"], b["trimise"]), (["false", "false"], 1))

    def test_r2_mesajul_comenzii_ramane_la_inchiderea_de_catre_pagina(self):
        """(R2, după verificare) Un sfârșit de intervenție ținut deoparte cât e deschisă confirmarea nu înlocuiește mesajul comenzii când
        pagina închide singură confirmarea (alt mod a preluat), nici la starea următoare."""
        r = self.r["r2"]
        mesaj = "Între timp a preluat „Plan de referință”. Comanda nu s-a trimis; alegeți din nou, dacă mai e nevoie."
        self.assertTrue(r["deschisa"])
        self.assertTrue(r["tinut"])
        self.assertEqual(r["la_inchidere"], {"rezultat": mesaj, "cls": "rau", "deschisa": False})
        self.assertEqual((r["starea_urmatoare"], r["a_doua"]), (mesaj, mesaj))

    def test_r3_raspunsul_venit_dupa_renuntare_nu_scrie(self):
        """(R3, după verificare) Răspunsul 200 sosit după ce modul s-a schimbat din altă parte nu mai scrie „Cerere primită …” peste
        „nu s-a mai aplicat”."""
        r = self.r["r3"]
        mesaj = "„Amână” nu s-a mai aplicat: între timp a preluat „Plan de referință”."
        self.assertEqual(r["dupa_clic"], "Se trimite: „Amână”…")
        self.assertEqual((r["dupa_schimbare"], r["dupa_raspuns"], r["la_1s"], r["trimise"]), (mesaj, mesaj, mesaj, 1))

    def test_r4_butoanele_redate_de_paza_se_armeaza_pe_loc(self):
        """(R4 și M1, după verificare) Paza laterală, pe un panou îngustat la 200 px: butoanele nu încap, deci se ascund; cu lățimea redată,
        paza le redă (prin rezultat(), în afara desenării), armate pe loc: `aria-disabled` e „true” o secundă, apoi „false”, o singură dată;
        clicul contează abia de atunci."""
        r = self.r["r4"]
        self.assertEqual(r["ascunse"], {"fara": True, "butoane": [False, False]})
        self.assertEqual(r["revenit"], {"fara": False, "butoane": [True, True], "dis": ["true", "true"]})
        self.assertEqual(r["tinta"], "cu-amana")
        self.assertEqual((r["trimise_0"], r["la_700"], r["trimise_700"]), (0, ["true", "true"], 0))
        self.assertEqual((r["la_1150"], r["schimbari"], r["trimise_1150"]), (["false", "false"], ["true", "false"], 1))

    def test_s3_modul_se_schimba_cu_interventia_pe_drum(self):
        """(5) Alt mod preia cu intervenția pe drum: mesajul adevărat, la prima stare, o singură dată; la întoarcere, fără „n-a citit”."""
        s = self.r["s3"]
        self.assertEqual(s["dupa_200"], CU_PRIMITA)
        self.assertEqual((s["manual"], s["manual_cls"], s["vizibil"]), ("„Amână” nu s-a mai aplicat: între timp a preluat „Comandă manuală”.", "rau", False))
        self.assertEqual((s["manual_14s"], s["rescrieri"]), (s["manual"], 0))
        self.assertEqual(s["inapoi"], "Conducerea a trecut la „Planul observat”.")
        self.assertEqual((s["inapoi_dis"], s["inapoi_dis_1s"]), (["true", "true"], ["false", "false"]))
        self.assertEqual(s["inapoi_texte"], ["Conducerea a trecut la „Planul observat”."])     # 13 s mai târziu: niciun „n-a citit”

    def test_k1_o_citire_ratata_nu_incheie_interventia(self):
        """(K1) O citire ratată a stării lasă intervenția pe drum, iar ecoul de la starea următoare se scrie; „Nu știm …” abia după 10 s fără
        date, ca la o comandă."""
        k = self.r["k1"]
        self.assertEqual(k["ratata"], {"rezultat": CU_PRIMITA, "cls": "", "vizibil": False, "pe_drum": True})
        self.assertEqual(k["dupa"], {"rezultat": CU_SE_APLICA, "vizibil": True, "dis": ["true", "true"]})
        self.assertEqual((k["trimise"], k["dupa_1s"]), (1, ["false", "false"]))
        z = self.r["k1_10s"]
        self.assertEqual(z["la_9"], CU_PRIMITA)
        self.assertEqual((z["la_12"], z["cls"], z["pe_drum"]), ("Nu știm dacă „Amână” s-a aplicat: simularea nu trimite date.", "rau", False))
        self.assertEqual(z["revenit"], {"rezultat": z["la_12"], "vizibil": True})

    def test_o_citire_goala_nu_aduce_alerta(self):
        """(P-a) O citire cu `simulare: null` între două stări bune (serverul n-a putut citi fișierul chiar atunci) nu aduce
        alerta și nu blochează nimic: „Ce urmează” și butoanele lui rămân, active. Citirile goale de cel puțin SIM_GOL_MS (2,5 s)
        de la ultima stare bună aduc alerta și blocarea, ca înainte; starea bună de după le ia înapoi."""
        c = self.r["citire_goala"]
        bun = {"alerte": [], "vizibil": True, "butoane": [True, True], "dis": ["false", "false"], "blocat": None, "alege": False}
        self.assertEqual(c["goala"], bun)
        self.assertEqual(c["dupa"], bun)
        g = c["goale_3s"]
        self.assertEqual(g["alerte"], ["Simularea nu mai trimite date."], g)
        self.assertEqual((g["vizibil"], g["butoane"]), (False, [False, False]), g)
        self.assertEqual(g["blocat"], "Comenzile sunt blocate: simularea nu trimite date.", g)
        self.assertTrue(g["alege"], g)
        self.assertEqual(c["revenit"], bun)

    def test_k2_intai_ecoul_simularii_apoi_mesajul_paginii(self):
        """(K2) Eroarea canalului vine cu `primeste` fals în aceeași stare: se scrie ecoul ei, nu „s-a schimbat planul”. O intervenție aplicată
        rămâne „aplicată” și când starea cu ecoul a lipsit, iar modul s-a schimbat. Fără niciun ecou și fără alt mod: un text neutru."""
        e = self.r["k2_eroare"]
        self.assertEqual(e["eroare"], {"rezultat": "„Amână” nu se poate: simularea a dat o eroare.", "cls": "rau", "vizibil": False})
        self.assertEqual(e["dupa"], {"rezultat": e["eroare"]["rezultat"], "vizibil": True})
        a = self.r["k2_aplicata"]
        self.assertEqual(a["primita"], CU_SE_APLICA)
        self.assertEqual(a["manual"], {"rezultat": f"Aplicat la 20:01:45: „Amână”, cu 15{NB}s mai târziu decât în plan.", "cls": "bun"})
        self.assertEqual(self.r["k2_neutru"], {"rezultat": "Nu știm dacă „Amână” s-a aplicat: simularea nu primește acum intervenții.", "cls": "rau"})

    def test_k3_cat_e_deschisa_confirmarea_nu_se_scrie_nimic(self):
        """(K3) Cu o confirmare deschisă, ecoul se potrivește mai departe, dar nu se scrie; la „Renunț” rămâne mesajul comenzii, iar sfârșitul
        intervenției se scrie la starea următoare. Timpul cu confirmarea deschisă nu intră în cele 12 s."""
        k = self.r["k3"]
        self.assertTrue(k["deschisa"])
        self.assertEqual(k["cat_e_deschisa"], CU_PRIMITA)
        self.assertEqual(k["dupa_renunt"], {"rezultat": CU_RENUNTAT, "cls": "", "vizibil": True})
        self.assertEqual(k["starea_urmatoare"], {"rezultat": "Prea târziu pentru „Amână”: schimbarea pornise deja.", "cls": "rau"})
        self.assertEqual(k["trimise"], 1)
        f = self.r["k3_fara_ecou"]
        self.assertEqual((f["dupa_renunt"], f["la_3s"]), (CU_RENUNTAT, CU_RENUNTAT))
        self.assertEqual((f["la_13s"], f["cls"]), (CU_N_A_CITIT, "rau"))

    def test_k5_o_eroare_din_ce_urmeaza_nu_opreste_comanda(self):
        """(K5) Cu `cuDeseneaza`, `cuPaza` și `cuAscunde` înlocuite cu funcții care aruncă, tasta 2 și „Da” trimit exact o comandă, urmărită
        până la „Aplicat”."""
        k = self.r["k5"]
        self.assertTrue(k["deschisa"])
        self.assertEqual(k["trimise"], [{"mod": "manual", "faza": 0}])
        self.assertEqual(k["dupa_da"], "Cerere primită: Comandă manuală. Așteptăm simularea…")
        self.assertRegex(k["aplicat"], r"^Aplicat la \d\d:\d\d:\d\d: Comandă manuală\.$")
        self.assertTrue(k["manual"])
        self.assertFalse(k["clasa"])                                # „Ce urmează” s-a retras
        self.assertGreater(k["aruncat"], 2)

    def test_k6_a_doua_amana_nu_e_din_alta_parte(self):
        """(K6) A doua „Amână” n-a primit încă răspunsul serverului, iar ecoul ei vine întâi: prima nu e „înlocuită … din altă parte”."""
        k = self.r["k6"]
        self.assertEqual(k["primita"], CU_SE_APLICA)
        self.assertEqual((k["trimisa"], k["dupa_ecoul_ei"]), ("Se trimite: „Amână”…", "Se trimite: „Amână”…"))
        self.assertEqual((k["la_4_2"], k["orb"]), (CU_NU_STIM_INCA, CU_DIN_NOU))

    def test_inlocuita_din_alta_parte(self):
        """(23) Altă intervenție, dată din altă parte, poartă `inlocuieste` egal cu timestamp-ul nostru: se spune o singură dată."""
        i = self.r["inlocuita"]
        self.assertEqual(i["primita"], CU_SE_APLICA)
        self.assertEqual((i["rezultat"], i["cls"], i["rescris"]), ("„Amână” a fost înlocuită de alta mai nouă, dată din altă parte.", "", False))

    def test_s4_nimic_nu_se_rescrie_sub_focus(self):
        """(14) Cât butonul are focusul, numele și descrierea lui nu se rescriu; fără focus, numele se schimbă doar când se schimbă N. Descrierile
        nu au numere. Secundele curg doar în anunț (`aria-live="off"`); vocea spune o dată direcția nouă, fără cifre."""
        f = self.r["focus"]
        self.assertEqual(f["e0"], [f"Amână cu 15{NB}s", "Amână verdele următor.", "Amână verdele următor."])
        self.assertEqual((f["e1"], f["sub_focus"]), (f["e0"], 0))   # cinci stări, cu N de la 8 la 12: nimic rescris
        self.assertEqual(f["e2"], [f"Amână cu 13{NB}s", "Amână verdele următor.", "Amână verdele următor."])
        self.assertEqual(f["fara_schimbare"], 0)                    # N a rămas 13
        v = self.r["voce"]
        self.assertEqual(v, {"text": "Urmează: verde pe Magheru și Lascăr Catargiu.", "la_schimbare": 1, "dupa": 1})
        self.assertNotRegex(v["text"], r"\d")

    def test_starea_veche_si_anuntul_lipsa(self):
        """(16) Starea veche de 3 s ori mai mult: o notă gri, fără butoane, banda neschimbată; anunțul lipsă ori nevalid: la fel, cu alt text."""
        v = self.r["vechi"]
        self.assertEqual((v["la_2_5"]["anunt"], v["la_2_5"]["gri"], v["la_2_5"]["butoane"]), (f"Urmează: verde pe Magheru și Lascăr Catargiu, peste ≈38{NB}s.", False, [True, True]))
        self.assertEqual((v["la_3_2"]["anunt"], v["la_3_2"]["gri"], v["la_3_2"]["butoane"], v["la_3_2"]["banda_h"]), ("Simularea nu răspunde de câteva secunde.", True, [False, False], self.r["h"]["cu"]))
        for nume in ("fara_anunt", "indice_rau", "secunde_rele"):
            with self.subTest(stare=nume):
                self.assertEqual((v[nume]["anunt"], v[nume]["gri"], v[nume]["butoane"], v[nume]["banda_h"], v[nume]["vizibil"]), ("Ce urmează nu se poate spune acum.", True, [False, False], self.r["h"]["cu"], True))
        self.assertEqual((v["inapoi"]["gri"], v["inapoi"]["butoane"]), (False, [True, True]))

    def test_s1_dupa_o_comanda_nereusita_grupul_revine(self):
        """(3) După o comandă de la M3 care n-a ajuns, a fost refuzată ori n-a fost citită 10 s, „Ce urmează” revine singur: armat, apoi activ."""
        s = self.r["s1"]
        self.assertEqual((s["inainte"]["vizibil"], s["inainte"]["dis"]), (True, ["false", "false"]))
        self.assertEqual(s["imediat"], {"vizibil": False, "clasa": False})          # dispare în același pas cu confirmarea
        for nume, text in (("retea", "nu a ajuns la calculatorul dispeceratului"), ("refuz", "a refuzat comanda")):
            with self.subTest(comanda=nume):
                self.assertIn(text, s[nume]["rezultat"])
                self.assertEqual((s[nume]["vizibil"], s[nume]["butoane"], s[nume]["dis"]), (True, [True, True], ["true", "true"]), s[nume])
                self.assertEqual(s[nume + "_1s"]["dis"], ["false", "false"])
        self.assertEqual(s["in_curs"], {"vizibil": False, "rezultat": "Cerere primită: Comandă manuală. Așteptăm simularea…"})
        self.assertIn("n-a citit comanda „Comandă manuală”", s["necitita"]["rezultat"])
        self.assertTrue(s["necitita"]["vizibil"], s["necitita"])           # chiar la citirea care încheie comanda (vezi TestIntoarcereaInPlan)
        self.assertTrue(s["necitita_stare"]["vizibil"], s["necitita_stare"])
        self.assertEqual(s["necitita_1s"]["dis"], ["false", "false"])

    def test_da_cu_interventia_pe_drum(self):
        """(21) „Da” pe o confirmare, cu o intervenție pe drum: mesajele sunt doar ale comenzii, iar răspunsul întârziat al intervenției nu
        mai scrie nimic."""
        d = self.r["da_pe_drum"]
        self.assertEqual(d["trimisa"], "Se trimite: „Amână”…")
        self.assertEqual((d["dupa_da"], d["dupa_raspuns"]), ("Cerere primită: Comandă manuală. Așteptăm simularea…",) * 2)
        self.assertFalse(d["pe_drum"])
        self.assertRegex(d["aplicat"], r"^Aplicat la .*: Comandă manuală\.$")
        self.assertEqual(d["texte"], [d["aplicat"]])                # 14 s mai târziu: nimic despre „Amână”
        self.assertEqual((d["interventii"], d["comenzi"]), (1, [{"mod": "manual", "faza": 0}]))


@unittest.skipUnless(Path(C.CHROME).exists(), "Chrome nu e instalat aici")
class TestCeUrmeazaAsezare(unittest.TestCase):
    """Așezarea, la ferestrele laptopului de la demonstrație (1536×730, 1536×700) și la 1366×641 și 1280×720: același drum al comenzii de la M3,
    cu și fără cheia `urmeaza` în stare. Cerința H1: în stările în care „Ce urmează” nu se vede (confirmarea deschisă, comanda în curs,
    „Comandă manuală”), nicio cutie a drumului comenzii și nici `scrollY` nu se mută cu peste 0,5 px."""

    ECRANE = ((1536, 730), (1536, 700), (1366, 641), (1280, 720))
    LAPTOP = ((1536, 730), (1536, 700))
    MICI = ((1200, 720), (1024, 768), (390, 844))
    ASCUNS = ("preluare", "preluare_iar", "dupa_da_imediat", "dupa_da", "manual", "directie_in_curs", "directie", "revenire", "revenire_dupa_da", "esec_confirm")
    PRAG = 0.5

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)      # și când scenariul eșuează în setUpClass
        cls.r, cls.m = {}, {}
        for scenariu, ecrane, unde in ((CU_DRUM, cls.ECRANE, cls.r), (CU_MICI, cls.MICI, cls.m)):
            for w, h in ecrane:
                for v in ("cu", "fara"):
                    dosar = cls.d / f"{w}x{h}_{v}"
                    dosar.mkdir()
                    unde[(w, h, v)] = ruleaza_pagina(dosar, pagina_cu(scenariu, v), buget_ms=300000, ecran=(w, h))

    def test_h1_drumul_comenzii_nu_se_muta(self):
        """(2) La cele patru ferestre, în fiecare stare în care „Ce urmează” nu se vede."""
        for w, h in self.ECRANE:
            cu, fara = self.r[(w, h, "cu")], self.r[(w, h, "fara")]
            self.assertEqual((cu["ecran"], fara["ecran"]), ([w, h], [w, h]))
            for stare in self.ASCUNS:
                with self.subTest(ecran=(w, h), stare=stare):
                    self.assertFalse(cu[stare]["cu"]["vizibil"], stare)
                    d = mutari(cu[stare], fara[stare])
                    self.assertLessEqual(max(d.values()), self.PRAG, d)
            for stare in ("dupa_da", "directie_in_curs", "revenire_dupa_da", "esec"):
                self.assertEqual(cu[stare]["trimise"], fara[stare]["trimise"])       # aceleași comenzi au plecat
            fara_ora = lambda r: [re.sub(r"\d\d:\d\d:\d\d", "hh:mm:ss", r[s]["rezultat"]["text"]) for s in self.ASCUNS[2:]]
            self.assertEqual(fara_ora(cu), fara_ora(fara))            # aceleași texte, de la „Da” încolo (ora din „Aplicat la …” e a rulării)

    def test_confirmarea_si_directiile_raman_in_fereastra(self):
        """(H1) La 1536×730 și 1536×700, după derularea pe care pagina o face singură: confirmarea întreagă în fereastră la fiecare deschidere,
        iar în „Comandă manuală”, butoanele direcțiilor, în fereastră."""
        for w, h in self.LAPTOP:
            cu = self.r[(w, h, "cu")]
            for stare in ("preluare", "preluare_iar", "revenire", "esec_confirm"):
                with self.subTest(ecran=(w, h), stare=stare):
                    s = cu[stare]
                    self.assertTrue(s["confirm"]["deschisa"])
                    self.assertGreaterEqual(s["confirm"]["sus"], 0, s)
                    self.assertLessEqual(s["confirm"]["jos"], s["vh"] + 1, s)
                    self.assertLessEqual(s["da"]["jos"], s["vh"], s)
            for stare in ("manual", "directie_in_curs", "directie"):
                with self.subTest(ecran=(w, h), stare=stare):
                    s = cu[stare]
                    self.assertEqual(len(s["faze"]), 3)
                    for b in s["faze"]:
                        self.assertGreaterEqual(b["sus"], 0, s)
                        self.assertLessEqual(b["jos"], s["vh"] + 1, s)

    def test_rezultatul_tine_doua_randuri(self):
        """Prețul, măsurat: cu „Ce urmează”, panoul are în plus rândul anunțului, butoanele și golurile lor, iar #rezultat ține loc pentru două
        rânduri (fără „Ce urmează”, unul, cât nu s-a dat nicio comandă). Doar ce e sub #rezultat coboară; coloana schemei și schema nu se mută.
        După comenzi (`.urmarire` la amândouă), #rezultat ține două rânduri și fără cheie: diferența rămâne doar grupul. Sub 1536 px, unde
        comanda (coloanele 8–12) e mai îngustă și cel mai lung text urmărit are trei rânduri, locul e de trei rânduri (4,35 em), nu de două."""
        for w, h in self.ECRANE:
            loc = 2.9 if w >= 1536 else 4.35                                  # locul lui #rezultat, în em, cu „Ce urmează” ori după o comandă
            with self.subTest(ecran=(w, h)):
                cu, fara = self.r[(w, h, "cu")], self.r[(w, h, "fara")]
                h_cu, h_fara, h1 = cu["inceput"]["banda"]["h"], fara["inceput"]["banda"]["h"], cu["h1"]
                self.assertGreater(h_cu, h_fara)
                grupul = h1["rand"]["h"] + h1["butoane"]["h"] + 2 * 6         # rândul anunțului, butoanele și cele două goluri ale panoului
                self.assertAlmostEqual(h_cu - h_fara, grupul + (loc - 1.45) * 15, delta=1)
                d = mutari(cu["inceput"], fara["inceput"])
                self.assertAlmostEqual(d["cine"], h_cu - h_fara, delta=1)
                self.assertLessEqual(d["col"], self.PRAG, d)
                self.assertLessEqual(d["svg"], self.PRAG, d)
                rz = lambda r: r["inceput"]["rezultat"]["jos"] - r["inceput"]["rezultat"]["sus"]
                self.assertAlmostEqual(rz(cu), loc * 15, delta=1)
                self.assertAlmostEqual(rz(fara), 1.45 * 15, delta=1)
                d2 = mutari(cu["program2"], fara["program2"])           # după întoarcerea pe „Planul observat”: grupul se vede
                self.assertTrue(cu["program2"]["cu"]["vizibil"])
                self.assertLessEqual(d2["col"], self.PRAG, d2)
                self.assertLessEqual(d2["svg"], self.PRAG, d2)
                self.assertAlmostEqual(d2["cine"], grupul, delta=1)

    def test_s2_prima_interventie_nu_misca_pagina(self):
        """(4) Pe pagina abia deschisă: panoul (H_CU), coloana schemei, butonul și `scrollY` sunt aceleași înainte de clic, la „Se trimite”,
        la „Cerere primită”, la ecou, la cel mai lung ecou și la cel mai lung mesaj al serverului."""
        for w, h in self.ECRANE:
            with self.subTest(ecran=(w, h)):
                p = self.r[(w, h, "cu")]["s2"]["pasi"]
                self.assertEqual(len(p), 6)
                self.assertEqual([x["banda_h"] for x in p], [self.r[(w, h, "cu")]["inceput"]["banda"]["h"]] * 6, p)   # H_CU
                self.assertEqual(len({x["col_sus"] for x in p}), 1, p)
                self.assertEqual({x["y"] for x in p}, {0}, p)
                self.assertEqual(len({x["amana_st"] for x in p}), 1, p)      # butonul rămâne sub cursor
                self.assertEqual([x["butoane"] for x in p], [[True, True]] * 6, p)   # niciun mesaj al intervențiilor nu ascunde butoanele
                self.assertEqual([x["rezultat"] for x in p[:4]], ["", "Se trimite: „Amână”…", CU_PRIMITA, CU_SE_APLICA])
                self.assertLessEqual(p[5]["randuri"], 2)

    def test_dublu_clic_o_singura_cerere(self):
        """(9) Două clicuri la punct, la 10 ms, pe „Amână”: amândouă nimeresc butonul, pleacă o singură cerere, cu corpul `{"tip": "amana"}`;
        un clic pe „Schimbă acum” cât prima e pe drum nu trimite nimic."""
        for w, h in self.ECRANE:
            with self.subTest(ecran=(w, h)):
                s = self.r[(w, h, "cu")]["s2"]
                self.assertEqual(s["tinte"], ["cu-amana", "cu-amana", "cu-schimba"])
                self.assertEqual(s["sub_cursor"], "cu-amana")
                self.assertEqual((s["pe_drum"], s["corp"]), (1, [["tip", "amana"]]))
                self.assertEqual(s["pasi"][1]["dis"], ["true", "true"])      # inactive chiar din pasul clicului

    def test_confirmarea_ascunde_grupul(self):
        """(20) Tasta 2 cu „Ce urmează” pe ecran: grupul nu mai are cutie, iar pagina e, cutie cu cutie, cea fără cheia `urmeaza`; un clic unde
        era butonul nu trimite nimic; la „Renunț”, grupul revine, armat, iar panoul are din nou înălțimea de la pornire (H_CU)."""
        for w, h in self.ECRANE:
            with self.subTest(ecran=(w, h)):
                c, fara = self.r[(w, h, "cu")]["confirmare"], self.r[(w, h, "fara")]
                h_cu = self.r[(w, h, "cu")]["inceput"]["banda"]["h"]
                self.assertEqual((c["inainte"]["vizibil"], c["inainte"]["banda_h"]), (True, h_cu))
                self.assertIsNone(c["rand"])
                self.assertIsNone(c["butoane"])
                self.assertLessEqual(max(mutari(c["stare"], fara["preluare"]).values()), self.PRAG)
                self.assertEqual(c["trimise"], 0)
                i = c["inchisa"]
                self.assertEqual((i["vizibil"], i["dis"]), (True, ["true", "true"]), i)
                self.assertAlmostEqual(i["banda_h"], h_cu, delta=1)                      # nu mai e nicio listă deschisă: H_CU
                self.assertEqual((c["trimise_imediat"], c["dupa_1s"]), (0, ["false", "false"]))

    def test_k4_dublul_clic_pe_comanda_manuala(self):
        """(K4) Sub „Planul observat”, cu „Ce urmează” pe ecran, la deschiderea confirmării grupul se ascunde, iar „Comandă manuală” urcă sub
        cursor. Al doilea clic al unui dublu clic (la 10 ms, la punct), în șase locuri pe înălțimea butonului, nu nimerește niciun buton de mod
        și niciun buton al confirmării: confirmarea rămâne deschisă, pe modul primului clic, și nu pleacă nicio comandă. După 700 ms, butonul
        și confirmarea primesc din nou clicuri."""
        for w, h in self.ECRANE:
            r = self.r[(w, h, "cu")]
            k = r["k4"]
            h_cu = r["confirmare"]["inchisa"]["banda_h"]             # panoul de la pornire, după „Renunț”
            self.assertEqual((len(k["lista"]), k["comenzi"]), (6, 0))
            for x in k["lista"]:
                with self.subTest(ecran=(w, h), buton=x["k"], loc=x["f"]):
                    self.assertAlmostEqual(x["banda0"], h_cu, delta=0.5, msg=x)
                    self.assertLess(x["sus1"], x["sus0"], x)                             # butonul chiar a urcat
                    self.assertEqual((x["t1"], x["c1"], x["d1"]), ("b-alege", "manual", True), x)
                    self.assertEqual((x["pe"], x["pe_confirm"]), ("none", "none"), x)
                    self.assertFalse(x["t2"].startswith("mod:"), x)
                    self.assertNotIn(x["t2"], ("da", "nu", "revino", "b-alege"), x)
                    self.assertEqual((x["c2"], x["deschisa"]), (x["k"], True), x)
            self.assertEqual((k["dupa"], k["revino"], k["confirm"]), ("auto", "auto", "auto"))

    def test_cele_cinci_nume(self):
        """(22) Cu fiecare dintre cele cinci nume și 399 s: anunțul pe un rând, în panou, panoul la fel, butoanele în același loc."""
        for w, h in self.ECRANE:
            with self.subTest(ecran=(w, h)):
                n = self.r[(w, h, "cu")]["nume"]
                self.assertEqual(len(n), 5)
                self.assertEqual([x["randuri"] for x in n], [1] * 5, n)
                self.assertEqual([x["banda_h"] for x in n], [self.r[(w, h, "cu")]["inceput"]["banda"]["h"]] * 5, n)   # H_CU
                self.assertLessEqual(max(x["amana_st"] for x in n) - min(x["amana_st"] for x in n), self.PRAG, n)
                for x in n:
                    self.assertLessEqual(x["dr"], x["banda_dr"] - 16, x)              # anunțul încape în panou, în marginea lui
                self.assertEqual(n[3]["text"], f"Urmează: verde pe Magheru–Catargiu, prin centru, peste ≈399{NB}s.")

    def test_notele_din_locul_butoanelor(self):
        """(13) După codul din anunț: butonul ori nota care spune de ce lipsește; locul are aceeași lățime cu butonul și cu nota, #rezultat
        începe în același loc, panoul rămâne H_CU."""
        for w, h in self.ECRANE:
            r = self.r[(w, h, "cu")]
            T, lista = r["texte"], r["coduri"]
            baza = lista[0]
            self.assertEqual((baza["amana"], baza["schimba"], baza["note"]), (f"Amână cu 15{NB}s", "Schimbă acum", {"amana": None, "schimba": None, "grup": None}))
            for x in lista:
                with self.subTest(ecran=(w, h), coduri=(x["ca"], x["cs"])):
                    self.assertEqual(x["banda_h"], r["inceput"]["banda"]["h"], x)     # H_CU
                    self.assertAlmostEqual(x["rez_st"], baza["rez_st"], delta=self.PRAG)
                    self.assertAlmostEqual(x["butoane"], baza["butoane"], delta=self.PRAG)
                    self.assertLessEqual(x["randuri"], 2, x)
                    if x["ca"] == x["cs"] and x["ca"] in T["grup"]:        # același motiv de etapă: o singură notă, în locul ambelor
                        self.assertEqual((x["amana"], x["schimba"], x["note"]), (None, None, {"amana": None, "schimba": None, "grup": T["grup"][x["ca"]]}))
                        continue
                    self.assertAlmostEqual(x["loc_amana"], baza["loc_amana"], delta=self.PRAG)
                    self.assertAlmostEqual(x["loc_schimba"], baza["loc_schimba"], delta=self.PRAG)
                    self.assertIsNone(x["note"]["grup"])
                    for k, cod in (("amana", x["ca"]), ("schimba", x["cs"])):
                        if cod == "ok":
                            self.assertIsNotNone(x[k])
                            self.assertIsNone(x["note"][k])
                        else:
                            self.assertIsNone(x[k])
                            self.assertEqual(x["note"][k], T["nota"][k].get(cod, T["nota"]["alta"]))
            self.assertEqual(next(x for x in lista if x["ca"] == "ceva_nou")["note"]["amana"], "Nu se poate acum")
            self.assertEqual(T["nota"]["amana"]["verde_maxim"], "Nu se mai poate amâna")
            self.assertEqual(T["grup"]["schimbare_pornita"], "Schimbarea a pornit: butoanele revin după ea.")

    def test_paza_la_mesaj_lung(self):
        """(17) Cu fiecare mesaj al intervențiilor și al comenzii de la M3 în #rezultat, sub „Planul observat”: panoul nu iese lateral și
        niciun mesaj nu ascunde butoanele (panoul are lățimea lui, iar #rezultat crește în jos); anunțul rămâne, iar la mesajul următor
        butoanele sunt tot acolo. Mesajele intervențiilor încap în două rânduri și țin panoul la aceeași înălțime."""
        for w, h in ((1536, 730), (1366, 641), (1280, 720)):
            for varianta in ("fara_revino",):
                m = self.r[(w, h, "cu")]["mesaje"][varianta]
                self.assertIsNone(m["revino"])
                self.assertEqual(len(m["lista"]), 77)
                for x in m["lista"]:
                    with self.subTest(ecran=(w, h), varianta=varianta, mesaj=x["id"]):
                        self.assertEqual((x["fara_butoane"], x["butoane"]), (False, [True, True]), x)
                        self.assertFalse(x["lat"], x)
                        self.assertTrue(x["vizibil"], x)                       # anunțul rămâne
                        self.assertEqual(x["revin"], [True, True], x)
                        if x["id"].startswith("cu_"):
                            self.assertLessEqual(x["randuri"], 2, x)
                with self.subTest(ecran=(w, h), varianta=varianta):
                    self.assertEqual(len({x["h"] for x in m["lista"] if x["id"].startswith("cu_")}), 1, m["lista"])   # aceeași înălțime la toate mesajele intervențiilor

    def test_latimi_mici(self):
        """(18) La 1200×720, 1024×768 și 390×844: nimic nu iese din pagină pe orizontală; anunțul și butoanele se văd și nu se suprapun; cu
        confirmarea deschisă, pagina e cea fără cheia `urmeaza`."""
        for w, h in self.MICI:
            with self.subTest(ecran=(w, h)):
                cu, fara = self.m[(w, h, "cu")], self.m[(w, h, "fara")]
                for stare in ("program", "preluare", "renuntat", "interventie"):
                    self.assertLessEqual(cu[stare]["doc"]["sw"], cu[stare]["doc"]["cw"], stare)
                g = cu["program"]["cu"]
                self.assertTrue(g["vizibil"] and g["anunt"] and g["amana"]["arata"] and g["schimba"]["arata"], g)
                a, b = g["anunt"], g["butoane"]
                self.assertLessEqual(a["jos"], b["sus"] + 0.5, g)                 # anunțul stă deasupra butoanelor
                self.assertGreaterEqual(a["st"], 0)
                self.assertLessEqual(b["dr"], w)
                self.assertFalse(cu["preluare"]["cu"]["vizibil"])
                self.assertLessEqual(max(mutari(cu["preluare"], fara["preluare"]).values()), self.PRAG)
                self.assertEqual((cu["tinta"], cu["trimise"]), ("cu-amana", 1))
                self.assertEqual(cu["interventie"]["rezultat"]["text"], CU_PRIMITA)


@unittest.skipUnless(Path(C.CHROME).exists(), "Chrome nu e instalat aici")
class TestCeUrmeazaMausAdevarat(unittest.TestCase):
    """Paza la dublu clic a butoanelor „Ce urmează”, cu evenimente de maus adevărate (`isTrusted`), date prin protocolul de depanare al lui
    Chrome, pe pagina încărcată direct, la 1536×730 și 1536×700, cu ceasul adevărat."""

    ECRANE = ((1536, 730), (1536, 700))

    @staticmethod
    def gesturi(ws) -> dict:
        import time
        o = {}
        ws.js("__H.pune({},__H.URM_NU)")                             # grupul dispare și reapare: butoanele sunt armate o secundă
        ws.js("__H.pune({},__H.URM(1,41))")
        ax, ay = ws.js("__H.mijloc(document.getElementById('cu-amana'))")
        sx, sy = ws.js("__H.mijloc(document.getElementById('cu-schimba'))")
        ws.clic(ax, ay)
        o["armare"] = {"dupa": ws.js("__H.scurt()"), "clicuri": ws.js("__clk.filter(e=>e.tip=='click')")}
        time.sleep(1.3)
        o["inainte"] = ws.js("__H.scurt()")
        ws.js("__clk.length=0")
        ws.clic(ax, ay, 2)                                           # dublu clic adevărat pe „Amână”
        time.sleep(0.15)
        o["dublu_amana"] = {"dupa": ws.js("__H.scurt()"), "evenimente": ws.js("__clk.filter(e=>e.tip=='click'||e.tip=='dblclick')")}
        ws.clic(sx, sy)                                              # un clic adevărat pe „Schimbă acum”, cât „Amână” e pe drum
        time.sleep(0.1)
        o["pe_drum"] = ws.js("__H.scurt()")
        ws.js("(async()=>{ const t=__intv[__intv.length-1].timestamp; await __H.pune({timp_sim:502,verde_s:11},__H.cuEc(__H.URM(1,54,{amanat_s:15,daca_amana_s:69}),'interventie',__H.ECOU({timestamp:t}))) })()")
        o["dupa_ecou"] = ws.js("__H.scurt()")
        time.sleep(1.3)
        ws.js("__clk.length=0")
        ws.clic(sx, sy, 2)                                           # după ecou și o secundă: dublu clic adevărat pe „Schimbă acum”
        time.sleep(0.15)
        o["dublu_schimba"] = {"dupa": ws.js("__H.scurt()"), "evenimente": ws.js("__clk.filter(e=>e.tip=='click'||e.tip=='dblclick')")}
        # A2: un clic adevărat pe „Amână” îi dă focusul; apoi „Amână” dispare (verdele maxim), iar focusul trece pe anunț, fără chenar
        ws.js("__H.pune({timp_sim:504,verde_s:13},__H.URM(1,52))")
        ax, ay = ws.js("__H.mijloc(document.getElementById('cu-amana'))")
        ws.clic(ax, ay)
        time.sleep(0.1)
        o["focus_maus"] = {"inainte": ws.js("document.activeElement.id")}
        ws.js("__H.pune({timp_sim:505,verde_s:14},__H.URM(1,51,{amanare:'verde_maxim',daca_amana_s:null}))")
        time.sleep(0.1)
        o["focus_maus"].update(ws.js("({focus:document.activeElement.id,contur:getComputedStyle(document.getElementById('cu-anunt')).outlineStyle,"
                                     "amana_ascuns:document.getElementById('cu-amana').getClientRects().length===0})"))
        # F2: un clic adevărat pe „Amână” (în secunda de armare, deci nu trimite nimic) îi dă focusul; apoi grupul „Ce urmează” dispare
        # (cuStinge): focusul trece pe rândul rezultatului, fără chenar
        ws.js("__H.pune({timp_sim:506,verde_s:15},__H.URM_NU)")
        ws.js("__H.pune({timp_sim:507,verde_s:16},__H.URM(1,50))")
        ax, ay = ws.js("__H.mijloc(document.getElementById('cu-amana'))")
        ws.clic(ax, ay)
        time.sleep(0.1)
        o["stins"] = {"inainte": ws.js("document.activeElement.id")}
        ws.js("__H.pune({timp_sim:508,verde_s:17},__H.URM_NU)")
        time.sleep(0.1)
        o["stins"].update(ws.js("(()=>{ const a=document.activeElement; return {focus:a.id,fv:a.matches(':focus-visible'),contur:getComputedStyle(a).outlineStyle,"
                                "grup:document.getElementById('banda').classList.contains('cu-vizibil')} })()"))
        return o

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)      # și când Chrome nu pornește
        cls.r = {}
        for w, h in cls.ECRANE:
            (cls.d / str(h)).mkdir()
            cls.r[(w, h)] = ruleaza_cu_maus(cls.d / str(h), pagina_cu(CU_MAUS), (w, h), cls.gesturi)

    def test_dublul_clic_adevarat_trimite_o_singura_cerere(self):
        for ecran, r in self.r.items():
            with self.subTest(ecran=ecran):
                self.assertEqual(r["inainte"]["ecran"], list(ecran))
                a = r["armare"]                                      # clicul adevărat din prima secundă de după reapariție: nimic
                self.assertEqual([(e["adevarat"], e["tinta"]) for e in a["clicuri"]], [(True, "cu-amana")])
                self.assertEqual(a["dupa"]["trimise"], [])
                self.assertEqual(r["inainte"]["dis"], ["false", "false"])
                d = r["dublu_amana"]
                self.assertEqual([(e["tip"], e["adevarat"], e["tinta"]) for e in d["evenimente"]], [("click", True, "cu-amana"), ("click", True, "cu-amana"), ("dblclick", True, "cu-amana")])
                self.assertEqual(d["dupa"]["trimise"], [["tip", "amana"]])                # o singură cerere, cu o singură cheie
                self.assertEqual(d["dupa"]["dis"], ["true", "true"])
                self.assertEqual((d["dupa"]["banda_h"], d["dupa"]["col_sus"], d["dupa"]["y"]), (r["inainte"]["banda_h"], r["inainte"]["col_sus"], r["inainte"]["y"]))   # nimic nu s-a mișcat sub cursor
                self.assertTrue(r["inainte"]["vizibil"])
                self.assertEqual(r["pe_drum"]["trimise"], [["tip", "amana"]])            # cât prima e pe drum, a doua nu pleacă
                self.assertEqual((r["dupa_ecou"]["rezultat"], r["dupa_ecou"]["dis"]), (CU_SE_APLICA, ["true", "true"]))
                s = r["dublu_schimba"]
                self.assertEqual([(e["tip"], e["adevarat"], e["tinta"]) for e in s["evenimente"]], [("click", True, "cu-schimba"), ("click", True, "cu-schimba"), ("dblclick", True, "cu-schimba")])
                self.assertEqual(s["dupa"]["trimise"], [["tip", "amana"], ["tip", "schimba"]])

    def test_focusul_mutat_dupa_un_clic_de_maus_fara_chenar(self):
        """(A2) După un clic adevărat de maus pe „Amână”, butonul dispare (verdele maxim): focusul trece pe anunț, dar anunțul nu
        desenează chenarul albastru (`:focus-visible`, nu `:focus`)."""
        for ecran, r in self.r.items():
            with self.subTest(ecran=ecran):
                f = r["focus_maus"]
                self.assertEqual(f["inainte"], "cu-amana", f)
                self.assertTrue(f["amana_ascuns"], f)
                self.assertEqual(f["focus"], "cu-anunt", f)
                self.assertEqual(f["contur"], "none", f)

    def test_dupa_grupul_stins_cu_mausul_rezultatul_fara_chenar(self):
        """(F2) După un clic adevărat de maus pe „Amână”, grupul „Ce urmează” dispare (cuStinge): focusul trece pe #rezultat, fără
        :focus-visible și fără chenar."""
        for ecran, r in self.r.items():
            with self.subTest(ecran=ecran):
                f = r["stins"]
                self.assertEqual((f["inainte"], f["focus"], f["fv"], f["contur"], f["grup"]), ("cu-amana", "rezultat", False, "none", False), f)


# Chenarul focusului. La tastatură, fără maus (clicuri și focus din script, ca în celelalte scenarii): focusul
# mutat de pagină pe rândul rezultatului și pe mesajul de blocare e :focus-visible și poartă chenarul paginii, nu pe cel al browserului, iar
# chenarul nu e tăiat de niciun părinte. `contur(id)`: focusul, :focus-visible, chenarul calculat, părinții care l-ar tăia.
FOCUS_TASTATURA = r"""
const contur=id=>{ const e=$(id), s=getComputedStyle(e), r=R(e), m=parseFloat(s.outlineWidth)+parseFloat(s.outlineOffset), taiat=[];
  for(let p=e.parentElement;p&&p!==document.documentElement;p=p.parentElement){ const q=getComputedStyle(p);
    if(q.overflowX!="visible"||q.overflowY!="visible"||q.clipPath!="none"||/paint|strict|content/.test(q.contain)){ const b=R(p);
      if(r.left-m<b.left+parseFloat(q.borderLeftWidth)||r.right+m>b.right-parseFloat(q.borderRightWidth)||r.top-m<b.top+parseFloat(q.borderTopWidth)||r.bottom+m>b.bottom-parseFloat(q.borderBottomWidth))
        taiat.push(p.id||p.className||p.tagName) } }
  return {focus:focus(),fv:e.matches(":focus-visible"),stil:s.outlineStyle,latime:s.outlineWidth,culoare:s.outlineColor,departe:s.outlineOffset,taiat,
    in_ecran:r.left-m>=0&&r.top-m>=0&&r.right+m<=innerWidth&&r.bottom+m<=innerHeight} };
rez.albastru=(()=>{ const i=document.createElement("i"); i.style.color="var(--albastru)"; document.body.appendChild(i); const c=getComputedStyle(i).color; i.remove(); return c })();
$("b-alege").click(); await asteapta(60); rez.confirm=focus();
$("da").click(); await asteapta(80); rez.rezultat=contur("rezultat");
$("b-alege").focus(); rez.inainte_blocat=focus();
__st(null,null); simPrimitLa-=SIM_GOL_MS;   // citiri goale de cel puțin SIM_GOL_MS: blocarea
await actualizeaza(); await asteapta(40); rez.blocat=Object.assign(contur("blocat"),{text:$("blocat").textContent});
// legătura camerei („Deschide pe webcamromania.ro”), cu playerul de probă (o adresă data:, nimic din rețea): focusul mutat pe ea din script, fără maus
CAM_ADRESA="data:text/html,<p>player</p>"; $("cam-comuta").click(); await asteapta(500); rez.cam_stare=$("camera").dataset.stare;
$("cam-legatura").focus(); await asteapta(20); rez.legatura=contur("cam-legatura");
"""
# cu mausul (protocolul de depanare): elementul în focus, :focus-visible și chenarul lui
FOCUS_JS = ("(()=>{ const a=document.activeElement, s=getComputedStyle(a); return {focus:a.id||a.tagName,fv:a.matches(':focus-visible'),"
            "stil:s.outlineStyle,latime:s.outlineWidth,text:a.id=='cam-comuta'?a.textContent:null,rezultat:document.getElementById('rezultat').textContent,"
            "confirm:document.getElementById('confirm').classList.contains('vizibil'),camera:document.getElementById('camera').dataset.stare} })()")


@unittest.skipUnless(Path(C.CHROME).exists(), "Chrome nu e instalat aici")
class TestChenarulFocusului(unittest.TestCase):
    """Focusul mutat de pagină, la 1536×730: cu mausul adevărat (evenimente `isTrusted`, prin protocolul de depanare), niciun chenar; la
    tastatură (fără maus), chenarul paginii (3px, plin, albastru), și pe `#rezultat`, și pe `#blocat`."""

    ECRAN = (1536, 730)

    @staticmethod
    def gesturi(ws) -> dict:
        import time
        o = {}
        x, y = ws.js("__H.mijloc(document.getElementById('cam-ascunde'))")
        ws.clic(x, y)                                                # „Ascunde”: focusul trece pe „Arată”
        time.sleep(0.15)
        o["ascunde"] = ws.js(FOCUS_JS)
        x, y = ws.js("__H.mijloc(document.getElementById('b-alege'))")
        ws.clic(x, y)                                                # „Comandă manuală”: confirmarea preluării
        time.sleep(0.9)                                              # cât ține paza confirmării (CU_PAZA_MS), plus o margine
        o["deschisa"] = ws.js(FOCUS_JS)
        x, y = ws.js("__H.mijloc(document.getElementById('nu'))")
        ws.clic(x, y)                                                # „Renunț”: focusul se întoarce la butonul care a deschis-o
        time.sleep(0.15)
        o["renunt"] = ws.js(FOCUS_JS)
        x, y = ws.js("__H.mijloc(document.getElementById('b-alege'))")
        ws.clic(x, y)
        time.sleep(0.9)
        x, y = ws.js("__H.mijloc(document.getElementById('da'))")
        ws.clic(x, y)                                                # „Da, preiau comanda”: focusul pe rândul rezultatului
        time.sleep(0.2)
        o["da"] = ws.js(FOCUS_JS)
        time.sleep(0.8)                                              # paza comenzii manuale după „Da” (700 ms) a trecut
        x, y = ws.js("__H.mijloc(document.getElementById('b-alege'))")
        ws.clic(x, y)
        time.sleep(0.9)
        o["deschisa_iar"] = ws.js(FOCUS_JS)
        # între timp preia alt mod, din afara ecranului: pagina închide confirmarea, iar butonul care a deschis-o nu se mai vede („Comandă
        # manuală” apare doar sub „Planul observat”), deci focusul trece pe rândul rezultatului
        ws.js("(async()=>{ __st(__CAM,Object.assign(JSON.parse(JSON.stringify(__SIM_PASI)),{mod:'fix',mod_program:null})); await actualizeaza() })()")
        time.sleep(0.15)
        o["inchisa_de_pagina"] = ws.js(FOCUS_JS)
        # o legătură (cea din subsol) apăsată cu mausul: primește focusul, fără chenar; deschiderea ei e oprită în pagină (nicio cerere, nicio filă)
        ws.js("document.addEventListener('click',e=>{ if(e.target.closest&&e.target.closest('a')) e.preventDefault() },true)")
        x, y = ws.js("__H.mijloc(document.querySelector('footer a'))")
        ws.clic(x, y)
        time.sleep(0.15)
        o["legatura"] = ws.js("(()=>{ const a=document.activeElement, s=getComputedStyle(a); return {focus:a.tagName,in_subsol:!!a.closest('footer'),"
                              "fv:a.matches(':focus-visible'),stil:s.outlineStyle,pagina:location.protocol,"
                              "clic:__clk.filter(e=>e.tip=='click').slice(-1).map(e=>[e.adevarat,e.tinta])} })()")
        return o

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)      # și când Chrome nu pornește
        (cls.d / "maus").mkdir()
        (cls.d / "taste").mkdir()
        cls.maus = ruleaza_cu_maus(cls.d / "maus", pagina_cu(CU_MAUS), cls.ECRAN, cls.gesturi)
        cls.taste = ruleaza_pagina(cls.d / "taste", pagina_cu(FOCUS_TASTATURA), ecran=cls.ECRAN)

    def fara_chenar(self, f: dict, tinta: str) -> None:
        self.assertEqual((f["focus"], f["fv"], f["stil"]), (tinta, False, "none"), f)

    def test_ascunde_cu_mausul_arata_fara_chenar(self):
        """(c1) După un clic de maus pe „Ascunde”, focusul e pe „Arată” (#cam-comuta), fără :focus-visible și fără chenar."""
        f = self.maus["ascunde"]
        self.fara_chenar(f, "cam-comuta")
        self.assertEqual((f["camera"], f["text"]), ("ascunsa", "Arată"), f)

    def test_dupa_comanda_cu_mausul_rezultatul_fara_chenar(self):
        """(c2) Cu mausul: „Comandă manuală” și „Da, preiau comanda” duc focusul pe #rezultat, fără :focus-visible și fără chenar."""
        self.assertEqual((self.maus["deschisa"]["focus"], self.maus["deschisa"]["fv"], self.maus["deschisa"]["confirm"]), ("confirm", False, True))
        f = self.maus["da"]
        self.fara_chenar(f, "rezultat")
        self.assertFalse(f["confirm"], f)

    def test_dupa_inchiderea_confirmarii_cu_mausul_fara_chenar(self):
        """(c2) „Renunț” dat cu mausul închide confirmarea și întoarce focusul la butonul care a deschis-o (inchide()), fără chenar; când
        butonul acela nu se mai vede (alt mod a preluat între timp și pagina a închis confirmarea), focusul trece pe #rezultat, tot fără chenar."""
        f = self.maus["renunt"]
        self.fara_chenar(f, "b-alege")
        self.assertEqual((f["confirm"], f["rezultat"]), (False, CU_RENUNTAT), f)
        self.assertTrue(self.maus["deschisa_iar"]["confirm"], self.maus["deschisa_iar"])
        f = self.maus["inchisa_de_pagina"]
        self.fara_chenar(f, "rezultat")
        self.assertFalse(f["confirm"], f)
        self.assertTrue(f["rezultat"].startswith("Între timp a preluat „Plan de referință”"), f)

    def test_legatura_cu_mausul_fara_chenar(self):
        """O legătură apăsată cu mausul primește focusul, dar nu e :focus-visible și n-are chenar: regula nouă
        (`a:focus-visible`) nu schimbă nimic la maus."""
        f = self.maus["legatura"]
        self.assertEqual((f["focus"], f["in_subsol"], f["fv"], f["stil"], f["pagina"]), ("A", True, False, "none", "file:"), f)
        self.assertEqual(f["clic"], [[True, "A"]], f)

    def test_la_tastatura_chenarul_paginii(self):
        """(c3) Fără maus, focusul mutat pe #rezultat (după „Da”), pe #blocat (butonul în focus devine dezactivat) și pe legătura camerei
        e :focus-visible și are chenarul paginii: 3px, plin, culoarea lui --albastru, la 2px; niciun părinte nu-l taie și
        încape în fereastră."""
        r = self.taste
        self.assertEqual((r["confirm"], r["inainte_blocat"]), ("confirm", "b-alege"))
        self.assertTrue(r["blocat"]["text"].startswith("Comenzile sunt blocate"), r["blocat"])
        self.assertEqual(r["cam_stare"], "direct", r)
        for tinta in ("rezultat", "blocat", "cam-legatura"):
            with self.subTest(tinta=tinta):
                f = r["legatura"] if tinta == "cam-legatura" else r[tinta]
                self.assertEqual((f["focus"], f["fv"], f["stil"], f["latime"], f["culoare"], f["departe"]),
                                 (tinta, True, "solid", "3px", r["albastru"], "2px"), f)
                self.assertEqual(f["taiat"], [], f)
                self.assertTrue(f["in_ecran"], f)


@unittest.skipUnless(Path(C.CHROME).exists(), "Chrome nu e instalat aici")
class TestDetaliiDupaReincarcare(unittest.TestCase):
    """Cu mausul adevărat, la 1536 × 730, pagina încărcată direct (file://): „Detalii” deschise rămân deschise după o reîncărcare a
    aceleiași file (cu graficul desenat), închise rămân închise; camera ascunsă revine pe arhivă la reîncărcare (nu se ține), iar intrarea de istoric
    a filei are doar cheia `detalii`. Prima vedere a unei file noi (fiecare test pornește într-una) are „Detalii” închise: TestDetaliiPeLatime, măsura.
    La urmă, o încărcare cu aceeași intrare de istoric care nu e reîncărcare (tipul navigării, prefăcut înaintea paginii în „back_forward”, ca la
    o filă duplicată ori redeschisă): „Detalii” pornesc închise."""

    ECRAN = (1536, 730)
    TIP = "performance.getEntriesByType('navigation')[0].type"
    CA_ISTORIC = ("(()=>{ const f=performance.getEntriesByType.bind(performance); "
                  "performance.getEntriesByType=t=>t==='navigation'?[{type:'back_forward'}]:f(t) })()")
    STARE = ("(()=>({deschis:!document.getElementById('detalii').hidden,expanded:document.getElementById('b-detalii').getAttribute('aria-expanded'),"
             "canvas:document.getElementById('grafic').width,istoria:history.state,camera:document.getElementById('camera').dataset.stare,"
             "eroare:JSON.parse(document.getElementById('rez').textContent).__eroare||null}))()")

    @classmethod
    def gesturi(cls, ws) -> dict:
        import time
        o = {}

        def clic(id_):
            x, y = ws.js(f"__H.mijloc(document.getElementById('{id_}'))")
            ws.clic(x, y)
            time.sleep(0.3)

        def reincarca():
            ws.js("document.title='se reincarca'")
            ws.cere("Page.reload")
            t0 = time.time()
            while True:
                time.sleep(0.2)
                try:
                    if ws.js("document.title") == "gata":
                        break
                except RuntimeError:
                    pass                                                     # contextul paginii vechi, închis la reîncărcare
                if time.time() - t0 > 60:
                    raise AssertionError("Pagina nu a ajuns la „gata” în 60 s după reîncărcare")

        o["pornire"] = ws.js(cls.STARE)
        clic("b-detalii")
        o["deschise"] = ws.js(cls.STARE)
        reincarca()
        o["reincarcat_deschise"] = ws.js(cls.STARE)
        clic("b-detalii")
        o["inchise"] = ws.js(cls.STARE)
        reincarca()
        o["reincarcat_inchise"] = ws.js(cls.STARE)
        clic("b-detalii")
        clic("cam-ascunde")
        o["ascunsa"] = ws.js(cls.STARE)
        o["clic"] = ws.js("__clk.filter(e=>e.tip=='click').map(e=>e.adevarat)")   # înainte de reîncărcare, care golește jurnalul
        reincarca()
        o["reincarcat_ascunsa"] = ws.js(cls.STARE)
        o["tip"] = ws.js(cls.TIP)
        ws.cere("Page.addScriptToEvaluateOnNewDocument", source=cls.CA_ISTORIC)
        reincarca()
        o["ca_istoric"] = ws.js(cls.STARE)
        o["tip_ca_istoric"] = ws.js(cls.TIP)
        return o

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)
        cls.r = ruleaza_cu_maus(cls.d, pagina_cu(CU_MAUS), cls.ECRAN, cls.gesturi)

    def test_fara_erori(self):
        for k, x in self.r.items():
            if isinstance(x, dict):
                self.assertIsNone(x["eroare"], (k, x))

    def test_pornire_inchise(self):
        x = self.r["pornire"]
        self.assertEqual((x["deschis"], x["expanded"], x["istoria"]), (False, "false", None), x)

    def test_deschise_raman_deschise(self):
        self.assertEqual(self.r["deschise"]["istoria"], {"detalii": True}, self.r["deschise"])
        x = self.r["reincarcat_deschise"]
        self.assertEqual((x["deschis"], x["expanded"], x["istoria"]), (True, "true", {"detalii": True}), x)
        self.assertGreater(x["canvas"], 0, x)                                # graficul, desenat la lățimea lui

    def test_inchise_raman_inchise(self):
        self.assertFalse(self.r["inchise"]["deschis"], self.r["inchise"])
        x = self.r["reincarcat_inchise"]
        self.assertEqual((x["deschis"], x["expanded"], x["istoria"]), (False, "false", {"detalii": False}), x)

    def test_camera_nu_se_tine(self):
        a, b = self.r["ascunsa"], self.r["reincarcat_ascunsa"]
        self.assertEqual((a["camera"], a["deschis"]), ("ascunsa", True), a)
        self.assertEqual((b["camera"], b["deschis"], b["istoria"]), ("arhiva", True, {"detalii": True}), b)
        self.assertTrue(self.r["clic"] and all(self.r["clic"]), self.r["clic"])   # clicurile au fost ale mausului adevărat

    def test_doar_la_reincarcare(self):
        """F5 dă tipul „reload”; o încărcare de alt tip, cu „Detalii” deschise în intrarea de istoric, le lasă închise (intrarea rămâne)."""
        self.assertEqual((self.r["tip"], self.r["tip_ca_istoric"]), ("reload", "back_forward"))
        x = self.r["ca_istoric"]
        self.assertEqual((x["deschis"], x["expanded"], x["istoria"]), (False, "false", {"detalii": True}), x)


class TestCeUrmeazaSursa(unittest.TestCase):
    """Pe fișiere, fără Chrome."""

    def test_textele_noi_stau_la_un_loc(self):
        """(19) Toate textele noi ale paginii stau în `CU_T`: funcțiile „Ce urmează” nu au niciun șir cu spații ori cu litere românești, iar
        HTML-ul nou nu are text. Etichetele butoanelor sunt cele provizorii. Spațiul care nu se rupe e scris doar ca escape."""
        sursa = C.VERSIUNI["curent"].read_text(encoding="utf-8")
        self.assertEqual(sursa.count("const CU_T={"), 1)
        self.assertNotIn("\u00a0", sursa)                              # niciun U+00A0 brut în pagină
        self.assertNotIn("\u00a0", Path(__file__).read_text(encoding="utf-8"))
        self.assertIn("amana:n=>`Amână cu ${n}\\u00a0s`, schimba:\"Schimbă acum\",", sursa)
        functii = sursa[sursa.index("const cuNume="):sursa.index("function notaIstoric(")]
        pornire = sursa[sursa.index('$("cu-loc-amana").dataset.lat'):sursa.index('document.addEventListener("keydown"')]
        for nume in ("cuAlMeu", "cuRenunta", "cuStinge", "cuAscunde", "cuSpune", "cuDeseneaza", "cuButoane", "cuEcou", "cuApasa", "cuTrimite", "cuPaza"):
            self.assertEqual(functii.count(f"function {nume}("), 1, nume)
        cod = re.sub(r"//[^\n]*", "", functii + pornire)             # fără comentarii
        siruri = re.findall(r'"[^"\n]*"|`[^`]*`', cod)
        self.assertGreater(len(siruri), 60)
        self.assertEqual([s for s in siruri if not re.fullmatch(r"[!-~]*", s)], [])
        html_nou = [rand for rand in sursa[sursa.index("<body>"):sursa.index("<script>", sursa.index("<body>"))].splitlines() if 'id="cu-' in rand]
        self.assertEqual(len(html_nou), 7)
        self.assertEqual(re.sub(r"<[^>]*>|\s", "", "".join(html_nou)), "")

    def test_legaturile_cu_drumul_comenzii_sunt_pazite(self):
        """(K5) Cele patru locuri din care codul comenzii de la M3 cheamă „Ce urmează” prind orice eroare a lui (al patrulea e
        redesenarea de la încheierea unei comenzi urmărite)."""
        sursa = C.VERSIUNI["curent"].read_text(encoding="utf-8")
        self.assertIn('try{ cuDeseneaza(s) }catch(e){ try{ $("banda").classList.remove("cu-vizibil","cu-fara-butoane","cu-tace") }catch(_){} }', sursa)
        self.assertIn('r.className=cls||""; try{ cuPaza() }catch(e){} }', sursa)
        self.assertIn('cerere=null;\n    try{ cuDeseneaza(cu.s,true) }catch(e){ try{ $("banda").classList.remove("cu-vizibil","cu-fara-butoane","cu-tace") }catch(_){} } };', sursa)
        self.assertIn('$("da").onclick=()=>{ if(!$("confirm").classList.contains("vizibil")) return; try{ cuAscunde() }catch(e){} const m=$("manual"); m.style.pointerEvents="none"; setTimeout(()=>{ m.style.pointerEvents="" },700); return trimite(modCerut,fazaCeruta) };', sursa)
        for nume, n in (("cuDeseneaza(", 2), ("cuPaza(", 1), ("cuAscunde(", 1)):   # în afara blocului „Ce urmează”, doar aceste patru chemări
            afara = sursa[:sursa.index("const cuNume=")] + sursa[sursa.index("function notaIstoric("):sursa.index('$("cu-loc-amana").dataset.lat')]
            self.assertEqual(afara.count(nume), n, nume)

    def test_chenarul_anuntului_doar_la_tastatura(self):
        """(A2) Chenarul albastru al anunțului „Urmează” se desenează doar la tastatură (`:focus-visible`)."""
        sursa = C.VERSIUNI["curent"].read_text(encoding="utf-8")
        self.assertIn("#cu-anunt:focus-visible{", sursa)
        self.assertNotIn("#cu-anunt:focus{", sursa)

    def test_chenarul_rezultatului_si_al_blocarii_doar_la_tastatura(self):
        """#rezultat și #blocat, unde pagina mută focusul, au la tastatură chenarul paginii, ca butoanele și anunțul, și niciun
        chenar al lor pe `:focus` (care s-ar vedea și după un clic de maus)."""
        sursa = C.VERSIUNI["curent"].read_text(encoding="utf-8")
        self.assertIn("#rezultat:focus-visible,#blocat:focus-visible{outline:3px solid var(--albastru);outline-offset:2px}", sursa)
        for tinta in ("#rezultat", "#blocat"):
            self.assertNotIn(tinta + ":focus{", sursa)

    def test_pasii_de_dupa_primul_se_schimba_nu_se_rostesc(self):
        """(A5) `rezultat()` primește al treilea argument, `mers`, doar la cele două texte „Se schimbă spre”, și doar când textul de acum
        începe deja cu „Se schimbă spre:”."""
        sursa = C.VERSIUNI["curent"].read_text(encoding="utf-8")
        self.assertIn('r.setAttribute("aria-busy","true")', sursa)
        # atributul se pune ori se scoate ÎNAINTE de scriere: un pas de mijloc nu se rostește, iar textul final se scrie cu zona deja liberă (P1)
        self.assertIn('if(mers) r.setAttribute("aria-busy","true"); else r.removeAttribute("aria-busy"); if(!(mers&&r.textContent===text)) r.textContent=text;', sursa)
        self.assertEqual(sursa.count("const seSchimbaDeja="), 1)
        self.assertEqual(sursa.count(',"",seSchimbaDeja())'), 2)
        self.assertEqual(sursa.count("seSchimbaDeja()"), 2)


# ---------------------------------------------------------------- Ecranul simplu (borna M4, treapta 2: „un singur loc”)
# Ce vede omul la prima vedere, fără niciun clic, cu pagina sus, în fereastra laptopului de la demonstrație: cuvintele, locurile de privit, ce se
# schimbă de la o secundă la alta, derularea; apoi cererile paginii, alertele, „Detalii” și setul de date închis. Pornește de la CU_COMUN: „Planul
# observat”, cu cheia `urmeaza` (URM(1,41)), legătura bună. Un text se vede dacă are o cutie în fereastră și nu stă într-un `details` închis (în afara
# rezumatului lui), într-un `.ascuns`, într-un `title` ori într-un script. %LOCURI%: lista selectoarelor din LOCURI_DE_PRIVIT.
# Funcțiile de măsură ale ecranului simplu, folosite de ECRAN_SIMPLU și de MASURA (măsura „înainte și după”); cer `R` și `LOCURI` de la
# scenariul care le folosește.
MASURA_FUNCTII = r"""
const inchisDeDetalii=e=>{ for(let d=e.closest("details:not([open])"); d; d=d.parentElement?d.parentElement.closest("details:not([open])"):null){
  const s=d.querySelector(":scope>summary"); if(!s||!s.contains(e)) return true } return false };
const vede=n=>{ const e=n.parentElement; if(!e||e.closest("script,style,title,#rez,.ascuns")||inchisDeDetalii(e)) return false;
  if(getComputedStyle(e).visibility=="hidden") return false;
  const q=document.createRange(); q.selectNodeContents(n); let l=[...q.getClientRects()];
  if(!l.length&&e instanceof SVGElement) l=[R(e)];                  // textul din schemă: cutia elementului <text>
  return l.some(x=>x.width>0&&x.height>0&&x.top<innerHeight&&x.bottom>0&&x.left<innerWidth&&x.right>0) };
const texte=()=>{ const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT), out=[]; let n;
  while(n=w.nextNode()) if(n.textContent.trim()&&vede(n)) out.push({id:(n.parentElement.closest("[id]")||{}).id||"",t:n.textContent.replace(/\s+/g," ").trim()}); return out };
const cuvinte=l=>l.reduce((s,x)=>s+x.t.split(/\s+/).filter(w=>/[0-9A-Za-zÀ-ɏ]/.test(w)).length,0);
const locuri=()=>LOCURI.filter(q=>{ const e=document.querySelector(q); if(!e||inchisDeDetalii(e)) return false; const r=R(e);
  return e.getClientRects().length>0&&r.width>0&&r.height>0&&r.top<innerHeight&&r.bottom>0&&(/^(svg|canvas|img)$/i.test(e.tagName)||e.textContent.trim()!=="") });
const peId=l=>{ const m={}; for(const x of l) (m[x.id]=m[x.id]||[]).push(x.t); return m };
const dif=(a,b)=>{ const A=peId(a), B=peId(b); return [...new Set([...Object.keys(A),...Object.keys(B)])].filter(k=>JSON.stringify(A[k])!==JSON.stringify(B[k])).sort() };
const ia=()=>{ const t=texte(); return {texte:t,cuvinte:cuvinte(t),locuri:locuri()} };
"""

ECRAN_SIMPLU = CERERI_JS + "const LOCURI=%LOCURI%;\n" + MASURA_FUNCTII + r"""
// tot textul paginii, și cel ascuns (Ajutor, „Detalii”, descrierile butoanelor), fără scripturi
const tot=()=>{ const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT), out=[]; let n;
  while(n=w.nextNode()){ const e=n.parentElement; if(e&&!e.closest("script,style,#rez")) out.push(n.textContent) } return out.join(" ").replace(/\s+/g," ") };
const cutieEl=el=>{ if(!el) return null; const r=R(el); return {sus:z(r.top),jos:z(r.bottom),st:z(r.left),dr:z(r.right),w:z(r.width),h:z(r.height)} };
// cererile paginii de aici încolo (cele de la încărcare le numără SIMULARI, în __cereriSenzor)
window.__urls=[]; const _fetchCereri=window.fetch; window.fetch=(u,o)=>{ __urls.push(String(u)); return _fetchCereri(u,o) };
const de=document.documentElement, aj=$("ajutor");
// resursele încărcate de la altă gazdă decât pagina: trebuie să nu fie niciuna
const straine=()=>performance.getEntriesByType("resource").map(e=>e.name).filter(n=>{const u=new URL(n,location.href); return !["file:","data:","about:"].includes(u.protocol)&&u.host!==location.host});
rez.prima=Object.assign(ia(),{sh:de.scrollHeight,vh:innerHeight,sw:de.scrollWidth,cw:de.clientWidth,y:scrollY,
  nota:cutieEl(document.querySelector(".nota-sim")),osm:cutieEl(document.querySelector('a[href*="openstreetmap.org/copyright"]')),
  sursa_trafic:{text:$("sursa-trafic").textContent,hidden:$("sursa-trafic").hidden},
  img:document.querySelectorAll("img").length,detalii_deschis:!$("detalii").hidden,ajutor_ascuns:aj.hidden,tot:tot(),
  iframe:document.querySelectorAll("iframe").length,straine:straine(),cadru_src:$("cadru").getAttribute("src")});
rez.ajutor={text:aj.textContent,legenda:!!aj.querySelector("ul.legenda"),plus:!!aj.querySelector("#leg-plus"),
  manual:aj.querySelector("#ajutor-manual")?aj.querySelector("#ajutor-manual").textContent:null};
// (a) aceeași stare, după 1,1 s: nimic nu se schimbă pe ecran; (b) simularea, cu o secundă mai departe: doar secundele din anunț
await asteapta(1100); const a2=ia(); rez.aceeasi_stare=dif(rez.prima.texte,a2.texte);
await asteapta(1500);                                              // în total, 2,6 s de cereri urmărite
rez.cereri={senzor:window.__cereriSenzor,urls:[...new Set(__urls.map(u=>u.replace(/[?#].*$/,"")))],img:document.querySelectorAll("img").length};
await pune_({timp_sim:501,verde_s:10},URM(1,40),50); rez.dupa_secunda=dif(a2.texte,texte());
await pune_({},undefined,50);
// „Detalii”: închis la pornire, deschis dintr-un clic, cu cifrele semaforului, graficul și traficul folosit în simulare; încă un clic îl închide
const cutii=()=>["faza-det","cozi","max-coada","p-ist","p-deb","sursa"].map(id=>{ const e=$(id), r=R(e); return [id,e.getClientRects().length>0&&r.width>0&&r.height>0&&!inchisDeDetalii(e)] });
rez.detalii={la_pornire:rez.prima.detalii_deschis};
$("b-detalii").click(); await asteapta(100); Object.assign(rez.detalii,{dupa_clic:!$("detalii").hidden,cutii:cutii()});
$("b-detalii").click(); await asteapta(100); Object.assign(rez.detalii,{dupa_al_doilea:!$("detalii").hidden,cutii_inchis:cutii()});
// alertele: camera veche de 700 s, fără cameră și fără nicio măsurătoare de la deschiderea paginii, apoi martorul (simularea veche de 50 s)
const nrAlerte=()=>$("alerte").querySelectorAll(".alerta").length, cameraDe=v=>Object.assign(JSON.parse(JSON.stringify(__CAM)),{_varsta_s:v});
rez.alerte={};
__st(cameraDe(700),SIMP()); await actualizeaza(); rez.alerte.veche_700=nrAlerte();
__st(null,SIMP()); await actualizeaza(); rez.alerte.fara_camera=nrAlerte();
__st(null,SIMP()); await actualizeaza(); rez.alerte.niciodata=nrAlerte();   // pagina nu mai ține minte camera: la fel ca fără cameră
__st(__CAM,Object.assign(SIMP(),{_varsta_s:50})); await actualizeaza(); rez.alerte.martor=nrAlerte();
__st(__CAM,SIMP()); await actualizeaza(); rez.alerte.dupa=nrAlerte();
// subsolul traficului: cu un geamăn fără cheia `cerere`, din setul de date (lipsă: serverul fără config/set_date.json; apoi înapoi); cu
// --trafic profil și cu ziua redată, din cerere; `n`: de câte ori apare „profil de referință (” în tot textul paginii
const setul=()=>({hidden:$("sursa-trafic").hidden,text:$("sursa-trafic").textContent,vede:arata($("sursa-trafic")),n:tot().split("profil de referință (").length-1});
const SIMV=()=>{ const s=SIMP(); delete s.cerere; return s };
__st(__CAM,SIMV(),{set_date:null}); await actualizeaza(); await asteapta(20); rez.set_lipsa=setul();
__st(__CAM,SIMV()); await actualizeaza(); await asteapta(20); rez.set_inapoi=setul();
__st(__CAM,Object.assign(SIMP(),{cerere:__CER.profil}),{set_date:null}); await actualizeaza(); await asteapta(20); rez.set_profil=setul();
__st(__CAM,SIMP()); await actualizeaza(); await asteapta(20); rez.set_zi=setul();
// prima vedere și cu camera ascunsă: aceeași stare ca la pornire, cu „Ascunde” apăsat; apoi „Arată” aduce înapoi fotografia de arhivă
await pune_({},undefined,50); window.scrollTo(0,0); $("cam-ascunde").click(); await asteapta(100);
rez.ascunsa=Object.assign(ia(),{sh:de.scrollHeight,vh:innerHeight,sw:de.scrollWidth,cw:de.clientWidth,y:scrollY,camera:$("camera").dataset.stare,
  iframe:document.querySelectorAll("iframe").length,straine:straine()});
await asteapta(1100); const b2=ia(); rez.ascunsa.aceeasi_stare=dif(rez.ascunsa.texte,b2.texte);
await pune_({timp_sim:501,verde_s:10},URM(1,40),50); rez.ascunsa.dupa_secunda=dif(b2.texte,texte());
$("cam-comuta").click(); await asteapta(50); rez.ascunsa.arata_din_nou=$("camera").dataset.stare; await pune_({},undefined,50);
"""

LOCURI_DE_PRIVIT = ["#alerte .alerta", "#cine-acum", "#cu-anunt", "#cu-butoane", "#rezultat", "#revino", "#faza", "#faza-det", "#max-coada",
                    "#svg-schema", ".moduri", "#blocat", "#confirm", "#manual", "#cadru", "#cadru-gol", ".stare",
                    "#senzor", "#grafic", "#sursa", "#debite", "#sursa-trafic", "#proaspat", "#ceas"]     # aceeași listă înainte și după (spec, § 1.6)
NUME_MODURI = r"Planul observat|Agent IA|Plan de referință|Presiune maximă|Comandă manuală"
TEXTE_PERMISE = [                                   # fiecare text văzut la prima vedere se potrivește întreg cu unul dintre ele
    r"Dispecerat Piața Romană", r"Ajutor",
    r"Comenzile de aici schimbă doar semaforul din simulare\. Semafoarele reale din piață nu se schimbă\.",
    r"Culorile le schimbă:", r"un calculator, singur", rf", cu „({NUME_MODURI})”\.",       # #cine-acum, cu numele modului îngroșat
    r"Urmează: .+, peste", r"≈\d+ s", r"\.",                                    # #cu-anunt, cu secundele îngroșate
    r"Amână cu \d+ s", r"Schimbă acum",
    r"Verde (pe|pentru) .+",                                                 # #faza: un nume din FAZE_CLARE
    r"[VGR?]", r"Magheru|Lascăr Catargiu|Dacia est|Dacia vest", r"(Mendeleev|Căderea Bastiliei) \(ieșire\)", r"pietoni",   # schema
    r"Comandă manuală",
    r"Detalii", r"Trafic: profil de referință \(ipoteză\)\.",
    r"Trafic: după numărătorile camerei, \d{1,2}\.\d{1,2}\.\d{4}, \d\d:\d\d–\d\d:\d\d\.",   # subsolul, cu ziua redată (M5)
    r"© OpenStreetMap contributors",
    r"Imagine de arhivă, 28\.10\.2026 · Webcam România – https://webcamromania\.ro", r"În direct", r"Ascunde",   # bara camerei
    r"Camera", r"Arată",                                                     # bara camerei ascunse
]
TEXTE_INTERZISE = ("în timp real", "Ascunde imaginea", "Arată imaginea", "Starea senzorului", "camera indisponibilă", "alături de camera",
                   "nu trimite date: camera", "banda de sus", "Așteptăm primele măsurători")


@unittest.skipUnless(Path(C.CHROME).exists(), "Chrome nu e instalat aici")
class TestEcranSimplu(unittest.TestCase):
    """Ecranul rearanjat (după treapta 2), în fereastra laptopului de la demonstrație (1536×730 și 1536×700, în ramă): la prima vedere, fără
    niciun clic, puține cuvinte și puține locuri de privit, nimic care să se schimbe singur în afara secundelor din anunț și nicio derulare, cu
    camera arătată (fotografia de arhivă) și cu ea ascunsă; pagina nu cere nimic camerei ori senzorului de la server și nimic din afara
    calculatorului, nu are alerte despre cameră, iar cifrele stau în „Detalii”, închise la pornire. Tot aici: panoul comenzilor, eticheta
    agentului IA și duratele scrise de pagină (1366 px, fără ramă)."""

    # Pragurile ecranului rearanjat: fotografia de arhivă e un loc în plus, iar bara ei aduce câteva cuvinte.
    CUVINTE_PRIMA_VEDERE_MAX = 90
    LOCURI_PRIMA_VEDERE_MAX = 7
    ECRANE = ((1536, 730), (1536, 700))

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)      # și când scenariul eșuează în setUpClass
        pagina = pagina_cu(ECRAN_SIMPLU.replace("%LOCURI%", json.dumps(LOCURI_DE_PRIVIT)), "cu")
        cls.r = {}
        for w, h in cls.ECRANE:
            dosar = cls.d / f"{w}x{h}"
            dosar.mkdir()
            cls.r[(w, h)] = ruleaza_pagina(dosar, pagina, buget_ms=60000, ecran=(w, h))
        (cls.d / "banda").mkdir()
        cls.b = ruleaza_pagina(cls.d / "banda", C.pagina(C.VERSIUNI["curent"].read_text(encoding="utf-8"), PANOU), buget_ms=60000)

    def toate(self):
        """Rezultatele celor două ferestre, fiecare la mărimea cerută."""
        for ecran, r in self.r.items():
            self.assertEqual(r["ecran"], list(ecran))
        return list(self.r.items())

    def test_cuvintele_la_prima_vedere(self):
        for ecran, r in self.toate():
            with self.subTest(ecran=ecran):
                p = r["prima"]
                ids = {x["id"] for x in p["texte"]}
                self.assertLessEqual({"cine-acum", "cu-anunt", "faza", "schema", "b-detalii", "sursa-trafic", "b-alege", "cam-text"}, ids, p["texte"])   # numărătoarea vede ecranul
                self.assertGreater(p["cuvinte"], 80, p["texte"])
                self.assertLessEqual(p["cuvinte"], self.CUVINTE_PRIMA_VEDERE_MAX, [x["t"] for x in p["texte"]])

    def test_locurile_la_prima_vedere(self):
        for ecran, r in self.toate():
            with self.subTest(ecran=ecran):
                loc = r["prima"]["locuri"]
                self.assertIn("#cine-acum", loc)
                self.assertIn("#svg-schema", loc)
                self.assertIn("#cadru", loc)                      # fotografia de arhivă, un loc de privit
                self.assertLessEqual(len(loc), self.LOCURI_PRIMA_VEDERE_MAX, loc)
                for q in ("#faza-det", "#max-coada", "#grafic", "#sursa", "#debite", "#rezultat", "#revino", "#confirm", "#manual"):
                    self.assertNotIn(q, loc)                      # în „Detalii”, închise, ori goale și ascunse la pornire

    def test_un_singur_lucru_pe_secunda(self):
        for ecran, r in self.toate():
            with self.subTest(ecran=ecran):
                self.assertEqual(r["aceeasi_stare"], [])          # aceeași stare: nimic nu se mișcă pe ecran
                self.assertEqual(r["dupa_secunda"], ["cu-anunt"]) # o secundă mai târziu: doar secundele din „Urmează: … peste ≈N s”

    def test_fara_derulare(self):
        for ecran, r in self.toate():
            with self.subTest(ecran=ecran):
                p = r["prima"]
                self.assertEqual(p["y"], 0)
                self.assertLessEqual(p["sh"], p["vh"], p)
                self.assertLessEqual(p["sw"], p["cw"], p)

    def test_camera_ascunsa_la_prima_vedere(self):
        """Cu „Ascunde” apăsat: aceleași praguri; fotografia nu mai e loc de privit, iar bara spune doar „Camera” și „Arată”; nimic nu se
        schimbă singur în afara secundelor din anunț, pagina nu se derulează, iar „Arată” aduce înapoi fotografia."""
        tipare = [re.compile(t) for t in TEXTE_PERMISE]
        for ecran, r in self.toate():
            with self.subTest(ecran=ecran):
                a, p = r["ascunsa"], r["prima"]
                self.assertEqual((a["camera"], a["iframe"], a["straine"]), ("ascunsa", 0, []), a)
                self.assertLessEqual(a["cuvinte"], self.CUVINTE_PRIMA_VEDERE_MAX, [x["t"] for x in a["texte"]])
                self.assertLess(a["cuvinte"], p["cuvinte"])
                self.assertLessEqual(len(a["locuri"]), self.LOCURI_PRIMA_VEDERE_MAX, a["locuri"])
                self.assertNotIn("#cadru", a["locuri"])
                self.assertEqual(sorted(a["locuri"]), sorted(x for x in p["locuri"] if x != "#cadru"))   # doar fotografia lipsește
                self.assertIn({"id": "cam-text", "t": "Camera"}, a["texte"])
                self.assertEqual([x for x in a["texte"] if not any(t.fullmatch(x["t"]) for t in tipare)], [])
                self.assertEqual(a["aceeasi_stare"], [])
                self.assertEqual(a["dupa_secunda"], ["cu-anunt"])
                self.assertEqual(a["y"], 0)
                self.assertLessEqual(a["sh"], a["vh"], a)
                self.assertLessEqual(a["sw"], a["cw"], a)
                self.assertEqual(a["arata_din_nou"], "arhiva")

    def test_doar_textele_permise(self):
        tipare = [re.compile(t) for t in TEXTE_PERMISE]
        for ecran, r in self.toate():
            with self.subTest(ecran=ecran):
                straine = [x for x in r["prima"]["texte"] if not any(t.fullmatch(x["t"]) for t in tipare)]
                self.assertEqual(straine, [])
                for urma in TEXTE_INTERZISE:                      # nicăieri în pagină, nici în textele ascunse
                    self.assertNotIn(urma, r["prima"]["tot"])

    def test_nicio_cerere_catre_camera_ori_senzor(self):
        for ecran, r in self.toate():
            with self.subTest(ecran=ecran):
                c = r["cereri"]
                self.assertEqual(c["senzor"], 0)
                self.assertEqual((c["img"], r["prima"]["img"]), (1, 1))   # doar fotografia de arhivă, din fișierul ei
                self.assertEqual(r["prima"]["iframe"], 0)            # playerul nu există până la un clic pe „În direct”
                self.assertEqual(r["prima"]["straine"], [])          # nicio resursă din afara calculatorului
                self.assertTrue(r["prima"]["cadru_src"].endswith("camera_arhiva.jpg"), r["prima"]["cadru_src"])
                self.assertIn("/api/state", c["urls"])            # pagina citește starea: cererile se văd
                self.assertLessEqual(set(c["urls"]), {"/api/state", "/api/command", "/api/interventie"}, c["urls"])

    def test_nicio_alerta_de_camera(self):
        for ecran, r in self.toate():
            with self.subTest(ecran=ecran):
                a = r["alerte"]
                self.assertEqual((a["veche_700"], a["fara_camera"], a["niciodata"]), (0, 0, 0), a)
                self.assertGreaterEqual(a["martor"], 1, a)        # alertele simulării au rămas
                self.assertEqual(a["dupa"], 0, a)

    def test_detaliile_inchise_la_pornire_si_un_clic(self):
        for ecran, r in self.toate():
            with self.subTest(ecran=ecran):
                d = r["detalii"]
                self.assertFalse(d["la_pornire"])
                self.assertTrue(d["dupa_clic"])
                self.assertEqual(d["cutii"], [[k, True] for k in ("faza-det", "cozi", "max-coada", "p-ist", "p-deb", "sursa")])
                self.assertFalse(d["dupa_al_doilea"])
                self.assertEqual(d["cutii_inchis"], [[k, False] for k in ("faza-det", "cozi", "max-coada", "p-ist", "p-deb", "sursa")])

    def test_sursa_traficului_un_singur_text(self):
        for ecran, r in self.toate():
            with self.subTest(ecran=ecran):
                p = r["prima"]                                                  # prima vedere, cu cererea zilei (__SIM_PASI, sfertul ceasului)
                self.assertRegex(p["sursa_trafic"]["text"], r"^Trafic: după numărătorile camerei, 8\.11\.2026, \d\d:\d\d–\d\d:\d\d\.$")
                self.assertFalse(p["sursa_trafic"]["hidden"])
                self.assertEqual(p["tot"].count("profil de referință ("), 0)        # cu cererea zilei, nicăieri „profil de referință (ipoteză)”
                self.assertNotIn("Colectarea s-a încheiat", p["tot"])               # nota setului de date a ieșit din „Detalii”
                self.assertEqual(r["set_lipsa"], {"hidden": True, "text": "", "vede": False, "n": 0})
                self.assertEqual(r["set_inapoi"], {"hidden": False, "text": "Trafic: profil de referință (ipoteză).", "vede": True, "n": 1})
                self.assertEqual(r["set_profil"], {"hidden": False, "text": "Trafic: profil de referință (ipoteză).", "vede": True, "n": 1})
                self.assertEqual(r["set_zi"], {"hidden": False, "text": p["sursa_trafic"]["text"], "vede": True, "n": 0})

    def test_nota_si_osm_vizibile(self):
        for ecran, r in self.toate():
            with self.subTest(ecran=ecran):
                p = r["prima"]
                for k in ("nota", "osm"):
                    c = p[k]
                    self.assertIsNotNone(c, k)
                    self.assertGreater(c["w"], 0, k)
                    self.assertGreater(c["h"], 0, k)
                    self.assertGreaterEqual(c["sus"], 0, k)
                    self.assertLessEqual(c["jos"], p["vh"], k)
                    self.assertGreaterEqual(c["st"], 0, k)
                    self.assertLessEqual(c["dr"], p["cw"], k)

    def test_ajutorul(self):
        """„Ajutor” (D8): explică „Urmează” și cele două butoane, cele două moduri, camera și „Detalii”; nu promite „cel mai bun” și nu
        spune că imaginea camerei măsoară ceva."""
        for ecran, r in self.toate():
            with self.subTest(ecran=ecran):
                self.assertTrue(r["prima"]["ajutor_ascuns"])
                a = r["ajutor"]
                self.assertTrue(a["legenda"] and a["plus"], a)
                self.assertTrue((a["manual"] or "").startswith("Schimbarea se face singură"), a["manual"])
                self.assertIn("Traficul din simulare", a["text"])
                self.assertIn(f"Traficul din simulare e cererea estimată din numărătorile camerei din 8.11.2026, fereastra {FER}, reluată; "
                              "simularea nu e validată față de cameră" + SALT_AJUTOR, " ".join(a["text"].split()))   # cu ziua redată și saltul permis
                for bucata in ("Urmează", "Amână cu 15", "Schimbă acum", "Comandă manuală", "În direct", "Ascunde", "nu e estompată",
                               "playerul public al Webcam România", "comparațiile din documentație"):
                    self.assertIn(bucata, a["text"])
                for urma in ("Starea senzorului", "Ascunde imaginea", "Camera măsoară", "cel mai bun", "playerul operatorului", "strânge camera"):
                    self.assertNotIn(urma, a["text"])
                self.assertIn("„Ascunde” acoperă imaginea, iar „Arată” aduce înapoi fotografia de arhivă.", a["text"])   # oblonul: imaginea se acoperă, nimic nu se mută (B6)
                self.assertIn("rezultatele lor sunt în comparațiile din documentație", a["text"])     # B12
                self.assertNotIn("au rămas doar în comparațiile", a["text"])
                self.assertIn("imaginea camerei: Webcam România – https://webcamromania.ro; drepturile aparțin operatorului camerei;", a["text"])   # B11

    def test_panoul_comenzilor(self):
        """Panoul comenzilor e primul copil al lui `main`, în dreapta schemei (schema e coloana lată, D1), nelipit; are, în ordine, faza de
        acum, „Ce urmează”, rezultatul, cine conduce, „Comandă manuală”, „Revino la …”, confirmarea și comanda manuală; faza nu stă în schemă.
        Sub un mod ales din afara ecranului („Plan de referință”), rândul spune asta, iar „Comandă manuală” e ascuns."""
        b = self.b["banda"]
        self.assertEqual(b["parinte"], "MAIN")
        self.assertTrue(b["primul"])
        self.assertEqual(b["are"], [True] * 10)
        self.assertEqual(b["ordine"], ["faza", "cu-rand", "cu-butoane", "rezultat", "cine-acum", "b-alege", "revino", "blocat", "confirm", "manual"])
        self.assertTrue(b["faza_prima"])
        self.assertEqual(b["pozitie"], "static")
        self.assertEqual(b["rol"], "region")
        self.assertEqual(b["rol_rezultat"], "status")
        self.assertIn("Planul observat", b["revino"])
        self.assertIn("Plan de referință", b["rezultat"])
        self.assertGreaterEqual(b["latime"], 1200)                   # fereastra de 1366 px, fără bara de derulare: două coloane
        self.assertTrue(b["in_dreapta"])
        self.assertFalse(b["lat"])                                   # schema e coloana lată (D1), panoul e mai îngust
        self.assertTrue(b["cine"].endswith("Ales din afara acestui ecran."), b["cine"])
        self.assertTrue(b["alege_ascuns"])                           # sub un mod din afară, doar „Revino la „Planul observat””
        self.assertLessEqual(abs(b["sus"] - b["harta_sus"]), 1)
        self.assertTrue(b["in_ecran"])
        self.assertFalse(b["schema_are_faza"])

    def test_agentul_ia_spune_pe_ce_a_fost_antrenat(self):
        a = self.b["agent"]
        for text in (a["moduri"], a["confirmare"]):
            self.assertIn("antrenat pe simularea veche, neverificat pe cea corectată", text)

    def test_duratele_rotunjite_in_jos(self):
        self.assertEqual(self.b["durate"], [f"75{NB}s", f"89{NB}s", f"1{NB}min 30{NB}s", f"2{NB}min", f"59{NB}min 59{NB}s", f"1{NB}h", f"1{NB}h",
                                            f"1{NB}h", f"1{NB}h 59{NB}min", f"1{NB}h 59{NB}min", f"2{NB}h", f"2{NB}h 2{NB}min"])   # niciodată „1 h 60 min” sau „1 h 0 min”

    def test_durata_rotunjita_in_jos_si_cu_zecimale(self):
        self.assertEqual(self.b["durate_jos"], [f"0{NB}s", f"59{NB}s", f"89{NB}s", f"1{NB}h", f"1{NB}h 59{NB}min", f"0{NB}s"])


class TestEcranSimpluSursa(unittest.TestCase):
    """Ecranul simplu, pe fișiere, fără Chrome."""

    def setUp(self):
        self.idx = C.VERSIUNI["curent"].read_text(encoding="utf-8")

    def test_pagina_nu_cere_camera_ori_senzorul(self):
        for urma in ("/api/video", "/api/senzor", "/api/frame", "b-imagine", 'id="senzor"', "CAMERA_ALERTA_S", 'setInterval(()=>{ $("ceas")',
                     "frame.jpg", "<iframe", "new Image(", 'createElement("img")', "srcset"):
            self.assertNotIn(urma, self.idx)
        self.assertEqual(self.idx.count("<img"), 1)                         # doar fotografia de arhivă, din fișierul ei
        self.assertIn('<img id="cadru" src="/static/imagini/camera_arhiva.jpg"', self.idx)
        self.assertEqual(self.idx.count("webcamromania.ro/embed/"), 1)      # adresa playerului, într-un singur loc (CAM_ADRESA)
        self.assertNotIn("senzor", self.idx.lower())
        self.assertEqual(self.idx.count("setInterval("), 1)                 # doar citirea stării, o dată pe secundă
        self.assertIn("setInterval(actualizeaza,1000)", self.idx)
        self.assertEqual(sorted(re.findall(r'fetch\("([^"]+)"', self.idx)), ["/api/command", "/api/interventie", "/api/salt", "/api/state"])

    def test_detaliile_un_panou_ascuns(self):
        """„Detalii” (D4): un buton sub schemă și un panou separat, ascuns la pornire, nu un `<details>`."""
        self.assertEqual(self.idx.count('<button type="button" id="b-detalii" aria-expanded="false" aria-controls="detalii">Detalii</button>'), 1)
        self.assertIsNotNone(re.search(r'<div id="detalii"[^>]*\bhidden\b', self.idx))
        self.assertNotIn('<details id="detalii"', self.idx)

    def test_set_date_e_in_config(self):
        from romana.dashboard import server as S
        d = json.loads((C.CONFIG_DIR / "set_date.json").read_text(encoding="utf-8"))
        self.assertLessEqual({"sursa_trafic", "ultima_zi", "colectare_incheiata"}, set(d))
        self.assertEqual(d["sursa_trafic"], "profil de referință (ipoteză)")
        self.assertEqual(S.SET_DATE_CHEI, ("sursa_trafic", "ultima_zi", "colectare_incheiata"))
        for k in S.SET_DATE_CHEI:                                            # capturile au același set, în starea simulată
            self.assertIn(f'{k}:"{d[k]}"', C.SIMULARI)

    def test_niciun_nbsp_brut(self):
        rad = Path(__file__).resolve().parents[1]
        for f in (C.CONFIG_DIR / "set_date.json", C.STATIC / "index.html", rad / "src" / "romana" / "dashboard" / "capturi.py", Path(__file__),
                  rad / "tests" / "test_capturi_prezentare.py"):
            self.assertNotIn(chr(160), f.read_text(encoding="utf-8"), f.name)

    def test_fara_banda_lipita(self):
        """Treapta 2: panoul comenzilor nu se mai lipește de marginea de sus, deci uneltele benzii lipite au ieșit din pagină."""
        for urma in ("bandaH", "aduFocusul", "--banda-h", "lunga", "ResizeObserver", "position:sticky", "col comanda", 'class="ceas"',
                     "Așteptăm primele măsurători", "banda de sus"):
            self.assertNotIn(urma, self.idx)

    def test_comanda_manuala_un_buton(self):
        """Din ecran se aleg doar „Planul observat” și „Comandă manuală” (D3): un singur buton, „Comandă manuală”, fără lista cartonașelor;
        subsolul are doar sursa traficului și OSM; legăturile spre OSM și spre codul sursă se deschid în altă filă (B5)."""
        self.assertIn('<button type="button" id="b-alege">Comandă manuală</button>', self.idx)
        self.assertNotIn('id="alege"', self.idx)
        self.assertEqual(self.idx.count("data-mod="), 0)
        self.assertIn('<footer><span id="sursa-trafic" hidden></span> <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">© OpenStreetMap contributors</a></footer>', self.idx)
        self.assertIn('<a href="https://github.com/NiuninMatei/Semaforizare_Piata_Romana" target="_blank" rel="noopener">codul sursă</a>', self.idx)   # B5: dispeceratul rămâne în filă
        paza = [r for r in self.idx.splitlines() if "cu.h){ const L=[" in r]
        self.assertEqual(len(paza), 1, paza)
        self.assertIn('$("b-alege")', paza[0])                              # paza J10 la dublu clic ține și „Comandă manuală”

    def test_traficul_folosit_spune_sfertul(self):
        """(M5) Cartonașul traficului arată cererea folosită în simulare: titlul de pornire e „Trafic folosit în simulare” (pagina îl
        schimbă după cerere), nota sfertului are locul ei (#deb-sfert), iar eticheta „până pe …”, nota setului de date și vârsta în zile
        au ieșit odată cu traficul camerei; schema și graficul păstrează „date vechi”."""
        self.assertNotIn("nefolosit", self.idx)
        self.assertIn('<h2 id="t-deb">Trafic folosit în simulare</h2>', self.idx)
        self.assertIn('<p class="sub" id="deb-sfert"></p>', self.idx)
        for urma in ("data-eticheta", "dataset.eticheta", 'id="set-nota"', "varstaMasurata", "Nu sunt măsurători ale camerei"):
            self.assertNotIn(urma, self.idx)
        self.assertIn('.vechi>h2::after,.vechi>h3::after,.nesigur>h2::after{content:"date vechi";', self.idx)

    def test_butoanele_la_imperativ(self):
        """(P-b) Butonul de comandă „Revino la „Planul observat”” e la imperativ, la singular,
        ca „Amână cu 15 s” și „Schimbă acum”, iar ajutorul îl citează așa; confirmarea răspunde la persoana întâi
        („Confirm”, „Renunț”) și are titlul „Confirmați comanda”, ca la M4; ajutorul rămâne cu „alegeți”."""
        self.assertIn('<button type="button" id="revino" hidden>Revino la „Planul observat”</button>', self.idx)
        self.assertIn("„Revino la „Planul observat”” dă conducerea înapoi planului", self.idx)
        self.assertNotIn("Reveniți", self.idx)
        self.assertIn('<button class="da" id="da">Confirm</button><button id="nu">Renunț</button>', self.idx)
        self.assertIn('<h3 id="confirm-t">Confirmați comanda</h3>', self.idx)
        self.assertIn("alegeți direcția care primește verde", self.idx)

    def test_virgula_dupa_ziua_saptamanii(self):
        self.assertIn("la vârful zilei de luni, 26.10", self.idx)
        self.assertNotIn("luni 26.10", self.idx)


# ---------------------------------------------------------------- Camera, modurile alese din afară, „Detalii” pe lățime, umplerea ferestrei
# Martorul `iframe`-urilor: pus la începutul oricărui scenariu care atinge camera ori umplerea, ține minte orice adresă dată
# unui `iframe`, și pe a celor scoase între timp. Testele cer ca fiecare să înceapă cu `data:` ori `about:`: niciun test nu iese în rețea.
MARTOR_IFRAME = r"""
window.__iframe_src=[]; { const d=Object.getOwnPropertyDescriptor(HTMLIFrameElement.prototype,"src");
  Object.defineProperty(HTMLIFrameElement.prototype,"src",{configurable:true,get(){return d.get.call(this)},set(v){window.__iframe_src.push(String(v)); d.set.call(this,v)}}) }
"""

# Uneltele camerei, peste CU_COMUN: resursele de la altă gazdă, starea camerei, un clic cu `detail` ales, oprirea lui `onload` (pentru eșec)
CAM_UNELTE = r"""
const straine=()=>performance.getEntriesByType("resource").map(e=>e.name).filter(n=>{const u=new URL(n,location.href); return !["file:","data:","about:"].includes(u.protocol)&&u.host!==location.host});
const camSt=()=>$("camera").dataset.stare, nrIframe=()=>document.querySelectorAll("iframe").length;
const cutieDe=e=>{ if(!e||!arata(e)) return null; const q=R(e); return {sus:z(q.top),jos:z(q.bottom),st:z(q.left),dr:z(q.right),w:z(q.width),h:z(q.height)} };
const cam=()=>{ const p=$("cam-player"); return {stare:camSt(),iframe:nrIframe(),text:$("cam-text").textContent,comuta:$("cam-comuta").textContent,
  comuta_dr:z(R($("cam-comuta")).right),ascunde_dr:arata($("cam-ascunde"))?z(R($("cam-ascunde")).right):null,ascunde_ascuns:$("cam-ascunde").hidden,legatura:arata($("cam-legatura")),cadru:cutieDe($("cadru")),vedere:cutieDe($("cam-vedere")),
  player:p?{src:p.getAttribute("src"),allow:p.getAttribute("allow"),sandbox:p.getAttribute("sandbox"),title:p.getAttribute("title"),cutie:cutieDe(p),vizibil:getComputedStyle(p).visibility}:null,
  anunt:$("anunt").textContent,focus:focus()} };
const clicD=(id,d)=>$(id).dispatchEvent(new MouseEvent("click",{bubbles:true,cancelable:true,detail:d,view:window}));
const opresteLoad=()=>Object.defineProperty(HTMLIFrameElement.prototype,"onload",{set(){},get(){return null},configurable:true});
const lasaLoad=()=>{ delete HTMLIFrameElement.prototype.onload };
const PLAYER_PROBA="data:text/html,<p>player</p>";
"""

# Camera, pas cu pas, la 1536 × 730: arhiva la pornire, „În direct” cu un player de probă (`data:`), „Oprește”, „Ascunde”, „Arată”, eșecul (fără
# `load`, cu un termen scurt), dublul clic și ordinea tastaturii.
CAMERA = CAM_UNELTE + r"""
{ const o={}; window.scrollTo(0,0); await asteapta(20); o.CAM_TEXT=CAM_TEXT;
  o.pornire=Object.assign(cam(),{complet:$("cadru").complete,nw:$("cadru").naturalWidth,martor:[...__iframe_src],straine:straine()});
  o.tab=tab(40);
  CAM_ADRESA=PLAYER_PROBA;
  clicD("cam-comuta",1); o.deschide=cam(); await asteapta(500); o.direct=cam();
  clicD("cam-comuta",1); await asteapta(20); o.oprit=cam();
  clicD("cam-comuta",1); await asteapta(500); o.direct2=cam();
  clicD("cam-ascunde",1); await asteapta(20); o.ascunsa=cam();
  clicD("cam-comuta",1); await asteapta(20); o.aratata=cam();
  // eșecul: playerul nu dă `load`, iar termenul trece
  opresteLoad(); CAM_TERMEN_MS=200; clicD("cam-comuta",1); o.esec_inainte=camSt(); await asteapta(400); o.esec=cam();
  lasaLoad(); CAM_TERMEN_MS=15000; camPune("arhiva"); await asteapta(20);
  // dublul clic: al doilea clic al unui dublu clic nu face nimic
  o.dublu={}; clicD("cam-comuta",1); clicD("cam-comuta",2); o.dublu.imediat=camSt(); o.dublu.iframe=nrIframe(); await asteapta(500); o.dublu.dupa=camSt();
  clicD("cam-ascunde",1); await asteapta(20); o.dublu.ascuns=camSt(); clicD("cam-comuta",1); await asteapta(20); o.dublu.aratat=camSt();
  clicD("cam-ascunde",2); await asteapta(20); o.dublu.final=camSt();
  o.martor=[...__iframe_src]; o.straine=straine(); rez.camera=o }
"""

# Un mod ales din afara ecranului (ai, fix, max_pressure), un mod necunoscut ori lipsă, și tastele 3, 4, 5, care nu mai aleg nimic; apoi
# dublul clic (`detail` 2, ca la CAMERA) pe „Revino…” și pe „Comandă manuală” (K4).
MOD_AFARA = CAM_UNELTE + r"""
{ const o={moduri:{}}; const vizibile=()=>["b-alege","revino"].filter(id=>arata($(id))), deschisa=()=>$("confirm").classList.contains("vizibil");
  for(const m of ["ai","fix","max_pressure"]){ await pune_({mod:m},undefined,60);
    const x={nume:MODURI[m].nume,cine:$("cine-acum").textContent,alege_ascuns:$("b-alege").hidden,vizibile:vizibile()};
    tasta("2"); await asteapta(60); x.tasta2={deschisa:deschisa(),text:$("confirm-text").textContent}; if(deschisa()) $("nu").click(); await asteapta(60);
    const n=__posts.length; $("revino").click(); await asteapta(60); x.revino={deschisa:deschisa(),text:$("confirm-text").textContent,buton:$("da").textContent};
    if(deschisa()) await $("da").onclick(); await asteapta(60); x.trimise=__posts.slice(n);
    await pune_({},undefined,1100); o.moduri[m]=x }
  const nec=async s=>{ __st(__CAM,s); await actualizeaza(); await asteapta(60); return {cine:$("cine-acum").textContent,vizibile:vizibile(),alege_ascuns:$("b-alege").hidden} };
  o.xyz=await nec(SIMP({mod:"xyz"})); { const s=SIMP(); delete s.mod; o.fara_mod=await nec(s) } await pune_({},undefined,60);
  o.taste={};
  for(const m of ["program","ai"]){ await pune_({mod:m},undefined,60); const n=__posts.length, ni=__intv.length, pasi=[];
    for(const k of ["3","4","5"]){ tasta(k); await asteapta(60); pasi.push({tasta:k,deschisa:deschisa()}); if(deschisa()) $("nu").click() }
    o.taste[m]={pasi,trimise:__posts.slice(n),interventii:__intv.length-ni} }
  // K4: al doilea clic al unui dublu clic, singur, nu deschide confirmarea; după primul, n-o închide și n-o schimbă
  const caz=async(pune,id)=>{ await pune(); await asteapta(60); clicD(id,2); await asteapta(20); const x={doar_al_doilea:deschisa()};
    clicD(id,1); await asteapta(20); x.primul=deschisa(); const t=$("confirm-text").textContent; clicD(id,2); await asteapta(20);
    Object.assign(x,{dupa_al_doilea:deschisa(),acelasi_text:$("confirm-text").textContent===t,text:t}); if(deschisa()) $("nu").click(); await asteapta(20); return x };
  o.dublu={revino:await caz(async()=>{ __st(__CAM,SIMM({timp_sim:900,verde_s:10})); await actualizeaza() },"revino"),alege:await caz(()=>pune_({},undefined,0),"b-alege")};
  await pune_({},undefined,60); rez.afara=o }
"""

# „Detalii” pe lățime: închise, deschise, închise din nou, cu camera arătată și ascunsă (cu oblonul, aceeași geometrie); apoi starea de după
# pașii demonstrației, cu cinci comenzi refăcute în „Ultimele comenzi” și camera veche (A3), și „Detalii” cu camera „În direct” (B7).
DETALII_LAT = CAM_UNELTE + r"""
{ const o={}; const sec=document.querySelector(".col.harta>.schema");
  // locul de sub conținut al unui cartonaș: de la capătul de jos al celui mai de jos copil (cu marginea lui) la capătul zonei de conținut. Rândul
  // „Detaliilor” are înălțimea celui mai înalt cartonaș, deci la acela locul e ≈0 oricât spațiu ar mai fi în fereastră
  const rezerva=e=>{ const s=getComputedStyle(e), jos=R(e).top+e.clientTop+e.clientHeight-parseFloat(s.paddingBottom)+e.scrollTop;
    const m=Math.max(...[...e.children].filter(c=>c.getClientRects().length).map(c=>R(c).bottom+parseFloat(getComputedStyle(c).marginBottom)));
    return isFinite(m)?z(jos-m):null };
  // rezerva cartonașului traficului (R1): cu câți pixeli de conținut în plus (încercați pe rând, ca padding sub conținut) nu apare încă nicio bară,
  // nici în cartonaș, nici în pagină; apoi cartonașul revine cum era
  const rezervaDeb=()=>{ const p=$("p-deb"), pb=parseFloat(getComputedStyle(p).paddingBottom); let h=0;
    for(;h<120;h++){ p.style.paddingBottom=(pb+h+1)+"px"; if(p.scrollHeight>p.clientHeight+1||document.documentElement.scrollHeight>innerHeight) break }
    p.style.paddingBottom=""; return h };
  const lat=()=>{ const d=$("detalii"), cs=getComputedStyle(sec);
    return {deschis:!d.hidden,expanded:$("b-detalii").getAttribute("aria-expanded"),
      sectiuni:[...d.querySelectorAll(":scope>section")].map(e=>Object.assign(loc(e),{id:e.id||e.getAttribute("aria-labelledby"),w:z(R(e).width),h:z(R(e).height),sh:e.scrollHeight,ch:e.clientHeight,rez:rezerva(e),copii:[...e.children].map(c=>[c.tagName,c.id,z(R(c).height)])})),
      detalii:d.hidden?null:loc(d),col:loc(col),banda:loc(banda),camera:loc($("camera")),
      schema:Object.assign(loc(sec),{pr:parseFloat(cs.paddingRight),bdr:parseFloat(cs.borderRightWidth)}),
      footer:loc(document.querySelector("footer")),b_detalii:loc($("b-detalii")),detalii_in_col:col.contains($("b-detalii")),
      alege:loc($("b-alege")),obj:getComputedStyle($("cadru")).objectPosition,sh:document.documentElement.scrollHeight,vh:innerHeight} };
  window.scrollTo(0,0); await asteapta(20);
  o.inchis=lat(); $("b-detalii").click(); await asteapta(150); o.deschis=lat(); $("b-detalii").click(); await asteapta(100); o.inchis_iar=lat();
  $("cam-ascunde").click(); await asteapta(100);
  o.ascunsa_inchis=lat(); $("b-detalii").click(); await asteapta(150); o.ascunsa_deschis=lat(); $("b-detalii").click(); await asteapta(100); o.ascunsa_inchis_iar=lat();
  $("cam-comuta").click(); await asteapta(50); o.camera_la_sfarsit=camSt();
  // „Ultimele comenzi” (T1): un rând e întreg doar dacă stă în întregime în zona care se VEDE din cartonaș, adică în cutia listei tăiată de zona
  // de conținut a secțiunii ei; tăiat, dacă se vede doar în parte; ascuns, dacă nu se vede deloc. `linii`: pe câte rânduri de text stă fiecare
  // comandă; `asteptat`: numele comenzilor, de la cea mai nouă (ordinea în care trebuie să apară)
  const linii=e=>{ const q=document.createRange(); q.selectNodeContents(e); const j=[...q.getClientRects()].filter(x=>x.width>0).map(x=>x.bottom).sort((a,b)=>a-b);
    let n=0, u=-1e9; for(const v of j) if(v>u+4){ n++; u=v } return n };
  const randuri=()=>{ const s=$("istoric").closest("section"), cs=getComputedStyle(s), sr=R(s), ci=R($("istoric"));
    const c={st:Math.max(ci.left,sr.left+s.clientLeft+parseFloat(cs.paddingLeft)),dr:Math.min(ci.right,sr.left+s.clientLeft+s.clientWidth-parseFloat(cs.paddingRight)),
      sus:Math.max(ci.top,sr.top+s.clientTop+parseFloat(cs.paddingTop)),jos:Math.min(ci.bottom,sr.top+s.clientTop+s.clientHeight-parseFloat(cs.paddingBottom))};
    const fel=r=>r.width<=0||r.height<=0||r.left>=c.dr-1||r.right<=c.st+1||r.top>=c.jos-1||r.bottom<=c.sus+1?"ascuns"
      :r.left>=c.st-1&&r.right<=c.dr+1&&r.top>=c.sus-1&&r.bottom<=c.jos+1?"intreg":"taiat";
    const li=[...document.querySelectorAll("#istoric-lista li")];
    return {titlu:fel(R(document.querySelector("#istoric-parte>b"))),lista:li.map(e=>fel(R(e))),linii:li.map(linii),texte:li.map(e=>e.textContent),
      zona:{st:z(c.st),dr:z(c.dr),sus:z(c.sus),jos:z(c.jos)},cutii:li.map(e=>loc(e))} };
  const asteptat=l=>[...l].sort((a,b)=>b.timestamp-a.timestamp).map(k=>numeComanda(k.mod,k.mod=="manual"?k.faza:undefined));
  // A3: la sfârșitul demonstrației: cinci comenzi în jurnal, camera veche, planul observat; banda în urmărire (`.urmarire`, de la „Da” din pasul 5,
  // fără reîncărcare), cu rândul direcției aplicate (T1); „Detalii” deschise. Fără `.urmarire` (după o reîncărcare), rândul de jos are mai mult loc
  cerere=null; istoric.length=0; refacut=false; modAnterior=null; modVazut=null;
  let cinci;
  { const t=Date.now()/1000; cinci=[["manual",900],["program",840],["manual",300],["manual",240],["program",60]].map(([mod,v])=>Object.assign({mod,timestamp:t-v},mod=="manual"?{faza:0}:{}));
    __st(Object.assign(JSON.parse(JSON.stringify(__CAM)),{_varsta_s:600000}),SIMP(),{comenzi:cinci,ora_server:t}); await actualizeaza(); await asteapta(60) }
  $("banda").classList.add("urmarire"); rezultat("Aplicat la 08:10:40: Verde pe Magheru și Lascăr Catargiu.","bun");
  window.scrollTo(0,0); $("b-detalii").click(); await asteapta(150);
  o.dupa_pasi=Object.assign(lat(),{istoric:document.querySelectorAll("#istoric-lista li").length,urmarire:banda.classList.contains("urmarire"),rezultat:$("rezultat").textContent,
    randuri:randuri(),asteptat:asteptat(cinci),rezerva_deb:rezervaDeb()});
  $("b-detalii").click(); await asteapta(100); $("banda").classList.remove("urmarire"); rezultat("");
  // T1: aceeași stare, cu cinci comenzi manuale cu nume lungi (direcții care se rup pe două rânduri, ca în fotografiile D5 „lungi”)
  cerere=null; istoric.length=0; refacut=false; modAnterior=null; modVazut=null;
  let lungi;
  { const t=Date.now()/1000; lungi=[[900,3],[840,4],[300,3],[240,4],[60,2]].map(([v,f])=>({mod:"manual",faza:f,timestamp:t-v}));
    __st(Object.assign(JSON.parse(JSON.stringify(__CAM)),{_varsta_s:600000}),SIMP(),{comenzi:lungi,ora_server:t}); await actualizeaza(); await asteapta(60) }
  $("banda").classList.add("urmarire"); rezultat("Aplicat la 08:10:40: Verde pe Magheru și Lascăr Catargiu.","bun");
  window.scrollTo(0,0); $("b-detalii").click(); await asteapta(150);
  o.dupa_pasi_lungi=Object.assign(lat(),{istoric:document.querySelectorAll("#istoric-lista li").length,urmarire:banda.classList.contains("urmarire"),randuri:randuri(),asteptat:asteptat(lungi)});
  $("b-detalii").click(); await asteapta(100); $("banda").classList.remove("urmarire"); rezultat("");
  // B7: „Detalii” deschise și camera „În direct” (player de probă): legătura pe rândul ei, „Oprește” și „Ascunde” împreună, în dreapta
  CAM_ADRESA=PLAYER_PROBA; window.scrollTo(0,0); $("b-detalii").click(); await asteapta(150); $("cam-comuta").click(); await asteapta(500);
  o.direct_detalii={stare:camSt(),comuta:cutieDe($("cam-comuta")),ascunde:cutieDe($("cam-ascunde")),legatura:cutieDe($("cam-legatura")),text:cutieDe($("cam-text"))};
  camPune("arhiva"); await asteapta(20); $("b-detalii").click(); await asteapta(100);
  o.martor=[...__iframe_src]; rez.lat=o }
"""

# Propoziția de sub titlul cartonașului „Semaforul, în cifre” (#faza-det), în formele ei, cu „Detalii” deschise,
# în starea cea mai înaltă a „Planului observat” (cinci comenzi în jurnal, banda în urmărire, cu rândul direcției aplicate) și în comanda
# manuală: pentru fiecare formă, rândurile ei, cutiile din afara cartonașului, cutiile de sub propoziție, barele, derularea, „Ultimele comenzi”.
# `rare`: pasul roșu de după o fază cu risc, singura formă cu cinci rânduri (își ține tot locul de afară; în cartonaș, un rând din istoric)
FRAZA_LOC = CAM_UNELTE + r"""
{ const o={};
  const Q=e=>{ if(!e||!arata(e)) return null; const b=R(e); return [z(b.left),z(b.top),z(b.width),z(b.height)] };
  const nl=e=>{ if(!e||!e.textContent) return 0; const q=document.createRange(); q.selectNodeContents(e); const j=[...q.getClientRects()].filter(x=>x.width>0).map(x=>x.bottom).sort((a,b)=>a-b);
    let n=0, u=-1e9; for(const v of j) if(v>u+4){ n++; u=v } return n };
  const sec=()=>[...$("detalii").querySelectorAll(":scope>section")];
  const zona=s=>{ const cs=getComputedStyle(s), sr=R(s); return {st:sr.left+s.clientLeft+parseFloat(cs.paddingLeft),dr:sr.left+s.clientLeft+s.clientWidth-parseFloat(cs.paddingRight),
    sus:sr.top+s.clientTop+parseFloat(cs.paddingTop),jos:sr.top+s.clientTop+s.clientHeight-parseFloat(cs.paddingBottom)} };
  const fel=(e,s)=>{ if(!e||!arata(e)) return "lipsa"; const c=zona(s), r=R(e);
    return r.width<=0||r.height<=0||r.left>=c.dr-1||r.right<=c.st+1||r.top>=c.jos-1||r.bottom<=c.sus+1?"ascuns":r.left>=c.st-1&&r.right<=c.dr+1&&r.top>=c.sus-1&&r.bottom<=c.jos+1?"intreg":"taiat" };
  const masura=()=>{ const s=sec(), li=[...document.querySelectorAll("#istoric-lista li")];
    return {fd:$("faza-det").textContent,n:nl($("faza-det")),deschis:!$("detalii").hidden,
      afara:{schema:Q(document.querySelector(".col.harta>.schema")),banda:Q(banda),camera:Q($("camera")),vedere:Q($("cam-vedere")),b_detalii:Q($("b-detalii")),
        detalii:Q($("detalii")),cifre:Q(s[0]),grafic:Q(s[1]),trafic:Q(s[2])},
      sub:{faza_det:Q($("faza-det")),cozi:Q($("cozi")),max_coada:Q($("max-coada")),sursa:Q($("sursa")),titlu:Q(document.querySelector("#istoric-parte>b"))},
      sh:document.documentElement.scrollHeight,vh:innerHeight,bare:s.map(e=>e.scrollHeight>e.clientHeight+1),
      titlu:fel(document.querySelector("#istoric-parte>b"),s[0]),li:li.map(e=>fel(e,s[0]))} };
  const t0=Date.now()/1000;
  const CINCI=[["manual",900],["program",840],["manual",300],["manual",240],["program",60]].map(([mod,v])=>Object.assign({mod,timestamp:t0-v},mod=="manual"?{faza:0}:{}));
  const CAMS=Object.assign(JSON.parse(JSON.stringify(__CAM)),{_varsta_s:600000});
  const stare=(mod,x)=>{ if(mod=="manual") return SIMM(Object.assign({timp_sim:500},x));
    const s=__pasi(Object.assign({mod:"program",mod_program:"plan_observat",timp_sim:500},debit,x)); if(VAR=="cu") s.urmeaza=URM(1,41); return s };
  const aplica=async(mod,x)=>{ __st(CAMS,stare(mod,x),{comenzi:CINCI,ora_server:t0}); await actualizeaza(); await asteapta(30);
    if(!banda.classList.contains("urmarire")) banda.classList.add("urmarire");
    if(!$("rezultat").textContent.startsWith("Aplicat")) rezultat("Aplicat la 08:10:40: Verde pe Magheru și Lascăr Catargiu.","bun");
    await asteapta(10) };
  // forma: [faza, faza-țintă, pas, „încă N s”, verde_s, vehicule, pietoni]
  const F=([f,t,pas,inca,v,nv,np])=>({faza:f,faza_nume:__FAZE[f],faza_tinta:t,pas,pas_ramas_s:inca,verde_s:v,vehicule_in_retea:nv,pietoni_in_retea:np});
  const FORME={
    program:[[0,0,"verde",null,9,1,0],[1,1,"verde",null,100,123,8],[2,2,"verde",null,40,1500,150],[0,1,"degajare",5,40,1500,150],[1,2,"degajare",null,40,1,0],
      [0,1,"galben",3,40,123,8],[1,2,"galben",null,40,1500,150],[1,2,"rosu",2,40,1500,150],[2,0,"rosu",null,40,1,0]],
    manual:[[0,0,"verde",null,9,1,0],[3,3,"verde",null,61,123,8],[4,4,"verde",null,100,1500,150],[1,2,"degajare",5,40,1500,150],[2,0,"galben",null,40,1,0],
      [4,3,"rosu",2,40,1,0]]};
  const RARE={program:[0,3,"rosu",2,40,1500,150],manual:[4,0,"rosu",2,40,1500,150]};
  for(const mod of ["program","manual"]){
    cerere=null; istoric.length=0; refacut=false; modAnterior=null; modVazut=null; banda.classList.remove("urmarire"); rezultat("");
    await aplica(mod,F(FORME[mod][0])); window.scrollTo(0,0); if($("detalii").hidden) $("b-detalii").click(); await asteapta(150);
    const L=[]; for(const f of FORME[mod]){ await aplica(mod,F(f)); L.push(masura()) }
    await aplica(mod,F(RARE[mod])); const rara=masura();
    await aplica(mod,F(FORME[mod][0])); o[mod]={forme:L,rara,inapoi:masura()};
    $("b-detalii").click(); await asteapta(100) }
  banda.classList.remove("urmarire"); rezultat(""); rez.fraza=o }
"""


# Rândul celei mai lungi cozi (#max-coada), cu „Detalii” deschise, în starea cea mai înaltă a „Planului observat”
# (cinci comenzi în jurnal, banda în urmărire): fiecare dintre cele patru străzi singură, cu 1, 9, 12, 99, 123 și 999 de vehicule oprite; două
# egalități (una lungă, una scurtă), nicio coadă, date vechi. Pentru fiecare: textul, rândurile lui și cutiile lui, ale lui #sursa și ale
# titlului „Ultimele comenzi”.
COADA_LOC = CAM_UNELTE + r"""
{ const o={singure:[],alte:{}};
  const Q=e=>{ if(!e||!arata(e)) return null; const b=R(e); return [z(b.left),z(b.top),z(b.width),z(b.height)] };
  const nl=e=>{ if(!e||!e.textContent) return 0; const q=document.createRange(); q.selectNodeContents(e); const j=[...q.getClientRects()].filter(x=>x.width>0).map(x=>x.bottom).sort((a,b)=>a-b);
    let n=0, u=-1e9; for(const v of j) if(v>u+4){ n++; u=v } return n };
  const t0=Date.now()/1000;
  const CINCI=[["manual",900],["program",840],["manual",300],["manual",240],["program",60]].map(([mod,v])=>Object.assign({mod,timestamp:t0-v},mod=="manual"?{faza:0}:{}));
  const CAMS=Object.assign(JSON.parse(JSON.stringify(__CAM)),{_varsta_s:600000});
  const baza={faza:0,faza_nume:__FAZE[0],faza_tinta:0,pas:"verde",pas_ramas_s:null,verde_s:9,vehicule_in_retea:123,pietoni_in_retea:8};
  const stare=(x,veche)=>{ const s=__pasi(Object.assign({mod:"program",mod_program:"plan_observat",timp_sim:500},debit,baza,x)); if(VAR=="cu") s.urmeaza=URM(1,41);
    if(veche) s._varsta_s=50; return s };
  const aplica=async(x,veche)=>{ __st(CAMS,stare(x,veche),{comenzi:CINCI,ora_server:t0}); await actualizeaza(); await asteapta(30);
    if(!banda.classList.contains("urmarire")) banda.classList.add("urmarire");
    if(!$("rezultat").textContent.startsWith("Aplicat")) rezultat("Aplicat la 08:10:40: Verde pe Magheru și Lascăr Catargiu.","bun");
    await asteapta(10) };
  const masura=()=>({text:$("max-coada").textContent,n:nl($("max-coada")),deschis:!$("detalii").hidden,
    max_coada:Q($("max-coada")),sursa:Q($("sursa")),titlu:Q(document.querySelector("#istoric-parte>b"))});
  const cozi=x=>({coada_brate:Object.assign({magheru:0,catargiu:0,dacia_est:0,dacia_vest:0,pietoni:4},x)});
  cerere=null; istoric.length=0; refacut=false; modAnterior=null; modVazut=null; banda.classList.remove("urmarire"); rezultat("");
  await aplica({}); window.scrollTo(0,0); if($("detalii").hidden) $("b-detalii").click(); await asteapta(150);
  for(const s of ["catargiu","dacia_est","magheru","dacia_vest"]) for(const n of [1,9,12,99,123,999]){ await aplica(cozi({[s]:n})); o.singure.push(Object.assign({strada:NUME[s],nr:n},masura())) }
  await aplica(cozi({catargiu:12,dacia_vest:12})); o.alte.egal_lung=masura();
  await aplica(cozi({magheru:12,dacia_vest:12})); o.alte.egal_scurt=masura();
  await aplica(cozi({})); o.alte.zero=masura();
  await aplica(cozi({catargiu:999}),true); o.alte.vechi=masura();
  $("b-detalii").click(); await asteapta(100); banda.classList.remove("urmarire"); rezultat(""); rez.coada=o }
"""

# Egalitățile din rândul celei mai lungi cozi, cu „Detalii” deschise, în starea cea mai înaltă a „Planului observat” (cinci comenzi,
# banda în urmărire): fiecare stradă singură (1, 12, 999), toate egalitățile de două, trei și patru străzi (12, 99), apoi date vechi (o stradă, o
# egalitate de două). Pentru fiecare: rândurile lui #max-coada; locul lui #sursa, al titlului „Ultimele comenzi” și al celorlalte rânduri, față de
# capătul de sus al cartonașului; barele, derularea și rândurile listei (întregi, tăiate, ascunse).
EGALITATI_LOC = CAM_UNELTE + r"""
{ const o={stari:[]};
  const Q=e=>{ if(!e||!arata(e)) return null; const b=R(e); return [z(b.left),z(b.top),z(b.width),z(b.height)] };
  const nl=e=>{ if(!e||!e.textContent) return 0; const q=document.createRange(); q.selectNodeContents(e); const j=[...q.getClientRects()].filter(x=>x.width>0).map(x=>x.bottom).sort((a,b)=>a-b);
    let n=0, u=-1e9; for(const v of j) if(v>u+4){ n++; u=v } return n };
  const sec=()=>[...$("detalii").querySelectorAll(":scope>section")];
  const zona=s=>{ const cs=getComputedStyle(s), sr=R(s); return {st:sr.left+s.clientLeft+parseFloat(cs.paddingLeft),dr:sr.left+s.clientLeft+s.clientWidth-parseFloat(cs.paddingRight),
    sus:sr.top+s.clientTop+parseFloat(cs.paddingTop),jos:sr.top+s.clientTop+s.clientHeight-parseFloat(cs.paddingBottom)} };
  const fel=(e,s)=>{ if(!e||!arata(e)) return "lipsa"; const c=zona(s), r=R(e);
    return r.width<=0||r.height<=0||r.left>=c.dr-1||r.right<=c.st+1||r.top>=c.jos-1||r.bottom<=c.sus+1?"ascuns":r.left>=c.st-1&&r.right<=c.dr+1&&r.top>=c.sus-1&&r.bottom<=c.jos+1?"intreg":"taiat" };
  const t0=Date.now()/1000;
  const CINCI=[["manual",900],["program",840],["manual",300],["manual",240],["program",60]].map(([mod,v])=>Object.assign({mod,timestamp:t0-v},mod=="manual"?{faza:0}:{}));
  const CAMS=Object.assign(JSON.parse(JSON.stringify(__CAM)),{_varsta_s:600000});
  const baza={faza:0,faza_nume:__FAZE[0],faza_tinta:0,pas:"verde",pas_ramas_s:null,verde_s:9,vehicule_in_retea:123,pietoni_in_retea:8};
  const stare=(x,veche)=>{ const s=__pasi(Object.assign({mod:"program",mod_program:"plan_observat",timp_sim:500},debit,baza,x)); if(VAR=="cu") s.urmeaza=URM(1,41);
    if(veche) s._varsta_s=50; return s };
  const aplica=async(x,veche)=>{ __st(CAMS,stare(x,veche),{comenzi:CINCI,ora_server:t0}); await actualizeaza(); await asteapta(30);
    if(!banda.classList.contains("urmarire")) banda.classList.add("urmarire");
    if(!$("rezultat").textContent.startsWith("Aplicat")) rezultat("Aplicat la 08:10:40: Verde pe Magheru și Lascăr Catargiu.","bun");
    await asteapta(10) };
  const masura=(tip,strazi,nr)=>{ const s=sec(), c=R(s[0]).top, rel=e=>{ const q=Q(e); return q?[z(q[1]-c),q[3]]:null }, li=[...document.querySelectorAll("#istoric-lista li")];
    return {tip,strazi,nr,text:$("max-coada").textContent,n:nl($("max-coada")),deschis:!$("detalii").hidden,cifre:Q(s[0]),alerta:!!document.querySelector("#alerte .alerta"),
      faza_det:rel($("faza-det")),cozi:rel($("cozi")),max_coada:rel($("max-coada")),sursa:rel($("sursa")),titlu:rel(document.querySelector("#istoric-parte>b")),
      bare:s.map(e=>e.scrollHeight>e.clientHeight+1),sh:document.documentElement.scrollHeight,vh:innerHeight,
      titlu_fel:fel(document.querySelector("#istoric-parte>b"),s[0]),li:li.map(e=>fel(e,s[0]))} };
  const cozi=x=>({coada_brate:Object.assign({magheru:0,catargiu:0,dacia_est:0,dacia_vest:0,pietoni:4},x)});
  const STR=["catargiu","dacia_est","magheru","dacia_vest"];
  cerere=null; istoric.length=0; refacut=false; modAnterior=null; modVazut=null; banda.classList.remove("urmarire"); rezultat("");
  await aplica({}); window.scrollTo(0,0); if($("detalii").hidden) $("b-detalii").click(); await asteapta(150);
  for(const s of STR) for(const n of [1,12,999]){ await aplica(cozi({[s]:n})); o.stari.push(masura("singura",[s],n)) }
  const egal=async(L,n,veche)=>{ await aplica(cozi(Object.fromEntries(L.map(s=>[s,n]))),veche); o.stari.push(masura(veche?"vechi":"egal"+L.length,L,n)) };
  for(let i=0;i<4;i++) for(let j=i+1;j<4;j++) for(const n of [12,99]) await egal([STR[i],STR[j]],n);
  for(let i=0;i<4;i++) for(const n of [12,99]) await egal(STR.filter((_,j)=>j!=i),n);
  for(const n of [12,99]) await egal(STR,n);
  await egal(["catargiu"],12,true); await egal(["catargiu","dacia_vest"],12,true);
  $("b-detalii").click(); await asteapta(100); banda.classList.remove("urmarire"); rezultat(""); rez.egal=o }
"""

# Graficul cu date vechi, cu „Detalii” deschise, în starea cea mai înaltă a rândului de sus (banda în urmărire, rândul „Aplicat”, cinci
# comenzi): simularea nu mai trimite date (alerta de sus, comenzile blocate), cu istoricul cozii de
# 10 minute și cu zero, una ori două schimbări de mod în el; pentru fiecare: barele cartonașelor, cât lipsește graficului, chenarul, înălțimile
# copiilor lui, rândurile rezumatului, derularea.
DATE_VECHI = CAM_UNELTE + r"""
{ const o={};
  const nl=e=>{ if(!e||!e.textContent) return 0; const q=document.createRange(); q.selectNodeContents(e); const j=[...q.getClientRects()].filter(x=>x.width>0).map(x=>x.bottom).sort((a,b)=>a-b);
    let n=0, u=-1e9; for(const v of j) if(v>u+4){ n++; u=v } return n };
  const sec=()=>[...$("detalii").querySelectorAll(":scope>section")];
  const t0=Date.now()/1000;
  const CINCI=[["manual",900],["program",840],["manual",300],["manual",240],["program",60]].map(([mod,v])=>Object.assign({mod,timestamp:t0-v},mod=="manual"?{faza:0}:{}));
  const CAMS=Object.assign(JSON.parse(JSON.stringify(__CAM)),{_varsta_s:600000});
  const ist=Array.from({length:121},(_,i)=>[400+i*5,10+Math.round(8*Math.sin(i/4))]);
  const baza={faza:0,faza_nume:__FAZE[0],faza_tinta:0,pas:"verde",pas_ramas_s:null,verde_s:9,vehicule_in_retea:123,pietoni_in_retea:8};
  cerere=null; istoric.length=0; refacut=false; modAnterior=null; modVazut=null; banda.classList.remove("urmarire"); rezultat("");
  const istMare=Array.from({length:120},(_,i)=>[405+i*5,180+Math.round(80*Math.sin(i/4))]);   // 100–260 de vehicule, în 9 min 55 s
  for(const [nume,L,I] of [["zero",[]],["una",[[100,"manual"]]],["doua",[[160,"manual"],[100,"program"]]],["mare",[[160,"manual"],[100,"program"]],istMare]]){
    const s=__pasi(Object.assign({mod:"program",mod_program:"plan_observat",timp_sim:1000},debit,baza,
      {istoric_coada:I||ist,coada_brate:{magheru:0,catargiu:999,dacia_est:0,dacia_vest:0,pietoni:4}})); if(VAR=="cu") s.urmeaza=URM(1,41); s._varsta_s=50;
    __st(CAMS,s,{comenzi:CINCI,ora_server:t0});
    schimbari.length=0; L.forEach(([v,mod])=>schimbari.push({t:1000-v,mod}));
    await actualizeaza(); await asteapta(60); banda.classList.add("urmarire");
    if(!$("rezultat").textContent.startsWith("Aplicat")) rezultat("Aplicat la 08:10:40: Verde pe Magheru și Lascăr Catargiu.","bun");
    window.scrollTo(0,0); if($("detalii").hidden) $("b-detalii").click(); await asteapta(150);
    const S=sec(), p=$("p-ist");
    o[nume]={vechi:p.classList.contains("vechi"),alerta:!!document.querySelector("#alerte .alerta"),sh_ist:p.scrollHeight,ch_ist:p.clientHeight,lipsa:p.scrollHeight-p.clientHeight,
      bare:S.map(e=>e.scrollHeight>e.clientHeight+1),h:S.map(e=>z(R(e).height)),sh:document.documentElement.scrollHeight,vh:innerHeight,
      rez_n:nl($("grafic-rez")),rez:$("grafic-rez").textContent,chenar:getComputedStyle(p).borderTopWidth,copii:[...p.children].map(c=>[c.id||c.tagName,z(R(c).height)])};
    $("b-detalii").click(); await asteapta(100) }
  schimbari.length=0; banda.classList.remove("urmarire"); rezultat(""); rez.vechi=o }
"""

# „Detalii” deschise cu cererea folosită în simulare (M5: cheia `cerere` a geamănului de acum), la mărimea ferestrei de lucru, în „Planul
# observat”: cartonașul traficului are titlul, nota sfertului, banda sferturilor, intrările și ieșirile cererii și pietonii din simulare. Cererile:
# ziua redată cu numere de trei cifre peste tot („trei_zi”) ori de patru cifre în patru celule („patru_zi”, scrise cu punctul miilor), profilul de
# referință cu --trafic profil („profil”, fără bandă) și la un sfert lipsă („lipsa”, cu banda, fără „acum”); fiecare cu simularea vie ori veche
# (40 s: ultimele valori, ca date vechi), în repaus, în urmărire (o comandă, banda în urmărire, rândul „Aplicat”) și cu cinci comenzi. Starea de
# referință e cea a geamănului fără cerere (cartonașul gol), cu aceeași simulare vie ori veche. Orele din „Ultimele comenzi” sunt fixate
# (oreFixe). Pentru fiecare stare: cutiile din afara cartonașului traficului, barele, derularea, cum se vede fiecare copil și fiecare rând al
# traficului (întreg, tăiat, ascuns, în zona care se vede din cartonaș), locul liber de sub conținut, rezerva (ca în DETALII_LAT), cea mai mică
# literă (în afara etichetelor benzii, de 10 px, desenate în SVG).
STARE_CERERE = CERERI_JS + CAM_UNELTE + r"""
{ const o={stari:[]};
  const Q=e=>{ if(!e||!arata(e)||R(e).height<=0) return null; const b=R(e); return [z(b.left),z(b.top),z(b.width),z(b.height)] };
  const nl=e=>{ if(!e||!e.textContent) return 0; const q=document.createRange(); q.selectNodeContents(e); const j=[...q.getClientRects()].filter(x=>x.width>0).map(x=>x.bottom).sort((a,b)=>a-b);
    let n=0, u=-1e9; for(const v of j) if(v>u+4){ n++; u=v } return n };
  const sec=()=>[...$("detalii").querySelectorAll(":scope>section")];
  const viz=s=>{ const r=R(s); return {st:r.left+s.clientLeft,dr:r.left+s.clientLeft+s.clientWidth,sus:r.top+s.clientTop,jos:r.top+s.clientTop+s.clientHeight} };
  const zona=s=>{ const cs=getComputedStyle(s), c=viz(s); return {st:c.st+parseFloat(cs.paddingLeft),dr:c.dr-parseFloat(cs.paddingRight),sus:c.sus+parseFloat(cs.paddingTop),jos:c.jos-parseFloat(cs.paddingBottom)} };
  const fel=(e,c)=>{ const r=R(e); return r.width<=0||r.height<=0?"gol":r.bottom<=c.sus+1||r.top>=c.jos-1||r.right<=c.st+1||r.left>=c.dr-1?"ascuns"
    :r.top>=c.sus-1&&r.bottom<=c.jos+1&&r.left>=c.st-1&&r.right<=c.dr+1?"intreg":"taiat" };
  const rezervaDeb=()=>{ const p=$("p-deb"), pb=parseFloat(getComputedStyle(p).paddingBottom); let h=0;
    for(;h<120;h++){ p.style.paddingBottom=(pb+h+1)+"px"; if(p.scrollHeight>p.clientHeight+1||document.documentElement.scrollHeight>innerHeight) break }
    p.style.paddingBottom=""; return h };
  const t0=Date.now()/1000, F=l=>l.map(([mod,v])=>Object.assign({mod,timestamp:t0-v},mod=="manual"?{faza:0}:{}));
  const COMENZI={repaus:[],urmarire:F([["program",60]]),cinci:F([["manual",900],["program",840],["manual",300],["manual",240],["program",60]])};
  const cu=(c,x)=>Object.assign(JSON.parse(JSON.stringify(c)),x);
  const CERERI={trei_zi:cu(__CER.zi,{intrari:{magheru:987,catargiu:876,dacia_est:765,dacia_vest:654},
      iesiri:{magheru:666,catargiu:999,dacia_est:888,dacia_vest:555,mendeleev:777,caderea_bastiliei:444},pietoni_h:999}),
    patru_zi:cu(__CER.zi,{intrari:{magheru:1234,catargiu:876,dacia_est:765,dacia_vest:654},
      iesiri:{magheru:1876,catargiu:1987,dacia_est:888,dacia_vest:555,mendeleev:777,caderea_bastiliei:4444},pietoni_h:999}),
    profil:__CER.profil,lipsa:__CER.lipsa};
  const sim=(c,viu,x)=>{ const s=__pasi(Object.assign({mod:"program",mod_program:"plan_observat",timp_sim:900},debit,{faza:0,faza_nume:__FAZE[0],faza_tinta:0,pas:"verde",
    pas_ramas_s:null,verde_s:10,vehicule_in_retea:123,pietoni_in_retea:8})); if(VAR=="cu") s.urmeaza=URM(1,41);
    if(c) s.cerere=JSON.parse(JSON.stringify(c)); else delete s.cerere; if(!viu) s._varsta_s=40; if(x) Object.assign(s,x); return s };
  const aplica=async(c,tip,viu,x)=>{ cerere=null; istoric.length=0; refacut=false; modAnterior=null; modVazut=null; banda.classList.remove("urmarire"); rezultat(""); notaIstoric();
    __st(__CAM,sim(c,viu,x),{comenzi:COMENZI[tip],ora_server:t0}); await actualizeaza(); await asteapta(30);
    if(tip!="repaus"){ banda.classList.add("urmarire"); if(!$("rezultat").textContent.startsWith("Aplicat")) rezultat("Aplicat la 08:10:40: Verde pe Magheru și Lascăr Catargiu.","bun") }
    await actualizeaza(); oreFixe(); await asteapta(30); window.scrollTo(0,0) };
  const masura=(cn,viu,tip)=>{ const s=sec(), p=$("p-deb"), cs=getComputedStyle(p), c=viz(p), vede=e=>arata(e)&&R(e).height>0;
    const copii=[...p.children].filter(vede), randuri=[...p.querySelectorAll("tr")].filter(vede);
    let jos=c.sus+parseFloat(cs.paddingTop); for(const k of copii) jos=Math.max(jos,R(k).bottom+(parseFloat(getComputedStyle(k).marginBottom)||0));
    const cuText=[p,...p.querySelectorAll("*")].filter(vede).filter(e=>!(e instanceof SVGElement)).filter(e=>[...e.childNodes].some(n=>n.nodeType==3&&n.textContent.trim()));
    const litere=cuText.map(e=>parseFloat(getComputedStyle(e).fontSize)); if(p.classList.contains("vechi")) litere.push(parseFloat(getComputedStyle($("t-deb"),"::after").fontSize));
    const zc=zona(s[0]), b=$("banda-cerere"), kb=arata(b)&&R(b).width>0?R(b).width/250:0;
    return {cer:cn,viu,tip,deschis:!$("detalii").hidden,urmarire:banda.classList.contains("urmarire"),rezultat:$("rezultat").textContent,
      afara:{schema:Q(document.querySelector(".col.harta>.schema")),banda:Q(banda),camera:Q($("camera")),vedere:Q($("cam-vedere")),b_detalii:Q($("b-detalii")),
        alege:Q($("b-alege")),detalii:Q($("detalii")),cifre:Q(s[0]),grafic:Q(s[1]),trafic:Q(s[2]),
        faza_det:Q($("faza-det")),cozi:Q($("cozi")),max_coada:Q($("max-coada")),sursa:Q($("sursa")),istoric:Q($("istoric")),titlu:Q(document.querySelector("#istoric-parte>b")),
        canvas:Q($("grafic")),grafic_rez:Q($("grafic-rez"))},
      li:[...document.querySelectorAll("#istoric-lista li")].map(e=>fel(e,zc)),
      bare:s.map(e=>e.scrollHeight>e.clientHeight+1||e.scrollWidth>e.clientWidth+1),sh:document.documentElement.scrollHeight,vh:innerHeight,
      sw:document.documentElement.scrollWidth,cw:document.documentElement.clientWidth,
      trafic:{vechi:p.classList.contains("vechi"),nota:$("deb-nota").textContent,nota_n:nl($("deb-nota")),sfert:$("deb-sfert").textContent,sfert_n:nl($("deb-sfert")),
        debite:$("debite").textContent,titlu:$("t-deb").textContent,titlu_n:nl($("t-deb")),eticheta:$("t-deb").getAttribute("data-eticheta"),
        debite_n:$("debite").querySelectorAll("tr").length,pietoni_n:$("pietoni").querySelectorAll("tr").length,pietoni_ascuns:$("t-pietoni").hidden,
        banda_ascunsa:b.hasAttribute("hidden"),banda:Q(b),banda_loc:Q($("banda-loc")),scara:z(kb*1000)/1000,
        tinte:[...document.querySelectorAll("#banda-sferturi .sfert")].filter(vede).map(e=>({i:e.dataset.inceput,dis:e.disabled,w:z(R(e).width),h:z(R(e).height)})),
        litere_banda:[...b.querySelectorAll("text")].map(e=>z(parseFloat(e.getAttribute("font-size"))*kb)),
        etichete:[...b.querySelectorAll("text")].map(e=>{ const q=e.getBBox(); return {t:e.textContent,x:z(q.x),y:z(q.y),w:z(q.width),h:z(q.height)} }),
        numere:[...p.querySelectorAll("td.n")].map(e=>e.textContent),
        fel:[...copii.map(e=>[e.tagName+(e.id?"#"+e.id:""),fel(e,c)]),...randuri.map((e,i)=>["tr"+i,fel(e,c)])],
        liber:z(c.jos-parseFloat(cs.paddingBottom)-jos),litera_min:Math.min(...litere)},
      rezerva:rezervaDeb()} };
  await aplica(null,"repaus",true); window.scrollTo(0,0); if($("detalii").hidden) $("b-detalii").click(); await asteapta(150);
  for(const viu of [true,false]){
    for(const tip of ["repaus","urmarire","cinci"]){ await aplica(null,tip,viu); o.stari.push(masura("fara",viu,tip)) }
    for(const cn of Object.keys(CERERI)) for(const tip of ["repaus","urmarire","cinci"]){ await aplica(CERERI[cn],tip,viu); o.stari.push(masura(cn,viu,tip)) } }
  // saltul la un sfert, cu ziua redată la zi: așteptarea, ecoul aplicat și un respins (cel mai lung text), pe lângă îndemnul de mai sus
  o.salt=[]; const ECOU=(stare,motiv)=>({salt:{permis:true,ecou:{timestamp:77,inceput:"09:00",stare,motiv,t:899,citit_la:new Date(2026,11,6,8,10,0).getTime()/1000}}});
  const SALT_ST={asteapta:()=>{ salt.asteapta={inceput:"09:00",ts:null,la:performance.now()}; salt.ecouTs=null; salt.mesaj=null; return null },
    aplicat:()=>{ salt.asteapta=null; salt.ecouTs=77; salt.mesaj=null; return ECOU("aplicat",null) },
    respins:()=>{ salt.asteapta=null; salt.ecouTs=77; salt.mesaj=null; return ECOU("respins","ceas") }};
  for(const cn of ["trei_zi","patru_zi"]) for(const tip of ["repaus","urmarire","cinci"]) for(const [st,f] of Object.entries(SALT_ST)){
    const x=f(); await aplica(CERERI[cn],tip,true,x); o.salt.push(Object.assign(masura(cn,true,tip),{salt:st})) }
  salt.asteapta=null; salt.ecouTs=null; salt.mesaj=null;
  $("b-detalii").click(); await asteapta(100); banda.classList.remove("urmarire"); rezultat(""); rez.cerere=o }
"""

# Etichetele schimbărilor de mod din grafic: apelurile desenului (fillText, cu cutia măsurată a textului;
# moveTo / lineTo, cu culoarea și linia punctată; clearRect), prinse în ordinea lor, pentru stări cu schimbări la 20, 46 și 106 s una de alta,
# trei în două minute, una de acum 5 s (lângă marginea din dreapta), una de acum 595 s (lângă marginea din stânga), patru dese și nume lungi.
# Istoricul cozii acoperă 10 minute (`ACUM` = capătul lui); schimbările se dau direct listei paginii, iar graficul se desenează o dată pe stare.
GRAFIC_ETICHETE = CAM_UNELTE + r"""
{ const o={}; const jurnal=[]; const P=CanvasRenderingContext2D.prototype, ft=P.fillText, mt=P.moveTo, lt=P.lineTo, cr=P.clearRect;
  P.fillText=function(t,X,Y,...a){ if(this.canvas.id=="grafic"){ const q=this.measureText(t);
    jurnal.push({tip:"text",t:String(t),x:z(X),y:z(Y),al:this.textAlign,bl:this.textBaseline,st:z(X-q.actualBoundingBoxLeft),dr:z(X+q.actualBoundingBoxRight),
      sus:z(Y-q.actualBoundingBoxAscent),jos:z(Y+q.actualBoundingBoxDescent)}) } return ft.call(this,t,X,Y,...a) };
  P.moveTo=function(X,Y){ if(this.canvas.id=="grafic") jurnal.push({tip:"m",x:z(X),y:z(Y),c:this.strokeStyle,d:this.getLineDash().length}); return mt.call(this,X,Y) };
  P.lineTo=function(X,Y){ if(this.canvas.id=="grafic") jurnal.push({tip:"l",x:z(X),y:z(Y),c:this.strokeStyle,d:this.getLineDash().length}); return lt.call(this,X,Y) };
  P.clearRect=function(X,Y,W,H){ if(this.canvas.id=="grafic") jurnal.push({tip:"c",x:z(X),y:z(Y),w:z(W),h:z(H)}); return cr.call(this,X,Y,W,H) };
  window.scrollTo(0,0); if($("detalii").hidden) $("b-detalii").click(); await asteapta(150);
  const ACUM=1000, ist=Array.from({length:121},(_,i)=>[ACUM-600+i*5,10+Math.round(8*Math.sin(i/4))]);
  const STARI={unu:[[100,"manual"]],d20:[[120,"manual"],[100,"program"]],d46:[[146,"manual"],[100,"program"]],d106:[[206,"manual"],[100,"program"]],
    trei_2min:[[150,"manual"],[90,"program"],[30,"manual"]],acum5:[[50,"manual"],[5,"program"]],acum5_d20:[[25,"manual"],[5,"program"]],
    v595:[[595,"manual"],[300,"program"]],v595_d20:[[595,"manual"],[575,"program"]],dese:[[65,"manual"],[45,"program"],[25,"manual"],[5,"program"]],
    lungi:[[140,"max_pressure"],[120,"fix"],[100,"ai"],[80,"xyz"]],proba3:[[114,"manual"],[60,"program"]]};
  for(const [k,L] of Object.entries(STARI)){ schimbari.length=0; L.forEach(([v,mod])=>schimbari.push({t:ACUM-v,mod})); jurnal.length=0; grafic(ist,true);
    const c=$("grafic"), w=c.clientWidth, s=c.closest("section");
    o[k]={w,hh:c.height/(window.devicePixelRatio||1),css_h:z(R(c).height),jurnal:jurnal.slice(),
      sch:L.map(([v,mod])=>({v,nume:MODURI[mod]?.nume||"mod necunoscut",px:z(38+(w-44)*(1-v/600))})),aria:c.getAttribute("aria-label"),
      sh_sec:s.scrollHeight,ch_sec:s.clientHeight,sh:document.documentElement.scrollHeight,vh:innerHeight} }
  P.fillText=ft; P.moveTo=mt; P.lineTo=lt; P.clearRect=cr; schimbari.length=0; $("b-detalii").click(); await asteapta(100); rez.grafic=o }
"""


# Golurile de fundal: probe la 8 px, cu `elementFromPoint`; o probă e „fundal” dacă primul strămoș (cu ea cu tot) cu
# `background-color` neprozirent e `body` ori `html`. `bloc_30`: există undeva un bloc de K × K probe de fundal, K = ⌈30 / 8⌉, adică un gol cu
# ambele laturi de cel puțin 30 px (sume prefix pe grilă); `cel_mai_mare` (algoritmul histogramei, după arie) rămâne doar pentru mesaj.
# Grila acoperă lățimea paginii (`clientWidth`): bara de derulare a ferestrei, unde derularea e îngăduită, nu e hârtie goală.
GOLURI_JS = r"""
const golOpac=e=>{ for(let x=e; x; x=x.parentElement){ const c=getComputedStyle(x).backgroundColor, m=c.match(/[\d.]+/g), a=!m?0:m.length>3?+m[3]:1; if(a>0) return x } return null };
const goluri=()=>{ const P=8, K=Math.ceil(30/P), nc=Math.floor(document.documentElement.clientWidth/P), nr=Math.floor(innerHeight/P), g=[], de=document.documentElement;
  for(let r=0;r<nr;r++){ const rand=[]; for(let c=0;c<nc;c++){ const e=document.elementFromPoint(c*P+P/2,r*P+P/2), b=e?golOpac(e):null; rand.push(!e||!b||b===document.body||b===de?1:0) } g.push(rand) }
  const hist=new Array(nc).fill(0); let best={arie:0,w:0,h:0,x:0,y:0};
  for(let r=0;r<nr;r++){ for(let c=0;c<nc;c++) hist[c]=g[r][c]?hist[c]+1:0; const stiva=[];
    for(let c=0;c<=nc;c++){ const h=c<nc?hist[c]:0;
      while(stiva.length&&hist[stiva[stiva.length-1]]>=h){ const hh=hist[stiva.pop()], x0=stiva.length?stiva[stiva.length-1]+1:0, w=c-x0;
        if(hh*w>best.arie) best={arie:hh*w,w:w*P,h:hh*P,x:x0*P,y:(r-hh+1)*P} }
      stiva.push(c) } }
  const S=Array.from({length:nr+1},()=>new Array(nc+1).fill(0));
  for(let r=0;r<nr;r++) for(let c=0;c<nc;c++) S[r+1][c+1]=g[r][c]+S[r][c+1]+S[r+1][c]-S[r][c];
  let bloc=null;
  for(let r=0;r+K<=nr&&!bloc;r++) for(let c=0;c+K<=nc;c++) if(S[r+K][c+K]-S[r][c+K]-S[r+K][c]+S[r][c]===K*K){ bloc={x:c*P,y:r*P,latura:K*P}; break }
  return {celule:[nc,nr],fundal:g.reduce((s,q)=>s+q.reduce((a,b)=>a+b,0),0),cel_mai_mare:best,bloc_30:!!bloc,bloc} };
"""

# „Amână” și „Schimbă acum”, aplicate (capturi.efect, după capturi.DEMO_BAZA): golurile și derularea, măsurate pe pagina de sus
EFECT_GOL = GOLURI_JS + r"""
window.scrollTo(0,0); await new Promise(r=>setTimeout(r,60));
{ const de=document.documentElement, rez={ecran:[innerWidth,innerHeight],sh:de.scrollHeight,vh:innerHeight,sw:de.scrollWidth,cw:de.clientWidth,y:scrollY,
    rezultat:$("rezultat").textContent,g:goluri()};
  const pre=document.createElement("pre"); pre.id="rez"; pre.textContent=JSON.stringify(rez); document.body.appendChild(pre) }
"""

# Umplerea ferestrei, în stările ecranului (arătate pe rând mai jos), cu camera arătată și cu ea ascunsă (oblonul: aceleași stări, același loc).
# Pentru fiecare stare: golurile (GOLURI_JS), sus și, unde se cere, jos după derulare; derularea; locurile schemei, comenzii și camerei.
UMPLERE = CAM_UNELTE + GOLURI_JS + r"""
{ const o={}, st={}, de=document.documentElement;
  const masoara=async(nume,derulare)=>{ window.scrollTo(0,0); await asteapta(60); const x={sh:de.scrollHeight,vh:innerHeight,sw:de.scrollWidth,cw:de.clientWidth,camera:camSt(),sus:goluri()};
    if(derulare){ window.scrollTo(0,de.scrollHeight); await asteapta(40); x.jos=goluri(); window.scrollTo(0,0); await asteapta(20) } o[nume]=x };
  // comanda manuală e mereu urmarea unei comenzi date de aici, deci banda are `.urmarire` (A1); la ieșire, pagina o pierde, ca la o reîncărcare
  const curata=async()=>{ if($("confirm").classList.contains("vizibil")) $("nu").click(); window.__netOK=true; $("banda").classList.remove("urmarire"); await pune_({},undefined,60) };
  const manual=async()=>{ __st(__CAM,SIMM({timp_sim:900,verde_s:10})); await actualizeaza(); $("banda").classList.add("urmarire"); await asteapta(60) };
  const locuri=()=>{ const p=$("cam-player"); return {banda:Object.assign(loc(banda),{w:z(R(banda).width)}),col:Object.assign(loc(col),{w:z(R(col).width)}),
    camera:loc($("camera")),vedere:cutieDe($("cam-vedere")),cadru:cutieDe($("cadru")),player:p?cutieDe(p):null,stare:camSt(),obj:getComputedStyle($("cadru")).objectPosition} };
  const schema=()=>{ const svg=$("svg-schema"), s=svg.closest("section"), cs=getComputedStyle(s), sj=s.querySelector(".schema-jos"), k=svg.getScreenCTM().a;
    const libera=s.clientHeight-parseFloat(cs.paddingTop)-parseFloat(cs.paddingBottom)-R(sj).height-parseFloat(getComputedStyle(sj).marginTop);
    const pe=e=>z(parseFloat(getComputedStyle(e).fontSize)*k), cu=q=>[...svg.querySelectorAll(q)].filter(e=>e.textContent.trim()).map(pe);
    return {svg_h:z(R(svg).height),libera:z(libera),etichete:cu('text[font-size="10"]:not([font-weight]),text[font-size="9.6"]'),
      litere:cu('text[font-weight]:not([font-size="9.6"])'),toate:cu("text"),faza:parseFloat(getComputedStyle($("faza")).fontSize)} };
  CAM_ADRESA=PLAYER_PROBA;
  // camera arătată
  await curata(); await masoara("repaus"); st.repaus={locuri:locuri(),schema:schema()};
  $("b-alege").click(); await asteapta(60); await masoara("confirmare_manual"); st.confirmare_manual={locuri:locuri()}; $("nu").click(); await asteapta(40);
  await manual(); await masoara("manual"); st.manual={locuri:locuri()};
  $("revino").click(); await asteapta(60); await masoara("revenire"); st.revenire={locuri:locuri()}; await curata();
  // A4: confirmarea unei faze cu risc, cu lista deschisă (a doua excepție declarată de la „fără derulare”): întâi cum o lasă focusul, apoi măsura;
  // dintr-o comandă manuală a ei, ca perechea „revenire” / „ascunsa_revenire” să pornească din aceeași stare (T3)
  await manual();
  { const lista=$("faze-risc").closest("details"); lista.open=true; document.querySelector('#faze-risc [data-faza="4"]').click(); await asteapta(60);
    st.confirmare_risc={y:z(scrollY),vh:innerHeight,deschisa:$("confirm").classList.contains("vizibil"),risc:$("confirm").classList.contains("risc"),focus:focus(),
      confirm:loc($("confirm")),da:loc($("da")),nu:loc($("nu")),bara:cutieDe(document.querySelector(".cam-bara")),camera:loc($("camera"))};
    await masoara("confirmare_risc",true); $("nu").click(); lista.open=false; await asteapta(40) }
  await curata();
  await pune_({mod:"ai"},undefined,60); await masoara("mod_afara"); st.mod_afara={locuri:locuri()}; await curata();
  opresteLoad(); CAM_TERMEN_MS=60000; $("cam-comuta").click(); await masoara("cam_deschide"); st.cam_deschide={locuri:locuri()};
  camPune("arhiva"); lasaLoad(); CAM_TERMEN_MS=15000;
  $("cam-comuta").click(); await asteapta(500); await masoara("cam_direct"); st.cam_direct={locuri:locuri()}; camPune("arhiva");
  opresteLoad(); CAM_TERMEN_MS=200; $("cam-comuta").click(); await asteapta(400); await masoara("cam_esec"); st.cam_esec={locuri:locuri()};
  lasaLoad(); CAM_TERMEN_MS=15000; camPune("arhiva"); await asteapta(20);
  // camera ascunsă: aceleași stări; imaginea e acoperită, iar restul ecranului stă pe loc
  $("cam-ascunde").click(); await asteapta(60);
  await masoara("ascunsa"); st.ascunsa={locuri:locuri()};
  $("b-alege").click(); await asteapta(60); await masoara("ascunsa_confirmare"); st.ascunsa_confirmare={locuri:locuri()}; $("nu").click(); await asteapta(40);
  await manual(); await masoara("ascunsa_manual"); st.ascunsa_manual={locuri:locuri()};
  $("revino").click(); await asteapta(60); await masoara("ascunsa_revenire"); st.ascunsa_revenire={locuri:locuri()}; await curata();
  await pune_({mod:"ai"},undefined,60); await masoara("ascunsa_mod_afara"); st.ascunsa_mod_afara={locuri:locuri()}; await curata();
  // „Detalii” deschise: cu camera ascunsă, cu ea arătată, apoi cu confirmarea revenirii (singura stare cu derulare îngăduită, D4)
  $("b-detalii").click(); await asteapta(150); await masoara("detalii_ascunsa"); st.detalii_ascunsa={schema:schema()};
  $("cam-comuta").click(); await asteapta(100); await masoara("detalii"); st.detalii={schema:schema()};
  await manual(); $("revino").click(); await asteapta(60); await masoara("detalii_revenire",true); await curata();
  $("b-detalii").click(); await asteapta(100);
  // fără legătură cu serverul, apoi fără simulare
  window.__netOK=false; await actualizeaza(); await asteapta(60); await masoara("fara_legatura"); await curata();
  __st(__CAM,null); simPrimitLa-=SIM_GOL_MS;   // citiri goale de cel puțin SIM_GOL_MS: blocarea
  await actualizeaza(); await asteapta(60); await masoara("blocat"); await curata();
  rez.umplere={goluri:o,stari:st,martor:[...__iframe_src],straine:straine()} }
"""

# Bara camerei în starea cea mai scundă a cartonașului ei (confirmarea unei faze cu risc, cu lista deschisă: pagina se derulează, A4),
# cu camera „În direct” (playerul de probă), „Se deschide…” (fără `load`) și în eșec; arhiva, doar măsurată. Cu pagina derulată jos: cutiile cartonașului,
# ale barei, ale legăturii și ale celor două butoane; textul barei și felul în care stă în pagină.
BARA_SCUNDA = CAM_UNELTE + r"""
{ const o={}; const lista=()=>$("faze-risc").closest("details");
  const masoara=async()=>{ window.scrollTo(0,document.documentElement.scrollHeight); await asteapta(40); const t=$("cam-text");
    const x={stare:camSt(),deschisa:$("confirm").classList.contains("vizibil"),risc:$("confirm").classList.contains("risc"),camera:cutieDe($("camera")),
      bara:cutieDe(document.querySelector(".cam-bara")),legatura:cutieDe($("cam-legatura")),comuta:cutieDe($("cam-comuta")),ascunde:cutieDe($("cam-ascunde")),
      vedere:cutieDe($("cam-vedere")),text:t.textContent,text_display:getComputedStyle(t).display,text_pozitie:getComputedStyle(t).position,text_cutie:cutieDe(t),
      y:z(scrollY),sh:document.documentElement.scrollHeight,vh:innerHeight};
    window.scrollTo(0,0); await asteapta(20); return x };
  const risc=async()=>{ __st(__CAM,SIMM({timp_sim:900,verde_s:10})); await actualizeaza(); banda.classList.add("urmarire"); await asteapta(60);
    lista().open=true; document.querySelector('#faze-risc [data-faza="4"]').click(); await asteapta(60) };
  const curata=async()=>{ if($("confirm").classList.contains("vizibil")) $("nu").click(); lista().open=false; banda.classList.remove("urmarire"); await pune_({},undefined,60) };
  CAM_ADRESA=PLAYER_PROBA; o.CAM_TEXT=CAM_TEXT;
  $("cam-comuta").click(); await asteapta(500); await risc(); o.direct=await masoara(); await curata(); camPune("arhiva"); await asteapta(20);
  opresteLoad(); CAM_TERMEN_MS=60000; $("cam-comuta").click(); await asteapta(60); await risc(); o.deschide=await masoara(); await curata();
  camPune("arhiva"); CAM_TERMEN_MS=200; $("cam-comuta").click(); await asteapta(400); lasaLoad(); CAM_TERMEN_MS=15000; await risc(); o.esec=await masoara(); await curata();
  camPune("arhiva"); await asteapta(20); await risc(); o.arhiva=await masoara(); await curata();
  o.martor=[...__iframe_src]; rez.bara=o }
"""

# Camera ascunsă = un oblon pe loc: în repaus, în confirmarea preluării, în comanda manuală, în confirmarea revenirii și cu „Detalii” deschise,
# cutiile schemei, comenzii, camerei și ale celor trei butoane ale comenzii, înainte de „Ascunde”, după el și după „Arată”.
OBLON = CAM_UNELTE + r"""
{ const o={}; const CUTII=[".col.harta","#banda","#camera","#cu-amana","#cu-schimba","#b-alege"];
  const prinde=()=>({cutii:Object.fromEntries(CUTII.map(q=>[q,cutieDe(document.querySelector(q))])),stare:camSt(),cadru:cutieDe($("cadru")),
    vedere:cutieDe($("cam-vedere")),iframe:nrIframe(),y:scrollY,sh:document.documentElement.scrollHeight,vh:innerHeight});
  const trei=async nume=>{ window.scrollTo(0,0); await asteapta(60); const a=prinde(); clicD("cam-ascunde",1); await asteapta(60); const b=prinde();
    clicD("cam-comuta",1); await asteapta(60); o[nume]={inainte:a,ascunsa:b,aratata:prinde()} };
  const curata=async()=>{ if($("confirm").classList.contains("vizibil")) $("nu").click(); await pune_({},undefined,60) };
  await curata(); await trei("repaus");
  $("b-alege").click(); await asteapta(60); await trei("confirmare_manual"); await curata();
  __st(__CAM,SIMM({timp_sim:900,verde_s:10})); await actualizeaza(); await asteapta(60); await trei("manual");
  $("revino").click(); await asteapta(60); await trei("revenire"); await curata();
  $("b-detalii").click(); await asteapta(150); await trei("detalii"); $("b-detalii").click(); await asteapta(100);
  rez.oblon=o }
"""


def pagina_martor(scenariu: str, varianta: str = "cu") -> str:
    """Ca `pagina_cu`, cu martorul `iframe`-urilor pus înaintea a orice altceva din scenariu."""
    return C.pagina(C.VERSIUNI["curent"].read_text(encoding="utf-8"),
                    (MARTOR_IFRAME + CU_COMUN + scenariu + CU_SFARSIT).replace("%VAR%", json.dumps(varianta)))


def _in(a: dict, b: dict, t: float = 1.0) -> bool:
    """Cutia `a` stă în cutia `b`, cu toleranța `t` (px)."""
    return a["sus"] >= b["sus"] - t and a["jos"] <= b["jos"] + t and a["st"] >= b["st"] - t and a["dr"] <= b["dr"] + t


class TestCameraSursa(unittest.TestCase):
    """Camera, pe fișiere, fără Chrome: fotografia de arhivă e chiar cea publicată, adresele sunt cele ale Webcam România, licența copiei e
    scrisă, iar pagina nu ține minte nimic între porniri (în afara „Detaliilor” deschise, în aceeași filă) și nu ia nimic din adresă."""

    def setUp(self):
        self.idx = C.VERSIUNI["curent"].read_text(encoding="utf-8")
        self.rad = Path(__file__).resolve().parents[1]

    def test_fara_cautari_dns_anticipate(self):
        """(B4) Pagina nu caută dinainte adresele legăturilor (Webcam România, OSM, GitHub) cât nu se apasă nimic."""
        self.assertIn('<meta http-equiv="x-dns-prefetch-control" content="off">', self.idx)

    def test_bara_camerei_nu_iese_din_cartonas(self):
        """(A4, T2) Când locul camerei e mai scund decât bara ei, bara se lipește sus, nu iese deasupra cartonașului (`safe center`).
        Testul din Chrome (`test_confirmarea_cu_risc_derulata_dar_intreaga`) nu deosebește `safe center` de `center`: rândul camerei e
        acolo destul de înalt pentru bară."""
        self.assertIn("contain:size;container:cam/size;justify-content:safe center}", self.idx)

    def test_textele_barei_camerei(self):
        """(B3, B10; T5) Textele barei în „direct” și în „esec”, cuvânt cu cuvânt, ca în documentație (§ 8, § 11.7). TestCamera le ia
        din pagină (CAM_TEXT), deci trece cu orice text."""
        self.assertIn('direct:"Playerul Webcam România – https://webcamromania.ro. Dacă nu pornește, apăsați ▶; dacă nu apare, folosiți legătura."', self.idx)
        self.assertIn('esec:"Imaginea în direct nu se deschide acum. Imagine de arhivă, 28.10.2026 · Webcam România – https://webcamromania.ro."', self.idx)
        self.assertNotIn("Simularea merge mai departe", self.idx)

    def test_arhiva_e_fotografia_publicata(self):
        import hashlib
        copia = (C.STATIC / "imagini" / "camera_arhiva.jpg").read_bytes()
        publicata = (self.rad / "docs" / "imagini" / "camera_piata_romana.jpg").read_bytes()
        self.assertEqual(len(copia), 445706)
        self.assertEqual(hashlib.sha256(copia).hexdigest(), hashlib.sha256(publicata).hexdigest())
        self.assertEqual(hashlib.sha256(copia).hexdigest(), "a3415f009a4a924bc56584deeed58a12a9e7942cd20c12bebb3afa5f73a0137f")

    def test_adresele_camerei(self):
        self.assertIn('let CAM_ADRESA="https://webcamromania.ro/embed/webcam-piata-romana-bucuresti/", CAM_TERMEN_MS=15000;', self.idx)
        self.assertEqual(self.idx.count('createElement("iframe")'), 1)
        self.assertIn("f.onload=", self.idx)                                 # de el atârnă TestCamera.test_esec
        self.assertNotIn('addEventListener("load"', self.idx)
        sandbox = re.findall(r'setAttribute\("sandbox","([^"]*)"\)', self.idx)
        self.assertEqual(len(sandbox), 1, sandbox)
        self.assertNotIn("allow-top-navigation", self.idx)                   # playerul nu poate muta dispeceratul
        pagina = json.loads((C.CONFIG_DIR / "camera.json").read_text(encoding="utf-8"))["sursa_pagina"]
        m = re.search(r'<a id="cam-legatura" href="([^"]+)"([^>]*)>', self.idx)
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), pagina)
        self.assertIn('target="_blank"', m.group(2))
        self.assertIn('rel="noopener"', m.group(2))

    def test_licenta_copiei(self):
        import tomllib
        reuse = tomllib.loads((self.rad / "REUSE.toml").read_text(encoding="utf-8"))
        cai = [p for a in reuse.get("annotations", []) if a.get("SPDX-License-Identifier") == "LicenseRef-Toate-drepturile-rezervate"
               for p in ([a["path"]] if isinstance(a.get("path"), str) else a.get("path", []))]
        self.assertIn("src/romana/dashboard/static/imagini/camera_*.jpg", cai)
        self.assertIn("src/romana/dashboard/static/imagini/camera_arhiva.jpg", (self.rad / "NOTICE").read_text(encoding="utf-8"))

    def test_fara_memorie_si_adresa(self):
        for urma in ("localStorage", "sessionStorage", "location.search", "location.hash"):
            self.assertNotIn(urma, self.idx)

    def test_detalii_tinute_doar_in_fila(self):
        """Singurul lucru ținut peste o reîncărcare: „Detalii” deschise, în intrarea de istoric a filei, scrisă într-un singur loc, în try,
        și citită doar la o reîncărcare; nicio intrare nouă de istoric."""
        self.assertEqual(self.idx.count("history.replaceState"), 1)
        self.assertIn("try{ history.replaceState(Object.assign({},history.state,{detalii:v}),\"\") }catch(e){}", self.idx)
        self.assertNotIn("pushState", self.idx)
        self.assertIn('try{ if(performance.getEntriesByType("navigation")[0].type==="reload"&&history.state&&history.state.detalii===true){', self.idx)


@unittest.skipUnless(Path(C.CHROME).exists(), "Chrome nu e instalat aici")
class TestCamera(unittest.TestCase):
    """Camera, în Chrome, la 1536 × 730 (scenariul CAMERA, cu martorul `iframe`-urilor): arhiva la pornire, playerul de probă (`data:`) la
    „În direct”, „Oprește” și „Ascunde” care scot playerul din pagină, eșecul, dublul clic, rețeaua neatinsă și ordinea tastaturii."""

    ARHIVA = "Imagine de arhivă, 28.10.2026 · Webcam România – https://webcamromania.ro"
    TITLU = "Playerul camerei Webcam România din Piața Romană"

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)
        cls.r = ruleaza_pagina(cls.d, pagina_martor(CAMERA), buget_ms=60000, ecran=(1536, 730))["camera"]
        cls.T = cls.r["CAM_TEXT"]

    def test_pornire(self):
        p = self.r["pornire"]
        self.assertEqual(p["stare"], "arhiva")
        self.assertTrue(p["complet"])
        self.assertEqual(p["nw"], 1920)
        self.assertEqual(p["iframe"], 0)
        self.assertEqual(p["martor"], [])
        self.assertEqual(p["straine"], [])
        self.assertEqual(p["text"], self.ARHIVA)
        self.assertEqual(self.T["arhiva"], self.ARHIVA)
        self.assertEqual(p["comuta"], "În direct")
        self.assertFalse(p["ascunde_ascuns"])
        self.assertFalse(p["legatura"])
        self.assertIsNotNone(p["cadru"])

    def test_direct(self):
        d = self.r["deschide"]
        self.assertEqual(d["stare"], "deschide", d)
        self.assertEqual(d["iframe"], 1)
        self.assertTrue(d["player"]["src"].startswith("data:"), d["player"])
        self.assertEqual(d["player"]["allow"], "autoplay; fullscreen")
        self.assertIsNotNone(d["player"]["sandbox"])
        self.assertNotIn("allow-top-navigation", d["player"]["sandbox"])
        self.assertEqual(d["player"]["title"], self.TITLU)
        self.assertEqual(d["text"], "Se deschide imaginea camerei…")
        self.assertEqual(d["comuta"], "Oprește")
        self.assertTrue(d["legatura"])
        v = self.r["direct"]
        self.assertEqual(v["stare"], "direct", v)
        self.assertEqual(v["text"], self.T["direct"])
        self.assertEqual(v["anunt"], self.T["direct"])
        self.assertEqual(v["comuta"], "Oprește")
        self.assertIsNone(v["cadru"])                                        # fotografia nu mai are cutie
        self.assertTrue(v["legatura"])
        self.assertIsNotNone(v["vedere"])
        self.assertIsNotNone(v["player"]["cutie"])
        self.assertTrue(_in(v["player"]["cutie"], v["vedere"]), v)           # playerul întreg, în locul camerei

    def test_opreste_si_ascunde_scot_iframe(self):
        o = self.r["oprit"]
        self.assertEqual((o["stare"], o["iframe"], o["comuta"], o["legatura"]), ("arhiva", 0, "În direct", False))
        self.assertEqual(self.r["direct2"]["stare"], "direct")
        a = self.r["ascunsa"]
        self.assertEqual((a["stare"], a["iframe"], a["text"], a["comuta"]), ("ascunsa", 0, "Camera", "Arată"))
        self.assertTrue(a["ascunde_ascuns"])
        self.assertEqual(a["focus"], "cam-comuta")
        self.assertIsNone(a["cadru"])                                        # imaginea dispare
        self.assertIsNotNone(a["vedere"])                                    # locul ei rămâne, acoperit (oblonul), în așezarea lată
        b = self.r["aratata"]
        self.assertEqual((b["stare"], b["comuta"], b["ascunde_ascuns"]), ("arhiva", "În direct", False))

    def test_esec(self):
        self.assertEqual(self.r["esec_inainte"], "deschide")
        e = self.r["esec"]
        self.assertEqual(e["stare"], "esec", e)
        self.assertEqual(e["iframe"], 0)
        self.assertEqual(e["text"], self.T["esec"])
        self.assertEqual(e["anunt"], self.T["esec"])
        self.assertEqual(e["comuta"], "În direct")
        self.assertTrue(e["legatura"])
        self.assertIsNotNone(e["cadru"])                                     # fotografia rămâne

    def test_dublu_clic(self):
        x = self.r["dublu"]
        self.assertEqual(x["imediat"], "deschide")
        self.assertEqual(x["iframe"], 1)
        self.assertIn(x["dupa"], ("deschide", "direct"))
        self.assertEqual((x["ascuns"], x["aratat"], x["final"]), ("ascunsa", "arhiva", "arhiva"))

    def test_martorul_retelei(self):
        self.assertGreater(len(self.r["martor"]), 0)                         # martorul a văzut playerele de probă
        for a in self.r["martor"]:
            self.assertTrue(a.startswith(("data:", "about:")), a)
        self.assertEqual(self.r["straine"], [])

    def test_ordinea_tab(self):
        """Ordinea tastaturii la pornire: antetul și panoul comenzilor, apoi „Detalii”, OSM și cele două butoane ale camerei, la sfârșit."""
        t = self.r["tab"]
        self.assertIn("b-detalii", t, t)
        self.assertEqual(t[:4], ["b-ajutor", "cu-amana", "cu-schimba", "b-alege"], t)
        self.assertEqual(t[t.index("b-detalii"):], ["b-detalii", "A", "cam-comuta", "cam-ascunde"], t)

    def test_butoanele_barei_raman_in_dreapta(self):
        """Butonul care schimbă imaginea nu se mută cu textul de lângă el: în „arhiva”, „deschide”, „direct” și „esec” are aceeași margine
        dreaptă (±1); cu camera ascunsă, „Arată” stă la marginea din dreapta a barei, unde era „Ascunde”."""
        dr = {k: self.r[k]["comuta_dr"] for k in ("pornire", "deschide", "direct", "oprit", "esec")}
        self.assertLessEqual(max(dr.values()) - min(dr.values()), 1, dr)
        self.assertIsNotNone(self.r["pornire"]["ascunde_dr"])
        self.assertAlmostEqual(self.r["ascunsa"]["comuta_dr"], self.r["pornire"]["ascunde_dr"], delta=1)


@unittest.skipUnless(Path(C.CHROME).exists(), "Chrome nu e instalat aici")
class TestOblonul(unittest.TestCase):
    """Camera ascunsă e un oblon pe loc (1536 × 730 și 1536 × 700): „Ascunde” și „Arată” nu mută și nu schimbă mărimea niciunei cutii a
    schemei, comenzii și camerei, în nicio stare a comenzii și nici cu „Detalii” deschise; cu camera ascunsă, fotografia nu are cutie, locul ei
    (oblonul) are, în repaus, iar playerul nu există."""

    ECRANE = ((1536, 730), (1536, 700))

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)
        cls.r = {}
        for w, h in cls.ECRANE:
            dosar = cls.d / f"{w}x{h}"
            dosar.mkdir()
            cls.r[(w, h)] = ruleaza_pagina(dosar, pagina_martor(OBLON), buget_ms=60000, ecran=(w, h))["oblon"]

    def test_ascunde_si_arata_nu_misca_nimic(self):
        for ecran, r in self.r.items():
            self.assertEqual(sorted(r), ["confirmare_manual", "detalii", "manual", "repaus", "revenire"])
            for stare, x in r.items():
                with self.subTest(ecran=ecran, stare=stare):
                    self.assertEqual((x["inainte"]["stare"], x["ascunsa"]["stare"], x["aratata"]["stare"]), ("arhiva", "ascunsa", "arhiva"))
                    for dupa in ("ascunsa", "aratata"):
                        for q, a in x["inainte"]["cutii"].items():
                            b = x[dupa]["cutii"][q]
                            self.assertEqual(a is None, b is None, (dupa, q, a, b))
                            if a is not None:
                                for m in ("sus", "jos", "st", "dr"):
                                    self.assertAlmostEqual(a[m], b[m], delta=0.5, msg=(dupa, q, m, a, b))
                        self.assertEqual(x[dupa]["y"], x["inainte"]["y"])
                    self.assertIsNotNone(x["inainte"]["cutii"]["#camera"])

    def test_oblonul(self):
        for ecran, r in self.r.items():
            for stare, x in r.items():
                with self.subTest(ecran=ecran, stare=stare):
                    a = x["ascunsa"]
                    self.assertIsNone(a["cadru"], a)                        # imaginea nu are cutie
                    self.assertEqual(a["iframe"], 0)
                    if x["inainte"]["vedere"] is not None:                  # unde se vedea fotografia, se vede oblonul
                        self.assertIsNotNone(a["vedere"], x)
                    self.assertEqual(x["aratata"]["stare"], x["inainte"]["stare"], x)   # „Arată” readuce starea de dinainte
                    if x["inainte"]["cadru"] is not None:                   # „Arată” aduce fotografia înapoi, unde ea se vedea
                        self.assertIsNotNone(x["aratata"]["cadru"], x)
                    else:                                                   # stările înalte: locul imaginii rămâne strâns, ca înainte
                        self.assertIsNone(x["aratata"]["vedere"], x)
            with self.subTest(ecran=ecran, stare="repaus, oblonul"):
                self.assertIsNotNone(r["repaus"]["ascunsa"]["vedere"])


@unittest.skipUnless(Path(C.CHROME).exists(), "Chrome nu e instalat aici")
class TestBaraCameraScunda(unittest.TestCase):
    """Cartonașul camerei în starea lui cea mai scundă (confirmarea unei faze cu risc, cu lista deschisă, pagina derulată jos), la
    1536 × 730 și × 700: cu camera „În direct”, „Se deschide…” ori în eșec, bara încape întreagă în cartonaș, iar legătura spre sursă și cele două
    butoane se văd întregi; textul barei rămâne în pagină (cititorul de ecran îl găsește), scos doar din vedere. Înainte, bara (≈84 px) ieșea din
    cartonaș (52 px) și tăia legătura și butoanele. Arhiva și 1280 × 720 se măsoară, nu se cer."""

    ECRANE = ((1536, 730), (1536, 700), (1280, 720))

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)
        cls.r = {}
        for w, h in cls.ECRANE:
            dosar = cls.d / f"{w}x{h}"
            dosar.mkdir()
            cls.r[(w, h)] = ruleaza_pagina(dosar, pagina_martor(BARA_SCUNDA), buget_ms=60000, ecran=(w, h))["bara"]

    def test_bara_intreaga_in_cartonasul_scund(self):
        for ecran in ((1536, 730), (1536, 700)):
            r = self.r[ecran]
            for st in ("direct", "deschide", "esec"):
                with self.subTest(ecran=ecran, stare=st):
                    x = r[st]
                    self.assertEqual((x["stare"], x["deschisa"], x["risc"]), (st, True, True), x)
                    self.assertIsNone(x["vedere"], x)                                # starea cerută: fără locul imaginii
                    self.assertLessEqual(x["camera"]["h"], 88, x)
                    self.assertTrue(_in(x["bara"], x["camera"], 0.5), x)
                    for k in ("legatura", "comuta", "ascunde"):
                        self.assertIsNotNone(x[k], (k, x))
                        self.assertTrue(_in(x[k], x["camera"], 0.5), (k, x))
                    self.assertEqual(x["text"], r["CAM_TEXT"][st])                   # textul rămâne în pagină, neschimbat
                    self.assertNotEqual(x["text_display"], "none", x)

    def test_martorul_retelei(self):
        for ecran, r in self.r.items():
            with self.subTest(ecran=ecran):
                self.assertGreater(len(r["martor"]), 0)
                for a in r["martor"]:
                    self.assertTrue(a.startswith(("data:", "about:")), a)


@unittest.skipUnless(Path(C.CHROME).exists(), "Chrome nu e instalat aici")
class TestModDinAfara(unittest.TestCase):
    """Un mod ales din afara ecranului (D3): nota din „Culorile le schimbă…”, doar „Revino…”, predarea către „Planul observat”, tasta 2;
    un mod necunoscut ori lipsă; tastele 3, 4, 5 nu mai aleg nimic (1536 × 730)."""

    NOTA = "Ales din afara acestui ecran."

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)
        cls.r = ruleaza_pagina(cls.d, pagina_martor(MOD_AFARA), buget_ms=60000, ecran=(1536, 730))["afara"]

    def test_nota_si_butoanele(self):
        self.assertEqual(sorted(self.r["moduri"]), ["ai", "fix", "max_pressure"])
        for m, x in self.r["moduri"].items():
            with self.subTest(mod=m):
                nume = x["nume"]
                self.assertTrue(x["cine"].endswith(self.NOTA), x["cine"])
                self.assertTrue(x["alege_ascuns"])
                self.assertEqual(x["vizibile"], ["revino"])
                self.assertTrue(x["revino"]["deschisa"])
                self.assertTrue(x["revino"]["text"].startswith(f"Predați conducerea de la „{nume}” către „Planul observat”"), x["revino"]["text"])
                self.assertEqual(x["revino"]["buton"], "Da, trec la „Planul observat”")
                self.assertEqual(len(x["trimise"]), 1, x["trimise"])
                self.assertEqual(x["trimise"][0]["mod"], "program")
                self.assertNotIn("faza", x["trimise"][0])
                self.assertTrue(x["tasta2"]["deschisa"])
                self.assertTrue(x["tasta2"]["text"].startswith(f"Preluați comanda manuală de la „{nume}”?"), x["tasta2"]["text"])

    def test_mod_necunoscut(self):
        for caz in ("xyz", "fara_mod"):
            with self.subTest(caz=caz):
                x = self.r[caz]
                self.assertEqual(x["cine"], "Culorile le schimbă: un mod pe care acest ecran nu-l cunoaște. " + self.NOTA)
                self.assertNotIn("xyz", x["cine"])
                self.assertNotIn("undefined", x["cine"])
                self.assertEqual(x["vizibile"], ["revino"])

    def test_tastele_3_4_5(self):
        for m, x in self.r["taste"].items():
            with self.subTest(mod=m):
                self.assertEqual([p["deschisa"] for p in x["pasi"]], [False, False, False])
                self.assertEqual(x["trimise"], [])
                self.assertEqual(x["interventii"], 0)

    def test_k4_dublu_clic(self):
        """(K4) Al doilea clic al unui dublu clic (`detail` 2) pe „Revino la „Planul observat”” nu face nimic: singur, nu deschide
        confirmarea; după primul clic, n-o închide și n-o redeschide. „Comandă manuală” (paza J10), martorul aceluiași tipar."""
        inceput = {"revino": "Predați conducerea de la „Comandă manuală” către „Planul observat”",
                   "alege": "Preluați comanda manuală de la „Planul observat”?"}
        self.assertEqual(sorted(self.r["dublu"]), ["alege", "revino"])
        for k, x in self.r["dublu"].items():
            with self.subTest(buton=k):
                self.assertFalse(x["doar_al_doilea"], x)
                self.assertTrue(x["primul"], x)
                self.assertTrue(x["dupa_al_doilea"], x)
                self.assertTrue(x["acelasi_text"], x)
                self.assertTrue(x["text"].startswith(inceput[k]), x["text"])


@unittest.skipUnless(Path(C.CHROME).exists(), "Chrome nu e instalat aici")
class TestDetaliiPeLatime(unittest.TestCase):
    """„Detalii” pe lățime (D4), la 1536 × 730, 1536 × 700 și 1280 × 720: trei cartonașe pe un rând, fiecare exact sub cartonașul de deasupra
    lui (graficul sub schemă, „Semaforul, în cifre” sub cameră, traficul sub comandă), cu aceeași înălțime și aceeași rigolă; ordinea din DOM
    rămâne cea de citire; cu camera ascunsă, aceeași geometrie; subsolul rămâne în dreapta cartonașului schemei, iar butoanele comenzii nu se mută;
    după pașii demonstrației, cu cinci comenzi în jurnal, „Detalii” încap (A3), cu rezervă în cartonașul traficului, și cu cinci comenzi cu nume
    lungi (T1); cu camera „În direct”, butoanele barei ei stau împreună (B7)."""

    ECRANE = ((1536, 730), (1536, 700), (1280, 720))

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)
        cls.r = {}
        for w, h in cls.ECRANE:
            dosar = cls.d / f"{w}x{h}"
            dosar.mkdir()
            cls.r[(w, h)] = ruleaza_pagina(dosar, pagina_martor(DETALII_LAT), buget_ms=60000, ecran=(w, h))["lat"]

    def test_trei_cartonase(self):
        for ecran, r in self.r.items():
            for stare in ("deschis", "ascunsa_deschis"):
                with self.subTest(ecran=ecran, stare=stare):
                    x = r[stare]
                    self.assertTrue(x["deschis"])
                    self.assertEqual(x["expanded"], "true")
                    s = x["sectiuni"]
                    self.assertEqual([q["id"] for q in s], ["t-cifre", "p-ist", "p-deb"], s)          # ordinea de citire, din DOM, neschimbată
                    pe = {q["id"]: q for q in s}
                    for jos, sus in (("p-ist", "col"), ("t-cifre", "camera"), ("p-deb", "banda")):    # fiecare sub cartonașul de deasupra lui
                        self.assertAlmostEqual(pe[jos]["st"], x[sus]["st"], delta=1, msg=(jos, sus, x))
                        self.assertAlmostEqual(pe[jos]["dr"], x[sus]["dr"], delta=1, msg=(jos, sus, x))
                    self.assertLessEqual(max(q["sus"] for q in s) - min(q["sus"] for q in s), 1, s)
                    self.assertLessEqual(max(q["h"] for q in s) - min(q["h"] for q in s), 1, s)
                    sus = max(x["col"]["jos"], x["banda"]["jos"], x["camera"]["jos"])     # rândul de sus se termină acolo
                    self.assertAlmostEqual(min(q["sus"] for q in s) - sus, 14, delta=2)
                    self.assertLessEqual(x["sh"], x["vh"])
            with self.subTest(ecran=ecran, stare="ascunsa_deschis = deschis"):     # cu oblonul, „Detalii” au o singură geometrie
                a, b = r["deschis"], r["ascunsa_deschis"]
                for k in ("col", "banda", "camera"):
                    for m in ("sus", "jos", "st", "dr"):
                        self.assertAlmostEqual(a[k][m], b[k][m], delta=0.5, msg=(k, m))
                for p, q in zip(a["sectiuni"], b["sectiuni"]):
                    for m in ("sus", "jos", "st", "dr"):
                        self.assertAlmostEqual(p[m], q[m], delta=0.5, msg=(p["id"], m))
            for stare in ("inchis_iar", "ascunsa_inchis_iar"):
                with self.subTest(ecran=ecran, stare=stare):
                    self.assertFalse(r[stare]["deschis"])
                    self.assertEqual(r[stare]["expanded"], "false")
            self.assertEqual(r["camera_la_sfarsit"], "arhiva")

    def test_subsolul_in_dreapta(self):
        for ecran, r in self.r.items():
            for stare in ("inchis", "deschis", "ascunsa_inchis", "ascunsa_deschis"):
                with self.subTest(ecran=ecran, stare=stare):
                    x = r[stare]
                    sc = x["schema"]
                    self.assertAlmostEqual(x["footer"]["dr"], sc["dr"] - sc["bdr"] - sc["pr"], delta=2)
                    self.assertLessEqual(x["footer"]["jos"], sc["jos"])
                    self.assertGreaterEqual(x["footer"]["jos"], sc["jos"] - 20)
                    self.assertTrue(x["detalii_in_col"])
                    self.assertLess(x["b_detalii"]["dr"], x["footer"]["dr"])            # „Detalii” în stânga

    def test_cartonase_fara_bara(self):
        x = self.r[(1536, 730)]["deschis"]
        for q in x["sectiuni"]:
            self.assertLessEqual(q["sh"], q["ch"] + 1, q)

    def test_butoanele_comenzii_pe_loc(self):
        for ecran, r in self.r.items():
            with self.subTest(ecran=ecran):
                a, b = r["inchis"]["alege"], r["deschis"]["alege"]
                self.assertAlmostEqual(a["sus"], b["sus"], delta=1)
                self.assertAlmostEqual(a["st"], b["st"], delta=1)

    def test_dupa_pasii_demonstratiei(self):
        """(A3) „Detalii” deschise după pașii demonstrației, cu cinci comenzi refăcute în „Ultimele comenzi”, camera veche și banda în
        urmărire, cu rândul direcției aplicate (starea cea mai înaltă de pe viu, T1): la 1536 × 730 și × 700, pagina nu se derulează, iar
        niciun cartonaș nu are bară de derulare; „Ultimele comenzi” arată, de la cea mai nouă, câte rânduri întregi încap (întregi în zona care se
        vede din cartonaș, T1), cel puțin două (propoziția de deasupra își ține locul de patru rânduri); cartonașul traficului
        păstrează o rezervă de cel puțin 8 px sub conținut (R1: un rând în plus nu-i aduce bara)."""
        for ecran in ((1536, 730), (1536, 700)):
            with self.subTest(ecran=ecran):
                x = self.r[ecran]["dupa_pasi"]
                self.assertTrue(x["deschis"], x)
                self.assertEqual(x["istoric"], 5, x)
                self.assertTrue(x["urmarire"], x)
                # „Ultimele comenzi” ia locul rămas în cartonaș: titlul și, de la cea mai nouă, doar rânduri întregi (niciunul tăiat pe jumătate)
                rd = x["randuri"]
                self.assertEqual(rd["titlu"], "intreg", rd)
                self.assertNotIn("taiat", rd["lista"], rd)
                vazute = rd["lista"].count("intreg")
                self.assertGreaterEqual(vazute, 2, rd)
                self.assertEqual(rd["lista"], ["intreg"] * vazute + ["ascuns"] * (5 - vazute), rd)
                for text, nume in zip(rd["texte"], x["asteptat"]):          # de la cea mai nouă comandă
                    self.assertIn(nume, text, rd)
                self.assertTrue(x["rezultat"].startswith("Aplicat la "), x)
                self.assertLessEqual(x["sh"], x["vh"], x)
                for q in x["sectiuni"]:
                    self.assertLessEqual(q["sh"], q["ch"] + 1, q)
                self.assertGreaterEqual(x["rezerva_deb"], 8, ({q["id"]: q for q in x["sectiuni"]}["p-deb"], x["banda"]))

    def test_nume_lungi_pe_doua_randuri(self):
        """(T1) După pașii demonstrației, cu cinci comenzi manuale cu nume lungi (cele „lungi”: la 1536 px, toate se rup pe
        două rânduri, în afara celei mai noi), la 1536 × 730 și × 700: titlul întreg și cea mai nouă comandă întreagă
        (propoziția de deasupra își ține locul de patru rânduri, deci aici încape de obicei doar ea), cele mai noi primele, niciun rând tăiat (o
        comandă pe două rânduri de text e întreagă ori ascunsă), nicio bară în vreun cartonaș și pagina fără derulare. La 1280 × 720 nu se cere
        nimic: barele de acolo sunt o limită cunoscută."""
        for ecran in ((1536, 730), (1536, 700)):
            with self.subTest(ecran=ecran):
                x = self.r[ecran]["dupa_pasi_lungi"]
                rd = x["randuri"]
                self.assertEqual(x["istoric"], 5, x)
                self.assertGreaterEqual(sum(n >= 2 for n in rd["linii"]), 4, rd)     # cazul cerut: comenzile se rup pe două rânduri
                self.assertEqual(rd["titlu"], "intreg", rd)
                self.assertNotIn("taiat", rd["lista"], rd)
                vazute = rd["lista"].count("intreg")
                self.assertGreaterEqual(vazute, 1, rd)                              # cea mai nouă comandă, întreagă
                self.assertEqual(rd["lista"], ["intreg"] * vazute + ["ascuns"] * (5 - vazute), rd)
                for text, nume in zip(rd["texte"], x["asteptat"]):          # de la cea mai nouă comandă
                    self.assertIn(nume, text, rd)
                self.assertLessEqual(x["sh"], x["vh"], x)
                for q in x["sectiuni"]:
                    self.assertLessEqual(q["sh"], q["ch"] + 1, q)

    def test_legatura_camerei_pe_randul_ei(self):
        """(B7) Cu „Detalii” deschise și camera „În direct”: legătura spre webcamromania.ro ia un rând întreg, deasupra, iar „Oprește” și
        „Ascunde” stau pe același rând, „Ascunde” ultimul, la marginea din dreapta a barei; niciun player nu iese în rețea."""
        for ecran, r in self.r.items():
            with self.subTest(ecran=ecran):
                x = r["direct_detalii"]
                self.assertEqual(x["stare"], "direct", x)
                c, a, leg = x["comuta"], x["ascunde"], x["legatura"]
                self.assertNotIn(None, (c, a, leg, x["text"]), x)
                self.assertLessEqual(abs(c["sus"] - a["sus"]), 1, x)            # „Oprește” și „Ascunde”, pe același rând
                self.assertLessEqual(leg["jos"], c["sus"] + 1, x)               # legătura, pe rândul ei, deasupra lor
                self.assertLessEqual(c["dr"], a["st"] + 1, x)                   # „Ascunde”, ultimul
                self.assertAlmostEqual(a["dr"], x["text"]["dr"], delta=2, msg=x)  # la marginea din dreapta a barei
                for s in r["martor"]:
                    self.assertTrue(s.startswith(("data:", "about:")), s)

    def test_ora_fotografiei_cu_detalii(self):
        """Cu „Detalii” deschise, fotografia stă în coloanele 5–7, într-un loc scund: e prinsă sus-dreapta (`100% 0`), deci ora
        din colțul ei rămâne întreagă (înainte, locul scund o muta pe fâșia de la mijloc, `50% 60%`, și tăia ora); închise, ca înainte."""
        for ecran in ((1536, 730), (1536, 700)):
            with self.subTest(ecran=ecran):
                r = self.r[ecran]
                self.assertIn(r["deschis"]["obj"], ("100% 0%", "100% 0px"), r["deschis"]["camera"])
                self.assertEqual(r["inchis_iar"]["obj"], r["inchis"]["obj"])


@unittest.skipUnless(Path(C.CHROME).exists(), "Chrome nu e instalat aici")
class TestFrazaPeLoc(unittest.TestCase):
    """Cu „Detalii” deschise, la 1536 × 730 și × 700, propoziția de sub titlul cartonașului „Semaforul, în cifre” își ține locul
    de patru rânduri, oricare i-ar fi forma: cea mai scurtă (două rânduri), câte una pentru fiecare pas (verde, degajare, galben, roșu, cu și
    fără „încă N s”), cea mai lungă din „Planul observat” (degajarea cu „încă 5 s” și 1 500 de vehicule) și cea mai lungă din comanda manuală
    (roșul de după o fază cu risc, pe patru rânduri; verdele cu „mai sunt N s până la schimbarea automată”). Nimic din afara cartonașului nu se
    mută și nu-și schimbă mărimea, la pixel, nici rândurile de sub propoziție; în „Planul observat”, pagina nu se derulează, niciun cartonaș n-are
    bară, iar „Ultimele comenzi” arată titlul și cea mai nouă comandă, întregi. Forma rară, pe cinci rânduri (pasul roșu de după o fază cu risc),
    ține și ea totul în afara cartonașului pe loc. În comanda manuală se cere doar ce nu se mișcă: cu „Detalii” deschise, panoul comenzii e mai
    înalt, iar barele cartonașelor de acolo sunt o limită cunoscută, de dinaintea acestei îndreptări."""

    ECRANE = ((1536, 730), (1536, 700))

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)
        cls.r = {}
        for w, h in cls.ECRANE:
            dosar = cls.d / f"{w}x{h}"
            dosar.mkdir()
            cls.r[(w, h)] = ruleaza_pagina(dosar, pagina_martor(FRAZA_LOC), buget_ms=60000, ecran=(w, h))["fraza"]

    def test_formele_acopera_doua_pana_la_patru_randuri(self):
        """Lista de forme e cea cerută: de la două rânduri la patru, iar forma rară are cinci (altfel testul de mai jos n-ar proba nimic)."""
        for ecran, r in self.r.items():
            for mod in ("program", "manual"):
                with self.subTest(ecran=ecran, mod=mod):
                    n = [x["n"] for x in r[mod]["forme"]]
                    self.assertEqual(min(n), 2, n)
                    self.assertEqual(max(n), 4, n)
                    self.assertEqual(r[mod]["rara"]["n"], 5, r[mod]["rara"]["fd"])
                    for x in r[mod]["forme"] + [r[mod]["rara"]]:
                        self.assertTrue(x["deschis"], x)
                    self.assertIn("Planul observat" if mod == "program" else "în comandă manuală", r[mod]["forme"][0]["fd"])

    def test_nimic_din_afara_cartonasului_nu_se_muta(self):
        for ecran, r in self.r.items():
            for mod in ("program", "manual"):
                with self.subTest(ecran=ecran, mod=mod):
                    toate = r[mod]["forme"] + [r[mod]["rara"], r[mod]["inapoi"]]
                    ref = toate[0]["afara"]
                    self.assertNotIn(None, ref.values(), ref)
                    for x in toate[1:]:
                        self.assertEqual(x["afara"], ref, (x["n"], x["fd"]))

    def test_randurile_de_sub_propozitie_raman_pe_loc(self):
        for ecran, r in self.r.items():
            for mod in ("program", "manual"):
                with self.subTest(ecran=ecran, mod=mod):
                    toate = r[mod]["forme"] + [r[mod]["inapoi"]]
                    ref = toate[0]["sub"]
                    for x in toate[1:]:
                        self.assertEqual(x["sub"], ref, (x["n"], x["fd"]))

    def test_fara_derulare_si_fara_bare_in_planul_observat(self):
        for ecran, r in self.r.items():
            with self.subTest(ecran=ecran):
                for x in r["program"]["forme"] + [r["program"]["rara"]]:
                    self.assertLessEqual(x["sh"], x["vh"], (x["n"], x["fd"]))
                    self.assertEqual(x["bare"], [False, False, False], (x["n"], x["fd"]))
                    self.assertEqual(x["titlu"], "intreg", (x["n"], x["fd"]))
                    self.assertTrue(x["li"] and x["li"][0] == "intreg", (x["n"], x["li"]))
                    self.assertNotIn("taiat", x["li"], (x["n"], x["li"]))
                    vazute = x["li"].count("intreg")
                    self.assertEqual(x["li"], ["intreg"] * vazute + ["ascuns"] * (len(x["li"]) - vazute), x["li"])
                for x in r["manual"]["forme"] + [r["manual"]["rara"]]:
                    self.assertLessEqual(x["sh"], x["vh"], (x["n"], x["fd"]))     # și în comanda manuală, pagina nu se derulează


@unittest.skipUnless(Path(C.CHROME).exists(), "Chrome nu e instalat aici")
class TestCoadaPeUnRand(unittest.TestCase):
    """Rândul celei mai lungi cozi, scurtat: „Cea mai lungă coadă: <strada> (<n>).”. Cu „Detalii” deschise, la 1536 × 730 și
    × 700, în „Planul observat”: pentru fiecare dintre cele patru străzi singură, cu numere de una, două și trei cifre (până la 999), rândul are
    un singur rând de text, iar el, #sursa și titlul „Ultimele comenzi” stau pe loc (aceleași cutii, la pixel). O egalitate scurtă rămâne pe un
    rând; cea lungă („Lascăr Catargiu, Dacia vest”) poate cere două; rândul își ține locul de două rânduri, deci nici atunci nu se
    mută nimic de sub el (TestEgalitatiPeLoc)."""

    ECRANE = ((1536, 730), (1536, 700))

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)
        cls.r = {}
        for w, h in cls.ECRANE:
            dosar = cls.d / f"{w}x{h}"
            dosar.mkdir()
            cls.r[(w, h)] = ruleaza_pagina(dosar, pagina_martor(COADA_LOC), buget_ms=120000, ecran=(w, h))["coada"]

    def test_textul_scurt(self):
        for ecran, r in self.r.items():
            with self.subTest(ecran=ecran):
                self.assertEqual(len(r["singure"]), 24)
                for x in r["singure"]:
                    self.assertEqual(x["text"], f"Cea mai lungă coadă: {x['strada']} ({x['nr']}).")
                a = r["alte"]
                self.assertEqual(a["egal_lung"]["text"], "Cea mai lungă coadă: Lascăr Catargiu, Dacia vest (12).")
                self.assertEqual(a["egal_scurt"]["text"], "Cea mai lungă coadă: Magheru, Dacia vest (12).")
                self.assertEqual(a["zero"]["text"], "Niciun vehicul oprit la semafor.")
                self.assertEqual(a["vechi"]["text"], "La ultima valoare primită, cea mai lungă coadă: Lascăr Catargiu (999).")

    def test_un_singur_rand_pentru_orice_strada(self):
        """Pentru fiecare stradă singură și fiecare număr (1, 9, 12, 99, 123, 999): un rând; #max-coada, #sursa și titlul listei au aceleași
        cutii ca în prima stare, și la fel fără nicio coadă și cu egalitatea scurtă."""
        for ecran, r in self.r.items():
            with self.subTest(ecran=ecran):
                toate = r["singure"] + [r["alte"]["zero"], r["alte"]["egal_scurt"]]
                ref = toate[0]
                self.assertNotIn(None, (ref["max_coada"], ref["sursa"], ref["titlu"]), ref)
                for x in toate:
                    self.assertTrue(x["deschis"], x)
                    self.assertEqual(x["n"], 1, x["text"])
                    self.assertEqual((x["max_coada"], x["sursa"], x["titlu"]), (ref["max_coada"], ref["sursa"], ref["titlu"]), x["text"])


@unittest.skipUnless(Path(C.CHROME).exists(), "Chrome nu e instalat aici")
class TestEgalitatiPeLoc(unittest.TestCase):
    """Cu „Detalii” deschise, la 1536 × 730 și × 700, în starea cea mai înaltă a „Planului observat”: rândul celei mai lungi cozi își
    ține locul de două rânduri, deci la orice egalitate de două, trei ori patru străzi (cu 12 și 99), ca și la o stradă singură, #sursa și titlul
    „Ultimele comenzi” stau pe loc (±0,5 px față de capătul de sus al cartonașului); cartonașele n-au bară, pagina nu se derulează, iar lista arată
    cel puțin două comenzi întregi. Cu date vechi (alerta sus), #sursa, gol, își ține rândul: titlul listei nu urcă. Înainte, egalitățile cu Lascăr
    Catargiu treceau pe două rânduri și coborau tot ce era dedesubt cu ≈22 px."""

    ECRANE = ((1536, 730), (1536, 700))

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)
        cls.r = {}
        for w, h in cls.ECRANE:
            dosar = cls.d / f"{w}x{h}"
            dosar.mkdir()
            cls.r[(w, h)] = ruleaza_pagina(dosar, pagina_martor(EGALITATI_LOC), buget_ms=180000, ecran=(w, h))["egal"]

    def test_egalitatile_nu_muta_nimic(self):
        for ecran, r in self.r.items():
            stari = r["stari"]
            ref = next(x for x in stari if x["tip"] == "singura" and x["strazi"] == ["catargiu"] and x["nr"] == 12)
            with self.subTest(ecran=ecran, caz="cazul cerut apare"):
                self.assertTrue(any(x["n"] == 2 for x in stari if x["tip"].startswith("egal")), [x["text"] for x in stari])
                self.assertTrue(any(x["alerta"] for x in stari if x["tip"] == "vechi"))
            for x in stari:
                with self.subTest(ecran=ecran, tip=x["tip"], strazi=x["strazi"], nr=x["nr"]):
                    self.assertTrue(x["deschis"], x)
                    self.assertLessEqual(x["n"], 2, x["text"])
                    for k in ("faza_det", "cozi", "max_coada", "sursa", "titlu"):
                        self.assertIsNotNone(x[k], (k, x["text"]))
                        self.assertAlmostEqual(x[k][0], ref[k][0], delta=0.5, msg=(k, x["text"], x[k], ref[k]))
                    self.assertFalse(x["bare"][0], x["text"])
                    self.assertEqual(x["titlu_fel"], "intreg", x["text"])
                    self.assertNotIn("taiat", x["li"], (x["text"], x["li"]))

    def test_doua_comenzi_intregi_fara_bare_si_fara_derulare(self):
        for ecran, r in self.r.items():
            for x in r["stari"]:
                if x["tip"] == "vechi":
                    continue
                with self.subTest(ecran=ecran, tip=x["tip"], strazi=x["strazi"], nr=x["nr"]):
                    self.assertLessEqual(x["sh"], x["vh"], x["text"])
                    self.assertEqual(x["bare"], [False, False, False], x["text"])
                    vazute = x["li"].count("intreg")
                    self.assertGreaterEqual(vazute, 2, (x["text"], x["li"]))
                    self.assertEqual(x["li"], ["intreg"] * vazute + ["ascuns"] * (len(x["li"]) - vazute), x["li"])


@unittest.skipUnless(Path(C.CHROME).exists(), "Chrome nu e instalat aici")
class TestDateVechiInDetalii(unittest.TestCase):
    """Cu date vechi (simularea nu mai trimite: alerta sus, comenzile blocate, rândul „Detaliilor” mai scund), cu „Detalii” deschise, la
    1536 × 730 și × 700, cu banda în urmărire și rândul „Aplicat” (starea în care, la 700, rândul „Detaliilor” scade la ≈299 px), cu zero, una ori
    două schimbări de mod în grafic, ori cu rezumatul cel mai lung (numere de trei cifre, 9 min 55 s de istoric): cartonașul graficului încape fără bară (chenarul punctat al datelor vechi
    are 1 px, iar rezumatul de sub grafic rândurile mai strânse), la fel cartonașul cifrelor, iar pagina nu se derulează. Traficul nu se cere (limită
    cunoscută, de dinainte)."""

    ECRANE = ((1536, 730), (1536, 700))

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)
        cls.r = {}
        for w, h in cls.ECRANE:
            dosar = cls.d / f"{w}x{h}"
            dosar.mkdir()
            cls.r[(w, h)] = ruleaza_pagina(dosar, pagina_martor(DATE_VECHI), buget_ms=60000, ecran=(w, h))["vechi"]

    def test_graficul_fara_bara(self):
        for ecran, r in self.r.items():
            self.assertEqual(sorted(r), ["doua", "mare", "una", "zero"])
            for nume, x in r.items():
                with self.subTest(ecran=ecran, stare=nume):
                    self.assertTrue(x["vechi"] and x["alerta"], x)
                    self.assertLessEqual(x["sh_ist"], x["ch_ist"] + 1, x)
                    self.assertFalse(x["bare"][0], x)
                    self.assertLessEqual(x["sh"], x["vh"], x)


@unittest.skipUnless(Path(C.CHROME).exists(), "Chrome nu e instalat aici")
class TestDetaliiCuCererea(unittest.TestCase):
    """„Detalii” deschise, cu cererea folosită în simulare, la mărimea ferestrei de lucru (STARE_CERERE): la 1536 × 730 și × 700, în repaus,
    în urmărire și cu cinci comenzi, cu ziua redată (numere de trei cifre ori de patru cifre în patru celule), cu profilul de referință
    (fără bandă) și la un sfert lipsă (cu bandă), cu simularea vie ori veche. Cartonașul are titlul și nota cererii, banda doar cu fereastră,
    cele șase rânduri ale intrărilor și ieșirilor și rândul pietonilor; cu simularea veche, clasa datelor vechi și nota „Ultimele valori,
    vechi de 40 s.” pe un singur rând. Tot ce e în el se vede întreg (niciun copil și niciun rând tăiat ori ascuns), sub conținut rămân cel
    puțin 10 px liberi, iar rezerva (ca în DETALII_LAT) e de cel puțin 10 px; literele au cel puțin 12 px (și etichetele benzii, desenate în
    SVG: mărimea lor înmulțită cu scara desenului, și nu se suprapun); niciun cartonaș n-are bară, pagina nu se derulează, iar în afara
    cartonașului traficului nimic nu se mută și nu-și schimbă mărimea față de starea fără cerere cu aceeași simulare (±0,5 px), nici rândurile
    din „Ultimele comenzi”. M5, saltul la un sfert: cu ziua redată la zi, cele zece ținte ale benzii au fiecare cel puțin 24 × 24 px, iar
    aceleași reguli țin și în așteptarea saltului, cu ecoul aplicat și cu un respins (#deb-nota cu textul lor)."""

    ECRANE = ((1536, 730), (1536, 700))
    TITLURI = {"trei_zi": "Trafic din numărătorile camerei, folosit în simulare", "patru_zi": "Trafic din numărătorile camerei, folosit în simulare",
               "profil": "Trafic folosit în simulare: profil de referință", "lipsa": "Trafic folosit în simulare: profil de referință",
               "fara": "Trafic folosit în simulare"}

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)
        cls.r, cls.salt = {}, {}
        for w, h in cls.ECRANE:
            dosar = cls.d / f"{w}x{h}"
            dosar.mkdir()
            o = ruleaza_pagina(dosar, pagina_martor(STARE_CERERE), buget_ms=180000, ecran=(w, h))["cerere"]
            cls.r[(w, h)], cls.salt[(w, h)] = o["stari"], o["salt"]

    def cu_cerere(self, r):
        return [x for x in r if x["cer"] != "fara"]

    def test_cazurile_cerute(self):
        for ecran, r in self.r.items():
            with self.subTest(ecran=ecran):
                self.assertEqual(len(r), 2 * 5 * 3)
                for x in r:
                    t = x["trafic"]
                    self.assertTrue(x["deschis"], x)
                    self.assertEqual((t["titlu"], t["titlu_n"], t["eticheta"]), (self.TITLURI[x["cer"]], 1, None), t)
                    self.assertEqual(x["urmarire"], x["tip"] != "repaus", x)
                    if x["tip"] != "repaus":
                        self.assertTrue(x["rezultat"].startswith("Aplicat la "), x["rezultat"])
                    if x["cer"] == "fara":
                        self.assertEqual((t["vechi"], t["nota"], t["sfert"], t["pietoni_ascuns"], t["banda_ascunsa"]), (False, "", "", True, True), t)
                        self.assertEqual(t["debite"], "Nu sunt date ale simulării de arătat aici.")
                        continue
                    self.assertEqual(t["vechi"], not x["viu"], t)
                    zi_viu = x["viu"] and x["cer"].endswith("_zi")                 # doar atunci are pagina ținte și îndemnul saltului
                    self.assertEqual(t["nota"], SALT_INDEMN if zi_viu else "" if x["viu"] else "Ultimele valori, vechi de 40\u00a0s.", t)
                    self.assertEqual(t["nota_n"], 2 if zi_viu else 0 if x["viu"] else 1, t)
                    self.assertEqual(len(t["tinte"]), N_SFERTURI if zi_viu else 0, t["tinte"])
                    self.assertGreaterEqual(t["sfert_n"], 1, t)
                    self.assertEqual((t["debite_n"], t["pietoni_n"], t["pietoni_ascuns"]), (6, 1, False), t)
                    self.assertEqual(t["banda_ascunsa"], x["cer"] == "profil", t)
                    cifre = [n for n in t["numere"] if re.fullmatch(r"\d{1,3}(\.\d{3})?", n)]
                    self.assertEqual(len(cifre), 11, t["numere"])          # 4 intrări + 6 ieșiri + pietonii; „doar ieșire” nu e număr
                    if x["cer"] == "trei_zi":
                        self.assertTrue(all(len(n) == 3 for n in cifre), t["numere"])
                    if x["cer"] == "patru_zi":
                        self.assertEqual(sum("." in n for n in cifre), 4, t["numere"])

    def test_traficul_intreg_cu_rezerva(self):
        for ecran, r in self.r.items():
            for x in self.cu_cerere(r):
                with self.subTest(ecran=ecran, cer=x["cer"], viu=x["viu"], tip=x["tip"]):
                    t = x["trafic"]
                    self.assertEqual([f for _, f in t["fel"]], ["intreg"] * len(t["fel"]), t["fel"])
                    self.assertGreaterEqual(len(t["fel"]), 4 + 9, t["fel"])     # copiii cartonașului și cele nouă rânduri ale celor două tabele
                    self.assertGreaterEqual(t["liber"], 10, t)
                    self.assertGreaterEqual(x["rezerva"], 10, x)
                    self.assertGreaterEqual(t["litera_min"], 12, t)

    def test_tintele_si_literele_benzii(self):
        """(E5) Fiecare țintă a benzii are cel puțin 24 × 24 px, iar etichetele desenului, cu scara lui, cel puțin 12 px; în toate stările cu
        bandă, și în cele ale saltului."""
        for ecran, r in self.r.items():
            for x in self.cu_cerere(r) + self.salt[ecran]:
                t = x["trafic"]
                if t["banda_ascunsa"]:
                    continue
                with self.subTest(ecran=ecran, cer=x["cer"], viu=x["viu"], tip=x["tip"], salt=x.get("salt")):
                    self.assertTrue(t["litere_banda"] and min(t["litere_banda"]) >= 12, t["litere_banda"])
                    for q in t["tinte"]:
                        self.assertTrue(q["w"] >= 24 and q["h"] >= 24, q)
                    if t["tinte"]:                                               # cât e locul benzii, nu mai mult (fără derulare în lățime)
                        self.assertAlmostEqual(sum(q["w"] for q in t["tinte"]), t["banda_loc"][2], delta=0.6)

    def test_starile_saltului(self):
        """Saltul la un sfert, cu ziua redată la zi (trei și patru cifre), în repaus, în urmărire și cu cinci comenzi: în așteptare, toate
        țintele sunt dezactivate, iar #deb-nota spune sfertul; cu ecoul aplicat ori respins, textul lui. Cartonașul rămâne întreg, cu cel puțin
        10 px liberi și 10 px rezervă, fără bare și fără derulare, iar în afara lui nimic nu se mută față de starea fără cerere."""
        texte = {"asteapta": SALT_ASTEAPTA, "aplicat": SALT_APLICAT, "respins": SALT_RESPINS["ceas"]}
        for ecran, r in self.r.items():
            ref = {(x["tip"], x["viu"]): x for x in r if x["cer"] == "fara"}
            self.assertEqual(len(self.salt[ecran]), 2 * 3 * 3)
            for x in self.salt[ecran]:
                t = x["trafic"]
                with self.subTest(ecran=ecran, cer=x["cer"], tip=x["tip"], salt=x["salt"]):
                    self.assertEqual(t["nota"], texte[x["salt"]], t)
                    self.assertLessEqual(t["nota_n"], 2, t)
                    self.assertEqual(len(t["tinte"]), N_SFERTURI)
                    if x["salt"] == "asteapta":
                        self.assertTrue(all(q["dis"] for q in t["tinte"]), t["tinte"])
                    self.assertEqual([f for _, f in t["fel"]], ["intreg"] * len(t["fel"]), t["fel"])
                    self.assertGreaterEqual(t["liber"], 10, t)
                    self.assertGreaterEqual(x["rezerva"], 10, x)
                    self.assertGreaterEqual(t["litera_min"], 12, t)
                    self.assertEqual(x["bare"], [False, False, False], x)
                    self.assertLessEqual(x["sh"], x["vh"], x)
                    self.assertLessEqual(x["sw"], x["cw"], x)
                    a = ref[(x["tip"], True)]
                    for k, v in a["afara"].items():
                        if v is None:
                            self.assertIsNone(x["afara"][k], k)
                            continue
                        for p_, q in zip(v, x["afara"][k]):
                            self.assertAlmostEqual(p_, q, delta=0.5, msg=(k, v, x["afara"][k]))
                    self.assertEqual(x["li"], a["li"])

    def test_etichetele_benzii_nu_se_suprapun(self):
        """Etichetele benzii (getBBox, în unitățile desenului de 250 × 58) stau înăuntrul lui și nu se suprapun una peste alta."""
        for ecran, r in self.r.items():
            for x in self.cu_cerere(r) + self.salt[ecran]:
                e = x["trafic"]["etichete"]
                if x["trafic"]["banda_ascunsa"]:
                    continue
                with self.subTest(ecran=ecran, cer=x["cer"], viu=x["viu"], tip=x["tip"]):
                    self.assertEqual(len(e), 2 if x["cer"] == "lipsa" else 3, e)
                    for q in e:
                        self.assertTrue(q["x"] >= -0.5 and q["y"] >= -0.5 and q["x"] + q["w"] <= 250.5 and q["y"] + q["h"] <= 58.5, q)
                    for i, a in enumerate(e):
                        for b in e[i + 1:]:
                            separat = a["x"] + a["w"] <= b["x"] or b["x"] + b["w"] <= a["x"] or a["y"] + a["h"] <= b["y"] or b["y"] + b["h"] <= a["y"]
                            self.assertTrue(separat, (a, b))

    def test_fara_bare_fara_derulare(self):
        for ecran, r in self.r.items():
            for x in r:
                with self.subTest(ecran=ecran, cer=x["cer"], viu=x["viu"], tip=x["tip"]):
                    self.assertEqual(x["bare"], [False, False, False], x)
                    self.assertLessEqual(x["sh"], x["vh"], x)
                    self.assertLessEqual(x["sw"], x["cw"], x)

    def test_nimic_nu_se_muta_in_afara_traficului(self):
        for ecran, r in self.r.items():
            ref = {(x["tip"], x["viu"]): x for x in r if x["cer"] == "fara"}
            self.assertEqual(len(ref), 6)
            for x in self.cu_cerere(r):
                a = ref[(x["tip"], x["viu"])]
                with self.subTest(ecran=ecran, cer=x["cer"], viu=x["viu"], tip=x["tip"]):
                    for k, v in a["afara"].items():
                        if v is None:
                            self.assertIsNone(x["afara"][k], k)
                            continue
                        self.assertIsNotNone(x["afara"][k], k)
                        for p, q in zip(v, x["afara"][k]):
                            self.assertAlmostEqual(p, q, delta=0.5, msg=(k, v, x["afara"][k]))
                    self.assertEqual(x["li"], a["li"], (x["li"], a["li"]))
                    self.assertNotIn("taiat", x["li"], x["li"])


# Saltul la un sfert (borna M5): serverul simulat pentru POST /api/salt (`__saltMod`: "ok", un cod HTTP de eroare, "retea", "mut" — nu răspunde,
# pagina renunță după TIMP_MAXIM_CERERE_MS —, "fara_ts" — 200 fără `timestamp`), cu fiecare cerere ținută minte (corpul, tipul, metoda);
# `vazut()`: țintele (câte, care sunt active, care e ocupată, etichetele), eticheta grupului și #deb-nota; `ecou(ts, …)`: cheia `salt` a
# geamănului, cu ecoul unui salt (implicit aplicat, sfertul 09:00, citit la 08:10:00). Uneltele, și pe `window.__S`, pentru clicurile adevărate.
SALT_UNELTE = r"""
window.__saltMod="ok"; window.__saltPost=[]; { const f0=window.fetch;
  window.fetch=async(url,opt)=>{ const u=String(url); if(!u.includes("/api/salt")) return f0(url,opt);
    const m=window.__saltMod; __saltPost.push({corp:opt.body,tip:(opt.headers||{})["Content-Type"],metoda:opt.method,mod:m});
    if(m=="retea") throw new TypeError("Failed to fetch");
    if(m=="mut") return new Promise((_,rej)=>opt.signal.addEventListener("abort",()=>rej(Object.assign(new Error("oprit"),{name:"AbortError"}))));
    if(/^[0-9]+$/.test(m)) return {ok:false,status:+m,json:async()=>({eroare:"cerere refuzată"})};
    window.__ultimTs=Math.max(Date.now()/1000,window.__ultimTs+0.001); const t=window.__ultimTs; __saltPost[__saltPost.length-1].ts=t;
    const inc=JSON.parse(opt.body).inceput;
    return {ok:true,status:200,json:async()=>m=="fara_ts"?{ok:true,inceput:inc}:{ok:true,inceput:inc,timestamp:t}} } }
const TT=()=>[...document.querySelectorAll("#banda-sferturi button.sfert")], tt=i=>document.querySelector(`#banda-sferturi [data-inceput="${i}"]`);
const vazut=()=>{ const g=$("banda-sferturi"); return {arata:arata(g),n:TT().length,active:TT().filter(b=>!b.disabled&&arata(b)).map(b=>b.dataset.inceput),
  ocupat:TT().filter(b=>b.getAttribute("aria-busy")=="true").map(b=>b.dataset.inceput),etichete:TT().map(b=>b.getAttribute("aria-label")),
  grup:g.getAttribute("aria-label"),rol:g.getAttribute("role"),tipuri:TT().map(b=>b.type),nota:$("deb-nota").textContent,trimise:__saltPost.map(q=>q.corp)} };
const ecou=(ts,o)=>({permis:true,ecou:Object.assign({timestamp:ts,inceput:"09:00",stare:"aplicat",motiv:null,t:900,citit_la:new Date(2026,11,6,8,10,0).getTime()/1000},o||{})});
const puneS=async(o,ms)=>{ __st(__CAM,SIMP(Object.assign({timp_sim:901},o||{}))); await actualizeaza(); await asteapta(ms===undefined?30:ms) };
const curataS=async()=>{ salt.asteapta=null; salt.ecouTs=null; salt.mesaj=null; window.__saltMod="ok"; __saltPost.length=0; if($("confirm").classList.contains("vizibil")) $("nu").click(); await puneS() };
const ultimTs=()=>__saltPost[__saltPost.length-1].ts;
window.__S={mijloc,vazut,puneS,curataS,ecou,ultimTs,tt,trimise:()=>__saltPost.map(q=>q.corp)};
if($("detalii").hidden) $("b-detalii").click(); await asteapta(150);
"""

# Stările și drumul saltului, pe pagina martor (citirile de fundal ale paginii merg; fiecare stare o dă scenariul), cu „Detalii” deschise.
SALT_STARI = SALT_UNELTE + r"""
{ const o={};
  await curataS(); o.zi=vazut();
  await puneS({cerere:__CER.profil}); o.profil=vazut();
  await puneS({salt:{permis:false,ecou:null}}); o.oprit=vazut();
  await puneS({salt:{permis:"true",ecou:null}}); o.permis_text=vazut();
  await puneS({_varsta_s:5}); o.veche_5=vazut();
  await puneS({_varsta_s:40}); o.veche_40=vazut();
  { const s=SIMP({timp_sim:901}); delete s.salt; __st(__CAM,s); await actualizeaza(); await asteapta(30); o.fara_cheie=vazut() }
  { const c=JSON.parse(JSON.stringify(__CER.zi)); c.fereastra.sferturi[2].veh_h=null; await puneS({cerere:c}); o.lipsa=vazut() }
  await puneS({cerere:__CER.reluare}); o.reluare=vazut();
  await curataS(); window.__netOK=false; await actualizeaza(); await asteapta(30); o.fara_legatura=vazut(); window.__netOK=true;
  // cu o confirmare deschisă, toate țintele sunt dezactivate, iar un clic nu trimite nimic
  await curataS(); __saltPost.length=0; $("b-alege").click(); await asteapta(60);
  o.confirmare=Object.assign(vazut(),{deschisa:$("confirm").classList.contains("vizibil")}); tt("09:00").click(); await asteapta(30); o.confirmare_trimise=__saltPost.length;
  $("nu").click(); await asteapta(60); o.dupa_confirmare=vazut();
  // clicul: o singură cerere, cu JSON-ul sfertului; apoi așteptarea, un ecou străin, ecoul lui, ecoul cu simularea veche
  await curataS(); __saltPost.length=0; tt("09:00").click(); await asteapta(30);
  o.post=__saltPost.map(q=>({corp:q.corp,tip:q.tip,metoda:q.metoda})); o.asteapta=vazut();
  tt("08:30").click(); await asteapta(30); o.al_doilea=__saltPost.length;
  const ts=ultimTs();
  await puneS({salt:ecou(ts+5)}); o.alt_ecou=vazut();
  await puneS({salt:ecou(ts)}); o.aplicat=vazut();
  await puneS({salt:ecou(ts+7,{inceput:"07:30"})}); o.ecou_strain_dupa=vazut();   // alt salt (altă filă), după ecoul paginii
  await puneS({salt:ecou(ts),_varsta_s:40}); o.aplicat_vechi=vazut();
  o.respins={};
  for(const m of ["fereastra","lipsa","profil","oprit","prea_veche","ceas"]){ await curataS(); tt("09:00").click(); await asteapta(30);
    await puneS({salt:ecou(ultimTs(),{stare:"respins",motiv:m})}); o.respins[m]=vazut() }
  o.http={};
  for(const m of ["400","403","413","415","503","retea","fara_ts"]){ await curataS(); window.__saltMod=m; tt("09:00").click(); await asteapta(60); o.http[m]=vazut() }
  await curataS(); window.__saltMod="mut"; tt("09:00").click(); await asteapta(1000); o.mut_1s=vazut(); await asteapta(3300); o.mut=vazut();
  // fără ecou: răbdarea paginii, apoi mesajul, apoi îndemnul din nou
  await curataS(); tt("09:00").click(); await asteapta(30); o.fara_ecou_0=vazut(); await asteapta(7500); o.fara_ecou_75=vazut();
  await asteapta(700); o.fara_ecou=vazut(); await asteapta(10300); o.dupa_mesaj=vazut();
  o.SALT_FARA_ECOU_MS=SALT_FARA_ECOU_MS; o.TIMP_MAXIM_CERERE_MS=TIMP_MAXIM_CERERE_MS;
  // „Ajutor”: adaosul saltului doar cu salt.permis
  await curataS(); o.ajutor=$("ajutor-trafic").textContent;
  await puneS({salt:{permis:false,ecou:null}}); o.ajutor_oprit=$("ajutor-trafic").textContent;
  { const s=SIMP({timp_sim:901}); delete s.salt; __st(__CAM,s); await actualizeaza(); o.ajutor_fara_cheie=$("ajutor-trafic").textContent }
  await puneS({cerere:__CER.profil}); o.ajutor_profil=$("ajutor-trafic").textContent;
  await puneS({_varsta_s:5}); o.ajutor_veche=$("ajutor-trafic").textContent;   // fără ținte, fără promisiunea clicului
  // la urmă, fără citirile de fundal ale paginii: „Simularea nu a răspuns.” vine la timp și singur (setTimeout-ul din saltTrimite)
  await curataS(); { const u=setTimeout(()=>{},0); for(let i=1;i<=u;i++) clearInterval(i) }
  tt("09:00").click(); await asteapta(8300); o.fara_ecou_fara_citiri=vazut();
  await curataS(); rez.salt=o }
"""


class TestSalt(unittest.TestCase):
    """Saltul la un sfert, pe pagina martor, la 1536 × 730: țintele există doar cu ziua redată, banda bună, `salt.permis === true` și starea
    vie (mai nouă de 3 s); sfertul de acum și un sfert lipsă au țintă dezactivată; cu o confirmare deschisă și în așteptare, toate sunt
    dezactivate. Un clic trimite o singură cerere, `{"inceput": "HH:MM"}`, JSON; pagina își ia doar ecoul cu `timestamp`-ul din răspuns.
    Textele: îndemnul, așteptarea, „Aplicat la …” (ora din `citit_la`), cele trei respinse, refuzul serverului, lipsa serverului și lipsa
    ecoului după SALT_FARA_ECOU_MS, mai mult decât vârsta maximă a fișierului citit de geamăn. Cu clicuri și taste adevărate (protocolul de
    depanare): Enter și Spațiu pe o țintă în focus trimit sfertul ei, un dublu clic trimite o singură cerere."""

    @staticmethod
    def gesturi(ws) -> dict:
        import time
        o = {}

        def asteapta_ecoul(inceput):
            ws.js(f"(async()=>{{ await __S.puneS({{salt:__S.ecou(__S.ultimTs(),{{inceput:'{inceput}'}})}}) }})()")
            time.sleep(0.1)

        ws.js("(async()=>{ await __S.curataS() })()")
        ws.js("__S.tt('09:00').focus()")
        o["focus"] = ws.js("document.activeElement.dataset.inceput||null")
        ws.cere("Input.dispatchKeyEvent", type="keyDown", key="Enter", code="Enter", windowsVirtualKeyCode=13, text="\r")
        ws.cere("Input.dispatchKeyEvent", type="keyUp", key="Enter", code="Enter", windowsVirtualKeyCode=13)
        time.sleep(0.2)
        o["enter"] = ws.js("__S.trimise()")
        asteapta_ecoul("09:00")
        ws.js("(async()=>{ await __S.curataS() })()")
        ws.js("__S.tt('08:30').focus()")
        ws.cere("Input.dispatchKeyEvent", type="keyDown", key=" ", code="Space", windowsVirtualKeyCode=32, text=" ")
        ws.cere("Input.dispatchKeyEvent", type="keyUp", key=" ", code="Space", windowsVirtualKeyCode=32)
        time.sleep(0.2)
        o["spatiu"] = ws.js("__S.trimise()")
        asteapta_ecoul("08:30")
        ws.js("(async()=>{ await __S.curataS() })()")
        x, y = ws.js("__S.mijloc(__S.tt('07:15'))")
        ws.clic(x, y)
        time.sleep(0.2)
        o["clic"] = ws.js("__S.trimise()")
        asteapta_ecoul("07:15")
        ws.js("(async()=>{ await __S.curataS() })()")
        x, y = ws.js("__S.mijloc(__S.tt('09:15'))")
        ws.clic(x, y, 2)
        time.sleep(0.3)
        o["dublu"] = ws.js("__S.trimise()")
        asteapta_ecoul("09:15")
        ws.js("(async()=>{ await __S.curataS() })()")
        ws.js("__S.tt('07:00').focus()")
        ws.cere("Input.dispatchKeyEvent", type="keyDown", key="Tab", code="Tab", windowsVirtualKeyCode=9)
        ws.cere("Input.dispatchKeyEvent", type="keyUp", key="Tab", code="Tab", windowsVirtualKeyCode=9)
        time.sleep(0.1)
        o["contur"] = ws.js("(()=>{ const a=document.activeElement, s=getComputedStyle(a); "
                            "return {focus:a.dataset.inceput||a.id,fv:a.matches(':focus-visible'),stil:s.outlineStyle,latime:s.outlineWidth} })()")
        return o

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)
        (cls.d / "stari").mkdir()
        cls.r = ruleaza_pagina(cls.d / "stari", pagina_martor(CERERI_JS + CAM_UNELTE + SALT_STARI), buget_ms=60000, ecran=(1536, 730))["salt"]
        (cls.d / "maus").mkdir()
        cls.m = ruleaza_cu_maus(cls.d / "maus", pagina_cu(CERERI_JS + SALT_UNELTE + "rez.ok=true;"), (1536, 730), cls.gesturi)

    def etichete_asteptate(self, c=None) -> list:
        f = (c or CERERI["zi"])["fereastra"]["sferturi"]
        out = []
        for q in f:
            a = q["inceput"]
            b = CZ._hhmm(CZ.minut(a) * 60 + 900)
            if q["veh_h"] is None:
                out.append(f"Sfertul {a}–{b}: fără numărători.")
            else:
                out.append(f"Cererea sfertului {a}–{b}: {nr_ro(q['veh_h'])} vehicule/oră" + ("; folosită acum" if a == (c or CERERI["zi"])["inceput"] else "") + ".")
        return out

    def test_tintele_cu_ziua_redata(self):
        z = self.r["zi"]
        inceputuri = [q["inceput"] for q in CERERI["zi"]["fereastra"]["sferturi"]]
        self.assertEqual((z["arata"], z["n"], z["rol"], z["grup"]), (True, N_SFERTURI, "group", SALT_GRUP))
        self.assertEqual(set(z["tipuri"]), {"button"})
        self.assertEqual(z["etichete"], self.etichete_asteptate())
        self.assertEqual((z["nota"], z["ocupat"], z["trimise"]), (SALT_INDEMN, [], []))
        self.assertEqual(z["active"], [i for i in inceputuri if i != "08:00"])

    def test_sfertul_de_acum_dezactivat(self):
        """(M11) Ținta sfertului redat acum există, dar e dezactivată; la reluare, „acum” e 07:00, iar ținta lui se dezactivează."""
        self.assertNotIn("08:00", self.r["zi"]["active"])
        self.assertNotIn("07:00", self.r["reluare"]["active"])
        self.assertIn("08:00", self.r["reluare"]["active"])
        self.assertEqual(len(self.r["reluare"]["active"]), N_SFERTURI - 1)

    def test_sfertul_lipsa_dezactivat(self):
        x = self.r["lipsa"]
        inc = CERERI["zi"]["fereastra"]["sferturi"][2]["inceput"]
        self.assertTrue(x["arata"])
        self.assertNotIn(inc, x["active"])
        self.assertIn(f"Sfertul {inc}–{CZ._hhmm(CZ.minut(inc) * 60 + 900)}: fără numărători.", x["etichete"])

    def test_tintele_doar_cu_stare_vie(self):
        """(M10) Fără ținte și fără îndemn: profilul, `permis` fals ori alt fel decât `true`, fără cheia `salt` (geamănul mai vechi), starea
        mai veche de 3 s (5 s: simularea încă se arată ca vie), starea veche de 40 s și fără legătură (atunci, doar nota datelor vechi)."""
        for k in ("profil", "oprit", "permis_text", "veche_5", "fara_cheie", "veche_40", "fara_legatura"):
            with self.subTest(stare=k):
                x = self.r[k]
                self.assertFalse(x["arata"], x)
                self.assertEqual(x["active"], [], x)
                self.assertNotIn(x["nota"], (SALT_INDEMN,), x)
        for k in ("profil", "oprit", "permis_text", "veche_5", "fara_cheie"):
            self.assertEqual(self.r[k]["nota"], "", k)
        for k in ("veche_40", "fara_legatura"):
            self.assertTrue(self.r[k]["nota"].startswith("Ultimele valori, vechi de "), self.r[k]["nota"])
        self.assertTrue(self.r["aplicat_vechi"]["nota"].startswith("Ultimele valori, vechi de "))
        self.assertFalse(self.r["aplicat_vechi"]["arata"])

    def test_dezactivate_cat_e_confirmarea(self):
        """(M19) Cu o confirmare deschisă, toate țintele sunt dezactivate și un clic nu trimite nimic; după „Renunț”, revin."""
        c = self.r["confirmare"]
        self.assertTrue(c["deschisa"])
        self.assertEqual(c["active"], [])
        self.assertEqual(self.r["confirmare_trimise"], 0)
        self.assertEqual(self.r["dupa_confirmare"]["active"], self.r["zi"]["active"])

    def test_clicul_trimite_sfertul(self):
        self.assertEqual(self.r["post"], [{"corp": '{"inceput":"09:00"}', "tip": "application/json", "metoda": "POST"}])
        a = self.r["asteapta"]
        self.assertEqual((a["nota"], a["active"], a["ocupat"]), (SALT_ASTEAPTA, [], ["09:00"]))
        self.assertEqual(self.r["al_doilea"], 1)                                # în așteptare, alt clic nu pleacă

    def test_ecoul_altui_salt_nu_se_ia(self):
        """(M12) Un ecou cu alt `timestamp` decât cel din răspunsul serverului nu e al paginii: așteptarea rămâne."""
        x = self.r["alt_ecou"]
        self.assertEqual((x["nota"], x["ocupat"], x["active"]), (SALT_ASTEAPTA, ["09:00"], []))
        # nici după ecoul propriu: un ecou cu alt `timestamp` (alt salt, din altă filă) nu se arată ca „Aplicat”
        y = self.r["ecou_strain_dupa"]
        self.assertEqual((y["nota"], y["ocupat"], y["active"]), (SALT_INDEMN, [], self.r["zi"]["active"]))

    def test_textele_ecoului(self):
        x = self.r["aplicat"]
        self.assertEqual((x["nota"], x["ocupat"]), (SALT_APLICAT, []))            # ora, din `citit_la`
        self.assertEqual(x["active"], self.r["zi"]["active"])
        for m, text in SALT_RESPINS.items():
            with self.subTest(motiv=m):
                self.assertEqual(self.r["respins"][m]["nota"], text)
                self.assertEqual(self.r["respins"][m]["active"], self.r["zi"]["active"])

    def test_serverul_refuza_ori_nu_raspunde(self):
        for m in ("400", "403", "413", "415", "503", "fara_ts"):
            with self.subTest(raspuns=m):
                self.assertEqual(self.r["http"][m]["nota"], SALT_REFUZAT)
                self.assertEqual(self.r["http"][m]["active"], self.r["zi"]["active"])
        self.assertEqual(self.r["http"]["retea"]["nota"], SALT_FARA_SERVER)
        self.assertEqual(self.r["mut_1s"]["nota"], SALT_ASTEAPTA)
        self.assertEqual((self.r["mut"]["nota"], self.r["mut"]["active"]), (SALT_FARA_SERVER, self.r["zi"]["active"]))

    def test_fara_ecou_in_opt_secunde(self):
        self.assertEqual(self.r["fara_ecou_0"]["nota"], SALT_ASTEAPTA)
        self.assertEqual(self.r["fara_ecou_75"]["nota"], SALT_ASTEAPTA)
        f = self.r["fara_ecou"]
        self.assertEqual((f["nota"], f["active"], f["ocupat"]), (SALT_FARA_ECOU, self.r["zi"]["active"], []))
        self.assertEqual(self.r["dupa_mesaj"]["nota"], SALT_INDEMN)
        self.assertEqual(self.r["fara_ecou_fara_citiri"]["nota"], SALT_FARA_ECOU)    # și fără citirile de fundal ale paginii

    def test_rabdarea_paginii_peste_varsta_maxima(self):
        """(M20) Pagina așteaptă ecoul mai mult decât vârsta maximă a unui salt citit de geamăn (salt_redare.VARSTA_MAX_S) și mai mult decât
        termenul cererii; altfel ar spune „nu a răspuns” despre un salt pe care geamănul încă îl poate aplica."""
        from romana.bridge import salt_redare as SR
        self.assertEqual(self.r["SALT_FARA_ECOU_MS"], 8000)
        self.assertGreater(self.r["SALT_FARA_ECOU_MS"], 1000 * SR.VARSTA_MAX_S)
        self.assertGreater(self.r["SALT_FARA_ECOU_MS"], self.r["TIMP_MAXIM_CERERE_MS"])

    def test_ajutorul(self):
        baza = f"e cererea estimată din numărătorile camerei din 8.11.2026, fereastra {FER}, reluată; simularea nu e validată față de cameră"
        self.assertEqual(self.r["ajutor"], baza + SALT_AJUTOR)
        self.assertEqual(self.r["ajutor_oprit"], baza + ".")
        self.assertEqual(self.r["ajutor_fara_cheie"], baza + ".")
        self.assertEqual(self.r["ajutor_veche"], baza + ".")                    # starea de 5 s: țintele lipsesc, deci și adaosul
        self.assertEqual(self.r["ajutor_profil"], "e un profil de referință, o ipoteză, nu o numărătoare a camerei.")
        for interzis in ("vă", "încercați", "arăt", "comandă", "prognoz", "traficul real", "reproduce", "măsurat"):
            for k in ("ajutor",):
                self.assertNotIn(interzis, self.r[k].lower(), interzis)
        texte = [SALT_INDEMN, SALT_ASTEAPTA, SALT_APLICAT, SALT_REFUZAT, SALT_FARA_SERVER, SALT_FARA_ECOU, SALT_GRUP, *SALT_RESPINS.values(),
                 *self.r["zi"]["etichete"]]
        for text in texte:
            for interzis in (" vă ", "încercați", "arăt", "comandă", "prognoz", "traficul real", "reproduce", "măsurat"):
                self.assertNotIn(interzis, text.lower(), (text, interzis))

    def test_taste_si_clicuri_adevarate(self):
        """Cu evenimente adevărate: Enter și Spațiu pe ținta în focus trimit sfertul ei, un clic de maus trimite sfertul de sub cursor, un
        dublu clic trimite o singură cerere; ținta în focus de la tastatură are conturul albastru (:focus-visible)."""
        m = self.m
        self.assertEqual(m["focus"], "09:00")
        self.assertEqual(m["enter"], ['{"inceput":"09:00"}'])
        self.assertEqual(m["spatiu"], ['{"inceput":"08:30"}'])
        self.assertEqual(m["clic"], ['{"inceput":"07:15"}'])
        self.assertEqual(m["dublu"], ['{"inceput":"09:15"}'])
        self.assertEqual((m["contur"]["focus"], m["contur"]["fv"], m["contur"]["stil"], m["contur"]["latime"]), ("07:15", True, "solid", "2px"), m["contur"])

# Întoarcerea în „Planul observat”: citirile de fundal ale paginii sunt oprite, fiecare stare o dă scenariul, citire cu
# citire. Pentru fiecare caz: repausul în plan, „Comandă manuală” și „Da”, starea manuală aplicată, „Revino la «Planul observat»” și „Da”,
# o citire în care simularea încă n-a citit comanda, citirea cu „Aplicat …: Planul observat.” (A), citirea următoare (B) și repausul de după
# (C). După fiecare pas: clasele panoului, anunțul, butoanele și notele „Ce urmează”, rândul rezultatului, cutiile panoului, ale camerei și ale
# imaginii ei, focusul și chenarele; scrierile în #rezultat, în #cu-voce și în #anunt, prinse de câte un MutationObserver. Cazurile: „obisnuit”
# (pe verde, cu anunț), „faza” (întoarcerea cade în galbenul unei schimbări de fază: nota în locul butoanelor), „primeste_fals” (`primeste`
# e false: „Ce urmează” lipsește); apoi celelalte încheieri ale unei comenzi cât conduce planul: „neaplicata” (comanda manuală, necitită în
# 10 s) și „inlocuita” (o comandă mai nouă, din altă parte).
INTOARCERE = r"""
{ const ultim=setTimeout(()=>{},0); for(let i=1;i<=ultim;i++) clearInterval(i) }   // fără citiri de fundal: fiecare stare o dă scenariul
{ const o={cazuri:{}};
  const Q=e=>{ if(!e||!arata(e)||R(e).height<=0) return null; const b=R(e); return [z(b.left),z(b.top),z(b.width),z(b.height)] };
  const chenare=()=>[...document.querySelectorAll("body *")].filter(e=>{ const q=getComputedStyle(e); return q.outlineStyle!="none"&&parseFloat(q.outlineWidth)>0 }).map(e=>e.id||e.tagName);
  const scrieri={rezultat:[],voce:[],anunt:[]};
  for(const [id,l] of [["rezultat",scrieri.rezultat],["cu-voce",scrieri.voce],["anunt",scrieri.anunt]])
    new MutationObserver(m=>{ for(const r of m) l.push(r.type=="characterData"?r.target.textContent:[...r.addedNodes].map(n=>n.textContent).join("")) }).observe($(id),{childList:true,characterData:true,subtree:true});
  const vazut=id=>arata($(id))?id:null;
  const M=et=>{ const a=document.activeElement;
    return {et,clase:["cu-vizibil","cu-fara-butoane","cu-tace","urmarire"].filter(c=>banda.classList.contains(c)),
      anunt:arata($("cu-anunt"))?$("cu-anunt").textContent:null,butoane:["cu-amana","cu-schimba"].filter(vazut),dis:dis(),
      note:["cu-nota-amana","cu-nota-schimba","cu-nota-grup","cu-nota-rand"].filter(vazut).map(id=>[id,$(id).textContent]),
      rezultat:txt(),cls:cls(),mod:sim?sim.mod:null,cerere:!!cerere,manual:$("manual").classList.contains("vizibil"),revino:arata($("revino")),alege:arata($("b-alege")),
      confirm:cuConf(),eticheta:banda.getAttribute("aria-label"),
      banda:Q(banda),camera:Q($("camera")),vedere:Q($("cam-vedere")),schema:Q(document.querySelector(".col.harta>.schema")),
      focus:focus(),fv:a.matches(":focus-visible"),contur:getComputedStyle(a).outlineStyle,chenare:chenare(),
      sh:document.documentElement.scrollHeight,vh:innerHeight,y:z(scrollY)} };
  const text=h=>{ const d=document.createElement("div"); d.innerHTML=h; return d.textContent };
  const asteptat=u=>u&&u.primeste===true&&u.anunt?text(CU_T.anunt(cuNume(u.anunt.verde_urmator),Math.max(0,Math.round(u.anunt.pana_la_verde_s)))):null;
  let T=3000; const tic=x=>Object.assign({timp_sim:++T},x);
  const cit=async(s,extra)=>{ __st(__CAM,s,extra); await actualizeaza(); await asteapta(40) };
  const plan=(x,u,extra)=>cit(SIMP(tic(Object.assign({verde_s:10},x)),u),extra);
  const manual=(x,tc)=>cit(SIMM(tic(Object.assign({verde_s:12,comanda_citita_ts:tc},x))),{comanda:{mod:"manual",faza:0,timestamp:tc,_varsta_s:1}});
  const curat=()=>{ cuRenunta(); rezultat(""); document.activeElement.blur(); window.scrollTo(0,0) };
  // intrarea în comanda manuală, pas cu pas: repausul (cu starea dată), confirmarea, „Da”, starea manuală aplicată, repausul manual
  const intra=async(P,x0,u0)=>{ curat(); await plan(x0,u0); await asteapta(1100); P("repaus");
    $("b-alege").click(); await asteapta(60); P("confirmare_manual");
    $("da").click(); await asteapta(50); const tc=__ultimTs; P("dupa_da_manual");
    await manual({},tc); P("aplicat_manual"); await manual({verde_s:13},tc); await asteapta(1100); P("manual"); return tc };
  // întoarcerea: x/u = starea planului la citirea cu „Aplicat” (A), la cea următoare (B) și la repausul de după (C, tot cu uB)
  const caz=async(nume,x0,u0,xA,uA,xB,uB)=>{ const c={pasi:[]}, P=et=>c.pasi.push(M(et));
    const tc=await intra(P,x0,u0);
    $("revino").click(); await asteapta(60); P("confirmare_plan");
    const n0={rezultat:scrieri.rezultat.length,voce:scrieri.voce.length,anunt:scrieri.anunt.length};
    $("da").click(); await asteapta(50); const tp=__ultimTs; P("dupa_da_plan");
    await manual({verde_s:20},tc); P("necitita_plan");                                   // simularea încă n-a citit comanda
    const k=n=>({comanda:{mod:"program",timestamp:tp,_varsta_s:n}});
    const nA={rezultat:scrieri.rezultat.length,voce:scrieri.voce.length,anunt:scrieri.anunt.length};
    await plan(Object.assign({comanda_citita_ts:tp},xA),uA,k(1)); P("aplicat_plan");
    c.la_aplicat={rezultat:scrieri.rezultat.slice(nA.rezultat),voce:scrieri.voce.slice(nA.voce),anunt:scrieri.anunt.slice(nA.anunt)};
    await plan(Object.assign({comanda_citita_ts:tp},xB),uB,k(2)); P("urmatoarea");
    await asteapta(1100); await plan(Object.assign({comanda_citita_ts:tp},xB,{verde_s:(xB.verde_s||10)+2}),uB,k(3)); P("stabil");
    c.asteptat={A:asteptat(uA),B:asteptat(uB)};
    c.scrieri={rezultat:scrieri.rezultat.slice(n0.rezultat),voce:scrieri.voce.slice(n0.voce),anunt:scrieri.anunt.slice(n0.anunt)};
    o.cazuri[nume]=c };
  const AN=(k,s,cod)=>URM(k,s,cod?{amanare:cod,schimbare:cod,daca_amana_s:null,daca_schimba_s:null}:{});
  const G=r=>({verde_s:44,pas:"galben",etapa:"yellow",pas_ramas_s:r,faza_tinta:1,pana_la_tinta_s:2+r,pana_la_faza_s:[60,2+r,50,60,60]});
  await caz("obisnuit",{verde_s:40},AN(1,39),{verde_s:40},AN(1,39),{verde_s:41},AN(1,38));
  await caz("faza",G(3),AN(1,5,"schimbare_pornita"),G(2),AN(1,4,"schimbare_pornita"),G(1),AN(1,3,"schimbare_pornita"));
  await caz("primeste_fals",{verde_s:40},URM_NU,{verde_s:40},URM_NU,{verde_s:41},URM_NU);
  // celelalte încheieri ale unei comenzi cât conduce planul: comanda manuală necitită în 10 s; înlocuită de una mai nouă, din altă parte
  for(const fel of ["neaplicata","inlocuita"]){ const c={pasi:[]}, P=et=>c.pasi.push(M(et));
    curat(); await plan({verde_s:40},AN(1,39)); await asteapta(1100); P("repaus");
    $("b-alege").click(); await asteapta(60); $("da").click(); await asteapta(50); const tc=__ultimTs; P("dupa_da");
    if(fel=="neaplicata") cerere.la-=11000;
    await plan({verde_s:41,comanda_citita_ts:fel=="inlocuita"?tc+5:1000},AN(1,38)); P("incheiata");
    await plan({verde_s:42,comanda_citita_ts:fel=="inlocuita"?tc+5:1000},AN(1,37)); P("urmatoarea");
    c.asteptat={A:asteptat(AN(1,38)),B:asteptat(AN(1,37))}; o.cazuri[fel]=c }
  curat(); rez.intoarcere=o }
"""

# Aceeași întoarcere, cu maus adevărat (protocolul de depanare): uneltele, pe `window.__I`, cu citirile de fundal oprite
INTOARCERE_MAUS = r"""
{ const ultim=setTimeout(()=>{},0); for(let i=1;i<=ultim;i++) clearInterval(i) }
{ let T=5000; const tic=x=>Object.assign({timp_sim:++T},x);
  const Q=e=>{ if(!e||!arata(e)||R(e).height<=0) return null; const b=R(e); return [z(b.left),z(b.top),z(b.width),z(b.height)] };
  window.__I={mijloc:id=>mijloc($(id)),ts:()=>__ultimTs,
    plan:async(x,tp)=>{ __st(__CAM,SIMP(tic(Object.assign({verde_s:10},x,tp?{comanda_citita_ts:tp}:{})),URM(1,39)),tp?{comanda:{mod:"program",timestamp:tp,_varsta_s:1}}:{}); await actualizeaza() },
    manual:async tc=>{ __st(__CAM,SIMM(tic({verde_s:12,comanda_citita_ts:tc})),{comanda:{mod:"manual",faza:0,timestamp:tc,_varsta_s:1}}); await actualizeaza() },
    M:()=>{ const a=document.activeElement; return {vizibil:banda.classList.contains("cu-vizibil"),butoane:["cu-amana","cu-schimba"].filter(id=>arata($(id))),rezultat:txt(),
      banda:Q(banda),camera:Q($("camera")),focus:focus(),fv:a.matches(":focus-visible"),contur:getComputedStyle(a).outlineStyle,ecran:[innerWidth,innerHeight],
      chenare:[...document.querySelectorAll("body *")].filter(e=>{ const q=getComputedStyle(e); return q.outlineStyle!="none"&&parseFloat(q.outlineWidth)>0 }).map(e=>e.id||e.tagName),
      clicuri:__clk.filter(e=>e.tip=="click").map(e=>[e.adevarat,e.tinta])} } } }
"""


@unittest.skipUnless(Path(C.CHROME).exists(), "Chrome nu e instalat aici")
class TestIntoarcereaInPlan(unittest.TestCase):
    """Întoarcerea în „Planul observat”, la 1536 × 730 și × 700 (INTOARCERE): la citirea în care rândul rezultatului
    scrie „Aplicat …: Planul observat.”, „Ce urmează” e deja la locul lui (clasa, anunțul stării noi, butoanele ori nota lor), iar panoul,
    camera și imaginea ei au cutiile citirii următoare și ale repausului în plan (±0,5 px): între așezarea comenzii manuale și cea a planului
    nu apare a treia. „Aplicat” se scrie o singură dată, focusul rămâne pe #rezultat. La fel când întoarcerea cade într-o schimbare de fază
    (nota în locul butoanelor), când `primeste` e false (fără „Ce urmează”) și la celelalte încheieri ale unei comenzi cât conduce planul
    (necitită în 10 s, înlocuită). Cu maus adevărat (INTOARCERE_MAUS): la aceeași citire, focusul pe #rezultat, fără :focus-visible și fără
    niciun chenar. (Păzește o abatere văzută la o probă pe viu: un panou fără „Ce urmează” timp de ≈1 s, cu 67 px mai scund.)"""

    ECRANE = ((1536, 730), (1536, 700))
    CUTII = ("banda", "camera", "vedere")
    INTOARCERI = ("obisnuit", "faza", "primeste_fals")

    @staticmethod
    def gesturi(ws) -> dict:
        import time
        o = {}
        ws.js("__I.plan({verde_s:40})")
        time.sleep(1.2)
        for pas in ("b-alege", "da", "*manual", "revino", "da"):
            if pas == "*manual":
                ws.js(f"__I.manual({ws.js('__I.ts()')})")
                time.sleep(1.2)
                continue
            x, y = ws.js(f"__I.mijloc('{pas}')")
            ws.clic(x, y)
            time.sleep(0.9)                                          # după CU_PAZA_MS (0,7 s), cât confirmarea nu primește mausul
        tp = ws.js("__I.ts()")
        o["dupa_da"] = ws.js("__I.M()")
        ws.js(f"__I.plan({{verde_s:41}},{tp})")
        o["aplicat"] = ws.js("__I.M()")
        ws.js(f"__I.plan({{verde_s:42}},{tp})")
        o["urmatoarea"] = ws.js("__I.M()")
        return o

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)
        cls.r, cls.m = {}, {}
        for w, h in cls.ECRANE:
            for fel in ("v", "m"):
                (cls.d / f"{fel}{h}").mkdir()
            cls.r[(w, h)] = ruleaza_pagina(cls.d / f"v{h}", pagina_cu(INTOARCERE), buget_ms=120000, ecran=(w, h))["intoarcere"]["cazuri"]
            cls.m[(w, h)] = ruleaza_cu_maus(cls.d / f"m{h}", pagina_cu(CU_MAUS + INTOARCERE_MAUS), (w, h), cls.gesturi)

    @staticmethod
    def pas(c, et):
        return next(p for p in c["pasi"] if p["et"] == et)

    def la_fel(self, a, b, ce):
        for k in self.CUTII:
            self.assertIsNotNone(a[k], (ce, k))
            for p, q in zip(a[k], b[k]):
                self.assertAlmostEqual(p, q, delta=0.5, msg=(ce, k, a[k], b[k]))

    def test_ce_urmeaza_la_citirea_cu_aplicat(self):
        """La citirea cu „Aplicat …: Planul observat.”: clasa, anunțul stării noi, butoanele (ori nota) ca la citirea următoare; fără
        „Ce urmează” când `primeste` e false; cutiile, egale cu ale citirii următoare, ale repausului de după și ale repausului dinainte."""
        for ecran, r in self.r.items():
            for nume in self.INTOARCERI:
                with self.subTest(ecran=ecran, caz=nume):
                    c = r[nume]
                    a, b, s, rep = (self.pas(c, e) for e in ("aplicat_plan", "urmatoarea", "stabil", "repaus"))
                    self.assertRegex(a["rezultat"], r"^Aplicat la \d\d:\d\d:\d\d: Planul observat\.$")
                    self.assertEqual((a["mod"], a["cerere"], a["manual"], a["alege"], a["revino"]), ("program", False, False, True, False), a)
                    self.assertEqual("cu-vizibil" in a["clase"], nume != "primeste_fals", a["clase"])
                    self.assertEqual(a["anunt"], c["asteptat"]["A"], a)
                    self.assertEqual((a["butoane"], a["note"]), (b["butoane"], b["note"]), (a, b))
                    if nume == "obisnuit":
                        self.assertEqual(a["butoane"], ["cu-amana", "cu-schimba"])
                        self.assertEqual(a["dis"], ["true", "true"])          # armate la apariție, ca la orice revenire a grupului
                        self.assertEqual(s["dis"], ["false", "false"])
                    if nume == "faza":
                        self.assertEqual((a["butoane"], a["note"]), ([], [["cu-nota-grup", "Schimbarea a pornit: butoanele revin după ea."]]))
                    if nume == "primeste_fals":
                        self.assertIsNone(a["anunt"])
                    self.assertEqual(a["eticheta"], b["eticheta"])
                    for ref, ce in ((b, "urmatoarea"), (s, "stabil"), (rep, "repaus")):
                        self.la_fel(a, ref, ce)
                    self.assertEqual((a["sh"], a["y"]), (a["vh"], 0), a)

    def test_nicio_a_treia_asezare(self):
        """De la „Da” pe „Revino…” până la repausul în plan, fiecare citire are fie așezarea comenzii manuale, fie pe cea a planului."""
        for ecran, r in self.r.items():
            for nume in self.INTOARCERI:
                with self.subTest(ecran=ecran, caz=nume):
                    c = r[nume]
                    man, plan = self.pas(c, "manual"), self.pas(c, "stabil")
                    for et in ("dupa_da_plan", "necitita_plan", "aplicat_plan", "urmatoarea", "stabil"):
                        p = self.pas(c, et)
                        bune = [ref for ref in (man, plan) if all(all(abs(x - y) <= 0.5 for x, y in zip(p[k], ref[k])) for k in self.CUTII)]
                        self.assertTrue(bune, (et, [p[k] for k in self.CUTII], [man[k] for k in self.CUTII], [plan[k] for k in self.CUTII]))
                    for et in ("dupa_da_plan", "necitita_plan"):
                        self.la_fel(self.pas(c, et), man, et)

    def test_aplicat_scris_o_data_focusul_pe_loc(self):
        """„Aplicat” se scrie o singură dată în #rezultat, iar la citirea lui nu se scrie nimic altceva acolo; #cu-voce și #anunt nu se
        scriu la întoarcere (direcția următoare e aceeași); focusul și chenarele, la citirea cu „Aplicat”, ca la citirea următoare."""
        for ecran, r in self.r.items():
            for nume in self.INTOARCERI:
                with self.subTest(ecran=ecran, caz=nume):
                    c = r[nume]
                    a, b = self.pas(c, "aplicat_plan"), self.pas(c, "urmatoarea")
                    self.assertEqual(sum(t.startswith("Aplicat") for t in c["scrieri"]["rezultat"]), 1, c["scrieri"])
                    self.assertEqual(c["la_aplicat"]["rezultat"], [a["rezultat"]], c["la_aplicat"])
                    self.assertEqual(c["scrieri"]["voce"], [], c["scrieri"])
                    self.assertEqual(c["scrieri"]["anunt"], [], c["scrieri"])
                    self.assertEqual(a["focus"], "rezultat")
                    self.assertEqual((a["focus"], a["fv"], a["contur"], a["chenare"]), (b["focus"], b["fv"], b["contur"], b["chenare"]))

    def test_celelalte_incheieri_cat_conduce_planul(self):
        """Comanda manuală necitită în 10 s ori înlocuită de una mai nouă: la citirea care o încheie, „Ce urmează” e deja la locul lui."""
        texte = {"neaplicata": "Simularea n-a citit comanda „Comandă manuală” în 10" + NB + "s; conduce „Planul observat”. Încercați din nou.",
                 "inlocuita": "Comanda „Comandă manuală” a fost înlocuită de o comandă mai nouă, dată din altă parte."}
        for ecran, r in self.r.items():
            for nume, t in texte.items():
                with self.subTest(ecran=ecran, caz=nume):
                    c = r[nume]
                    a, b, rep = (self.pas(c, e) for e in ("incheiata", "urmatoarea", "repaus"))
                    self.assertEqual(a["rezultat"], t)
                    self.assertIn("cu-vizibil", a["clase"])
                    self.assertEqual(a["anunt"], c["asteptat"]["A"])
                    self.assertEqual(a["butoane"], ["cu-amana", "cu-schimba"])
                    self.assertEqual(a["focus"], "rezultat")
                    for ref, ce in ((b, "urmatoarea"), (rep, "repaus")):
                        self.la_fel(a, ref, ce)

    def test_cu_maus_adevarat_fara_chenar(self):
        """Cu clicuri adevărate: la citirea cu „Aplicat …: Planul observat.”, „Ce urmează” cu ambele butoane, panoul și camera ca la citirea
        următoare, focusul pe #rezultat, fără :focus-visible și fără niciun chenar în pagină."""
        for ecran, o in self.m.items():
            with self.subTest(ecran=ecran):
                a, b = o["aplicat"], o["urmatoarea"]
                self.assertEqual(a["ecran"], list(ecran))
                self.assertEqual(a["clicuri"], [[True, "b-alege"], [True, "da"], [True, "revino"], [True, "da"]])
                self.assertRegex(a["rezultat"], r"^Aplicat la \d\d:\d\d:\d\d: Planul observat\.$")
                self.assertEqual((a["vizibil"], a["butoane"]), (True, ["cu-amana", "cu-schimba"]), a)
                self.assertEqual((a["focus"], a["fv"], a["contur"], a["chenare"]), ("rezultat", False, "none", []), a)
                for k in ("banda", "camera"):
                    for p, q in zip(a[k], b[k]):
                        self.assertAlmostEqual(p, q, delta=0.5, msg=(k, a[k], b[k]))


@unittest.skipUnless(Path(C.CHROME).exists(), "Chrome nu e instalat aici")
class TestEticheteleGraficului(unittest.TestCase):
    """Numele schimbărilor de mod din grafic stau pe două rânduri păstrate deasupra graficului: desenul are aceeași înălțime în
    toate stările (168 px, cu graficul propriu-zis tot de 116 px), etichetele nu se ating (cel puțin 4 px pe același rând), stau în desen,
    deasupra liniei de sus a graficului, nu trec peste cifrele axelor, fiecare lângă linia ei, iar cea a celei mai noi schimbări e mereu
    scrisă; o linie punctată nu trece peste un nume (locul lui e curățat după linii, înainte de text); descrierea le numește pe toate; cu o
    singură schimbare, numele stă ca înainte, de partea obișnuită a liniei. La 1536 × 730, 1536 × 700 și 700 × 900."""

    ECRANE = ((1536, 730), (1536, 700), (700, 900))
    NUME = {"Planul observat", "Comandă manuală", "Agent IA", "Plan de referință", "Presiune maximă", "mod necunoscut"}
    DOUA = ("d20", "d46", "d106", "acum5", "acum5_d20", "v595", "v595_d20", "proba3")   # două schimbări: amândouă se scriu (proba3: cazul văzut la o probă pe viu, 54 s între ele)

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)
        cls.r = {}
        for w, h in cls.ECRANE:
            dosar = cls.d / f"{w}x{h}"
            dosar.mkdir()
            cls.r[(w, h)] = ruleaza_pagina(dosar, pagina_martor(GRAFIC_ETICHETE), buget_ms=60000, ecran=(w, h))["grafic"]

    def stari(self):
        """Toate stările, la toate mărimile: (ecranul, numele stării, rezultatul ei); fiecare test le ia pe rând, câte una într-un subTest."""
        return [(ecran, nume, x) for ecran, r in self.r.items() for nume, x in r.items()]

    def etichete(self, x):
        return [j for j in x["jurnal"] if j["tip"] == "text" and j["t"] in self.NUME]

    @staticmethod
    def sus(x):
        """Linia de sus a graficului: cifra cea mai de sus a axei (scrisă la mijlocul ei, pe linie)."""
        return min(j["y"] for j in x["jurnal"] if j["tip"] == "text" and j["bl"] == "middle")

    def test_inaltimea_aceeasi_si_graficul_neschimbat(self):
        for ecran, nume, x in self.stari():
            with self.subTest(ecran=ecran, stare=nume):
                self.assertEqual(x["hh"], 168)
                self.assertEqual(x["css_h"], 168)
                axa = sorted(j["y"] for j in x["jurnal"] if j["tip"] == "text" and j["bl"] == "middle")
                self.assertEqual(len(axa), 3, axa)
                self.assertAlmostEqual(axa[-1] - axa[0], 116, delta=0.2)          # graficul propriu-zis: tot 116 px, ca la desenul de 150 px
                self.assertLessEqual(x["sh_sec"], x["ch_sec"] + 1, (x["sh_sec"], x["ch_sec"]))   # cartonașul graficului, fără bară
                if ecran[0] >= 1200:
                    self.assertLessEqual(x["sh"], x["vh"])                           # pagina, fără derulare

    def test_etichetele_nu_se_ating(self):
        for ecran, nume, x in self.stari():
            with self.subTest(ecran=ecran, stare=nume):
                e = self.etichete(x)
                for i, a in enumerate(e):
                    for b in e[i + 1:]:
                        gol_or = max(b["st"] - a["dr"], a["st"] - b["dr"])
                        gol_vert = max(b["sus"] - a["jos"], a["sus"] - b["jos"])
                        self.assertTrue(gol_or >= 3.85 or gol_vert >= 1, (a, b))

    def test_in_desen_deasupra_graficului(self):
        for ecran, nume, x in self.stari():
            with self.subTest(ecran=ecran, stare=nume):
                sus = self.sus(x)
                curba = min(j["y"] for j in x["jurnal"] if j["tip"] in ("m", "l") and j["c"] == "#1d5fa8")
                alte = [j for j in x["jurnal"] if j["tip"] == "text" and j["t"] not in self.NUME]      # cifrele axelor și orele de jos
                e = self.etichete(x)
                self.assertLessEqual(len({j["y"] for j in e}), 2, e)                 # cel mult două rânduri
                for j in e:
                    self.assertGreaterEqual(j["st"], -0.1, j)
                    self.assertLessEqual(j["dr"], x["w"] + 0.1, j)
                    self.assertGreaterEqual(j["sus"], 0, j)
                    self.assertLessEqual(j["jos"], sus - 2, (j, sus))                 # deasupra liniei de sus a graficului
                    self.assertLess(j["jos"], curba - 1, (j, curba))                  # nicio etichetă peste curbă
                    for a in alte:
                        peste = j["st"] < a["dr"] and a["st"] < j["dr"] and j["sus"] < a["jos"] and a["sus"] < j["jos"]
                        self.assertFalse(peste, (j, a))                               # nici peste cifrele axelor

    def test_fiecare_langa_linia_ei_si_cea_mai_noua_scrisa(self):
        for ecran, nume, x in self.stari():
            with self.subTest(ecran=ecran, stare=nume):
                e = self.etichete(x)
                self.assertLessEqual(len(e), len(x["sch"]))
                for j in e:
                    self.assertTrue(any(s["nume"] == j["t"] and abs(j["x"] - (s["px"] + (4 if j["al"] == "left" else -4))) <= 0.6 for s in x["sch"]), (j, x["sch"]))
                noua = min(x["sch"], key=lambda s: s["v"])
                self.assertTrue(any(j["t"] == noua["nume"] and abs(j["x"] - (noua["px"] + (4 if j["al"] == "left" else -4))) <= 0.6 for j in e), (noua, e))
                if nume in self.DOUA:
                    self.assertEqual(len(e), 2, e)                                    # și cazul de la proba pe viu (1 min 46 s): amândouă
                self.assertEqual(x["aria"].count("Schimbări de mod: " + ", ".join(s["nume"] for s in x["sch"]) + "."), 1, x["aria"])

    def test_nicio_linie_peste_un_nume(self):
        """O linie punctată care trece prin rândul unui nume (al altei schimbări) e acoperită: după ea, locul numelui e curățat, apoi numele e
        scris; liniile fără nume pornesc de la linia de sus a graficului."""
        for ecran, nume, x in self.stari():
            with self.subTest(ecran=ecran, stare=nume):
                J, sus = x["jurnal"], self.sus(x)
                e = [(i, j) for i, j in enumerate(J) if j["tip"] == "text" and j["t"] in self.NUME]
                for i, m in enumerate(J):
                    if m["tip"] != "m" or not m["d"] or m["c"] != "#5d6873":
                        continue
                    self.assertTrue(any(abs(m["y"] - j["y"]) < 0.01 for _, j in e) or abs(m["y"] - sus) < 0.01, m)   # din rândul numelui ori de sus
                    for k, j in e:
                        if j["st"] - 1 <= m["x"] <= j["dr"] + 1 and m["y"] < j["jos"]:
                            acopera = [c for ci, c in enumerate(J[:k]) if ci > i and c["tip"] == "c" and c["x"] <= j["st"] and c["x"] + c["w"] >= j["dr"]
                                       and c["y"] <= j["sus"] and c["y"] + c["h"] >= j["jos"]]
                            self.assertTrue(acopera, (m, j))

    def test_o_singura_schimbare_ca_inainte(self):
        """Cu o singură schimbare: un nume, de partea obișnuită a liniei (în stânga ei doar aproape de marginea din dreapta), pe rândul de lângă
        grafic."""
        for ecran, r in self.r.items():
            with self.subTest(ecran=ecran):
                x = r["unu"]
                e = self.etichete(x)
                self.assertEqual(len(e), 1, e)
                s = x["sch"][0]
                self.assertEqual(e[0]["al"], "right" if s["px"] > x["w"] - 110 else "left", (e, s, x["w"]))
                toate = [j["y"] for y in r.values() for j in self.etichete(y)]
                self.assertEqual(e[0]["y"], max(toate))

    def test_linia_de_sus_neintrerupta(self):
        """Cu două schimbări (și cazul văzut la o probă pe viu, `proba3`: 54 s între ele, cea nouă aproape de „acum”), nicio linie
        punctată nu e întreruptă de locul curățat al altui nume: după linie, niciun `clearRect` nu-i acoperă x-ul între capătul ei de sus și
        linia de jos a graficului. Înainte, linia numelui de sus trecea prin numele de jos și era tăiată acolo."""
        for ecran, nume, x in self.stari():
            if nume not in self.DOUA:
                continue
            with self.subTest(ecran=ecran, stare=nume):
                J, jos = x["jurnal"], x["hh"] - 22
                self.assertEqual(len(self.etichete(x)), 2, self.etichete(x))
                for i, m in enumerate(J):
                    if m["tip"] != "m" or not m["d"] or m["c"] != "#5d6873":
                        continue
                    for c in J[i + 1:]:
                        if c["tip"] == "c" and c["x"] <= m["x"] <= c["x"] + c["w"] and c["y"] < jos and c["y"] + c["h"] > m["y"]:
                            self.fail(("linie întreruptă", m, c, self.etichete(x)))


@unittest.skipUnless(Path(C.CHROME).exists(), "Chrome nu e instalat aici")
class TestUmplereaFerestrei(unittest.TestCase):
    """Fereastra plină, în stările ecranului, la 1536 × 730, 1536 × 700 și 1280 × 720: niciun gol de fundal cu ambele laturi de cel puțin
    30 px și nicio derulare (afară de „Detalii” cu confirmarea revenirii și de confirmarea unei faze cu risc, cu lista deschisă: A4), și după
    „Amână” ori „Schimbă acum” aplicate; locurile schemei,
    comenzii și camerei, aceleași cu camera ascunsă (oblonul); fotografia prinsă sus în repaus; mărimea literelor."""

    ECRANE = ((1536, 730), (1536, 700), (1280, 720))
    GOL_MAX = 30

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)
        cls.r = {}
        for w, h in cls.ECRANE:
            dosar = cls.d / f"{w}x{h}"
            dosar.mkdir()
            cls.r[(w, h)] = ruleaza_pagina(dosar, pagina_martor(UMPLERE), buget_ms=90000, ecran=(w, h))["umplere"]
        sursa = C.VERSIUNI["curent"].read_text(encoding="utf-8")
        cls.efect = {}
        for w, h in cls.ECRANE:
            for tip in ("amana", "schimba"):
                dosar = cls.d / f"efect_{tip}_{w}x{h}"
                dosar.mkdir()
                cls.efect[(w, h, tip)] = ruleaza_pagina(dosar, C.pagina(sursa, C.DEMO_BAZA + C.efect(tip) + EFECT_GOL), buget_ms=30000, ecran=(w, h))

    def test_fara_gol(self):
        for ecran, r in self.r.items():
            self.assertGreaterEqual(len(r["goluri"]), 18)
            for stare, x in r["goluri"].items():
                for parte in ("sus", "jos"):
                    if parte not in x:
                        continue
                    with self.subTest(ecran=ecran, stare=stare, parte=parte):
                        self.assertFalse(x[parte]["bloc_30"], x[parte])      # niciun gol, oricât de mic ca arie, cu ambele laturi ≥ 30 px
                if stare not in ("detalii_revenire", "confirmare_risc"):  # cele două stări cu derulare îngăduită (D4; A4, a doua excepție declarată)
                    with self.subTest(ecran=ecran, stare=stare, derulare=True):
                        self.assertLessEqual(x["sh"], x["vh"], x)
                        self.assertLessEqual(x["sw"], x["cw"], x)
            with self.subTest(ecran=ecran, martor=True):
                for a in r["martor"]:
                    self.assertTrue(a.startswith(("data:", "about:")), a)
                self.assertEqual(r["straine"], [])
            self.assertIn("jos", r["goluri"]["detalii_revenire"])
            self.assertIn("jos", r["goluri"]["confirmare_risc"])

    def test_confirmarea_cu_risc_derulata_dar_intreaga(self):
        """(A4) În comanda manuală, cu lista fazelor cu risc deschisă, confirmarea unei faze cu risc poate derula pagina, dar se vede
        întreagă: confirmarea, „Da” și „Renunț” stau în fereastră, focusul e pe confirmare, iar bara camerei nu e tăiată sus
        (`justify-content:safe center`); pagina nu se derulează în lățime."""
        for ecran, r in self.r.items():
            with self.subTest(ecran=ecran):
                x = r["stari"]["confirmare_risc"]
                self.assertTrue(x["deschisa"] and x["risc"], x)
                self.assertEqual(x["focus"], "confirm", x)
                for k in ("confirm", "da", "nu"):
                    self.assertGreaterEqual(x[k]["sus"], -1, (k, x))
                    self.assertLessEqual(x[k]["jos"], x["vh"] + 1, (k, x))
                self.assertIsNotNone(x["bara"], x)
                self.assertGreaterEqual(x["bara"]["sus"], x["camera"]["sus"] - 0.5, x)   # cu `center` simplu, bara ar ieși deasupra cartonașului
                g = r["goluri"]["confirmare_risc"]
                self.assertLessEqual(g["sw"], g["cw"], g)

    def test_fara_gol_dupa_amana_si_schimba(self):
        """„Amână” și „Schimbă acum”, aplicate (aceleași stări ca în capturi): fără gol de fundal și fără derulare."""
        for (w, h, tip), x in self.efect.items():
            with self.subTest(ecran=(w, h), tip=tip):
                self.assertEqual(x["ecran"], [w, h])
                self.assertIn("Se aplică „Amână”" if tip == "amana" else "Aplicat la", x["rezultat"])
                self.assertFalse(x["g"]["bloc_30"], x["g"])
                self.assertEqual(x["y"], 0)
                self.assertLessEqual(x["sh"], x["vh"], x)
                self.assertLessEqual(x["sw"], x["cw"], x)

    def test_locurile(self):
        for ecran, r in self.r.items():
            for stare in ("repaus", "confirmare_manual", "manual", "revenire", "mod_afara", "cam_deschide", "cam_direct", "cam_esec",
                          "ascunsa", "ascunsa_confirmare", "ascunsa_manual", "ascunsa_revenire", "ascunsa_mod_afara"):
                with self.subTest(ecran=ecran, stare=stare):
                    x = r["stari"][stare]["locuri"]
                    self.assertAlmostEqual(x["camera"]["sus"], x["banda"]["jos"] + 14, delta=1)
                    self.assertAlmostEqual(x["camera"]["dr"], x["banda"]["dr"], delta=1)
                    self.assertAlmostEqual(x["camera"]["jos"], x["col"]["jos"], delta=1)
                    self.assertGreater(x["col"]["w"], x["banda"]["w"])
                    v = x["vedere"]
                    if x["stare"] == "ascunsa":                       # oblonul: imaginea acoperită, niciun player
                        self.assertIsNone(x["cadru"], x)
                        self.assertIsNone(x["player"], x)
                    if v is None:                                     # fâșia de imagine (ori oblonul) prea joasă nu se arată (D5)
                        continue
                    self.assertGreaterEqual(v["h"], 20, x)
                    if x["stare"] == "direct":
                        self.assertIsNotNone(x["player"], x)
                        self.assertTrue(_in(x["player"], v) or _in(v, x["player"]), x)   # playerul întreg ori tăiat de loc
                    elif x["stare"] != "ascunsa":
                        self.assertIsNotNone(x["cadru"], x)
                        self.assertTrue(_in(v, x["cadru"]), x)                         # fotografia acoperă locul
            self.assertEqual(r["stari"]["cam_direct"]["locuri"]["stare"], "direct")

    def test_camera_ascunsa_nu_muta_nimic(self):
        """Cu camera ascunsă, în fiecare stare a comenzii, schema, comanda și cartonașul camerei stau exact unde stau cu ea arătată (±0,5 px);
        unde se vedea fotografia, se vede oblonul."""
        for ecran, r in self.r.items():
            for arhiva, ascunsa in (("repaus", "ascunsa"), ("confirmare_manual", "ascunsa_confirmare"), ("manual", "ascunsa_manual"),
                                    ("revenire", "ascunsa_revenire"), ("mod_afara", "ascunsa_mod_afara")):
                with self.subTest(ecran=ecran, stare=ascunsa):
                    a, b = r["stari"][arhiva]["locuri"], r["stari"][ascunsa]["locuri"]
                    self.assertEqual((a["stare"], b["stare"]), ("arhiva", "ascunsa"))
                    for k in ("col", "banda", "camera"):
                        for m in ("sus", "jos", "st", "dr"):
                            self.assertAlmostEqual(a[k][m], b[k][m], delta=0.5, msg=(k, m, a[k], b[k]))
                    if a["vedere"] is not None:
                        self.assertIsNotNone(b["vedere"], (a, b))
            with self.subTest(ecran=ecran, stare="ascunsa, repaus"):
                self.assertIsNotNone(r["stari"]["ascunsa"]["locuri"]["vedere"])

    def test_fotografia_prinsa_sus(self):
        """În repaus, la fereastra demonstrației (1536 px), fotografia e prinsă de marginea de sus (ora din colț se vede întreagă); în orice
        fereastră, doar unde locul imaginii e mai scund decât în repaus poate arăta fâșia de la mijloc spre jos."""
        SUS, JOS = ("50% 0%", "50% 0px", "100% 0%", "100% 0px"), ("50% 60%",)   # `50% 0` se poate scrie, calculat, și cu „0px”;
        # `100% 0` e tot prinsă sus: unde locul e mai îngust decât fotografia, tăietura cade în stânga, iar ora din colțul din dreapta rămâne întreagă
        for ecran, r in self.r.items():
            rep = r["stari"]["repaus"]["locuri"]
            with self.subTest(ecran=ecran, stare="repaus"):
                self.assertIsNotNone(rep["vedere"])
                self.assertIn(rep["obj"], SUS + JOS, rep)
                if ecran[0] == 1536:
                    self.assertIn(rep["obj"], SUS[:2], rep)                 # la fereastra demonstrației: exact `50% 0` (H3)
            for stare in ("confirmare_manual", "manual", "revenire", "mod_afara", "cam_esec"):
                x = r["stari"][stare]["locuri"]
                if x["cadru"] is None or x["vedere"] is None:
                    continue
                with self.subTest(ecran=ecran, stare=stare):
                    self.assertIn(x["obj"], SUS + JOS, x)
                    if (x["obj"] in SUS) != (rep["obj"] in SUS):
                        self.assertLess(x["vedere"]["h"], rep["vedere"]["h"], x)

    def test_schema_si_literele(self):
        for ecran, r in self.r.items():
            with self.subTest(ecran=ecran, stare="repaus"):
                s = r["stari"]["repaus"]["schema"]
                self.assertGreaterEqual(s["svg_h"], 0.85 * s["libera"], s)
                self.assertGreater(len(s["etichete"]), 0)
                for m in s["etichete"]:
                    self.assertGreaterEqual(m, 18, s)
                    self.assertLessEqual(m, 23, s)
                for m in s["litere"]:
                    self.assertLess(m, 24, s)
                self.assertEqual(s["faza"], 24)
                self.assertGreater(s["faza"], max(s["toate"]), s)
            for stare in ("detalii", "detalii_ascunsa"):
                with self.subTest(ecran=ecran, stare=stare):
                    s = r["stari"][stare]["schema"]
                    for m in s["etichete"]:
                        self.assertGreaterEqual(m, 9, s)


# ---------------------------------------------------------------- Demonstrația de la M4, pas cu pas (aceleași stări ca în capturi)
# După fiecare stare din C.DEMONSTRATIE, la 1536 × 700 (fereastra cea mai strictă): derularea, focusul, camera, „Detalii”, confirmarea, textele și ce e în ecran.
MASURA_DEMO = r"""
await new Promise(r=>setTimeout(r,350)); const de=document.documentElement, R=e=>e.getBoundingClientRect();
const inEcran=id=>{ const e=$(id); if(!e||!e.getClientRects().length) return null; const q=R(e); return q.top>=0&&q.bottom<=innerHeight };
const rez={ecran:[innerWidth,innerHeight],sh:de.scrollHeight,vh:innerHeight,sw:de.scrollWidth,cw:de.clientWidth,y:scrollY,focus:document.activeElement.id,
  camera:$("camera").dataset.stare,cam_iframe:document.querySelectorAll("iframe").length,confirm:$("confirm").classList.contains("vizibil"),urmarire:$("banda").classList.contains("urmarire"),posts:window.__posts,
  confirm_text:$("confirm-text").textContent,rezultat:$("rezultat").textContent,anunt:$("cu-anunt").textContent,detalii:!$("detalii").hidden,debite:$("debite").textContent,
  titlu:$("t-deb").textContent,subsol:$("sursa-trafic").textContent,
  alege:(q=>q?{sus:Math.round(q.top*10)/10,st:Math.round(q.left*10)/10}:null)($("b-alege").getClientRects().length?R($("b-alege")):null),
  in_ecran:Object.fromEntries(["faza","cu-anunt","cu-amana","rezultat","revino","b-alege","cam-comuta","b-detalii","cadru","cam-vedere","confirm","da","nu","manual"].map(i=>[i,inEcran(i)]))};
const pre=document.createElement("pre"); pre.id="rez"; pre.textContent=JSON.stringify(rez); document.body.appendChild(pre);
"""


@unittest.skipUnless(Path(C.CHROME).exists(), "Chrome nu e instalat aici")
class TestDemonstratiaM4(unittest.TestCase):
    """Pașii demonstrației de la M4 (capturi.DEMONSTRATIE), la 1536 × 700: demonstrația, captura și testul sunt aceeași stare. Fără derulare
    în niciun pas (și cu „Detalii” deschise, D4), cu ce trebuie văzut la fiecare pas în ecran; niciun pas nu deschide playerul camerei; după
    „Da” la preluare, focusul e pe rezultat; pașii 4–6 pornesc fiecare din cel de dinainte (A1)."""

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)      # și când scenariul eșuează în setUpClass
        sursa = C.VERSIUNI["curent"].read_text(encoding="utf-8")
        cls.r = {}
        for n in C.DEMONSTRATIE:
            dosar = cls.d / n
            dosar.mkdir()
            cls.r[n] = ruleaza_pagina(dosar, C.pagina(sursa, C.DEMONSTRATIE[n] + MASURA_DEMO), buget_ms=30000, ecran=(1536, 700))
        dosar = cls.d / "dupa_da"
        dosar.mkdir()
        cls.dupa_da = ruleaza_pagina(dosar, C.pagina(sursa, C.DEMONSTRATIE["m4_4_manual_confirmare"] + '$("da").click(); await new Promise(r=>setTimeout(r,60)); ' + MASURA_DEMO),
                                     buget_ms=30000, ecran=(1536, 700))

    def test_fara_derulare(self):
        self.assertEqual(len(self.r), 10)                                      # cu cele două capturi ale saltului (pasul 2)
        for n, r in self.r.items():
            with self.subTest(stare=n):
                self.assertEqual(r["ecran"], [1536, 700])
                self.assertEqual(r["cam_iframe"], 0, r)                # niciun pas nu deschide playerul
                self.assertLessEqual(r["sh"], r["vh"], r)
                self.assertLessEqual(r["sw"], r["cw"], r)
                self.assertEqual(r["y"], 0, r)

    def test_ce_se_vede_la_fiecare_pas(self):
        r = self.r
        with self.subTest(stare="m4_1_pornire"):
            x = r["m4_1_pornire"]
            self.assertEqual((x["camera"], x["cam_iframe"], x["detalii"]), ("arhiva", 0, False), x)
            for i in ("faza", "cu-anunt", "cu-amana", "b-alege", "cam-comuta", "cadru"):
                self.assertTrue(x["in_ecran"][i], (i, x))
        for n in ("m5_2_detalii", "m5_2_salt"):        # pasul 2: „Detalii” deschise, fără derulare; pașii 3–7 le au închise
            with self.subTest(stare=n):
                self.assertTrue(r[n]["detalii"], r[n])
        for n in ("m4_2_amana", "m4_3_schimba", "m4_4_manual_confirmare", "m4_5_manual_directie", "m4_6_revenire"):
            with self.subTest(stare=n):
                self.assertFalse(r[n]["detalii"], r[n])
        with self.subTest(stare="m4_2_amana"):       # captura arată efectul: anunțul mutat mai târziu, iar în locul butonului folosit, „Nu se mai poate amâna”
            x = r["m4_2_amana"]
            self.assertEqual(x["rezultat"], "Se aplică „Amână”: verdele următor vine cu 15\u00a0s mai târziu.")
            self.assertIn("≈55", x["anunt"])
            self.assertIsNone(x["in_ecran"]["cu-amana"], x)      # butonul e ascuns (fără loc pe ecran), nu doar ieșit din vedere
        with self.subTest(stare="m4_3_schimba"):     # verdele cerut a venit: rândul „Aplicat la …” și numărătoarea verdelui următor, cu ambele butoane
            x = r["m4_3_schimba"]
            self.assertRegex(x["rezultat"], r"^Aplicat la \d\d:\d\d:\d\d: „Schimbă acum”, "
                                            r"cu 29\u00a0s mai devreme decât în plan\.$")
            self.assertIn("≈60", x["anunt"])
            self.assertTrue(x["in_ecran"]["cu-amana"], x)
        with self.subTest(stare="m4_4_manual_confirmare"):
            x = r["m4_4_manual_confirmare"]
            self.assertTrue(x["confirm"], x)
            for i in ("confirm", "da", "nu"):
                self.assertTrue(x["in_ecran"][i], (i, x))
            self.assertTrue(x["confirm_text"].startswith("Preluați comanda manuală de la „Planul observat”?"), x["confirm_text"])
            self.assertIn("Rămâne faza de acum", x["confirm_text"])
            self.assertRegex(x["rezultat"], r"^Aplicat la \d\d:\d\d:\d\d: „Schimbă acum”")   # rândul pasului 3 rămâne sub confirmare
        with self.subTest(stare="m4_5_manual_directie"):   # din Dacia, direcția fără „● acum”: verdele pe Magheru și Lascăr Catargiu aplicat, cu „Revino la „Planul observat”” în panou
            x = r["m4_5_manual_directie"]
            self.assertRegex(x["rezultat"], r"^Aplicat la \d\d:\d\d:\d\d: Verde pe Magheru și Lascăr Catargiu\.$")
            self.assertTrue(x["in_ecran"]["revino"], x)
        with self.subTest(stare="m4_6_revenire"):
            x = r["m4_6_revenire"]
            self.assertTrue(x["confirm"], x)
            for i in ("revino", "confirm", "da", "manual"):
                self.assertTrue(x["in_ecran"][i], (i, x))
            self.assertTrue(x["confirm_text"].startswith("Predați conducerea de la „Comandă manuală” către „Planul observat”"), x["confirm_text"])
        with self.subTest(stare="m4_7_camera_ascunsa"):
            x = r["m4_7_camera_ascunsa"]
            self.assertEqual((x["camera"], x["cam_iframe"]), ("ascunsa", 0), x)
            self.assertTrue(x["in_ecran"]["cam-comuta"], x)   # „Arată”, la vedere
            self.assertIsNone(x["in_ecran"]["cadru"], x)       # fotografia nu mai are cutie
            self.assertTrue(x["in_ecran"]["cam-vedere"], x)    # locul ei rămâne, acoperit (oblonul)
        with self.subTest(stare="m4_8_detalii"):
            self.assertTrue(r["m4_8_detalii"]["detalii"])
            x = r["m4_8_detalii"]                          # M5: cererea zilei, din cheia `cerere` a pasului (sfertul ceasului)
            self.assertEqual(x["titlu"], "Trafic din numărătorile camerei, folosit în simulare", x)
            self.assertRegex(x["subsol"], r"^Trafic: după numărătorile camerei, 8\.11\.2026, \d\d:\d\d–\d\d:\d\d\.$")
            self.assertIn("Magheru", x["debite"])
            self.assertNotIn("Nu sunt date", x["debite"])

    def test_comanda_manuala_pe_loc(self):
        """„Comandă manuală” stă în același loc (±1 px) la pornire, după „Amână” și după „Schimbă acum”, aplicate."""
        a = [self.r[n]["alege"] for n in ("m4_1_pornire", "m4_2_amana", "m4_3_schimba")]
        self.assertNotIn(None, a, a)
        for m in ("sus", "st"):
            self.assertLessEqual(max(x[m] for x in a) - min(x[m] for x in a), 1, a)

    def test_dupa_da_focusul_pe_rezultat(self):
        """După „Da” la preluarea comenzii manuale, focusul trece pe #rezultat, unde omul află ce s-a întâmplat (`trimite`)."""
        x = self.dupa_da
        self.assertEqual(x["focus"], "rezultat", x)

    def test_pasii_se_inlantuie(self):
        """(A1) Pașii 4–6 pornesc fiecare din cel de dinainte: la 4, sub confirmarea preluării, rămâne rândul lui „Schimbă acum”; la 5,
        direcția aleasă nu e cea de acum (nu „e deja activă”) și se aplică; la 6, confirmarea predării stă sub rândul direcției, fără
        „Conducerea a trecut”. Banda ține loc de două rânduri (`.urmarire`) de la prima comandă (5, 6), nu de la o intervenție (4)."""
        r4, r5, r6 = self.r["m4_4_manual_confirmare"], self.r["m4_5_manual_directie"], self.r["m4_6_revenire"]
        fara_ora = lambda t: re.sub(r"\d\d:\d\d:\d\d", "hh:mm:ss", t)   # ceasul paginii curge: ora diferă de la o rulare la alta
        self.assertTrue(r4["rezultat"].startswith("Aplicat la "), r4["rezultat"])
        self.assertNotIn("e deja activă", r5["rezultat"])
        self.assertTrue(r5["rezultat"].startswith("Aplicat la "), r5["rezultat"])
        self.assertNotIn("Conducerea a trecut", r6["rezultat"])
        self.assertEqual(fara_ora(r6["rezultat"]), fara_ora(r5["rezultat"]))
        self.assertEqual((r4["urmarire"], r5["urmarire"], r6["urmarire"]), (False, True, True), (r4, r5, r6))
        # T4: comenzile trimise de pagină la pasul 5 sunt chiar cele rejucate pe controler în TestComandaManualaDinDacia (preluarea, cu faza
        # arătată în confirmare, `faza_tinta` a ultimei stări din pasul 3, la MANUAL_T; apoi direcția,
        # C.DIRECTIE_FAZA); la pasul 6 nu pleacă nimic până la „Da”
        s3 = C.EFECT["schimba"][-1][0]
        self.assertEqual(r5["posts"][-2:], [{"mod": "manual", "faza": s3["faza_tinta"]},
                                            {"mod": "manual", "faza": C.DIRECTIE_FAZA}], r5["posts"])
        self.assertEqual(r6["posts"], r5["posts"])


# Măsura „înainte și după” (documentația, § 8): aceleași funcții și aceeași listă ca TestEcranSimplu, pe pagina de la M3, pe trepte și pe pagina de acum.
MASURA = r"""
const rez={};
try{
const LOCURI=%LOCURI%, R=e=>e.getBoundingClientRect(), asteapta=ms=>new Promise(r=>setTimeout(r,ms));
%FUNCTII%
const U=s=>({anunt:{verde_urmator:1,pana_la_pornire_s:Math.max(1,s-10),pana_la_verde_s:s,amanat_s:0,devreme:false,amanare:"ok",schimbare:"ok",
  daca_amana_s:s+15,daca_schimba_s:Math.max(1,s-30)},primeste:true,interventie:null,respinsa:null});
const S=(o,s)=>Object.assign(JSON.parse(JSON.stringify(__SIM_PASI)),{debit_echilibrat_veh_h:1854,varsta_debite_s:1,urmeaza:U(s)},o);
%INAINTE%__st(__CAM,S({},41)); await actualizeaza(); await asteapta(1100); window.scrollTo(0,0); await asteapta(20);
rez.ecran=[innerWidth,innerHeight]; rez.sh=document.documentElement.scrollHeight; const a=ia(); rez.prima=a; rez.antet=(document.getElementById("senzor-antet")||{}).textContent||null;
await asteapta(1000); const b=ia(); rez.aceeasi_stare=dif(a.texte,b.texte);
__st(__CAM,S({timp_sim:501,verde_s:10},40)); await actualizeaza(); await asteapta(50); rez.dupa_secunda=dif(b.texte,texte());
}catch(e){ rez.__eroare=String(e&&e.stack||e) }
const pre=document.createElement("pre"); pre.id="rez"; pre.textContent=JSON.stringify(rez); document.body.appendChild(pre);
"""

# Pagina de la M3, așa cum s-a arătat la bornă: cu imaginea camerei ascunsă și starea senzorului în locul ei. În adresă era ?imagine=0, care
# într-o ramă nu ajunge la pagină: aici face același lucru butonul „Ascunde imaginea”, ca la capturile prezentării M3. Starea senzorului e
# răspunsul lui /api/senzor de la acea oră, dat în dosar (inainte_senzor.json); pagina îl primește printr-un `fetch` care îl întoarce pe el.
# Ceasul paginii pornește, înaintea citirii senzorului, de la clipa stării (ora serverului din răspuns, `ora_server`, altfel `calculat_la`) și curge
# de acolo, ca la bornă: pagina de la M3 pune ziua în fața orelor care nu sunt „de azi” (`eAzi`, `laOra`), deci cu ceasul zilei rulării ar scrie,
# de pildă, „Citită la 15.11, 08:10:00”, ce la bornă nu apărea. Date.now() și new Date() fără argumente sunt deplasate; o dată făcută din argumente
# (new Date(ms), Date.parse, Date.UTC) rămâne aceeași. Ceasul curge, deci ceasul din antet se schimbă pe secundă, ca la bornă.
MASURA_ARATAT = r"""{ const f=window.fetch; window.__senzor=%SENZOR%;
  { const __D=Date, s=window.__senzor, __dt=(typeof s.ora_server=="number"&&s.ora_server>0?s.ora_server:s.calculat_la)*1000-__D.now();
    const F=function(...a){ if(!new.target) return new __D(__D.now()+__dt).toString(); return a.length?new __D(...a):new __D(__D.now()+__dt) };
    F.prototype=__D.prototype; F.now=()=>__D.now()+__dt; F.parse=__D.parse; F.UTC=__D.UTC; window.Date=F; }
  window.fetch=async(u,o)=>String(u).includes("/api/senzor")?{ok:true,status:200,json:async()=>JSON.parse(JSON.stringify(window.__senzor))}:f(u,o);
  if(!(typeof imagineOprita!="undefined"&&imagineOprita)) document.getElementById("b-imagine").click();
  await citesteSenzorul(); document.activeElement.blur(); try{ localStorage.removeItem("dispecerat.imagine") }catch(e){} }
"""


@unittest.skipUnless(Path(C.CHROME).exists() and os.environ.get("ROMANA_MASURA"),
                     "doar la cerere: ROMANA_MASURA=<dosar cu inainte.html, treapta1.html și, dacă există, treapta2.html>")
class TestMasuraInainteSiDupa(unittest.TestCase):
    """Locurile de privit, cuvintele de la prima vedere și ce se schimbă pe secundă: pe ecranul de la M3 (`inainte`), pe cele două trepte din
    dosarul dat (`treapta2`, doar dacă fișierul există) și pe pagina de acum (`acum`); scrie masura.json în același dosar. Pentru pagina de
    acum: un singur text care se schimbă pe secundă, cel mult 90 de cuvinte și cel mult 7 locuri de privit, la ambele mărimi. Dacă dosarul
    are și inainte_senzor.json (starea senzorului de la ora bornei), ecranul de la M3 se măsoară și așa cum s-a arătat acolo, cu imaginea
    camerei ascunsă și starea senzorului în locul ei (`inainte_aratat`), cu ceasul paginii pornit de la clipa stării (C1): la prima vedere,
    ziua stării nu stă în fața niciunei ore, iar antetul panoului spune „Citită la” ora stării, fără dată."""

    CUVINTE_MAX = 90
    LOCURI_MAX = 7

    def test_masura(self):
        # Cu ROMANA_MASURA_PRELUAT=<o măsură scrisă mai înainte> (de pildă docs/rezultate/masura_ecran_m4.json), paginile vechi care lipsesc din
        # dosar nu se măsoară: cheile lor, în afară de cele `acum_…`, se preiau întocmai din acel fișier, iar cheia `preluat_din` spune de unde și
        # care. Cu ROMANA_MASURA_IESIRE=<fișier>, măsura se scrie acolo, nu în masura.json din dosar; fișierul preluat nu se rescrie niciodată.
        dosar = Path(os.environ["ROMANA_MASURA"])
        preluat = Path(os.environ["ROMANA_MASURA_PRELUAT"]) if os.environ.get("ROMANA_MASURA_PRELUAT") else None
        iesire = Path(os.environ["ROMANA_MASURA_IESIRE"]) if os.environ.get("ROMANA_MASURA_IESIRE") else dosar / "masura.json"
        vechi = None
        if preluat is not None:                  # citită înaintea măsurării: o cale greșită cade înaintea rulărilor din Chrome
            self.assertNotEqual(iesire.resolve(), preluat.resolve(), "măsura preluată nu se rescrie")
            vechi = json.loads(preluat.read_text(encoding="utf-8"))
        pagini = {nume: dosar / f"{nume}.html" for nume in ("inainte", "treapta1", "treapta2")}
        pagini = {nume: cale for nume, cale in pagini.items() if cale.exists() or (preluat is None and nume != "treapta2")}
        pagini["acum"] = C.VERSIUNI["curent"]
        baza = MASURA.replace("%LOCURI%", json.dumps(LOCURI_DE_PRIVIT)).replace("%FUNCTII%", MASURA_FUNCTII)
        scenariu = baza.replace("%INAINTE%", "")
        scenarii = {nume: scenariu for nume in pagini}
        senzor = dosar / "inainte_senzor.json"
        if senzor.exists() and "inainte" in pagini:
            stare = json.dumps(json.loads(senzor.read_text(encoding="utf-8")), ensure_ascii=False).replace("<", chr(92) + "u003c")
            pagini = {"inainte": pagini["inainte"], "inainte_aratat": pagini["inainte"], **{k: c for k, c in pagini.items() if k != "inainte"}}
            scenarii["inainte_aratat"] = baza.replace("%INAINTE%", MASURA_ARATAT.replace("%SENZOR%", stare))
        out, prime = {}, {}
        for nume, cale in pagini.items():
            for w, h in ((1536, 730), (1536, 700)):
                d = Path(tempfile.mkdtemp())
                self.addCleanup(shutil.rmtree, d, True)
                r = ruleaza_pagina(d, C.pagina(cale.read_text(encoding="utf-8"), scenarii[nume]), buget_ms=30000, ecran=(w, h))
                prime[f"{nume}_{w}x{h}"] = r
                out[f"{nume}_{w}x{h}"] = {"cuvinte": r["prima"]["cuvinte"], "locuri": r["prima"]["locuri"], "sh": r["sh"],
                                          "pe_secunda": sorted(set(r["aceeasi_stare"]) | set(r["dupa_secunda"]))}
        if preluat is not None:
            chei = [k for k in vechi if k not in out and not k.startswith("acum_") and k != "preluat_din"]
            rad = Path(__file__).resolve().parents[1]
            izvor = preluat.resolve().relative_to(rad).as_posix() if preluat.resolve().is_relative_to(rad) else preluat.name
            out = {**{k: vechi[k] for k in chei}, **out, "preluat_din": {"fisier": izvor, "chei": chei}}
        iesire.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        self.assertEqual(out["acum_1536x730"]["pe_secunda"], ["cu-anunt"])
        for w, h in ((1536, 730), (1536, 700)):
            x = out[f"acum_{w}x{h}"]
            self.assertLessEqual(x["cuvinte"], self.CUVINTE_MAX, x)
            self.assertLessEqual(len(x["locuri"]), self.LOCURI_MAX, x)
        if "inainte_aratat" in scenarii:
            # (C1) pagina de la M3 cu ceasul de la clipa stării: ziua stării (de pildă „15.11”) nu apare la prima vedere, deci nici în fața vreunei
            # ore („15.11, 08:10:00”), iar antetul panoului senzorului spune ora citirii fără dată
            from datetime import datetime
            s = json.loads(senzor.read_text(encoding="utf-8"))
            clipa = datetime.fromtimestamp(s["ora_server"] if isinstance(s.get("ora_server"), (int, float)) and s["ora_server"] > 0 else s["calculat_la"])
            zi, ora = f"{clipa.day}.{clipa.month:02d}", datetime.fromtimestamp(s["calculat_la"]).strftime("%H:%M:%S")
            for w, h in ((1536, 730), (1536, 700)):
                with self.subTest(ecran=(w, h)):
                    r = prime[f"inainte_aratat_{w}x{h}"]
                    text = " ".join(x["t"] for x in r["prima"]["texte"])
                    self.assertIsNone(re.search(rf"(?<![\d.]){re.escape(zi)}(?!\d)", text), text)
                    self.assertTrue((r["antet"] or "").startswith(f"Citită la {ora};"), r["antet"])


class TestServer(unittest.TestCase):
    def setUp(self):
        from romana.dashboard import server as S
        self.S = S
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, True)
        self.vechi = S.LIVE
        S.LIVE = self.d
        self.addCleanup(setattr, S, "LIVE", self.vechi)
        self.addCleanup(S._ultima_buna.clear)          # ultima stare bună e a modulului: niciun test n-o lasă altuia
        self.c = S.app.test_client()

    def test_comanda_se_scrie_si_se_tine_minte(self):
        r = self.c.post("/api/command", json={"mod": "manual", "faza": 1})
        self.assertEqual(r.status_code, 200)
        self.c.post("/api/command", json={"mod": "fix"})
        self.assertEqual(json.loads((self.d / "command.json").read_text(encoding="utf-8"))["mod"], "fix")
        st = self.c.get("/api/state").get_json()
        self.assertEqual([k["mod"] for k in st["comenzi"]], ["manual", "fix"])
        self.assertEqual(st["comenzi"][0]["faza"], 1)

    def test_comenzile_gresite_se_resping(self):
        self.assertEqual(self.c.post("/api/command", json={"mod": "altceva"}).status_code, 400)
        self.assertEqual(self.c.post("/api/command", json={"mod": "manual", "faza": "x"}).status_code, 400)
        self.assertEqual(self.c.post("/api/command", json={"mod": "manual", "faza": 5}).status_code, 400)
        self.assertEqual(self.c.post("/api/command", json={"mod": "manual", "faza": -1}).status_code, 400)
        self.assertFalse((self.d / "command.json").exists())
        self.assertFalse((self.d / "comenzi.jsonl").exists())

    def test_starea_fara_fisiere_si_cu_jurnal_stricat(self):
        st = self.c.get("/api/state").get_json()
        self.assertIsNone(st["camera"])
        self.assertIsNone(st["simulare"])
        self.assertEqual(st["comenzi"], [])
        (self.d / "comenzi.jsonl").write_text('{"mod":"fix"}\nstricat\n{"mod":"ai"}\n', encoding="utf-8")
        self.assertEqual([k["mod"] for k in self.c.get("/api/state").get_json()["comenzi"]], ["fix", "ai"])

    def test_pagina_si_serverul_folosesc_acelasi_timestamp(self):
        # pagina își recunoaște comanda după `timestamp`: cel din răspuns e cel din fișier, din jurnal și din /api/state
        r = self.c.post("/api/command", json={"mod": "manual", "faza": 1}).get_json()
        f = json.loads((self.d / "command.json").read_text(encoding="utf-8"))
        st = self.c.get("/api/state").get_json()
        self.assertEqual(r["timestamp"], f["timestamp"])
        self.assertEqual(st["comenzi"][-1]["timestamp"], r["timestamp"])
        self.assertEqual(st["comanda"]["timestamp"], r["timestamp"])
        self.assertIsInstance(st["comanda"]["_varsta_s"], (int, float))
        self.assertIsInstance(st["ora_server"], float)

    def test_comanda_salvata_de_mana_in_alta_codificare(self):
        cmd = {"mod": "manual", "faza": 2, "timestamp": 5.0}
        for cod in ("utf-8-sig", "utf-16"):                         # Notepad: UTF-8 cu BOM sau „Unicode”, adică UTF-16
            with self.subTest(cod=cod):
                (self.d / "command.json").write_bytes(json.dumps(cmd).encode(cod))
                r = self.c.get("/api/state")
                self.assertEqual(r.status_code, 200)
                self.assertEqual({k: v for k, v in r.get_json()["comanda"].items() if k != "_varsta_s"}, cmd)

    def test_un_fisier_care_nu_e_o_comanda_nu_strica_starea(self):
        for continut in (b"[1, 2]", b"null", b"7", b'{"mod": "man', '{"mod": "manual", "nota": "ă"}'.encode("cp1250")):
            with self.subTest(continut=continut):
                (self.d / "command.json").write_bytes(continut)
                r = self.c.get("/api/state")
                self.assertEqual(r.status_code, 200)               # o listă sau null dădeau HTTP 500
                self.assertIsNone(r.get_json()["comanda"])

    def test_fotografia_de_arhiva_se_serveste(self):
        """(B14) Fotografia de arhivă a camerei ajunge prin server, la adresa din pagină, întreagă și cu tipul ei."""
        r = self.c.get("/static/imagini/camera_arhiva.jpg")
        try:
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.mimetype, "image/jpeg")
            self.assertEqual(len(r.data), 445706)
        finally:
            r.close()

    def test_setul_de_date_fara_cai(self):
        """Setul de date închis (config/set_date.json): în stare pleacă doar cele trei câmpuri, nu și nota; un fișier lipsă ori stricat dă None, un
        câmp prea lung se scoate, iar răspunsul nu spune nimic despre locul fișierului."""
        S = self.S
        st = self.c.get("/api/state").get_json()
        self.assertIn("set_date", st)
        self.assertIsNotNone(S.SET_DATE)                                                     # config/set_date.json e în depozit (altfel None == None)
        self.assertEqual(st["set_date"], S.SET_DATE)                                        # (a) citit o dată, la pornire
        bun = {"sursa_trafic": "profil de referință (ipoteză)", "ultima_zi": "2026-11-14", "colectare_incheiata": "2026-11-15T09:08"}
        f = self.d / "set_date.json"
        f.write_text(json.dumps(dict(bun, nota="Setul se închide cu ziua de 14.11.2026."), ensure_ascii=False), encoding="utf-8")
        self.assertEqual(S._set_date(f), bun)                                               # (b) exact cele trei chei, fără „nota”
        self.assertIsNone(S._set_date(self.d / "lipsa.json"))                               # (c) fișierul lipsă...
        for continut in (b"[1]", b"null", b'{"sursa_trafic": "prof', b"{}", b'{"sursa_trafic": 5}'):
            with self.subTest(continut=continut):
                f.write_bytes(continut)
                self.assertIsNone(S._set_date(f))                                           # ...ori stricat, ori fără niciun câmp bun
        f.write_bytes(json.dumps(bun, ensure_ascii=False).encode("utf-16"))                 # UTF-16, cu BOM (Notepad, „Unicode”)
        self.assertEqual(S._set_date(f), bun)
        f.write_text(json.dumps(dict(bun, sursa_trafic="x" * 200)), encoding="utf-8")      # un câmp de 200 de caractere se scoate
        self.assertEqual(S._set_date(f), {k: v for k, v in bun.items() if k != "sursa_trafic"})
        text = json.dumps(st, ensure_ascii=False)                                           # (d) fără căi
        for urma in ("config", "set_date.json", ":" + chr(92), "/Users"):
            self.assertNotIn(urma, text)


if __name__ == "__main__":
    unittest.main()
