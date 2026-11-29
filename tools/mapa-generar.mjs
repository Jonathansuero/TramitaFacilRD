import fs from 'node:fs';
import {feature} from 'topojson-client';
import {geoMercator, geoPath} from 'd3-geo';
const W=6000, R=W/(2*Math.PI);
const proj=geoMercator().scale(R).translate([0,0]).precision(0.1);
const [x0,y0]=proj([-135,68]), [x1,y1]=proj([42,-38]);
proj.clipExtent([[x0,y0],[x1,y1]]);
const path=geoPath(proj).digits(1);
const load=f=>JSON.parse(fs.readFileSync('node_modules/world-atlas/'+f));
const t50=load('countries-50m.json'), t10=load('countries-10m.json'), t110=load('countries-110m.json');
const f50=feature(t50,t50.objects.countries).features, f10=feature(t10,t10.objects.countries).features;
const hi=new Set(['214','332']);
const mid=new Set(['250','840','724','380','756','630','192','388','044','308','028','659','662','670','052']);
const f110=feature(t110,t110.objects.countries).features;
const out={};
for(const f of f110){ if(hi.has(f.id)||mid.has(f.id)) continue; const d=path(f); if(d) out[f.id]=d; }
for(const f of f50){ if(!mid.has(f.id)) continue; const d=path(f); if(d) out[f.id]=d; }
for(const f of f10){ if(hi.has(f.id)){ out[f.id]=path(f);} }
console.log('paises',Object.keys(out).length,'DR',!!out['214'],'HT',!!out['332']);
const js=`/* Mapa real (Natural Earth vía world-atlas, dominio público). Proyección Mercator, ancho mundial ${W}. Generado por tools/mapa-generar.mjs — no editar a mano. */\nwindow.TF_MAPA=${JSON.stringify({W,paths:out})};\n`;
fs.writeFileSync('mapa-data.js',js);
console.log((js.length/1024).toFixed(0)+' KB');
