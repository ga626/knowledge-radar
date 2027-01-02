"""筛选已生效但popover卸载的最小反馈；真实站点另以同关键字验收。"""
import json
from pathlib import Path
import shutil

import pytest


def test_background_search_uses_unicode_insert_without_visible_keypress():
    from runtime.process import silent_subprocess_run
    node = shutil.which('node')
    if not node:
        pytest.skip('Node runtime unavailable')
    module = (Path(__file__).resolve().parents[1] / 'src/runtime/xhs_search_filters.mjs').as_uri()
    script = r'''
import assert from 'node:assert/strict';
import {insertSearchQuery} from MODULE;
const inserted=[];
const page={
  insertText:async text=>inserted.push(text),
  pressKey:async()=>assert.fail('minimized page cannot receive native keypress'),
  cdp:async()=>assert.fail('no visibility guard bypass'),
};
await insertSearchQuery(page,'选品工具 100%');
assert.deepEqual(inserted,['选品工具 100%']);
let attempts=0;
await assert.rejects(insertSearchQuery({insertText:async()=>{attempts++;throw Error('unknown outcome');}},'x'),/unknown outcome/);
assert.equal(attempts,1);
'''.replace('MODULE', json.dumps(module))
    result = silent_subprocess_run([node, '--input-type=module'], input=script,
        capture_output=True, encoding='utf-8', timeout=10)
    assert result.returncode == 0, result.stderr


def test_filter_panel_reopens_without_replaying_filter_or_accepting_inactive_chip():
    from runtime.process import silent_subprocess_run
    node = shutil.which('node')
    if not node:
        pytest.skip('Node runtime unavailable')
    module = (Path(__file__).resolve().parents[1] / 'src/runtime/xhs_search_filters.mjs').as_uri()
    script = r'''
import assert from 'node:assert/strict';
import {searchAction,matchesQuery} from MODULE;
let now=0,opens=0,clicks=0,shown=false,selected=false;
Date.now=()=>now;
globalThis.setTimeout=(fn,ms)=>{now+=ms;fn();};
globalThis.location=new URL('https://www.xiaohongshu.com/search_result?keyword=A');
const el={closest:()=>null,getBoundingClientRect:()=>({width:10,height:10})};
const chip={...el,innerText:'图文',classList:{contains:()=>false},querySelector:()=>selected?{classList:{contains:()=>true}}:null,click:()=>{shown=false;clicks++;}};
const group={...el,children:[{tagName:'SPAN',innerText:'笔记类型'}],querySelectorAll:()=>[chip]};
const panel={...el,querySelectorAll:()=>[group]};
const trigger={...el,click:()=>{shown=true;opens++;}};
let change=true;
const row={...el,querySelector:()=>({pathname:'/search_result/'+(change && clicks>=2 && now>1100?'new':'old')})};
globalThis.document={querySelectorAll:s=>s.includes('filter-panel')?(shown?[panel]:[]):
  s.includes('ai-chat-filter')?[trigger]:s.includes('section.note-item')?[row]:[]};
const act=()=>searchAction('filter','A','image',null,matchesQuery);
const inactive=await act();assert.equal(inactive.panel_verified,false);assert.equal(clicks,1);assert.equal(opens,2);
chip.click=()=>{shown=false;selected=true;clicks++;};now=0;
assert.equal((await act()).refresh,'ids_changed');assert.equal(clicks,2);assert.equal(opens,3);
selected=false;change=false;now=0;assert.equal((await act()).refresh,'not_confirmed');assert.equal(clicks,3);
// Hidden cards belong to the current DOM. Cached initial payloads must never confirm refresh.
globalThis.setTimeout=(fn,ms)=>{now+=Math.max(ms,1000);fn();};
document.hidden=true; row.getBoundingClientRect=()=>({width:0,height:0});
selected=false;now=0;
const live=(doc,loc,q,kind,n,loaded,hidden)=>{
  assert.equal(hidden,true); assert.deepEqual(loaded,[]);
  return [{url:'https://www.xiaohongshu.com/explore/'+(clicks===4?'after':'before')}];
};
const hidden=await searchAction('filter','A','image',null,matchesQuery,live,[{noteId:'stale'}]);
assert.equal(hidden.refresh,'ids_changed');assert.equal(clicks,4);

'''.replace('MODULE', json.dumps(module))
    result = silent_subprocess_run([node, '--input-type=module'], input=script,
        capture_output=True, encoding='utf-8', timeout=10)
    assert result.returncode == 0, result.stderr


def test_search_navigation_waits_same_submission_and_preserves_literal_percent():
    from runtime.process import silent_subprocess_run
    node = shutil.which('node')
    if not node:
        pytest.skip('Node runtime unavailable')
    module = (Path(__file__).resolve().parents[1] / 'src/runtime/xhs_search_filters.mjs').as_uri()
    script = r'''
import assert from 'node:assert/strict';
import {matchesQuery,searchAction,searchSubmissionButtons,runSearch} from MODULE;
const attachment={name:'add'}, submitButton={name:'search'}, hidden={hidden:true};
let buttons=[submitButton,hidden];
const input={id:'search-input-in-feeds',closest:()=>({contains:e=>e===input,querySelectorAll:selector=>{
  assert.equal(selector.includes('ai-input-action-btn'),false);return buttons;
}})};
const visible=e=>!e.hidden;
assert.deepEqual(searchSubmissionButtons(input,()=>assert.fail('unscoped search'),visible),[submitButton]);
buttons=[submitButton,submitButton];
assert.equal(searchSubmissionButtons(input,()=>[],visible).length,2);
assert.deepEqual(searchSubmissionButtons({...input,closest:()=>null},()=>[],visible),[]);
assert.deepEqual(searchSubmissionButtons({id:'search-input'},()=>[submitButton],visible),[submitButton]);
const query='100%25 学习';
const base='https://www.xiaohongshu.com';
let now=0;Date.now=()=>now;globalThis.setTimeout=(fn,ms)=>{now+=ms;fn();};
const row={closest:()=>null,getBoundingClientRect:()=>({width:1,height:1}),querySelector:()=>({pathname:'/search_result/abc'})};
globalThis.document={querySelectorAll:s=>now>=12000&&s.startsWith('section')?[row]:[]};
for(const [path,key] of [['search_result',query],['search_result_ai',encodeURIComponent(query)]]){
 now=0;globalThis.location=new URL(base+'/'+path+'?keyword='+encodeURIComponent(key));
 const ready=await searchAction('wait',query,'all',null,matchesQuery);
 assert.equal(ready.query_match,true);assert.equal(ready.elapsed_ms,12000);assert.equal(JSON.stringify(ready).includes('100%'),false);
}
now=0;assert.equal((await searchAction('wait','another','all',null,matchesQuery)).error,'search_navigation_timeout');assert.equal(now,20000);
let inserts=0,actions=0;
const page={goto:async()=>{},evaluateOnce:async()=>{actions++;return {ready:true};},insertText:async()=>{inserts++;throw Error('unknown');}};
await assert.rejects(runSearch(page,{withNativeInput:f=>f()},{keyword:query}),/unknown/);
assert.equal(inserts,1);assert.equal(actions,1);
'''.replace('MODULE', json.dumps(module))
    # Make the fake DOM clock accessible to the evaluated expression.
    result = silent_subprocess_run([node, '--input-type=module'], input=script,
        capture_output=True, encoding='utf-8', timeout=10)
    assert result.returncode == 0, result.stderr


def test_same_page_card_recovery_requires_exact_query_visible_signed_and_proven_type():
    from runtime.process import silent_subprocess_run
    node = shutil.which('node')
    if not node:
        pytest.skip('node required')
    module=(Path(__file__).parents[1]/'src/runtime/xhs_search_filters.mjs').as_uri()
    source="import {visibleSearchCards,searchAction,matchesQuery} from '"+module+"';"+r"""
    const location = new URL('https://www.xiaohongshu.com/search_result?keyword=AI');
    const card = (n,type,w=100,signed=true) => {
      const id=String(n).padStart(24,'0');
      const href=location.origin+'/search_result/'+id+(signed?'?xsec_token=test':'');
      const getBoundingClientRect=()=>({width:w,height:w});
      const root={getBoundingClientRect,querySelector:s=>s.includes('.title')?{innerText:'Test'+n}:null,
        getAttribute:()=>type, classList:{contains:()=>false}};
      return {href,getBoundingClientRect,closest:()=>root};
    };
    const doc={querySelectorAll:()=>[card(1,'video'),card(1,'video'),card(2,'image'),card(3,''),card(4,'image',0),card(5,'image',100,false)]};
    const typed=visibleSearchCards(doc,location,'AI','image',10,[{noteId:'3'.padStart(24,'0'),noteType:'normal'}]);
    if(typed.length!==2 || typed[1].title!=='Test3')throw Error('type not bound to visible card');
    globalThis.location=location;
    let blocked=false;
    const hiddenCard=n=>{
      const a=card(n,'image',0), root=a.closest();root.matches=()=>true;
      a.closest=s=>s.startsWith('section')?root:null;return a;
    };
    let live=[hiddenCard(1),hiddenCard(2)];
    globalThis.document={hidden:true,querySelector:()=>blocked?{}:null,querySelectorAll:s=>s.startsWith('a[')?live:[]};
    const read=(query='AI',kind='image',limit=2)=>searchAction('cards',query,kind,null,matchesQuery,visibleSearchCards,[],limit);
    const recovered=await read();
    if(!recovered.background || recovered.rows.length!==2)throw Error('minimized cards lost');
    if(!(await searchAction('wait','AI','image',null,matchesQuery,visibleSearchCards,[],2)).rendered)throw Error('not ready');
    if((await read('old')).error!=='search_query_not_applied')throw Error('stale query');
    for(const r of [await read('AI','video'),await read('AI','image',3)])if(r.rows.length)throw Error('wrong scope');
    blocked=true;if((await read()).rows.length)throw Error('blocked page');blocked=false;
    document.hidden=false;if((await read()).rows.length)throw Error('foreground zero layout');document.hidden=true;
    for(const bad of [hiddenCard(1),{...hiddenCard(2),href:live[1].href.split('?')[0]},
      {...hiddenCard(2),href:live[1].href.replace('www.xiaohongshu.com','example.org')}]){
      live=[hiddenCard(1),bad];if((await read()).rows.length)throw Error('unverified card');
    }
    console.log(JSON.stringify(['all','video','image','other'].map(t=>visibleSearchCards(doc,location,t==='other'?'old':'AI',t,10).map(r=>r.title))));
    """
    r=silent_subprocess_run([node,'--input-type=module','-e',source],capture_output=True,text=True,check=True)
    assert json.loads(r.stdout)==[['Test1','Test2','Test3'],['Test1'],['Test2'],[]]
