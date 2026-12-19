// node research/passive_tree/test.cjs <generated HTML>
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {Planner, fromSpec, plannedLeft} = require('./rules.js');
const html = fs.readFileSync(process.argv[2], 'utf8');
const {tree, initial} = JSON.parse(html.match(/<script id="payload" type="application\/json">(.+)<\/script>/)[1]);
const planner = new Planner(tree, fromSpec(initial));
const base = planner.plan;
assert.equal(Object.keys(base.points).length, 130);
assert.deepEqual(planner.count(base), {shared:78, sets:[22,22], used:100, asc:6, extra:0, weaponExtra:0});
assert.equal(Object.keys(base.attrs).length, 19);
assert.equal(base.sockets.length, 2);
assert.throws(()=>planner.change(base,44683,0), /起點/);
assert.throws(()=>planner.change(base,5162,0), /起點/);
assert.throws(()=>planner.change(base,25070,0), /武器組 I.*4/);
assert.throws(()=>planner.change(base,25809,0), /珠寶/);
assert.throws(()=>planner.change(base,10451,0), /相鄰|連接/);
assert.throws(()=>planner.change(base,2024,0), /前置/);
assert.throws(()=>planner.change(base,45406,0), /昇華|職業/);
assert.throws(()=>planner.change(base,14793,1), /共享/);
assert.throws(()=>planner.change({...base,level:77},17367,0), /點數/);
const minus=planner.change(base,42750,0);
assert.equal(planner.count(minus).used,99);
assert.equal(planner.count(planner.change(minus,17367,0)).used,100);
assert.equal(planner.count(base).used,100);
assert.throws(()=>planner.check({...base,points:{...base.points,999999:0}}), /未知/);
assert.throws(()=>planner.check({...base,points:{...base.points,42747:1}}), /共享/);
assert.throws(()=>planner.check({...base,points:{...base.points,44683:1}}), /起點/);
assert.throws(()=>planner.check({...base,points:{...base.points,17367:2,18314:2,26034:2}}), /武器組 II/);
const split=planner.change(base,17367,1);
assert.equal(planner.count(split).used,101);
assert.equal(planner.count(planner.change(split,18314,2)).used,101);
assert.throws(()=>new Planner(tree,{...base,version:'0_5'}), /版本/);
assert.throws(()=>new Planner(tree,{...base,classId:1}), /起點|職業|昇華/);
assert.throws(()=>new Planner(tree,{...base,attrs:{...base.attrs,42750:'str'}}), /屬性/);
assert.throws(()=>new Planner(tree,{...base,attrs:{...base.attrs,722:'bad'}}), /屬性/);

// 21142 只经武器 I 接入。共享和武器 II 都不能借用这条路。
assert.throws(()=>planner.change(base,21142,0), /路徑/);
assert.throws(()=>planner.change(base,21142,2), /路徑/);
assert.equal(planner.change(base,21142,1).points[21142],1);
assert.throws(()=>planner.change(base,2408,0), /屬性/);
assert.equal(planner.change(base,2408,0,'int').attrs[2408],'int');
const step=planner.change(base,25344,0);
assert.throws(()=>planner.change(step,11312,0), /昇華選項/);
const last=planner.change(step,11312,0,null,176);
assert.equal(planner.count(last).asc,8);
assert.throws(()=>planner.change(last,33215,0), /昇華點數/);
assert.throws(()=>new Planner(tree,{...base,ascId:2}), /昇華/);
assert.throws(()=>fromSpec({...initial,sets:['1420','1420']}), /重複/);
assert.throws(()=>fromSpec({...initial,spec:{...initial.spec,nodes:'123,123'}}), /重複/);
assert.throws(()=>planner.check({...base,points:{...base.points,'09050':0}}), /編號/);
// 每一个通过校验的操作都必须能够沿原属性、武器分配和升华选择还原。
let reversible=0;
for (const n of Object.values(planner.nodes)) {
    let next;
    try { next=planner.change(base,n.id,0,'dex',176); }
    catch (err) { assert.equal(err.constructor,Error); continue; }
    const copy=planner.change(next,n.id,base.points[n.id],base.attrs[n.id],base.variants[n.id]);
    assert.deepEqual(copy,base);
    reversible++;
}
assert.ok(reversible>0);
// 未来加点图层只留还没点上的规划点，序号按规划顺序不变。
const wish=[[42750,0],[17367,0],[2408,0,'int']];
assert.deepEqual(plannedLeft(base.points,wish), [{id:17367,mode:0,attr:undefined,step:2},{id:2408,mode:0,attr:'int',step:3}]);
assert.deepEqual(plannedLeft(base.points,undefined), []);
console.log('77 级实树 · 计点、拓扑、武器隔离、特殊节点与错误导入检查通过。可逆操作',reversible);
