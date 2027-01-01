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


test('job list joins only the rendered id and exact search; failed previews leave DOM intact',()=>{
  const url='https://www.zhipin.com/web/geek/jobs?query=AI&city=101210100';
  const site=vm.runInNewContext(source,{location:{href:url},URL});
  const state={url,query:'AI',items:[{id:'1',title:'产品经理',city:'西湖区',salary:'12K'}]};
  const preview={url:url.replace('/web/geek/jobs','/wapi/zpgeek/search/joblist.json'),status:200,
    responsePreview:JSON.stringify({code:0,zpData:{jobList:[{encryptJobId:'1',cityName:'杭州',salaryDesc:'50K'},
      {encryptJobId:'2',cityName:'北京'}]}})};
  const result=site.enrich([preview],state);
  assert.equal(result.matched_jobs,1);assert.equal(result.items.length,1);
  assert.equal(result.items[0].city,'杭州');assert.equal(result.items[0].salary,'12K');
  for(const change of [{url:preview.url.replace('AI','old')},{url:preview.url.replace('101210100','1')},
    {responseBodyTruncated:true},{responsePreview:'{'},{status:403}]){
    assert.equal(site.enrich([{...preview,...change}],state).matched_jobs,0);
  }
});

test('same job can supply readable pay when rendered salary is obscured',()=>{
 const url='https://www.zhipin.com/web/geek/jobs?query=AI&city=101210100';
 const site=vm.runInNewContext(source,{location:{href:url},URL});
 const state={url,query:'AI',items:[{id:'1',salary:'\ue000K',salary_status:'obfuscated_dom'}]};
 const preview={url:url.replace('/web/geek/jobs','/wapi/zpgeek/search/joblist.json'),status:200,
   responsePreview:{code:0,zpData:{jobList:[{encryptJobId:'1',salaryDesc:'12-16K'}]}}};
 const row=site.enrich([preview],state).items[0];
 assert.equal(row.salary,'12-16K');assert.equal(row.salary_source,'job_list');
 const changed={...preview,responsePreview:{code:0,zpData:{jobList:[{encryptJobId:'1',salaryDesc:'22-26K'}]}}};
 assert.equal(site.enrich([preview,changed],state).items[0].salary_conflict,true);
 assert.notEqual(row.salary_status,'obfuscated_dom');
});

test('Liepin reads experience ranges from an actual card line',()=>{
 const code=readFileSync(new URL('../browser_link/extension/sites/liepin.js',import.meta.url),'utf8');
 const card={innerText:'产品经理\n3-5年',querySelector:()=>null};
 const link={href:'https://www.liepin.com/job/123.shtml',innerText:'产品经理',closest:()=>card,getBoundingClientRect:()=>({width:1,height:1})};
 const document={querySelectorAll:s=>s.startsWith('a[href')?[link]:[],querySelector:()=>null,createElement:()=>({textContent:''})};
 const ctx={KRSites:{},URL,document,location:new URL('https://www.liepin.com/zhaopin/')};
 vm.runInNewContext(code,ctx);
 assert.equal(ctx.KRSites.liepin.extract().items[0].experience,'3-5年');
});

test('BOSS requires matching filter request and every displayed job ID',()=>{
 const params='query=qa&city=101&degree=203';
 const href='https://www.zhipin.com/web/geek/jobs?'+params;
 const site=vm.runInNewContext(source,{location:{href},URL});
 const state={items:[{id:'j1'},{id:'j2'}],url:href,query:'qa'};
 const response=(qs,ids)=>({url:'https://www.zhipin.com/wapi/zpgeek/search/joblist.json?'+qs,status:200,
   responsePreview:{code:0,zpData:{jobList:ids.map(encryptJobId=>({encryptJobId}))}}});
 const both=response(params,['j1','j2']);
 assert.equal(site.enrich([both],state).filtered_list_joined,true);
 assert.equal(site.enrich([response(params,['j1'])],state).filtered_list_joined,false);
 assert.equal(site.enrich([both,response('query=qa&city=101',['j1'])],state).filtered_list_joined,false);
 assert.equal(site.enrich([response(params+'&degree=202',['j1','j2'])],state).filtered_list_joined,false);
});
