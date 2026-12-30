import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
const source=readFileSync(new URL('../src/collectors/platform/boss_dom.js',import.meta.url),'utf8');
test('BOSS security redirect is a risk signal even without a dialog',async()=>{
 const document={title:'Please wait',body:{innerText:''},querySelectorAll:()=>[],querySelector:()=>null};
 const site=vm.runInNewContext(source,{document,location:{href:'https://www.zhipin.com/web/passport/zp/security.html',pathname:'/web/passport/zp/security.html'},URL});
 const state=await site.extract('search');
 assert.equal(state.risk,true);assert.equal(state.login,false);assert.equal(state.items.length,0);
});

test('BOSS salary status comes only from the salary field',async()=>{
 const visible={getBoundingClientRect:()=>({width:1,height:1})};
 for (const [salary,expected] of [['','missing'],['  ','missing'],['12K','readable_dom'],['\ue000','obfuscated_dom']]) {
  const card={innerText:'artist \ue001',querySelector:sel=>sel==='.salary'?{...visible,innerText:salary}:null};
  const a={...visible,innerText:'artist',getAttribute:()=>'/job_detail/test.html',closest:()=>card};
  const document={body:{innerText:'artist'},querySelectorAll:sel=>sel.startsWith('a[href')?[a]:[],querySelector:()=>null};
  const site=vm.runInNewContext(source,{document,location:{href:'https://www.zhipin.com/web/geek/jobs',pathname:'/web/geek/jobs'},URL});
  const state=await site.extract('search');
  assert.equal(state.items[0].salary_status,expected);
 }
});


test('BOSS waits for the avatar on verification without reloading',async()=>{
 let n=0;
 const avatar={getBoundingClientRect:()=>({width:32,height:32})};
 const document={body:{innerText:'加载中'},querySelectorAll:s=>s.includes('nav-figure')&&++n>=3?[avatar]:[]};
 const site=vm.runInNewContext(source,{document,location:{href:'https://www.zhipin.com/',pathname:'/'},setTimeout:f=>f()});
 assert.equal((await site.extract('auth_verify')).authenticated_ui,true);
});
