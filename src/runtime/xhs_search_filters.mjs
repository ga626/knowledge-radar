export function searchSubmissionButtons(input, matches, visible) {
  if (!['search-input-in-feeds', 'search-input-ai'].includes(input.id)) {
    return matches('.search-icon, .single-line-search-btn');
  }
  // The feed AI input has an add/attachment button on the left. Submit only
  // through the unique search button in this input's own row.
  const row = input.closest('.single-line-row');
  if (!row || !row.contains(input)) return [];
  return [...row.querySelectorAll('button.single-line-search-btn')].filter(visible);
}

export async function insertSearchQuery(page, text) {
  // 扩展的Unicode插入可作用于已绑定的后台输入框；End是无关的可见页
  // 键盘操作，会在最小化窗口抛错。提交仍由后续同页校验/唯一按钮完成。
  await page.insertText(text);
}

// Independent of OpenCLI's masonry measurements. Only read this query's
// rendered, signed search results; never infer image from a missing video icon.
export function visibleSearchCards(doc, location, query, kind, limit, loaded=[], background=false, listingPath="") {
  const page=new URL(location.href);
  if(page.origin!=='https://www.xiaohongshu.com' || (listingPath ? page.pathname!==listingPath : !['/search_result','/search_result_ai'].includes(page.pathname)))return [];
  const keyword=page.searchParams.get('keyword');
  if(!listingPath && (!query || (keyword!==query && !(page.pathname==='/search_result_ai' && keyword===encodeURIComponent(query)))))return [];
  const visible=el=>{
    const r=el?.getBoundingClientRect();
    return r?.width>0 && r.height>0 && (!el.checkVisibility || el.checkVisibility({checkOpacity:true,checkVisibilityCSS:true}));
  };
  const types=new Map(loaded.map(row=>[row.noteId,row.noteType]));
  const rows=[], seen=new Set();
  for(const a of doc.querySelectorAll('a[href*="/search_result/"],a[href*="/explore/"]')){
    const root=a.closest('section,.note-item,[data-note-id]');
    if(!root || root.classList.contains('query-note-item'))continue;
    if(background){
      if(doc.hidden!==true || !root.matches('section.note-item') || a.closest('[hidden],[inert],[aria-hidden="true"]'))continue;
    }else if(!visible(root) || !visible(a))continue;
    let url;
    try{url=new URL(a.href,page);}catch{continue;}
    const id=url.pathname.match(/^\/(?:search_result|explore)\/([a-f0-9]{24})$/)?.[1];
    if(!id || seen.has(id) || url.origin!==page.origin || url.username || url.password || !url.searchParams.get('xsec_token')?.trim())continue;
    const label=root.getAttribute('data-note-type') || root.getAttribute('data-type') || types.get(id);
    const type=label==='video' || root.querySelector('video,.play-icon,.video-icon')?'video':
      ['normal','image'].includes(label) || root.querySelector('.image-count,.multi-image')?'image':'unknown';
    if(['image','video'].includes(kind) && type!==kind)continue;
    const text=selector=>root.querySelector(selector)?.innerText?.trim() || '';
    const title=text('.title,.footer .desc,[class*="note-title"]') || loaded.find(x=>x.noteId===id)?.title;
    if(typeof title!=='string' || !title.trim())continue;
    seen.add(id);
    const author_id=root.querySelector('a[href*="/user/profile/"]')?.pathname?.match(/^\/user\/profile\/([a-f0-9]{24})$/)?.[1];
    rows.push({title,...(author_id?{author_id}:{}),author:text('.author .name,.author-wrapper .name,.author-name,.nick-name'),likes:text('.like-wrapper .count,.like-count,.count'),url:url.href,type,rank:rows.length+1});
    if(rows.length>=limit)break;
  }
  return rows;
}

// Browser actions are owned by KR. Only the stable page bridge crosses the boundary.
export function matchesQuery(location, query) {
  const url = new URL(location.href);
  const keyword = url.searchParams.get('keyword');
  return url.origin==='https://www.xiaohongshu.com' && ['/search_result','/search_result_ai'].includes(url.pathname) &&
    (keyword===query || (url.pathname==='/search_result_ai' && keyword===encodeURIComponent(query)));
}

export async function searchAction(action, query, kind, buttons, sameQuery, cards, loaded, target=10) {
  const wait = ms => new Promise(resolve=>setTimeout(resolve,ms));
  const visible = el => el && el.getBoundingClientRect().width>0 && el.getBoundingClientRect().height>0 &&
    !el.closest('[hidden],[inert],[aria-hidden="true"]') && (!el.checkVisibility || el.checkVisibility({opacityProperty:true,visibilityProperty:true}));
  const find = (selector,root=document) => [...root.querySelectorAll(selector)].filter(visible);
  const wall = () => {
    if(location.origin!=='https://www.xiaohongshu.com' || /captcha|website-login\/error/.test(location.pathname) ||
        find('.captcha-container,.verify-container').length || /请求太频繁|访问频次异常|安全限制|Requests too frequent/i.test(document.body?.innerText||'')) return 'SECURITY_BLOCK';
    if(find('#login-btn').length || /登录后查看搜索结果/.test(document.body?.innerText||''))return 'AUTH_REQUIRED';
  };
  const until = async (read,ms,fallback) => {
    const end=Date.now()+ms;
    do {
      const blocked=wall(); if(blocked)return {error:blocked};
      const state=read(); if(state)return state;
      await wait(100);
    } while(Date.now()<end);
    return fallback;
  };
  if(action==='focus'||action==='submit')return until(()=>{
    const inputs=find('#search-input,#search-input-in-feeds,#search-input-ai');
    if(inputs.length>1)return {error:'ambiguous_search_input'};
    const input=inputs[0];
    if(!input || input.disabled || input.readOnly || !['INPUT','TEXTAREA'].includes(input.tagName))return;
    if(action==='focus'){input.focus();input.select();return {ready:true};}
    if(input.value!==query)return;
    const choices=buttons(input,find,visible);
    if(choices.length!==1)return {error:'ambiguous_or_missing_search_button'};
    if(choices[0].disabled || choices[0].getAttribute('aria-disabled')==='true')return;
    choices[0].click();return {submitted:true};
  },5000,{error:action==='focus'?'search_input_not_available':'search_input_not_filled'});
  const links='section.note-item,section:has(a[href*="/search_result/"]),section:has(a[href*="/explore/"])';
  const ids=()=>{
    const visibleIds=find(links).map(row=>row.querySelector('a[href*="/search_result/"],a[href*="/explore/"]')?.pathname?.split('/').pop()).filter(Boolean);
    // The hidden tab has no painted layout. Only live signed DOM links establish its baseline.
    const live=visibleIds.length || document.hidden!==true || !cards ? visibleIds :
      cards(document,location,query,'all',target,[],true).map(row=>new URL(row.url).pathname.split('/').pop());
    return [...new Set(live)].sort();
  };
  const empty=()=>find('.search-empty-wrapper').length>0;
  const busy=()=>find('.search-layout .loading,.feeds-container .loading,.search-layout [aria-busy="true"],.feeds-container [aria-busy="true"],.search-layout[aria-busy="true"],.feeds-container[aria-busy="true"]').length>0;
  // A minimized Chrome window may have signed results but no painted layout.
  // Require the exact page, full requested count and live, distinct note cards.
  const backgroundRows=()=>{
    if(document.hidden!==true || !sameQuery(location,query) || empty() || busy() ||
       document.querySelector('.captcha-container,.verify-container,#login-btn,[aria-busy="true"]'))return [];
    const rows=cards(document,location,query,kind,target,loaded,true);
    return rows.length===target ? rows : [];
  };
  if(action==='wait'){
    const started=Date.now();
    return until(()=>sameQuery(location,query) && (ids().length || empty() || backgroundRows().length) ?
      {query_match:true,rendered:true,elapsed_ms:Date.now()-started,budget_ms:20000,empty:empty()&&!ids().length}:null,20000,{error:'search_navigation_timeout'});
  }
  const blocked=wall();if(blocked)return {error:blocked};
  if(!sameQuery(location,query))return {error:'search_query_not_applied'};
  if(action==='cards'){
    const rows=cards(document,location,query,'all',Math.max(target,document.querySelectorAll(links).length),loaded);
    const fallback=rows.length<target ? backgroundRows() : [];
    return {rows:fallback.length?fallback:rows,background:!!fallback.length,empty:empty(),busy:busy()};
  }
  if(action==='scroll'){
    const last=find(links).at(-1);if(last)last.scrollIntoView({block:'end'});
    return {scrolled:!!last};
  }
  const panels=()=>find('.search-layout__top > .filter > .filter-panel,.filter.ai-chat-filter > .filter-panel');
  const open=async()=>{
    if(!panels().length){
      const trigger=find('.search-layout__top > .filter,.filter.ai-chat-filter');
      if(trigger.length!==1)return false;
      trigger[0].click();
      await until(()=>panels().length>0,1500,false);
    }
    return panels().length===1;
  };
  const option=()=>{
    if(panels().length!==1)return;
    const groups=find('.filters',panels()[0]).filter(g=>[...g.children].some(c=>c.tagName==='SPAN'&&c.innerText.trim()===(kind==='latest'?'排序依据':'笔记类型')));
    if(groups.length!==1)return;
    const choices=find('.tag-container > .tags',groups[0]).filter(c=>c.innerText.trim()===(kind==='latest'?'最新':kind==='image'?'图文':'视频'));
    if(choices.length===1)return choices[0];
  };
  const selected=el=>!!el && (el.matches?.('.active,.selected,.is-active,[aria-pressed=true],[aria-selected=true],[data-state=checked]') || el.classList.contains('active') || !!el.querySelector?.('.active,.selected,.is-active,[aria-pressed=true],[aria-selected=true],[data-state=checked]'));
  const limited={panel_verified:false,refresh:'not_confirmed'};
  // Early cards can belong to the initial hydration. Wait for an idle baseline
  // before comparing IDs, otherwise the first paint looks like a filter refresh.
  // Background tabs can throttle timers. Measure elapsed stability across distinct observations.
  let baseline='', quietSince=null, samples=0;
  const ready=await until(()=>{
    if(!sameQuery(location,query))return {error:'search_query_not_applied'};
    const key=ids().join(',');
    samples++;
    if(!key || busy())quietSince=null;
    else if(key!==baseline || quietSince===null)quietSince=Date.now();
    baseline=key;return quietSince!==null && Date.now()-quietSince>=700;
  },5000,false);
  if(ready?.error)return ready;
  if(!ready)return {...limited,reason:'unstable_baseline',samples,has_ids:!!baseline,busy:busy()};
  if(!await open())return {...limited,reason:'panel_unavailable'};
  const chip=option();if(!chip)return {...limited,reason:'chip_unavailable'};
  if(wall()||!sameQuery(location,query))return {error:wall()||'search_query_not_applied'};
  if(selected(chip))return {panel_verified:true,refresh:'already_selected'};
  const before=ids();let observedBusy=false, last='', stableSince=null;
  if(!before.length || before.join(',')!==baseline || busy())return {...limited,reason:'baseline_changed'};
  chip.click(); // One action. A closed popover can be reopened; never repeat the selection.
  await wait(100);
  // Some layouts close the popup on refresh. Do not re-open while the
  // pending filter is still loading, or toggle the same option again.
  if(!panels().length)await wait(650);
  const settled=await until(()=>{
    if(!sameQuery(location,query))return {error:'search_query_not_applied'};
    if(busy()){observedBusy=true;stableSince=null;return;}
    const now=ids(), signature=now.join(',');
    if(last!==signature || stableSince===null)stableSince=Date.now();
    last=signature;
    if(Date.now()-stableSince<300 || (!now.length&&!empty()))return;
    const changed=now.some(id=>!before.includes(id))||before.some(id=>!now.includes(id));
    if((changed||observedBusy) && (selected(option())||!panels().length))return {panel_verified:selected(option()),refresh:changed?'ids_changed':'loading_finished'};
  },3500,null);
  if(settled?.error||settled?.panel_verified)return settled;
  if(!panels().length&&!wall()&&sameQuery(location,query))await open();
  const active=selected(option());
  const final=ids();
  const changed=final.some(id=>!before.includes(id))||before.some(id=>!final.includes(id));
  return {panel_verified:active,refresh:!busy() && (final.length || empty()) && final.join(',')===last && stableSince!==null && Date.now()-stableSince>=300 ? (settled?.refresh || (changed?'ids_changed':'not_confirmed')) : 'not_confirmed',
    reason:active?'final_recheck':!panels().length?'panel_closed':!option()?'chip_unavailable':'inactive_chip',ids_changed:changed};
}

export async function runSearch(page, attention, request) {
  const {keyword}=request;
  const kind=request.listing==='latest'?'latest':request.search_type;
  if(request.listing==='feed'||request.listing==='author')return readListing(page,request);
  const typed=['image','video'].includes(kind), limit=Math.max(1,request.limit||10);
  async function act(action) {
    const args=JSON.stringify([action,keyword,kind]);
    const loaded=['wait','cards'].includes(action) ? request.searchCardState || '[]' : '[]';
    const js=`(${searchAction})(...${args},${searchSubmissionButtons},${matchesQuery},${visibleSearchCards},${loaded},${limit})`;
    const result=await (['cards','wait'].includes(action)?page.evaluate(js):page.evaluateOnce(js));
    if(result?.error)throw Object.assign(new Error(result.error),{code:result.error});
    return result;
  }
  await page.goto('https://www.xiaohongshu.com/explore');
  await attention.withNativeInput(async()=>{
    if(!(await act('focus'))?.ready)throw Error('search_input_not_available');
    await insertSearchQuery(page,keyword);
    if(!(await act('submit'))?.submitted)throw Object.assign(Error('unknown submission'),{code:'COMMAND_RESULT_UNKNOWN'});
  });
  const navigation=await act('wait');
  if(!navigation?.query_match)throw Error('search_navigation_timeout');
  const filter=(typed||kind==='latest') && !navigation.empty ? await act('filter') : {panel_verified:false,refresh:'not_requested'};
  const items=new Map();let idle=0, mixed=false, empty=false, background=false;
  const deadline=Date.now()+30000;
  while(Date.now()<deadline && idle<4 && items.size<limit){
    const snapshot=await act('cards');
    if(!Array.isArray(snapshot?.rows))throw Error('search_cards_unavailable');
    if(snapshot.busy){await page.wait({time:0.35,timeout:2});continue;}
    if(snapshot.background)background=true;
    const before=items.size;
    for(const row of snapshot.rows){
      if(typed && row.type!==kind){mixed=true;continue;}
      const id=new URL(row.url).pathname.split('/').pop();
      if(!items.has(id))items.set(id,{...row,rank:items.size+1});
      if(items.size>=limit)break;
    }
    empty=snapshot.empty&&!snapshot.rows.length;
    if(empty || items.size>=limit)break;
    idle=items.size===before?idle+1:0;
    if(snapshot.rows.length && idle<4)await act('scroll');
    await page.wait({time:0.4,timeout:2});
  }
  if(!items.size&&!empty)throw Object.assign(Error('search cards unconfirmed'),{code:'search_cards_unconfirmed'});
  const unconfirmed=(typed||kind==='latest') && (!filter.panel_verified || filter.refresh==='not_confirmed' || mixed);
  return {rows:[...items.values()],navigation:{...navigation,filter:{...filter,mixed}},
    recovery:unconfirmed || background ? {source:background?'background_signed_cards':'visible_signed_cards',
      reason:unconfirmed?'filter_not_confirmed':'minimized_layout',
      filter_panel_verified:filter.panel_verified,returned:items.size} : undefined};
}


async function readListing(page,request){
  const author=request.listing==='author';
  if(author&&!/^[a-f0-9]{24}$/.test(request.author_id))throw Error('invalid_author_id');
  const path=author?'/user/profile/'+request.author_id:'/explore';
  await page.goto('https://www.xiaohongshu.com'+path);
  const rows=new Map(),deadline=Date.now()+30000;
  for(let idle=0;idle<6 && rows.size<request.limit && Date.now()<deadline;){
    const view=await page.evaluate(`(() => {
      if(document.querySelector('.captcha-container,.verify-container'))return {error:'SECURITY_BLOCK'};
      if(document.querySelector('#login-btn'))return {error:'AUTH_REQUIRED'};
      const path=${JSON.stringify(path)};
      if(location.origin!=='https://www.xiaohongshu.com'||location.pathname!==path)return {error:'listing_identity_mismatch'};
      const cards=(${visibleSearchCards})(document,location,'','all',500,${request.searchCardState||'[]'},false,path);
      return {cards};
    })()`);
    if(view.error)throw Object.assign(Error(view.error),{code:view.error});
    const before=rows.size;
    for(const row of view.cards){
      if(author&&row.author_id!==request.author_id)continue;
      const id=new URL(row.url).pathname.split('/').pop();
      if(!rows.has(id))rows.set(id,{...row,rank:rows.size+1});
      if(rows.size>=request.limit)break;
    }
    idle=before===rows.size?idle+1:0;
    if(rows.size<request.limit){
      if(view.cards.length)await page.evaluateOnce(`(() => {document.querySelectorAll('section.note-item').item(document.querySelectorAll('section.note-item').length-1)?.scrollIntoView({block:'end'});return true})()`);
      await page.wait({time:0.55,timeout:2});
    }
  }
  if(!rows.size)throw Error('search_cards_unconfirmed');
  return {rows:[...rows.values()],navigation:{listing:request.listing,author_id:request.author_id,coverage:'visible_signed_cards'}};
}
