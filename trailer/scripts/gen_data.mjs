import fs from 'fs';
import {feature} from 'topojson-client';
import {geoMercator, geoPath} from 'd3-geo';
const topo = JSON.parse(fs.readFileSync(new URL(import.meta.resolve('es-atlas/es/municipalities.json'))));
const fc = feature(topo, topo.objects.municipalities);
const ali = {type:'FeatureCollection', features: fc.features.filter(f=>String(f.id).startsWith('03'))};
const W=980,H=1000;
const proj = geoMercator().fitSize([W,H], ali);
const path = geoPath(proj);
const munis = ali.features.map(f=>({id:f.id,name:f.properties.name,d:path(f),c:path.centroid(f).map(v=>+v.toFixed(1))}));
// pixels
const py = fs.readFileSync(new URL('../../src/alc_connect/banner_art.py', import.meta.url),'utf8');
const pixels = [...py.split('PIXELS = [')[1].matchAll(/"([^"]+)"/g)].map(m=>m[1]);
const pal = Object.fromEntries([...py.split('PIXELS')[0].matchAll(/"(\w)": \((\d+), (\d+), (\d+)\)/g)].map(m=>[m[1],`rgb(${m[2]},${m[3]},${m[4]})`]));
// glyphs -> pixel rows (6 px high)
const FONT={A:["▄▀▀▀▄","█▀▀▀█","▀   ▀"],L:["█    ","█    ","▀▀▀▀▀"],C:["▄▀▀▀▀","█    ","▀▄▄▄▄"],O:["▄▀▀▀▄","█   █","▀▄▄▄▀"],N:["█▄  █","█ ▀▄█","▀   ▀"],E:["█▀▀▀▀","█▀▀▀ ","▀▀▀▀▀"],T:["▀▀█▀▀","  █  ","  ▀  "]," ":["  ","  ","  "]};
function word(t){const lines=['','',''];for(const ch of t){for(let i=0;i<3;i++)lines[i]+=FONT[ch][i]+' ';}
 const rows=[];for(const l of lines){let top='',bot='';for(const c of l){top+=(c==='▀'||c==='█')?'X':'.';bot+=(c==='▄'||c==='█')?'X':'.';}rows.push(top,bot);}return rows;}
const out = {munis, W, H, pixels, pal, wordmark: word('ALC CONNECT')};
fs.writeFileSync(new URL('../assets/data.js', import.meta.url),'window.ALC='+JSON.stringify(out)+';');
console.log(munis.length, pixels.length, pixels[0].length, out.wordmark[0].length);
for (const n of ['Alacant','Alicante','Elx','Elche','Novelda','Aspe','Monforte','Elda','Petrer','Villena']) console.log(n, munis.filter(m=>m.name.includes(n)).map(m=>m.id+' '+m.name+' '+m.c));
