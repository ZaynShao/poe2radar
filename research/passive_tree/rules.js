// 所有编辑和导入共用同一套 1_0 拓扑及点数检查。仅在通过后交给界面提交。
const SETS = ['共享', '武器組 I', '武器組 II', '武器組 III'];
const ATTR = {str:'力量', dex:'敏捷', int:'智慧'};
function requirePlan(ok, message) {
    if (!ok) throw new Error(message);
}
function ids(text) {
    if (!text) return [];
    const list = text.split(',').map(x => x.trim());
    requirePlan(list.every(x => /^[1-9]\d*$/.test(x)) && new Set(list).size === list.length, '節點編號格式有誤或重複');
    return list.map(Number);
}
function fromSpec({spec, level, sets, sockets, attrs, variants}) {
    requirePlan(['', '0', 'nil'].includes(spec.secondaryAscendClassId || ''), '暫不支援第二昇華');
    const points = Object.fromEntries(ids(spec.nodes).map(i => [i, 0]));
    sets.forEach((list, k) => {
        for (const id of ids(list)) {
            requirePlan(points[id] === 0, '武器組包含未分配或重複的點 ' + id);
            points[id] = k + 1;
        }
    });
    const attributes = {}, choices = {};
    for (const key of Object.keys(ATTR)) {
        for (const id of ids(attrs[key+'Nodes'])) {
            requirePlan(!attributes[id], '屬性點重複分配 ' + id);
            attributes[id] = key;
        }
    }
    for (const v of variants) {
        const id = Number(v.nodeId);
        requirePlan(!choices[id], '昇華選擇重複 ' + id);
        choices[id] = Number(v.effectId);
    }
    return {version:spec.treeVersion, classId:Number(spec.classInternalId || spec.classId),
        ascId:Number(spec.ascendClassId || 0), ascInternal:spec.ascendancyInternalId || '',
        sourceLevel:Number(level), level:100, quests:24, points, sockets:sockets.map(Number),
        attrs:attributes, variants:choices};
}

class Planner {
    constructor(tree, plan) {
        requirePlan(plan.version === '1_0', '僅支援 PoB2 天賦樹版本 1_0');
        const cls = tree.classes[plan.classId];
        requirePlan(Number.isInteger(plan.classId) && cls, '未知職業');
        this.job = cls.name;
        const asc = plan.ascInternal ? cls.asc.find(a => a[1] === plan.ascInternal) : cls.asc[plan.ascId-1];
        requirePlan(!plan.ascInternal || !plan.ascId || asc === cls.asc[plan.ascId-1], '職業和昇華編號不一致');
        requirePlan(Number.isInteger(plan.ascId) && ((!plan.ascId && !plan.ascInternal) || asc), '職業和昇華不相符');
        this.asc = asc?.[0];
        const family = this.asc === 'Abyssal Lich' ? 'Lich' : this.asc;
        this.nodes = {};
        this.edges = [];
        for (const [key, data] of Object.entries(tree.nodes)) {
            const id = Number(key);
            if ((data.asc && data.asc !== family) || (data.only && data.only !== this.asc)) continue;
            const n = {...data, ...(data.alts?.[this.job] || data.alts?.[this.asc]), id, adj:[]};
            if (n.classes?.includes(this.job)) this.start = id;
            if (n.kind === 'ascStart') this.ascStart = id;
            this.nodes[id] = n;
        }
        requirePlan(this.start && (!this.asc || this.ascStart), '找不到職業或昇華起點');
        for (const edge of tree.edges) {
            const a = this.nodes[edge[0]], b = this.nodes[edge[1]];
            if (!a || !b || a.asc !== b.asc) continue;
            a.adj.push(b.id);
            b.adj.push(a.id);
            this.edges.push(edge);
        }
        this.check(plan);
        this.plan = plan;
    }

    count(p) {
        let shared=0, asc=0, extra=0, weaponExtra=0;
        const sets=[0,0];
        for (const [id, mode] of Object.entries(p.points)) {
            const n=this.nodes[id];
            if (n.kind==='start' || n.kind==='ascStart') continue;
            if (n.asc) {
                if (!n.free) asc++;
                extra+=n.extra || 0;
                weaponExtra+=n.weaponExtra || 0;
                if (Number(id)===50042) sets[2] ??= 0;
            } else if (!mode) shared++;
            else sets[mode-1]=(sets[mode-1] || 0)+1;
        }
        return {shared, sets, used:shared+Math.max(...sets), asc, extra, weaponExtra};
    }

    check(p) {
        const {points, attrs, variants, sockets}=p;
        requirePlan(Number.isInteger(p.level) && p.level>=1 && p.level<=100 &&
            Number.isInteger(p.quests) && p.quests>=0 && p.quests<=24, '規劃等級須為 1–100，任務點須為 0–24');
        requirePlan(Number.isInteger(p.sourceLevel) && p.sourceLevel>=1 && p.sourceLevel<=100, '角色等級無效');
        requirePlan([points,attrs,variants].every(obj=>obj && typeof obj==='object' && !Array.isArray(obj)) &&
            Array.isArray(sockets), '方案欄位不完整');
        requirePlan(Object.keys(points).every(id=>/^[1-9]\d*$/.test(id)), '節點編號格式有誤');
        requirePlan(points[this.start]===0 && (!this.ascStart || points[this.ascStart]===0), '職業或昇華起點缺失，不能退起點');
        const allocated=Object.keys(points).map(Number);
        for (const id of allocated) {
            const n=this.nodes[id], m=points[id];
            requirePlan(n, '未知、隱藏或其他昇華的節點 '+id);
            requirePlan(!n.special, '暫不支援此特殊專精分支 '+id);
            requirePlan(Number.isInteger(m) && m>=0 && m<=(points[50042]===0?3:2), '無效武器組 '+id);
            requirePlan(n.kind!=='start' || id===this.start, '不能使用其他職業的起點');
            requirePlan(!m || (!n.asc && n.kind!=='key' && n.kind!=='socket'), '昇華、基石與珠寶槽只允許共享分配');
            for (const pre of n.requires || []) {
                requirePlan(points[pre]===0 || points[pre]===m, n.name+' 需要前置天賦 '+(this.nodes[pre]?.name || '')+' #'+pre);
            }
            if (n.kind==='attr') requirePlan(typeof attrs[id]==='string' && Object.hasOwn(ATTR,attrs[id]), '請指定屬性點 '+id+' 的屬性');
            if (n.variants) requirePlan(Number.isInteger(variants[id]) && Object.hasOwn(n.variants,variants[id]), '請指定有效的昇華選項 '+id);
        }
        for (const id of Object.keys(attrs)) {
            requirePlan(points[id]!=null && this.nodes[id]?.kind==='attr', '屬性覆蓋指向錯誤的節點 '+id);
        }
        for (const id of Object.keys(variants)) {
            requirePlan(points[id]!=null && this.nodes[id]?.variants, '昇華選項指向錯誤的節點 '+id);
        }
        requirePlan(sockets.every(id => Number.isInteger(id) && points[id]===0 && this.nodes[id]?.kind==='socket') &&
            new Set(sockets).size===sockets.length, '已鑲嵌珠寶的槽位不能退點或重複使用');
        const c=this.count(p);
        requirePlan(c.asc<=8, '昇華點數不足，最多 8 點');
        c.sets.forEach((num,k)=>requirePlan(num<=p.quests+c.weaponExtra, SETS[k+1]+' 超出可用專精點數'));
        requirePlan(c.used<=p.level-1+p.quests+c.extra, '普通點數不足，請先退點或提高規劃等級');
        // 从各自起点遍历。共享不能借用专属路线，武器之间也不能互相借路。
        for (const mode of [0,...c.sets.map((_,i)=>i+1)]) {
            const queue=[this.start];
            if (this.ascStart) queue.push(this.ascStart);
            const seen=new Set(queue);
            for (const i of queue) {
                for (const j of this.nodes[i].adj) {
                    if (!seen.has(j) && (points[j]===0 || points[j]===mode)) {
                        seen.add(j);
                        queue.push(j);
                    }
                }
            }
            const lost=allocated.filter(i=>points[i]===mode && !seen.has(i));
            requirePlan(!lost.length, SETS[mode]+'路徑會斷開，影響 '+lost.length+' 個點。請先退末端，或連接相鄰節點。');
        }
        return c;
    }

    change(p, id, mode, attr, variant) {
        const n=this.nodes[id];
        requirePlan(n, '請選擇目前職業或昇華的天賦');
        requirePlan(n.kind!=='start' && n.kind!=='ascStart', '職業或昇華起點不能加減');
        const next={...p, points:{...p.points}, attrs:{...p.attrs}, variants:{...p.variants}};
        if (p.points[id]!=null) {
            delete next.points[id];
            delete next.attrs[id];
            delete next.variants[id];
        } else {
            next.points[id]=mode;
            if (n.kind==='attr') next.attrs[id]=attr;
            if (n.variants) next.variants[id]=variant;
        }
        this.check(next);
        return next;
    }
}
// 未来加点图层：规划里还没点上的点，保留原顺序和序号。
function plannedLeft(points, planned) {
    return (planned || []).map(([id, mode, attr], i) => ({id, mode, attr, step:i+1})).filter(x => points[x.id]==null);
}
if (typeof module!=='undefined') module.exports={Planner, fromSpec, plannedLeft};
