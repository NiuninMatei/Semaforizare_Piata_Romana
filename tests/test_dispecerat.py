"""Dispeceratul: serverul, cu clientul de test Flask, și pagina reală, în Chrome fără fereastră, cu cererile simulate (ca în `capturi`).

Pagina nu are alte teste, iar ea e cea pe care o vede un om, deci aici se verifică ce promite: nu arată ca proaspete date vechi, spune dacă o comandă a mers.

Rulare:  set PYTHONPATH=src && python -m unittest tests.test_dispecerat
"""
import html
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from datetime import datetime, time, timedelta
from pathlib import Path

from romana.dashboard import capturi as C

SCENARII = r"""
const rez={};
try{
const text=id=>$(id).textContent, vizibil=el=>!!(el.offsetWidth||el.offsetHeight||el.getClientRects().length);
const bt=m=>document.querySelector(`[data-mod=${m}]`);
const titluri=()=>[...document.querySelectorAll("#schema title")].map(t=>t.textContent);
function instantaneu(){ return {alerte:[...document.querySelectorAll(".alerta")].map(a=>a.textContent),cine:text("cine-acum"),faza:text("faza"),det:text("faza-det"),cam:text("s-cam"),
  dezactivate:[...document.querySelectorAll("[data-mod]")].filter(b=>b.disabled).map(b=>b.dataset.mod),apasate:[...document.querySelectorAll("[data-mod][aria-pressed=true]")].map(b=>b.dataset.mod),
  schema_veche:document.querySelector(".schema").classList.contains("vechi"),debite_vechi:$("p-deb").classList.contains("vechi"),nota:text("deb-nota"),blocat:$("blocat").hidden?null:text("blocat"),
  lumini:titluri(),sursa:text("sursa"),rezultat:text("rezultat"),rez_cls:$("rezultat").className,grafic:text("grafic-rez"),gol:vizibil($("cadru-gol")),confirm:$("confirm").classList.contains("vizibil"),coada_max:text("max-coada")} }
await actualizeaza(); rez.normal=instantaneu(); rez.text_pagina=document.body.innerText; await new Promise(r=>setTimeout(r,1100)); rez.antet_normal=text("proaspat");
const nou=(f)=>{ const s=JSON.parse(JSON.stringify(__SIM)); f(s); return s };
__st(__CAM,nou(s=>{s.etapa="yellow";s.verde_s=12})); await actualizeaza(); rez.galben=instantaneu();
__st(__CAM,nou(s=>{s.etapa="red";s.verde_s=14;s.faza_tinta=1})); await actualizeaza(); rez.rosu=instantaneu();
__st(__CAM,nou(s=>{s.faza=2})); await actualizeaza(); rez.pietoni=instantaneu();
__st(__CAM,nou(s=>{s.model_ai=false})); await actualizeaza(); rez.fara_ai=instantaneu(); rez.fara_ai.d_ai=text("d-ai");
__st(__CAM,__SIM); await actualizeaza();
__st(Object.assign({},__CAM,{_varsta_s:40}),__SIM); await actualizeaza(); rez.camera_40=instantaneu(); rez.camera_40.gol_text=text("cadru-gol");
__st(Object.assign({},__CAM,{_varsta_s:200}),__SIM); await actualizeaza(); rez.camera_200=instantaneu();
__st(__CAM,Object.assign({},__SIM,{_varsta_s:50})); await actualizeaza(); rez.geaman_50=instantaneu();
__st(__CAM,__SIM); await actualizeaza();
window.__netOK=false; await actualizeaza(); rez.server=instantaneu(); window.__netOK=true; await actualizeaza(); rez.revenit=instantaneu();
// confirmarea: focusul nu cade pe „Confirm” și se întoarce la buton
bt("fix").focus(); bt("fix").click(); rez.dialog={text:text("confirm-text"),focus:document.activeElement.id,labelledby:$("confirm").getAttribute("aria-labelledby"),describedby:$("confirm").getAttribute("aria-describedby")};
$("nu").click(); rez.dialog.dupa_renunt=document.activeElement.dataset.mod; rez.dialog.mesaj=text("rezultat");
bt("fix").focus(); bt("fix").click(); document.dispatchEvent(new KeyboardEvent("keydown",{key:"Escape"})); rez.dialog.dupa_esc=document.activeElement.dataset.mod; rez.dialog.inchis_esc=!$("confirm").classList.contains("vizibil");
bt("program").click(); rez.modul_activ={mesaj:text("rezultat"),confirm:$("confirm").classList.contains("vizibil")};
document.dispatchEvent(new KeyboardEvent("keydown",{key:"3"})); rez.tasta={confirm:$("confirm").classList.contains("vizibil"),text:text("confirm-text")}; $("nu").click();
// comanda eșuată
bt("fix").click(); window.__netOK=false; await $("da").onclick(); window.__netOK=true; rez.esuata=instantaneu(); rez.esuata.istoric=text("istoric-lista"); await actualizeaza();
// comanda aplicată
const n0=__posts.length; bt("fix").click(); await $("da").onclick(); rez.primita={mesaj:text("rezultat"),trimise:__posts.length-n0,corp:__posts[__posts.length-1]};
__st(__CAM,nou(s=>{s.mod="fix";s.mod_program=null})); await actualizeaza(); rez.aplicata=instantaneu(); rez.aplicata.istoric=text("istoric-lista"); rez.aplicata.revino=$("revino").hidden?null:text("revino");
// comanda primită, dar neaplicată
bt("max_pressure").click(); await $("da").onclick(); cerere.la-=20000; await actualizeaza(); rez.neaplicata=instantaneu();
// manual: intrarea cere confirmare, fazele obișnuite nu, cele cu risc da
bt("manual").click(); rez.manual_intrare=text("confirm-text"); await $("da").onclick(); rez.manual_corp=__posts[__posts.length-1];
__st(__CAM,nou(s=>{s.mod="manual";s.mod_program=null})); await actualizeaza(); rez.manual=instantaneu();
rez.faze={obisnuite:[...document.querySelectorAll("#faze button")].map(b=>b.textContent),risc:[...document.querySelectorAll("#faze-risc button")].map(b=>b.textContent)};
const n1=__posts.length; document.querySelector('[data-faza="1"]').click(); await new Promise(r=>setTimeout(r,10)); rez.faza_directa={trimise:__posts.length-n1,corp:__posts[__posts.length-1],confirm:$("confirm").classList.contains("vizibil")};
__st(__CAM,nou(s=>{s.mod="manual";s.mod_program=null;s.etapa="yellow";s.faza_tinta=1})); await actualizeaza(); rez.faza_trece=instantaneu();
__st(__CAM,nou(s=>{s.mod="manual";s.mod_program=null;s.faza=1;s.etapa="green";s.verde_s=3})); await actualizeaza(); rez.faza_gata=instantaneu();
document.querySelector('[data-faza="3"]').click(); rez.faza_risc={text:text("confirm-text"),confirm:$("confirm").classList.contains("vizibil")}; $("nu").click();
__st(__CAM,nou(s=>{s.mod="manual";s.mod_program=null;s.faza=1;s.etapa="green";s.verde_s=70})); await actualizeaza(); rez.verde_lung=instantaneu();
// imaginea
$("b-imagine").click(); rez.imagine={oprita:text("b-imagine"),are_src:$("cadru").hasAttribute("src"),stare:text("s-cam"),gol:vizibil($("cadru-gol"))}; await actualizeaza(); rez.imagine.tot_oprita=!$("cadru").hasAttribute("src"); $("b-imagine").click(); rez.imagine.pornita=$("cadru").hasAttribute("src");
// cele găsite la a doua evaluare
bt("fix").click(); rez.buton_da=text("da"); $("nu").click();
__st(null,__SIM); await actualizeaza(); rez.fara_camera={vechi:$("p-deb").classList.contains("vechi"),nota:text("deb-nota")};
__st(Object.assign({},__CAM,{_varsta_s:40}),__SIM); await actualizeaza(); __st(__CAM,__SIM); await actualizeaza(); rez.anunt_revenire=text("anunt");
__st(__CAM,nou(s=>{s.mod="manual";s.mod_program=null;s.etapa="yellow";s.faza_tinta=2})); await actualizeaza(); rez.faza_urmeaza=document.querySelector('[data-faza="2"]').className;
__st(__CAM,__SIM); await actualizeaza();
$("taste").checked=false; document.dispatchEvent(new KeyboardEvent("keydown",{key:"3"})); rez.taste_oprite=$("confirm").classList.contains("vizibil"); $("taste").checked=true;
// ajutorul
document.dispatchEvent(new KeyboardEvent("keydown",{key:"?"})); rez.ajutor=vizibil($("ajutor"));
// cele găsite la a doua rundă cu evaluatori
__st(__CAM,__SIM); await actualizeaza();
const stilul=(el,p)=>getComputedStyle(el,p||null), alerteCuClasa=()=>[...document.querySelectorAll(".alerta")].map(a=>({cls:a.className,text:a.textContent}));
window.__netOK=false; await actualizeaza(); const inainte=text("deb-nota"); await new Promise(r=>setTimeout(r,3000));
rez.fara_legatura={inainte,dupa:text("deb-nota"),antet:text("proaspat"),blocat:text("blocat"),faza:text("faza"),revino_blocat:$("revino").disabled}; window.__netOK=true; await actualizeaza(); rez.fara_legatura.revino_dupa=$("revino").disabled;
const retea=window.fetch, raspunde=(parte,raspuns)=>{ window.fetch=async(u,o)=>String(u).includes(parte)?raspuns:retea(u,o) };
raspunde("/api/state",{ok:false,status:500,json:async()=>({})}); await actualizeaza(); rez.eroare_500=instantaneu(); rez.eroare_500.tehnic=document.querySelector(".alerta details").textContent; window.fetch=retea; await actualizeaza();
raspunde("/api/command",{ok:false,status:400,json:async()=>({eroare:"mod necunoscut"})}); bt("fix").click(); await $("da").onclick(); window.fetch=retea; rez.refuzata=instantaneu(); rez.refuzata.istoric=text("istoric-lista"); rez.refuzata.urmarita=!!cerere;
bt("fix").click(); __st(__CAM,nou(s=>{s.mod="max_pressure";s.mod_program=null})); await actualizeaza(); rez.confirmare_depasita=instantaneu(); __st(__CAM,__SIM); await actualizeaza();
__st(__CAM,Object.assign({},__SIM,{_varsta_s:50})); await actualizeaza(); rez.simulare_veche=instantaneu();
Object.assign(rez.simulare_veche,{eticheta:$("svg-schema").getAttribute("aria-label"),opacitate:[".schema svg","#grafic","#faza"].map(q=>stilul(document.querySelector(q)).opacity),marcaj:stilul($("t-sem"),"::after").content,semne:$("schema").innerHTML}); __st(__CAM,__SIM); await actualizeaza();
__st(Object.assign({},__CAM,{conectat:false}),__SIM); await actualizeaza(); await new Promise(r=>setTimeout(r,1100));
rez.reconectare=Object.assign(instantaneu(),{antet:text("proaspat"),punct:$("p-cam").className,nesigur:$("p-deb").classList.contains("nesigur")}); __st(__CAM,__SIM); await actualizeaza();
const camera=()=>({alerte:alerteCuClasa(),punct:$("p-cam").className,cam:text("s-cam"),gol:text("cadru-gol"),nota:text("deb-nota")});
__st(Object.assign({},__CAM,{_varsta_s:700}),__SIM); await actualizeaza(); rez.camera_700=camera();
__st(Object.assign({},__CAM,{_varsta_s:200}),__SIM); await actualizeaza(); rez.camera_200_alerta=camera();
__st(__CAM,__SIM); await actualizeaza(); __st(null,__SIM); await actualizeaza(); rez.camera_lipsa=camera();
camUltimLa=0; await actualizeaza(); rez.camera_niciodata=camera();
__st(Object.assign({},__CAM,{_varsta_s:200}),Object.assign({},__SIM,{_varsta_s:50})); await actualizeaza(); rez.ambele=document.body.innerText; __st(__CAM,__SIM); await actualizeaza();
let gata; window.fetch=async(u,o)=>{ if(String(u).includes("/api/command")) await new Promise(r=>gata=r); return retea(u,o) };
bt("fix").click(); const pe_drum=$("da").onclick(); rez.se_trimite={active:[...document.querySelectorAll("[data-mod],[data-faza],#revino")].filter(b=>!b.disabled).length,istoric:text("istoric-lista")}; gata(); await pe_drum; window.fetch=retea;
rez.se_trimite.dezactivate_dupa=[...document.querySelectorAll("[data-mod]")].filter(b=>b.disabled).length;
bt("max_pressure").click(); await $("da").onclick(); rez.inlocuita=text("istoric-lista"); cerere.la-=20000; await actualizeaza();
const man=s=>{s.mod="manual";s.mod_program=null}; __st(__CAM,nou(man)); await actualizeaza();
document.querySelector('[data-faza="1"]').click(); await new Promise(r=>setTimeout(r,10)); await actualizeaza(); rez.faza_in_curs=text("rezultat");
cerere.la-=40000; await actualizeaza(); rez.faza_in_curs_40=text("rezultat"); cerere.la-=30000; await actualizeaza(); await actualizeaza();   // geamăn fără pașii publicați: termenul fix, de 65 s
rez.faza_expirata=Object.assign(instantaneu(),{istoric:text("istoric-lista"),clasa:document.querySelector('[data-faza="1"]').className});
__st(__CAM,nou(s=>{man(s);s.faza=3})); await actualizeaza(); rez.risc_3={lumini:titluri(),legenda:!$("leg-plus").hidden}; document.querySelector('[data-faza="4"]').click(); rez.risc_3.confirmare=text("confirm-text"); $("nu").click();
__st(__CAM,nou(s=>{man(s);s.faza=4})); await actualizeaza(); rez.risc_4={lumini:titluri()};
__st(__CAM,nou(man)); await actualizeaza(); rez.manual_text=document.querySelector("#manual > p.sub").textContent; rez.legenda_fara_risc=$("leg-plus").hidden;
__st(__CAM,nou(s=>{s.model_ai=false})); await actualizeaza(); rez.fara_ai_stil={opacitate:stilul(bt("ai")).opacity,culoare:stilul($("d-ai")).color}; __st(__CAM,__SIM); await actualizeaza();
await new Promise(r=>{ $("cadru").addEventListener("error",r,{once:true}); $("cadru").src="data:,nimic" }); await actualizeaza();
rez.imagine_cazuta={stare:text("s-cam"),gol:text("cadru-gol"),vizibil:vizibil($("cadru-gol")),punct:$("p-cam").className};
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
__st(__CAM,null); await actualizeaza(); rez.o_stare_lipsa={lipsa:urm()};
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
// runda a doua: nota traficului măsurat la începutul unui sfert de oră, capul tabelului pietonilor și textul rar, cerut în galbenul schimbării spre alta
cerere=null; __st(Object.assign({},__CAM,{secunde_interval:180}),__SIM); await actualizeaza(); rez.nota_devreme=text("deb-nota");
rez.pietoni_antet=[...$("t-pietoni").querySelectorAll("th")].map(x=>x.textContent); rez.titlu_ist=text("t-ist");
__st(__CAM,cuPasi({timp_sim:3400,faza:0,verde_s:44,pas:"galben",pas_ramas_s:2,faza_tinta:1,pana_la_tinta_s:4,pana_la_faza_s:[60,4,60,60,60]})); await actualizeaza(); cerere=null;
await clic(2); const t8=__ultimTs;
__st(__CAM,cuPasi({timp_sim:3401,faza:0,verde_s:44,pas:"galben",pas_ramas_s:1,faza_tinta:1,pana_la_tinta_s:3,pana_la_faza_s:[60,3,50,60,60],comanda_citita_ts:t8})); await actualizeaza();
rez.rar={rezultat:text("rezultat"),urmarita:!!cerere};
const s9=cuPasi({timp_sim:3402,faza:0,verde_s:44,pas:"rosu",pas_ramas_s:2,faza_tinta:1,pana_la_faza_s:[60,2,49,60,60],comanda_citita_ts:t8}); delete s9.pana_la_tinta_s;
__st(__CAM,s9); await actualizeaza(); rez.rar.fara_tinta_s=text("rezultat");   // un geamăn fără pana_la_tinta_s: fără secunde
// runda a treia: întâi se încheie schimbarea spre o fază cu risc; în bandă, doar numele ei scurt (întreg, sub fază)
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

# starea senzorului, în locul imaginii (GET /api/senzor, din `capturi`: o copie a lui window.__senzor), banda de sus și eticheta agentului
SENZOR = r"""
const rez={};
try{
const text=id=>$(id).textContent, vizibil=el=>!!(el.offsetWidth||el.offsetHeight||el.getClientRects().length), asteapta=ms=>new Promise(r=>setTimeout(r,ms));
const memorat=()=>{ try{ return localStorage.getItem("dispecerat.imagine") }catch(e){ return "eroare" } };
const randuri=()=>[...document.querySelectorAll("#senzor-verigi li")].map(li=>({cheie:li.dataset.cheie,stare:li.dataset.stare,punct:li.querySelector(".punct").className,
  nume:li.querySelector("b").textContent,cuvant:li.querySelector(".cuv").textContent,text:li.textContent,prag:li.querySelector(".prag").textContent,titlu:li.title}));
const panou=()=>({vizibil:vizibil($("senzor")),vechi:$("senzor").classList.contains("vechi"),eticheta:getComputedStyle($("t-senzor"),"::after").content,antet:text("senzor-antet"),
  rezumat:text("senzor-rezumat"),fisa:text("senzor-fisa"),randuri:randuri(),cereri:window.__cereriSenzor});
const raspuns=f=>{ const s=JSON.parse(JSON.stringify(__SENZOR)); f(s,k=>s.verigi.find(v=>v.cheie==k)); window.__senzor=s };   // ce răspunde serverul de acum încolo
const citeste=async()=>{ $("anunt").textContent=""; await citesteSenzorul(); return Object.assign(panou(),{anunt:text("anunt")}) };
// cu imaginea arătată, panoul e ascuns și nu se cere nimic
await actualizeaza(); await asteapta(50);
rez.inceput=Object.assign(panou(),{buton:text("b-imagine"),src:$("cadru").hasAttribute("src"),imagine:vizibil($("cadru"))});
// „Ascunde imaginea”: panoul stă în locul imaginii și se citește pe loc; focusul trece pe panou
$("b-imagine").focus(); $("b-imagine").click(); const deschidere=[text("senzor-antet"),text("senzor-rezumat")]; await asteapta(20);   // înaintea primului răspuns, apoi după el
const descriere=()=>($("senzor").getAttribute("aria-describedby")||"").split(" ").map(id=>document.getElementById(id)?document.getElementById(id).textContent:null);
rez.ascunsa=Object.assign(panou(),{buton:text("b-imagine"),imagine:vizibil($("cadru")),gol:vizibil($("cadru-gol")),src:$("cadru").hasAttribute("src"),focus:document.activeElement.id,
  memorat:memorat(),rol:$("senzor").getAttribute("role"),live:$("senzor").getAttribute("aria-live"),cam:text("s-cam"),loc:$("senzor").parentElement===$("cadru").parentElement,
  descris:$("senzor").getAttribute("aria-describedby"),descriere:descriere(),deschidere,la:Date.now()});
rez.acum=__SENZOR.ora_server*1000;   // ora răspunsului de exemplu: din ea se socotesc, în test, zilele și orele rulărilor de noapte
const c0=window.__cereriSenzor; await asteapta(10300); rez.dupa_10s=window.__cereriSenzor-c0;   // încă o citire la 10 s
// stările verigilor: cuvântul, punctul și fraza fiecăreia; un singur anunț, doar când o verigă trece în „problemă”
raspuns((s,v)=>{ Object.assign(v("camera"),{stare:"atent",fps:3.1});
  Object.assign(v("colectarea"),{stare:"problema",ultima_dovada:s.calculat_la-7300,varsta_s:7300,vehicule_urmarite:0}); Object.assign(v("colectarea").sfert,{inceput:"06:45",sfarsit:"07:00",vehicule_intrate:1,pietoni:0});
  Object.assign(v("paznicul"),{stare:"atent",in_regula:false,text:"camera: starea are 40 s"}); Object.assign(v("noaptea"),{stare:"necunoscut",eroare:"ValueError"}) });
rez.stari_1=await citeste();
raspuns((s,v)=>{ Object.assign(v("camera"),{stare:"problema",lipsa:true,ultima_dovada:null,varsta_s:null,conectat:null,fps:null});
  Object.assign(v("colectarea"),{stare:"necunoscut",ultima_dovada:null,varsta_s:null,sfert:null,vehicule_urmarite:null});
  Object.assign(v("veghea"),{stare:"problema",ultima_dovada:s.calculat_la-700,varsta_s:700,fps:2.1,pauze_5min:14,episoade_30min:5,randuri_ora:58,pauze_ora:3,
    alerta:{ora:s.calculat_la-750,semne:["rata mică: 2.1 cadre/s (mediana ultimelor 3 min)","pauze: 14 pauze de peste 2.5 s între cadre în ultimele 5 min"],dupa_ultimul_rand:true}});
  Object.assign(v("paznicul"),{stare:"problema",ultima_dovada:s.calculat_la-7300,varsta_s:7300});
  v("noaptea").stare="problema"; Object.assign(v("noaptea").lanturi[1],{stare:"lipsa",zi:null,rezultat:null,pornit:null,incheiat_la:null,pasi:null,coduri_nenule:null}) });
rez.stari_2=await citeste();
raspuns((s,v)=>{ Object.assign(v("camera"),{stare:"necunoscut",conectat:null,fps:null});
  Object.assign(v("colectarea"),{stare:"atent",ultima_dovada:s.calculat_la-1500,varsta_s:1500});
  Object.assign(v("veghea"),{stare:"necunoscut",ultima_dovada:null,varsta_s:null,ultimul_rand:null,fps:null,pauze_5min:null,episoade_30min:null,randuri_ora:null,pauze_ora:null});
  Object.assign(v("paznicul"),{stare:"necunoscut",ultima_dovada:null,varsta_s:null,in_regula:null,text:null});
  const [a,b]=v("noaptea").lanturi; v("noaptea").stare="atent"; Object.assign(a,{stare:"in_curs",incheiat_la:null}); Object.assign(b,{stare:"neinceput",pornit:null,incheiat_la:null}) });
rez.stari_3=await citeste();
raspuns((s,v)=>{ const [a,b]=v("noaptea").lanturi; v("noaptea").stare="problema"; Object.assign(a,{stare:"esuat",rezultat:"oprit: scenarii_zi",coduri_nenule:2}); b.stare="necitibil";
  v("veghea").stare="atent"; v("veghea").alerta={ora:s.calculat_la-60,semne:"nu e o listă",dupa_ultimul_rand:true}; s.fisa.publica=false });   // veghea, oprită pe o alertă de acum un minut
rez.stari_4=await citeste(); rez.stari_4_din_nou=await citeste();   // același răspuns: niciun anunț nou
raspuns(s=>{ s.fisa=null }); rez.fara_fisa=await citeste();
raspuns(s=>{ Object.assign(s.fisa,{caderi_sursa:2,caderi_neprevazute:1}) }); rez.fisa_caderi=await citeste();   // o fișă din 10.11 încoace
raspuns(s=>{ s.fisa.caderi_sursa=0 }); rez.fisa_fara_caderi=await citeste();
raspuns((s,v)=>{ v("veghea").alerta={ora:s.calculat_la-60,semne:["rata mică: jurnal …"]} }); rez.semn_taiat=await citeste();   // un semn tăiat la o cale: fără „….”
raspuns(()=>{}); rez.din_nou_ok=await citeste();
// valorile vechi: o citire reușită, dar de acum 30 s
senzorLa-=30000; afiseazaSenzorul(); rez.veche_30s=panou(); senzorLa=Date.now(); afiseazaSenzorul();
// cererea nu ajunge la server, apoi serverul răspunde cu 500, apoi cu un răspuns fără verigi: rămân valorile de până atunci, arătate ca vechi
const retea=window.fetch;
window.fetch=async(u,o)=>{ if(String(u).includes("/api/senzor")){ window.__cereriSenzor++; throw new TypeError("Failed to fetch") } return retea(u,o) };
rez.eroare_retea=await citeste(); window.fetch=retea;
window.__senzorOK=false; rez.eroare_500=await citeste(); window.__senzorOK=true;
window.__senzor={verigi:"nimic"}; rez.forma=await citeste();
window.fetch=async(u,o)=>{ if(String(u).includes("/api/senzor")){ window.__cereriSenzor++; return {ok:true,status:200,json:async()=>{ throw new SyntaxError("Unexpected token '<'") }} } return retea(u,o) };
rez.json_stricat=await citeste(); window.fetch=retea;   // un corp care nu e JSON: a ajuns la server, dar nu are forma așteptată
raspuns(()=>{}); rez.revenit=await citeste();
// fără nicio valoare citită până atunci
senzor=null; window.__senzorOK=false; rez.fara_valori=await citeste(); window.__senzorOK=true; await citesteSenzorul();
// fără legătură cu calculatorul dispeceratului: ca alerta de sus; la revenire, starea senzorului se citește pe loc
window.__netOK=false; await actualizeaza();
rez.fara_legatura=Object.assign(panou(),{cazut:ora(cazutLa),alerta:[...document.querySelectorAll(".alerta")].map(a=>a.textContent).join(" | ")});
const c1=window.__cereriSenzor; window.__netOK=true; await actualizeaza(); await asteapta(20); rez.legatura_revenita=Object.assign(panou(),{cereri_noi:window.__cereriSenzor-c1});
// un răspuns mai vechi, sosit după unul mai nou, se ignoră
let tine=false; const eliberari=[];
window.fetch=async(u,o)=>{ if(!tine||!String(u).includes("/api/senzor")) return retea(u,o); tine=false; window.__cereriSenzor++;
  const copie=JSON.parse(JSON.stringify(window.__senzor)); await new Promise(r=>eliberari.push(r)); return {ok:true,status:200,json:async()=>copie} };
raspuns((s,v)=>{ v("veghea").stare="problema" }); tine=true; $("anunt").textContent=""; const lenta=citesteSenzorul();
raspuns(()=>{}); await citesteSenzorul(); eliberari.shift()(); await lenta;
rez.tarziu=Object.assign(panou(),{anunt:text("anunt")});
// „Arată imaginea”, cu o cerere încă pe drum: răspunsul ei nu mai schimbă nimic, iar citirile se opresc
raspuns((s,v)=>{ v("camera").stare="problema" }); tine=true; const pe_drum=citesteSenzorul();
$("b-imagine").click(); eliberari.shift()(); await pe_drum; await asteapta(20); window.fetch=retea;
rez.aratata={vizibil:vizibil($("senzor")),buton:text("b-imagine"),focus:document.activeElement.id,memorat:memorat(),src:$("cadru").hasAttribute("src"),imagine:vizibil($("cadru")),
  camera:stariSenzor.camera,anunt:text("anunt"),cam:text("s-cam")};
const c2=window.__cereriSenzor; await asteapta(10500); rez.dupa_aratare=window.__cereriSenzor-c2;
// pornirea: ?imagine=0 sau 1 din adresă, altfel alegerea ținută minte; un depozit care aruncă nu oprește pagina
const dep=x=>({getItem:k=>k=="dispecerat.imagine"?x:null}), blocat={getItem:()=>{ throw new DOMException("blocat","SecurityError") }};
rez.la_pornire=[["?imagine=0",dep(null)],["?imagine=1",dep("0")],["",dep("0")],["",dep("1")],["",null],["",blocat],["?imagine=x",dep("0")],["?a=1&imagine=0",dep("1")],["",dep(null)]]
  .map(([c,d])=>imagineLaPornire(c,d));
// vechimea spusă în cuvinte, cu granițele serverului: colectarea și paznicul de urmărit peste prag, veghea de la prag
rez.tacere=[[1020,1020,false],[1020.1,1020,false],[179.9,180,true],[180,180,true],[3720,3720,false],[3720.5,3720,false],[null,180,true]]
  .map(([a,p,e])=>tacere({varsta_s:a,prag_s:p},e,"Nimic nou"));
// banda de sus, cu o comandă aplicată (deci și „Reveniți la …”)
__st(__CAM,Object.assign(JSON.parse(JSON.stringify(__SIM)),{mod:"fix",mod_program:null})); await actualizeaza(); await asteapta(100);
const banda=$("banda"), sb=getComputedStyle(banda), col=document.querySelector(".col.comanda"), r=el=>el.getBoundingClientRect();
rez.banda={parinte:banda.parentElement.tagName,dupa_alerte:!!($("alerte").compareDocumentPosition(banda)&Node.DOCUMENT_POSITION_FOLLOWING),urmatorul:banda.nextElementSibling.tagName,
  are:["cine-acum","rezultat","revino"].map(id=>$(id).parentElement===banda),pozitie:sb.position,sus:sb.top,z:sb.zIndex,fundal:sb.backgroundColor,fundal_pagina:getComputedStyle(document.body).backgroundColor,
  rol:$("rezultat").getAttribute("role"),revino:$("revino").hidden?null:text("revino"),rezultat:text("rezultat"),cine:text("cine-acum"),latime:innerWidth,inaltime:banda.offsetHeight,
  col_pozitie:getComputedStyle(col).position,col_sus:getComputedStyle(col).top};
const spatiu=document.createElement("div"); spatiu.style.height="4000px"; document.body.appendChild(spatiu); window.scrollTo(0,300); await asteapta(50);
const inEcran=el=>r(el).top>=0&&r(el).bottom<=innerHeight;
Object.assign(rez.banda,{derulat:scrollY,sus_derulat:r(banda).top,rezultat_in_ecran:inEcran($("rezultat")),revino_in_ecran:inEcran($("revino")),cine_in_ecran:inEcran($("cine-acum")),
  col_sus_derulat:r(col).top,banda_jos:r(banda).bottom});
spatiu.remove(); window.scrollTo(0,0);
// agentul IA: antrenat pe simularea veche
rez.agent={d_ai:text("d-ai"),moduri:MODURI.ai.text}; cere("ai"); rez.agent.confirmare=text("confirm-text"); $("nu").click();
rez.ajutor=$("ajutor").textContent;
// frazele unei singure verigi, dintr-o copie a răspunsului de exemplu, schimbată doar cât trebuie
const rand=(k,f)=>{ const s=JSON.parse(JSON.stringify(__SENZOR)), v=s.verigi.find(x=>x.cheie==k); f(v,s); const li=document.createElement("li"); puneRand(li,randVeriga(v));
  return {text:li.textContent,prag:li.querySelector(".prag").textContent,cuvant:li.querySelector(".cuv").textContent,titlu:li.title} };
const lant=(i,x)=>rand("noaptea",v=>Object.assign(v.lanturi[i],x));
rez.alerte={oprita:rand("veghea",v=>{ v.alerta={ora:v.ultima_dovada+20,semne:["rata mică: 3.2 cadre/s (mediana ultimelor 3 min)"],dupa_ultimul_rand:true} }),
  trecuta:rand("veghea",v=>{ v.alerta={ora:v.ultima_dovada-7200,semne:["proces: run_vision nu mai rulează"],dupa_ultimul_rand:false} }),
  fara_semne:rand("veghea",v=>{ v.alerta={ora:v.ultima_dovada,semne:[],dupa_ultimul_rand:true} }),   // fișierul alertei, prins la jumătatea scrierii
  semne_null:rand("veghea",v=>{ v.alerta={ora:v.ultima_dovada-7200,semne:null,dupa_ultimul_rand:false} }),
  fara_rand:rand("veghea",v=>{ Object.assign(v,{ultimul_rand:null,fps:null,ultima_dovada:null,varsta_s:null,alerta:{ora:__SENZOR.calculat_la-30,semne:["proces: run_vision nu mai rulează"],dupa_ultimul_rand:true}}) })};
rez.cadre=[3.47,0,0.5,1.02,3.5].map(fps=>({camera:rand("camera",v=>{ v.fps=fps }).text,veghea:rand("veghea",v=>{ v.fps=fps }).text}));
rez.csv_vechi=rand("veghea",v=>{ v.pauze_5min=null; v.pauze_ora=null });   // un CSV al vegherii mai vechi, fără pauze
rez.csv_foarte_vechi=rand("veghea",v=>{ v.pauze_5min=null; v.episoade_30min=null; v.pauze_ora=null });   // nici pauze, nici reconectări
rez.eroare=rand("noaptea",v=>{ Object.assign(v,{stare:"necunoscut",eroare:"KeyError",ultima_dovada:null,varsta_s:null}) });
const ieri=new Date(Date.now()-864e5), z2=n=>String(n).padStart(2,"0"); ieri.setHours(11,28,43,0); rez.ieri=ziua(ieri.getTime());
rez.note={repornire:rand("paznicul",v=>{ Object.assign(v,{in_regula:true,text:"repornirea ține de 600 s: încercările se numără de la capăt"}) }),
  repornire_veche:rand("paznicul",v=>{ Object.assign(v,{stare:"atent",in_regula:true,text:"repornirea ține de 600 s: încercările se numără de la capăt",varsta_s:4000}) }),
  alta:rand("paznicul",v=>{ Object.assign(v,{stare:"atent",in_regula:false,text:`jurnalul zilei crește: prima traiectorie nouă la ${ieri.getFullYear()}-${z2(ieri.getMonth()+1)}-${z2(ieri.getDate())}T11:28:43`}) })};
rez.la_noapte=Date.now();   // ziua în care se scriu rândurile de mai jos: scenariul poate trece de miezul nopții
rez.noapte={fluxul:lant(0,{stare:"in_curs",asteapta:"fluxul",incheiat_la:null,rezultat:null,pasi:null,coduri_nenule:null}),
  lant:lant(1,{stare:"neinceput",asteapta:"lant",pornit:null,incheiat_la:null,rezultat:null,pasi:null,coduri_nenule:null}),
  pornire:lant(1,{stare:"neinceput",asteapta:"pornire",pornit:null,incheiat_la:null,rezultat:null,pasi:null,coduri_nenule:null}),   // lanțul vechi s-a încheiat după 03:30
  atentie:lant(0,{atentie:"jurnalul are membri stricați",coduri_nenule:1}), atentie_generala:lant(0,{atentie:"un pas a avut o atenționare",coduri_nenule:1}),
  lunga:lant(0,{stare:"in_curs",prea_lunga:true,incheiat_la:null}), esecuri:lant(0,{stare:"esuat",rezultat:"cu_esecuri: rulare_zi",coduri_nenule:1})};
rez.durate=[75,89,90,120,3599,3600,3629,3630,7170,7199,7200,7320].map(durata);
rez.durate_jos=[0.4,59.99,89.6,3659.9,7199.9,-3].map(durata);   // și secundele cu zecimale se rotunjesc în jos
// runda a doua: sfertul de oră în patru forme; rata camerei doar când explică starea; fără câmpul legăturii; fără dosarele prelucrării de noapte
rez.colectare=[[1046,714],[0,0],[0,5],[1,0]].map(([a,b])=>rand("colectarea",v=>{ Object.assign(v.sfert,{inceput:"12:15",sfarsit:"12:30",vehicule_intrate:a,pietoni:b}) }));
rez.camera_rata=[{conectat:true,fps:5.96},{conectat:false,fps:5.9,stare:"atent"},{conectat:false,fps:0,stare:"atent"},{conectat:false,fps:null,stare:"atent"},{conectat:true,fps:3.1,stare:"atent"}].map(x=>rand("camera",v=>Object.assign(v,x)));
rez.camera_nule=[{conectat:null},{conectat:null,fps:3.1,stare:"atent"},{conectat:null,fps:0,stare:"atent"},{conectat:"da",fps:null}].map(x=>rand("camera",v=>Object.assign(v,x)));
rez.fara_dosare=rand("noaptea",v=>{ Object.assign(v,{stare:"necunoscut",fara_dosare:true,ultima_dovada:null,varsta_s:null});
  v.lanturi.forEach(l=>Object.assign(l,{stare:"lipsa",zi:null,rezultat:null,pornit:null,incheiat_la:null,pasi:null,coduri_nenule:null})) });
rez.praguri=[15,600,900,1020,3600,3720,7200].map(pragT);
rez.urmariti=[];   // rândul camerei de sub imagine: urmărirea ține și vehiculele, și pietonii
for(const n of [53,19,1,0]){ __st(Object.assign({},__CAM,{vehicule_urmarite:n}),__SIM); await actualizeaza(); rez.urmariti.push(text("s-urm")) }
// nume din prototip, date imposibile și verigi necunoscute, cu panoul din nou în locul imaginii: nimic nu aruncă și nu ajunge pe ecran „undefined”, „NaN” sau cod
$("b-imagine").click(); await asteapta(20);
raspuns((s,v)=>{ v("camera").stare="constructor"; v("colectarea").sfert.zi="2026-13-45"; v("veghea").prag_pauze=0; v("paznicul").stare="__proto__";
  const [a,b]=v("noaptea").lanturi; Object.assign(a,{cheie:"constructor",stare:"in_curs",pornit:"2026-13-45T25:61:00"}); Object.assign(b,{stare:"toString",urmatoarea:"2026-13-45T00:00:00"});
  s.verigi.push({stare:"problema"},{cheie:"constructor",stare:"toString"}); s.fisa.inceput="2026-13-45T00:00:00" });
rez.prototip={aruncat:null};
try{ await citesteSenzorul(); deseneaza() }catch(e){ rez.prototip.aruncat=String(e&&e.stack||e) }
Object.assign(rez.prototip,panou(),{tot:$("senzor").innerText});
raspuns(()=>{}); await citesteSenzorul();
}catch(e){ rez.__eroare=String(e&&e.stack||e) }   // o eroare ajunge în rezultat, cu locul ei, iar ruleaza_pagina o arată
const pre=document.createElement("pre"); pre.id="rez"; pre.textContent=JSON.stringify(rez); document.body.appendChild(pre);
"""

# pornirea paginii, în cinci deschideri cu același profil (a cincea, starea „senzor” din capturi): înaintea paginii, un observator numără orice `src` pus pe imagine
SURSE = r"""
window.__surse=0; window.__obs=new MutationObserver(l=>{ window.__surse+=l.length }); window.__obs.observe(document.getElementById("cadru"),{attributes:true,attributeFilter:["src"]});
"""
PORNIRE = r"""
const rez={};
try{
const vizibil=el=>!!(el.offsetWidth||el.offsetHeight||el.getClientRects().length), asteapta=ms=>new Promise(r=>setTimeout(r,ms));
const memorat=()=>{ try{ return localStorage.getItem("dispecerat.imagine") }catch(e){ return "eroare" } };
const stare=()=>({ascunsa:imagineOprita,panou:vizibil($("senzor")),imagine:vizibil($("cadru")),src:$("cadru").hasAttribute("src"),surse:window.__surse+window.__obs.takeRecords().length,
  cereri:window.__cereriSenzor,randuri:document.querySelectorAll("#senzor-verigi li").length,buton:$("b-imagine").textContent,memorat:memorat(),cautare:location.search});
await asteapta(50); rez.pornire=stare();
%DUPA%
}catch(e){ rez.__eroare=String(e&&e.stack||e) }   // o eroare ajunge în rezultat, cu locul ei, iar ruleaza_pagina o arată
const pre=document.createElement("pre"); pre.id="rez"; pre.textContent=JSON.stringify(rez); document.body.appendChild(pre);
"""

# așezarea pe ecranul unui laptop, 1366×641 (în ramă): panoul senzorului sub bandă, lista rând cu rând, coloana din stânga în comanda
# manuală, banda în timpul unei comenzi urmărite și „Reveniți la …” după o reîncărcare
ASEZARE = r"""
const rez={};
try{
const asteapta=ms=>new Promise(r=>setTimeout(r,ms)), r=el=>el.getBoundingClientRect(), text=id=>$(id).textContent, banda=$("banda"), col=document.querySelector(".col.comanda");
const nou=f=>{ const s=JSON.parse(JSON.stringify(__SIM)); f(s); return s };
const cuPasi=o=>nou(s=>{ Object.assign(s,{mod:"manual",mod_program:null,pas:"verde",pas_ramas_s:null,faza_tinta:0,pana_la_tinta_s:0,verde_min_s:35,verde_max_s:90,cadenta_s:5,citire_peste_s:0,
  pana_la_faza_s:[0,50,44,50,50],durate_s:{galben:3,rosu:2,degajare:6},comanda_citita_ts:1000},o); s.etapa={verde:"green",degajare:"green",galben:"yellow",rosu:"red"}[s.pas] });
await actualizeaza(); await asteapta(50); rez.ecran=[innerWidth,innerHeight];
// panoul, cu imaginea ascunsă și banda pe un rând (nicio comandă încă): de la titlu la linia fișei, încape sub bandă
$("b-imagine").click(); await asteapta(50); window.scrollTo(0,0); await asteapta(20);
const p=$("senzor"), randuri=()=>[...document.querySelectorAll("#senzor-verigi li")];
rez.panou={vizibil:!p.hidden,randuri:randuri().length,rezumat:text("senzor-rezumat"),h:r(p).height,banda:banda.offsetHeight,rand:parseFloat(getComputedStyle($("cine-acum")).lineHeight),
  rezultat:text("rezultat"),vh:innerHeight};
window.scrollTo(0,Math.round(r(p).top+scrollY-banda.offsetHeight-8)); await asteapta(20);   // derulat cât să înceapă chiar sub bandă
Object.assign(rez.panou,{sus:r(p).top,jos:r(p).bottom,fisa_jos:r($("senzor-fisa")).bottom,banda_jos:r(banda).bottom});
window.scrollTo(0,0); await asteapta(20);
// o citire nouă în care s-a schimbat doar camera rescrie doar rândul ei; celelalte rânduri rămân aceleași elemente (cititorul de ecran, o selecție)
const li0=randuri(), text0=li0.map(li=>li.textContent);
const s2=JSON.parse(JSON.stringify(window.__senzor)); s2.calculat_la+=10; s2.verigi[0].ultima_dovada+=10; window.__senzor=s2; await citesteSenzorul();
const li1=randuri();
rez.rand_cu_rand={aceleasi:li0.map((li,i)=>li===li1[i]),legate:li0.map(li=>li.isConnected),schimbate:li1.map((li,i)=>li.textContent!==text0[i]),chei:li1.map(li=>li.dataset.cheie)};
const s3=JSON.parse(JSON.stringify(s2)); s3.verigi.push({cheie:"alta",stare:"ok"}); window.__senzor=s3; await citesteSenzorul();   // altă listă de verigi: lista se refață
rez.rand_cu_rand.refacuta={randuri:randuri().length,aceleasi:randuri().filter((li,i)=>li===li1[i]).length};
window.__senzor=JSON.parse(JSON.stringify(s2)); await citesteSenzorul();
// comanda manuală: coloana din stânga, cu butoanele fazelor, e mai înaltă decât locul de sub bandă, deci se derulează cu pagina
__st(__CAM,nou(s=>{s.mod="manual";s.mod_program=null})); await actualizeaza(); await asteapta(30); window.scrollTo(0,0); await asteapta(20);
const fz=$("faze"), c0=r(col).top;
rez.coloana={lunga:col.classList.contains("lunga"),pozitie:getComputedStyle(col).position,h:col.offsetHeight,loc:innerHeight-banda.offsetHeight-16,butoane:fz.querySelectorAll("button").length,
  jos0:r(fz).bottom,vh:innerHeight};
const y=Math.ceil(r(fz).bottom-innerHeight+16); window.scrollTo(0,y); await asteapta(20);
Object.assign(rez.coloana,{y,derulat:scrollY,mutata:c0-r(col).top,faze_sus:r(fz).top,faze_jos:r(fz).bottom,banda_jos:r(banda).bottom});
window.scrollTo(0,0); await asteapta(20);
// comanda urmărită pas cu pas, cu pagina sus: banda crește o dată, la clic, apoi nu mai sare
const m=[], masura=et=>{ window.scrollTo(0,0); m.push([et,banda.offsetHeight,Math.round(r(document.querySelector("main")).top),text("rezultat")]) };
masura("inainte");
__st(__CAM,cuPasi({timp_sim:500,verde_s:20})); await actualizeaza(); cerere=null;
document.querySelector('[data-faza="1"]').click(); masura("se_trimite"); await asteapta(20); masura("primita"); const ts=__ultimTs;
for(const [o,e] of [[{timp_sim:501,verde_s:21,citire_peste_s:4,pana_la_faza_s:[0,29,23,29,29]},"citit"],[{timp_sim:516,verde_s:36,citire_peste_s:4,pana_la_faza_s:[0,14,8,14,14]},"decizie"],
  [{timp_sim:520,verde_s:40,pas:"degajare",pas_ramas_s:5,faza_tinta:1,pana_la_tinta_s:10,pana_la_faza_s:[60,10,60,60,60]},"degajare"],
  [{timp_sim:526,verde_s:46,pas:"galben",pas_ramas_s:2,faza_tinta:1,pana_la_tinta_s:4,pana_la_faza_s:[60,4,60,60,60]},"galben"],
  [{timp_sim:529,verde_s:46,pas:"rosu",pas_ramas_s:1,faza_tinta:1,pana_la_tinta_s:1,pana_la_faza_s:[60,1,60,60,60]},"rosu"],
  [{timp_sim:531,faza:1,verde_s:0,verde_min_s:10,pana_la_faza_s:[25,0,19,25,25]},"aplicat"]]){ __st(__CAM,cuPasi(Object.assign({comanda_citita_ts:ts},o))); await actualizeaza(); masura(e) }
rez.pasi=m;
// după o reîncărcare: „Reveniți la …” doar pentru comenzile date de când rulează simularea de acum (aici, de 500 s) sau, fără timp_sim, din ultima jumătate de oră
const reincarca=async(o,comenzi)=>{ cerere=null; istoric.length=0; refacut=false; modAnterior=null; modVazut=null; const t=Date.now()/1000;
  __st(__CAM,nou(s=>Object.assign(s,o)),{comenzi:comenzi.map(([mod,varsta])=>Object.assign({mod,timestamp:t-varsta},mod=="manual"?{faza:0}:{})),ora_server:t}); await actualizeaza();
  return {revino:$("revino").hidden?null:text("revino"),istoric:document.querySelectorAll("#istoric-lista li").length} };
rez.revino={ieri:await reincarca({timp_sim:500},[["manual",86460],["program",86430]]),acum_60s:await reincarca({timp_sim:500},[["manual",60],["program",30]]),
  inaintea_simularii:await reincarca({timp_sim:500},[["manual",600],["program",30]]),fara_timp_ieri:await reincarca({timp_sim:null},[["manual",86460],["program",86430]]),
  fara_timp_10min:await reincarca({timp_sim:null},[["manual",600],["program",30]])};
}catch(e){ rez.__eroare=String(e&&e.stack||e) }   // o eroare ajunge în rezultat, cu locul ei, iar ruleaza_pagina o arată
const pre=document.createElement("pre"); pre.id="rez"; pre.textContent=JSON.stringify(rez); document.body.appendChild(pre);
"""

# un ecran îngust, 700×900 (în ramă): banda rămâne sus, strânsă; după o comandă de la butoane, rezultatul și „Reveniți la …” se văd
INGUST = r"""
const rez={};
try{
const asteapta=ms=>new Promise(r=>setTimeout(r,ms)), r=el=>el.getBoundingClientRect(), text=id=>$(id).textContent, banda=$("banda"), bt=m=>document.querySelector(`[data-mod=${m}]`);
const inEcran=el=>{ const b=r(el); return b.height>0&&b.top>=0&&b.bottom<=innerHeight }, nou=f=>{ const s=JSON.parse(JSON.stringify(__SIM)); f(s); return s };
await actualizeaza(); await asteapta(50);
rez.inainte={ecran:[innerWidth,innerHeight],pozitie:getComputedStyle(banda).position,inaltime:banda.offsetHeight,cine:getComputedStyle($("cine-acum")).display};
bt("fix").scrollIntoView({block:"center"}); await asteapta(20); const y0=scrollY;
bt("fix").focus(); bt("fix").click(); await asteapta(20); await $("da").onclick(); await asteapta(20);
rez.trimisa={y0,rezultat:text("rezultat"),in_ecran:inEcran($("rezultat")),buton_in_ecran:inEcran(bt("fix")),pozitie:getComputedStyle(banda).position,banda_sus:r(banda).top};
__st(__CAM,nou(s=>{s.mod="fix";s.mod_program=null})); await actualizeaza(); await asteapta(30);
rez.aplicata={rezultat:text("rezultat"),in_ecran:inEcran($("rezultat")),revino:$("revino").hidden?null:text("revino"),revino_in_ecran:inEcran($("revino")),
  banda_sus:r(banda).top,buton_in_ecran:inEcran(bt("fix")),buton_sub_banda:r(bt("fix")).top>=r(banda).bottom};
rez.ajutor=[...$("ajutor").querySelectorAll("li")].map(li=>li.textContent).find(t=>t.includes("banda de sus"))||null;
}catch(e){ rez.__eroare=String(e&&e.stack||e) }   // o eroare ajunge în rezultat, cu locul ei, iar ruleaza_pagina o arată
const pre=document.createElement("pre"); pre.id="rez"; pre.textContent=JSON.stringify(rez); document.body.appendChild(pre);
"""

# un ecran mai înalt, 1536×1030 (în ramă): coloana comenzii manuale încape sub bandă și stă lipită sub ea; deschisă, lista fazelor
# cu risc o face prea înaltă, iar coloana se derulează cu pagina. Aici, în Chrome fără fereastră, observatorul de mărime nu se
# declanșează, deci clasa o pune desenarea de la fiecare secundă: se așteaptă 1,1 s (în pagina adevărată, observatorul o pune îndată)
INALT = r"""
const rez={};
try{
const col=document.querySelector(".col.comanda"), d=document.querySelector(".manual details"), asteapta=ms=>new Promise(r=>setTimeout(r,ms));
const stare=()=>({h:col.offsetHeight,loc:innerHeight-$("banda").offsetHeight-16,lunga:col.classList.contains("lunga"),pozitie:getComputedStyle(col).position});
const m=JSON.parse(JSON.stringify(__SIM)); m.mod="manual"; m.mod_program=null; __st(__CAM,m); await actualizeaza();
await asteapta(50); rez.ecran=[innerWidth,innerHeight]; rez.inchisa=stare();
d.open=true; await asteapta(1100); rez.deschisa=stare();
d.open=false; await asteapta(1100); rez.inchisa_iar=stare();
}catch(e){ rez.__eroare=String(e&&e.stack||e) }   // o eroare ajunge în rezultat, cu locul ei, iar ruleaza_pagina o arată
const pre=document.createElement("pre"); pre.id="rez"; pre.textContent=JSON.stringify(rez); document.body.appendChild(pre);
"""

# ecranele de laptop (în ramă): ciclul obișnuit al semaforului, în planul observat și în comanda manuală, cu imaginea ascunsă; la fiecare pas,
# coloana din stânga (lipită sau desprinsă); apoi panoul senzorului, sub bandă, și textul rar din bandă
CICLU = r"""
const rez={};
try{
const asteapta=ms=>new Promise(r=>setTimeout(r,ms)), col=document.querySelector(".col.comanda"), banda=$("banda"), r=el=>el.getBoundingClientRect();
const nou=f=>{ const s=JSON.parse(JSON.stringify(__SIM)); f(s); return s };
const cuPasi=o=>nou(s=>{ Object.assign(s,{mod:"manual",mod_program:null,pas:"verde",pas_ramas_s:null,faza:1,faza_tinta:1,pana_la_tinta_s:0,verde_min_s:35,verde_max_s:90,cadenta_s:5,citire_peste_s:0,
  pana_la_faza_s:[0,50,44,50,50],durate_s:{galben:3,rosu:2,degajare:6},comanda_citita_ts:1000,debit_echilibrat_veh_h:1854,varsta_debite_s:1},o);   // debitul, ca geamănul în timp real (live_twin)
  s.etapa={verde:"green",degajare:"green",galben:"yellow",rosu:"red"}[s.pas] });
await actualizeaza(); await asteapta(50); rez.ecran=[innerWidth,innerHeight];
if(!imagineOprita) $("b-imagine").click(); await asteapta(50);
window.scrollTo(0,Math.round(r($("senzor")).top+scrollY-banda.offsetHeight-8)); await asteapta(20);   // panoul, derulat chiar sub bandă
rez.panou={h:r($("senzor")).height,loc:innerHeight-banda.offsetHeight-8,jos:r($("senzor")).bottom,vh:innerHeight,rezumat:$("senzor-rezumat").textContent};
window.scrollTo(0,0); await asteapta(20);
const PASI=[["verde",{timp_sim:701,verde_s:23}],["degajare",{timp_sim:750,verde_s:47,pas:"degajare",pas_ramas_s:5,faza_tinta:0}],
  ["galben",{timp_sim:756,verde_s:47,pas:"galben",pas_ramas_s:2,faza_tinta:0}],["rosu",{timp_sim:759,verde_s:47,pas:"rosu",pas_ramas_s:1,faza_tinta:0}],
  ["verde_nou",{timp_sim:761,verde_s:1,faza:0,faza_tinta:0}],["verde_70",{timp_sim:830,verde_s:70,faza:0,faza_tinta:0}],
  ["degajare_spre_1",{timp_sim:852,verde_s:72,faza:0,pas:"degajare",pas_ramas_s:6}],["galben_spre_1",{timp_sim:858,verde_s:72,faza:0,pas:"galben",pas_ramas_s:3}],
  ["rosu_spre_1",{timp_sim:861,verde_s:72,faza:0,pas:"rosu",pas_ramas_s:2}],["verde_1",{timp_sim:863,verde_s:1}]];
const ciclu=async program=>{ const out=[]; for(const [pas,o] of PASI){ const s=cuPasi(o); if(program) Object.assign(s,{mod:"program",mod_program:"plan_observat"});
  __st(__CAM,s); await actualizeaza();
  out.push({pas,lunga:col.classList.contains("lunga"),pozitie:getComputedStyle(col).position,h:col.offsetHeight,loc:innerHeight-banda.offsetHeight-16,det:$("faza-det").textContent}) }
  return out };
rez.program=await ciclu(true); rez.manual=await ciclu(false); rez.program_iar=await ciclu(true);
// textul rar, cerut în galbenul schimbării spre Dacia, în comanda manuală venită din planul observat (deci și cu „Reveniți la …” în bandă)
cerere=null; __st(__CAM,cuPasi({timp_sim:900,faza:0,verde_s:44,pas:"galben",pas_ramas_s:2,faza_tinta:1,pana_la_tinta_s:4,pana_la_faza_s:[60,4,60,60,60]})); await actualizeaza(); cerere=null;
document.querySelector('[data-faza="2"]').click(); await asteapta(20); const t=__ultimTs;
__st(__CAM,cuPasi({timp_sim:901,faza:0,verde_s:44,pas:"galben",pas_ramas_s:1,faza_tinta:1,pana_la_tinta_s:3,pana_la_faza_s:[60,3,50,60,60],comanda_citita_ts:t})); await actualizeaza();
const g=document.createRange(); g.selectNodeContents($("rezultat"));
rez.rar={text:$("rezultat").textContent,linii:new Set([...g.getClientRects()].map(x=>Math.round(x.top))).size,revino:!$("revino").hidden,banda:banda.offsetHeight};
}catch(e){ rez.__eroare=String(e&&e.stack||e) }   // o eroare ajunge în rezultat, cu locul ei, iar ruleaza_pagina o arată
const pre=document.createElement("pre"); pre.id="rez"; pre.textContent=JSON.stringify(rez); document.body.appendChild(pre);
"""

# un telefon și un ecran îngust (în ramă): butonul „Plan de referință”, apăsat la 20 px de marginea de sus, cu banda goală, apoi „Confirm”; banda
# crește la „Cerere primită” și la „Aplicat”. Apoi martorii: același buton, derulat de cititor departe în jos și chiar sub bandă, când banda crește din nou
ACOPERIT = r"""
const rez={};
try{
const asteapta=ms=>new Promise(r=>setTimeout(r,ms)), r=el=>el.getBoundingClientRect(), banda=$("banda"), bt=document.querySelector('[data-mod="fix"]');
const nou=f=>{ const s=JSON.parse(JSON.stringify(__SIM)); f(s); return s }, zec=x=>Math.round(x*10)/10;
const stare=()=>({banda:banda.offsetHeight,sus:zec(r(bt).top),acoperit:Math.max(0,zec(r(banda).bottom-r(bt).top)),in_ecran:r(bt).top>=0&&r(bt).bottom<=innerHeight,
  focus:document.activeElement===bt,y:Math.round(scrollY),rezultat:$("rezultat").textContent});
const LUNG="Un text lung, pe mai multe rânduri, ca banda să crească din nou. ".repeat(5);
await actualizeaza(); await asteapta(50); rez.ecran=[innerWidth,innerHeight];
window.scrollBy(0,r(bt).top-20); await asteapta(20); rez.inainte=stare();
bt.focus(); bt.click(); await asteapta(20); rez.confirmare={deschisa:$("confirm").classList.contains("vizibil")};
if(r($("da")).bottom>innerHeight) $("da").scrollIntoView({block:"nearest"});
await $("da").onclick(); await asteapta(1100);   // fără observatorul de mărime (Chrome fără fereastră), banda se măsoară la desenarea de la fiecare secundă
rez.trimisa=stare();
__st(__CAM,nou(s=>{s.mod="fix";s.mod_program=null})); await actualizeaza(); await asteapta(30);
rez.aplicata=Object.assign(stare(),{revino:!$("revino").hidden});
window.scrollBy(0,700); await asteapta(20); const a=stare(); rezultat(LUNG); await asteapta(1100); rez.departe={inainte:a,dupa:stare()};
rezultat(""); await asteapta(1100);
window.scrollBy(0,r(bt).top-r(banda).bottom+10); await asteapta(20); const b=stare(); rezultat(LUNG); await asteapta(1100); rez.sub_banda={inainte:b,dupa:stare()};
}catch(e){ rez.__eroare=String(e&&e.stack||e) }   // o eroare ajunge în rezultat, cu locul ei, iar ruleaza_pagina o arată
const pre=document.createElement("pre"); pre.id="rez"; pre.textContent=JSON.stringify(rez); document.body.appendChild(pre);
"""

# fereastra mărită a lui Chrome pe laptopul prezentării, 1536×730 și 1536×700 (în ramă), cu imaginea ascunsă: drumul din demonstrație, fără nicio
# derulare făcută de scenariu (pagina se derulează doar singură, când mută focusul): tasta 5, „Da, preiau comanda”, „Reveniți la …” din bandă;
# apoi butoanele și confirmarea, ca înainte: o direcție obișnuită dintr-un clic, o fază cu risc cu confirmare, Esc, întoarcerea la program.
# La faza cu risc, scenariul derulează ca omul, până la buton: confirmarea se deschide deasupra butoanelor și le coboară sub cursor, deci se
# apasă din nou în locul clicului (sus, la mijloc și jos pe buton), ca la un dublu clic. La sfârșit, același drum a doua oară, pe aceeași pagină:
# banda ține de la prima comandă loc pentru două rânduri, deci coloana stă cu ≈21 px mai jos (așa a fost măsurată pagina reală pe 11.11.2026)
LAPTOP = r"""
const rez={};
try{
const asteapta=ms=>new Promise(r=>setTimeout(r,ms)), text=id=>$(id).textContent, banda=$("banda"), fz=f=>document.querySelector(`[data-faza="${f}"]`);
const loc=el=>{ const b=el.getBoundingClientRect(); return {sus:b.top,jos:b.bottom} }, inainte=(a,b)=>!!(a.compareDocumentPosition(b)&Node.DOCUMENT_POSITION_FOLLOWING);
const focus=()=>{ const a=document.activeElement; return a.id||(a.dataset.mod?"mod:"+a.dataset.mod:a.dataset.faza!==undefined?"faza:"+a.dataset.faza:a.tagName) };
const stare=()=>({y:scrollY,vh:innerHeight,banda:loc(banda),rezumat:loc($("senzor-rezumat")),faze:[...document.querySelectorAll("#faze button")].map(loc),
  confirm:loc($("confirm")),da:loc($("da")),deschisa:$("confirm").classList.contains("vizibil"),risc:$("confirm").classList.contains("risc"),focus:focus(),text:text("confirm-text"),buton:text("da")});
const debit={debit_echilibrat_veh_h:1854,varsta_debite_s:1};   // ca geamănul în timp real (live_twin)
__st(__CAM,Object.assign(JSON.parse(JSON.stringify(__SIM_PASI)),debit)); await actualizeaza(); await asteapta(50); rez.ecran=[innerWidth,innerHeight];
if(!imagineOprita) $("b-imagine").click(); await asteapta(1100); window.scrollTo(0,0); await asteapta(20);
const ex=document.querySelector("#manual > p.sub");
rez.ordine={blocat_confirm:inainte($("blocat"),$("confirm")),confirm_manual:inainte($("confirm"),$("manual")),faze_risc:inainte($("faze"),$("faze-risc")),risc_explicatie:inainte($("faze-risc"),ex),
  faze_explicatie:inainte($("faze"),ex),explicatia_incheie:$("manual").lastElementChild===ex,manual_istoric:inainte($("manual"),$("istoric")),explicatie:ex.textContent,
  cartonas:document.querySelector("[data-mod=manual] span").textContent,pagina:document.querySelector("main").textContent.includes("Alegeți direcția")};
document.dispatchEvent(new KeyboardEvent("keydown",{key:"5"})); await asteapta(1100); rez.preluare=stare();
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
await actualizeaza(); await asteapta(1100); window.scrollTo(0,0); await asteapta(20); rez.program2={banda:loc(banda),loc_de_doua_randuri:banda.classList.contains("urmarire"),rezultat:text("rezultat")};
document.dispatchEvent(new KeyboardEvent("keydown",{key:"5"})); await asteapta(1100); rez.preluare2=stare();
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
    `cautare` se adaugă la adresa paginii (de exemplu ?imagine=0); același `d` înseamnă același profil, deci același localStorage.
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
        cls.r = ruleaza_pagina(cls.d, C.pagina(C.VERSIUNI["curent"].read_text(encoding="utf-8"), SCENARII))

    def test_la_preluare_se_trimite_o_faza_care_se_poate_cere(self):
        self.assertEqual(self.r["preluare"], [0, 0, 1, 2])      # din etapa scurtă și spre ea: N–S; în tranziție, ținta; altfel, faza de acum

    def test_starea_normala_spune_cine_conduce(self):
        n = self.r["normal"]
        self.assertEqual(n["alerte"], [])
        self.assertIn("un calculator", n["cine"])
        self.assertEqual(n["apasate"], ["program"])
        self.assertEqual(n["dezactivate"], [])
        self.assertIn("Magheru: verde", n["lumini"])
        self.assertIn("Dacia vest: roșu", n["lumini"])
        self.assertIn("Acum: 7 vehicule", n["grafic"])

    def test_pagina_nu_mai_are_termenii_vechi(self):
        t = self.r["text_pagina"]
        for vechi in ("live", "dashboard", "Max-Pressure", "PPO", "models/", "5.94", "Debite", "~5"):
            self.assertNotIn(vechi, t, vechi)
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

    def test_agentul_indisponibil_spune_de_ce(self):
        s = self.r["fara_ai"]
        self.assertEqual(s["dezactivate"], ["ai"])
        self.assertIn("Indisponibil", s["d_ai"])

    def test_camera_veche_nu_pare_proaspata(self):
        s = self.r["camera_40"]
        self.assertIn("40\u00a0s", s["cam"])                    # numărul și unitatea, nedespărțite pe rânduri
        self.assertTrue(s["debite_vechi"])
        self.assertTrue(s["gol"])
        self.assertEqual(s["alerte"], [])         # o oprire scurtă nu ridică alertă
        self.assertNotIn("în mai puțin de un minut", s["gol_text"])
        l = self.r["camera_200"]
        self.assertIn("3\u00a0min 20\u00a0s", l["cam"])
        self.assertIn("Camera nu mai trimite date", l["alerte"][0])
        self.assertIn("vechi de", l["nota"])
        self.assertNotIn("nu rulează", l["cam"])

    def test_geamanul_oprit_blocheaza_comenzile(self):
        s = self.r["geaman_50"]
        self.assertIn("Simularea nu mai trimite date", s["alerte"][0])
        self.assertTrue(s["schema_veche"])
        self.assertEqual(len(s["dezactivate"]), 5)
        self.assertIn("vechi de", s["det"])
        self.assertIn("Comenzile sunt blocate", s["blocat"])
        self.assertEqual(s["apasate"], [])
        self.assertEqual(s["sursa"], "")

    def test_serverul_cazut_nu_pare_activ_si_revine(self):
        s = self.r["server"]
        self.assertIn("Nu mai e legătură cu calculatorul dispeceratului", s["alerte"][0])
        self.assertTrue(s["schema_veche"])
        self.assertTrue(s["debite_vechi"])
        self.assertEqual(len(s["dezactivate"]), 5)
        self.assertIn("legătură", s["cam"])
        self.assertTrue(s["gol"])
        r = self.r["revenit"]
        self.assertEqual(r["alerte"], [])
        self.assertEqual(r["dezactivate"], [])
        self.assertFalse(r["schema_veche"])

    def test_confirmarea(self):
        d = self.r["dialog"]
        self.assertIn("de la „Planul observat” către „Plan de referință”", d["text"])
        self.assertEqual(d["focus"], "confirm")      # nu „da”: un Enter din reflex nu confirmă
        self.assertTrue(d["labelledby"] and d["describedby"])
        self.assertEqual(d["dupa_renunt"], "fix")
        self.assertEqual(d["dupa_esc"], "fix")
        self.assertTrue(d["inchis_esc"])
        self.assertIn("Nu s-a schimbat nimic", d["mesaj"])

    def test_modul_activ_nu_cere_confirmare_si_tasta_deschide(self):
        self.assertFalse(self.r["modul_activ"]["confirm"])
        self.assertIn("conduce deja", self.r["modul_activ"]["mesaj"])
        self.assertTrue(self.r["tasta"]["confirm"])
        self.assertIn("Plan de referință", self.r["tasta"]["text"])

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
        self.assertEqual(self.r["primita"]["corp"], {"mod": "fix"})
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
        self.assertIn("Da, trec la „Plan de referință”", self.r["buton_da"])
        self.assertEqual(self.r["fara_camera"]["vechi"], True)
        self.assertIn("Ultimele valori", self.r["fara_camera"]["nota"])
        self.assertIn("a revenit", self.r["anunt_revenire"])
        self.assertIn("urmeaza", self.r["faza_urmeaza"])
        self.assertEqual(self.r["taste_oprite"], False)

    def test_vechimea_creste_fara_legatura_si_revenirea_e_blocata(self):
        s = self.r["fara_legatura"]
        secunde = lambda t: int(re.search(r"(\d+)\u00a0s", t)[1])
        self.assertGreaterEqual(secunde(s["dupa"]), secunde(s["inainte"]) + 2)
        self.assertGreaterEqual(secunde(s["dupa"]), secunde(s["antet"]))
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
        self.assertEqual(len(s["dezactivate"]), 5)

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
        self.assertIn("date vechi", s["marcaj"])
        self.assertTrue(s["coada_max"].startswith("La ultima valoare primită"), s["coada_max"])

    def test_camera_care_se_reconecteaza_nu_e_la_zi(self):
        s = self.r["reconectare"]
        self.assertIn("camera se reconectează", s["antet"])
        self.assertIn("atent-p", s["punct"])
        self.assertTrue(s["nesigur"])
        self.assertIn("nesigure", s["nota"])
        self.assertTrue(s["gol"])
        self.assertEqual(self.r["antet_normal"], "date la zi")
        i = self.r["imagine_cazuta"]
        self.assertIn("imaginea nu se încarcă", i["stare"])
        self.assertIn("încercăm din nou", i["gol"])
        self.assertTrue(i["vizibil"])
        self.assertIn("atent-p", i["punct"])

    def test_alerta_camerei_are_trepte_dupa_vechime(self):
        l = self.r["camera_700"]
        self.assertEqual(l["alerte"][0]["cls"].split(), ["alerta"])       # roșie
        self.assertIn("de peste 10 minute", l["alerte"][0]["text"])
        self.assertNotIn("revin singure", l["alerte"][0]["text"])
        self.assertIn("err", l["punct"])
        m = self.r["camera_200_alerta"]
        self.assertIn("atent", m["alerte"][0]["cls"])
        self.assertIn("revin singure", m["alerte"][0]["text"])
        self.assertIn("atent-p", m["punct"])
        self.assertNotIn("anunțați", m["gol"])
        f = self.r["camera_lipsa"]       # starea lipsește, dar ultima măsurătoare e de acum câteva secunde
        self.assertEqual(f["alerte"], [])
        self.assertIn("atent-p", f["punct"])
        self.assertIn("nicio măsurătoare nouă de", f["cam"])
        self.assertIn("s-a oprit de", f["gol"])
        n = self.r["camera_niciodata"]
        self.assertIn("Camera nu trimite date", n["alerte"][0]["text"])
        self.assertIn("atent", n["alerte"][0]["cls"])
        self.assertNotIn("revin singure", n["alerte"][0]["text"])
        self.assertEqual(n["cam"], "camera: nu trimite date")

    def test_ce_aveti_de_facut_se_spune_o_singura_data(self):
        t = self.r["ambele"]
        self.assertEqual(t.count("anunțați autorul proiectului"), 1)
        self.assertIn("în 2 minute", t)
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
        self.assertIn("vine în ≈49\u00a0s", c["rezultat"])
        p = self.r["pasi_40"]                                          # 40 s pe ceasul paginii, dar încă în termen pe timp_sim
        self.assertIn("Se schimbă spre: Verde pe Bd. Dacia", p["rezultat"])
        self.assertIn("pietonii își termină traversarea, încă 5\u00a0s", p["rezultat"])
        self.assertIn("vine în ≈10\u00a0s", p["rezultat"])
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
        self.assertIn("vine în ≈11\u00a0s", self.r["pasi_porneste"])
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
        self.assertIn("Cele mai multe vehicule oprite: Dacia vest (21)", n["coada_max"])
        self.assertIn("pe toate străzile", n["grafic"])
        self.assertIn("schema", n["grafic"])
        self.assertIn("intră în piață", self.r["text_pagina"])
        self.assertIn("ies din piață", self.r["text_pagina"])

    def test_motivul_agentului_indisponibil_se_citeste(self):
        self.assertEqual(self.r["fara_ai_stil"]["opacitate"], "1")
        self.assertEqual(self.r["fara_ai_stil"]["culoare"], "rgb(31, 42, 51)")

    def test_imaginea_si_ajutorul(self):
        i = self.r["imagine"]
        self.assertEqual(i["oprita"], "Arată imaginea")
        self.assertIn("măsoară", i["stare"])
        self.assertIn("imaginea e ascunsă aici", i["stare"])
        self.assertFalse(i["gol"])                 # în locul imaginii stă starea senzorului, nu mesajul imaginii
        self.assertFalse(i["are_src"])
        self.assertTrue(i["tot_oprita"])
        self.assertTrue(i["pornita"])
        self.assertTrue(self.r["ajutor"])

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
        self.assertTrue(o["dupa"]["urmarita"])
        self.assertIn("Se schimbă spre: Verde pe Bd. Dacia", o["dupa"]["rezultat"])
        self.assertIn("Nu știm dacă „Verde pe Bd. Dacia, est și vest” s-a aplicat: simularea nu trimite date.", o["oprita"]["rezultat"])
        self.assertFalse(o["oprita"]["urmarita"])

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

    # runda a doua a reparațiilor (B1, B8, B11)
    def test_numarul_nu_se_desparte_de_unitate(self):
        """Între număr și unitate, un spațiu care nu se rupe pe rânduri: în textul comenzii manuale, în bandă, sub fază și în nota traficului."""
        simplu = r"\d (s|min|h)\b"
        for text in (self.r["manual_text"], self.r["necitita"]["rezultat"], self.r["pasi_expirat"]["rezultat"], self.r["faza_in_curs"], self.r["normal"]["det"],
                     self.r["degajare"]["det"], self.r["verde_lung"]["det"], self.r["pasi_galben"]["det"], self.r["normal"]["nota"], self.r["nota_devreme"]):
            self.assertNotRegex(text, simplu)
        self.assertIn("Verdele de acum ține cel puțin 10\u00a0s, sau 35\u00a0s pe Magheru și Lascăr Catargiu", self.r["faza_in_curs"])
        self.assertEqual(self.r["normal"]["nota"], "Măsurat în ultimele 11\u00a0min.")
        self.assertEqual(self.r["nota_devreme"], "Valori încă nesigure: au trecut doar 3\u00a0min din acest sfert de oră.")

    def test_coloana_pietonilor_spune_numarari(self):
        """Pietonii se numără pe zone, nu ca persoane: capul coloanei spune „numărări/oră”, ca panoul senzorului."""
        self.assertEqual(self.r["pietoni_antet"], ["Pietoni care traversează", "numărări/oră"])
        self.assertNotIn("persoane/oră", self.r["text_pagina"])

    def test_textul_rar_e_scurt_si_adevarat(self):
        """Cerută altă fază în galbenul schimbării spre Dacia: întâi se încheie acea schimbare, în câte secunde, apoi vine verdele cerut;
        fără „care nu se mai poate opri” și fără pașii schimbării, care se văd sub fază (cât loc ocupă în bandă: TestLaptopMic)."""
        r = self.r["rar"]
        self.assertTrue(r["urmarita"])
        self.assertEqual(r["rezultat"], "Se schimbă spre: Verde pentru pietoni, pe toate trecerile. Întâi se încheie schimbarea spre „Verde pe Bd. Dacia, est și vest”, "
                                        "în 3\u00a0s. Verdele cerut vine în ≈50\u00a0s.")
        self.assertEqual(r["fara_tinta_s"], "Se schimbă spre: Verde pentru pietoni, pe toate trecerile. Întâi se încheie schimbarea spre „Verde pe Bd. Dacia, est și vest”. "
                                            "Verdele cerut vine în ≈49\u00a0s.")        # un geamăn fără pana_la_tinta_s: fără secunde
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
class TestSenzor(unittest.TestCase):
    """Starea senzorului în locul imaginii: se citește doar cât se vede, spune starea fiecărei verigi în cuvinte, iar valorile
    vechi se arată ca vechi; banda de sus, cu comanda și „Reveniți la …”; eticheta agentului IA."""

    CUVINTE = {"ok": "în regulă", "atent": "de urmărit", "problema": "problemă", "necunoscut": "nu se știe"}
    PUNCTE = {"ok": ["punct", "ok"], "atent": ["punct", "atent-p"], "problema": ["punct", "err"], "necunoscut": ["punct"]}   # „nu se știe”: gri
    CHEI = ["camera", "colectarea", "veghea", "paznicul", "noaptea"]

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)      # și când scenariul eșuează în setUpClass
        cls.r = ruleaza_pagina(cls.d, C.pagina(C.VERSIUNI["curent"].read_text(encoding="utf-8"), SENZOR), buget_ms=60000)

    def randuri(self, k):
        return {x["cheie"]: x for x in self.r[k]["randuri"]}

    @staticmethod
    def fraza(x):
        """Rândul unei verigi fără rândul pragurilor de sub el."""
        return x["text"][:len(x["text"]) - len(x["prag"])]

    def noapte(self, la="ascunsa"):
        """Rulările de noapte ale răspunsului de exemplu, socotite aici din ora lui: ultima încheiată (azi după 00:21, respectiv
        03:40, altfel ieri), pentru ziua dinaintea ei, cu data în față dacă nu e azi, și următoarea pornire, cum o spune pagina.
        `la`: pasul din scenariu după a cărui oră se judecă „azi” (pagina scrie data doar pentru altă zi decât cea de atunci)."""
        t = datetime.fromtimestamp(self.r["acum"] / 1000)
        azi = datetime.fromtimestamp((self.r["ascunsa"]["la"] if la == "ascunsa" else self.r[la]) / 1000).date()
        zi = lambda d: f"{d.day}.{d.month:02d}"

        def lant(gata):
            baza = t.date() if t.time() >= gata else t.date() - timedelta(days=1)
            return zi(baza - timedelta(days=1)), "" if baza == azi else zi(baza) + ", "
        urm = min(x for k in (0, 1) for h, m in ((0, 15), (3, 30)) if (x := datetime.combine(t.date() + timedelta(days=k), time(h, m))) > t)
        cand = {0: "azi", 1: "mâine"}.get((urm.date() - azi).days, zi(urm.date()))
        return lant(time(0, 21)), lant(time(3, 40)), f"{cand}, la {urm:%H:%M}"

    def verifica_stari(self, k, stari):
        """Fiecare verigă cu starea dată: cuvântul, punctul și o frază din cifre, nu doar culoarea."""
        r = self.r[k]["randuri"]
        self.assertEqual([x["cheie"] for x in r], self.CHEI)
        for x, stare in zip(r, stari):
            with self.subTest(pas=k, veriga=x["cheie"]):
                self.assertEqual(x["stare"], stare)
                self.assertEqual(x["cuvant"], self.CUVINTE[stare])
                self.assertEqual(x["punct"].split(), self.PUNCTE[stare])
                self.assertGreater(len(x["text"]) - len(x["prag"]), 40)
                self.assertIn("Ultimul semn de viață: ", x["prag"])
                for gresit in ("undefined", "NaN", "null", "[object", "Invalid Date"):
                    self.assertNotIn(gresit, x["text"])

    def test_cu_imaginea_aratata_panoul_e_ascuns_si_nu_se_cere(self):
        i = self.r["inceput"]
        self.assertFalse(i["vizibil"])
        self.assertEqual(i["cereri"], 0)
        self.assertEqual(i["randuri"], [])
        self.assertEqual(i["buton"], "Ascunde imaginea")
        self.assertTrue(i["src"])
        self.assertTrue(i["imagine"])

    def test_imaginea_ascunsa_lasa_locul_starii_senzorului(self):
        a = self.r["ascunsa"]
        self.assertTrue(a["vizibil"])
        self.assertTrue(a["loc"])                       # în rama imaginii, nu pe altă pagină
        self.assertFalse(a["imagine"])
        self.assertFalse(a["gol"])
        self.assertFalse(a["src"])                      # fluxul camerei nu se mai cere
        self.assertEqual(a["cereri"], 1)
        self.assertEqual(a["buton"], "Arată imaginea")
        self.assertEqual(a["focus"], "senzor")          # nu pe buton: Spațiul sau Enter nu-l mai apasă o dată, din greșeală
        self.assertEqual(a["memorat"], "0")
        self.assertEqual(a["rol"], "region")
        self.assertEqual(a["live"], "off")              # reîmprospătarea nu se citește
        self.assertIn("măsoară, iar imaginea e ascunsă aici", a["cam"])
        self.assertEqual([x["nume"] for x in a["randuri"]], ["Camera", "Numărătorile", "Veghea", "Paznicul", "Prelucrarea de noapte"])
        self.verifica_stari("ascunsa", ["ok"] * 5)
        self.assertEqual(a["rezumat"], "Toate cele cinci verigi sunt în regulă.")
        self.assertRegex(a["antet"], r"^Citită la (\d{1,2}\.\d\d, )?\d\d:\d\d:\d\d; se reîmprospătează la 10\u00a0s\.$")
        self.assertFalse(a["vechi"])
        self.assertEqual(self.r["dupa_10s"], 1)         # încă o citire la 10 s, cât panoul se vede
        # numele panoului, citit de cititorul de ecran, vine cu antetul și cu rezumatul: de la prima deschidere, și înaintea primului răspuns
        self.assertEqual(a["descris"], "senzor-antet senzor-rezumat")
        self.assertEqual(a["descriere"], [a["antet"], a["rezumat"]])
        self.assertEqual(a["deschidere"], ["Se citește starea senzorului…", ""])

    def test_randurile_spun_cifrele_si_pragurile(self):
        t = self.randuri("ascunsa")
        self.assertEqual(self.fraza(t["camera"]), "Camera: în regulă. Conectată la fluxul camerei.")   # rata de acum e sub imagine; aici, doar când explică starea
        self.assertRegex(t["camera"]["prag"], r"^Ultimul semn de viață: (\d{1,2}\.\d\d, )?\d\d:\d\d:\d\d\. Starea se scrie în fiecare secundă; veche de 15\u00a0s, "
                                              r"e de urmărit, iar de 10\u00a0min, o problemă\. Tot de urmărit: fără fluxul camerei sau sub 3,5\u00a0cadre/s\.$")
        self.assertRegex(self.fraza(t["colectarea"]), r"^Numărătorile: în regulă\. Ultimul sfert de oră, \d\d:\d\d–\d\d:\d\d( din \d{1,2}\.\d\d)?, "
                                                      r"are 1\.234 de vehicule intrate și 266 de numărări de pietoni\.$")
        self.assertNotIn("urmărește", t["colectarea"]["text"])       # cei urmăriți acum, doar în rândul camerei, de sub panou
        self.assertIn("Un sfert de oră se încheie la fiecare 15\u00a0min; fără unul nou de 17\u00a0min, e de urmărit, iar de 1\u00a0h, o problemă.", t["colectarea"]["prag"])
        self.assertNotIn("cadre/s", self.fraza(t["veghea"]))     # la sau peste prag, rata nu se spune: cea de acum e chiar deasupra panoului (RT-1)
        self.assertIn("La ultimul rând: nicio pauză de peste 2,5\u00a0s între cadre în 5\u00a0min, niciun episod de reconectare în 30\u00a0min. "
                      "În ultima oră: 60 de rânduri și nicio pauză de cel puțin 10\u00a0s.", t["veghea"]["text"])
        self.assertIn("Scrie un rând pe minut; tăcută de 3\u00a0min, e de urmărit, iar de 10\u00a0min, o problemă. Tot de urmărit: sub 3,5\u00a0cadre/s, "
                      "de la 10 pauze de peste 2,5\u00a0s în 5\u00a0min sau de la 4 episoade de reconectare în 30\u00a0min. "
                      "După o alertă, veghea se oprește: e de urmărit, iar tăcută de 3\u00a0min, o problemă.", t["veghea"]["prag"])     # pragurile din răspuns
        self.assertIn("Ultima notă: totul în regulă, analiza camerei rulează.", t["paznicul"]["text"])
        self.assertIn("Notează „în regulă” în fiecare oră; fără notă de 1\u00a0h 2\u00a0min, e de urmărit, iar de 2\u00a0h, o problemă. "
                      "Altă notă, în afară de „repornirea ține”, e de urmărit până la următorul „în regulă”.", t["paznicul"]["prag"])
        (zv, pv), (zn, pn), cand = self.noapte()                      # zilele și orele, socotite din ora răspunsului, nu doar „azi sau mâine”
        self.assertIn(f"Măsura veche, pentru ziua de {zv}: rularea s-a încheiat la {pv}00:20. "
                      f"Măsura nouă, pentru ziua de {zn}: rularea s-a încheiat la {pn}03:39.", t["noaptea"]["text"])
        self.assertTrue(t["noaptea"]["prag"].endswith("Prelucrarea pentru măsura veche pornește la 00:15, cea pentru măsura nouă la 03:30; "
                                                      f"o rulare mai lungă de 2\u00a0h e de urmărit; următoarea rulare: {cand}."), t["noaptea"]["prag"])

    def test_linia_fisei(self):
        f = self.r["ascunsa"]["fisa"]
        self.assertTrue(f.startswith("Ultima fișă a senzorului acoperă 110,9\u00a0h, de la 1.11, 09:04, până la 6.11, 00:00; cadre în "), f)
        self.assertNotRegex(f, r"\d\d:\d\d: ")                        # fără două puncte după oră
        for bucata in ("cadre în 98,8% din minute", "o mediană de 5,98\u00a0cadre analizate pe secundă", "2 opriri anunțate și nicio cădere neprevăzută",
                       "prelucrări de noapte încheiate: 6 din 6.", "Fișa e publicată în documentație."):
            self.assertIn(bucata, f)
        self.assertIn("Fișa e calculată doar pe acest calculator, nepublicată.", self.r["stari_4"]["fisa"])
        self.assertEqual(self.r["fara_fisa"]["fisa"], "Nu există încă o fișă a senzorului.")
        self.assertEqual(len(self.r["fara_fisa"]["randuri"]), 5)
        # din 10.11, fișa are și căderile sursei: alături de căderile colectării, fiecare cu numele ei
        self.assertIn("2 opriri anunțate, o cădere neprevăzută a colectării și 2 căderi ale sursei camerei; prelucrări de noapte",
                      self.r["fisa_caderi"]["fisa"])
        self.assertIn("2 opriri anunțate, nicio cădere neprevăzută a colectării și nicio cădere a sursei camerei; ",
                      self.r["fisa_fara_caderi"]["fisa"])
        self.assertNotIn("sursei", f)                                  # fișa publicată la M2 nu le socotea

    def test_fiecare_stare_are_cuvantul_si_fraza_ei(self):
        self.verifica_stari("stari_1", ["atent", "problema", "ok", "atent", "necunoscut"])
        t = self.randuri("stari_1")
        self.assertIn("analizează 3,1\u00a0cadre pe secundă, sub pragul de 3,5.", t["camera"]["text"])
        self.assertRegex(self.fraza(t["colectarea"]), r"Ultimul sfert de oră, 06:45–07:00( din \d{1,2}\.\d\d)?, are un vehicul intrat și nu are nicio numărare de pietoni\.$")
        self.assertIn("Ultima notă nu e „în regulă”: „camera: starea are 40\u00a0s”.", t["paznicul"]["text"])   # nota, citată, cu numărul lipit de unitate
        self.assertIn("Prelucrarea de noapte: nu se știe. Nu se poate citi acum: calculul a dat o eroare neprevăzută.", t["noaptea"]["text"])
        self.assertNotIn("ValueError", t["noaptea"]["text"])         # felul erorii, pentru autor, doar în titlul rândului
        self.assertEqual(t["noaptea"]["titlu"], "ValueError")
        self.assertEqual(t["camera"]["titlu"], "")
        self.assertEqual(self.r["stari_1"]["rezumat"], "O problemă: Numărătorile. De urmărit: Camera, Paznicul. Nu se știe: Prelucrarea de noapte. În regulă: Veghea.")

        self.verifica_stari("stari_2", ["problema", "necunoscut", "problema", "problema", "problema"])
        t = self.randuri("stari_2")
        self.assertIn("Starea camerei lipsește: programul care analizează imaginea pare oprit.", t["camera"]["text"])
        self.assertIn("Ultimul semn de viață: niciunul.", t["camera"]["prag"])
        self.assertIn("Nu s-a găsit niciun sfert de oră numărat azi sau ieri.", t["colectarea"]["text"])
        self.assertRegex(self.fraza(t["veghea"]), r"La ultimul rând: 2,1\u00a0cadre/s, sub 3,5, 14 pauze de peste 2,5\u00a0s între cadre în 5\u00a0min, 5 episoade de reconectare în 30\u00a0min\. "
                                                  r"În ultima oră: 58 de rânduri și 3 pauze de cel puțin 10\u00a0s\. Veghea s-a oprit pe alerta de la (\d{1,2}\.\d\d, )?\d\d:\d\d:\d\d, "
                                                  r"cu semnele: „rata mică: 2,1\u00a0cadre/s \(mediana ultimelor 3\u00a0min\); pauze: 14 pauze de peste 2,5\u00a0s între cadre în ultimele 5\u00a0min”\.$")
        self.assertIn("Nicio notă nouă de 2\u00a0h 1\u00a0min. Ultima notă: totul era în regulă, analiza camerei rula.", t["paznicul"]["text"])   # o notă veche spune ce era atunci
        self.assertRegex(t["noaptea"]["text"], r"Măsura nouă, pentru ziua de \d{1,2}\.\d\d: rularea lipsește, deși trebuia să pornească la 03:30\.")
        self.assertEqual(self.r["stari_2"]["rezumat"], "4 probleme: Camera, Veghea, Paznicul, Prelucrarea de noapte. Nu se știe: Numărătorile.")

        self.verifica_stari("stari_3", ["necunoscut", "atent", "necunoscut", "necunoscut", "atent"])
        t = self.randuri("stari_3")
        self.assertIn("Starea camerei există, dar nu se poate citi.", t["camera"]["text"])
        self.assertIn("Nu s-a găsit niciun rând al vegherii.", t["veghea"]["text"])
        self.assertIn("Nu s-a găsit nicio notă a paznicului.", t["paznicul"]["text"])
        self.assertIn("Ultimul semn de viață: niciunul.", t["paznicul"]["prag"])
        self.assertRegex(t["noaptea"]["text"], r"Măsura veche, pentru ziua de \d{1,2}\.\d\d: rularea e în curs, de la (\d{1,2}\.\d\d, )?00:15\. "
                                               r"Măsura nouă, pentru ziua de \d{1,2}\.\d\d: rularea n-a pornit încă, deși ora ei, 03:30, a trecut\.")

        t = self.randuri("stari_4")
        self.assertEqual(t["noaptea"]["cuvant"], "problemă")
        self.assertIn("rularea s-a oprit cu eroare; au eșuat 2 pași din 6", t["noaptea"]["text"])
        self.assertIn("starea rulării nu se poate citi", t["noaptea"]["text"])
        self.assertIn("Valorile primite nu au forma așteptată.", t["veghea"]["text"])    # o alertă cu semnele altfel decât o listă
        self.assertEqual(t["veghea"]["cuvant"], "de urmărit")         # veghea, oprită pe alertă de mai puțin de 3 min
        self.assertEqual(self.r["din_nou_ok"]["rezumat"], "Toate cele cinci verigi sunt în regulă.")

    def test_vechimea_trecuta_de_prag_se_spune_in_cuvinte(self):
        """O verigă veche spune de cât timp tace, nu doar ora ultimului semn: altfel „problemă” lângă o notă „în regulă” s-ar contrazice."""
        fraza = self.fraza                                            # fără rândul pragurilor („fără unul nou de 17 min”)
        t = self.randuri("stari_1")
        self.assertIn("Niciun sfert de oră nou de 2\u00a0h 1\u00a0min. Ultimul sfert de oră, 06:45–07:00", t["colectarea"]["text"])
        self.assertNotIn("nou", fraza(t["paznicul"]))                 # de urmărit doar după notă, nu după vechime
        t = self.randuri("stari_2")
        self.assertIn("Niciun rând nou de 11\u00a0min 40\u00a0s. La ultimul rând: 2,1\u00a0cadre/s", t["veghea"]["text"])
        self.assertIn("Nicio notă nouă de 2\u00a0h 1\u00a0min. Ultima notă: totul era în regulă, analiza camerei rula.", t["paznicul"]["text"])
        self.assertIn("Niciun sfert de oră nou de 25\u00a0min. Ultimul sfert de oră", self.randuri("stari_3")["colectarea"]["text"])
        for cheie, x in self.randuri("ascunsa").items():              # proaspete: fără nicio vechime
            self.assertNotIn(" nou de ", fraza(x), cheie)
            self.assertNotIn(" nouă de ", fraza(x), cheie)
        self.assertEqual(self.r["tacere"], ["", "Nimic nou de 17\u00a0min. ", "", "Nimic nou de 3\u00a0min. ", "", "Nimic nou de 1\u00a0h 2\u00a0min. ", ""])
        v = fraza(self.randuri("semn_taiat")["veghea"])
        self.assertRegex(v, r"Ultima alertă, la (\d{1,2}\.\d\d, )?\d\d:\d\d:\d\d, cu semnele: „rata mică: jurnal …”\.$")   # semnul tăiat, citat: fără încă un punct lipit de „…”
        self.assertNotIn("….", v)

    def test_un_singur_anunt_cand_o_veriga_trece_in_problema(self):
        self.assertEqual(self.r["stari_1"]["anunt"], "Starea senzorului, problemă nouă: Numărătorile.")
        self.assertEqual(self.r["stari_2"]["anunt"], "Starea senzorului, probleme noi: Camera, Veghea, Paznicul, Prelucrarea de noapte.")
        self.assertEqual(self.r["stari_3"]["anunt"], "")              # nicio problemă
        self.assertEqual(self.r["stari_4"]["anunt"], "Starea senzorului, problemă nouă: Prelucrarea de noapte.")
        self.assertEqual(self.r["stari_4_din_nou"]["anunt"], "")      # aceeași problemă, citită din nou: niciun anunț
        self.assertEqual(self.r["din_nou_ok"]["anunt"], "")
        self.assertEqual(self.r["ascunsa"]["randuri"][0]["stare"], "ok")

    def test_valorile_vechi_se_arata_ca_vechi(self):
        v = self.r["veche_30s"]
        self.assertTrue(v["vechi"])
        self.assertRegex(v["antet"], r"^Se citește din nou; mai jos, starea citită la (\d{1,2}\.\d\d, )?\d\d:\d\d:\d\d\.$")
        e = self.r["eroare_retea"]
        self.assertTrue(e["vechi"])
        self.assertEqual(e["eticheta"], '"date vechi"')
        self.assertEqual(len(e["randuri"]), 5)                        # valorile de până atunci rămân
        self.assertRegex(e["antet"], r"^Starea senzorului nu se mai poate citi de la (\d\d:\d\d:\d\d), fiindcă cererea nu a ajuns la server\. Mai jos, cea citită la (\d{1,2}\.\d\d, )?\d\d:\d\d:\d\d\.$")
        self.assertEqual(e["rezumat"], "Toate cele cinci verigi erau în regulă.")
        c = self.r["eroare_500"]
        self.assertTrue(c["vechi"])
        self.assertIn(", fiindcă serverul răspunde cu eroarea 500.", c["antet"])
        de_la = re.search(r"de la (\d\d:\d\d:\d\d)", e["antet"]).group(1)
        self.assertIn(f"de la {de_la},", c["antet"])                  # de la prima eroare, nu de la ultima
        self.assertIn("răspunsul serverului nu are forma așteptată", self.r["forma"]["antet"])
        self.assertTrue(self.r["forma"]["vechi"])
        self.assertIn(", fiindcă răspunsul serverului nu are forma așteptată.", self.r["json_stricat"]["antet"])   # nu „cererea nu a ajuns la server”
        self.assertTrue(self.r["json_stricat"]["vechi"])
        r = self.r["revenit"]
        self.assertFalse(r["vechi"])
        self.assertEqual(r["eticheta"], "none")
        self.assertTrue(r["antet"].startswith("Citită la "))

    def test_fara_nicio_valoare_spune_ca_nu_se_poate_citi(self):
        f = self.r["fara_valori"]
        self.assertTrue(f["vizibil"])
        self.assertEqual(f["randuri"], [])
        self.assertEqual(f["antet"], "Starea senzorului nu se poate citi: serverul răspunde cu eroarea 500. Încercăm din nou la 10\u00a0s.")
        self.assertEqual(f["rezumat"], "")
        self.assertEqual(f["fisa"], "")

    def test_fara_legatura_ca_alerta_de_sus(self):
        f = self.r["fara_legatura"]
        self.assertTrue(f["vechi"])
        self.assertTrue(f["antet"].startswith(f"Nu e legătură cu calculatorul dispeceratului de la {f['cazut']}; mai jos, starea citită la "), f["antet"])
        self.assertIn(f"Nu mai e legătură cu calculatorul dispeceratului, de la {f['cazut']}.", f["alerta"])
        self.assertEqual(f["rezumat"], "Toate cele cinci verigi erau în regulă.")
        r = self.r["legatura_revenita"]
        self.assertFalse(r["vechi"])
        self.assertEqual(r["cereri_noi"], 1)                          # la revenire, starea senzorului se citește pe loc
        self.assertTrue(r["antet"].startswith("Citită la "))

    def test_raspunsul_vechi_sosit_tarziu_se_ignora(self):
        t = self.r["tarziu"]
        self.assertEqual(self.randuri("tarziu")["veghea"]["stare"], "ok")
        self.assertEqual(t["anunt"], "")
        self.assertEqual(self.r["aratata"]["camera"], "ok")          # nici cel sosit după ascunderea panoului
        self.assertEqual(self.r["aratata"]["anunt"], "")

    def test_imaginea_aratata_din_nou_opreste_citirile(self):
        a = self.r["aratata"]
        self.assertFalse(a["vizibil"])
        self.assertEqual(a["buton"], "Ascunde imaginea")
        self.assertEqual(a["focus"], "t-cam")
        self.assertEqual(a["memorat"], "1")
        self.assertTrue(a["src"])
        self.assertTrue(a["imagine"])
        self.assertEqual(self.r["dupa_aratare"], 0)

    def test_pornirea_din_adresa_sau_din_alegerea_tinuta_minte(self):
        self.assertEqual(self.r["la_pornire"], [True, False, True, False, False, False, True, True, False])

    def test_banda_de_sus_ramane_pe_ecran(self):
        b = self.r["banda"]
        self.assertGreaterEqual(b["latime"], 1200)                   # fereastra de 1366 px, fără bara de derulare: coloana din stânga e lipită
        self.assertEqual(b["parinte"], "BODY")
        self.assertTrue(b["dupa_alerte"])
        self.assertEqual(b["urmatorul"], "MAIN")
        self.assertEqual(b["are"], [True, True, True])
        self.assertEqual(b["pozitie"], "sticky")
        self.assertEqual(b["sus"], "0px")
        self.assertGreater(int(b["z"]), 0)
        self.assertEqual(b["fundal"], b["fundal_pagina"])
        self.assertEqual(b["rol"], "status")
        self.assertIn("Planul observat", b["revino"])
        self.assertIn("Plan de referință", b["rezultat"])
        self.assertEqual(b["col_pozitie"], "sticky")
        self.assertEqual(b["col_sus"], f"{b['inaltime'] + 8}px")       # coloana din stânga se lipește sub bandă
        self.assertEqual(b["derulat"], 300)
        self.assertEqual(b["sus_derulat"], 0)
        self.assertTrue(b["rezultat_in_ecran"] and b["revino_in_ecran"] and b["cine_in_ecran"])
        self.assertGreaterEqual(b["col_sus_derulat"], b["banda_jos"] - 0.5)

    def test_agentul_ia_spune_pe_ce_a_fost_antrenat(self):
        a = self.r["agent"]
        for text in (a["d_ai"], a["moduri"], a["confirmare"]):
            self.assertIn("antrenat pe simularea veche, neverificat pe cea corectată", text)

    def test_ajutorul_spune_de_starea_senzorului(self):
        self.assertIn("Starea senzorului:", self.r["ajutor"])
        self.assertIn("„Ascunde imaginea”", self.r["ajutor"])
        self.assertNotIn("sub butoane", self.r["ajutor"])
        for bucata in ("apar camera, numărătorile, veghea, paznicul și prelucrarea de noapte",       # ce sunt veghea și paznicul, ca în § 4.6
                       "Veghea urmărește în fiecare secundă starea prelucrării și se oprește cu o alertă la primul semn de problemă",
                       "paznicul verifică o dată pe minut dacă analiza camerei rulează și o repornește singur dacă s-a oprit"):
            self.assertIn(bucata, self.r["ajutor"])

    def test_alerta_vegherii_spune_daca_veghea_s_a_oprit_pe_ea(self):
        a = {k: self.fraza(x) for k, x in self.r["alerte"].items()}
        ora = r"(\d{1,2}\.\d\d, )?\d\d:\d\d:\d\d"
        self.assertRegex(a["oprita"], rf"\. Veghea s-a oprit pe alerta de la {ora}, cu semnele: „rata mică: 3,2\u00a0cadre/s \(mediana ultimelor 3\u00a0min\)”\.$")   # zecimala cu virgulă, numărul lipit de unitate
        self.assertRegex(a["trecuta"], rf"\. Ultima alertă, la {ora}, a trecut: veghea a pornit din nou după ea; semnele ei: „proces: run_vision nu mai rulează”\.$")
        self.assertRegex(a["fara_semne"], rf"\. Veghea s-a oprit pe alerta de la {ora}; semnele ei nu se pot citi încă\.$")
        self.assertRegex(a["semne_null"], rf"\. Ultima alertă, la {ora}, a trecut: veghea a pornit din nou după ea; semnele ei nu se pot citi încă\.$")
        self.assertRegex(a["fara_rand"], rf"^Veghea: în regulă\. Nu s-a găsit niciun rând al vegherii\. Veghea s-a oprit pe alerta de la {ora}, "
                                         r"cu semnele: „proces: run_vision nu mai rulează”\.$")   # alerta, spusă și fără niciun rând

    def test_cadrele_pe_secunda_spuse_in_cuvinte(self):
        c = self.r["cadre"]                                           # 3,47; 0; 0,5; 1,02 și 3,5 cadre pe secundă
        self.assertIn("Conectată la fluxul camerei, analizează 3,4\u00a0cadre pe secundă, sub pragul de 3,5.", c[0]["camera"])   # sub prag, rotunjit în jos
        self.assertIn("La ultimul rând: 3,4\u00a0cadre/s, sub 3,5, nicio pauză", c[0]["veghea"])
        self.assertIn("Conectată la fluxul camerei, nu analizează niciun cadru.", c[1]["camera"])
        self.assertIn("La ultimul rând: niciun cadru pe secundă, nicio pauză", c[1]["veghea"])
        self.assertIn("Conectată la fluxul camerei, analizează sub un cadru pe secundă.", c[2]["camera"])
        self.assertIn("La ultimul rând: sub un cadru pe secundă, nicio pauză", c[2]["veghea"])
        self.assertIn("Conectată la fluxul camerei, analizează un cadru pe secundă, sub pragul de 3,5.", c[3]["camera"])
        self.assertIn("La ultimul rând: un cadru pe secundă, sub 3,5, nicio pauză", c[3]["veghea"])
        self.assertIn("Conectată la fluxul camerei.", c[4]["camera"])            # la prag, nu sub el: rata nu explică nimic, deci nu se spune
        self.assertNotIn("cadre pe secundă", c[4]["camera"])
        self.assertIn("La ultimul rând: nicio pauză", c[4]["veghea"])           # și în rândul vegherii
        for x in c:
            for gresit in ("0 cadre pe secundă", " 1 cadre", "0\u00a0cadre/s", "1\u00a0cadre/s", "0\u00a0cadre pe secundă", " 1\u00a0cadre"):
                self.assertNotIn(gresit, x["camera"] + x["veghea"])

    def test_un_csv_vechi_al_vegherii_nu_spune_pauze_necunoscute(self):
        self.assertIn("La ultimul rând: cel puțin 3,5\u00a0cadre/s. În ultima oră: 60 de rânduri.", self.fraza(self.r["csv_foarte_vechi"]))   # nici pauze, nici reconectări
        f = self.fraza(self.r["csv_vechi"])
        self.assertIn("La ultimul rând: niciun episod de reconectare în 30\u00a0min. În ultima oră: 60 de rânduri.", f)
        self.assertNotIn("pauz", f)
        self.assertNotIn("—", f)

    def test_eroarea_calculului_ramane_in_titlul_randului(self):
        e = self.r["eroare"]
        self.assertEqual(e["cuvant"], "nu se știe")
        self.assertTrue(self.fraza(e).endswith(": nu se știe. Nu se poate citi acum: calculul a dat o eroare neprevăzută."), e["text"])
        self.assertTrue(e["prag"].startswith("Ultimul semn de viață: nu se știe. "), e["prag"])
        self.assertEqual(e["titlu"], "KeyError")
        self.assertNotIn("KeyError", e["text"])
        self.assertIn("Ultimul semn de viață: niciunul.", self.randuri("stari_3")["paznicul"]["prag"])   # fără eroare și fără semn: „niciunul”

    def test_notele_paznicului_in_cuvinte(self):
        n = {k: self.fraza(x) for k, x in self.r["note"].items()}
        self.assertTrue(n["repornire"].endswith(": în regulă. Ultima notă: repornirea a ținut, analiza camerei rulează."), n["repornire"])
        self.assertTrue(n["repornire_veche"].endswith(": de urmărit. Nicio notă nouă de 1\u00a0h 6\u00a0min. Ultima notă: repornirea a ținut, analiza camerei rula."),
                        n["repornire_veche"])
        self.assertTrue(n["alta"].endswith(f"Ultima notă nu e „în regulă”: „jurnalul zilei crește: prima traiectorie nouă la {self.r['ieri']}, 11:28:43”."), n["alta"])
        self.assertNotRegex(n["alta"], r"\d{4}-\d\d-\d\dT")             # ora din notă, scrisă ca în restul panoului

    def test_rularile_de_noapte_care_asteapta_sau_au_o_atentionare(self):
        n = {k: self.fraza(x) for k, x in self.r["noapte"].items()}
        (zv, pv), (zn, pn), _ = self.noapte("la_noapte")
        self.assertIn(f"Măsura veche, pentru ziua de {zv}: rularea a pornit la {pv}00:15 și așteaptă imaginea camerei, cel mult 30\u00a0min. ", n["fluxul"])
        self.assertTrue(n["lant"].endswith(f"Măsura nouă, pentru ziua de {zn}: rularea așteaptă să se încheie prelucrarea pentru măsura veche."), n["lant"])
        self.assertTrue(n["pornire"].endswith(f"Măsura nouă, pentru ziua de {zn}: rularea pornește în curând, fiindcă prelucrarea pentru măsura veche "
                                              "s-a terminat."), n["pornire"])     # lanțul vechi încheiat după 03:30: nu „așteaptă” un lanț încheiat (RT-2)
        self.assertIn(f"rularea s-a încheiat la {pv}00:20, cu o atenționare: „jurnalul are membri stricați”. ", n["atentie"])
        self.assertIn(f"rularea s-a încheiat la {pv}00:20; un pas a avut o atenționare. ", n["atentie_generala"])   # textul general, necitat
        self.assertIn(f"rulează din {pv}00:15, de peste 2\u00a0h. ", n["lunga"])
        self.assertIn(f"Măsura veche, pentru ziua de {zv}: rularea s-a încheiat, dar a eșuat un pas din 6. ", n["esecuri"])   # „cu_esecuri”: a mers până la capăt

    def test_duratele_rotunjite_in_jos(self):
        nb = "\u00a0"
        self.assertEqual(self.r["durate"], [f"75{nb}s", f"89{nb}s", f"1{nb}min 30{nb}s", f"2{nb}min", f"59{nb}min 59{nb}s", f"1{nb}h", f"1{nb}h",
                                            f"1{nb}h", f"1{nb}h 59{nb}min", f"1{nb}h 59{nb}min", f"2{nb}h", f"2{nb}h 2{nb}min"])   # niciodată „1 h 60 min” sau „1 h 0 min”
        self.assertEqual(self.r["praguri"], [f"15{nb}s", f"10{nb}min", f"15{nb}min", f"17{nb}min", f"1{nb}h", f"1{nb}h 2{nb}min", f"2{nb}h"])

    def test_randul_camerei_spune_participantii_urmariti(self):
        self.assertEqual(self.r["urmariti"], ["53 de participanți urmăriți", "19 participanți urmăriți", "un participant urmărit", "niciun participant urmărit"])

    def test_nume_din_prototip_si_date_imposibile(self):
        p = self.r["prototip"]
        self.assertIsNone(p["aruncat"])
        r = p["randuri"]
        self.assertEqual([x["nume"] for x in r], ["Camera", "Numărătorile", "Veghea", "Paznicul", "Prelucrarea de noapte", "—", "constructor"])
        self.assertEqual([x["cuvant"] for x in r], ["nu se știe", "în regulă", "în regulă", "nu se știe", "în regulă", "problemă", "nu se știe"])
        self.assertIn(": rularea e în curs, de la —. ", r[4]["text"])   # o oră imposibilă: o liniuță
        self.assertIn("constructor, pentru ziua de ", r[4]["text"])
        self.assertIn("starea „toString”", r[4]["text"])
        self.assertIn("de la —, până la 6.11, 00:00", p["fisa"])
        self.assertEqual(p["rezumat"], "O problemă: —. Nu se știe: Camera, Paznicul, constructor. În regulă: Numărătorile, Veghea, Prelucrarea de noapte.")
        self.assertNotRegex(p["tot"], r"undefined|NaN|null|\[object|native code|Invalid Date|function")

    def test_constantele_paginii_ca_ale_colectarii(self):
        """PAUZA_S și ASTEPTARE_FLUX_MIN din pagină copiază veghe.PAUZA și lant_zilnic.ASTEPTARE_FLUX_S: citite ca text, fără import."""
        pagina = C.VERSIUNI["curent"].read_text(encoding="utf-8")
        m = re.search(r"const PAUZA_S=([\d.]+), ASTEPTARE_FLUX_MIN=(\d+);", pagina)
        src = Path(C.__file__).resolve().parents[1]
        pauza = re.search(r"^PAUZA = ([\d.]+)", (src / "vision" / "veghe.py").read_text(encoding="utf-8"), re.M)
        flux = re.search(r"^ASTEPTARE_FLUX_S = ([\d.]+)", (src / "lant_zilnic.py").read_text(encoding="utf-8"), re.M)
        self.assertEqual(float(m[1]), float(pauza[1]))
        self.assertEqual(float(m[2]) * 60, float(flux[1]))

    # runda a doua a reparațiilor (B1–B7)
    def test_in_panou_numarul_nu_se_desparte_de_unitate(self):
        simplu = r"\d (s|min|h|cadre)\b"
        for k in ("ascunsa", "stari_1", "stari_2", "stari_3", "stari_4"):
            for x in self.r[k]["randuri"]:
                self.assertNotRegex(re.sub(r"„[^”]*”", "", x["text"]), simplu, (k, x["cheie"]))   # fără citatele din jurnale, scrise de programe
            self.assertNotRegex(self.r[k]["fisa"], simplu, k)
        self.assertIn("o mediană de 5,98\u00a0cadre analizate pe secundă", self.r["ascunsa"]["fisa"])

    def test_dupa_ora_fara_doua_puncte_si_niciun_cu_nu(self):
        """Sfertul de oră, în cele patru forme: după oră urmează o virgulă, nu două puncte, iar „niciun” vine cu „nu” pe verb; antetul cu
        valorile vechi spune motivul după „fiindcă”."""
        cap = "Numărătorile: în regulă. Ultimul sfert de oră, 12:15–12:30, "
        self.assertEqual([self.fraza(x) for x in self.r["colectare"]], [cap + "are 1.046 de vehicule intrate și 714 numărări de pietoni.",
                                                                       cap + "nu are niciun vehicul intrat și nicio numărare de pietoni.",
                                                                       cap + "nu are niciun vehicul intrat, dar are 5 numărări de pietoni.",
                                                                       cap + "are un vehicul intrat și nu are nicio numărare de pietoni."])
        for k in ("eroare_retea", "eroare_500", "forma", "json_stricat"):
            self.assertRegex(self.r[k]["antet"], r"^Starea senzorului nu se mai poate citi de la \d\d:\d\d:\d\d, fiindcă (serverul răspunde cu eroarea 500|"
                                                 r"răspunsul serverului nu are forma așteptată|cererea nu a ajuns la server)\. Mai jos, cea citită la ", k)
        for k in ("ascunsa", "stari_1", "stari_2", "stari_3", "stari_4"):
            for x in self.r[k]["randuri"]:
                self.assertNotRegex(self.fraza(x), r"\d\d:\d\d: ", (k, x["cheie"]))

    def test_randul_camerei_spune_rata_doar_cand_explica_starea(self):
        """Rata cadrelor, doar sub prag sau la reconectare; în rest, rata de acum se vede sub imagine."""
        self.assertEqual([self.fraza(x) for x in self.r["camera_rata"]], [
            "Camera: în regulă. Conectată la fluxul camerei.",
            "Camera: de urmărit. Se reconectează la fluxul camerei, analizează 5,9\u00a0cadre pe secundă.",
            "Camera: de urmărit. Se reconectează la fluxul camerei, nu analizează niciun cadru.",
            "Camera: de urmărit. Se reconectează la fluxul camerei.",
            "Camera: de urmărit. Conectată la fluxul camerei, analizează 3,1\u00a0cadre pe secundă, sub pragul de 3,5."])

    def test_fara_campul_legaturii_nu_spune_conectata(self):
        """Fără câmpul `conectat` (sau cu altă valoare decât adevărat ori fals), rândul nu spune nici „conectată”, nici „se reconectează”."""
        f = [self.fraza(x) for x in self.r["camera_nule"]]
        self.assertEqual(f, ["Camera: în regulă. Starea camerei e la zi.",
                             "Camera: de urmărit. Analizează 3,1\u00a0cadre pe secundă, sub pragul de 3,5.",
                             "Camera: de urmărit. Nu analizează niciun cadru.",
                             "Camera: în regulă. Starea camerei e la zi."])
        for x in f:
            self.assertNotIn("onecta", x)

    def test_fara_dosarele_noptii_nu_spune_ca_rularile_lipsesc(self):
        x = self.r["fara_dosare"]
        self.assertEqual(self.fraza(x), "Prelucrarea de noapte: nu se știe. Pe acest calculator nu s-a găsit nicio prelucrare de noapte.")
        self.assertEqual(x["cuvant"], "nu se știe")
        self.assertNotIn("lipsește", x["text"])
        self.assertTrue(x["prag"].endswith("Unde rulează, prelucrarea pentru măsura veche pornește la 00:15, cea pentru măsura nouă la 03:30; "
                                           "o rulare mai lungă de 2\u00a0h e de urmărit."), x["prag"])   # pragul, cu orele, rămâne
        self.assertNotIn("următoarea rulare", x["prag"])                      # aici nu rulează nimic (RT-3)

    def test_masura_noua_asteapta_prelucrarea_pentru_masura_veche(self):
        n = self.fraza(self.r["noapte"]["lant"])
        self.assertIn("rularea așteaptă să se încheie prelucrarea pentru măsura veche.", n)
        self.assertNotIn("să se încheie măsura veche", n)

    def test_durata_rotunjita_in_jos_si_cu_zecimale(self):
        nb = "\u00a0"
        self.assertEqual(self.r["durate_jos"], [f"0{nb}s", f"59{nb}s", f"89{nb}s", f"1{nb}h", f"1{nb}h 59{nb}min", f"0{nb}s"])


@unittest.skipUnless(Path(C.CHROME).exists(), "Chrome nu e instalat aici")
class TestPornire(unittest.TestCase):
    """Pagina deschisă de cinci ori, cu același profil: ?imagine=0 pornește fără imagine și fără să ceară fluxul camerei,
    ?imagine=1 cu imagine; fără parametru, ultima alegere făcută cu butonul, ținută minte în browser. Parametrul nu se ține minte.
    A cincea, starea „senzor” din capturi, ascunde imaginea fără să schimbe alegerea ținută minte."""

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)      # și când scenariul eșuează în setUpClass

        def deschide(cautare="", dupa=""):
            p = C.pagina(C.VERSIUNI["curent"].read_text(encoding="utf-8"), PORNIRE.replace("%DUPA%", dupa))
            p = p.replace("<script>\nconst NUME=", "<script>" + SURSE + "</script>\n<script>\nconst NUME=", 1)   # după simulări, înaintea paginii
            return ruleaza_pagina(cls.d, p, cautare, buget_ms=10000)

        cls.cu_0 = deschide("?imagine=0")
        cls.fara_1 = deschide(dupa='$("b-imagine").click(); await asteapta(50); rez.dupa=stare();')
        cls.fara_2 = deschide()
        cls.cu_1 = deschide("?imagine=1")
        cls.captura = deschide("?imagine=1", C.STARI["senzor"] + " await asteapta(50); rez.dupa=stare(); rez.focus=document.activeElement.id;")   # starea „senzor” din capturi

    def test_cu_imagine_0_porneste_fara_flux(self):
        p = self.cu_0["pornire"]
        self.assertEqual(p["cautare"], "?imagine=0")
        self.assertTrue(p["ascunsa"])
        self.assertTrue(p["panou"])
        self.assertFalse(p["imagine"])
        self.assertFalse(p["src"])
        self.assertEqual(p["surse"], 0)                  # fluxul camerei nu s-a cerut nicio clipă
        self.assertGreaterEqual(p["cereri"], 1)
        self.assertEqual(p["randuri"], 5)
        self.assertEqual(p["buton"], "Arată imaginea")
        self.assertIsNone(p["memorat"])                  # parametrul din adresă nu se ține minte

    def test_alegerea_cu_butonul_se_tine_minte(self):
        p = self.fara_1["pornire"]
        self.assertFalse(p["ascunsa"])
        self.assertTrue(p["src"])
        self.assertEqual(p["cereri"], 0)
        self.assertIsNone(p["memorat"])
        self.assertEqual(self.fara_1["dupa"]["memorat"], "0")
        self.assertTrue(self.fara_1["dupa"]["panou"])
        p = self.fara_2["pornire"]                       # deschisă din nou, fără parametru: tot fără imagine
        self.assertTrue(p["ascunsa"])
        self.assertTrue(p["panou"])
        self.assertEqual(p["surse"], 0)
        self.assertEqual(p["buton"], "Arată imaginea")

    def test_cu_imagine_1_porneste_cu_imaginea_si_nu_schimba_alegerea(self):
        p = self.cu_1["pornire"]
        self.assertFalse(p["ascunsa"])
        self.assertFalse(p["panou"])
        self.assertTrue(p["src"])
        self.assertEqual(p["cereri"], 0)
        self.assertEqual(p["buton"], "Ascunde imaginea")
        self.assertEqual(p["memorat"], "0")

    def test_starea_senzor_din_capturi(self):
        d = self.captura["dupa"]
        self.assertTrue(d["ascunsa"])
        self.assertTrue(d["panou"])
        self.assertFalse(d["src"])
        self.assertEqual(d["randuri"], 5)
        self.assertNotEqual(self.captura["focus"], "senzor")    # fără chenarul focusului în captură
        self.assertIsNone(d["memorat"])                         # capturile de după ea, din același profil, pornesc cu imaginea


@unittest.skipUnless(Path(C.CHROME).exists(), "Chrome nu e instalat aici")
class TestAsezare(unittest.TestCase):
    """Pe ecranul unui laptop, 1366×641: panoul senzorului încape sub bandă, lista se rescrie rând cu rând, coloana din stânga se
    derulează cu pagina când e mai înaltă decât locul de sub bandă, banda nu sare în timpul unei comenzi urmărite, iar „Reveniți la …”
    apare după o reîncărcare doar pentru comenzile date de când rulează simularea de acum."""

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)      # și când scenariul eșuează în setUpClass
        cls.r = ruleaza_pagina(cls.d, C.pagina(C.VERSIUNI["curent"].read_text(encoding="utf-8"), ASEZARE), buget_ms=60000, ecran=(1366, 641))

    def test_ecranul_unui_laptop(self):
        self.assertEqual(self.r["ecran"], [1366, 641])

    def test_panoul_incape_sub_banda(self):
        p = self.r["panou"]
        self.assertTrue(p["vizibil"])
        self.assertEqual(p["randuri"], 5)
        self.assertIn("Toate cele cinci verigi sunt în regulă", p["rezumat"])
        self.assertEqual(p["rezultat"], "")                          # nicio comandă încă: banda are un singur rând
        self.assertLess(p["banda"], 2 * p["rand"])
        self.assertLessEqual(p["h"], p["vh"] - p["banda"] - 8)        # de la titlu la linia fișei, tot panoul, sub bandă
        self.assertAlmostEqual(p["sus"], p["banda"] + 8, delta=1)     # derulat chiar sub bandă...
        self.assertGreaterEqual(p["sus"], p["banda_jos"])
        self.assertLessEqual(p["fisa_jos"], p["vh"])                  # ...se vede până la linia fișei
        self.assertLessEqual(p["jos"], p["vh"])

    def test_lista_se_rescrie_rand_cu_rand(self):
        x = self.r["rand_cu_rand"]
        self.assertEqual(x["chei"], TestSenzor.CHEI)
        self.assertEqual(x["aceleasi"], [True] * 5)                   # aceleași elemente, încă în pagină
        self.assertEqual(x["legate"], [True] * 5)
        self.assertEqual(x["schimbate"], [True, False, False, False, False])   # s-a rescris doar rândul camerei
        self.assertEqual(x["refacuta"], {"randuri": 6, "aceleasi": 0})          # altă listă de verigi: rândurile se fac din nou

    def test_in_comanda_manuala_coloana_se_deruleaza_cu_pagina(self):
        c = self.r["coloana"]
        self.assertGreater(c["butoane"], 0)
        self.assertGreater(c["h"], c["loc"])                          # mai înaltă decât locul de sub bandă...
        self.assertTrue(c["lunga"])
        self.assertEqual(c["pozitie"], "static")                      # ...deci nu se lipește sub ea
        self.assertGreater(c["jos0"], c["vh"])                        # cu pagina sus, butoanele fazelor sunt mai jos de ecran
        self.assertEqual(c["derulat"], c["y"])
        self.assertAlmostEqual(c["mutata"], c["y"], delta=1)          # la derulare, coloana urcă odată cu pagina
        self.assertGreaterEqual(c["faze_sus"], c["banda_jos"])        # și butoanele ajung pe ecran, sub bandă
        self.assertLessEqual(c["faze_jos"], c["vh"])

    def test_banda_nu_sare_in_timpul_comenzii_urmarite(self):
        pasi = {et: (h, sus, text) for et, h, sus, text in self.r["pasi"]}
        inainte = pasi.pop("inainte")
        self.assertIn("Se trimite: Verde pe Bd. Dacia", pasi["se_trimite"][2])
        self.assertIn("Cerere primită", pasi["primita"][2])
        for et in ("citit", "decizie", "degajare", "galben", "rosu"):
            self.assertIn("Se schimbă spre: Verde pe Bd. Dacia", pasi[et][2], et)
        self.assertIn("Aplicat", pasi["aplicat"][2])
        self.assertEqual(len({h for h, _, _ in pasi.values()}), 1, pasi)          # aceeași înălțime la fiecare pas...
        self.assertEqual(len({sus for _, sus, _ in pasi.values()}), 1, pasi)      # ...deci pagina de sub bandă nu se mută
        self.assertGreater(pasi["se_trimite"][0], inainte[0])                     # banda a crescut o dată, la clic
        self.assertGreater(pasi["se_trimite"][1], inainte[1])

    def test_revino_dupa_reincarcare_doar_pentru_comenzile_simularii_de_acum(self):
        v = self.r["revino"]
        for k in v:
            self.assertEqual(v[k]["istoric"], 2, k)                   # „Ultimele comenzi” le arată pe toate
        self.assertIsNone(v["ieri"]["revino"])                        # o comandă de ieri nu mai e „modul de dinainte”
        self.assertEqual(v["acum_60s"]["revino"], "Reveniți la „Comandă manuală”")
        self.assertIsNone(v["inaintea_simularii"]["revino"])          # dată înainte de pornirea simulării de acum
        self.assertIsNone(v["fara_timp_ieri"]["revino"])              # fără timp_sim: doar din ultima jumătate de oră
        self.assertEqual(v["fara_timp_10min"]["revino"], "Reveniți la „Comandă manuală”")


@unittest.skipUnless(Path(C.CHROME).exists(), "Chrome nu e instalat aici")
class TestIngust(unittest.TestCase):
    """Pe un ecran îngust, 700×900: banda rămâne sus, strânsă, fără loc gol înaintea primei comenzi; după o comandă dată de la
    butoanele de mai jos, rezultatul și „Reveniți la …” se văd fără derulare, iar ajutorul spune la fel."""

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)      # și când scenariul eșuează în setUpClass
        cls.r = ruleaza_pagina(cls.d, C.pagina(C.VERSIUNI["curent"].read_text(encoding="utf-8"), INGUST), ecran=(700, 900))

    def test_banda_ramane_sus_si_stransa(self):
        i = self.r["inainte"]
        self.assertEqual(i["ecran"], [700, 900])
        self.assertEqual(i["pozitie"], "sticky")
        self.assertEqual(i["cine"], "none")                           # cine conduce se vede pe butonul apăsat și sub fază
        self.assertEqual(i["inaltime"], 0)                            # nicio comandă și nimic de revenit: banda nu ocupă loc

    def test_dupa_o_comanda_de_jos_rezultatul_se_vede(self):
        t = self.r["trimisa"]
        self.assertGreater(t["y0"], 0)                                # comanda, dată cu pagina derulată
        self.assertIn("Plan de referință", t["rezultat"])
        self.assertTrue(t["in_ecran"])
        self.assertTrue(t["buton_in_ecran"])                          # pagina nu sare sus ca să arate rezultatul
        self.assertEqual(t["pozitie"], "sticky")
        self.assertEqual(t["banda_sus"], 0)
        a = self.r["aplicata"]
        self.assertIn("Aplicat", a["rezultat"])
        self.assertTrue(a["in_ecran"])
        self.assertEqual(a["revino"], "Reveniți la „Planul observat”")
        self.assertTrue(a["revino_in_ecran"])
        self.assertEqual(a["banda_sus"], 0)
        self.assertTrue(a["buton_in_ecran"])
        self.assertTrue(a["buton_sub_banda"])                         # banda, crescută, nu acoperă butonul

    def test_ajutorul_spune_ce_face_banda(self):
        self.assertIn("în banda de sus, care rămâne pe ecran și când derulați pagina, scrie dacă s-a aplicat", self.r["ajutor"])


@unittest.skipUnless(Path(C.CHROME).exists(), "Chrome nu e instalat aici")
class TestEcranInalt(unittest.TestCase):
    """Pe un ecran mai înalt, 1536×1030: coloana comenzii manuale încape sub bandă și stă lipită sub ea; cu lista fazelor cu risc
    deschisă, nu mai încape și se derulează cu pagina; închisă, se lipește din nou."""

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)      # și când scenariul eșuează în setUpClass
        cls.r = ruleaza_pagina(cls.d, C.pagina(C.VERSIUNI["curent"].read_text(encoding="utf-8"), INALT), ecran=(1536, 1030))

    def test_lista_fazelor_cu_risc_deschisa_desprinde_coloana(self):
        self.assertEqual(self.r["ecran"], [1536, 1030])
        a, b = self.r["inchisa"], self.r["deschisa"]
        self.assertLessEqual(a["h"], a["loc"])
        self.assertFalse(a["lunga"])
        self.assertEqual(a["pozitie"], "sticky")
        self.assertGreater(b["h"], b["loc"])
        self.assertTrue(b["lunga"])
        self.assertEqual(b["pozitie"], "static")
        self.assertEqual(self.r["inchisa_iar"], a)


@unittest.skipUnless(Path(C.CHROME).exists(), "Chrome nu e instalat aici")
class TestLaptopMic(unittest.TestCase):
    """Pe ecranele de laptop, 1280×720, 1366×641 și 1536×730 (în ramă): în ciclul obișnuit al semaforului (verde, degajarea pietonilor, galben,
    roșu), în planul observat și în comanda manuală, coloana din stânga rămâne în aceeași așezare la fiecare pas; la 1280×720, în degajare,
    rândurile de sub fază o fac prea înaltă, deci se derulează cu pagina tot timpul, nu doar în degajare. Panoul senzorului încape sub bandă,
    iar textul rar din bandă are cel mult două rânduri."""

    ECRANE = ((1280, 720), (1366, 641), (1536, 730))

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)      # și când scenariul eșuează în setUpClass
        pagina = C.pagina(C.VERSIUNI["curent"].read_text(encoding="utf-8"), CICLU)
        cls.r = {}
        for w, h in cls.ECRANE:                              # câte un profil pentru fiecare ecran: alegerea imaginii nu trece de la unul la altul
            (cls.d / str(w)).mkdir()
            cls.r[(w, h)] = ruleaza_pagina(cls.d / str(w), pagina, ecran=(w, h))

    def test_coloana_nu_sare_in_ciclul_semaforului(self):
        for ecran, r in self.r.items():
            self.assertEqual(r["ecran"], list(ecran))
            for mod in ("program", "manual", "program_iar"):
                with self.subTest(ecran=ecran, mod=mod):
                    self.assertEqual(len({(x["lunga"], x["pozitie"]) for x in r[mod]}), 1, r[mod])
        p = self.r[(1280, 720)]["program"]                   # aici sărea, la fiecare degajare
        self.assertTrue(all(x["lunga"] and x["pozitie"] == "static" for x in p), p)
        self.assertTrue(any(x["h"] <= x["loc"] for x in p), p)                    # încăpea în pașii cu verde: rezerva o ține desprinsă și în ei
        self.assertTrue(any(x["h"] > x["loc"] and x["pas"].startswith("degajare") for x in p), p)

    def test_panoul_incape_sub_banda(self):
        for ecran, r in self.r.items():
            with self.subTest(ecran=ecran):
                p = r["panou"]
                self.assertEqual(p["rezumat"], "Toate cele cinci verigi sunt în regulă.")
                self.assertLessEqual(p["h"], p["loc"])
                self.assertLessEqual(p["jos"], p["vh"])

    def test_textul_rar_pe_cel_mult_doua_randuri(self):
        for ecran, r in self.r.items():
            with self.subTest(ecran=ecran):
                x = r["rar"]
                self.assertTrue(x["revino"])
                self.assertTrue(x["text"].startswith("Se schimbă spre: Verde pentru pietoni, pe toate trecerile. Întâi se încheie schimbarea spre „Verde pe Bd. Dacia"), x)
                self.assertLessEqual(x["linii"], 2, x)


@unittest.skipUnless(Path(C.CHROME).exists(), "Chrome nu e instalat aici")
class TestBandaPesteButon(unittest.TestCase):
    """Pe un telefon, 375×812, și pe un ecran îngust, 700×900 (în ramă): butonul apăsat chiar sub banda goală rămâne pe ecran, sub bandă, și după
    ce banda crește la „Cerere primită” și la „Aplicat”; un buton derulat de cititor departe sau sub bandă nu trage pagina după el."""

    ECRANE = ((375, 812), (700, 900))

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.d, True)      # și când scenariul eșuează în setUpClass
        pagina = C.pagina(C.VERSIUNI["curent"].read_text(encoding="utf-8"), ACOPERIT)
        cls.r = {}
        for w, h in cls.ECRANE:
            (cls.d / str(w)).mkdir()
            cls.r[(w, h)] = ruleaza_pagina(cls.d / str(w), pagina, ecran=(w, h))

    def test_butonul_apasat_ramane_sub_banda_care_creste(self):
        for ecran, r in self.r.items():
            with self.subTest(ecran=ecran):
                self.assertEqual(r["ecran"], list(ecran))
                self.assertEqual(r["inainte"]["banda"], 0)                  # nicio comandă încă: banda nu ocupă loc
                self.assertAlmostEqual(r["inainte"]["sus"], 20, delta=1)
                self.assertTrue(r["confirmare"]["deschisa"])
                for k in ("trimisa", "aplicata"):
                    s = r[k]
                    self.assertTrue(s["focus"], (k, s))
                    self.assertGreater(s["banda"], 0, (k, s))
                    self.assertEqual(s["acoperit"], 0, (k, s))            # banda, crescută, nu acoperă butonul
                    self.assertTrue(s["in_ecran"], (k, s))
                self.assertIn("Plan de referință", r["trimisa"]["rezultat"])
                self.assertIn("Aplicat", r["aplicata"]["rezultat"])
                self.assertTrue(r["aplicata"]["revino"])
                self.assertGreater(r["aplicata"]["banda"], r["trimisa"]["banda"])

    def test_butonul_derulat_de_cititor_nu_trage_pagina(self):
        for ecran, r in self.r.items():
            with self.subTest(ecran=ecran):
                d, s = r["departe"], r["sub_banda"]
                self.assertTrue(d["inainte"]["focus"] and s["inainte"]["focus"])
                self.assertGreater(d["dupa"]["banda"], d["inainte"]["banda"])   # banda a crescut...
                self.assertFalse(d["dupa"]["in_ecran"])                          # ...dar butonul rămâne unde l-a lăsat cititorul
                self.assertLess(d["dupa"]["sus"], 0)
                self.assertGreater(s["dupa"]["banda"], s["inainte"]["banda"])
                self.assertGreater(s["inainte"]["acoperit"], 0)
                self.assertGreater(s["dupa"]["acoperit"], 0)


@unittest.skipUnless(Path(C.CHROME).exists(), "Chrome nu e instalat aici")
class TestComandaPeLaptop(unittest.TestCase):
    """Pe laptopul prezentării, în fereastra mărită a lui Chrome (1536×730 și 1536×700, în ramă), cu imaginea ascunsă: confirmarea stă înaintea
    comenzii manuale, iar butoanele direcțiilor, înaintea explicației. Așa, în comanda manuală, primele două butoane de direcție, banda și
    rândul de rezumat al panoului „Starea senzorului” se văd deodată, iar confirmarea întoarcerii la program se deschide pe ecran, fără să
    scoată panoul din vedere, și la prima comandă, și a doua oară pe aceeași pagină. Butoanele și confirmarea merg ca înainte; cât e deschisă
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
        """Fiecare loc e întreg în fereastră și sub bandă, iar banda se vede întreagă (cu o toleranță de 1 px, pentru rotunjirile așezării)."""
        self.assertGreaterEqual(s["banda"]["sus"], 0, s)
        for x in locuri:
            self.assertGreater(x["jos"], x["sus"], s)                     # se vede, nu e ascuns
            self.assertGreaterEqual(x["sus"], s["banda"]["jos"] - 1, s)
            self.assertLessEqual(x["jos"], s["vh"] + 1, s)

    def test_ordinea_blocurilor(self):
        for ecran, r in self.r.items():
            with self.subTest(ecran=ecran):
                self.assertEqual(r["ecran"], list(ecran))
                o = r["ordine"]
                self.assertTrue(o["blocat_confirm"] and o["confirm_manual"] and o["manual_istoric"], o)      # confirmarea, imediat sub cartonașele modurilor
                self.assertTrue(o["faze_risc"] and o["risc_explicatie"] and o["faze_explicatie"] and o["explicatia_incheie"], o)   # butoanele, apoi fazele cu risc, apoi explicația
                self.assertTrue(o["explicatie"].startswith("Schimbarea se face singură, pe pași, iar banda de sus spune unde a ajuns"), o)
                self.assertFalse(o["pagina"])                # „Alegeți direcția.” ar trimite la butoane aflate acum deasupra; o spune cartonașul
                self.assertEqual(o["cartonas"], "Alegeți ce direcție primește verde.")

    def test_in_comanda_manuala_butoanele_banda_si_panoul_se_vad_deodata(self):
        for ecran, r in self.r.items():
            with self.subTest(ecran=ecran):
                p = r["preluare"]                            # tasta 5: confirmarea preluării, pe ecran
                self.assertTrue(p["deschisa"])
                self.assertEqual(p["focus"], "confirm")
                self.assertEqual(p["buton"], "Da, preiau comanda")
                self.assertEqual(p["trimise"], [{"mod": "manual", "faza": 0}])
                self.assertLessEqual(p["y"], self.DERULARE)
                self.pe_ecran(p, p["confirm"], p["da"], p["rezumat"])
                m = r["manual"]
                self.assertFalse(m["deschisa"])
                self.assertEqual(m["focus"], "mod:manual")   # focusul s-a întors la „Comandă manuală”
                self.assertIn("Aplicat", m["rezultat"])
                self.assertEqual(m["revino"], "Reveniți la „Planul observat”")
                self.assertEqual(len(m["faze"]), 3)
                self.assertLessEqual(m["y"], self.DERULARE)
                self.pe_ecran(m, m["faze"][0], m["faze"][1], m["rezumat"])

    def test_a_doua_oara_pe_aceeasi_pagina_tot_incap(self):
        """După prima comandă, banda păstrează loc pentru două rânduri, deci coloana stă cu ≈21 px mai jos, iar la tasta 5 pagina coboară
        cu atât mai mult (pe pagina reală, la 1536×730: 28 px, nu 7). Butoanele, banda și rândul de rezumat se văd tot deodată."""
        for ecran, r in self.r.items():
            with self.subTest(ecran=ecran):
                g = r["program2"]
                self.assertTrue(g["loc_de_doua_randuri"], g)
                self.assertGreater(g["banda"]["jos"] - g["banda"]["sus"], r["preluare"]["banda"]["jos"] - r["preluare"]["banda"]["sus"] + 10, g)
                p, m, v = r["preluare2"], r["manual2"], r["revenire2"]
                self.assertTrue(p["deschisa"])
                self.assertEqual(p["buton"], "Da, preiau comanda")
                self.assertGreater(p["y"], r["preluare"]["y"] + 10)          # banda mai înaltă: pagina coboară mai mult decât prima oară
                self.pe_ecran(p, p["confirm"], p["da"], p["rezumat"])
                self.assertFalse(m["deschisa"])
                self.assertIn("Aplicat", m["rezultat"])
                self.pe_ecran(m, m["faze"][0], m["faze"][1], m["rezumat"])
                self.assertTrue(v["deschisa"])
                self.assertIn("către „Planul observat”", v["text"])
                self.pe_ecran(v, v["confirm"], v["da"], v["rezumat"])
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
                self.pe_ecran(v, v["confirm"], v["da"], v["rezumat"])       # panoul senzorului nu iese din vedere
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


# ---------------------------------------------------------------- „Ce urmează” (borna M4): anunțul și cele două intervenții, în banda de sus
# Uneltele scenariilor: serverul intervențiilor (un înveliș peste `fetch` pentru /api/interventie, cu modurile ok, 503x1, 503, 400, 413, retea, mut,
# fara_ts, lent, null200, null409; o citire ratată a stării; o comandă nereușită), stările (URM, URM_NU, ECOU, ca în contractul canalului), cutiile urmărite și clicul
# „la punct”: mousedown, mouseup și click pe ce găsește `document.elementFromPoint` sub cursor (funcția ține seama de pointer-events), nu `.click()`.
# %VAR%: "cu" (starea are cheia `urmeaza`, cu anunț) ori "fara" (starea nu are cheia: pagina de până acum).
CU_COMUN = r"""
const rez={};
try{
const VAR=%VAR%, NB=String.fromCharCode(160);
const asteapta=ms=>new Promise(r=>setTimeout(r,ms)), banda=$("banda"), col=document.querySelector(".col.comanda"), fz=f=>document.querySelector(`[data-faza="${f}"]`);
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
  banda:Object.assign(loc(banda),{h:z(R(banda).height)}),cine:cutie("cine-acum"),rezultat:Object.assign(loc(r),{text:r.textContent,randuri:randuri(r)}),revino:cutie("revino"),
  col:loc(col),moduri:[...document.querySelectorAll("[data-mod]")].map(loc),confirm:Object.assign(loc($("confirm")),{deschisa:$("confirm").classList.contains("vizibil")}),da:loc($("da")),nu:loc($("nu")),
  faze:[...document.querySelectorAll("#faze button")].map(loc),istoric:loc($("istoric")),rezumat:loc($("senzor-rezumat")),svg:loc($("svg-schema")),
  doc:{sw:document.documentElement.scrollWidth,cw:document.documentElement.clientWidth},cu:grup(),focus:focus()} };
const clicLa=(x,y)=>{ const e=document.elementFromPoint(x,y); if(e) for(const tip of ["mousedown","mouseup","click"]) e.dispatchEvent(new MouseEvent(tip,{bubbles:true,cancelable:true,clientX:x,clientY:y,view:window}));
  const b=e&&e.closest("button"); return b?b.id||(b.dataset.mod?"mod:"+b.dataset.mod:b.tagName):(e?(e.id||e.tagName):"") };
const mijloc=el=>{ const q=R(el); return [q.left+q.width/2,q.top+q.height/2] };
const tasta=k=>document.dispatchEvent(new KeyboardEvent("keydown",{key:k}));
const A=$("cu-amana"), S=$("cu-schimba"), dis=()=>[A.getAttribute("aria-disabled"),S.getAttribute("aria-disabled")], txt=()=>$("rezultat").textContent, cls=()=>$("rezultat").className, viz=()=>arata($("cu-rand"));
const scurt=()=>({banda_h:z(R(banda).height),col_sus:z(R(col).top),y:z(scrollY),dis:dis(),rezultat:txt(),cls:cls(),vizibil:viz(),butoane:[arata(A),arata(S)],amana_st:arata(A)?z(R(A).left):null});
const pune_=async(o,u,ms)=>{ __st(__CAM,SIMP(o,u)); await actualizeaza(); await asteapta(ms===undefined?40:ms) };
__st(__CAM,SIMP()); await actualizeaza(); await asteapta(50); rez.ecran=[innerWidth,innerHeight];
if(!imagineOprita) $("b-imagine").click(); await asteapta(1100); window.scrollTo(0,0); await asteapta(20);
"""

CU_SFARSIT = r"""
}catch(e){ rez.__eroare=String(e&&e.stack||e) }   // o eroare ajunge în rezultat, cu locul ei, iar ruleaza_pagina o arată
const pre=document.createElement("pre"); pre.id="rez"; pre.textContent=JSON.stringify(rez); document.body.appendChild(pre);
"""

# Purtarea, la 1536×730. Citirile de fundal ale paginii (o dată pe secundă) sunt oprite: fiecare stare o dă scenariul, deci pașii nu depind de clipa
# în care ar fi căzut o citire. `curat` aduce pagina la „nimic pe drum, butoanele active”; `apasa` dă un clic la punct și așteaptă răspunsul.
CU_PURTARE = r"""
{ const ultim=setTimeout(()=>{},0); for(let i=1;i<=ultim;i++) clearInterval(i) }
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
// --- K2: când „Planul observat” nu mai primește intervenții, întâi ecoul simulării (eroarea canalului; „aplicată”, cu starea ei lipsă), abia apoi un mesaj al paginii
{ await curat(); await apasa(A); const t=ts(), AN=Object.assign(URM(1,39).anunt,{amanare:"alt_mod",schimbare:"alt_mod",daca_amana_s:null,daca_schimba_s:null}), o={};
  await pune_(tic(),{anunt:AN,primeste:false,interventie:null,respinsa:ECOU({timestamp:t,stare:"respinsa",cod:"eroare"})}); o.eroare={rezultat:txt(),cls:cls(),vizibil:viz()};
  await pune_(tic(),cuEc(URM(1,38),"respinsa",ECOU({timestamp:t,stare:"respinsa",cod:"eroare"}))); o.dupa={rezultat:txt(),vizibil:viz()}; rez.k2_eroare=o }
{ await curat(); await apasa(A); const t=ts(), o={}; await pune_(tic(),cuEc(URM(1,54),"interventie",ECOU({timestamp:t}))); o.primita=txt();
  const m=SIMM(tic()); m.urmeaza={anunt:null,primeste:false,interventie:ECOU({timestamp:t,stare:"aplicata",aplicat_la:AP,fata_de_plan_s:15}),respinsa:null}; __st(__CAM,m); await actualizeaza(); await asteapta(40);
  o.manual={rezultat:txt(),cls:cls()}; rez.k2_aplicata=o; await pune_(tic(),URM(1,40)); modAnterior=null; $("revino").hidden=true }
{ await curat(); await apasa(A); const o={}; await pune_(tic(),URM_NU); o.rezultat=txt(); o.cls=cls(); rez.k2_neutru=o }
// --- K3: confirmarea ținută deschisă peste 12 s; ecoul „respinsă” vine și pleacă între timp; la „Renunț” rămâne mesajul comenzii, iar ecoul se scrie la starea următoare
{ await curat(); const n=__intv.length; await apasa(A); const t=ts(), o={dupa_200:txt()}; tasta("4"); await asteapta(100); o.deschisa=$("confirm").classList.contains("vizibil");
  for(let i=0;i<13;i++){ const u=URM(1,39-i); if(i<10) u.respinsa=ECOU({timestamp:t,stare:"respinsa",cod:"schimbare_pornita"}); await pune_(tic(),u,1000); if(i==5) o.cat_e_deschisa=txt() }
  $("nu").click(); await asteapta(40); o.dupa_renunt={rezultat:txt(),cls:cls(),vizibil:viz()}; await pune_(tic(),URM(1,25)); o.starea_urmatoare={rezultat:txt(),cls:cls()}; o.trimise=__intv.length-n; rez.k3=o }
{ await curat(); await apasa(A); const o={}; tasta("4"); await asteapta(100); for(let i=0;i<13;i++) await pune_(tic(),URM(1,39-i),1000);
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
// --- starea veche și anunțul lipsă ori nevalid
{ await curat(URM(0,38)); const o={};
  const cuV=async(v,u)=>{ __st(__CAM,Object.assign(SIMP(tic(),u||URM(0,38)),{_varsta_s:v})); await actualizeaza(); await asteapta(20); return Object.assign(scurt(),{anunt:$("cu-anunt").textContent,gri:$("cu-anunt").classList.contains("gri")}) };
  o.la_2_5=await cuV(2.5); o.la_3_2=await cuV(3.2); o.fara_anunt=await cuV(0.5,Object.assign(URM(0,37),{anunt:null})); o.indice_rau=await cuV(0.5,URM(9,37)); o.secunde_rele=await cuV(0.5,URM(0,"x")); o.inapoi=await cuV(0.5); rez.vechi=o }
// --- S1: după o comandă de la M3 nereușită (n-a ajuns; refuzată; necitită 10 s), „Ce urmează” revine, armat, apoi activ
{ modAnterior=null; $("revino").hidden=true; await curat(URM(1,60)); const o={inainte:scurt()};
  tasta("4"); await asteapta(300); window.__cmdRau="retea"; $("da").click(); o.imediat={vizibil:viz(),clasa:banda.classList.contains("cu-vizibil")}; await asteapta(80); window.__cmdRau=null; o.retea=scurt(); await asteapta(1100); o.retea_1s=scurt();
  tasta("4"); await asteapta(300); window.__cmdRau="refuz"; $("da").click(); await asteapta(80); window.__cmdRau=null; o.refuz=scurt(); await asteapta(1100); o.refuz_1s=scurt();
  tasta("4"); await asteapta(300); $("da").click(); await asteapta(80); o.in_curs={vizibil:viz(),rezultat:txt()};
  for(let i=0;i<11;i++) await pune_(tic(),URM(1,54-i),1000); o.necitita=scurt(); await pune_(tic(),URM(1,40)); o.necitita_stare=scurt(); await asteapta(1100); o.necitita_1s=scurt(); rez.s1=o }
// --- după verificare. R1: corpul răspunsului e JSON-ul `null`: la 200, urmărirea „oarbă”, ca la un răspuns fără timestamp; la 409, refuzul, cu codul
const laFix=async()=>{ __st(__CAM,SIMP(Object.assign(tic(),{mod:"fix",mod_program:null}),URM_NU)); await actualizeaza(); await asteapta(40) };
const inapoi=async()=>{ modAnterior=null; $("revino").hidden=true; await pune_(tic(),URM(1,40)); modAnterior=null; $("revino").hidden=true; cuRenunta(); rezultat("") };
for(const cod of ["200","409"]){ modAnterior=null; $("revino").hidden=true; await curat(); const n=__intv.length; await apasa(A,"null"+cod); window.__iv="ok";
  const o={dupa_clic:txt(),cls:cls(),pe_drum:!!cu.trimis};
  if(cod=="200") await pune_(tic(),cuEc(URM(1,54),"interventie",ECOU({timestamp:__ultimTs+5}))); o.ecou=txt(); await asteapta(1100); o.dupa_1s=dis(); o.trimise=__intv.length-n; rez["nul"+cod]=o }
// --- R2: un sfârșit ținut deoparte cât e deschisă confirmarea, apoi pagina închide singură confirmarea (alt mod a preluat): rămâne mesajul comenzii
{ await curat(); await apasa(A); const t=ts(), o={}; tasta("4"); await asteapta(100); o.deschisa=cuConf();
  const u=URM(1,39); u.respinsa=ECOU({timestamp:t,stare:"respinsa",cod:"schimbare_pornita"}); await pune_(tic(),u,1000); o.tinut=!!cu.tinut;
  await laFix(); o.la_inchidere={rezultat:txt(),cls:cls(),deschisa:cuConf()}; await laFix(); o.starea_urmatoare=txt(); await laFix(); o.a_doua=txt(); rez.r2=o; await inapoi() }
// --- R3: răspunsul 200 vine după ce modul s-a schimbat din altă parte (cererea lentă, 600 ms): nu mai scrie nimic
{ await curat(); const n=__intv.length, o={}; await apasa(A,"lent"); window.__iv="ok"; o.dupa_clic=txt(); await laFix(); o.dupa_schimbare=txt();
  await asteapta(800); o.dupa_raspuns=txt(); await asteapta(1000); await laFix(); o.la_1s=txt(); o.trimise=__intv.length-n; rez.r3=o; await inapoi() }
// --- R4 (M1): paza redă butoanele ascunse de un mesaj lung, prin rezultat(): armate pe loc, o secundă, apoi active, o singură dată
{ modAnterior="manual"; await curat(URM(0,61)); const n=__intv.length, o={revino:!$("revino").hidden};
  rezultat("Calculatorul dispeceratului a refuzat comanda „Presiune maximă”: mod necunoscut. Conduce în continuare „Planul observat”. Alegeți altă comandă sau, dacă se repetă, anunțați autorul proiectului.","rau");
  await asteapta(5); o.ascunse={fara:banda.classList.contains("cu-fara-butoane"),butoane:[arata(A),arata(S)]};
  const sir=[], ob=new MutationObserver(()=>{ const v=A.getAttribute("aria-disabled"); if(sir[sir.length-1]!==v) sir.push(v) }); ob.observe(A,{attributes:true,attributeFilter:["aria-disabled"]});
  rezultat("Ați renunțat. Nu s-a schimbat nimic."); o.revenit={fara:banda.classList.contains("cu-fara-butoane"),butoane:[arata(A),arata(S)],dis:dis()};
  const [x,y]=mijloc(A); o.tinta=clicLa(x,y); await asteapta(5); o.trimise_0=__intv.length-n;
  await asteapta(700); o.la_700=dis(); clicLa(x,y); await asteapta(5); o.trimise_700=__intv.length-n;
  await asteapta(450); o.la_1150=dis(); o.schimbari=sir.slice(); ob.disconnect(); clicLa(x,y); await asteapta(60); o.trimise_1150=__intv.length-n; rez.r4=o; await inapoi() }
// --- „Da” pe o confirmare, cu intervenția pe drum: mesajele sunt doar ale comenzii; răspunsul întârziat al intervenției nu scrie nimic
{ await curat(URM(1,60)); const n=__intv.length, p=__posts.length; await apasa(A,"lent"); window.__iv="ok"; const o={trimisa:txt()}; tasta("5"); await asteapta(100); $("da").click(); await asteapta(50); const tc=__ultimTs; o.dupa_da=txt();
  await asteapta(700); o.dupa_raspuns=txt(); o.pe_drum=!!(cu.trimis||cu.urm);
  const M=async()=>{ __st(__CAM,SIMM(Object.assign(tic(),{comanda_citita_ts:tc})),{comanda:{mod:"manual",faza:0,timestamp:tc,_varsta_s:1}}); await actualizeaza() }; await M(); await asteapta(40); o.aplicat=txt();
  const vazute=new Set(); for(let i=0;i<14;i++){ await M(); await asteapta(1000); vazute.add(txt()) } o.texte=[...vazute]; o.interventii=__intv.length-n; o.comenzi=__posts.slice(p); rez.da_pe_drum=o }
// --- K5: cu funcțiile „Ce urmează” stricate (aruncă), drumul comenzii merge ca înainte
{ __st(__CAM,SIMP(tic(),URM(1,60)),{comanda:{mod:"program",timestamp:1,_varsta_s:50}}); await actualizeaza(); await asteapta(1100); modAnterior=null; $("revino").hidden=true;
  const bune=[window.cuDeseneaza,window.cuPaza,window.cuAscunde]; let aruncat=0; window.cuDeseneaza=window.cuPaza=window.cuAscunde=()=>{ aruncat++; throw new Error("stricat") };
  const p=__posts.length; tasta("5"); await asteapta(100); const o={deschisa:$("confirm").classList.contains("vizibil")}; $("da").click(); await asteapta(50); const tc=__ultimTs; o.trimise=__posts.slice(p); o.dupa_da=txt();
  __st(__CAM,SIMM(Object.assign(tic(),{comanda_citita_ts:tc})),{comanda:{mod:"manual",faza:0,timestamp:tc,_varsta_s:1}}); await actualizeaza(); await asteapta(40); o.aplicat=txt(); o.clasa=banda.classList.contains("cu-vizibil"); o.aruncat=aruncat;
  o.manual=$("manual").classList.contains("vizibil"); [window.cuDeseneaza,window.cuPaza,window.cuAscunde]=bune; rez.k5=o }
"""

# Drumul comenzii de la borna M3, la mărimea ferestrei: aceleași gesturi cu și fără cheia `urmeaza`. Cu ea, la început (pagina abia deschisă): prima
# intervenție, cu dublu clic la punct (S2); confirmarea care ascunde grupul; dublul clic pe un cartonaș de mod, cât banda se strânge (K4). La sfârșit:
# cele cinci nume, notele din locul butoanelor și paza la mesajele lungi.
CU_DRUM = r"""
rez.inceput=stare();
if(VAR=="cu"){
  const [ax,ay]=mijloc(A), [sx,sy]=mijloc(S), pasi=[scurt()], t1=clicLa(ax,ay); pasi.push(scurt()); await asteapta(10); const t2=clicLa(ax,ay), sub=document.elementFromPoint(ax,ay); await asteapta(60); pasi.push(scurt());
  const t3=clicLa(sx,sy); await asteapta(30); const pe_drum=__intv.length, t=__intv[0].timestamp;
  await pune_({timp_sim:502,verde_s:11},cuEc(URM(1,54,{amanat_s:15,daca_amana_s:69}),"interventie",ECOU({timestamp:t}))); pasi.push(scurt());
  rezultat(CU_T.modSchimbat("schimba","manual"),"rau"); await asteapta(40); pasi.push(scurt()); rezultat(CU_T.refuzata("schimba","intervenție necunoscută"),"rau"); await asteapta(40); pasi.push(Object.assign(scurt(),{randuri:randuri($("rezultat"))}));
  rez.s2={pasi,tinte:[t1,t2,t3],sub_cursor:sub&&(sub.id||sub.tagName),pe_drum,corp:__intv.map(q=>Object.keys(q).filter(k=>!["la","mod","timestamp"].includes(k)).concat([q.tip]))};
  cuRenunta(); rezultat(""); await pune_({timp_sim:503,verde_s:12}); await asteapta(1100);
  // confirmarea deschisă ascunde grupul; un clic unde era butonul nu trimite nimic; după „Renunț”, grupul revine, armat
  const [bx,by]=mijloc(A), n0=__intv.length, inainte=scurt(); tasta("5"); await asteapta(1100);
  const c={inainte,rand:cutie("cu-rand"),butoane:cutie("cu-butoane"),banda_h:z(R(banda).height),stare:stare()}; clicLa(bx,by); await asteapta(30); c.trimise=__intv.length-n0;
  $("nu").click(); await asteapta(5); c.inchisa={vizibil:viz(),dis:dis(),banda_h:z(R(banda).height)}; const [cx,cy]=mijloc(A); clicLa(cx,cy); c.trimise_imediat=__intv.length-n0; await asteapta(1100); c.dupa_1s=dis(); rez.confirmare=c; rezultat("");
  // K4: dublu clic la punct pe cartonașele de mod, pe pagina pe care încă nu s-a dat nicio comandă (banda se strânge la deschiderea confirmării)
  const k4=[];
  for(const k of ["ai","fix","max_pressure","manual"]) for(const f of [0.08,0.25,0.42,0.58,0.75,0.92]){
    window.scrollTo(0,0); await asteapta(760); const b=document.querySelector(`[data-mod=${k}]`), q=R(b), x=q.left+q.width/2, y=q.top+q.height*f, banda0=z(R(banda).height);
    const t1=clicLa(x,y), c1=modCerut, d1=$("confirm").classList.contains("vizibil"); await asteapta(10); const banda1=z(R(banda).height), pe=getComputedStyle(b).pointerEvents, t2=clicLa(x,y), c2=modCerut;
    k4.push({k,f,banda0,banda1,t1,c1,d1,pe,pe_confirm:getComputedStyle($("confirm")).pointerEvents,t2,c2,deschisa:$("confirm").classList.contains("vizibil")}); inchide(); rezultat("") }
  await asteapta(760); const pe=e=>getComputedStyle(e).pointerEvents; rez.k4={lista:k4,dupa:pe(document.querySelector("[data-mod=fix]")),revino:pe($("revino")),confirm:pe($("confirm")),comenzi:__posts.length};
}
document.activeElement.blur(); window.scrollTo(0,0); await asteapta(20);
rez.program=stare();
tasta("5"); await asteapta(1100); rez.preluare=stare();
// între „Renunț” și a doua confirmare, două cadre randate, ca la orice gest al unui om: fără ele (50 ms de timp virtual, fără niciun cadru), Chrome
// nu alege încă ancora derulării, deci nu poate ține pagina pe loc când banda se strânge (la 1366 × 641 și 1280 × 720, ≈1 rulare din 8: +21 px)
$("nu").click(); await asteapta(50); rez.renuntat=stare(); await new Promise(q=>requestAnimationFrame(()=>requestAnimationFrame(q))); tasta("5"); await asteapta(1100); rez.preluare_iar=stare();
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
tasta("4"); await asteapta(1100); rez.esec_confirm=stare();
window.__cmdRau="refuz"; n=__posts.length; $("da").click(); await asteapta(80); rez.esec=Object.assign(stare(),{trimise:__posts.slice(n)}); window.__cmdRau=null; await asteapta(1100); rez.esec_1s=stare();
if(VAR=="cu"){
  modAnterior=null; $("revino").hidden=true; cuRenunta(); rezultat(""); window.scrollTo(0,0);
  // cele cinci nume, cu 399 s
  rez.nume=[]; for(let k=0;k<FAZE_CLARE.length;k++){ await pune_({timp_sim:710,verde_s:1},URM(k,399)); const g=grup(); rez.nume.push({k,banda_h:z(R(banda).height),text:g.anunt.text,randuri:g.anunt.randuri,w:g.anunt.w,amana_st:g.loc_amana.st,cine_dr:cutie("cine-acum").dr}) }
  // codurile: butonul ori nota din locul lui
  rez.coduri=[];
  for(const [ca,cs] of [["ok","ok"],["verde_maxim","ok"],["ok","oricum"],["fara_efect","fara_efect"],["prea_departe","ok"],["ok","prea_departe"],["verde_maxim","oricum"],["schimbare_pornita","schimbare_pornita"],
      ["etapa_scurta","etapa_scurta"],["in_afara_planului","in_afara_planului"],["schimbare_ceruta","schimbare_ceruta"],["ceva_nou","ok"],["schimbare_ceruta","ok"],["ok","ok"]]){
    await pune_({timp_sim:580,verde_s:9},URM(0,44,{amanare:ca,schimbare:cs,daca_amana_s:ca=="ok"?59:null,daca_schimba_s:cs=="ok"?14:null})); const g=grup(), t=x=>x&&x.text, rd=x=>x?x.randuri:0;
    rez.coduri.push({ca,cs,banda_h:z(R(banda).height),rez_st:z(R($("rezultat")).left),amana:g.amana.arata?g.amana.text:null,schimba:g.schimba.arata?g.schimba.text:null,
      note:{amana:t(g.note.amana),schimba:t(g.note.schimba),grup:t(g.note.grup)},randuri:Math.max(rd(g.note.amana),rd(g.note.schimba),rd(g.note.grup)),loc_amana:g.loc_amana&&g.loc_amana.w,loc_schimba:g.loc_schimba&&g.loc_schimba.w,butoane:g.butoane&&g.butoane.w}) }
  rez.texte={nota:CU_T.nota,grup:CU_T.notaGrup,rand:CU_T.notaRand};
  // paza: fiecare mesaj al intervențiilor și al comenzii de la M3, în #rezultat, fără și cu „Reveniți la …”
  const E=o=>ECOU(Object.assign({stare:"respinsa"},o)), L=[];
  for(const t of ["amana","schimba"]){ L.push(["cu_se_trimite_"+t,CU_T.seTrimite(t)],["cu_primita_server_"+t,CU_T.primitaServer(t)],["cu_nescris_"+t,CU_T.nescris(t)],["cu_fara_ecou_"+t,CU_T.faraEcou(t)],["cu_fara_ecou_orb_"+t,CU_T.faraEcouOrb(t)],["cu_inlocuita_"+t,CU_T.inlocuita(t)],["cu_nu_stim_"+t,CU_T.nuStim(t)],
      ["cu_nu_primeste_"+t,CU_T.nuPrimeste(t)],["cu_refuzata_"+t,CU_T.refuzata(t,"intervenție necunoscută")],["cu_fara_raspuns_"+t,CU_T.faraRaspuns(t)]);
    L.push(["cu_primita_"+t,CU_T.ecou(ECOU({tip:t,mutat_s:t=="amana"?15:-119}))]); if(t=="amana") L.push(["cu_primita_din_nou",CU_T.ecou(ECOU({tip:t,mutat_s:15,inlocuieste:0.5}))]);
    for(const [id,f] of [["tarziu",115],["devreme",-119],["zero",0]]) L.push([`cu_aplicata_${id}_${t}`,CU_T.ecou(ECOU({tip:t,stare:"aplicata",aplicat_la:new Date(2026,10,15,20,1,45).getTime()/1000,fata_de_plan_s:f}))]);
    for(const m of ORDINE) L.push([`cu_depasita_${m}_${t}`,CU_T.ecou(ECOU({tip:t,stare:"depasita",cod:"mod_schimbat",mod_nou:m}))]); L.push(["cu_ratata_"+t,CU_T.ecou(ECOU({tip:t,stare:"depasita",cod:"secunda_ratata"}))]);
    for(const c of ["schimbare_pornita","etapa_scurta","in_afara_planului","schimbare_ceruta","verde_maxim","oricum","prea_departe","fara_efect","alt_mod","prea_veche","eroare","necunoscut"]) L.push([`cu_respinsa_${c}_${t}`,CU_T.ecou(E({tip:t,cod:c}),sim)]) }
  const M3=[["m3_deja","„Planul observat” conduce deja."],["m3_renuntat","Ați renunțat. Nu s-a schimbat nimic."],["m3_a_trecut","Conducerea a trecut la „Planul observat”."],["m3_indisponibil","„Agent IA” nu e disponibil acum."],
    ["m3_intre_timp","Între timp a preluat „Planul observat”. Comanda nu s-a trimis; alegeți din nou, dacă mai e nevoie."],["m3_a_citit","Simularea a citit „Presiune maximă”, dar conduce „Planul observat”. Încercați din nou."],
    ["m3_n_a_citit","Simularea n-a citit comanda „Presiune maximă” în 10"+NB+"s; conduce „Planul observat”. Încercați din nou."],
    ["m3_n_a_ajuns","Comanda „Presiune maximă” nu a ajuns la calculatorul dispeceratului. Conduce în continuare „Planul observat”. Încercați din nou."],
    ["m3_refuzata","Calculatorul dispeceratului a refuzat comanda „Presiune maximă”: mod necunoscut. Conduce în continuare „Planul observat”. Alegeți altă comandă sau, dacă se repetă, anunțați autorul proiectului."],
    ["m3_inlocuita","Comanda „Presiune maximă” a fost înlocuită de o comandă mai nouă, dată din altă parte."],["m3_a_pornit","Nu știm dacă „Presiune maximă” s-a aplicat: simularea a pornit din nou."],
    ["m3_preluare","Între timp semaforul a pornit schimbarea spre „Verde pe Magheru–Catargiu, prin centru; rămân deschise și intrările Dacia”. Comanda nu s-a trimis; dacă vreți să preluați, apăsați din nou „Comandă manuală”."]];
  rez.mesaje={};
  for(const cuRevino of [false,true]){ modAnterior=cuRevino?"manual":null; await pune_({timp_sim:720,verde_s:11},URM(0,61)); await asteapta(1100); const lista=[];
    for(const [id,t] of [...L,...M3]){ rezultat(t,""); await asteapta(5);
      const o={id,h:z(R(banda).height),randuri:randuri($("rezultat")),fara_butoane:banda.classList.contains("cu-fara-butoane"),vizibil:viz(),butoane:[arata(A),arata(S)],nota:arata($("cu-nota-rand"))?$("cu-nota-rand").textContent:null,
        lat:banda.scrollWidth>banda.clientWidth+1}, avea=banda.classList.contains("cu-vizibil");
      banda.classList.remove("cu-vizibil"); o.h_fara=z(R(banda).height); banda.classList.toggle("cu-vizibil",avea);
      rezultat(""); await pune_({timp_sim:721,verde_s:12},URM(0,60),0); o.revin=[arata(A),arata(S)]; o.revin_dis=dis(); lista.push(o) }
    rez.mesaje[cuRevino?"cu_revino":"fara_revino"]={revino:$("revino").hidden?null:$("revino").textContent,lista} }
  modAnterior=null;
}
"""

# ferestrele mici: pagina abia deschisă, confirmarea deschisă, „Renunț”, o intervenție
CU_MICI = r"""
rez.program=stare();
tasta("5"); await asteapta(1100); rez.preluare=stare();
$("nu").click(); await asteapta(50); rez.renuntat=stare();
if(VAR=="cu"){ await asteapta(1100); const [x,y]=mijloc(A); rez.tinta=clicLa(x,y); await asteapta(60); rez.trimise=__intv.length } rez.interventie=stare();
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


CUTII_H1 = ("banda", "cine", "rezultat", "revino", "col", "confirm", "da", "nu", "istoric", "rezumat", "svg")      # drumul comenzii de la M3, cutie cu cutie
LISTE_H1 = ("moduri", "faze")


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
           f"--window-size={ecran[0] + 40},{ecran[1] + 200}", "about:blank"]
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))
    ws = None
    try:
        port_f, t0 = d / "profil" / "DevToolsActivePort", time.time()
        while not port_f.exists() or not port_f.read_text().strip():
            if time.time() - t0 > 30:
                raise AssertionError("Chrome n-a deschis portul de depanare în 30 s")
            time.sleep(0.2)
        port = int(port_f.read_text().splitlines()[0])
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
    primește intervenții (`urmeaza.primeste === true`), banda de sus are anunțul „Urmează: verde pe …, în ≈N s.” și două butoane, „Amână cu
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
        for nume in ("fara_cheie", "primeste_fals", "primeste_text", "primeste_unu", "nu_e_obiect", "alt_plan"):
            with self.subTest(stare=nume):
                s = f[nume]
                self.assertIsNone(s["rand"], s)                       # anunțul și butoanele nu au cutie
                self.assertIsNone(s["butoane"], s)
                self.assertFalse(s["clasa"], s)
                self.assertEqual(s["banda_h"], 37.5, s)               # banda de un rând, ca până acum
                self.assertEqual(s["eticheta"], CU_ETICHETA_FARA, s)
                self.assertEqual(s["tab"][:2], ["b-ajutor", "mod:program"], s)
        self.assertEqual(f["interventii"], 0)

    def test_aria_si_tastatura(self):
        """(15) Rolurile, etichetele, ordinea la Tab, focusul care nu rămâne pe un buton stins, tastele fără rost și clicul tastaturii."""
        a = self.r["aria"]
        self.assertEqual(a["banda"], ["region", CU_ETICHETA, 58.5])
        self.assertEqual(a["anunt"][:2], ["off", -1])
        self.assertEqual(a["anunt"][2], f"Urmează: verde pe Bd. Dacia, est și vest, în ≈41{NB}s.")
        self.assertEqual(a["grup"], ["group", "Intervenții pe „Planul observat”"])
        self.assertEqual(a["amana"], ["cu-amana-d", "Amână verdele următor.", "Amână verdele următor.", "button", f"Amână cu 15{NB}s", False])
        self.assertEqual(a["schimba"], ["cu-schimba-d", "Aduce verdele următor mai devreme.", "Aduce verdele următor mai devreme.", "button", "Schimbă acum", False])
        self.assertEqual(a["voce"], ["status", "ascuns"])
        self.assertEqual(a["rezultat"], "status")
        self.assertEqual(self.r["tab"], ["b-ajutor", "cu-amana", "cu-schimba", "mod:program", "mod:ai"])     # butoanele rămân în ordinea tastaturii
        f = self.r["focus"]
        self.assertEqual(f["taste"], {"deschisa": False, "comenzi": 0, "interventii": 0, "focus": "cu-amana"})   # 0, 6–9, + și −: nimic
        self.assertEqual(f["enter"], {"trimise": 1, "rezultat": CU_PRIMITA})
        self.assertEqual(f["buton_stins"], "cu-anunt")              # butonul în focus dispare: focusul trece pe anunț
        self.assertEqual(f["grup_stins"], "rezultat")               # dispare tot grupul: pe #rezultat

    def test_armarea_la_fiecare_reaparitie(self):
        """(10) În prima secundă după orice reapariție, butonul e inactiv, iar clicul, Enter și `click()` nu trimit nimic."""
        a = self.r["armare"]
        self.assertEqual(a["ascuns"], {"vizibil": False, "banda_h": 37.5})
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
        self.assertEqual(v["vechi"]["banda_h"], 58.5)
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
        """(R4 și M1, după verificare) Când paza redă butoanele ascunse de un mesaj lung (prin rezultat(), în afara desenării), ele sunt
        armate pe loc: `aria-disabled` e „true” o secundă, apoi „false”, o singură dată; clicul contează abia de atunci. La 1536 × 730,
        mesajul refuzului unei comenzi M3, cu „Reveniți la …” în bandă, ascunde butoanele (M2)."""
        r = self.r["r4"]
        self.assertTrue(r["revino"])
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
        """(K5) Cu `cuDeseneaza`, `cuPaza` și `cuAscunde` înlocuite cu funcții care aruncă, tasta 5 și „Da” trimit exact o comandă, urmărită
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
        self.assertEqual((v["la_2_5"]["anunt"], v["la_2_5"]["gri"], v["la_2_5"]["butoane"]), (f"Urmează: verde pe Magheru și Lascăr Catargiu, în ≈38{NB}s.", False, [True, True]))
        self.assertEqual((v["la_3_2"]["anunt"], v["la_3_2"]["gri"], v["la_3_2"]["butoane"], v["la_3_2"]["banda_h"]), ("Simularea nu răspunde de câteva secunde.", True, [False, False], 58.5))
        for nume in ("fara_anunt", "indice_rau", "secunde_rele"):
            with self.subTest(stare=nume):
                self.assertEqual((v[nume]["anunt"], v[nume]["gri"], v[nume]["butoane"], v[nume]["banda_h"], v[nume]["vizibil"]), ("Ce urmează nu se poate spune acum.", True, [False, False], 58.5, True))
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
        self.assertEqual(s["in_curs"], {"vizibil": False, "rezultat": "Cerere primită: Presiune maximă. Așteptăm simularea…"})
        self.assertIn("Simularea n-a citit comanda „Presiune maximă”", s["necitita"]["rezultat"])
        self.assertEqual((s["necitita_stare"]["vizibil"], s["necitita_stare"]["dis"]), (True, ["true", "true"]))    # cel târziu la starea următoare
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
        iar în „Comandă manuală”, butoanele direcțiilor, sub bandă și în fereastră."""
        for w, h in self.LAPTOP:
            cu = self.r[(w, h, "cu")]
            for stare in ("preluare", "preluare_iar", "revenire", "esec_confirm"):
                with self.subTest(ecran=(w, h), stare=stare):
                    s = cu[stare]
                    self.assertTrue(s["confirm"]["deschisa"])
                    self.assertGreaterEqual(s["confirm"]["sus"], s["banda"]["jos"] - 1, s)
                    self.assertLessEqual(s["confirm"]["jos"], s["vh"] + 1, s)
                    self.assertLessEqual(s["da"]["jos"], s["vh"], s)
            for stare in ("manual", "directie_in_curs", "directie"):
                with self.subTest(ecran=(w, h), stare=stare):
                    s = cu[stare]
                    self.assertEqual(len(s["faze"]), 3)
                    for b in s["faze"]:
                        self.assertGreaterEqual(b["sus"], s["banda"]["jos"] - 1, s)
                        self.assertLessEqual(b["jos"], s["vh"] + 1, s)

    def test_unde_se_vede_pagina_sta_cu_21_px_mai_jos_doar_pana_la_prima_comanda(self):
        """Prețul, măsurat: pe pagina pe care nu s-a dat încă nicio comandă, banda are 58,5 px în loc de 37,5; după prima comandă de la M3,
        banda are oricum 58,5 px, deci sub bandă nu se mai mută nimic."""
        for w, h in self.ECRANE:
            with self.subTest(ecran=(w, h)):
                cu, fara = self.r[(w, h, "cu")], self.r[(w, h, "fara")]
                self.assertEqual((cu["inceput"]["banda"]["h"], fara["inceput"]["banda"]["h"]), (58.5, 37.5))
                d = mutari(cu["inceput"], fara["inceput"])
                self.assertAlmostEqual(d["col"], 21, delta=0.2)
                self.assertAlmostEqual(d["moduri"], 21, delta=0.2)
                d2 = mutari(cu["program2"], fara["program2"])           # după întoarcerea pe „Planul observat”: grupul se vede, banda e la fel
                self.assertTrue(cu["program2"]["cu"]["vizibil"])
                self.assertEqual({k: v for k, v in d2.items() if k not in ("cine", "rezultat") and v > self.PRAG}, {})

    def test_s2_prima_interventie_nu_misca_pagina(self):
        """(4) Pe pagina abia deschisă: banda (58,5 px), coloana comenzii, butonul și `scrollY` sunt aceleași înainte de clic, la „Se trimite”,
        la „Cerere primită”, la ecou, la cel mai lung ecou și la cel mai lung mesaj al serverului."""
        for w, h in self.ECRANE:
            with self.subTest(ecran=(w, h)):
                p = self.r[(w, h, "cu")]["s2"]["pasi"]
                self.assertEqual(len(p), 6)
                self.assertEqual([x["banda_h"] for x in p], [58.5] * 6, p)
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
        """(20) Tasta 5 cu „Ce urmează” pe ecran: grupul nu mai are cutie, iar pagina e, cutie cu cutie, cea fără cheia `urmeaza`; un clic unde
        era butonul nu trimite nimic; la „Renunț”, grupul revine, armat."""
        for w, h in self.ECRANE:
            with self.subTest(ecran=(w, h)):
                c, fara = self.r[(w, h, "cu")]["confirmare"], self.r[(w, h, "fara")]
                self.assertEqual((c["inainte"]["vizibil"], c["inainte"]["banda_h"]), (True, 58.5))
                self.assertIsNone(c["rand"])
                self.assertIsNone(c["butoane"])
                self.assertEqual(c["banda_h"], 37.5)
                self.assertLessEqual(max(mutari(c["stare"], fara["preluare"]).values()), self.PRAG)
                self.assertEqual(c["trimise"], 0)
                self.assertEqual(c["inchisa"], {"vizibil": True, "dis": ["true", "true"], "banda_h": 58.5})
                self.assertEqual((c["trimise_imediat"], c["dupa_1s"]), (0, ["false", "false"]))

    def test_k4_dublul_clic_pe_un_cartonas_cat_banda_se_strange(self):
        """(K4) Pe pagina pe care nu s-a dat încă nicio comandă, la deschiderea confirmării banda se strânge cu 21 px și cartonașele urcă sub
        cursor (la 1366×641, sub cursor ajunge chiar „Da”). Al doilea clic al unui dublu clic (la 10 ms, la punct), în șase locuri pe înălțimea
        fiecărui cartonaș, nu nimerește niciun cartonaș și niciun buton al confirmării: confirmarea rămâne deschisă, pe modul primului clic, și
        nu pleacă nicio comandă. După 700 ms, cartonașele și confirmarea primesc din nou clicuri."""
        for w, h in self.ECRANE:
            k = self.r[(w, h, "cu")]["k4"]
            self.assertEqual((len(k["lista"]), k["comenzi"]), (24, 0))
            for x in k["lista"]:
                with self.subTest(ecran=(w, h), cartonas=x["k"], loc=x["f"]):
                    self.assertEqual((x["banda0"], x["banda1"]), (58.5, 37.5), x)        # banda chiar s-a strâns
                    self.assertEqual((x["t1"], x["c1"], x["d1"]), ("mod:" + x["k"], x["k"], True), x)
                    self.assertEqual((x["pe"], x["pe_confirm"]), ("none", "none"), x)
                    self.assertFalse(x["t2"].startswith("mod:"), x)
                    self.assertNotIn(x["t2"], ("da", "nu", "revino"), x)
                    self.assertEqual((x["c2"], x["deschisa"]), (x["k"], True), x)
            self.assertEqual((k["dupa"], k["revino"], k["confirm"]), ("auto", "auto", "auto"))

    def test_cele_cinci_nume(self):
        """(22) Cu fiecare dintre cele cinci nume și 399 s: anunțul pe un rând, banda la fel, butoanele în același loc."""
        for w, h in self.ECRANE:
            with self.subTest(ecran=(w, h)):
                n = self.r[(w, h, "cu")]["nume"]
                self.assertEqual(len(n), 5)
                self.assertEqual([x["randuri"] for x in n], [1] * 5, n)
                self.assertEqual([x["banda_h"] for x in n], [58.5] * 5, n)
                self.assertLessEqual(max(x["amana_st"] for x in n) - min(x["amana_st"] for x in n), self.PRAG, n)
                self.assertLess(max(x["w"] for x in n), n[0]["cine_dr"] - 22, n)       # anunțul încape sub „cine conduce”: coloana lui nu se lățește
                self.assertEqual(n[3]["text"], f"Urmează: verde pe Magheru–Catargiu, prin centru, în ≈399{NB}s.")

    def test_notele_din_locul_butoanelor(self):
        """(13) După codul din anunț: butonul ori nota care spune de ce lipsește; locul are aceeași lățime cu butonul și cu nota, #rezultat
        începe în același loc, banda rămâne 58,5 px."""
        for w, h in self.ECRANE:
            r = self.r[(w, h, "cu")]
            T, lista = r["texte"], r["coduri"]
            baza = lista[0]
            self.assertEqual((baza["amana"], baza["schimba"], baza["note"]), (f"Amână cu 15{NB}s", "Schimbă acum", {"amana": None, "schimba": None, "grup": None}))
            for x in lista:
                with self.subTest(ecran=(w, h), coduri=(x["ca"], x["cs"])):
                    self.assertEqual(x["banda_h"], 58.5, x)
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
        """(17) Cu fiecare mesaj al intervențiilor și al comenzii de la M3 în #rezultat, fără și cu „Reveniți la …”: banda nu e mai înaltă
        decât fără „Ce urmează” și nu iese lateral; niciun mesaj al intervențiilor nu ascunde butoanele; când sunt ascunse, anunțul rămâne, cu
        nota „fără butoane”, iar la mesajul următor butoanele revin, armate."""
        for w, h in ((1536, 730), (1366, 641), (1280, 720)):
            for varianta in ("fara_revino", "cu_revino"):
                m = self.r[(w, h, "cu")]["mesaje"][varianta]
                self.assertEqual(m["revino"], "Reveniți la „Comandă manuală”" if varianta == "cu_revino" else None)
                self.assertEqual(len(m["lista"]), 77)
                ascunse = []
                for x in m["lista"]:
                    with self.subTest(ecran=(w, h), varianta=varianta, mesaj=x["id"]):
                        self.assertLessEqual(x["h"], x["h_fara"] + self.PRAG, x)
                        self.assertFalse(x["lat"], x)
                        self.assertTrue(x["vizibil"], x)                       # anunțul rămâne și când butoanele lasă locul mesajului
                        if x["id"].startswith("cu_"):
                            self.assertEqual((x["fara_butoane"], x["butoane"], x["h"]), (False, [True, True], 58.5), x)
                            self.assertLessEqual(x["randuri"], 2, x)
                        if x["fara_butoane"]:
                            ascunse.append(x["id"])
                            self.assertEqual((x["butoane"], x["nota"]), ([False, False], "fără butoane"), x)
                            self.assertEqual(x["revin_dis"], ["true", "true"], x)      # revin armate
                        self.assertEqual(x["revin"], [True, True], x)
                if varianta == "cu_revino":
                    self.assertIn("m3_refuzata", ascunse)                      # paza chiar lucrează: mesajul cel mai lung al comenzii ascunde butoanele

    def test_latimi_mici(self):
        """(18) La 1200×720, 1024×768 și 390×844: nimic nu iese din pagină pe orizontală; anunțul și butoanele se văd și nu se suprapun; cu
        confirmarea deschisă, pagina e cea fără cheia `urmeaza`. Cu cât e banda mai înaltă cât se vede „Ce urmează” (abaterea declarată în
        specificație, § 5.5): pe pagina abia deschisă și după „Renunț”."""
        DECLARAT = {(1200, 720): (52.0, 52.0), (1024, 768): (29.0, 35.0), (390, 844): (50.3, 54.3)}
        for (w, h), (la_inceput, dupa_renunt) in DECLARAT.items():
            with self.subTest(ecran=(w, h)):
                cu, fara = self.m[(w, h, "cu")], self.m[(w, h, "fara")]
                for stare in ("program", "preluare", "renuntat", "interventie"):
                    self.assertLessEqual(cu[stare]["doc"]["sw"], cu[stare]["doc"]["cw"], stare)
                g = cu["program"]["cu"]
                self.assertTrue(g["vizibil"] and g["anunt"] and g["amana"]["arata"] and g["schimba"]["arata"], g)
                a, b = g["anunt"], g["butoane"]
                self.assertTrue(a["dr"] <= b["st"] + 0.5 or a["jos"] <= b["sus"] + 0.5, g)       # anunțul stă în stânga butoanelor ori deasupra lor
                self.assertGreaterEqual(a["st"], 0)
                self.assertLessEqual(b["dr"], w)
                self.assertFalse(cu["preluare"]["cu"]["vizibil"])
                self.assertLessEqual(max(mutari(cu["preluare"], fara["preluare"]).values()), self.PRAG)
                self.assertAlmostEqual(cu["program"]["banda"]["h"] - fara["program"]["banda"]["h"], la_inceput, delta=1.0)
                self.assertAlmostEqual(cu["renuntat"]["banda"]["h"] - fara["renuntat"]["banda"]["h"], dupa_renunt, delta=1.0)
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
                self.assertEqual(r["inainte"]["banda_h"], 58.5)
                self.assertEqual(r["pe_drum"]["trimise"], [["tip", "amana"]])            # cât prima e pe drum, a doua nu pleacă
                self.assertEqual((r["dupa_ecou"]["rezultat"], r["dupa_ecou"]["dis"]), (CU_SE_APLICA, ["true", "true"]))
                s = r["dublu_schimba"]
                self.assertEqual([(e["tip"], e["adevarat"], e["tinta"]) for e in s["evenimente"]], [("click", True, "cu-schimba"), ("click", True, "cu-schimba"), ("dblclick", True, "cu-schimba")])
                self.assertEqual(s["dupa"]["trimise"], [["tip", "amana"], ["tip", "schimba"]])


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
        """(K5) Cele trei locuri din care codul comenzii de la M3 cheamă „Ce urmează” prind orice eroare a lui."""
        sursa = C.VERSIUNI["curent"].read_text(encoding="utf-8")
        self.assertIn('try{ cuDeseneaza(s) }catch(e){ try{ $("banda").classList.remove("cu-vizibil","cu-fara-butoane","cu-tace") }catch(_){} }', sursa)
        self.assertIn('$("rezultat").className=cls||""; try{ cuPaza() }catch(e){} }', sursa)
        self.assertIn('$("da").onclick=()=>{ try{ cuAscunde() }catch(e){} const m=$("manual"); m.style.pointerEvents="none"; setTimeout(()=>{ m.style.pointerEvents="" },700); return trimite(modCerut,fazaCeruta) };', sursa)
        for nume in ("cuDeseneaza(", "cuPaza(", "cuAscunde("):           # în afara blocului „Ce urmează”, doar aceste trei chemări
            afara = sursa[:sursa.index("const cuNume=")] + sursa[sursa.index("function notaIstoric("):sursa.index('$("cu-loc-amana").dataset.lat')]
            self.assertEqual(afara.count(nume), 1, nume)


class TestServer(unittest.TestCase):
    def setUp(self):
        from romana.dashboard import server as S
        self.S = S
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, True)
        self.vechi = S.LIVE
        S.LIVE = self.d
        self.addCleanup(setattr, S, "LIVE", self.vechi)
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


if __name__ == "__main__":
    unittest.main()
