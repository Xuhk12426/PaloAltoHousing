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
    let total=0;
    for(let i=2;i<coords.length;i+=2)total+=Math.hypot((coords[i]-coords[i-2])*ASPECT,coords[i+1]-coords[i-1]);
    let remaining=total/2,anchorX=coords[0],anchorY=coords[1];
    for(let i=2;i<coords.length;i+=2){
      const length=Math.hypot((coords[i]-coords[i-2])*ASPECT,coords[i+1]-coords[i-1]);
      if(remaining<=length){const t=length?remaining/length:0;anchorX=coords[i-2]+t*(coords[i]-coords[i-2]);anchorY=coords[i-1]+t*(coords[i+1]-coords[i-1]);break}
      remaining-=length;
    }
    roads.push({name,cls,speed,length,coords,minX,maxX,minY,maxY,anchorX,anchorY});
  }
  // Build lightweight same-road continuity from shared SUMO edge endpoints.
  // This is used for label evidence only; it never merges or rewrites speeds.
  const nodes=new Map(),nodeKey=(x,y)=>Math.round((x-network.origin[0])*network.scale)+','+Math.round((y-network.origin[1])*network.scale);
  for(let id=0;id<roads.length;id++){
    const r=roads[id];r.neighbors=[];
    const keys=[nodeKey(r.coords[0],r.coords[1]),nodeKey(r.coords.at(-2),r.coords.at(-1))];
    r.endpointKeys=keys;
    for(const key of keys){let list=nodes.get(key);if(!list)nodes.set(key,list=[]);list.push(id)}
  }
  for(let id=0;id<roads.length;id++){
    const road=roads[id],near=new Set();
    for(const key of road.endpointKeys)for(const other of nodes.get(key)||[])
      if(other!==id&&roads[other].name===road.name)near.add(other);
    road.neighbors=[...near];
    delete road.endpointKeys;
  }
  return roads;
}
function buildRoadIndex(roads){
  const sizeX=.025,sizeY=.02,cells=new Map();
  for(let id=0;id<roads.length;id++){
    const r=roads[id],x0=Math.floor(r.minX/sizeX),x1=Math.floor(r.maxX/sizeX),y0=Math.floor(r.minY/sizeY),y1=Math.floor(r.maxY/sizeY);
    for(let x=x0;x<=x1;x++)for(let y=y0;y<=y1;y++){const key=x+','+y;let cell=cells.get(key);if(!cell)cells.set(key,cell=[]);cell.push(id)}
  }
  return {sizeX,sizeY,cells,query(x0,y0,x1,y1){
    const found=new Set();
    for(let x=Math.floor(x0/sizeX);x<=Math.floor(x1/sizeX);x++)for(let y=Math.floor(y0/sizeY);y<=Math.floor(y1/sizeY);y++)for(const id of cells.get(x+','+y)||[]){const r=roads[id];if(r.maxX>=x0&&r.minX<=x1&&r.maxY>=y0&&r.minY<=y1)found.add(id)}
    return [...found].sort((a,b)=>a-b);
  }};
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
  constructor(root,{view,roads,roadIndex,maxSpan=.64,bounds={west:-122.41,east:-121.77,south:37.22,north:37.66},water,places,boundary,onView,onPick,onRoad}){
    Object.assign(this,{root,home:view,view:{...view},roads,roadIndex,maxSpan,bounds,water,places,boundary,onView,onPick,onRoad});
    this.canvas=dom('canvas');
    this.canvas.className='map-input';
    this.canvas.tabIndex=0;
    this.canvas.setAttribute('aria-label','Geographic map. Pan with the arrow keys and zoom with plus and minus.');
    this.base=dom('canvas');
    this.base.className='atlas-base';
    this.base.setAttribute('aria-hidden','true');
    this.root.append(this.base,this.canvas);
    this.ctx=this.canvas.getContext('2d',{alpha:true});
    this.layer=this.base.getContext('2d',{alpha:false});
    this.overscanX=.15;this.overscanY=.15;
    this.base.style.transformOrigin='50% 50%';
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
    this.padX=width*this.overscanX;this.padY=height*this.overscanY;
    this.base.style.width=(width+2*this.padX)+'px';this.base.style.height=(height+2*this.padY)+'px';
    this.base.style.left=(-this.padX)+'px';this.base.style.top=(-this.padY)+'px';this.base.style.transform='none';
    this.canvas.width=Math.round(width*this.dpr);this.canvas.height=Math.round(height*this.dpr);
    this.base.width=Math.round((width+2*this.padX)*this.dpr);this.base.height=Math.round((height+2*this.padY)*this.dpr);
    this.cacheView=null;this.baseDirty=true;
    this.invalidate();
  }
  get factor(){return this.w/this.view.span}
  screen(x,y){const s=this.factor;return [this.w/2+(x-this.view.x)*s,this.h/2-(y-this.view.y)*s/ASPECT]}
  geo(x,y){const s=this.factor;return [this.view.x+(x-this.w/2)/s,this.view.y-(y-this.h/2)*ASPECT/s]}
  move(view,notify=true,immediate=false){
    this.commitView(view);
    if(immediate){if(this.queued)cancelAnimationFrame(this.rafId);this.queued=false;this.flushPending();this.draw()}
    else this.schedule();
    if(notify)this.onView?.(this.view);
  }
  commitView(view){
    const {west,east,south,north}=this.bounds;
    this.view={...view,x:Math.max(west,Math.min(east,view.x)),y:Math.max(south,Math.min(north,view.y))};
    const [x0,y1]=this.geo(-15,-15),[x1,y0]=this.geo(this.w+15,this.h+15);
    if(this.roadIndex&&this.w)this.visibleRoads=this.roadIndex.query(x0,y0,x1,y1);
    this.cameraMoved=true;this.updateBaseTransform();this.updateScale();this.deferBaseRefresh();
  }
  deferBaseRefresh(){
    clearTimeout(this.settleTimer);
    if(this.cacheView&&Math.abs(this.view.span-this.cacheView.span)<1e-8){this.cameraNeedsRefresh=false;return}
    this.cameraNeedsRefresh=true;
    this.settleTimer=setTimeout(()=>{this.dirty=true;this.baseDirty=true;this.schedule()},130);
  }
  updateScale(){
    if(!this.w||!this.scale)return;
    const miles=this.view.span*55,goal=miles*78/this.w,options=[.025,.05,.1,.25,.5,1,2,5,10],n=options.find(s=>s>=goal)||10;
    this.scale.style.width=Math.round(n/miles*this.w)+'px';this.scale.textContent=n+' mi';
  }
  updateBaseTransform(){
    const old=this.cacheView;if(!old||!this.base.width)return;
    const scale=old.span/this.view.span;
    const dx=(old.x-this.view.x)*this.w/this.view.span;
    const dy=(this.view.y-old.y)*this.w/this.view.span/ASPECT;
    this.base.style.transform=`translate3d(${dx}px,${dy}px,0) scale(${scale})`;
  }
  cacheCoversView(){
    const c=this.cacheView;if(!c)return false;
    for(const [x,y] of [[0,0],[this.w,0],[0,this.h],[this.w,this.h]]){
      const lon=this.view.x+(x-this.w/2)*this.view.span/this.w;
      const lat=this.view.y-(y-this.h/2)*ASPECT*this.view.span/this.w;
      const sx=this.w/2+(lon-c.x)*this.w/c.span;
      const sy=this.h/2-(lat-c.y)*this.w/c.span/ASPECT;
      if(sx< -this.padX+8||sx>this.w+this.padX-8||sy< -this.padY+8||sy>this.h+this.padY-8)return false;
    }
    return true;
  }
  zoom(mult,x=this.w/2,y=this.h/2){
    if(!this.w)return;
    const [lon,lat]=this.geo(x,y);
    const span=Math.max(.003,Math.min(this.maxSpan,this.view.span*mult));
    const f=this.w/span;
    this.move({span,x:lon-(x-this.w/2)/f,y:lat+(y-this.h/2)*ASPECT/f});
  }
  focus(coordinates,span=.037,offset=0){
    this.move({x:coordinates[0]+span*offset,y:coordinates[1],span});
  }
  bind(){
    const c=this.canvas;
    c.addEventListener('wheel',e=>{
      e.preventDefault();
      this.pendingZoom??={span:this.pendingView?.span??this.view.span,dx:0,dy:0,x:e.offsetX,y:e.offsetY};
      const z=this.pendingZoom,old=z.span,next=Math.max(.003,Math.min(this.maxSpan,old*Math.exp(Math.max(-150,Math.min(150,e.deltaY))*.003)));
      z.dx+=(z.x-this.w/2)*(old-next)/this.w;
      z.dy+=(z.y-this.h/2)*ASPECT*(next-old)/this.w;
      z.span=next;z.x=e.offsetX;z.y=e.offsetY;
      this.schedule();
    },{passive:false});
    let drag,pointers=new Map(),pinch=null;
    c.addEventListener('pointerdown',e=>{
      if(e.button!==0)return;
      this.flushPending();
      c.setPointerCapture(e.pointerId);pointers.set(e.pointerId,{x:e.offsetX,y:e.offsetY,type:e.pointerType});
      if(e.pointerType==='touch'&&pointers.size===2){const [a,b]=[...pointers.values()],mx=(a.x+b.x)/2,my=(a.y+b.y)/2;pinch={distance:Math.hypot(a.x-b.x,a.y-b.y),span:this.pendingView?.span??this.view.span,anchor:this.geo(mx,my),startX:mx,startY:my};drag=null;return}
      drag={x:e.clientX,y:e.clientY,view:{...this.pendingView||this.view},moved:false};
    });
    c.addEventListener('pointermove',e=>{
      if(pointers.has(e.pointerId))pointers.set(e.pointerId,{x:e.offsetX,y:e.offsetY,type:e.pointerType});
      if(pinch&&pointers.size>=2){
        const [a,b]=[...pointers.values()],mx=(a.x+b.x)/2,my=(a.y+b.y)/2,d=Math.max(1,Math.hypot(a.x-b.x,a.y-b.y));
        const span=Math.max(.003,Math.min(this.maxSpan,pinch.span*pinch.distance/d));
        this.pendingView={span,x:pinch.anchor[0]-(mx-this.w/2)*span/this.w,y:pinch.anchor[1]+(my-this.h/2)*ASPECT*span/this.w};this.pendingZoom=null;this.schedule();return;
      }
      if(!drag)return;
      const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
      drag.moved ||= Math.abs(dx)+Math.abs(dy)>4;
      if(!drag.moved)return;
      c.classList.add('dragging');
      this.pendingView={span:drag.view.span,x:drag.view.x-dx/this.factor,y:drag.view.y+dy*ASPECT/this.factor};this.pendingZoom=null;this.schedule();
    });
    c.addEventListener('pointerup',e=>{
      pointers.delete(e.pointerId);
      this.flushPending();
      if(pinch){pinch=null;if(pointers.size===1){const [id]=[...pointers.keys()];drag={x:e.clientX,y:e.clientY,view:{...this.view},moved:true};this.canvas.setPointerCapture(id)}else drag=null}
      else {if(drag&&!drag.moved)this.select(e.offsetX,e.offsetY);drag=null}
      c.classList.remove('dragging');
      this.deferBaseRefresh();
    });
    c.addEventListener('pointercancel',()=>{pointers.clear();pinch=null;drag=null;c.classList.remove('dragging');this.flushPending();this.deferBaseRefresh()});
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
      this.rafId=requestAnimationFrame(()=>{this.queued=false;this.flushPending();this.draw()});
    }
  }
  flushPending(){
    if(this.pendingView){const view=this.pendingView;this.pendingView=null;this.commitView(view);this.onView?.(this.view)}
    if(this.pendingZoom){const z=this.pendingZoom;this.pendingZoom=null;this.commitView({span:z.span,x:this.view.x+z.dx,y:this.view.y+z.dy});this.onView?.(this.view)}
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
    ctx.fillStyle='#e9efe6';ctx.fillRect(0,0,w+2*this.padX,h+2*this.padY);
    ctx.translate(this.padX,this.padY);
    ctx.fillStyle='#c6dfe3';ctx.beginPath();
    for(const polygon of this.water)for(const ring of polygon){this.routePath(ctx,ring,false);ctx.closePath()}
    ctx.fill('evenodd');
    ctx.beginPath();for(const ring of this.boundary){this.routePath(ctx,ring,false);ctx.closePath()}
    ctx.fillStyle='#cde2d343';ctx.fill();
    const [x0,y1]=this.geo(-this.padX-15,-this.padY-15),[x1,y0]=this.geo(w+this.padX+15,h+this.padY+15);
    const [vx0,vy1]=this.geo(-15,-15),[vx1,vy0]=this.geo(w+15,h+15);
    this.visibleRoads=this.roadIndex.query(vx0,vy0,vx1,vy1);
    const classes=Array.from({length:6},()=>[]);
    const buffered=this.renderRoads=this.roadIndex.query(x0,y0,x1,y1);
    for(const i of buffered){
      const r=this.roads[i];
      if(r.cls>0||this.view.span<.21)classes[r.cls].push(i);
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
      for(const i of this.renderRoads){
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
    if(this.routeHighlight?.size){
      const highlighted=this.renderRoads.filter(i=>this.routeHighlight.has(i));
      if(highlighted.length){
        ctx.save();ctx.lineJoin='round';ctx.lineCap='round';ctx.setLineDash([7,4]);
        ctx.beginPath();for(const i of highlighted)this.routePath(ctx,this.roads[i].coords,true);
        ctx.strokeStyle='#fff';ctx.lineWidth=5;ctx.stroke();
        ctx.beginPath();for(const i of highlighted)this.routePath(ctx,this.roads[i].coords,true);
        ctx.strokeStyle='#176fa8';ctx.lineWidth=2.4;ctx.stroke();ctx.restore();
      }
    }
    ctx.beginPath();
    for(const ring of this.boundary){this.routePath(ctx,ring,false);ctx.closePath()}
    ctx.strokeStyle='#458779';ctx.lineWidth=this.traffic?.seconds?1:1.5;ctx.setLineDash([5,4]);ctx.stroke();ctx.setLineDash([]);
    this.drawLabels(ctx);
    this.updateScale();
  }
  drawImpact(ctx){
    const {results,scale}=this.impact;
    const bins=new Map(), labels=[];
    for(const id of this.renderRoads){
      const road=this.roads[id],result=results[id];
      if(this.view.span>.24&&road.cls===0)continue;
      const filtered=!this.impact.raw&&result.suppressed;
      const sign=Math.sign(result.benefit);
      const directionFiltered=(this.impact.filter==='improvements'&&sign<0)||
        (this.impact.filter==='deteriorations'&&sign>0);
      const strength=result.missing?-101:filtered?-102:directionFiltered?-103:result.neutral?0:
        Math.sign(result.benefit)*Math.max(1,Math.round(100*Math.min(1,Math.abs(result.delta)/scale)));
      if(!bins.has(strength))bins.set(strength,[]);
      bins.get(strength).push(id);
      if(strength&&strength!==-101&&strength!==-102&&strength!==-103)labels.push(id);
    }
    for(const [strength,ids] of [...bins].sort(([a],[b])=>Math.abs(a===-101?0:a)-Math.abs(b===-101?0:b))){
      const t=Math.abs(strength)/100;
      ctx.strokeStyle=strength===-101?'#8c9698':strength===-102?'#7b6875':strength===-103?'#d5ddda':strength===0?'#aeb7b6':
        strength>0?`hsl(153 58% ${59-32*t}%)`:`hsl(5 68% ${72-30*t}%)`;
      ctx.lineWidth=strength===-101||strength===-102?1.3:strength===-103?1.1:strength===0?1.4:1.8+4*t;
      ctx.setLineDash(strength===-101?[2,4]:strength===-102?[6,3]:[]);
      ctx.beginPath();
      for(const id of ids)this.routePath(ctx,this.roads[id].coords,true);
      ctx.stroke();
    }
    ctx.setLineDash([]);
    this.layoutImpactLabels(labels);
  }
  layoutImpactLabels(ids){
    const ctx=this.layer, results=this.impact.results;
    const fontSize=this.w<600?15:18,far=this.view.span>.18,mid=this.view.span>.09;
    ctx.font=`800 ${fontSize}px system-ui`;
    const old=new Map((this.impactLabels||[]).map(label=>[label.id,label]));
    const chosen=[], obstacles=[], occupiedCellSigns=new Set(),bestByCellSign=new Map();
    const cellWidth=this.w<600?(far?190:145):(far?270:200),cellHeight=this.w<600?(far?140:100):(far?165:125);
    const prefer=(a,b)=>(b.id===this.selectedRoad)-(a.id===this.selectedRoad)||(old.has(b.id)?1:0)-(old.has(a.id)?1:0)||b.priority-a.priority||a.id-b.id;
    for(const id of ids){
      const road=this.roads[id],[x,y]=this.screen(road.anchorX,road.anchorY);
      if((far&&road.cls<2)||(mid&&road.cls===0))continue;
      if(x<4||x>this.w-4||y<45||y>this.h-60)continue;
      const result=results[id];
      if(result.missing||result.neutral||(result.suppressed&&!this.impact.raw))continue;
      const sign=Math.sign(result.benefit);
      const item={id,x,y,geoX:road.anchorX,geoY:road.anchorY,text:this.impact.delta(result),priority:result.priority||0,sign};
      const cell=Math.floor(x/cellWidth)+','+Math.floor(y/cellHeight),key=cell+'|'+sign,prior=bestByCellSign.get(key);
      if(!prior||prefer(item,prior)<0)bestByCellSign.set(key,item);
    }
    const candidates=[...bestByCellSign.values()].sort(prefer);
    for(const item of candidates){
      const cell=Math.floor(item.x/cellWidth)+','+Math.floor(item.y/cellHeight),cellSign=cell+'|'+item.sign;
      if(occupiedCellSigns.has(cellSign)&&item.id!==this.selectedRoad)continue;
      const width=ctx.measureText(item.text).width+12,height=fontSize+8;
      const offsets=[[0,-10],[0,14],[30,-14],[-30,-14]];
      const prior=old.get(item.id);
      if(prior&&prior.dx!==undefined)offsets.unshift([prior.dx,prior.dy]);
      for(const [dx,dy] of offsets){
        const x=item.x+dx,y=item.y+dy;
        const box={left:x-width/2,right:x+width/2,top:y-height/2,bottom:y+height/2};
        if(box.left<4||box.right>this.w-4||box.top<45||box.bottom>this.h-60)continue;
        if(obstacles.some(b=>box.left<b.right+3&&box.right>b.left-3&&box.top<b.bottom+3&&box.bottom>b.top-3))continue;
        obstacles.push(box);occupiedCellSigns.add(cellSign);chosen.push({...item,dx,dy,box,fontSize});break;
      }
    }
    this.impactLabels=chosen;
  }
  drawImpactLabels(ctx){
    if(!this.impact)return;
    for(const label of this.impactLabels||[]){
      const result=this.impact.results[label.id];
      if(!result||result.missing||result.neutral)continue;
      const [ax,ay]=this.screen(label.geoX,label.geoY),x=ax+label.dx,y=ay+label.dy;
      if(Math.hypot(label.dx,label.dy)>18){ctx.strokeStyle='#586b68';ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(ax,ay);ctx.lineTo(x,y);ctx.stroke()}
      ctx.font=`800 ${label.fontSize}px system-ui`;ctx.textAlign='center';ctx.textBaseline='middle';
      const text=this.impact.delta(result);
      ctx.lineJoin='round';ctx.lineWidth=3;ctx.strokeStyle='#fff';ctx.strokeText(text,x,y);
      ctx.fillStyle=result.benefit>0?'#075638':'#9a231b';ctx.fillText(text,x,y);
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
    if(this.dirty||!this.cacheView||!this.cacheCoversView()){this.drawBase();this.cacheView={...this.view};this.base.style.transform='none';this.dirty=false;this.baseDirty=false;this.cameraNeedsRefresh=false;this.cameraMoved=false;clearTimeout(this.settleTimer)}
    else if(this.cameraMoved)this.updateBaseTransform();
    const ctx=this.ctx;
    ctx.setTransform(1,0,0,1,0,0);ctx.clearRect(0,0,this.canvas.width,this.canvas.height);
    ctx.setTransform(this.dpr,0,0,this.dpr,0,0);
    this.drawVehicles(ctx);
    this.drawMarkers(ctx);
    this.drawImpactLabels(ctx);
    this.painted=true;
  }
}
