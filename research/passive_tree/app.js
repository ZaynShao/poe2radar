const $=id=>document.getElementById(id);
const {tree,initial,planned}=JSON.parse($('payload').textContent);
const colors=['#f4c478','#75b9ff','#bf99ff','#f29693'], planColor='#ff5fa2';
const kinds={start:'職業起點',ascStart:'昇華起點',notable:'核心天賦',key:'基石天賦',attr:'屬性點',socket:'珠寶槽'};
const canvas=$('map'), ctx=canvas.getContext('2d'), mini=$('mini'), atlas=new Image();
const view={x:0,y:0,z:1};
let planner, p, nodes, selected, mode, choice, hover, past, future;
let width, height, pixel, overview, frame, notice, searchHits=new Set();
// 未来加点图层：还没点上的规划点，可用图例里的勾选框开关。
let showPlanned=true, todo=new Map();

function tell(text) {
    clearTimeout(notice);
    $('message').hidden=false;
    $('message').textContent=text;
    notice=setTimeout(()=>$('message').hidden=true,3200);
}
function load(plan) {
    const validated=new Planner(tree,plan);
    planner=validated;
    p=planner.plan;
    nodes=Object.values(planner.nodes);
    past=[]; future=[]; mode=0;
    hover=null;
    $('search').value='';
    clearSearch();
    const who=planner.asc==='Assassin'?'刺客 · Assassin':planner.asc || planner.job;
    $('character').textContent='Lv. '+p.sourceLevel+'　'+who;
    $('ascend').disabled=!planner.ascStart;
    overview=bounds(nodes);
    selected=null;
    fit('mine');
    refresh();
}
function commit(next) {
    planner.check(next);
    past.push(p);
    future=[];
    p=next;
    refresh();
}
function undo(from,to) {
    if (!from.length) return;
    to.push(p); p=from.pop();
    refresh();
}
function refresh() {
    const c=planner.count(p), max=p.level-1+p.quests+c.extra;
    $('spent').textContent=c.used;
    $('limit').textContent=' / '+max;
    $('asc').textContent=c.asc;
    $('spentBar').style.width=(max?100*c.used/max:0)+'%';
    $('ascBar').style.width=100*c.asc/8+'%';
    $('level').value=p.level;
    $('quests').value=p.quests;
    $('remaining').textContent='規劃剩餘 '+(max-c.used)+' 點';
    $('modes').replaceChildren();
    if (mode>c.sets.length) mode=0;
    [c.shared,...c.sets].forEach((value,i)=>{
        const b=document.createElement('button');
        b.classList.toggle('on', i===mode);
        b.style.setProperty('--accent',colors[i]);
        b.textContent=SETS[i];
        const num=document.createElement('b');
        num.textContent=value;
        b.append(num);
        b.onclick=()=>{ mode=i; refresh(); };
        $('modes').append(b);
    });
    $('countInfo').textContent='普通點 = 共享 + 武器組最大值。每組上限 '+(p.quests+c.weaponExtra)+' 點。';
    $('undo').disabled=!past.length;
    $('redo').disabled=!future.length;
    $('reset').disabled=p===planner.plan;
    const left=plannedLeft(p.points,planned);
    todo=new Map(showPlanned?left.map(x=>[x.id,x]):[]);
    $('plannedToggle').hidden=!planned?.length;
    $('plannedCount').textContent=left.length;
    select(selected);
    drawSoon();
}
function display(n) {
    if (n.kind==='start') return {...n,name:n.classes.join(' / '),en:''};
    if (n.kind==='attr' && p.attrs[n.id]) return {...n,name:ATTR[p.attrs[n.id]],stats:['+5 '+ATTR[p.attrs[n.id]]]};
    return n.variants?.[p.variants[n.id]] || n;
}
function select(id) {
    selected=id;
    const n=planner.nodes[id], el=$('choice');
    const options=n.kind==='attr'?ATTR:n.variants;
    el.hidden=!options;
    el.replaceChildren();
    choice=p.attrs[id] || p.variants[id] || todo.get(id)?.attr || '';
    if (options) {
        el.add(new Option(n.kind==='attr'?'選擇屬性…':'選擇昇華效果…',''));
        for (const [k,v] of Object.entries(options)) el.add(new Option(v.name || v,k));
        el.value=choice;
    }
    inspect();
    drawSoon();
}
function preview() {
    const id=selected, n=planner.nodes[id];
    if (p.points[id]!=null && choice && (n.kind==='attr' || n.variants) &&
            String(choice)!==String(p.attrs[id] || p.variants[id])) {
        const next=n.kind==='attr'?{...p,attrs:{...p.attrs,[id]:choice}}:
            {...p,variants:{...p.variants,[id]:Number(choice)}};
        planner.check(next);
        return {next, label:'更新選擇'};
    }
    const next=planner.change(p,id,mode,choice,Number(choice));
    return {next, label:p.points[id]!=null?'− 退回此點':'+ 分配到'+SETS[mode]};
}
function inspect() {
    const n=planner.nodes[selected], m=p.points[selected], taken=m!=null;
    const shown=n.variants?.[choice] || display(n);
    $('nodeTitle').textContent=shown.name;
    $('nodeEn').textContent=shown.name===shown.en?'':shown.en;
    $('nodeType').textContent=(kinds[n.kind] || '小天賦')+'　#'+selected;
    const plan=!taken && todo.get(selected);
    $('badge').textContent=taken?(n.asc?'已點 · 昇華':'已點 · '+SETS[m]):plan?'未來加點 · 第 '+plan.step+' 點 · '+SETS[plan.mode]:'未分配';
    $('badge').style.color=taken?colors[m]:plan?planColor:'#a8b7c6';
    const stats=n.kind==='attr' && choice?['+5 '+ATTR[choice]]:shown.stats;
    $('stats').textContent=stats.join('\n') || (n.kind==='socket'?(p.sockets.includes(selected)?'已鑲嵌珠寶':'空珠寶槽'):kinds[n.kind] || '');
    const icon=$('nodeIcon').getContext('2d');
    icon.clearRect(0,0,98,98);
    disc(icon,49,49,43,shown.icon,taken?colors[m]:'#b6996b',true);
    const button=$('action');
    try {
        const {next,label}=preview();
        const cost=planner.count(next).used-planner.count(p).used;
        button.disabled=false;
        button.className=label.startsWith('−')?'remove':'primary';
        button.textContent=n.asc && !taken?'+ 分配昇華點':label;
        $('reason').className='';
        $('reason').textContent=n.asc?'昇華點獨立計算。':cost?'普通點數 '+(cost>0?'+':'')+cost+'，所有路徑均連通。':'普通點數不變。';
    } catch(e) {
        button.disabled=true;
        button.textContent=taken?'不能退點':'暫不可分配';
        button.className='';
        $('reason').textContent=e.message;
        $('reason').className='error';
    }
}
function act() {
    try { commit(preview().next); }
    catch(e) { tell(e.message); }
}
$('action').onclick=act;
$('showPlanned').onchange=e=>{ showPlanned=e.target.checked; refresh(); };
$('choice').onchange=e=>{ choice=e.target.value; inspect(); };
$('undo').onclick=()=>undo(past,future);
$('redo').onclick=()=>undo(future,past);
$('reset').onclick=()=>commit(planner.plan);
for (const k of ['level','quests']) $(k).onchange=e=>{
    try { commit({...p,[k]:e.target.valueAsNumber}); }
    catch(err) { e.target.value=p[k]; tell(err.message); }
};

// 整张树和小地图使用同一组世界坐标。
function bounds(list) {
    const xs=list.map(n=>n.x), ys=list.map(n=>n.y);
    const l=Math.min(...xs), r=Math.max(...xs), t=Math.min(...ys), b=Math.max(...ys);
    return {x:(l+r)/2, y:(t+b)/2, w:r-l, h:b-t};
}
function fit(key) {
    const list=nodes.filter(n=>key==='world' || (key==='ascend'?n.asc:!n.asc && p.points[n.id]!=null));
    const b=bounds(list);
    const gap=key==='world'?600:key==='mine'?1250:450;
    const z=Math.min((width-44)/(b.w+gap),(height-132)/(b.h+gap),0.44);
    Object.assign(view,{x:b.x,y:b.y-6/z,z});
    const current=planner.nodes[selected];
    if (!current || (key==='mine' && current.asc) || (key==='ascend' && !current.asc)) {
        const distance=n=>Math.hypot(n.x-b.x,n.y-b.y);
        const candidate=list.filter(n=>p.points[n.id]===0 && (n.kind==='notable' || !n.kind))
            .sort((a,b)=>distance(a)-distance(b)).find(n=>{
                try { planner.change(p,n.id,0); return true; } catch { return false; }
            });
        select(candidate?.id || (key==='ascend'?planner.ascStart:planner.start));
    }
    for (const name of ['world','mine','ascend']) $(name).classList.toggle('on',name===key);
    drawSoon();
}
function freeView() {
    document.querySelector('.toggles .on')?.classList.remove('on');
    $('tip').hidden=true;
    drawSoon();
}
function zoom(amount,x=width/2,y=height/2) {
    const min=Math.min((width-44)/(overview.w+600),(height-132)/(overview.h+600));
    const z=Math.min(1.1,Math.max(min,view.z*amount));
    view.x+=(x-width/2)*(1/view.z-1/z);
    view.y+=(y-height/2)*(1/view.z-1/z);
    view.z=z;
    freeView();
}
function center(n) {
    Object.assign(view,{x:n.x,y:n.y,z:Math.max(view.z,0.23)});
    freeView();
    select(n.id);
}
function resize() {
    width=canvas.clientWidth; height=canvas.clientHeight;
    pixel=Math.min(devicePixelRatio || 1,2);
    canvas.width=width*pixel; canvas.height=height*pixel;
    mini.width=mini.clientWidth*pixel; mini.height=mini.clientHeight*pixel;
    if (planner) {
        const key=document.querySelector('.toggles .on')?.id;
        if (key) fit(key);
        else drawSoon();
    }
}
function disc(g,x,y,r,icon,color,active) {
    const rect=tree.icons[icon];
    g.beginPath(); g.arc(x,y,r,0,2*Math.PI);
    g.fillStyle=active?'#362d23':'#14202d'; g.fill();
    if (rect && atlas.naturalWidth && r>4) {
        g.save(); g.clip(); g.globalAlpha=active?1:.72;
        g.drawImage(atlas,...rect,x-r,y-r,r*2,r*2);
        g.restore();
    }
    g.strokeStyle=color; g.lineWidth=Math.max(1,Math.min(active?2.2:1.3,r*.23)); g.stroke();
}
function radius(n) {
    const size=({start:132,ascStart:130,key:101,notable:76,socket:72})[n.kind] || 45;
    return Math.max(n.kind==='notable'?2:1.2,Math.min(size*view.z,53));
}
function drawSoon() {
    if (!frame) frame=requestAnimationFrame(draw);
}
function draw() {
    frame=null;
    const z=view.z, g=ctx, ox=width/2-view.x*z, oy=height/2-view.y*z;
    g.setTransform(pixel,0,0,pixel,0,0);
    g.clearRect(0,0,width,height);
    const visible=[];
    for (const n of nodes) {
        n.sx=n.x*z+ox; n.sy=n.y*z+oy;
        if (n.sx>=-60 && n.sx<=width+60 && n.sy>=-60 && n.sy<=height+60) visible.push(n);
    }
    const paths=Array.from({length:5},()=>new Path2D()), planPath=new Path2D();
    for (const [i,j,cx,cy] of planner.edges) {
        const a=planner.nodes[i], b=planner.nodes[j], m=p.points[i], k=p.points[j];
        const active=m!=null && k!=null && (!m || !k || m===k);
        const soon=!active && (m!=null || todo.has(i)) && (k!=null || todo.has(j));
        const path=soon?planPath:paths[active?(m||k)+1:0];
        path.moveTo(a.sx,a.sy);
        if (cx!=null) {
            const x=cx*z+ox,y=cy*z+oy;
            const a1=Math.atan2(a.sy-y,a.sx-x),a2=Math.atan2(b.sy-y,b.sx-x);
            path.arc(x,y,Math.hypot(a.sx-x,a.sy-y),a1,a2,Math.sin(a2-a1)<0);
        } else path.lineTo(b.sx,b.sy);
    }
    paths.forEach((path,i)=>{
        g.lineWidth=i?Math.min(5,1.4+z*20):Math.min(2.8,.72+z*10);
        g.strokeStyle=i?colors[i-1]:'#354457';
        g.stroke(path);
    });
    g.setLineDash([7,5]); g.lineWidth=Math.min(4,1.2+z*16); g.strokeStyle=planColor; g.stroke(planPath); g.setLineDash([]);
    const labels=[];
    for (const n of visible) {
        const x=n.sx,y=n.sy,id=n.id,r=radius(n),m=p.points[id], active=m!=null;
        const available=!active && n.kind!=='start' && !n.special && (!mode || !(n.asc || ['socket','key'].includes(n.kind))) &&
            n.adj.some(i=>p.points[i]===0 || p.points[i]===mode) &&
            (n.requires || []).every(i=>p.points[i]===0 || p.points[i]===mode);
        const plan=!active && todo.get(id);
        const color=active?colors[m]:plan?planColor:available?'#66cdb1':n.kind==='notable'?'#96815f':n.kind==='key'?'#c29a64':'#526273';
        if (id===selected || id===hover || searchHits.has(id)) {
            g.beginPath(); g.arc(x,y,r+(id===selected?5:3),0,2*Math.PI);
            g.lineWidth=id===selected?2.5:1.6;
            g.strokeStyle=id===selected?'#fff7d8':'#fbda8a';g.stroke();
        }
        if (r<=4) {
            g.fillStyle=color; g.beginPath();g.arc(x,y,active?r+0.65:r,0,2*Math.PI);g.fill();
        } else disc(g,x,y,r,display(n).icon,color,active);
        if (plan) {
            g.setLineDash([4,3]); g.beginPath(); g.arc(x,y,r+3.5,0,2*Math.PI); g.lineWidth=1.6; g.strokeStyle=planColor; g.stroke(); g.setLineDash([]);
            if (z>.1) {
                const bx=x+r*.8+4, by=y-r*.8-4;
                g.beginPath(); g.arc(bx,by,8,0,2*Math.PI); g.fillStyle=planColor; g.fill();
                g.font='600 10px -apple-system, sans-serif'; g.textAlign='center'; g.fillStyle='#2a0c1a'; g.fillText(plan.step,bx,by+3.5);
            }
        }
        if (n.kind==='socket' || n.kind==='key' || n.kind==='ascStart' || n.kind==='start') {
            g.beginPath();g.arc(x,y,r+2.2,0,2*Math.PI);g.lineWidth=1;g.strokeStyle=color;g.stroke();
        }
        if (z>.18 && (n.kind==='notable' || n.kind==='key' || n.kind==='ascStart')) {
            g.font='12px -apple-system, sans-serif';g.textAlign='center';
            const text=display(n).name;
            const half=Math.min(134,g.measureText(text).width)/2+3;
            const baseline=[y+r+16,y-r-6].find(v=>
                !labels.some(l=>Math.abs(v-l.y)<17 && Math.abs(x-l.x)<l.half+half) &&
                !visible.some(m=>m!==n && Math.abs(v-5-m.sy)<radius(m)+8 && Math.abs(x-m.sx)<radius(m)+half));
            if (baseline!=null) {
                labels.push({x,y:baseline,half});
                g.lineWidth=4;g.strokeStyle='#0b121a';g.strokeText(text,x,baseline,134);
                g.fillStyle=active?color:'#c3bfaf';g.fillText(text,x,baseline,134);
            }
        }
    }
    $('scale').textContent=Math.round(z*1000)+'%';
    const mg=mini.getContext('2d'), w=mini.clientWidth,h=mini.clientHeight;
    const s=(w-10)/Math.max(overview.w,overview.h);
    mg.setTransform(pixel,0,0,pixel,0,0);
    mg.clearRect(0,0,w,h);
    for (const n of nodes) {
        const m=p.points[n.id], soon=m==null && todo.has(n.id), sz=m!=null || soon?1.9:0.9;
        mg.fillStyle=m!=null?colors[m]:soon?planColor:'#546273';
        mg.fillRect(w/2+(n.x-overview.x)*s-sz/2,h/2+(n.y-overview.y)*s-sz/2,sz,sz);
    }
    mg.strokeStyle='#ffe6aa';mg.lineWidth=1;
    mg.strokeRect(w/2+(view.x-overview.x-width/(2*z))*s,h/2+(view.y-overview.y-height/(2*z))*s,width*s/z,height*s/z);
}

function hit(x,y) {
    let best=null, d=Infinity;
    for (const n of nodes) {
        const dist=(n.sx-x)**2+(n.sy-y)**2;
        if (dist<d && dist<Math.max(6,radius(n)+3)**2) { d=dist; best=n; }
    }
    return best;
}
for (const key of ['world','mine','ascend']) $(key).onclick=()=>fit(key);
$('in').onclick=()=>zoom(1.5);
$('out').onclick=()=>zoom(1/1.5);
mini.onclick=e=>{
    const s=(mini.clientWidth-10)/Math.max(overview.w,overview.h);
    view.x=overview.x+(e.offsetX-mini.clientWidth/2)/s;
    view.y=overview.y+(e.offsetY-mini.clientHeight/2)/s;
    freeView();
};
canvas.onwheel=e=>{
    e.preventDefault();
    zoom(Math.exp(Math.max(-.5,Math.min(.5,-e.deltaY*.0025))),e.offsetX,e.offsetY);
};
let drag;
canvas.onpointerdown=e=>{
    if (e.button!==0) return;
    canvas.setPointerCapture(e.pointerId);
    drag={x:e.offsetX,y:e.offsetY,cx:view.x,cy:view.y};
    $('tip').hidden=true;
};
canvas.onpointermove=e=>{
    const x=e.offsetX, y=e.offsetY;
    if (drag) {
        if (Math.hypot(x-drag.x,y-drag.y)>4) drag.moved=true;
        if (drag.moved) {
            view.x=drag.cx-(x-drag.x)/view.z;
            view.y=drag.cy-(y-drag.y)/view.z;
            freeView();
        }
        return;
    }
    const n=hit(x,y), tip=$('tip');
    if (hover!==n?.id) {
        hover=n?.id;
        canvas.style.cursor=n?'pointer':'grab';
        drawSoon();
    }
    tip.hidden=!n;
    if (!n) return;
    const d=display(n), title=document.createElement('b');
    title.textContent=d.name+'  ·  '+n.id;
    const plan=p.points[n.id]==null && todo.get(n.id);
    tip.replaceChildren(title,...(plan?['\n未來加點 · 第 '+plan.step+' 點']:[]),...d.stats.map(s=>'\n'+s));
    tip.style.left=Math.max(5,x+18+tip.offsetWidth>width?x-tip.offsetWidth-14:x+18)+'px';
    tip.style.top=Math.max(4,Math.min(height-tip.offsetHeight-7,y+13))+'px';
};
canvas.onpointerup=e=>{
    const n=hit(e.offsetX,e.offsetY);
    if (drag && !drag.moved && n) select(n.id);
    drag=null;
};
canvas.onpointercancel=()=>{drag=null;};
canvas.onpointerleave=()=>{hover=null;$('tip').hidden=true;drawSoon();};
canvas.ondblclick=e=>{
    const n=hit(e.offsetX,e.offsetY);
    if (n && selected===n.id) act();
    else if (!n) zoom(1.6,e.offsetX,e.offsetY);
};

function clearSearch() {
    $('results').hidden=true; searchHits.clear(); drawSoon();
}
$('search').oninput=()=>{
    const q=$('search').value.toLowerCase().trim(), results=$('results');
    results.replaceChildren(); clearSearch();
    if (!q) return;
    for (const n of nodes) {
        const d=display(n);
        if (String(n.id)===q || [d.name,d.en,d.search,...d.stats].join(' ').toLowerCase().includes(q)) searchHits.add(n.id);
    }
    results.hidden=false;
    if (!searchHits.size) results.textContent='　找不到符合的天賦';
    for (const id of [...searchHits].slice(0,60)) {
        const b=document.createElement('button'), meta=document.createElement('small');
        b.textContent=display(planner.nodes[id]).name;
        meta.textContent=(p.points[id]!=null?'已點 ':'')+'#'+id;
        b.append(meta);
        b.onclick=()=>{clearSearch();center(planner.nodes[id]);};
        results.append(b);
    }
};
$('search').onkeydown=e=>{
    if (e.key==='Enter') $('results').querySelector('button')?.click();
    if (e.key==='Escape') clearSearch();
};
document.addEventListener('pointerdown',e=>{if (!e.target.closest('.search') && !$('results').hidden) clearSearch();});

// XML 在本地用 DOMParser 读取，只取激活的 Spec，不加载链接、装备或脚本。
const maxBytes=4*1024*1024;
async function parseImport(value) {
    let text=value.trim();
    requirePlan(text && text.length<=maxBytes, '請提供 4 MB 以內的方案');
    if (text.startsWith('{')) {
        const obj=JSON.parse(text);
        if (obj.format==='poe2radar-tree-v1') {
            const {version,classId,ascId,ascInternal,sourceLevel,level,quests,points,sockets,attrs,variants}=obj.plan;
            return {version,classId,ascId,ascInternal,sourceLevel,level,quests,points,sockets,attrs,variants};
        }
        requirePlan(typeof obj.pob_code==='string', 'JSON 中沒有 pob_code 或本工具儲存的方案');
        text=obj.pob_code.trim();
    }
    if (!text.startsWith('<')) {
        requirePlan(!/^https?:/i.test(text), '請貼上 PoB2 分享碼，不接受網頁連結');
        const code=text.replace(/\s/g,'').replace(/-/g,'+').replace(/_/g,'/');
        requirePlan(typeof DecompressionStream!=='undefined','此瀏覽器無法解壓分享碼，請使用 XML');
        try {
            const bytes=Uint8Array.from(atob(code),s=>s.charCodeAt(0));
            const reader=new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate')).getReader();
            const chunks=[];
            let total=0;
            while (true) {
                const part=await reader.read();
                if (part.done) break;
                total+=part.value.length;
                if (total>maxBytes) {await reader.cancel();throw new Error();}
                chunks.push(part.value);
            }
            text=await new Blob(chunks).text();
        } catch { throw new Error('PoB2 分享碼無法解壓，請檢查完整性或改用 XML'); }
    }
    requirePlan(!/<!DOCTYPE|<!ENTITY/i.test(text), '不支援帶外部宣告的 XML');
    const doc=new DOMParser().parseFromString(text,'application/xml');
    const root=doc.documentElement;
    requirePlan(root.tagName==='PathOfBuilding2' && !doc.querySelector('parsererror'), '需要完整的 PoB2 XML');
    const element=root.querySelector(':scope > Tree');
    const spec=element?.querySelectorAll(':scope > Spec')[Number(element.getAttribute('activeSpec') || 1)-1];
    requirePlan(spec?.hasAttribute('nodes'), '找不到啟用的天賦方案或節點清單');
    requirePlan(!spec.querySelector('Overrides AttributeOverride other') && !spec.getAttribute('masteryEffects'),
        '此方案含暫未支援的屬性或專精選項');
    const attrs=n=>Object.fromEntries(Array.from(n?.attributes || [],a=>[a.name,a.value]));
    return fromSpec({
        level:root.querySelector(':scope > Build')?.getAttribute('level'),
        spec:attrs(spec),
        sets:[1,2,3].map(i=>spec.querySelector('WeaponSet'+i)?.getAttribute('nodes')),
        sockets:[...spec.querySelectorAll('Sockets Socket')].filter(n=>Number(n.getAttribute('itemId'))>0).map(n=>n.getAttribute('nodeId')),
        attrs:attrs(spec.querySelector('Overrides AttributeOverride')),
        variants:[...spec.querySelectorAll('Overrides VariantOverride')].map(attrs)
    });
}
$('import').onclick=()=>{
    $('importErr').textContent=$('code').value=$('file').value=$('filename').textContent='';
    $('modal').showModal();
};
$('close').onclick=()=>$('modal').close();
$('choose').onclick=()=>$('file').click();
$('file').onchange=async e=>{
    const file=e.target.files[0];
    if (!file) return;
    $('code').value='';
    $('filename').textContent=file.name;
    $('importErr').textContent='';
    if (file.size>maxBytes) { $('importErr').textContent='檔案不能超過 4 MB'; return; }
    $('code').value=await file.text();
};
async function importPlan(original) {
    try {
        const next=original?fromSpec(initial):await parseImport($('code').value);
        load(next);
        $('modal').close();
        $('code').value=$('file').value='';
        tell('校驗通過，已載入 '+Object.keys(p.points).length+' 個節點（含起點）');
    } catch(err) {
        $('importErr').textContent=(err instanceof SyntaxError || err instanceof TypeError)?'方案結構有誤，已保留原方案':err.message;
    }
}
$('confirm').onclick=()=>importPlan(false);
$('original').onclick=()=>importPlan(true);
$('save').onclick=()=>{
    const file=new Blob([JSON.stringify({format:'poe2radar-tree-v1',plan:p},null,2)],{type:'application/json'});
    const a=document.createElement('a');
    a.href=URL.createObjectURL(file);
    a.download='PoE2-'+(planner.asc || planner.job)+'-天賦方案.json';
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),1000);
};
resize();
load(fromSpec(initial));
new ResizeObserver(resize).observe($('stage'));
atlas.onload=()=>{inspect();drawSoon();};
const img='__ATLAS__';
if (img) atlas.src='data:image/webp;base64,'+img;
