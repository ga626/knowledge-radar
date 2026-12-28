import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import {visibilityPolicy as policy,attentionController} from '../src/runtime/opencli_readiness.mjs';

for(const state of [{}, {risk:true}, {login:true}, {http_status:403}, {http_status:429},
  {failure_type:'native_command_timeout'}, {content:''}, {visibility:{hidden:true}},
  {interaction:{visible:false,kind:'captcha'}}, {interaction:{visible:true,kind:'rate_limit'}},
  {visibility:{hidden:true,dom_ready:true,stalled:true,reason:'empty_content'}},
  {visibility:{hidden:true,dom_ready:true,stalled:true,reason:'collapsed_layout_after_repair'}}]) {
  test('no speculative foreground: '+JSON.stringify(state),()=>assert.equal(policy.decide(state).action,'none'));
}
for(const kind of ['login','qr','captcha','slider']) {
  test('a concrete interaction presents once: '+kind,()=>{
    const state={interaction:{visible:true,kind}};
    assert.deepEqual(policy.decide(state),{action:'foreground',reason:'interaction_'+kind,manual:true});
    assert.equal(policy.decide(state,{presented:true}).action,'wait');
  });
}
test('renderer failure requires hidden, loaded and stalled signals together',()=>{
  const visibility={hidden:true,dom_ready:true,stalled:true,reason:'zero_viewport'};
  assert.equal(policy.decide({visibility}).action,'foreground');
  for(const field of ['hidden','dom_ready','stalled'])assert.equal(policy.decide({visibility:{...visibility,[field]:false}}).action,'none');
});

function pageFixture(initial) {
  let state=initial;
  const actions=[];
  const page={evaluate:async()=>state,wait:async()=>{},cdp:async(method,args)=>actions.push({method,...args})};
  return {page,actions,set:value=>state=value};
}

test('native input presents only an owned hidden page and restores after failure without replay',async()=>{
  const actions=[];
  const c=attentionController({evaluate:async()=>true},async(foreground,reason)=>actions.push({foreground,reason}),{allowForegroundRepair:true});
  let inputs=0;
  await assert.rejects(()=>c.withNativeInput(async()=>{inputs++;throw Error('input unknown');}),/input unknown/);
  assert.equal(inputs,1);
  assert.deepEqual(actions.map(a=>a.foreground),[true,false]);
  assert.equal(c.metadata().presented,false);
  actions.length=0;
  assert.equal(await c.withNativeInput(async()=>42),42);
  assert.deepEqual(actions.map(a=>a.foreground),[true]);
  await c.finish();
  assert.deepEqual(actions.map(a=>a.foreground),[true,false]);
  const changed=attentionController({evaluate:async()=>true},async()=>({skipped:true}),{allowForegroundRepair:true});
  await assert.rejects(()=>changed.withNativeInput(async()=>assert.fail('input after ownership change')),/ownership_changed/);
});
test('visibility recovery never navigates and always returns to background at completion',async()=>{
  const p=pageFixture({visibility:{hidden:true,dom_ready:true,reason:'zero_viewport'}});
  const c=attentionController(p.page,(foreground,reason)=>p.page.cdp("test-window-control",{foreground,reason}),{allowForegroundRepair:true});
  await c.observe();await c.observe();await c.finish();
  assert.equal(p.actions.filter(a=>a.foreground).length,1);
  assert.equal(p.actions.at(-1).foreground,false);
  assert.ok(p.actions.every(a=>a.method==='test-window-control'));
});
test('manual handoff survives call completion and ends when the actual control disappears',async()=>{
  const p=pageFixture({interaction:{visible:true,kind:'captcha'},visibility:{}});
  const c=attentionController(p.page,(foreground,reason)=>p.page.cdp("test-window-control",{foreground,reason}));
  await c.observe();await c.finish();assert.equal(p.actions.length,1);
  p.set({interaction:{visible:false},visibility:{}});
  await c.observe();assert.equal(p.actions.at(-1).foreground,false);
});
test('timeouts and broad risk classification do not cause a foreground fallback',async()=>{
  const p=pageFixture({risk:true,visibility:{hidden:true,dom_ready:true,reason:''}});
  const c=attentionController(p.page,(foreground,reason)=>p.page.cdp("test-window-control",{foreground,reason}));await c.observe();await c.finish();assert.deepEqual(p.actions,[]);
});

test('ordinary background work never foregrounds for native input or rendering repair',async()=>{
  const calls=[];
  let state=true;
  const page={evaluate:async()=>state,wait:async()=>{}};
  const c=attentionController(page,async foreground=>calls.push(foreground));
  let dispatched=0;
  await c.withNativeInput(async()=>{dispatched++;});
  state={visibility:{hidden:true,dom_ready:true,stalled:true,reason:'zero_viewport'}};
  const result=await c.observe();
  assert.equal(result.action,'background_blocked');
  assert.equal(dispatched,1);
  assert.deepEqual(calls,[]);
  assert.equal(c.metadata().foreground_suppressed,'visibility_zero_viewport');
});

async function contentScenario(manual) {
  const messages=[],listeners=[],changes=[];
  const activeTimers=new Set();
  let hidden=true,challenge=manual,extractions=0,observers=0;
  const schedule=(fn,delay)=>{
    const timer=setTimeout(()=>{activeTimers.delete(timer);fn();},delay);
    activeTimers.add(timer);return timer;
  };
  const unschedule=timer=>{activeTimers.delete(timer);clearTimeout(timer);};
  const dialog={innerText:'请拖动滑块完成验证',matches:()=>false,querySelector:()=>null,
    getBoundingClientRect:()=>({width:300,height:100})};
  const document={readyState:'complete',documentElement:{},body:{innerText:''},
    get hidden(){return hidden;},querySelector:()=>null,
    querySelectorAll:selector=>selector.includes('dialog') && challenge?[dialog]:[]};
  const chrome={runtime:{id:'ext',onMessage:{addListener:fn=>listeners.push(fn)},sendMessage:async message=>{
    messages.push(message);
    if(message.kind==='content-attention'){
      hidden=false;changes.push('foreground');
      if(manual)schedule(()=>{challenge=false;},20);
      return {action:'foreground',manual};
    }
  }}};
  const context=vm.createContext({chrome,document,location:{hostname:'www.zhipin.com',href:'https://www.zhipin.com/test'},
    getComputedStyle:()=>({display:'block',visibility:'visible'}),
    get innerWidth(){return hidden?0:1280;},get innerHeight(){return hidden?0:800;},
    KRSiteRoutes:{boss:['www.zhipin.com']},KRSites:{boss:{extract:async()=>{
      extractions++;return challenge?{risk:true}:hidden?{}:{content:'same document',authenticated_ui:manual};
    }}},AbortController,TextEncoder,setTimeout:schedule,clearTimeout:unschedule,console,
    MutationObserver:class{observe(){observers++;}disconnect(){observers--;}}});
  vm.runInContext(readFileSync(new URL('../browser_link/extension/visibility.js',import.meta.url),'utf8'),context);
  vm.runInContext(readFileSync(new URL('../browser_link/extension/content.js',import.meta.url),'utf8'),context);
  for(const listener of listeners)listener({kind:'extract',request_id:'test',generation:'g',platform:'boss',operation:'detail',timeout_ms:3000,payload:{}},{id:'ext'});
  const dispatch=id=>{
    for(const listener of listeners)listener({kind:'extract',request_id:id,generation:'g',platform:'boss',operation:'detail',timeout_ms:3000,payload:{}},{id:'ext'});
  };
  const waitResult=async id=>{
    const until=Date.now()+4000;
    while(Date.now()<until && !messages.some(m=>m.kind==='content-result' && m.request_id===id))await new Promise(r=>setTimeout(r,20));
    assert.ok(messages.some(m=>m.kind==='content-result' && m.request_id===id));
  };
  await waitResult('test');
  if(!manual)return {messages,changes,extractions};
  // 模拟人已解除验证；等待本身不应保留扩展定时器、观察器或重做提取。
  await new Promise(r=>setTimeout(r,40));
  const waiting={extractions,timers:activeTimers.size,observers};
  assert.equal(challenge,false);
  dispatch('next-related-request');await waitResult('next-related-request');
  return {messages,changes,extractions,waiting};
}
test('actual content loop continues the same DOM after confirmed hidden rendering failure',async()=>{
  const r=await contentScenario(false);
  assert.equal(r.messages.filter(m=>m.kind==='content-attention').length,1);
  assert.equal(r.messages.find(m=>m.kind==='content-result')?.data?.content,'same document');
  assert.ok(r.extractions>=2);
});
test('manual content handoff stays idle and resolves on the next explicit authenticated request',async()=>{
  const r=await contentScenario(true);
  assert.equal(r.messages.filter(m=>m.kind==='content-attention').length,1);
  assert.equal(r.messages.filter(m=>m.kind==='content-attention-resolved').length,0);
  assert.deepEqual(r.waiting,{extractions:1,timers:0,observers:0});
  assert.equal(r.messages.find(m=>m.kind==='content-result' && m.request_id==='test')?.data?.risk,true);
  assert.equal(r.messages.find(m=>m.kind==='content-result' && m.request_id==='next-related-request')?.data?.attention_resolved,true);
  assert.equal(r.extractions,2);
});

// 官方扩展与KR窗口管理之间的归属边界；不需要私有扩展命令。
import {officialWindowController,requireOfficialExtension} from '../src/runtime/opencli_readiness.mjs';
test('official extension accepted and derivative no longer required',()=>{
  assert.doesNotThrow(()=>requireOfficialExtension({extensionVersion:'1.0.26'},'search'));
  assert.doesNotThrow(()=>requireOfficialExtension({extensionVersion:'1.0.27'},'search'));
  assert.throws(()=>requireOfficialExtension({extensionVersion:'1.0.26.2'},'search'),/official/);
  assert.throws(()=>requireOfficialExtension({extensionVersion:'1.0.28'},'search'),/official/);
});
test('official controller restores title, minimizes only owned window and relinquishes after user adds tab',async()=>{
  let title='Research',tabs=[{id:2,windowId:5,title}],calls=[];
  const page={contextId:'official',evaluate:async code=>{
    if(code.includes('const title=document.title')){const before=title;title=JSON.parse(code.match(/document.title=(".*?");/)[1]);tabs[0].title=title;return before;}
    title=JSON.parse(code.split('document.title=')[1]);tabs[0].title=title;
  }};
  const load=async()=>({sendCommand:async(action,p)=>{
    assert.equal(action,'chrome-call');assert.equal(p.chromeMethod,'tabs.query');return tabs;
  }});
  const helper=async(p,r)=>{calls.push(r);return r.action==='bind'?{handle:9,pid:10}:{presentation_confirmed:true,observed_visibility:'minimized',focused:false};};
  const control=await officialWindowController(load,page,'python',{helper});
  assert.equal(title,'Research');assert.equal(calls[1].foreground,false);
  await control(true);assert.equal(calls.at(-1).foreground,true);
  tabs.push({id:3,windowId:5,title:'User page'});
  const n=calls.length;assert.equal((await control(false)).skipped,true);assert.equal(calls.length,n);
});
test('shared window is never minimized or focused by official controller',async()=>{
  const calls=[];let title='';
  const page={contextId:'official',evaluate:async code=>{calls.push(code);return title;}};
  let n=0;
  const load=async()=>({sendCommand:async()=>++n===1?[{id:1,windowId:3}]:[{id:1},{id:2}]});
  const control=await officialWindowController(load,page,'python',{helper:async()=>assert.fail('must not touch shared window')});
  assert.equal((await control(false)).reason,'kr_work_window_shared');
  assert.equal(calls.length,2);
});

for(const moved of [false,true])test(`window presentation rebinds after navigation without controlling a moved window: ${moved}`,async()=>{
  let title='Before navigation',binds=0;const requests=[];
  const page={contextId:'daily',evaluate:async code=>{
    if(code.includes('const title=document.title')){
      const prior=title;title=JSON.parse(code.match(/document.title=(".*?");/)[1]);return prior;
    }
    title=JSON.parse(code.split('document.title=')[1]);
  }};
  const load=async()=>({sendCommand:async()=>[{id:1,windowId:3,title:'stale native title'}]});
  const helper=async(p,r)=>{
    requests.push(r);
    if(r.action==='bind'){assert.match(title,/^KR-work-/);return {handle:++binds>1&&moved?99:9,pid:10};}
    assert.equal(r.title,title);return {};
  };
  const control=await officialWindowController(load,page,'python',{helper,initialBackground:false});
  title='Changed by navigation';
  const result=await control(true);
  assert.equal(title,'Changed by navigation');
  assert.equal(binds,2);
  assert.equal(requests.filter(r=>r.action==='present').length,moved?0:1);
  if(moved)assert.equal(result.reason,'kr_work_window_identity_changed');
});

test('login method chooser does not confuse SMS sign-in with a security challenge',()=>{
 const visible={getBoundingClientRect:()=>({width:240,height:120})};
 function observe(text,{qr=false,challenge=false}={}){
  const dialog={...visible,innerText:text,matches:()=>false,
   querySelector:s=>s.includes('img')?(qr?visible:null):s.includes('button')||s.includes('one-time-code')?visible:null};
  const document={body:{},querySelectorAll:s=>s.includes('dialog')?[dialog]:challenge?[visible]:[]};
  return vm.runInNewContext(`(${policy.observe.toString()})()`,{document,getComputedStyle:()=>({}),innerWidth:900,innerHeight:700}).interaction.kind;
 }
 const chooser='登录后推荐更懂你的笔记 可用小红书或微信扫码 手机号登录 获取验证码 登录';
 assert.equal(observe(chooser,{qr:true}),'qr');
 assert.equal(observe('手机号登录 获取验证码 登录'),'login');
 assert.equal(observe(chooser,{qr:true,challenge:true}),'captcha');
 assert.equal(observe(chooser+' 请完成人机验证',{qr:true}),'captcha');
 assert.equal(observe('请拖动滑块完成验证 手机号登录 获取验证码'),'slider');
 assert.equal(observe('请输入验证码'),'captcha');
});
