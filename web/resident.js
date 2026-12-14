'use strict';

{
  const insights = D.resident;
  if (insights) {
    const routeOptions = insights.routes.filter(route => {
      return ['am', 'pm'].some(period => {
        const start = route.scenarios[period+'-0'];
        const end = route.scenarios[period+'-100'];
        return start?.minutes != null && end?.minutes != null;
      });
    });
    const round = (value, digits=0) => Number(value.toFixed(digits));
    const signed = (value, digits=1) => {
      const rounded = round(value,digits);
      return (rounded>0?'+':rounded<0?'−':'')+fmt(Math.abs(rounded),digits);
    };
    const percent = (before, after) => before ? (after-before)/before*100 : null;
    const change = (before, after, unit='', decimals=1) => before==null || after==null ? '—' :
      signed(after-before,decimals)+unit+(before ? ' ('+signed(percent(before,after),2)+'%)':'');
    const show = (value, decimals=1) => value==null ? '—' : fmt(value,decimals);
    const runs = Object.fromEntries(insights.runs.map(run=>[run.id,run]));
    function speedChange(item) {
      const a=item.values['am-0'].mph, b=item.values[morningId].mph;
      return a==null||b==null?null:b-a;
    }
    const morningId=runs['am-reconciled-100']?'am-reconciled-100':'am-100';
    const names = {
      'am-0':'Existing housing','pm-0':'Existing housing','am-25':'25% verified',
      'am-50':'50% verified','am-75':'75% verified','am-100':'100% verified',
      'am-expanded-100':'Earlier expanded high estimate','am-reconciled-100':'Reconciled pipeline','pm-100':'100% verified'
    };
    const highlights = [['US 101 · Palo Alto','Northbound'],['SR 237 · Sunnyvale','Eastbound'],['CA 85 · Sunnyvale','Northbound']].map(
      ([corridor,direction])=>insights.screenlines.find(probe=>probe.corridor===corridor&&probe.direction===direction)
    );
    const rows = (caption, headers, values) => '<div class="resident-grid-scroll" role="region" tabindex="0" aria-label="'+safe(caption)+'"><table><caption class="visually-hidden">'+safe(caption)+'</caption><thead><tr>'+
      headers.map(header=>'<th scope="col">'+header+'</th>').join('')+'</tr></thead><tbody>'+
      values.map(row=>'<tr><th scope="row">'+row[0]+'</th>'+row.slice(1).map(cell=>'<td>'+cell+'</td>').join('')+'</tr>').join('')+
      '</tbody></table></div>';

    const period = $('drive-period');
    const scenario = $('drive-scenario');
    const origin = $('drive-origin');
    const destination = $('drive-destination');
    const preferred = $('drive-preferred');
    const originSearch = $('drive-origin-search');
    const destinationSearch = $('drive-destination-search');
    const runId = () => scenario.value;
    const baselineId = () => period.value+'-0';
    let geographicRoutes=null,geographicRouteById=null,geographicRoutesPromise=null;
    let geographicControlsInitialized=false;
    const selectedRoute = () => geographicRoutes
      ? geographicRouteById.get(origin.value+'|'+destination.value+'|'+preferred.value)
      : routeOptions.find(route=>route.id===destination.value);
    const compare = (data) => [data[baselineId()],data[runId()]];
    let annualChange = null;
    let corridorChart = 0;

    function drawPreview(canvas, route) {
      const width = canvas.clientWidth, height = canvas.clientHeight;
      if (!width || !height) return;
      const dpr = Math.min(devicePixelRatio||1,2);
      canvas.width=width*dpr; canvas.height=height*dpr;
      const ctx=canvas.getContext('2d');
      ctx.scale(dpr,dpr);
      const bounds = route ? route.points.reduce((box,[x,y])=>[
        Math.min(box[0],x),Math.min(box[1],y),Math.max(box[2],x),Math.max(box[3],y)
      ],[Infinity,Infinity,-Infinity,-Infinity]) : [-122.234,37.304,-121.876,37.534];
      const [left,bottom,right,top] = bounds;
      const scale = Math.min((width-36)/Math.max((right-left)*.795,.02),(height-(route?82:22))/Math.max(top-bottom,.025));
      const project = (x,y) => [width/2+(x-(left+right)/2)*scale*.795,height/2-(y-(bottom+top)/2)*scale-(route?14:0)];
      function path(points) {
        points.forEach(([x,y],index)=>ctx[index?'lineTo':'moveTo'](...project(x,y)));
      }
      ctx.fillStyle='#e9eeea';
      ctx.fillRect(0,0,width,height);
      ctx.fillStyle='#cce1e4';
      for (const polygon of D.context.water) {
        ctx.beginPath();
        for (const ring of polygon) {path(ring);ctx.closePath()}
        ctx.fill('evenodd');
      }
      ctx.lineWidth=route?4:2.7;
      ctx.lineJoin='round';ctx.lineCap='round';
      ctx.strokeStyle=route?'#167365':'#5e8c83';
      for (const line of route?[route]:insights.routes) {ctx.beginPath();path(line.points);ctx.stroke()}
      function place(name,x,y,color) {
        const [px,py]=project(x,y);
        if (px<4||px>width-4||py<13||py>height-12) return;
        ctx.beginPath();ctx.arc(px,py,route?4:3,0,Math.PI*2);
        ctx.fillStyle=color;ctx.fill();
        ctx.font='700 11px system-ui';
        ctx.textAlign=px>width*.67?'right':'left';
        const offset=px>width*.67?-6:6;
        ctx.strokeStyle='#e9eeea';ctx.lineWidth=3.5;ctx.strokeText(name,px+offset,py-5);
        ctx.fillText(name,px+offset,py-5);
      }
      if (route) {
        place('Start',...route.points[0],'#145954');
        place('End',...route.points.at(-1),'#145954');
      } else {
        for (const [name,x,y] of [
          ['Redwood City',-122.215,37.492],['Palo Alto',-122.151,37.435],['Sunnyvale',-122.04,37.386],
          ['Fremont',-121.948,37.524],['Milpitas',-121.92,37.427],['San José',-121.908,37.333]
        ]) place(name,x,y,name==='Palo Alto'?'#185c51':'#3d5e64');
        for(const item of highlights){
          const [x,y]=project(...item.near);
          ctx.beginPath();ctx.arc(x,y,5,0,Math.PI*2);
          const delta=speedChange(item);
          ctx.fillStyle=delta==null||Math.abs(delta)<.005?'#60716c':delta>0?'#16715d':'#a4432b';
          ctx.strokeStyle='#f8f9f5';ctx.lineWidth=2;ctx.fill();ctx.stroke();
        }
      }
    }

    function renderHeadline() {
      const am = [runs['am-0'].metrics,runs[morningId].metrics];
      const pm = [runs['pm-0'].metrics,runs['pm-100'].metrics];
      const morning = percent(am[0].vht,am[1].vht);
      const evening = percent(pm[0].vht,pm[1].vht);
      const homes=fmt(runs[morningId].allocation.units);
      $('resident-morning-case').textContent=names[morningId]+' · '+homes+' homes';
      $('resident-finding').innerHTML='<strong>'+homes+' modeled net homes in the morning housing case.</strong> Across the modeled region, time spent on the road '+(morning>=0?'rose ':'fell ')+fmt(Math.abs(morning),2)+'% compared with existing housing. In the separate evening case with 2,368 homes, it '+(evening>=0?'rose ':'fell ')+fmt(Math.abs(evening),2)+'%. Changes vary by road and direction.';
      const timing=D.relocationSensitivity?.['observed-window']?.relativeToBaseline;
      const miles=percent(am[0].vmt,am[1].vmt);
      if(timing&&timing.vht*morning<0&&timing.vmt*miles<0){
        $('resident-finding').insertAdjacentHTML('beforeend',' The Census departure-share case reverses both morning results for vehicle miles and hours.');
      }
      if(D.caltransAudit?.sites.some(site=>site.signedDifferencePercent < -50)){
        $('resident-finding').insertAdjacentHTML('beforeend',' The baseline substantially undercounts observed traffic at one SR 237 site.');
      }
      $('resident-snapshot').innerHTML=highlights.map(item=>{
        const value=speedChange(item);
        return '<div><strong class="'+(value>0?'better':value<0?'worse':'unchanged')+'">'+(value==null?'Insufficient data':signed(value,2)+' mph')+'</strong><span>'+safe(item.corridor)+'<br>'+safe(item.direction)+'</span></div>';
      }).join('');
      drawPreview($('resident-region'));
    }

    function setOrigin() {
      const available = routeOptions.filter(route=>route.from===origin.value);
      const previous = destination.value;
      destination.replaceChildren(...available.map(route=>new Option(route.to+' via '+route.road,route.id)));
      if (available.some(route=>route.id===previous)) destination.value=previous;
    }

    function setPeriod() {
      const list = insights.runs.filter(run=>run.id.startsWith(period.value+'-')&&!run.id.endsWith('-0'));
      const previous = scenario.value;
      scenario.replaceChildren(...list.map(run=>new Option(fmt(run.allocation.units)+' homes · '+names[run.id],run.id)));
      scenario.value = list.some(run=>run.id===previous)?previous:period.value==='am'?morningId:'pm-100';
    }

    function updateAnnual() {
      const output=$('drive-annual');
      if (annualChange===null) {
        const route=selectedRoute();
        output.textContent=geographicRoutes&&route?.comparisons?.[runId()]
          ? 'No full-trip annual estimate (partial stretch only)'
          : 'Annual estimate unavailable';
        return;
      }
      const days=Math.min(14,Math.max(0,Math.floor(Number($('drive-days').value))));
      const weeks=Math.min(52,Math.max(0,Math.floor(Number($('drive-weeks').value))));
      const hours=round(Math.abs(annualChange)*days*weeks/60,1);
      output.textContent=hours ? fmt(hours,1)+' hours '+(annualChange<0?'less':'more')+' per year' : '0 hours per year at this pace';
    }

    function binName(index) {
      const start = (period.value==='am'?390:930)+index*15;
      const clock = minutes=>Math.floor(minutes/60)%12+':'+String(minutes%60).padStart(2,'0');
      return clock(start)+'–'+clock(start+15)+(period.value==='am'?' AM':' PM');
    }

    function renderDrive() {
      if (geographicRoutes) return renderGeographicDrive();
      const route = selectedRoute();
      if (!route) return;
      const [a,b]=compare(route.scenarios);
      const complete = a.minutes!==null && b.minutes!==null;
      const unusual = complete && Math.min(a.mph,b.mph)<5;
      annualChange=complete&&!unusual?round(b.minutes-a.minutes,2):null;
      const result=$('drive-readout');
      const title='<h3>'+safe(route.road)+' · '+fmt(route.miles,2)+' miles of modeled roadway</h3>';
      const note=complete ? '<div class="time-pair"><span>Existing housing<strong>'+fmt(a.minutes,2)+' min</strong></span><span>Selected housing case<strong>'+fmt(b.minutes,2)+' min</strong></span></div>' : '';
      if (!complete) {
        result.innerHTML=title+'<p class="resident-delta unchanged">Too little route data</p><p class="resident-small">At least one segment lacks enough measured traffic in this comparison. The corridor table can still show counts at specific points.</p>';
      } else if (unusual) {
        result.innerHTML=title+'<p class="resident-delta unchanged">Severe modeled slowdown</p>'+note+'<p class="resident-small">The implied route speed falls below 5 mph in at least one case. The simulated data is shown above. The yearly calculator is paused because this estimate is especially sensitive to very slow segments.</p>';
      } else {
        const delta=annualChange;
        const wording = delta ? fmt(Math.abs(delta),2)+' min '+(delta < 0?'faster':'slower') : 'No change at this precision';
        const pct = delta ? ' ('+signed(percent(a.minutes,b.minutes),2)+'%)' : '';
        let practical = 'Estimate sums segment travel times from the peak’s average modeled speeds.';
        if (delta && period.value==='pm') practical+=' With the same departure, you would reach the modeled endpoint about '+fmt(Math.abs(delta),2)+' minutes '+(delta<0?'earlier.':'later.');
        result.innerHTML=title+'<p class="resident-delta '+(delta<0?'better':delta>0?'worse':'unchanged')+'">'+wording+pct+'</p>'+note+'<p class="resident-small">'+practical+'</p>';
      }
      $('drive-bins').innerHTML='<p class="resident-small">Times are in minutes and use the measured speeds within each interval along the same route. A dash means a segment lacks usable measurements.</p>'+
        rows('Fixed-route times by interval',['15-minute interval','Existing housing','Selected housing case','Difference'],
          a.bins.map((minutes,i)=>[binName(i),show(minutes,2),show(b.bins[i],2),change(minutes,b.bins[i],' min',2)]));
      $('drive-on-map').onclick=()=>openTraffic(a.probe,route.points[Math.floor(route.points.length/2)]);
      updateAnnual();
      drawPreview($('resident-drive'),route);
    }

    function renderGeographicDrive() {
      const route=selectedRoute();
      const result=$('drive-readout');
      if(!route){
        annualChange=null;updateAnnual();drawPreview($('resident-drive'));
        const same=origin.value&&origin.value===destination.value;
        result.innerHTML='<p class="resident-delta unchanged">'+(same?'Choose two different areas':'No connected route for these choices')+'</p><p class="resident-small">'+(same?'A route needs distinct start and end areas.':'Try another area pair or clear one of the searches. This directory covers selected modeled areas, not every address.')+'</p>';
        $('drive-bins').innerHTML='';$('drive-on-map').disabled=true;return;
      }
      $('drive-on-map').disabled=false;
      const a=route.scenarios[baselineId()]?.peak,b=route.scenarios[runId()]?.peak;
      const complete=a?.minutes!=null&&b?.minutes!=null;
      const stretch=route.comparisons?.[runId()];
      const coverage=(x)=>x?fmt(x.coverage)+' of '+fmt(x.segments)+' links ('+fmt((x.distanceCoverage||0)*100,1)+'% of road distance)':'No measurement data';
      const access='<p class="resident-small">Modeled access: '+safe(route.fromAccess.road)+' near '+safe(geographicRouteById.locations.get(route.fromId).name)+' ('+fmt(route.fromAccess.offsetM)+' m from the area reference) → '+safe(route.toAccess.road)+' near '+safe(geographicRouteById.locations.get(route.toId).name)+' ('+fmt(route.toAccess.offsetM)+' m from its reference).</p>';
      const choice=route.preference==='any'?'Automatic free-flow path':safe(route.preferenceLabel);
      const lines='<p class="resident-small"><strong>'+choice+':</strong> '+safe(route.road)+'. '+fmt(route.miles,2)+' network miles along '+fmt(route.edges.length)+' connected directional road sections. The shown access offsets are approximate straight-line distances from each area reference; the route is not door-to-door.</p>';
      const featured=route.id==='san-jose-downtown|sunnyvale-downtown|any';
      const title=(featured?'<p class="resident-small"><strong>Example benefiting commute · not a regional average.</strong></p>':'')+
        '<h3>'+safe(geographicRouteById.locations.get(route.fromId).name)+' → '+safe(geographicRouteById.locations.get(route.toId).name)+'</h3>';
      if(complete){
        const delta=b.minutes-a.minutes;annualChange=round(delta,2);
        const pct=percent(a.minutes,b.minutes);
        const wording=Math.abs(delta)<.005?'No change at this precision':fmt(Math.abs(delta),2)+' min '+(delta<0?'faster':'slower');
        const reliability=route.miles<2?'This is a short modeled corridor; small access differences may matter.':'This is an access-to-access modeled route, not door-to-door navigation.';
        result.innerHTML=title+'<p class="resident-delta '+(delta<0?'better':delta>0?'worse':'unchanged')+'">'+wording+(pct==null?'':' ('+signed(pct,1)+'%)')+'</p>'+
          '<div class="time-pair"><span>Existing housing<strong>'+fmt(a.minutes,2)+' min</strong></span><span>Selected housing<strong>'+fmt(b.minutes,2)+' min</strong></span></div>'+lines+access+
          '<p class="resident-small">Lower travel time is generally preferable. '+reliability+' Fixed peak-period speed averages are applied to the same route; actual departure-time routing and independent significance testing are not available.</p>';
      } else {
        annualChange=null;
        if(stretch){
          const delta=stretch.afterMinutes-stretch.beforeMinutes;
          const wording=Math.abs(delta)<.005?'No change at this precision':fmt(Math.abs(delta),2)+' min '+(delta<0?'faster':'slower');
          const pct=stretch.beforeMinutes?(stretch.afterMinutes-stretch.beforeMinutes)/stretch.beforeMinutes*100:null;
          const endpoint=stretch.fromRoad==='Unnamed road'&&stretch.toRoad==='Unnamed road'
            ? '' : ' ('+safe(stretch.fromRoad)+' → '+safe(stretch.toRoad)+')';
          result.innerHTML=title+'<p class="resident-small"><strong>Measured road stretch · '+fmt(stretch.miles,2)+' mi</strong></p>'+
            '<p class="resident-delta '+(delta<0?'better':delta>0?'worse':'unchanged')+'">'+wording+(pct==null?'':' ('+signed(pct,1)+'%)')+'</p>'+
            '<div class="time-pair"><span>Existing housing<strong>'+fmt(stretch.beforeMinutes,2)+' min</strong></span><span>Selected housing case<strong>'+fmt(stretch.afterMinutes,2)+' min</strong></span></div>'+lines+access+
            '<p class="resident-small">Compared the same continuous links'+endpoint+', which cover '+fmt(stretch.routeShare*100,1)+'% of this route. Every displayed link passes the traffic-observation screen in both cases; the least-observed section has '+fmt(stretch.minEntries)+' entries and '+fmt(stretch.minExposureS)+' vehicle-seconds. The remaining route sections do not have enough measurements, so this is a road-stretch time, not a full-journey estimate.</p>';
        }else{
          result.innerHTML=title+'<p class="resident-delta unchanged">No sufficiently long measured stretch</p>'+lines+access+
            '<p class="resident-small">The route is connected, but the retained simulation does not have a continuous 0.25-mile section with enough observations in both cases. Existing housing: '+coverage(a)+'. Selected housing: '+coverage(b)+'. No time is extrapolated across unmeasured links.</p>';
        }
      }
      const baseProbe=route.scenarios[baselineId()]?.peak, futureProbe=route.scenarios[runId()]?.peak;
      const scenarioText=(x)=>x?fmt(x.probeEntries)+' midpoint-edge crossings; '+fmt((x.distanceCoverage||0)*100,1)+'% of path distance measured':'No measurement';
      const routeBins=route.scenarios[baselineId()]?.bins||[],futureBins=route.scenarios[runId()]?.bins||[];
      $('drive-bins').innerHTML='<p class="resident-small">Full-route times appear only when every section meets the existing exposure screen. Coverage is shown by link count and share of modeled road distance. A row marked unavailable means coverage was incomplete, not unchanged traffic.</p>'+
        rows('Fixed route times by interval',['15-minute interval','Existing housing','Selected housing','Difference','Measured sections'],
          routeBins.map((minutes,i)=>{
            const next=futureBins[i];const ac=route.scenarios[baselineId()].binCoverage[i],bc=route.scenarios[runId()].binCoverage[i];
            const textValue=(v,c)=>v==null?'Unavailable ('+c+'/'+route.edges.length+')':fmt(v,2)+' min';
            return [binName(i),textValue(minutes,ac),textValue(next,bc),minutes==null||next==null?'—':change(minutes,next,' min',2),fmt(ac)+' / '+fmt(bc)];
          }))+'<p class="resident-small">Peak midpoint volumes: '+scenarioText(baseProbe)+' · '+scenarioText(futureProbe)+'.</p>';
      $('drive-on-map').onclick=()=>openTraffic(route.probe,route.points[Math.floor(route.points.length/2)],route);
      updateAnnual();drawPreview($('resident-drive'),route);
    }

    async function ensureGeographicRoutes(){
      if(geographicRoutes)return geographicRoutes;
      if(geographicRoutesPromise)return geographicRoutesPromise;
      geographicRoutesPromise=(async()=>{
        let data;
        if(D.geographicRoutesGzip){
          const bytes=Uint8Array.from(atob(D.geographicRoutesGzip),c=>c.charCodeAt(0));
          const stream=new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'));
          data=JSON.parse(await new Response(stream).text());
        }else if(D.geographicRoutesAsset){
          const response=await fetch(D.geographicRoutesAsset);
          if(!response.ok)throw new Error('Geographic route directory unavailable');
          const stream=response.body.pipeThrough(new DecompressionStream('gzip'));
          data=JSON.parse(await new Response(stream).text());
        }else throw new Error('Geographic route directory missing');
        geographicRoutes=data;
        geographicRouteById=new Map(data.routes.map(route=>[route.id,route]));
        geographicRouteById.locations=new Map(data.locations.map(place=>[place.id,place]));
        fillGeographicLocations();updatePreferredRoutes();renderDrive();
        return data;
      })().catch(error=>{geographicRoutesPromise=null;throw error});
      return geographicRoutesPromise;
    }

    function fillGeographicLocations(){
      if(!geographicRoutes)return;
      const previousStart=geographicControlsInitialized?(origin.value==='Cupertino'?'cupertino-central':origin.value):'san-jose-downtown';
      const previousEnd=geographicControlsInitialized?(destination.value==='Page Mill Road'?'stanford':destination.value):'sunnyvale-downtown';
      function fill(select,query,old){
        const normalized=query.trim().toLocaleLowerCase();
        const filtered=geographicRoutes.locations.filter(place=>!normalized||(place.name+' '+place.city).toLocaleLowerCase().includes(normalized));
        const cities=[...new Set(filtered.map(place=>place.city))];
        const groups=cities.map(city=>{const group=document.createElement('optgroup');group.label=city;
          for(const place of filtered.filter(row=>row.city===city))group.append(new Option(place.name,place.id));return group});
        select.replaceChildren(...groups);
        if(filtered.some(place=>place.id===old))select.value=old;
        else if(filtered.length)select.value=filtered[0].id;
        else {const option=new Option(query.trim()?'No matching area':'Select an area','');option.disabled=true;option.selected=true;select.add(option);}
      }
      fill(origin,originSearch.value,previousStart);
      fill(destination,destinationSearch.value,previousEnd);
      const firstLoad=!geographicControlsInitialized;
      geographicControlsInitialized=true;
      updatePreferredRoutes();
      if(firstLoad&&[...preferred.options].some(option=>option.value==='any'))preferred.value='any';
    }

    function updatePreferredRoutes(){
      if(!geographicRoutes)return;
      const old=preferred.value;
      const choices=geographicRoutes.routes.filter(route=>route.fromId===origin.value&&route.toId===destination.value);
      const byPreference=new Map(choices.map(route=>[route.preference,route.preferenceLabel]));
      const available=[...byPreference.entries()];
      preferred.replaceChildren(...(available.length?available.map(([id,label])=>new Option(label,id)):[new Option('No route available','')]));
      preferred.value=byPreference.has(old)?old:(byPreference.has('any')?'any':available[0]?.[0]||'any');
    }

    function swapLocations(){
      if(!geographicRoutes){const a=origin.value;origin.value=destination.value;destination.value=a;setOrigin();renderDrive();return}
      const a=origin.value,b=destination.value;
      originSearch.value='';destinationSearch.value='';fillGeographicLocations();
      origin.value=b;destination.value=a;updatePreferredRoutes();renderDrive();
    }

    async function openTraffic(edge, near, route=null) {
      $('period').value=period.value;
      $('expanded-scenarios').checked=runId().includes('expanded');
      scenarioOptions();
      $('scenario').value=runId();
      await switchView('traffic');
      if (!current || current.id!==runId() || !roads.length) return;
      const road=roads[edge];
      const selectedRouteEdges=route?new Set(route.edges):null;
      for(const map of [first,second]){map.routeHighlight=selectedRouteEdges;map.invalidate()}
      const span=route?Math.min(1.05,Math.max(.08,route.miles/45)):0.045;
      first.focus(route?near:(road?[road.anchorX,road.anchorY]:near),span);
      selectRoad(edge);
    }

    function renderCorridors() {
      const section=$('resident-corridors');
      const sheet=insights.screenlines;
      section.innerHTML='<p class="resident-comparison">Showing '+(period.value==='am'?'morning':'evening')+' · '+safe(names[runId()])+'</p><p class="resident-small">Lower segment travel times are better. These estimates cover one fixed directional edge, not a full corridor journey; values round to whole seconds and percentages on short edges can magnify small changes.</p>'+
        rows('Directional road counts and travel times',['Road and direction','Vehicles crossing','Speed (mph)','Estimated segment time (sec)'],sheet.map((item,index)=>{
          const [a,b]=compare(item.values);
          const count=fmt(a.count)+' → '+fmt(b.count)+'<small>'+change(a.count,b.count,'',0)+'</small>';
          const speed=show(a.mph,2)+' → '+show(b.mph,2)+'<small>'+change(a.mph,b.mph,' mph',2)+'</small>';
          const travel=fmt(a.minutes*60,0)+' → '+fmt(b.minutes*60,0)+'<small>'+change(a.minutes*60,b.minutes*60,' s',0)+' · '+a.observedBins+'/8 and '+b.observedBins+'/8 intervals measured</small>';
          return ['<button class="resident-corridor-select" data-probe="'+index+'" title="Inspect this road on the Traffic map">'+safe(item.corridor)+'</button><small>'+safe(item.direction)+'</small>',count,speed,travel];
        }))+
        '<details class="resident-detail" id="corridor-hourly"><summary>Compare speeds and counts over time</summary><div class="corridor-series"><label>Direction and count location<select id="resident-probe"></select></label><div id="resident-probe-chart"></div></div></details>';
      for (const button of section.querySelectorAll('[data-probe]')) button.onclick=()=>{
        const probe=sheet[Number(button.dataset.probe)];
        openTraffic(probe.edge,probe.near);
      };
      const select=$('resident-probe');
      select.replaceChildren(...sheet.map((item,i)=>new Option(item.corridor+' · '+item.direction,i)));
      select.value=String(corridorChart);
      select.onchange=()=>{corridorChart=Number(select.value);renderCorridorChart()};
      renderCorridorChart();
    }

    function renderCorridorChart() {
      const [a,b]=compare(insights.screenlines[corridorChart].values);
      const max=Math.max(1,...a.counts,...b.counts);
      const bar=(value,kind)=>'<span class="series-bar '+kind+'"><span style="width:'+value/max*100+'%"></span><b>'+fmt(value)+'</b></span>';
      $('resident-probe-chart').innerHTML='<p class="resident-small">Vehicle crossings in each 15-minute interval. Both cases share a '+fmt(max)+'-vehicle scale. Segment time uses length and speed in the same interval.</p>'+
        rows('Directional crossings by interval',['Interval','Existing housing','Selected housing case','Edge time (min)'],a.counts.map((count,i)=>[
          binName(i),bar(count,'before'),bar(b.counts[i],'after'),show(a.bins[i],2)+' → '+show(b.bins[i],2)
        ]));
    }

    function renderAreas() {
      const ranked = [...(insights.areas[runId()]||[])].sort((a,b)=>(b.after-b.before)-(a.after-a.before));
      const fastest=ranked[0], slowest=ranked.at(-1);
      const summary = fastest&&slowest ? '<p>Among the sampled local roads, '+safe(fastest.name)+' had the highest change in average speed ('+signed(fastest.after-fastest.before,2)+' mph). '+safe(slowest.name)+' had the lowest ('+signed(slowest.after-slowest.before,2)+' mph).</p>' : '';
      $('resident-areas').innerHTML=summary+'<p class="resident-small">These samples cover measured surface-street segments within 2 km of each place marker. Both cases use baseline traffic exposure as weights on the same roads. The measured roads cover a portion of each city.</p>'+
        rows('Local sample speed comparisons',['Local road sample','Existing mph','Selected mph','Difference','Comparable edges'],
          ranked.map(item=>[safe(item.name),fmt(item.before,2),fmt(item.after,2),change(item.before,item.after,' mph',2),
            fmt(item.edges)+' / '+fmt(item.baselineEdges)]));
    }

    function renderScenarios() {
      const base=runs[baselineId()].metrics;
      const cases=insights.runs.filter(run=>run.id.startsWith(period.value+'-'));
      const revised=runs['am-reconciled-100'];
      const diagnostic=D.relocationSensitivity;
      const sensitivity=period.value==='am'&&revised&&diagnostic?
        '<details class="resident-detail"><summary>How sensitive is the morning result to who moves?</summary>'+
        '<p class="resident-small">All cases use the same 3,725-home inventory. The higher-access case also shifts some shorter journeys away from driving. The departure-time case uses the ACS benchmark for Palo Alto residents who work away from home. The comparison uses one seed per case.</p>'+
        rows('Relocation sensitivity',['Relocation assumption','Work trips selected','Palo Alto workplaces','Peak vehicle miles','Peak vehicle hours','Never entered'],[
          ['Lower access influence',diagnostic.low],['Central',revised],['Higher access influence and mode shift',diagnostic.high],
          ['More movers traveling in the modeled hours',diagnostic['observed-window']]
        ].filter(([,run])=>run).map(([name,run])=>[name,fmt(run.allocation.changes.existingWorkersRelocated),
          fmt(run.allocation.changes.existingPaloAltoInboundWorkersRelocated),
          fmt(run.metrics.vmt,1)+'<small>'+change(base.vmt,run.metrics.vmt,' mi',1)+'</small>',
          fmt(run.metrics.vht,1)+'<small>'+change(base.vht,run.metrics.vht,' hr',1)+'</small>',fmt(run.metrics.neverInserted)]))+'</details>':'';
      const summary=period.value==='am'&&revised ? '<p class="resident-lede">The reconciled case includes '+fmt(revised.allocation.units)+' net homes across '+fmt(revised.allocation.projects.length)+' sites. The inventory sensitivity spans '+fmt(revised.allocation.coverageLow)+' to '+fmt(revised.allocation.coverageHigh)+' homes. The earlier cases use the original relocation method.</p>' : '';
      $('resident-scenarios').innerHTML=summary+rows('Region totals by housing case',['Housing case','Scheduled trips','Miles driven','Hours driven','Trips still incomplete'],
        cases.map(({id,allocation,metrics:m})=>[
          (id===runId()?'<span class="current-case">Selected</span> ':'')+safe(names[id])+'<small>'+fmt(allocation.units)+' net homes · '+fmt(allocation.changes.existingWorkersRelocated||0)+' work trips redirected</small>',
          fmt(m.scheduled),fmt(m.vmt,1)+'<small>'+change(base.vmt,m.vmt,' mi',1)+'</small>',
          fmt(m.vht,1)+'<small>'+change(base.vht,m.vht,' hr',1)+'</small>',
          fmt(m.unfinished+m.neverInserted)+'<small>'+fmt(m.unfinished)+' in network · '+fmt(m.neverInserted)+' never entered</small>'
        ]))+'<p class="resident-small">Miles include partial journeys. Hours count time on measured links, including time spent stopped. Incomplete totals use the end of the run. Cases where more vehicles stay queued or fail to finish can look better on some averages, so the table shows those trips explicitly.</p>'+sensitivity;
    }

    function renderCohorts() {
      const groups=D.reconciledPairs?.groups;
      const all=groups?.paloAltoWorkTrips,relocated=groups?.paloAltoWorkplace;
      if(!all||!relocated)return;
      const homes=fmt(runs['am-reconciled-100']?.allocation.units||0);
      $('resident-cohorts').innerHTML='<details class="resident-detail" open><summary>How does housing affect commutes to Palo Alto?</summary><p class="resident-small">Existing housing compared with the reconciled morning pipeline ('+homes+' modeled net homes). Both choices include only morning work trips whose workplace is in Palo Alto. Travel time runs from scheduled departure through arrival, including insertion delay; trips missing an arrival or teleported in either run are excluded from the paired comparison. Shorter times are better.</p>'+
        '<div class="cohort-controls"><label>Work trips<select id="cohort-group"><option value="paloAltoWorkTrips">All modeled morning work trips → Palo Alto</option><option value="paloAltoWorkplace">Relocated workers → Palo Alto</option></select></label><label>Time difference that matters<select id="cohort-threshold"><option value="1">At least 1 minute</option><option value="3">At least 3 minutes</option><option value="5" selected>At least 5 minutes</option></select></label></div><div id="cohort-readout" aria-live="polite"></div></details>';
      const group=$('cohort-group'),threshold=$('cohort-threshold');
      const update=()=>{
        const item=groups[group.value];
        if(!item||!item.matched){$('cohort-readout').textContent='No completed trips could be paired for this group.';return}
        const {faster,slower}=item.thresholds[threshold.value];
        const within=item.matched-faster-slower;
        const share=n=>n/item.matched*100;
        const legend=(name,n,css)=>'<span class="'+css+'"><strong>'+fmt(n)+' ('+fmt(share(n),1)+'%)</strong> '+name+'</span>';
        $('cohort-readout').innerHTML='<p class="cohort-time"><strong>Average: '+fmt(item.baselineMinutes,2)+' → '+fmt(item.futureMinutes,2)+' min</strong> '+change(item.baselineMinutes,item.futureMinutes,' min',2)+' · <strong>median: '+fmt(item.medianBaselineMinutes,2)+' → '+fmt(item.medianFutureMinutes,2)+' min</strong> ('+signed(item.medianFutureMinutes-item.medianBaselineMinutes,2)+' min between medians)</p>'+
          '<div class="cohort-bar" aria-hidden="true"><span class="faster-fill" style="width:'+share(faster)+'%"></span><span style="width:'+share(within)+'%"></span><span class="slower-fill" style="width:'+share(slower)+'%"></span></div>'+
          '<div class="cohort-legend">'+legend('faster',faster,'better')+legend('within '+threshold.value+' minutes',within,'unchanged')+legend('slower',slower,'worse')+'</div>'+
          '<p class="resident-small">'+fmt(item.matched)+' of '+fmt(item.scheduled)+' scheduled trips were paired, completed in both runs, and not logged as teleports. '+fmt(item.baselineArrived)+' finished in the baseline; '+fmt(item.futureArrived)+' in the housing case. Shares use the paired completed-trip count, not all scheduled trips.</p>';
      };
      group.onchange=threshold.onchange=update;
      update();
    }

    function renderAffordability() {
      const totals=dashboard.activeAffordability;
      const rent=D.context.acs.B25064.B25064001;
      $('resident-affordability').innerHTML='<p class="resident-lede">Palo Alto’s '+safe(dashboard.cards.asOf)+' dashboard lists '+fmt(totals.veryLow)+' very-low-income, '+fmt(totals.low)+' low-income and '+fmt(totals.moderate)+' moderate-income units in the active multifamily pipeline, alongside '+fmt(totals.aboveModerate)+' above-moderate units. The dashboard counts gross units. The traffic cases use net additions.</p>'+
        '<p class="resident-small">The 2020–2024 American Community Survey estimates a median gross rent of $'+fmt(rent)+' a month among Palo Alto households paying cash rent. At 30% of gross income, that rent would require about $'+fmt(rent*40)+' a year. This is a citywide benchmark. '+link(sourceByKey.acs.url,'Census housing costs')+'</p>'+
        '<p class="resident-small">Income eligibility depends on each project’s requirements and household size. The traffic model does not identify individual essential workers or predict which households qualify, move or find a home.</p><button data-view="housing">Check income restrictions by project</button> '+link(sourceByKey.dashboard.url,'City housing dashboard');
    }

    function renderComparison() {
      renderDrive();
      renderCorridors();
      renderAreas();
      renderScenarios();
    }

    origin.replaceChildren(...[...new Set(routeOptions.map(route=>route.from))].sort().map(name=>new Option(name)));
    origin.value='Cupertino';
    setOrigin();
    setPeriod();
    origin.onchange=()=>{if(geographicRoutes){updatePreferredRoutes();renderDrive()}else{setOrigin();renderDrive()}};
    destination.onchange=()=>{if(geographicRoutes)updatePreferredRoutes();renderDrive()};
    preferred.onchange=renderDrive;
    $('drive-swap').onclick=swapLocations;
    originSearch.oninput=()=>{fillGeographicLocations();renderDrive()};
    destinationSearch.oninput=()=>{fillGeographicLocations();renderDrive()};
    period.onchange=()=>{setPeriod();renderComparison()};
    scenario.onchange=renderComparison;
    $('drive-days').oninput=$('drive-weeks').oninput=updateAnnual;
    new ResizeObserver(()=>{drawPreview($('resident-region'));drawPreview($('resident-drive'),selectedRoute())}).observe($('overview'));
    renderHeadline();
    renderComparison();
    renderCohorts();
    renderAffordability();
    const routeLoader=new IntersectionObserver(entries=>{
      if(!entries.some(entry=>entry.isIntersecting))return;
      routeLoader.disconnect();
      $('drive-readout').innerHTML='<p class="resident-small">Loading the modeled area directory…</p>';
      ensureGeographicRoutes().catch(error=>{
        $('drive-readout').innerHTML='<p class="resident-small">The area directory could not load. Reload the page and try again.</p>';
        console.warn('Geographic route directory failed:',error);
      });
    },{rootMargin:'300px'});
    routeLoader.observe($('commute'));
  }
}
