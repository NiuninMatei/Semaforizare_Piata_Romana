@echo off
rem Reface reteaua din extrasul OSM data\osm\romana_bbox.osm.xml.gz si rescrie fisierele publicate sumo\net\romana.net.xml, tls_actuated.add.xml si network_info.json.
rem Reteaua geamanului corectat (romana_v2.net.xml) se face apoi din ea: python -m romana.network.retea_v2. Readucere: git checkout -- sumo/net
call "%~dp0_mediu.bat"
python -m romana.network.build_network
pause
