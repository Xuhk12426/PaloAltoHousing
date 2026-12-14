'use strict';
const D=JSON.parse(document.getElementById('payload').textContent);
const $=id=>document.getElementById(id);
const fmt=(n,d=0)=>Number(n).toLocaleString('en-US',{maximumFractionDigits:d});
const safe=(s)=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]);
const unset='Unavailable';
const text=v=>v==null?unset:safe(v);
const dot=(color)=>'<i class="dot" style="background:'+color+'"></i>';
const stat=(value,label)=>'<div class="stat"><strong>'+value+'</strong><small>'+label+'</small></div>';
const link=(url,title)=>'<a href="'+safe(url)+'" target="_blank" rel="noopener noreferrer">'+safe(title)+'</a>';
const house=D.housing, projects=house.projects, potential=house.potentialSites||[], dashboard=house.dashboard;
const sourceByKey=Object.fromEntries(D.sources.map(s=>[s.key,s]));
const count=(list,k)=>list.reduce((sum,item)=>sum+(item[k]||0),0);
const annualTotals=Object.fromEntries(['applications','entitled','permitted','completed'].map(k=>[k,count(house.annual,k)]));
let roads=[], roadsReady;
const mapOptions={roads,roadIndex:buildRoadIndex(roads),maxSpan:D.expandedRegionalModel?1.05:.64,water:D.context.water,places:D.context.places,boundary:house.boundary};
const atlas=new AtlasMap($('atlas-map'),{...mapOptions,view:housingView,onPick:p=>p.status==='potential'?selectPotential(p):selectProject(p,true)});
let selected=null,view='overview';

$('housing-stats').textContent=fmt(projects.length)+' developments · '+fmt(count(projects,'gross'))+' gross homes';
$('potential-sites').disabled=!potential.length;
const present=Object.keys(STATUS).filter(k=>projects.some(p=>p.status===k));
for(const k of present)$('stage').add(new Option(STATUS[k][0],k));
$('housing-legend').innerHTML='<strong>Recorded stage</strong>'+present.map(k=>'<span>'+dot(STATUS[k][1])+STATUS[k][0]+'</span>').join('')+'<span><i class="legend-line"></i>City limit</span>';

function updateList(){
  const q=$('query').value.trim().toLowerCase().split(/\s+/).filter(Boolean);
  let filtered=projects.filter(p=>q.every(word=>(p.address+' '+p.name+' '+p.docket.join(' ')).toLowerCase().includes(word))&&
    (!$('stage').value||$('stage').value===p.status)&&p.gross>=Number($('unit-filter').value)&&
    (!$('affordability').value||
      ($('affordability').value==='restricted'&&p.restricted>0)||
      ($('affordability').value==='market'&&p.restricted===0)||
      ($('affordability').value==='unknown'&&p.restricted==null)));
  $('results-count').textContent=filtered.length+' of '+projects.length;
  const list=$('project-list');
  list.replaceChildren();
  for(const p of filtered){
    const row=dom('button','project-row'+(p.id===selected?.id?' selected':''));
    row.dataset.project=p.id;
    row.innerHTML=dot(STATUS[p.status][1])+'<span><strong>'+safe(p.name)+'</strong><small>'+STATUS[p.status][0]+(p.restricted>0?' · '+fmt(p.restricted)+' restricted':'')+'</small></span><span class="amount">'+fmt(p.gross)+'</span>';
    row.onclick=()=>{selectProject(p,true)};
    list.append(row);
  }
  if(!filtered.length)list.append(dom('div','empty','No projects match these filters.'));
  atlas.markers=$('potential-sites').checked?filtered.concat(potential):filtered;
  const old=$('housing-legend').querySelector('.potential-key');
  if($('potential-sites').checked&&!old){const k=dom('span','potential-key');k.innerHTML='<i class="diamond"></i>Potential site';$('housing-legend').append(k)}
  if(!$('potential-sites').checked)old?.remove();
  atlas.selected=selected?.id;atlas.schedule();
}
for(const k of ['query','stage','unit-filter','affordability','potential-sites'])$(k).addEventListener('input',updateList);

function selectPotential(p){
  selected=p;
  const box=$('project-detail');
  box.hidden=false;
  box.innerHTML='<button class="close" aria-label="Close site details">×</button><div class="stage-tag"><i class="diamond"></i> Housing Element site</div><h2>'+safe(p.address)+'</h2>'+
    '<p>The August 2026 inventory assigns this parcel capacity for <strong>'+fmt(p.capacity)+' homes</strong>. The reviewed development records did not identify a corresponding formal application.</p>'+
    '<dl><dt>Parcel number</dt><dd>'+safe(p.parcel)+'</dd><dt>Existing use</dt><dd>'+safe(p.prior)+'</dd></dl><p>The city uses this planning capacity to assess where housing could fit. These homes are outside the atlas project totals and the traffic scenarios.</p>'+
    '<ul class="sources"><li>'+link(sourceByKey.element.url,'Housing Element and Appendix D')+'</li></ul>';
  box.querySelector('.close').onclick=()=>selectProject(null);
  atlas.focus(p.coordinates,.028,atlas.w>590?.16:0);updateList();
}
function selectProject(p,zoom=false){
  selected=p;
  const box=$('project-detail');
  box.hidden=!p;
  if(p){
    const breakdown=p.dashboardAffordability;
    const coverage=D.housingReconciliation;
    const included=coverage?.includes[p.name];
    const held=coverage?.held[p.name];
    const reassessed=included?'<p><strong>Reconciled scenario:</strong> '+fmt(included[0])+' modeled net homes'+
      (included[1]!==included[2]?' ('+fmt(included[1])+'–'+fmt(included[2])+' inventory estimate range)':'')+'. '+safe(included[3])+'</p>':
      held?'<p><strong>Reconciled scenario:</strong> '+safe(held)+'</p>':'';
    const affordability=breakdown?Object.entries({veryLow:'very low',low:'low',moderate:'moderate'}).filter(([k])=>breakdown[k]>0).map(([k,l])=>fmt(breakdown[k])+' '+l).join(', '):'';
    const lines=[
      ['Street address',p.address],['Coordinates',p.coordinates.slice().reverse().map(n=>n.toFixed(5)).join(', ')],
      ['Income limits',p.income],['Dashboard income tiers',affordability||null],['Above moderate / market',p.restricted==null?null:fmt(breakdown?.aboveModerate??p.gross-p.restricted)],
      ['Buildings / stories',[p.buildings,p.stories].map(v=>v??'—').join(' / ')],
      ['Applicant / developer',p.developer],['Prior use',p.prior],['Application',p.application],
      ['Entitlement',p.approval],['Building permit',p.permit],['Construction start',null],['Occupancy certificate',p.completed],
      ['Estimated completion',null],['City file numbers',p.docket.join(', ')||null]];
    box.innerHTML='<button class="close" aria-label="Close project details">×</button><div class="stage-tag">'+dot(STATUS[p.status][1])+STATUS[p.status][0]+'</div>'+
      '<h2>'+safe(p.name)+'</h2><div class="unit-grid">'+[['Gross homes',p.gross],['Income-restricted',p.restricted],['Net additions',p.net]].map(([l,n])=>'<div><b>'+(n===null?'—':fmt(n))+'</b><small>'+l+'</small></div>').join('')+'</div>'+
      '<p>'+safe(p.note||p.description)+'</p>'+reassessed+
      (p.note&&p.description?'<details><summary>City project description</summary><p>'+safe(p.description)+'</p></details>':'')+
      '<dl>'+lines.map(([label,v])=>'<dt>'+label+'</dt><dd>'+text(v)+'</dd>').join('')+'</dl>'+
      '<ul class="sources">'+p.links.map(a=>'<li>'+link(a.url,a.title)+'</li>').join('')+'</ul>'+
      '<p>'+(p.links.some(a=>/plan|rendering|drawing/i.test(a.title)&&a.url.includes('.pdf'))?'Linked city plans may include project imagery.':'Project image unavailable.')+'</p>'+
      '<button class="accent" id="locate-traffic">Locate in traffic map →</button>';
    box.querySelector('.close').onclick=()=>selectProject(null);
    box.scrollTop=0;
    $('locate-traffic').onclick=async()=>{
      await switchView('traffic');
      first.focus(p.coordinates,.08);updateTrafficMaps();
    };
    if(zoom)atlas.focus(p.coordinates,.032,atlas.w>590?.16:0);
  }
  updateList();
  if(p)$('project-list').querySelector('[data-project="'+p.id+'"]')?.scrollIntoView({block:'nearest'});
}

const scenarios=D.scenarios;
const periods=[...new Set(scenarios.map(s=>s.id.split('-')[0]))];
const percentage=s=>Number(s.id.split('-').at(-1));
const label=s=>s.id==='am-reconciled-100'?'Reconciled pipeline · '+fmt(s.allocation.units)+' net homes':s.id.includes('-expanded-')?'Expanded active pipeline · high case · '+percentage(s)+'%':percentage(s)===0?'Existing housing':percentage(s)+'% of verified homes';
let paintedLegend='',paintedClock='',lastRoadBin=-1;
let swapped=false,paloFocus=false,playbackFps=0;
const pairedMode=()=>mode==='split'||mode==='swipe';
let mode='diff',current=null,baseline=null,second=null,generation=0,time=3600,playing=false,lastTime=0,mapLink=false,segment=-1;
let qualityValue='auto',autoQuality=1;
const vehiclePreferenceKey='paloaltohousing.showVehicles.v1';
let vehiclesVisible=false;
try{vehiclesVisible=localStorage.getItem(vehiclePreferenceKey)==='true'}catch{}
$('show-vehicles').checked=vehiclesVisible;
window.vehicleQuality=()=>qualityValue==='auto'?autoQuality:Number(qualityValue);
function trafficStatus(message=''){
  $('traffic-status').textContent=message;
  $('traffic-status').hidden=!message;
}
function sync(from,to,v){
  if(!pairedMode()||mapLink||!to)return;
  mapLink=true;to.move(v,false,true);mapLink=false;
}
const first=new AtlasMap($('first-map'),{...mapOptions,view:regionView,onView:v=>sync(first,second,v),onPick:p=>selectTrafficSite(p),onRoad:selectRoad});
second=new AtlasMap($('second-map'),{...mapOptions,view:regionView,onView:v=>sync(second,first,v),onPick:p=>selectTrafficSite(p),onRoad:selectRoad});

function ensureRoads(){
  roadsReady??=(async()=>{
    if(!D.network){
      const response=await fetch(D.networkAsset);
      if(!response.ok)throw new Error('Map geometry unavailable');
      const stream=response.body.pipeThrough(new DecompressionStream('gzip'));
      D.network=await new Response(stream).json();
    }
    roads=geometry(D.network);
    const roadIndex=buildRoadIndex(roads);
    const bounds=roads.reduce((box,road)=>({west:Math.min(box.west,road.minX),east:Math.max(box.east,road.maxX),south:Math.min(box.south,road.minY),north:Math.max(box.north,road.maxY)}),
      {west:Infinity,east:-Infinity,south:Infinity,north:-Infinity});
    for(const map of [atlas,first,second]){
      map.roads=roads;map.roadIndex=roadIndex;
      if(D.expandedRegionalModel)map.bounds=bounds;
      map.invalidate();
    }
  })().catch(error=>{roadsReady=undefined;throw error});
  return roadsReady;
}

async function unpack(source){
  const encoded=Uint8Array.from(atob(source),c=>c.charCodeAt(0));
  const stream=new Blob([encoded]).stream().pipeThrough(new DecompressionStream('gzip'));
  return new DataView(await new Response(stream).arrayBuffer());
}
async function decodeFrameBytes(buffer,version){
  const f=new DataView(buffer),frames=[];let offset=0;
  while(offset<f.byteLength){const count=version===2?f.getUint32(offset,true):f.getUint16(offset,true);offset+=version===2?4:2;const width=version===2?8:6;if(count>(f.byteLength-offset)/width)throw new Error('Corrupt trajectory chunk');const frame=new Uint32Array(count*3);for(let i=0;i<count;i++){if(version===2){frame[i*3]=f.getUint32(offset,true);frame[i*3+1]=f.getUint16(offset+4,true);frame[i*3+2]=f.getUint16(offset+6,true)}else{frame[i*3]=f.getUint16(offset,true);frame[i*3+1]=f.getUint16(offset+2,true);frame[i*3+2]=f.getUint16(offset+4,true)}offset+=width}frames.push(frame)}
  return frames;
}
async function loadChunk(s,index){
  if(!vehiclesVisible||!s.fcdChunks||index<0||index>=s.fcdChunks.length||s.chunkReady?.[index])return;
  s.chunkReady??=[];s.chunkReady[index]=true;
  try{const response=await fetch(s.fcdChunks[index].url);if(!response.ok)throw new Error('Trajectory chunk unavailable');const compressed=await response.arrayBuffer();const stream=new Blob([compressed]).stream().pipeThrough(new DecompressionStream('gzip'));const frames=await decodeFrameBytes(await new Response(stream).arrayBuffer(),s.formatVersion);if(!vehiclesVisible){s.chunkReady[index]=false;return}s.trajectory??=new Array(s.frames);frames.forEach((frame,i)=>s.trajectory[s.fcdChunks[index].first+i]=frame);for(let i=0;i<s.fcdChunks.length;i++)if(Math.abs(i-index)>1&&s.chunkReady[i]){const firstFrame=s.fcdChunks[i].first;for(let j=firstFrame;j<firstFrame+s.fcdChunks[i].count;j++)s.trajectory[j]=undefined;s.chunkReady[i]=false}first.schedule();second.schedule()}catch(error){s.chunkReady[index]=false;throw error}
}
function releaseTrajectory(s){if(s?.fcdChunks){s.trajectory=new Array(s.frames);s.chunkReady=[]}else if(s?.fcd){s.trajectory=undefined;s.inlineReady=null}}
async function loadInlineTrajectory(s){if(!vehiclesVisible||!s?.fcd||s.trajectory?.some(Boolean))return;if(s.inlineReady)return s.inlineReady;s.inlineReady=(async()=>{const f=await unpack(s.fcd);const frames=await decodeFrameBytes(f.buffer,s.formatVersion);if(!vehiclesVisible){s.inlineReady=null;return}if(frames.length!==s.frames)throw new Error('Trajectory frame count mismatch');s.trajectory=frames;s.frameCounts=frames.map(frame=>frame.length/3);first.schedule();second.schedule()})();return s.inlineReady}
async function load(s){
  if(s.ready)return s.ready;
  s.ready=(async()=>{
    if(s.asset){const response=await fetch(s.asset);if(!response.ok)throw new Error('Scenario data unavailable');const compressed=await response.arrayBuffer();const stream=new Blob([compressed]).stream().pipeThrough(new DecompressionStream('gzip'));Object.assign(s,JSON.parse(await new Response(stream).text()))}
    s.formatVersion??=1;s.edgeFormatVersion??=1;
    const e=await unpack(s.edgeData);
    if(s.formatVersion!==1&&s.formatVersion!==2)throw new Error('Unsupported trajectory format '+s.formatVersion);
    if(s.edgeFormatVersion!==1&&s.edgeFormatVersion!==2&&s.edgeFormatVersion!==3)throw new Error('Unsupported edge measurement format '+s.edgeFormatVersion);
    let frameCounts=s.frameCounts||[];
    if(!s.fcdChunks){s.trajectory=undefined;s.chunkReady=[]}
    const intervals=[];
    let offset=0;
    for(const start of s.times){
      const speed=new Uint16Array(roads.length),seconds=new Uint32Array(roads.length);
      const entered=new Uint32Array(roads.length),departed=new Uint32Array(roads.length);
      const n=s.edgeFormatVersion===3?e.getUint32(offset,true):e.getUint16(offset,true);offset+=s.edgeFormatVersion===3?4:2;
      for(let i=0;i<n;i++,offset+=(s.edgeFormatVersion===3?18:s.edgeFormatVersion===2?16:10)){
        const id=s.edgeFormatVersion===3?e.getUint32(offset,true):e.getUint16(offset,true);
        if(id>=roads.length)throw new Error('Corrupt edge index');
        if(s.edgeFormatVersion===3){seconds[id]=e.getUint32(offset+4,true);speed[id]=e.getUint16(offset+8,true);entered[id]=e.getUint32(offset+10,true);departed[id]=e.getUint32(offset+14,true)}
        else if(s.edgeFormatVersion===2){seconds[id]=e.getUint32(offset+2,true);speed[id]=e.getUint16(offset+6,true);entered[id]=e.getUint32(offset+8,true);departed[id]=e.getUint32(offset+12,true)}
        else {seconds[id]=e.getUint16(offset+2,true);speed[id]=e.getUint16(offset+4,true);entered[id]=e.getUint16(offset+6,true);departed[id]=e.getUint16(offset+8,true)}
      }
      intervals.push({start,speed,seconds,entered,departed});
    }
    Object.assign(s,{frameCounts:s.frameCounts||frameCounts,intervals});
  })();
  return s.ready;
}
for(const p of periods)$('period').add(new Option(p==='am'?'Morning · 6:30–8:30 AM':'Evening · 3:30–5:30 PM',p));
function scenarioOptions(){
  const el=$('scenario'),before=el.value;
  const options=scenarios.filter(s=>s.id.startsWith($('period').value+'-')&&($('expanded-scenarios').checked||!s.id.includes('-expanded-'))).sort((a,b)=>percentage(a)-percentage(b));
  el.replaceChildren(...options.map(s=>new Option(label(s),s.id)));
  const preferred=$('period').value==='am'&&options.some(s=>s.id==='am-reconciled-100')?'am-reconciled-100':$('period').value+'-100';
  el.value=options.some(s=>s.id===before)?before:(options.find(s=>s.id===preferred)?.id||options.at(-1)?.id||'');
}
scenarioOptions();
async function setScenario(){
  const next=scenarios.find(s=>s.id===$('scenario').value);
  if(!next){
    trafficStatus('The regional SUMO results are unavailable in this export.');
    $('play').disabled=true;return;
  }
  const version=++generation;
  trafficStatus('Loading the precomputed SUMO results…');
  const base=scenarios.find(s=>s.id===$('period').value+'-0')||next;
  try{await Promise.all([load(next),load(base)])}
  catch(error){trafficStatus('This browser could not decode the simulation playback. Use a current Chrome, Edge, or Safari version.');return}
  if(version!==generation)return;
  trafficStatus();
  for(const item of scenarios)if(item!==next&&item!==base)releaseTrajectory(item);
  current=next;baseline=base;lastRoadBin=-1;
  $('time').max=String(current.last-current.first);
  time=Math.max(current.first,Math.min(time,current.last));
  $('play').disabled=false;
  renderMetrics();
  updateTrafficMaps();
}
$('expanded-scenarios').onchange=()=>{const previous=$('scenario').value;scenarioOptions();if(previous!==$('scenario').value)setScenario()};
$('period').onchange=()=>{scenarioOptions();setScenario()};
$('scenario').onchange=setScenario;
$('overlay').onchange=updateTrafficMaps;
$('quality').onchange=()=>{qualityValue=$('quality').value;updateTrafficMaps()};
$('show-vehicles').onchange=()=>{vehiclesVisible=$('show-vehicles').checked;try{localStorage.setItem(vehiclePreferenceKey,String(vehiclesVisible))}catch{}if(!vehiclesVisible)for(const item of scenarios)releaseTrajectory(item);updateTrafficMaps()};
$('mode').onclick=e=>{
  const button=e.target.closest('button[data-mode]');if(!button)return;
  mode=button.dataset.mode;
  $('traffic-maps').classList.toggle('swipe',mode==='swipe');
  $('swipe-control').hidden=mode!=='swipe';
  $('swap-maps').hidden=mode!=='split';
  if(pairedMode()){ $('second-wrap').hidden=false; second.move(first.view,false); }
  first.resize(); second.resize();
  for(const b of $('mode').querySelectorAll('button'))b.setAttribute('aria-pressed',String(b===button));
  updateTrafficMaps();
};
$('swap-maps').hidden=false;
$('swap-maps').onclick=()=>{swapped=!swapped;updateTrafficMaps()};
$('palo-focus').onclick=()=>{
  paloFocus=!paloFocus;
  $('palo-focus').textContent=paloFocus?'Regional view':'Palo Alto area';
  $('palo-focus').setAttribute('aria-pressed',String(paloFocus));
  first.move(paloFocus?housingView:regionView,true);
};
function revealBaseline(){
  $('traffic-maps').style.setProperty('--divider',$('swipe-divider').value+'%');
}
$('swipe-divider').oninput=revealBaseline;
$('swipe-reset').onclick=()=>{$('swipe-divider').value=50;revealBaseline();$('swipe-divider').focus()};
function intervalAt(s){
  const i=Math.min(s.intervals.length-1,Math.max(0,Math.floor((time-s.first)/s.interval)));
  return s.intervals[i];
}
function readableClock(){
  const start=$('period').value==='pm'?15*60:6*60;
  const minutes=start+Math.floor(time/60), hour=Math.floor(minutes/60), minute=minutes%60;
  return (hour%12||12)+':'+String(minute).padStart(2,'0')+(hour>=12?' PM':' AM');
}
const impactScales={speed:[10,'mph'],percent:[25,'%'],volume:[100,'vehicles'],travel:[30,'s']};
let impactState;
function impactValue(scenario,id,peak,interval){
  let exposure=0, weighted=0, entries=0, starts=0;
  for(const bin of peak?scenario.intervals:[interval]){
    exposure+=bin.seconds[id];
    weighted+=bin.seconds[id]*bin.speed[id];
    entries+=bin.entered[id];
    starts+=bin.departed[id];
  }
  const speed=exposure?weighted/exposure/10*.621371:null;
  return {speed,entries,starts,exposure,travel:speed>0&&roads[id].length>0?roads[id].length/(speed*.44704):null};
}
function impactResult(id,base,future,peak,metric,threshold){
  const a=impactValue(baseline,id,peak,base),b=impactValue(current,id,peak,future);
  const bins=scenario=>peak?scenario.intervals:[intervalAt(scenario)];
  const exposureFloor=(scenario,value)=>20*bins(scenario).filter(bin=>bin.seconds[id]>0).length;
  const usable=(scenario,value)=>value.exposure>=exposureFloor(scenario,value)&&value.entries+value.starts>=5;
  let before=a.speed,after=b.speed;
  if(metric==='travel'){before=a.travel;after=b.travel}
  if(metric==='volume'){before=a.entries+a.starts;after=b.entries+b.starts}
  if(before===null||after===null||(metric==='percent'&&before<=0)||
    !usable(baseline,a)||!usable(current,b))return {before,after,missing:true,a,b};
  const delta=metric==='percent'?100*(after-before)/before:after-before;
  const benefit=metric==='volume'||metric==='travel'?-delta:delta;
  const neutral=metric==='volume'?delta===0:Math.abs(b.speed-a.speed)<threshold;
  return {before,after,delta,benefit,neutral,a,b,
    deltaTravelTimeS:a.travel==null||b.travel==null?null:b.travel-a.travel};
}
function impactDelta(result,metric){
  const d=result.delta;
  return (d>0?'+':d<0?'−':'')+fmt(Math.abs(d),metric==='volume'?0:2)+' '+impactScales[metric][1];
}
function assignImpactPriorities(results,metric,raw,reliability){
  let maxExposure=1;
  for(const r of results)if(!r.missing)maxExposure=Math.max(maxExposure,Math.min(r.a.exposure,r.b.exposure));
  for(let id=0;id<results.length;id++){
    const r=results[id],audit=reliability?.edges?.[String(id)];
    r.reliability=audit||null;r.suppressed=Boolean(audit?.defaultMuted)&&metric!=='volume'&&!raw;
  }
  const signs=results.map(r=>r.missing||r.neutral||r.suppressed?0:Math.sign(r.benefit));
  for(let id=0;id<results.length;id++){
    const result=results[id];
    if(result.missing){result.priority=0;continue}
    const road=roads[id],impact=metric==='volume'?Math.abs(result.delta):Math.abs(result.deltaTravelTimeS||0);
    const magnitude=Math.log1p(impact);
    const exposure=Math.min(result.a.exposure,result.b.exposure);
    const traffic=.35+.65*Math.sqrt(Math.min(1,Math.log1p(exposure)/Math.log1p(maxExposure)));
    const length=.5+.5*Math.sqrt(Math.min(1,road.length/1000));
    const classWeight=[.76,.84,.93,1.04,1.17,1.32][road.cls]||.76;
    const neighbors=(road.neighbors||[]).filter(n=>!results[n].missing&&!results[n].neutral&&!results[n].suppressed);
    const same=neighbors.filter(n=>signs[n]===signs[id]).length;
    const continuity=neighbors.length ? .68+.32*same/neighbors.length : .82;
    // Score is only a display-priority heuristic: practical segment-time
    // effect × measured exposure × segment length × road class × local agreement.
    result.priority=magnitude*traffic*length*classWeight*continuity;
  }
}
function updateImpact(){
  const metric=$('impact-metric').value,peak=$('impact-window').value==='peak',threshold=Number($('impact-threshold').value);
  const raw=$('impact-raw').checked;
  const filter=$('impact-filter').value;
  const base=peak?baseline.intervals[0]:intervalAt(baseline),future=peak?current.intervals[0]:intervalAt(current);
  if(impactState?.current===current&&impactState.base===base&&impactState.future===future&&
    impactState.metric===metric&&impactState.peak===peak&&impactState.threshold===threshold&&impactState.raw===raw&&impactState.filter===filter)return;
  const results=roads.map((_,id)=>impactResult(id,base,future,peak,metric,threshold));
  const diagnosticMatch=current.id==='am-reconciled-100'&&$('period').value==='am'?D.impactReliability:null;
  assignImpactPriorities(results,metric,raw,diagnosticMatch);
  impactState={current,base,future,metric,peak,threshold,raw,filter,reliability:diagnosticMatch,results,scale:impactScales[metric][0],delta:r=>impactDelta(r,metric)};
  $('impact-threshold').disabled=metric==='volume';
  const sections=D.corridors.flatMap(c=>c.edges.map((id,i)=>({id,label:c.label+' · '+c.directions[i],...results[id]})));
  const groups=metric==='volume'?['Lower volume','Higher volume']:['Most improved','Most worsened'];
  const ranking=$('impact-ranking');
  ranking.innerHTML=groups.map((group,i)=>{
    const ranked=sections.filter(r=>!r.missing&&!r.neutral&&(i===0?r.benefit>0:r.benefit<0))
      .sort((a,b)=>b.priority-a.priority).slice(0,4);
    return '<strong>'+group+'</strong><ul>'+ (ranked.length?ranked.map(r=>'<li><button class="corridor-link" data-edge="'+r.id+'">'+safe(r.label)+' · '+impactDelta(r,metric)+'</button></li>').join(''):'<li>No measured sections above the cutoff</li>')+'</ul>';
  }).join('')+'<small>Ranks fixed directional corridor sections.</small>';
  ranking.querySelectorAll('button').forEach(button=>button.onclick=()=>{
    const id=Number(button.dataset.edge),p=roads[id].coords;
    first.focus([p[0],p[1]],.028);selectRoad(id);button.closest("details").open=false;
  });
  const [scale,unit]=impactScales[metric];
  const reliabilityNote=diagnosticMatch&&metric!=='volume'
    ? (raw?'Raw results shown, including seed-sensitive and short, low-exposure links.':'Dashed muted links are seed-sensitive or a specifically audited short, low-exposure fragment; select Raw results in Advanced Options to reveal them.')
    : 'No paired seed diagnostics cover most roads; untested links are not classified as reliable or unreliable.';
  const filterLabel={improvements:'Improvements only',deteriorations:'Deteriorations only',all:'All changes'}[filter];
  $('traffic-legend').innerHTML='<strong>Future minus baseline · '+(peak?'entire peak':'15 minutes')+' · '+filterLabel+'</strong>'+
    '<span class="impact-gradient"></span><small>'+ (metric==='volume'?'Green: fewer entries · red: more entries. Volume alone does not measure congestion.':'Green: faster · red: slower.')+
    ' Color and width cap at '+scale+' '+unit+'. Gray: unchanged · pale gray: other direction filtered · pale dotted: insufficient data · slate dashed: reliability-screened. The selected map filter changes visual emphasis only; regional statistics still include all roads and both directions. '+reliabilityNote+' Modeled differences only.</small>';
  if(segment>=0)selectRoad(segment);
}
for(const id of ['impact-metric','impact-window','impact-threshold','impact-raw','impact-filter'])$(id).onchange=updateTrafficMaps;
function updateTrafficMaps(){
  const compare=pairedMode();
  $('impact-controls').hidden=mode!=='diff';
  $('impact-filter-bar').hidden=mode!=='diff';
  $('impact-ranking').hidden=mode!=='diff';
  if(mode==='diff'&&current)updateImpact();
  else impactState=null;
  const reverse=mode==='split'&&swapped;
  $('second-wrap').hidden=!compare;
  const mark=(s)=>projects.filter(p=>p.id===selected?.id||($('overlay').checked&&s?.allocation.projects.some(([id])=>id===p.id)));
  function paint(map,s,tag,diff){
    if(!s)return;
    const prev=map.traffic;
    const measurement=intervalAt(s);
    const other=diff?intervalAt(baseline):null;
    if(prev!==measurement||map.impact!==(diff?impactState:null)||map.difference!==diff||other!==map.comparison)map.invalidate();
    const showFrames=vehiclesVisible;
    const frameIndex=Math.max(0,Math.min(s.frames-1,Math.floor((time-s.first)/s.stride))),chunkIndex=Math.floor(frameIndex/(s.chunkFrameCount||60));
    if(showFrames&&s.fcdChunks){loadChunk(s,chunkIndex).catch(error=>{trafficStatus('Vehicle positions could not load.')});if(s.fcdChunks[chunkIndex+1])loadChunk(s,chunkIndex+1).catch(()=>{})}
    if(showFrames&&s.fcd&&!s.fcdChunks)loadInlineTrajectory(s).catch(error=>{trafficStatus('Vehicle positions could not load.')});
    Object.assign(map,{traffic:measurement,comparison:other,difference:diff,impact:diff?impactState:null,selected:selected?.id,markers:mark(s),
      frames:showFrames?{list:s.trajectory||[],pos:(time-s.first)/s.stride,network:D.network,scenario:s}:null});
    tag.textContent=diff?'Traffic impact · future vs. baseline':label(s);
    map.schedule();
  }
  paint(first,compare&&!reverse?baseline:current,$('first-tag'),mode==='diff');
  if(compare)paint(second,reverse?baseline:current,$('second-tag'),false);
  $('time').value=time-(current?.first||1800);
  const stamp=readableClock();
  if(paintedClock!==stamp){$('clock').textContent=stamp;paintedClock=stamp}
  if(paintedLegend!==mode){
    paintedLegend=mode;
    if(mode!=='diff')$('traffic-legend').innerHTML=
    '<strong>15-minute speed vs. road limit</strong>'+[['Free flow',0],['Moderate',1],['Significant',2],['Severe',3]].map(([t,k])=>'<span>'+dot(SPEED_COLORS[k])+t+'</span>').join('');
  }

  const bin=current?intervalAt(current).start:-1;
  if(segment>=0&&lastRoadBin!==bin)selectRoad(segment);
  lastRoadBin=bin;
}
$('time').oninput=()=>{time=(current?.first||1800)+Number($('time').value);updateTrafficMaps()};
function togglePlay(force){
  playing=force??!playing;
  $('play').innerHTML=playing?'❚❚ <span>Pause</span>':'▸ <span>Play</span>';
  $('play').setAttribute('aria-label',playing?'Pause simulation':'Play simulation');
  if(playing){
    if(time>=current.last)time=current.first;
    playbackFps=0;lastTime=0;requestAnimationFrame(tick);
  }
}
function tick(now){
  if(!playing||!current)return;
  if(!lastTime){lastTime=now;requestAnimationFrame(tick);return}
  const speed=Number($('speed').value);
  time=Math.min(current.last,time+Math.min((now-lastTime)/1000,.12)*speed);
  const fps=1000/Math.max(1,now-lastTime);
  playbackFps=playbackFps?playbackFps*.9+fps*.1:fps;
  lastTime=now;updateTrafficMaps();
  if(time>=current.last)togglePlay(false);
  else requestAnimationFrame(tick);
}
$('play').onclick=()=>{if(current)togglePlay()};
function selectTrafficSite(p){
  $('road-panel').hidden=false;
  const count=current?.allocation.projects.find(([id])=>id===p.id)?.[1]||0;
  $('road-panel').innerHTML='<button class="close" aria-label="Close map information">×</button><strong>'+safe(p.name)+'</strong><p>'+fmt(count)+' modeled net homes in this scenario</p><button id="open-atlas-project">Open housing record</button>';
  $('road-panel').querySelector('.close').onclick=()=>selectRoad(-1);
  $('open-atlas-project').onclick=async()=>{await switchView('housing');selectProject(p,true)};
  segment=-1;
}
function selectRoad(id){
  segment=id;
  first.selectedRoad=id;first.invalidate();
  const box=$('road-panel');box.hidden=id<0;
  if(id<0||!current)return;
  const r=roads[id],a=intervalAt(baseline),b=intervalAt(current),limit=fmt(r.speed*.621371)+' mph';
  const v=m=>m.seconds[id]?fmt(m.speed[id]/10*.621371,1)+' mph · '+fmt(m.entered[id]+m.departed[id])+' entries':'No vehicle measurement';
  const firstPoint=[r.coords[0],r.coords[1]],lastPoint=[r.coords.at(-2),r.coords.at(-1)];
  const dx=(lastPoint[0]-firstPoint[0])*.795,dy=lastPoint[1]-firstPoint[1];
  const bearing=(Math.atan2(dx,dy)*180/Math.PI+360)%360;
  const direction=['N','NE','E','SE','S','SW','W','NW'][Math.round(bearing/45)%8];
  const heading='toward '+direction;
  const pct=(before,after)=>before>0?' ('+((after-before)/before*100>0?'+':'')+fmt((after-before)/before*100,1)+'%)':'';
  const value=(n,d=1,unit='')=>n==null?'Insufficient data':fmt(n,d)+unit;
  const roadLabel=safe(r.name||'Unnamed simulated road');
  if(mode==='diff'&&impactState){
    const {metric,peak,results}=impactState,result=results[id];
    const unit=metric==='percent'?'mph':impactScales[metric][1];
    const impactText=n=>n===null?'Unavailable':fmt(n,metric==='volume'?0:2)+' '+unit;
    const note=metric==='travel'?'Estimated from segment length and exposure-weighted speed.':metric==='volume'?'Directional edge entries plus vehicles that start on this segment.':'Speed weighted by vehicle exposure.';
    const aTime=result.a?.travel,bTime=result.b?.travel;
    const timeDiff=aTime!=null&&bTime!=null?bTime-aTime:null;
    const intervalRange=scenario=>{
      const readings=scenario.intervals.filter(bin=>bin.seconds[id]>0).map(bin=>bin.speed[id]/10*.621371);
      return readings.length?fmt(Math.min(...readings),1)+'–'+fmt(Math.max(...readings),1)+' mph across '+readings.length+' of '+scenario.intervals.length+' intervals':'No interval measurements';
    };
    const countA=(result.a?.entries||0)+(result.a?.starts||0),countB=(result.b?.entries||0)+(result.b?.starts||0);
    const shortTime=timeDiff==null?'unavailable':(timeDiff>0?'+':'')+fmt(timeDiff,1)+' seconds across this link';
    const shortNotice=r.length<100?'<p class="road-caution">This is a '+fmt(r.length)+' m modeled link. Its speed difference is specific to a short road section; the estimated time difference is '+shortTime+'. It is not a journey-time change.</p>':'';
    const defaultNotice=r.cls<=3&&r.speed>=90?'<p class="road-caution">The network may have assigned a default speed limit because an OpenStreetMap limit was unavailable. Treat the reference limit as uncertain; the measured SUMO speed is shown separately.</p>':'';
    const reliability=result.reliability;
    const reliabilityNotice=reliability?.defaultMuted
      ?'<p class="road-caution">The default map mutes this edge in the 3,725-home morning view. '+(reliability.defaultReason?safe(reliability.defaultReason)+'. ':'')+'The two diagnostic seeds produced '+fmt(reliability.seed367Mph,2)+' and '+fmt(reliability.seed368Mph,2)+' mph changes. '+(reliability.seedSensitive?'The change did not reproduce consistently. ':'')+
        (reliability.shortLowExposure?'This 6 m fragment also had only '+fmt(reliability.baselineExposure367)+' and '+fmt(reliability.baselineExposure368)+' baseline vehicle-seconds. ':'')+
        'Raw production measurements remain shown here; the local runs are diagnostics, not formal significance tests.</p>':'';
    box.innerHTML='<button class="close" aria-label="Close road information">×</button><strong>'+roadLabel+' · '+heading+'</strong><small>'+fmt(r.length)+' m directional segment · '+(peak?'entire peak period':'current 15-minute interval')+'</small>'+reliabilityNotice+shortNotice+defaultNotice+
      '<dl><dt>Selected impact measure</dt><dd>'+impactText(result.before)+' baseline → '+impactText(result.after)+' future · '+(result.missing?'insufficient data':impactDelta(result,metric))+'</dd>'+
      '<dt>Average speed</dt><dd>'+value(result.a?.speed,1,' mph')+' → '+value(result.b?.speed,1,' mph')+' · '+(result.a?.speed==null||result.b?.speed==null?'insufficient data':((result.b.speed-result.a.speed>0?'+':'')+fmt(result.b.speed-result.a.speed,1)+' mph'+pct(result.a.speed,result.b.speed)))+'</dd>'+
      (peak?'<dt>15-minute speed range</dt><dd>Baseline '+intervalRange(baseline)+' · future '+intervalRange(current)+'</dd>':'')+
      '<dt>Estimated link travel time</dt><dd>'+value(aTime,1,' s')+' → '+value(bTime,1,' s')+' · '+(timeDiff==null?'insufficient data':((timeDiff>0?'+':'')+fmt(timeDiff,1)+' s'+pct(aTime,bTime)))+'</dd>'+
      '<dt>Directional entries + starts</dt><dd>'+fmt(countA)+' baseline → '+fmt(countB)+' future'+pct(countA,countB)+'</dd>'+
      '<dt>Vehicle exposure</dt><dd>'+fmt(result.a?.exposure||0)+' s baseline · '+fmt(result.b?.exposure||0)+' s future</dd></dl><small>Lower travel time is generally preferable; higher speed usually indicates less congestion. Vehicle volume can rise or fall for different reasons. These are modeled segment measurements, not a full-trip forecast. '+note+' The exposure screen (at least five entries/starts and 20 vehicle-seconds per measured interval) is a measurement safeguard, not a confidence interval or significance test. Peak values combine eight 15-minute intervals; a peak average can conceal a short-lived queue wave.</small>';
    box.querySelector('.close').onclick=()=>selectRoad(-1);
    return;
  }
  box.innerHTML='<button class="close" aria-label="Close road information">×</button><strong>'+roadLabel+' · '+heading+'</strong><div>'+fmt(r.length)+' m · model reference speed '+limit+'</div><dl><dt>Existing housing</dt><dd>'+v(a)+'</dd><dt>'+label(current)+'</dt><dd>'+v(b)+'</dd></dl><small>Directional SUMO segment, current 15-minute interval. A model road limit can be inferred when OpenStreetMap has no posted limit.</small>';
  box.querySelector('.close').onclick=()=>selectRoad(-1);
}
const metricRows=[
  ['Trips scheduled','scheduled',0],['Trips inserted','departed',0],['Trips arrived','arrived',0],['Unfinished at end','unfinished',0],
  ['Still queued outside','neverInserted',0],['Routing failures','routingFailures',0],['Teleports','teleports',0],
  ['Mean completed-trip time · min','meanTripMins',2],['Mean completed-trip delay · min','meanDelayMins',2],['Mean road speed · mph','speedMph',2],['Vehicle miles','vmt',0],['Vehicle hours','vht',0]
];
function sectionSummary(scenario,id){
  const road=roads[id];
  const bins=scenario.intervals.map(bin=>({
    entries:bin.entered[id], starts:bin.departed[id],
    seconds:bin.seconds[id], speed:bin.speed[id]/36
  }));
  const sum=key=>bins.reduce((total,bin)=>total+bin[key],0);
  const seconds=sum('seconds');
  const distance=bins.reduce((total,bin)=>total+bin.speed*bin.seconds,0);
  const speed=seconds?distance/seconds:null;
  const travel=speed>0?road.length/speed:null;
  const limit=road.speed/3.6;
  return {bins,entries:sum('entries'),starts:sum('starts'),mph:speed===null?null:speed*2.236936,
    travel,delay:travel===null?null:Math.max(0,travel-road.length/limit),miles:distance/1609.344,
    slow:bins.filter(bin=>bin.seconds>0&&bin.speed<limit*.6).length*scenario.interval/60};
}
let corridorIndex=0;
function corridorTable(){
  return '<details><summary>Directional highway and arterial comparison</summary>'+
    '<label for="corridor">Road section</label><select id="corridor">'+
    D.corridors.map((c,i)=>'<option value="'+i+'">'+safe(c.label)+'</option>').join('')+
    '</select> <button id="corridor-focus">Zoom to section</button><div id="corridor-results"></div></details>';
}
function renderCorridor(){
  const target=$('corridor-results');
  if(!target)return;
  const corridor=D.corridors[corridorIndex];
  const hourCount=(current.last-current.first)/3600;
  const metrics=[['Entries','entries',0],['Entries/hour','rate',0],['Mean speed (mph)','mph',1],
    ['Estimated section time (sec)','travel',1],['Estimated delay (sec)','delay',1],
    ['Section vehicle miles','miles',1]];
  const values=corridor.edges.map(id=>[sectionSummary(baseline,id),sectionSummary(current,id)]);
  const chartMax=Math.max(1,...values.flat(2).flatMap(result=>result.bins.map(bin=>bin.entries)));
  target.innerHTML=values.map(([a,b],i)=>{
    a.rate=a.entries/hourCount;
    b.rate=b.entries/hourCount;
    const rows=metrics.map(([name,key,dp])=>{
      const x=a[key],y=b[key],valid=x!==null&&y!==null;
      const delta=valid?y-x:null;
      const value=n=>n===null?'—':fmt(n,dp);
      return '<tr><th scope="row">'+name+'</th><td>'+value(x)+'</td><td>'+value(y)+'</td><td>'+
        (valid?(delta>0?'+':'')+fmt(delta,dp)+(x>0?' / '+fmt(delta/x*100,1)+'%':''):'—')+'</td></tr>';
    }).join('');
    const bars=a.bins.map((bin,k)=>{
      const after=b.bins[k].entries;
      return '<div title="Bin '+(k+1)+': '+bin.entries+' → '+after+'"><i style="height:'+100*bin.entries/chartMax+'%"></i>'+
        '<i style="height:'+100*after/chartMax+'%"></i></div>';
    }).join('');
    return '<h3>'+safe(corridor.directions[i])+'</h3><table><thead><tr><th>Measure</th><th>Before</th><th>After</th><th>Δ / %</th></tr></thead><tbody>'+rows+'</tbody></table>'+
      '<p>Entries per '+current.interval/60+' min, shared scale 0–'+fmt(chartMax)+'. Blue baseline, teal selected.</p>'+
      '<div class="corridor-chart" aria-hidden="true">'+bars+'</div><details><summary>Chart values</summary><ol>'+
      a.bins.map((bin,k)=>'<li>'+fmt(bin.entries)+' → '+fmt(b.bins[k].entries)+'</li>').join('')+'</ol></details>';
  }).join('')+'<p>One directed SUMO edge per direction. Counts mark entries at its upstream end and omit starts on the edge. Opposing edges may differ in length and are compared only with the same edge in the other run. Estimated section time uses length ÷ exposure-weighted mean speed; delay is relative to the model road speed. Lower time and delay are better. Times are rounded to tenths of a second; on short links these are segment estimates, not full-journey time, and percentage changes can be sensitive to small baseline values. Trip purpose and Palo Alto entry or exit cannot be inferred from these counts.</p>';
}
function householdPanel(){
  return '<details><summary>Household demand and sensitivity</summary>'+
    '<p>These calculations estimate travel demand independently of the SUMO runs above. The three cases vary several assumptions together and are illustrative, without probability bounds.</p>'+
    '<label for="demand-homes">Additional homes</label><select id="demand-homes">'+
    Object.keys(D.householdDemand.casesByHomes).map(n=>'<option value="'+n+'">'+fmt(n)+
      (n==='4000'?' · hypothetical':n==='2831'?' · expanded high case':n==='2368'?' · verified':' · baseline')+'</option>').join('')+
    '</select><div id="demand-results"></div>'+
    '<p>Occupied homes = homes × occupancy. Peak commute vehicles = employed residents × attendance × departure share × vehicles per onsite worker. The vehicle conversion counts solo drivers and divides carpoolers by group size. Daily work travel includes two legs. Non-work legs are estimated separately by purpose.</p>'+
    '<p>Morning timing uses ACS home departure counts. Evening return timing, future job location, relocation, and non-work rates are sensitivity assumptions. Household vehicles are estimated availability and do not determine how many vehicles are on the road simultaneously.</p>'+
    '<p>'+link('https://censusreporter.org/tables/B08302/','ACS departure times')+' · '+
    link('https://censusreporter.org/tables/B08301/','ACS commute modes')+' · '+
    link('https://bats2019-2023.mtcanalytics.org/','MTC travel diary dashboard')+'</p></details>';
}
function renderHousehold(){
  const cases=D.householdDemand.casesByHomes[$('demand-homes').value];
  const measures=[
    ['Occupied homes',x=>x.occupiedHomes],['Estimated residents',x=>x.residents],
    ['Employed residents',x=>x.employedResidents],['Household vehicles (lower bound)',x=>x.householdVehicles],
    ['Daily person-trip legs',x=>x.dailyPersonTrips],['Daily vehicle-trip legs',x=>x.dailyVehicleTrips],
    ['Morning vehicle departures',x=>x.am.vehicleTrips],['Evening vehicle departures',x=>x.pm.vehicleTrips],
    ['Existing inbound workers relocating',x=>x.relocatingWorkers],
    ['Morning inbound vehicle legs replaced',x=>x.am.inboundReplaced],
    ['Morning local work vehicle legs',x=>x.am.localWork],['Morning outbound work vehicle legs',x=>x.am.outbound],
    ['Morning non-work vehicle legs',x=>x.am.other],['Morning net regional vehicle legs',x=>x.am.netVehicleTrips],
    ['Evening net regional vehicle legs',x=>x.pm.netVehicleTrips]
  ];
  $('demand-results').innerHTML='<table><thead><tr><th>Estimated measure</th><th>Lower</th><th>Central</th><th>Higher</th></tr></thead><tbody>'+
    measures.map(([name,get])=>'<tr><th scope="row">'+name+'</th>'+Object.values(cases).map(x=>'<td>'+fmt(get(x))+'</td>').join('')+'</tr>').join('')+
    '</tbody></table><p>Replacement assumes an existing long-distance commute is removed and counts shorter local auto work legs in the new household total. The 4,000-home case is a citywide sensitivity total with no assigned sites or simulated traffic results.</p>';
}
function renderMetrics(){
  const a=baseline.metrics,b=current.metrics,{allocation:h}=current;
  $('traffic-headline').innerHTML=stat(fmt(h.units),'Modeled net homes')+stat(fmt(h.occupied),'Estimated occupied')+stat(fmt(h.residents),'Estimated site residents');
  $('traffic-data').innerHTML='<h2>Existing vs. '+safe(label(current).toLowerCase())+'</h2>'+
    (h.relocationModel?'<p class="scenario-scope">'+fmt(h.projects.length)+' real sites · '+fmt(h.units)+' modeled net homes · '+fmt(h.changes.existingWorkersRelocated)+' work vehicle trips reassigned across the run. The inventory estimate spans '+fmt(h.coverageLow)+'–'+fmt(h.coverageHigh)+' net homes. The case retains the same regional population and work destinations.</p>':h.units?'<p class="scenario-scope">'+fmt(h.projects.length)+' real development sites · '+fmt(h.verifiedUnits??h.units)+' verified modeled net homes'+(h.estimatedUnits? ' · '+fmt(h.estimatedUnits)+' high-case estimated net homes (gross units assumed net; prior housing unknown)':'')+'. Completion share is applied to documented site capacity; the expanded case is bounded, not an official forecast.</p>':'')+
    '<table><thead><tr><th>Measure</th><th>Existing</th><th>Selected</th><th>Δ · %</th></tr></thead><tbody>'+
    metricRows.map(([label,key,dp])=>{const delta=b[key]-a[key],pct=a[key]?delta/a[key]*100:null;return '<tr><th scope="row">'+label+'</th><td>'+fmt(a[key],dp)+'</td><td>'+fmt(b[key],dp)+'</td><td>'+(delta>0?'+':'')+fmt(delta,dp)+' · '+(pct===null?'—':(pct>0?'+':'')+fmt(pct,1)+'%')+'</td></tr>'}).join('')+
    '</tbody></table><p>Road speed, miles and hours cover the displayed window. Trip time averages completed trips over the full run. Queued and unfinished demand limits the comparison.</p>'+
    (D.expandedRegionalModel?'<p>Vehicle playback uses '+fmt(100*current.captureProbability*(current.trajectoryShare??1),1)+'% of simulated vehicles sampled every '+current.stride+' seconds. All traffic statistics use complete simulation measurements.</p>':'')+
    corridorTable()+householdPanel()+'<details><summary>Housing and trip changes</summary><p>'+(D.expandedRegionalModel?fmt(h.changes.existingWorkersRelocated||0)+' existing work trips and '+fmt(h.changes.existingNonworkTripsRelocated||0)+' associated non-work trips were reassigned. Regional trip demand stays fixed.':fmt(h.changes.redirected||0)+' existing modeled inbound-worker car trips changed origin or mode. '+fmt(h.changes.removed||0)+' of these shifted out of the car-trip model. The selected scenario adds '+fmt((h.changes.newLocalWork||0)+(h.changes.newOutboundWork||0)+(h.changes.newLocalOther||0))+' car trips.')+'</p>'+
    (h.projects.length?'<ul>'+h.projects.map(([id,n])=>'<li>'+safe(projects.find(p=>p.id===id)?.name||id)+' · '+fmt(n)+'</li>').join('')+'</ul>':'<p>Baseline keeps existing housing.</p>')+'</details>';
  $('corridor').value=String(corridorIndex);
  $('corridor').onchange=()=>{corridorIndex=Number($('corridor').value);renderCorridor()};
  $('corridor-focus').onclick=()=>first.focus(D.corridors[corridorIndex].near,.075);
  renderCorridor();
  $('demand-homes').value=String(D.householdDemand.casesByHomes[h.units]?h.units:2368);
  $('demand-homes').onchange=renderHousehold;
  renderHousehold();
}
async function switchView(name){
  if(view!==name&&playing)togglePlay(false);
  view=name;
  for(const lid of ['overview','housing','traffic','method'])$(lid).hidden=lid!==name;
  for(const b of document.querySelectorAll('.mast button')){
    if(b.dataset.view===name)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current');
  }
  window.scrollTo(0,0);
  if(name==='traffic'||name==='housing'){
    try{await ensureRoads()}
    catch{
      $('geometry-status').hidden=false;
      if(name==='traffic')trafficStatus('The map could not load. Return to the Overview or select Traffic map to try again.');
      return;
    }
    $('geometry-status').hidden=true;
    if(view!==name)return;
    if(name==='housing')atlas.resize();
    else{
      first.resize();second.resize();
      if(!current||current.id!==$('scenario').value)await setScenario();else updateTrafficMaps();
    }
  }
}
const toolbarMenus=document.querySelectorAll('.toolbar-menu');
document.addEventListener('click',event=>{
  for(const menu of toolbarMenus){
    if(!menu.contains(event.target))menu.open=false;
  }
});
for(const menu of toolbarMenus){
  menu.addEventListener('keydown',event=>{
    if(event.key==='Escape'){menu.open=false;menu.querySelector('summary').focus()}
  });
}
document.addEventListener('click',e=>{const btn=e.target.closest('button[data-view]');if(btn)switchView(btn.dataset.view)});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&view==='housing'&&selected)selectProject(null)});
updateList();
