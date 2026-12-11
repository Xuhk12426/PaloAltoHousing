'use strict';
const STATUS={
  preliminary:['Preliminary','#e4c468'], proposed:['Under review','#f1bc45'], approved:['Entitled','#438bd3'],
  permitted:['Permitted','#996bdc'], construction:['Under construction','#ef813c'], completed:['Completed','#3d9c68'],
  inactive:['Inactive','#85949a'], potential:['Potential site','#f4f7f2']
};
const SPEED_COLORS=['#288869','#ad9c30','#e98133','#be4353'];

const ASPECT=.794;
function geometry(network){
  const bytes=Uint8Array.from(atob(network.packedEdges),c=>c.charCodeAt(0));
  const data=new DataView(bytes.buffer);
  const roads=[];
  let offset=0;
  while(offset<data.byteLength){
    const name=network.names[data.getUint16(offset,true)];
    const cls=data.getUint8(offset+2),speed=data.getUint8(offset+3);
    const length=data.getUint16(offset+4,true),size=data.getUint16(offset+6,true);
    offset+=8;
    const coords=new Float64Array(size);
    let minX=Infinity,maxX=-Infinity,minY=Infinity,maxY=-Infinity;
    for(let i=0;i<size;i+=2){
      const x=coords[i]=data.getUint16(offset,true)/network.scale+network.origin[0];
      const y=coords[i+1]=data.getUint16(offset+2,true)/network.scale+network.origin[1];
      minX=Math.min(minX,x);maxX=Math.max(maxX,x);
      minY=Math.min(minY,y);maxY=Math.max(maxY,y);
      offset+=4;
    }
    roads.push({name,cls,speed,length,coords,minX,maxX,minY,maxY});
  }
  return roads;
}
const regionView={x:-122.065,y:37.422,span:.394};
const housingView={x:-122.145,y:37.432,span:.135};
const dom=(tag,cls,text)=>{
  const node=document.createElement(tag);
  if(cls)node.className=cls;
  if(text!==undefined)node.textContent=text;
  return node;
};
function distanceToSegment(x,y,ax,ay,bx,by){
  const dx=bx-ax,dy=by-ay;
  const t=Math.min(1,Math.max(0,((x-ax)*dx+(y-ay)*dy)/(dx*dx+dy*dy||1)));
  return (x-ax-t*dx)**2+(y-ay-t*dy)**2;
}

class AtlasMap{
  constructor(root,{view,roads,water,places,boundary,onView,onPick,onRoad}){
    Object.assign(this,{root,home:view,view:{...view},roads,water,places,boundary,onView,onPick,onRoad});
    this.canvas=dom('canvas');
    this.canvas.tabIndex=0;
    this.canvas.setAttribute('aria-label','Geographic map. Pan with the arrow keys and zoom with plus and minus.');
    this.root.append(this.canvas);
    this.ctx=this.canvas.getContext('2d',{alpha:false});
    this.base=dom('canvas');
    this.layer=this.base.getContext('2d',{alpha:false});
    this.markers=[];
    this.hits=[];
    this.visibleRoads=[];
    this.showRoads=true;
    this.controls=dom('div','map-controls');
    const buttons=[['+','Zoom in',()=>this.zoom(.72)],['−','Zoom out',()=>this.zoom(1.39)],['↺','Reset map view',()=>this.move(this.home)]];
    for(const [text,title,action] of buttons){
      const b=dom('button','',text);b.title=title;b.setAttribute('aria-label',title);b.onclick=action;
      this.controls.append(b);
    }
    this.scale=dom('div','map-scale');
    this.root.append(this.controls,this.scale);
    this.bind();
    new ResizeObserver(()=>this.resize()).observe(root);
  }
  resize(){
    const {width,height}=this.root.getBoundingClientRect();
    if(width<2||height<2)return;
    const dpr=Math.min(window.devicePixelRatio||1,2);
    if(width===this.w&&height===this.h&&dpr===this.dpr)return;
    this.w=width;this.h=height;
    this.dpr=dpr;
    this.painted=false;
    for(const c of [this.canvas,this.base]){
      c.width=Math.round(width*this.dpr);c.height=Math.round(height*this.dpr);
    }
    this.invalidate();
  }
  get factor(){return this.w/this.view.span}
  screen(x,y){const s=this.factor;return [this.w/2+(x-this.view.x)*s,this.h/2-(y-this.view.y)*s/ASPECT]}
  geo(x,y){const s=this.factor;return [this.view.x+(x-this.w/2)/s,this.view.y-(y-this.h/2)*ASPECT/s]}
  move(view,notify=true){
    this.view={...view,x:Math.max(-122.41,Math.min(-121.77,view.x)),y:Math.max(37.22,Math.min(37.66,view.y))};
    this.invalidate();
    if(notify)this.onView?.(this.view);
  }
  zoom(mult,x=this.w/2,y=this.h/2){
    if(!this.w)return;
    const [lon,lat]=this.geo(x,y);
    const span=Math.max(.003,Math.min(.64,this.view.span*mult));
    const f=this.w/span;
    this.move({span,x:lon-(x-this.w/2)/f,y:lat+(y-this.h/2)*ASPECT/f});
  }
  focus(coordinates,span=.037,offset=0){
    this.move({x:coordinates[0]+span*offset,y:coordinates[1],span});
  }
  bind(){
    const c=this.canvas;
    c.addEventListener('wheel',e=>{e.preventDefault();this.zoom(Math.exp(Math.max(-150,Math.min(150,e.deltaY))*.003),e.offsetX,e.offsetY)},{passive:false});
    let drag;
    c.addEventListener('pointerdown',e=>{
      if(e.button!==0)return;
      drag={x:e.clientX,y:e.clientY,view:{...this.view},moved:false};c.setPointerCapture(e.pointerId);
    });
    c.addEventListener('pointermove',e=>{
      if(!drag)return;
      const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
      drag.moved ||= Math.abs(dx)+Math.abs(dy)>4;
      if(!drag.moved)return;
      c.classList.add('dragging');
      this.move({span:drag.view.span,x:drag.view.x-dx/this.factor,y:drag.view.y+dy*ASPECT/this.factor});
    });
    c.addEventListener('pointerup',e=>{
      if(drag&&!drag.moved)this.select(e.offsetX,e.offsetY);
      drag=null;c.classList.remove('dragging');
    });
    c.addEventListener('pointercancel',()=>{drag=null;c.classList.remove('dragging')});
    c.addEventListener('keydown',e=>{
      const arrows={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,1],ArrowDown:[0,-1]};
      if(e.key==='+'||e.key==='=')this.zoom(.72);
      else if(e.key==='-')this.zoom(1.39);
      else if(e.key==='Home')this.move(this.home);
      else if(arrows[e.key]){
        const [x,y]=arrows[e.key];this.move({...this.view,x:this.view.x+x*this.view.span*.09,y:this.view.y+y*this.view.span*.09});
      }else return;
      e.preventDefault();
    });
  }
  select(x,y){
    const hit=[...this.hits].reverse().find(p=>(x-p.x)**2+(y-p.y)**2<(p.r+5)**2);
    if(hit){
      if(hit.projects.length>1){
        const [lon,lat]=this.geo(hit.x,hit.y);
        this.focus([lon,lat],Math.max(.003,this.view.span*.45));
      }else this.onPick?.(hit.projects[0]);
      return;
    }
    if(!this.onRoad)return;
    let closest=65,id=-1;
    for(const n of this.visibleRoads){
      if(!this.impact&&!this.traffic?.seconds[n])continue;
      const p=this.roads[n].coords;
      let [ax,ay]=this.screen(p[0],p[1]);
      for(let i=2;i<p.length;i+=2){
        const [bx,by]=this.screen(p[i],p[i+1]);
        const d=distanceToSegment(x,y,ax,ay,bx,by);
        if(d<closest){closest=d;id=n}
        ax=bx;ay=by;
      }
    }
    this.onRoad(id);
  }
  invalidate(){this.dirty=true;this.schedule()}
  schedule(){
    if(!this.queued){
      this.queued=true;
      requestAnimationFrame(()=>{this.queued=false;this.draw()});
    }
  }
  routePath(ctx,xy,flat){
    if(flat){
      let [x,y]=this.screen(xy[0],xy[1]);ctx.moveTo(x,y);
      for(let i=2;i<xy.length;i+=2){[x,y]=this.screen(xy[i],xy[i+1]);ctx.lineTo(x,y)}
    }else{
      for(let i=0;i<xy.length;i++){
        const [x,y]=this.screen(...xy[i]);
        if(i===0)ctx.moveTo(x,y);else ctx.lineTo(x,y);
      }
    }
  }
  ratioColor(a,b,n){
    const speed=this.roads[n].speed;
    if(!speed||!a?.seconds[n])return '';
    const ar=a.speed[n]/10/speed;
    return SPEED_COLORS[ar>=.8?0:ar>=.6?1:ar>=.4?2:3];
  }
  drawBase(){
    const ctx=this.layer,{w,h,dpr}=this;
    ctx.setTransform(dpr,0,0,dpr,0,0);
    ctx.fillStyle='#e9efe6';ctx.fillRect(0,0,w,h);
    ctx.fillStyle='#c6dfe3';ctx.beginPath();
    for(const polygon of this.water)for(const ring of polygon){this.routePath(ctx,ring,false);ctx.closePath()}
    ctx.fill('evenodd');
    ctx.beginPath();for(const ring of this.boundary){this.routePath(ctx,ring,false);ctx.closePath()}
    ctx.fillStyle='#cde2d343';ctx.fill();
    const [x0,y1]=this.geo(-15,-15),[x1,y0]=this.geo(w+15,h+15);
    this.visibleRoads=[];
    const classes=Array.from({length:6},()=>[]);
    for(let i=0;i<this.roads.length;i++){
      const r=this.roads[i];
      if(r.minX>x1||r.maxX<x0||r.minY>y1||r.maxY<y0)continue;
      if(r.cls>0||this.view.span<.21)classes[r.cls].push(i);
      this.visibleRoads.push(i);
    }
    ctx.lineJoin='round';ctx.lineCap='round';
    const streets=['#fcfdfb','#fbfcf8','#fffef7','#fbf8e8','#f3e3b5','#eac488'];
    const thickness=[.75,.9,1.5,2.2,2.45,2.8];
    for(let j=0;j<classes.length;j++){
      if(!classes[j].length)continue;
      if(j>1){
        ctx.beginPath();for(const i of classes[j])this.routePath(ctx,this.roads[i].coords,true);
        ctx.strokeStyle=j>=4?'#c9ae82':'#c5cfbf';ctx.lineWidth=thickness[j]+.8;ctx.stroke();
      }
      ctx.beginPath();for(const i of classes[j])this.routePath(ctx,this.roads[i].coords,true);
      ctx.strokeStyle=streets[j];ctx.lineWidth=thickness[j];ctx.stroke();
    }
    if(this.impact)this.drawImpact(ctx);
    else if(this.traffic){
      const bins=new Map();
      for(const i of this.visibleRoads){
        if(this.view.span>.24&&this.roads[i].cls===0)continue;
        const color=this.ratioColor(this.traffic,this.comparison,i);
        if(color){if(!bins.has(color))bins.set(color,[]);bins.get(color).push(i)}
      }
      for(const [color,ids] of bins){
        ctx.beginPath();
        for(const i of ids)this.routePath(ctx,this.roads[i].coords,true);
        ctx.strokeStyle=color;ctx.lineWidth=1.6;ctx.stroke();
      }
    }
    ctx.beginPath();
    for(const ring of this.boundary){this.routePath(ctx,ring,false);ctx.closePath()}
    ctx.strokeStyle='#458779';ctx.lineWidth=this.traffic?.seconds?1:1.5;ctx.setLineDash([5,4]);ctx.stroke();ctx.setLineDash([]);
    this.drawLabels(ctx);
    const miles=this.view.span*55;
    const goal=miles*78/this.w;
    const options=[.025,.05,.1,.25,.5,1,2,5,10];
    const n=options.find(s=>s>=goal)||10;
    this.scale.style.width=Math.round(n/miles*this.w)+'px';this.scale.textContent=n+' mi';
  }
  drawImpact(ctx){
    const {results,scale,delta}=this.impact;
    const bins=new Map(), labels=[];
    for(const id of this.visibleRoads){
      const road=this.roads[id],result=results[id];
      if(this.view.span>.24&&road.cls===0)continue;
      const strength=result.missing?-101:result.neutral?0:
        Math.sign(result.benefit)*Math.max(1,Math.round(100*Math.min(1,Math.abs(result.delta)/scale)));
      if(!bins.has(strength))bins.set(strength,[]);
      bins.get(strength).push(id);
      if(strength&&strength!==-101)labels.push(id);
    }
    for(const [strength,ids] of [...bins].sort(([a],[b])=>Math.abs(a===-101?0:a)-Math.abs(b===-101?0:b))){
      const t=Math.abs(strength)/100;
      ctx.strokeStyle=strength===-101?'#8c9698':strength===0?'#aeb7b6':
        strength>0?`hsl(153 58% ${59-32*t}%)`:`hsl(5 68% ${72-30*t}%)`;
      ctx.lineWidth=strength===-101?1.2:strength===0?1.4:1.8+4*t;
      ctx.setLineDash(strength===-101?[2,4]:[]);
      ctx.beginPath();
      for(const id of ids)this.routePath(ctx,this.roads[id].coords,true);
      ctx.stroke();
    }
    ctx.setLineDash([]);
    this.layoutImpactLabels(labels);
  }
  layoutImpactLabels(ids){
    const ctx=this.layer, results=this.impact.results;
    const fontSize=this.w<600?15:18;
    ctx.font=`800 ${fontSize}px system-ui`;
    const old=new Map((this.impactLabels||[]).map(label=>[label.id,label]));
    const chosen=[], obstacles=[], occupiedCells=new Set();
    const cellWidth=this.w<600?145:200,cellHeight=this.w<600?100:125;
    const candidates=ids.map(id=>{
      const p=this.roads[id].coords;
      let total=0;
      for(let i=2;i<p.length;i+=2)total+=Math.hypot((p[i]-p[i-2])*ASPECT,p[i+1]-p[i-1]);
      let remaining=total/2,x=p[0],y=p[1];
      for(let i=2;i<p.length;i+=2){
        const length=Math.hypot((p[i]-p[i-2])*ASPECT,p[i+1]-p[i-1]);
        if(remaining<=length){const t=length?remaining/length:0;x=p[i-2]+t*(p[i]-p[i-2]);y=p[i-1]+t*(p[i+1]-p[i-1]);break}
        remaining-=length;
      }
      const [sx,sy]=this.screen(x,y);
      return {id,x:sx,y:sy,text:this.impact.delta(results[id]),priority:Math.abs(results[id].delta)};
    });
    candidates.sort((a,b)=>(b.id===this.selectedRoad)-(a.id===this.selectedRoad)||(old.has(b.id)?1:0)-(old.has(a.id)?1:0)||b.priority-a.priority||a.id-b.id);
    for(const item of candidates){
      const cell=Math.floor(item.x/cellWidth)+','+Math.floor(item.y/cellHeight);
      if(occupiedCells.has(cell)&&item.id!==this.selectedRoad)continue;
      const width=ctx.measureText(item.text).width+12,height=fontSize+8;
      const offsets=[[0,-10],[0,14],[30,-14],[-30,-14]];
      const prior=old.get(item.id);
      if(prior&&prior.dx!==undefined)offsets.unshift([prior.dx,prior.dy]);
      for(const [dx,dy] of offsets){
        const x=item.x+dx,y=item.y+dy;
        const box={left:x-width/2,right:x+width/2,top:y-height/2,bottom:y+height/2};
        if(box.left<4||box.right>this.w-4||box.top<45||box.bottom>this.h-60)continue;
        if(obstacles.some(b=>box.left<b.right+3&&box.right>b.left-3&&box.top<b.bottom+3&&box.bottom>b.top-3))continue;
        obstacles.push(box);occupiedCells.add(cell);chosen.push({...item,dx,dy,box,fontSize});break;
      }
    }
    this.impactLabels=chosen;
  }
  drawImpactLabels(ctx){
    if(!this.impact)return;
    for(const label of this.impactLabels||[]){
      const result=this.impact.results[label.id];
      if(!result||result.missing||result.neutral)continue;
      const x=label.x+label.dx,y=label.y+label.dy;
      if(Math.hypot(label.dx,label.dy)>18){ctx.strokeStyle='#586b68';ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(label.x,label.y);ctx.lineTo(x,y);ctx.stroke()}
      ctx.fillStyle='rgba(255,255,255,.94)';ctx.fillRect(label.box.left,label.box.top,label.box.right-label.box.left,label.box.bottom-label.box.top);
      ctx.font=`800 ${label.fontSize}px system-ui`;ctx.textAlign='center';ctx.textBaseline='middle';
      ctx.fillStyle=result.benefit>0?'#075638':'#9a231b';ctx.fillText(this.impact.delta(result),x,y);
    }
  }
  drawLabels(ctx){
    const near=this.view.span<.075,far=this.view.span>.20;
    const features=[['San Francisco Bay',-122.081,37.497,'water'],['Stanford',-122.174,37.426,'place'],
      ['Dumbarton Bridge',-122.113,37.509,'road'],['PALO ALTO',-122.153,37.442,'palo'],
      ['Downtown',-122.158,37.450,'place'],['California Ave',-122.143,37.429,'road'],
      ['El Camino Real',-122.134,37.421,'road'],['US 101',-122.113,37.436,'highway'],
      ['I-280',-122.145,37.374,'highway'],['US 101',-122.199,37.489,'highway'],
      ['SR 237',-122.013,37.411,'highway'],['I-880',-121.928,37.469,'highway'],['San Jose',-121.891,37.339,'place'],
      ['SR 84',-122.054,37.533,'highway']];
    const filled=[];
    const area=features.concat(this.places.filter(([n])=>!['Palo Alto','Stanford'].includes(n)).map(([n,x,y])=>[n,x,y,'place']));
    for(const [name,x,y,k] of area){
      if((far&&['Downtown','California Ave','El Camino Real'].includes(name))||(near&&k==='palo'))continue;
      const [a,b]=this.screen(x,y);
      if(a<25||a>this.w-25||b<18||b>this.h-25)continue;
      ctx.font=k==='water'?'italic 600 13px system-ui':k==='palo'?'750 14px system-ui':k==='highway'?'700 10px system-ui':'600 11px system-ui';
      const width=ctx.measureText(name).width;
      if(filled.some(([xx,yy,ww])=>Math.abs(yy-b)<15&&Math.abs(xx-a)<(width+ww)/2+6))continue;
      filled.push([a,b,width]);ctx.textAlign='center';ctx.textBaseline='middle';
      ctx.strokeStyle='#f9fbf4';ctx.lineWidth=3;ctx.strokeText(name,a,b);
      ctx.fillStyle=k==='water'?'#3a7883':k==='palo'?'#2c6358':'#49616a';ctx.fillText(name,a,b);
    }
  }
  drawMarkers(ctx){
    const buckets=[];
    const cell=this.view.span>.025?28:0;
    for(const p of this.markers){
      const [x,y]=this.screen(...p.coordinates);
      if(x<-12||x>this.w+12||y<-12||y>this.h+12)continue;
      const bucket=cell&&p.status!=='potential'&&p.id!==this.selected?buckets.find(b=>!b.selected&&b.projects[0].status!=='potential'&&Math.hypot(b.x-x,b.y-y)<cell):null;
      if(bucket)bucket.projects.push(p);
      else buckets.push({x,y,projects:[p],selected:p.id===this.selected});
    }
    for(const b of buckets.sort((a,b)=>Number(a.selected)-Number(b.selected))){
      const {x,y,projects,selected}=b,p=projects[0];
      const multi=projects.length>1;
      const r=b.r=multi?13:selected?10:6+Math.min(3,Math.sqrt(p.gross||p.capacity)/12);
      if(p.status==='potential'){
        ctx.save();ctx.translate(x,y);ctx.rotate(Math.PI/4);ctx.fillStyle='#f6faf4';ctx.fillRect(-5,-5,10,10);
        ctx.lineWidth=selected?2.5:1.5;ctx.strokeStyle='#277166';ctx.strokeRect(-5,-5,10,10);ctx.restore();continue;
      }
      ctx.beginPath();ctx.arc(x,y,r+1.6,0,Math.PI*2);ctx.fillStyle='#fff';ctx.fill();
      ctx.beginPath();ctx.arc(x,y,r,0,Math.PI*2);
      ctx.fillStyle=multi?'#234957':STATUS[p.status][1];ctx.fill();
      ctx.strokeStyle=selected?'#143f45':'#234957';ctx.lineWidth=selected?2.5:1;ctx.stroke();
      if(multi){
        ctx.fillStyle='#fff';ctx.font='700 10px system-ui';ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillText(projects.length,x,y+.4);
      }
    }
    this.hits=buckets;
  }
  drawVehicles(ctx){
    const renderStart=performance.now();
    const f=this.frames;
    if(!f)return;
    const i=Math.min(f.list.length-1,Math.max(0,Math.floor(f.pos)));
    const current=f.list[i],next=f.list[i+1],blend=f.pos-i;
    if(!current)return;
    ctx.fillStyle='#183a62';
    let j=0;
    const {network}=f;
    const [x0,y1]=this.geo(-3,-3),[x1,y0]=this.geo(this.w+3,this.h+3);
    const quality=window.vehicleQuality?.()??1;
    const radius=this.view.span<.012?2.7:this.view.span<.12?2.1:1.8;
    let displayed=0;
    for(let k=0;k<current.length;k+=3){
      const id=current[k];
      if(id%10000>=quality*10000)continue;
      let x=current[k+1],y=current[k+2];
      if(next){
        while(j<next.length&&next[j]<id)j+=3;
        if(next[j]===id){
          const dx=next[j+1]-x,dy=next[j+2]-y;
          if(Math.hypot(dx*ASPECT,dy)<520){x+=dx*blend;y+=dy*blend}
        }
      }
      x=x/network.scale+network.origin[0];y=y/network.scale+network.origin[1];
      if(x<x0||x>x1||y<y0||y>y1)continue;
      const [a,b]=this.screen(x,y);
      if(radius>2){ctx.beginPath();ctx.arc(a,b,radius,0,Math.PI*2);ctx.fill()}else ctx.fillRect(a-radius,b-radius,radius*2,radius*2);
      displayed++;
    }
    if(window.vehicleQuality){const fps=1000/Math.max(1,performance.now()-renderStart);this.vehicleFps=(this.vehicleFps||fps)*.9+fps*.1;this.vehicleSample=(this.vehicleSample||0)+1;if(window.vehicleQuality&&document.getElementById('quality')?.value==='auto'&&this.vehicleSample%30===0){autoQuality=this.vehicleFps<30?.1:this.vehicleFps<40?.25:this.vehicleFps<50?.5:1}}
  }
  draw(){
    if(!this.w||!this.root.offsetWidth)return;
    if(this.dirty){this.drawBase();this.dirty=false}
    const ctx=this.ctx;
    ctx.setTransform(1,0,0,1,0,0);ctx.drawImage(this.base,0,0);
    ctx.setTransform(this.dpr,0,0,this.dpr,0,0);
    this.drawVehicles(ctx);
    this.drawMarkers(ctx);
    this.drawImpactLabels(ctx);
    this.painted=true;
  }
}
