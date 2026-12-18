// 所有编辑和导入共用同一套 1_0 拓扑及点数检查。仅在通过后交给界面提交。
const SETS = ['共享', '武器组 I', '武器组 II', '武器组 III'];
const ATTR = {str:'力量', dex:'敏捷', int:'智慧'};
function requirePlan(ok, message) {
    if (!ok) throw new Error(message);
}
function ids(text) {
    if (!text) return [];
    const list = text.split(',').map(x => x.trim());
    requirePlan(list.every(x => /^[1-9]\d*$/.test(x)) && new Set(list).size === list.length, '节点编号格式有误或重复');
    return list.map(Number);
}
function fromSpec({spec, level, sets, sockets, attrs, variants}) {
    requirePlan(['', '0', 'nil'].includes(spec.secondaryAscendClassId || ''), '暂不支持第二升华');
    const points = Object.fromEntries(ids(spec.nodes).map(i => [i, 0]));
    sets.forEach((list, k) => {
        for (const id of ids(list)) {
            requirePlan(points[id] === 0, '武器组包含未分配或重复的点 ' + id);
            points[id] = k + 1;
        }
    });
    const attributes = {}, choices = {};
    for (const key of Object.keys(ATTR)) {
        for (const id of ids(attrs[key+'Nodes'])) {
            requirePlan(!attributes[id], '属性点重复分配 ' + id);
            attributes[id] = key;
        }
    }
    for (const v of variants) {
        const id = Number(v.nodeId);
        requirePlan(!choices[id], '升华选择重复 ' + id);
        choices[id] = Number(v.effectId);
    }
    return {version:spec.treeVersion, classId:Number(spec.classInternalId || spec.classId),
        ascId:Number(spec.ascendClassId || 0), ascInternal:spec.ascendancyInternalId || '',
        sourceLevel:Number(level), level:100, quests:24, points, sockets:sockets.map(Number),
        attrs:attributes, variants:choices};
}

class Planner {
    constructor(tree, plan) {
        requirePlan(plan.version === '1_0', '仅支持 PoB2 天赋树版本 1_0');
        const cls = tree.classes[plan.classId];
        requirePlan(Number.isInteger(plan.classId) && cls, '未知职业');
        this.job = cls.name;
        const asc = plan.ascInternal ? cls.asc.find(a => a[1] === plan.ascInternal) : cls.asc[plan.ascId-1];
        requirePlan(!plan.ascInternal || !plan.ascId || asc === cls.asc[plan.ascId-1], '职业和升华编号不一致');
        requirePlan(Number.isInteger(plan.ascId) && ((!plan.ascId && !plan.ascInternal) || asc), '职业和升华不匹配');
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
        requirePlan(this.start && (!this.asc || this.ascStart), '未找到职业或升华起点');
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
            Number.isInteger(p.quests) && p.quests>=0 && p.quests<=24, '规划等级须为 1–100，任务点须为 0–24');
        requirePlan(Number.isInteger(p.sourceLevel) && p.sourceLevel>=1 && p.sourceLevel<=100, '角色等级无效');
        requirePlan([points,attrs,variants].every(obj=>obj && typeof obj==='object' && !Array.isArray(obj)) &&
            Array.isArray(sockets), '方案字段不完整');
        requirePlan(Object.keys(points).every(id=>/^[1-9]\d*$/.test(id)), '节点编号格式有误');
        requirePlan(points[this.start]===0 && (!this.ascStart || points[this.ascStart]===0), '职业或升华起点缺失，不能退起点');
        const allocated=Object.keys(points).map(Number);
        for (const id of allocated) {
            const n=this.nodes[id], m=points[id];
            requirePlan(n, '未知、隐藏或其他升华的节点 '+id);
            requirePlan(!n.special, '暂不支持此特殊专精分支 '+id);
            requirePlan(Number.isInteger(m) && m>=0 && m<=(points[50042]===0?3:2), '无效武器组 '+id);
            requirePlan(n.kind!=='start' || id===this.start, '不能使用其他职业的起点');
            requirePlan(!m || (!n.asc && n.kind!=='key' && n.kind!=='socket'), '升华、基石与珠宝槽只允许共享分配');
            for (const pre of n.requires || []) {
                requirePlan(points[pre]===0 || points[pre]===m, n.name+' 需要前置天赋 '+(this.nodes[pre]?.name || '')+' #'+pre);
            }
            if (n.kind==='attr') requirePlan(typeof attrs[id]==='string' && Object.hasOwn(ATTR,attrs[id]), '请指定属性点 '+id+' 的属性');
            if (n.variants) requirePlan(Number.isInteger(variants[id]) && Object.hasOwn(n.variants,variants[id]), '请指定有效的升华选项 '+id);
        }
        for (const id of Object.keys(attrs)) {
            requirePlan(points[id]!=null && this.nodes[id]?.kind==='attr', '属性覆盖指向错误的节点 '+id);
        }
        for (const id of Object.keys(variants)) {
            requirePlan(points[id]!=null && this.nodes[id]?.variants, '升华选项指向错误的节点 '+id);
        }
        requirePlan(sockets.every(id => Number.isInteger(id) && points[id]===0 && this.nodes[id]?.kind==='socket') &&
            new Set(sockets).size===sockets.length, '已镶嵌珠宝的槽位不能退点或重复使用');
        const c=this.count(p);
        requirePlan(c.asc<=8, '升华点数不足，最多 8 点');
        c.sets.forEach((num,k)=>requirePlan(num<=p.quests+c.weaponExtra, SETS[k+1]+' 超出可用专精点数'));
        requirePlan(c.used<=p.level-1+p.quests+c.extra, '普通点数不足，请先退点或提高规划等级');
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
            requirePlan(!lost.length, SETS[mode]+'路径会断开，影响 '+lost.length+' 个点。请先退末端，或连接相邻节点。');
        }
        return c;
    }

    change(p, id, mode, attr, variant) {
        const n=this.nodes[id];
        requirePlan(n, '请选择当前职业或升华的天赋');
        requirePlan(n.kind!=='start' && n.kind!=='ascStart', '职业或升华起点不能加减');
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
if (typeof module!=='undefined') module.exports={Planner, fromSpec};
