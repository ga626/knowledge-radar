import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

for(const label of ['Show transcript','显示转写文稿']) test(`YouTube reads ${label} without forging completeness or language`,async()=>{
 let expanded=false, requested=false, waits=0;
 const visible={getBoundingClientRect:()=>({width:100,height:20})};
 const more={...visible,click:()=>{expanded=true;}};
 const button={...visible,innerText:label,click:()=>{requested=true;}};
 const row=text=>({...visible,innerText:text,querySelector:()=>null});
 const document={readyState:'complete',body:{innerText:'video'},title:'Video',
   querySelector:s=>s.includes('#expand')?more:null,
   querySelectorAll:s=>s.includes('ytd-transcript-segment-renderer')?(requested?[row('00:01 First'),...(waits>3?[row('00:02 Second')]:[])]:[]):expanded&&waits>=2?[button]:[]};
 const context={document,location:{href:'https://www.youtube.com/watch?v=abc12345678'},URL,KRSites:{},
   KRWaitForChange:async()=>{waits++;}};
 context.globalThis=context;
 vm.runInNewContext(readFileSync(new URL('../browser_link/extension/sites/youtube.js',import.meta.url),'utf8'),context);
 const result=await context.KRSites.youtube.extract('transcript',{url:context.location.href,language:'zh'},new AbortController().signal);
 assert.equal(expanded,true);assert.equal(requested,true);
 assert.match(result.transcript,/First/);assert.match(result.transcript,/Second/);
 assert.equal(result.language,'');assert.equal(result.completeness,'unverified');
 assert.ok(result.transcript_diagnostics.panel_rows>=2);
});
