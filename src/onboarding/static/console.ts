declare const __TOKEN_JSON__: string;
const token=__TOKEN_JSON__,headers={'Content-Type':'application/json','X-KR-Setup-Token':token},$=s=>document.querySelector(s),plans={};let guides=[],capabilityPacks=[],activeGuide=null;
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])),duration=v=>{v=Math.max(0,Number(v||0));return v<60?'不足 1 分钟':v<3600?Math.floor(v/60)+' 分钟':v<86400?Math.floor(v/3600)+' 小时':Math.floor(v/86400)+' 天';},bytes=v=>v<1024?v+' B':v<1048576?(v/1024).toFixed(1)+' KiB':(v/1048576).toFixed(1)+' MiB';async function api(path,body,signal){
      const guard=new AbortController(),timer=setTimeout(()=>guard.abort(),path==='/api/data-move-apply'?1800000:['/api/browser-host-apply','/api/data-move-rollback'].includes(path)?180000:10000);
      const abort=()=>guard.abort();if(signal){if(signal.aborted)guard.abort();else signal.addEventListener('abort',abort,{once:true});}
      try{const r=await fetch(path,{signal:guard.signal,method:body?'POST':'GET',headers,body:body?JSON.stringify(body):undefined});const d=await r.json();
      if(r.status===403){consoleConnection('session');throw Error(d.error||'本机访问校验未通过，请刷新页面。');}
      consoleConnection('ready');if(!r.ok)throw Error(d.error||'操作未完成');return d;
      }catch(error){if(!signal?.aborted&&error.name!=='Error')consoleConnection('offline');throw error;
      }finally{clearTimeout(timer);signal?.removeEventListener('abort',abort);}}
      function consoleConnection(state){const bar=document.getElementById('console-connection');if(!bar)return;bar.hidden=state==='ready';bar.textContent=state==='session'?'本机访问校验未通过，正在重新确认。请使用安装此版本的 Windows 账号。':'本地服务暂时未连接，正在重试。当前显示的是上次读取的内容。';bar.dataset.state=state;}
      let consoleProbeRunning=false;
      async function reconnectConsole(){
        if(consoleProbeRunning)return;consoleProbeRunning=true;
        try{const r=await fetch('/api/health',{signal:AbortSignal.timeout(4000)});if(!r.ok)throw Error();const d=await r.json();if(d.status!=='ready')throw Error();
          const bar=document.getElementById('console-connection');if(!bar||bar.hidden)return;
          const page=await fetch('/',{cache:'no-store',signal:AbortSignal.timeout(4000)});
          if(!page.ok){consoleConnection('session');return;}
          const csp=page.headers.get('Content-Security-Policy')||'';
          if(bar.dataset.state!=='session'||!csp.includes("'nonce-"+token+"'")){
            const html=await page.text();if(html.includes('const token='))location.reload();
          }
        }catch{consoleConnection('offline');}finally{consoleProbeRunning=false;}
      }
      setInterval(reconnectConsole,5000);

const views=[...document.querySelectorAll('[data-view-panel]')],nav=[...document.querySelectorAll('[data-view]')];function activateView(id){if(!views.some(v=>v.dataset.viewPanel===id))return;views.forEach(v=>{const on=v.dataset.viewPanel===id;v.classList.toggle('is-active',on);v.hidden=!on;});nav.forEach(b=>b.setAttribute('aria-selected',String(b.dataset.view===id)));history.replaceState(null,'','#'+id);window.scrollTo({top:0,behavior:'instant'});}nav.forEach(b=>b.onclick=()=>activateView(b.dataset.view));function bindGo(){document.querySelectorAll('[data-go-to]').forEach(b=>b.onclick=()=>activateView(b.dataset.goTo));}function targetView(x){return x.id==='accounts_browser'?'accounts':x.id==='browser'||x.id==='xhs_bridge'?'components':'services';}function taskRows(rows,empty){return rows.length?rows.map(t=>'<article class="task '+esc(t.status)+'"><i class="dot"></i><div><b>'+esc(t.label)+'</b><small>'+esc(t.platform)+' · '+esc(t.status_label)+'</small></div><span class="time">'+esc(t.updated_label)+'<br>'+(t.status==='queued'||t.status==='running'?'已等待 ':'耗时 ')+duration(t.duration_seconds)+'</span></article>').join(''):'<p class="empty">'+esc(empty)+'</p>';}
function dashboard(d){sourceHistory(d);const p=d.control_plane||{capabilities:[],connected_count:0,attention_count:0},c=p.capabilities||[],t=d.activity?.tasks||{},tools=d.activity?.tools||{},i=d.installation||{},ready=d.research_readiness==='ready',active=Number(t.active||0),done=Number(t.completed||0),attention=Number(p.attention_count||0),connected=Number(p.connected_count||0),recent=Array.isArray(t.recent_tasks)?t.recent_tasks:[],running=Array.isArray(t.active_tasks)?t.active_tasks:[],names=(tools.top_tools||[]).map(x=>x.label).join(' · ');$('#topbar-subtitle').textContent=(d.window?.label||'近 7 天')+' · 仅本机已有记录';$('#radar').dataset.state=t.available?(active?'active':'idle'):'attention';$('#radar-title').textContent=active?active+' 项研究任务正在跟踪':t.available?'雷达待命':'任务库未连接';$('#radar-detail').textContent=active?'扫描速度随真实任务状态同步调整。':t.available?'后台任务出现时会自动记录到下方列表。':'没有用示例任务代替缺失的本机记录。';$('#radar-primary').textContent=active?String(active):t.available?'待命':'—';$('#radar-label').textContent=active?'项任务运行中':t.available?'本机队列空闲':'未连接任务库';$('#task-source').textContent=t.available?'已连通':'未连通';$('#radar-queue').textContent=t.available?(active?active+' 项运行':'队列空闲'):'未连接';$('#ready-source').textContent=ready?'已配置':'待检查';$('#alert-node').classList.toggle('active',attention>0);$('#active-node').classList.toggle('active',active>0);$('#ready-state').textContent=ready?'可尝试':'待检查';$('#ready-note').textContent=ready?'已通过本机配置检查，实际结果见配置中心。':'暂无可自动尝试的来源，请检查配置或暂停状态。';$('#coverage-state').textContent=connected+'/'+c.length;$('#coverage-note').textContent=connected===c.length?'所有已声明能力都已接入。':(c.length-connected)+' 项按需启用，不影响核心研究。';$('#active-state').textContent=t.available?String(active):'无记录';$('#active-note').textContent=t.available?(active?'队列正在处理研究任务。':'任务库已连通，当前没有运行任务。'):'任务库尚不可读。';$('#attention-state').textContent=attention?attention+' 项':'无';$('#attention-note').textContent=attention?'它们是配置、登录或下载事项，不是任务。':'当前没有需要人工处理的事项。';$('#tools-value').textContent=tools.available?String(tools.successful||0):'—';$('#tools-note').textContent=tools.available?(names?'常用：'+names:'已有记录，暂未形成常用功能。'):'尚无工具调用记录。';$('#completed-value').textContent=t.available?String(done):'—';$('#completed-note').textContent=t.available?(done?'来自本机任务库汇总。':'本周期没有完成任务。'):'尚无任务记录。';$('#version-value').textContent=i.available?String(i.version||'—'):'未识别';$('#version-note').textContent=i.available?(i.channel||'unknown')+' · '+(i.rollback_available?'可回退':'无回退记录'):String(i.message||'安装状态不可用');$('#data-value').textContent=i.available?(i.data_root_present?'可用':'待检查'):'未识别';$('#data-note').textContent=i.available?'更新不会覆盖数据根。':'没有读取到产品安装记录。';$('#active-count').textContent=t.available?active+' 项':'未连接';$('#active-tasks').innerHTML=t.available?taskRows(running,'当前没有正在进行的任务。'):'<p class="empty">任务库尚不可读；不会用示例任务代替。</p>';$('#recent-tasks').innerHTML=t.available?taskRows(recent.slice(0,5),'暂时没有可展示的产品态任务记录。'):'<p class="empty">任务库尚不可读。</p>';$('#task-summary').textContent=t.available?active+' 项进行中 · '+recent.length+' 条最近记录 · 已脱敏':'未建立可读取的任务库';const todo=c.filter(x=>!['connected','local_ready'].includes(x.state));$('#attention-count').textContent=attention?attention+' 项':'无需处理';$('#attention-list').innerHTML=todo.length?todo.map(x=>'<article class="attention-row"><i class="attention-dot"></i><div><b>'+esc(x.label)+'</b><small>'+esc(x.detail)+'</small></div><button class="button" data-go-to="'+targetView(x)+'">'+(x.state==='manual'?'查看登录方式':x.id==='browser'||x.id==='xhs_bridge'?'管理组件':'去配置')+'</button></article>').join(''):'<p class="empty">当前没有待处理的能力项。</p>';bindGo();}
async function refresh(){try{dashboard(await api('/api/dashboard'));}catch(e){$('#radar-title').textContent='状态读取失败';$('#radar-detail').textContent=e.message;}}function openDrawer(){$('#drawer').setAttribute('aria-hidden','false');$('#drawer-bg').classList.add('open');$('#drawer').classList.add('open');}function closeDrawer(){$('#drawer-bg').classList.remove('open');$('#drawer').classList.remove('open');$('#drawer').setAttribute('aria-hidden','true');$('#drawer-input').value='';}$('#drawer-close').onclick=closeDrawer;$('#drawer-bg').onclick=closeDrawer;async function saveProvider(remove=false){
  if(!activeGuide)return;
  const guide=activeGuide,value=$('#drawer-input').value.trim();
  const payload={values:{},delete_keys:[],providers:{},expected_generation:guide.configuration_generation};
  try{
  if(remove&&guide.key)payload.delete_keys=[guide.key];
  else if(value&&guide.key)payload.values[guide.key]=value;
  if(guide.configuration_generation){
    const enabled=$('#drawer-enable').checked;
    payload.providers[guide.id]={enabled,authorized:enabled};

  }
    const receipt=await api('/api/config',payload);
    $('#drawer-input').value='';
    await Promise.all([refresh(),config()]);
    activeGuide=guides.find(x=>x.id===guide.id)||guide;
    $('#drawer-status').textContent=remove?'本机凭据已删除；后续发送会重新检查权限。':'已保存，下一次搜索使用新配置；尚未发送查询验证可用性。';
    if(receipt.configuration_generation)activeGuide.configuration_generation=receipt.configuration_generation;
  }catch(error){$('#drawer-status').textContent=error.message;}
}
$('#drawer-save').onclick=()=>saveProvider();
$('#drawer-delete').onclick=()=>saveProvider(true);

let hostHandoffPlan=null;let componentCatalog={groups:[]};function componentState(status){return {ready:'已安装',available:'已检测到',cached:'已有缓存',missing:'未检测到',outdated:'版本过旧',needs_connection:'等待连接',prepared:'文件已准备，等待浏览器确认',conflict:'检测到冲突，保留现有文件',not_installed:'尚未安装',unavailable:'运行时缺失',on_demand:'待你选择下载',disabled:'默认关闭'}[status]||'状态未知';}function componentCard(x){const state=x.status_label||componentState(x.status),tag=x.requirement||'按需',action=x.install_mode==='managed'?'<button class="button warn" data-component="'+esc(x.id)+'">生成安装计划</button>':x.install_mode==='guided'?'<button class="button" data-component-guide="'+esc(x.id)+'">查看安装引导</button>':'';return '<article class="component-card"><div class="component-card-head"><h4>'+esc(x.label)+'</h4><span class="component-requirement">'+esc(tag)+'</span></div><span class="component-state '+esc(x.status)+'">'+esc(state)+'</span><p>'+esc(x.description)+'</p><p class="boundary">'+esc(x.boundary)+'</p>'+action+(x.bundle_component?'<button class="button" data-bundle-component="'+esc(x.bundle_component)+'">准备随包扩展</button>':'')+(x.host_handoff?'<button class="button" data-host-handoff>预览Host交接</button>':'')+'</article>';}function connectionSteps(group){
  return (group.routes||[]).map(route=>'<p class="notice"><b>'+esc(route.platforms.join('、'))+'</b> · '+esc(route.step)+' <button class="button" '+(route.target==='accounts'?'data-connection-accounts':'data-component-guide="'+esc(route.target)+'"')+'>'+(route.target==='accounts'?'查看账号':'查看步骤')+'</button></p>').join('');
}
function components(catalog){componentCatalog=catalog||{groups:[]};$('#component-summary-text').textContent=componentCatalog.summary||'所有额外功能组件都在这里按你的选择下载或完成安装引导。';$('#component-groups').innerHTML=(componentCatalog.groups||[]).map(g=>'<section class="component-section '+(g.id==='experimental'?'experimental':'')+'"><h3>'+esc(g.label)+'</h3><p>'+esc(g.description)+'</p>'+connectionSteps(g)+'<div class="component-grid">'+(g.items||[]).map(componentCard).join('')+'</div></section>').join('');}function componentById(id){for(const group of componentCatalog.groups||[]){const item=(group.items||[]).find(x=>x.id===id);if(item)return item;}return null;}function showComponentGuide(item){const guide=item?.guide;if(!guide)return;$('#drawer-context').textContent='';$('#drawer-visual').classList.add('hidden');$('#drawer-safety').classList.add('hidden');$('#drawer-title').textContent=item.label;$('#drawer-purpose').textContent=item.description;$('#drawer-cost').textContent=item.boundary;$('#drawer-steps').innerHTML=(guide.steps||[]).map((x,n)=>'<li><b>'+(n+1)+'</b><span>'+esc(x)+'</span></li>').join('');$('#drawer-input-wrap').classList.add('hidden');$('#drawer-save').classList.add('hidden');$('#drawer-enable-wrap').classList.add('hidden');$('#drawer-delete').classList.add('hidden');$('#drawer-status').textContent='安装完成后回到本页刷新检测。';const link=$('#drawer-link');link.href=guide.official_url||'#';link.textContent=guide.official_label||'打开官方入口';link.classList.toggle('hidden',!guide.official_url);openDrawer();}async function status(){try{const payload=await api('/api/status');components(payload.components||{groups:[]});}catch(e){$('#component-status').textContent=e.message;}}$('#component-groups').onclick=async e=>{if(e.target.closest('[data-connection-accounts]')){activate('accounts');return;}const host=e.target.closest('[data-host-handoff]');if(host){host.disabled=true;try{if(!hostHandoffPlan){const r=await api('/api/browser-host-plan',{});$('#component-status').textContent=r.next_step;if(r.confirmation_token){hostHandoffPlan=r;host.textContent='确认接管Host';}}else{const r=await api('/api/browser-host-apply',{confirmation:hostHandoffPlan.confirmation_token});hostHandoffPlan=null;host.textContent='Host交接已完成 · 重新检查';$('#component-status').textContent=r.next_step;}}catch(error){hostHandoffPlan=null;host.textContent='预览Host交接';$('#component-status').textContent=error.message;}finally{host.disabled=false;}return;}const bundle=e.target.closest('[data-bundle-component]');if(bundle){bundle.disabled=true;try{const r=await api('/api/component-prepare',{component:bundle.dataset.bundleComponent});const box=$('#component-status');box.textContent=r.next_step;const input=document.createElement('input');input.readOnly=true;input.value=r.path;input.setAttribute('aria-label','随包扩展加载路径');const copy=document.createElement('button');copy.className='button';copy.textContent='复制加载路径';copy.onclick=async()=>{try{await navigator.clipboard.writeText(r.path);copy.textContent='已复制';}catch{input.focus();input.select();copy.textContent='请按Ctrl+C复制';}};box.append(input,copy);}catch(error){$('#component-status').textContent=error.message;}finally{bundle.disabled=false;}return;}const guideButton=e.target.closest('[data-component-guide]');if(guideButton){showComponentGuide(componentById(guideButton.dataset.componentGuide));return;}const b=e.target.closest('[data-component]');if(!b)return;const id=b.dataset.component;try{if(!plans[id]){plans[id]=await api('/api/capability-plan',{capability:id});$('#component-status').textContent='已生成 '+plans[id].label+' 安装计划；再次点击才会确认安装。';b.textContent='确认安装';}else{const r=await api('/api/capability-apply',{capability:id,confirmation:plans[id].confirmation_token});delete plans[id];b.textContent='生成安装计划';$('#component-status').textContent=r.restart_required?'已安装；请按 Codex 支持方式重启或刷新后再使用。':'已安装。';status();}}catch(err){$('#component-status').textContent=err.message;}};
function storage(d){$('#storage').innerHTML=d.available?'<dl>'+d.categories.map(x=>'<dt>'+esc(x.label)+'</dt><dd>'+bytes(x.bytes)+'</dd>').join('')+'<dt><b>合计</b></dt><dd><b>'+bytes(d.total_bytes)+'</b></dd></dl><p>'+esc(d.cleanup_scope)+'</p>'+((d.per_profile||[]).length?'<h4>账号资料占用（已计入浏览器资料，受保护）</h4><dl>'+d.per_profile.map(x=>'<dt>'+esc(x.platform)+' · '+esc(x.display_label||x.account_slot||x.profile_id)+'</dt><dd>'+(x.status==='shared_directory'?'已计入 '+esc(x.shared_with_profile_id):x.status==='missing'?'目录不存在':x.status==='outside_managed_browser_root'?'统计范围外':bytes(x.bytes))+'</dd>').join('')+'</dl>':''):'<p>'+esc(d.cleanup_scope)+'</p>';}$('#storage-scan').onclick=async()=>{try{$('#storage').textContent='正在扫描分类大小…';storage(await api('/api/storage'));}catch(e){$('#storage').textContent=e.message;}};$('#media-cleanup').onclick=async()=>{try{const d=await api('/api/media-cleanup',{apply:true});$('#cleanup-status').textContent='已隔离 '+d.expired_file_count+' 个过期媒体缓存文件；可在隔离区手动恢复或最终删除。';}catch(e){$('#cleanup-status').textContent=e.message;}};function output(d){const b=$('#output');b.hidden=false;b.textContent=JSON.stringify(d,null,2);}let movePlan=null;$('#move-target').oninput=()=>{movePlan=null;$('#move-apply').hidden=true;};$('#move-plan').onclick=async()=>{try{const target=$('#move-target').value;const plan=await api('/api/data-move-plan',{target_root:target});movePlan={target,plan};output(plan);$('#move-apply').hidden=false;}catch(e){output({error:e.message});}};$('#move-apply').onclick=async()=>{if(!movePlan)return;const button=$('#move-apply');button.disabled=true;try{output(await api('/api/data-move-apply',{target_root:movePlan.target,confirmation:movePlan.plan.confirmation_token}));movePlan=null;button.hidden=true;}catch(error){output({error:error.message});}finally{button.disabled=false;}};let restoreArmed=false;$('#move-rollback').onclick=async()=>{const b=$('#move-rollback');if(!restoreArmed){restoreArmed=true;b.textContent='确认恢复原目录（保留目标数据）';return;}b.disabled=true;try{output(await api('/api/data-move-rollback',{confirmation:'restore_retained_source'}));movePlan=null;$('#move-apply').hidden=true;}catch(error){output({error:error.message});}finally{restoreArmed=false;b.textContent='恢复迁移前数据目录';b.disabled=false;}};$('#diagnostics').onclick=async()=>{try{const d=await api('/api/diagnostics');output(d);const b=new Blob([JSON.stringify(d,null,2)],{type:'application/json'}),a=document.createElement('a');a.href=URL.createObjectURL(b);a.download='knowledgeradar-diagnostic.json';a.click();URL.revokeObjectURL(a.href);}catch(e){output({error:e.message});}};$('#dashboard-refresh').onclick=refresh;function routeHash(){activate(location.hash.slice(1).split('?')[0]||'overview');}window.addEventListener('hashchange',routeHash);const initial=location.hash.slice(1).split('?')[0];if(initial)activate(initial);Promise.all([refresh(),config(),status()]);
function activate(id){const suffix=location.hash.includes('?')?location.hash.slice(location.hash.indexOf('?')):'';activateView(id);if(suffix)history.replaceState(null,'','#'+id+suffix);}

document.addEventListener('click',event=>{const trigger=event.target.closest('[data-scroll-to]');if(trigger)document.querySelector(trigger.dataset.scrollTo)?.scrollIntoView({block:'start',behavior:'smooth'});});
function setupRadarVisual(){
  const radar=$('#radar'),svg=radar?.querySelector('svg'),layer=svg?.querySelector('#echo-layer'),sweep=svg?.querySelector('.sweep'),light=radar?.querySelector('.radar-light'),reflection=radar?.querySelector('.radar-reflection');
  if(!radar||!svg||!layer||!sweep)return;
  const reduced=window.matchMedia?.('(prefers-reduced-motion: reduce)').matches,center=200,tailArc=92;
  const periodFor=state=>state==='active'?3900:state==='attention'?4400:4800;
  function smootherstep(value){const clamped=Math.max(0,Math.min(1,value));return clamped*clamped*clamped*(clamped*(clamped*6-15)+10);}
  function tailStrength(lag){return lag<0||lag>tailArc?0:Math.pow(smootherstep(1-lag/tailArc),1.08);}
  function fitCanvas(canvas){const bounds=canvas.getBoundingClientRect(),scale=Math.min(window.devicePixelRatio||1,2),width=Math.max(1,Math.round(bounds.width*scale)),height=Math.max(1,Math.round(bounds.height*scale)),changed=canvas.width!==width||canvas.height!==height;if(changed){canvas.width=width;canvas.height=height;}return{width,height,scale,changed};}
  function compileShader(gl,type,source){const shader=gl.createShader(type);gl.shaderSource(shader,source);gl.compileShader(shader);if(!gl.getShaderParameter(shader,gl.COMPILE_STATUS)){const message=gl.getShaderInfoLog(shader)||'shader compile failed';gl.deleteShader(shader);throw Error(message);}return shader;}
  function createWebGLLight(){
    if(!(light instanceof HTMLCanvasElement))return null;
    let gl;try{gl=light.getContext('webgl',{alpha:true,antialias:false,depth:false,stencil:false,premultipliedAlpha:false,preserveDrawingBuffer:false});}catch(error){return null;}if(!gl)return null;
    const high=gl.getShaderPrecisionFormat(gl.FRAGMENT_SHADER,gl.HIGH_FLOAT),precision=high&&high.precision?'highp':'mediump',vertex='attribute vec2 aPosition;void main(){gl_Position=vec4(aPosition,0.0,1.0);}',fragment='precision '+precision+' float;uniform vec2 uResolution;uniform float uAngle;const float TAU=6.28318530718;const float TAIL=1.60570291183;float quintic(float x){return x*x*x*(x*(x*6.0-15.0)+10.0);}float noise(vec2 p){return fract(52.9829189*fract(dot(p,vec2(0.06711056,0.00583715))))-0.5;}void main(){vec2 p=(gl_FragCoord.xy-0.5*uResolution)/min(uResolution.x,uResolution.y);float radius=length(p);if(radius>0.5){gl_FragColor=vec4(0.0);return;}float bearing=atan(p.x,p.y);if(bearing<0.0)bearing+=TAU;float lag=mod(uAngle-bearing+TAU,TAU);if(lag>TAIL){gl_FragColor=vec4(0.0);return;}float t=clamp(1.0-lag/TAIL,0.0,1.0);float falloff=pow(quintic(t),1.08);float edge=1.0-smoothstep(0.455,0.5,radius);float frontAA=smoothstep(0.0,0.0032,lag);float beamMask=smoothstep(0.085,0.19,radius)*edge;float beamCore=frontAA*(1.0-smoothstep(0.0012,0.0072,lag))*beamMask;float beamGlow=frontAA*(1.0-smoothstep(0.0,0.026,lag))*beamMask;float alpha=0.34*falloff*edge*frontAA+0.18*beamGlow+0.52*beamCore;alpha=clamp(alpha+noise(gl_FragCoord.xy)*(1.0-falloff)/255.0,0.0,0.74);vec3 tailColor=vec3(0.17,0.70,0.82);vec3 beamColor=vec3(0.34,0.86,0.95);vec3 color=mix(tailColor,beamColor,clamp(beamCore*1.7+beamGlow*.45,0.0,1.0));gl_FragColor=vec4(color,alpha);}';
    let vertexShader,fragmentShader,program;try{vertexShader=compileShader(gl,gl.VERTEX_SHADER,vertex);fragmentShader=compileShader(gl,gl.FRAGMENT_SHADER,fragment);program=gl.createProgram();gl.attachShader(program,vertexShader);gl.attachShader(program,fragmentShader);gl.linkProgram(program);if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program)||'shader link failed');}catch(error){console.warn('Radar GPU light unavailable:',error.message);return null;}
    const buffer=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,buffer);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([-1,-1,3,-1,-1,3]),gl.STATIC_DRAW);const position=gl.getAttribLocation(program,'aPosition'),resolution=gl.getUniformLocation(program,'uResolution'),angle=gl.getUniformLocation(program,'uAngle');gl.useProgram(program);gl.enableVertexAttribArray(position);gl.vertexAttribPointer(position,2,gl.FLOAT,false,0,0);gl.clearColor(0,0,0,0);
    light.addEventListener('webglcontextlost',event=>{event.preventDefault();radar.dataset.gpu='lost';});light.addEventListener('webglcontextrestored',()=>location.reload(),{once:true});radar.dataset.gpu='webgl';
    return{draw(angleDegrees){const size=fitCanvas(light);gl.viewport(0,0,size.width,size.height);gl.useProgram(program);gl.uniform2f(resolution,size.width,size.height);gl.uniform1f(angle,angleDegrees*Math.PI/180);gl.drawArrays(gl.TRIANGLES,0,3);}};
  }
  function createCanvasLight(){
    if(!(light instanceof HTMLCanvasElement))return{draw(){}};const ctx=light.getContext('2d',{alpha:true});if(!ctx||typeof ctx.createConicGradient!=='function')return{draw(){}};radar.dataset.gpu='canvas-fallback';
    return{draw(angleDegrees){const{width,height,scale}=fitCanvas(light),cx=width/2,cy=height/2,radius=Math.min(width,height)/2,start=(angleDegrees-tailArc-90)*Math.PI/180,fraction=tailArc/360;ctx.clearRect(0,0,width,height);ctx.save();ctx.beginPath();ctx.arc(cx,cy,radius,0,Math.PI*2);ctx.clip();const gradient=ctx.createConicGradient(start,cx,cy);for(let index=0;index<=48;index+=1){const t=index/48,alpha=.36*Math.pow(smootherstep(t),1.08);gradient.addColorStop(t*fraction,'rgba(46,184,212,'+alpha.toFixed(4)+')');}gradient.addColorStop(Math.min(1,fraction+.0008),'rgba(46,184,212,0)');gradient.addColorStop(1,'rgba(46,184,212,0)');ctx.fillStyle=gradient;ctx.fillRect(0,0,width,height);const bearing=(angleDegrees-90)*Math.PI/180;ctx.beginPath();ctx.moveTo(cx+Math.cos(bearing)*radius*.19,cy+Math.sin(bearing)*radius*.19);ctx.lineTo(cx+Math.cos(bearing)*radius*.91,cy+Math.sin(bearing)*radius*.91);ctx.strokeStyle='rgba(92,225,245,.88)';ctx.lineWidth=1.35*scale;ctx.stroke();ctx.restore();}};
  }
  const lightRenderer=createWebGLLight()||createCanvasLight();
  function paintReflection(angle){
    if(!(reflection instanceof HTMLCanvasElement))return;
    const{width,height,scale}=fitCanvas(reflection);
    const ctx=reflection.getContext('2d',{alpha:true});if(!ctx)return;ctx.clearRect(0,0,width,height);
    const cx=width/2,cy=height/2,svgBounds=svg.getBoundingClientRect(),gridUnit=(svgBounds.width/400)*scale,rad=bearing=>(bearing-90)*Math.PI/180,strength=bearing=>tailStrength((angle-bearing+360)%360);
    /* The scan beam may bloom, but the lit grid itself must match the static
       grid exactly: no shadow expansion and no rounded-cap accumulation. */
    ctx.lineCap='butt';ctx.shadowBlur=0;
    [34,55,78,100].forEach((distance,index)=>{const major=index===1||index===3,width=major?.86:.66;for(let bearing=0;bearing<360;bearing+=2.5){const energy=strength(bearing),alpha=energy*(major?.74:.54);if(alpha<.004)continue;ctx.beginPath();ctx.strokeStyle='rgba(76,231,201,'+alpha.toFixed(3)+')';ctx.lineWidth=width*gridUnit;ctx.arc(cx,cy,distance*gridUnit,rad(bearing),rad(bearing+2.62));ctx.stroke();}});
    ctx.shadowBlur=0;
    for(let bearing=0;bearing<360;bearing+=20){const energy=strength(bearing);if(energy<.006)continue;const major=bearing%60===0,c=Math.cos(rad(bearing)),s=Math.sin(rad(bearing)),inner=(major?25:74)*gridUnit,outer=106*gridUnit;ctx.beginPath();ctx.moveTo(cx+c*inner,cy+s*inner);ctx.lineTo(cx+c*outer,cy+s*outer);ctx.strokeStyle='rgba(70,214,187,'+(energy*(major?.62:.54)).toFixed(3)+')';ctx.lineWidth=(major?.79:.59)*gridUnit;ctx.stroke();}
    for(let bearing=0;bearing<360;bearing+=20){const energy=strength(bearing);if(energy<.006)continue;const major=bearing%60===0,c=Math.cos(rad(bearing)),s=Math.sin(rad(bearing)),inner=106*gridUnit,outer=(major?118:112)*gridUnit;ctx.beginPath();ctx.moveTo(cx+c*inner,cy+s*inner);ctx.lineTo(cx+c*outer,cy+s*outer);ctx.strokeStyle='rgba(120,245,218,'+(energy*(major?.88:.52)).toFixed(3)+')';ctx.lineWidth=(major?.90:.64)*gridUnit;ctx.stroke();}
  }
  function polar(angle,distance){const rad=(angle-90)*Math.PI/180;return{x:center+Math.cos(rad)*distance,y:center+Math.sin(rad)*distance};}
  function grid(){
    const guides=document.createElementNS('http://www.w3.org/2000/svg','g');
    guides.id='radar-guides';svg.insertBefore(guides,svg.querySelector('.sweep'));
    [34,55,78,100].forEach((r,index)=>{const c=document.createElementNS(svg.namespaceURI,'circle');c.setAttribute('class','radar-grid-ring '+(index===1||index===3?'major':''));c.setAttribute('cx',center);c.setAttribute('cy',center);c.setAttribute('r',r);guides.append(c);});
    for(let a=0;a<360;a+=20){const major=a%60===0,inner=polar(a,major?25:74),outer=polar(a,106),line=document.createElementNS(svg.namespaceURI,'line');line.setAttribute('class','radar-grid-ray '+(major?'major':''));line.setAttribute('x1',inner.x);line.setAttribute('y1',inner.y);line.setAttribute('x2',outer.x);line.setAttribute('y2',outer.y);guides.append(line);const tick=document.createElementNS(svg.namespaceURI,'line'),t0=polar(a,106),t1=polar(a,major?118:112);tick.setAttribute('class','radar-tick '+(major?'major':''));tick.setAttribute('x1',t0.x);tick.setAttribute('y1',t0.y);tick.setAttribute('x2',t1.x);tick.setAttribute('y2',t1.y);guides.append(tick);}
  }
  function targetIsVisible(target){const point=polar(target.angle,target.distance),stage=svg.getBoundingClientRect(),card=radar.getBoundingClientRect(),edge=46,x=stage.left+point.x/400*stage.width,y=stage.top+point.y/400*stage.height,cx=stage.left+stage.width/2,cy=stage.top+stage.height/2,visibleRadius=Math.min(stage.width,stage.height)*.405;return x>card.left+edge&&x<card.right-edge&&y>card.top+edge&&y<card.bottom-edge&&Math.hypot(x-cx,y-cy)<visibleRadius;}
  function plan(state){const count=state==='active'?10:state==='attention'?8:7,sector=360/count,first=8+Math.random()*26,minEchoGap=30,palette=state==='attention'?[['coral','large'],['amber','large'],['mint','medium'],['blue','small']]:[['cyan','medium'],['blue','small'],['mint','medium']],targets=[];for(let attempt=0;attempt<count*18&&targets.length<count;attempt+=1){const slot=attempt%count,variant=palette[(attempt+slot)%palette.length],target={angle:(first+slot*sector+(Math.random()-.5)*sector*.32+Math.floor(attempt/count)*5)%360,distance:48+Math.random()*30,colour:variant[0],size:variant[1]},point=polar(target.angle,target.distance),hasClearance=targets.every(existing=>{const prior=polar(existing.angle,existing.distance);return Math.hypot(point.x-prior.x,point.y-prior.y)>=minEchoGap;});if(hasClearance&&targetIsVisible(target))targets.push(target);}return targets.sort((a,b)=>a.angle-b.angle);}
  function echo(target,period){const point=polar(target.angle,target.distance),group=document.createElementNS(svg.namespaceURI,'g'),litArc=154,lifetime=Math.round(period*litArc/360)+24,fadeAfter=Math.round(period*116/360),sizes={small:[3.9,1.44],medium:[4.8,1.72],large:[5.8,2]},size=sizes[target.size]||sizes.medium;group.setAttribute('class','echo '+target.colour+' '+target.size);group.setAttribute('transform','translate('+point.x.toFixed(1)+' '+point.y.toFixed(1)+')');group.innerHTML='<g class="echo-visual"><circle class="echo-ring" r="'+size[0]+'"/><circle class="echo-core" r="'+size[1]+'"/></g>';layer.append(group);window.setTimeout(()=>group.classList.add('fade'),fadeAfter);window.setTimeout(()=>group.remove(),lifetime);}
  let state='',period=0,started=0,cycle=-1,targets=[],next=0,lastReflection=0;
  function reset(now){state=radar.dataset.state||'idle';period=periodFor(state);started=now;cycle=0;targets=plan(state);next=0;}
  function frame(now){if((radar.dataset.state||'idle')!==state)reset(now);const elapsed=now-started,nextCycle=Math.floor(elapsed/period);if(nextCycle!==cycle){cycle=nextCycle;targets=plan(state);next=0;}const angle=(elapsed%period)/period*360;sweep.style.transform='rotate('+angle+'deg)';lightRenderer.draw(angle);if(now-lastReflection>=33){paintReflection(angle);lastReflection=now;}while(next<targets.length&&angle>=targets[next].angle){echo(targets[next],period);next+=1;}requestAnimationFrame(frame);}
  grid();
  lightRenderer.draw(0);
  paintReflection(0);
  if(window.ResizeObserver){const observer=new ResizeObserver(()=>{lightRenderer.draw(0);paintReflection(0);});if(light)observer.observe(light);if(reflection)observer.observe(reflection);}
  if(reduced)return;
  requestAnimationFrame(now=>{reset(now);frame(now);});
}
setupRadarVisual();


function sourceHistory(d){
  const box=$('#source-history');if(!box)return;
  const rows=d.activity?.tools?.observations||[];
  const date=t=>new Date(t*1000).toLocaleString('zh-CN',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'});
  const labels={usable_results:'拿到候选',acquired:'满足本次读取要求',empty_results:'未找到结果',no_match:'未匹配',transport_error:'连接失败',rate_limited:'请求受限',upstream_challenge:'网站要求验证',challenge_cooldown:'暂停中',upstream_no_usable_results:'未解析出可用结果',timeout_unknown_outcome:'超时，结果未知',disabled_or_unauthorized:'未启用或未授权',pending:'任务处理中',auth_required:'需授权',login_required:'需登录',anti_bot_verification:'需人工验证',comments:'评论不全',content:'正文不全',transcript:'缺少转写',rate_limited_or_ip_blocked:'平台限制访问',deadline_exceeded:'已到截止时间',relevance_filtered:'候选未通过相关性检查'};
  box.textContent=(d.window?.label||'近 7 天')+' · 仅展示有回执的来源；候选和题录不表示已读全文。';
  for(const row of rows){
    const line=document.createElement('p');
    line.textContent=`${row.label} · ${date(row.at)} ${labels[row.outcome]||'未取得完整结果'}`+(row.success&&row.success<row.at?` · 上次成功 ${date(row.success)}`:'');
    box.append(line);
  }
  const a=d.pending?.archive;
  $('#archive-note').textContent=a?`归档记录：${a.waiting_project} 项待绑定项目，${a.missing_destination} 项原目标缺失，${a.required_vault_missing} 项缺少必需的笔记库。`:'暂无可读取的归档状态。';
}

function searchOrder(mode, generation, settings={}){
  const select=$('#search-order');
  if(!select)return;
  const backend=$('#ddgs-backend'), status=$('#source-note');
  if(backend && settings.ddgs_backend){
    const chosen=['duckduckgo','yahoo'].includes(settings.ddgs_backend)?settings.ddgs_backend:'other';
    backend.value=chosen;
    const states={legacy_excluded:'旧配置未启用 DDGS，可在下方选择授权。',disabled:'DDGS 未启用。',component_missing:'DDGS 尚未安装。',invalid_backend:'原搜索网站已不受支持，请重新选择。',challenge_cooldown:`DuckDuckGo 要求验证，约 ${Math.ceil(Number(settings.ddgs_retry_after)/60)} 分钟后可再试。`};
    status.textContent=(states[settings.ddgs_state]||'DDGS 已安装，网站可用性以实际搜索为准。')+(settings.retired_sources?.length?' 旧 SearXNG 配置已停用。':'');
    backend.onchange=async()=>{
      backend.disabled=true;
      try{
        await api('/api/config',{values:{DDGS_BACKENDS:backend.value},expected_generation:generation});
        $('#search-order-status').textContent='已保存网站选择，未更改来源授权。';await config();
      }catch(error){backend.value=chosen;status.textContent=error.message;}
      finally{backend.disabled=false;}
    };
  }
  select.value=mode||'auto';
  select.onchange=async()=>{
    const note=$('#search-order-status');
    select.disabled=true;
    try{
      const result=await api('/api/config',{values:{KR_WEB_SEARCH_MODE:select.value},expected_generation:generation});
      generation=result.configuration_generation;
      mode=select.value;
      note.textContent='已保存，下次搜索生效。';
      await config();
    }catch(error){select.value=mode||'auto';note.textContent=error.message;}
    finally{select.disabled=false;}
  };
}

function readingSteps(pack){
  if(!pack.reading_steps?.length)return '';
  const rows=pack.reading_steps.map(([label,state])=>'<article class="provider-row"><div><h4>'+esc(label)+'</h4><p>'+esc(state)+'</p></div></article>').join('');
  return '<section class="provider-group"><div class="provider-group-head"><h3>按需读取</h3><span>本机条件，实际结果以任务为准</span></div><div class="provider-list">'+rows+'</div></section>';
}
function renderCapabilityCatalog(){
  const map=$('#capability-map'),detail=$('#provider-goals');if(!map||!detail)return;
  capabilityPacks=capabilityPacks.map(pack=>pack.id==='accounts_browser'?{...pack,label:'平台补充接口',description:'按需配置平台的第三方数据接口。账号登录和扫码恢复在左侧“平台与账号”管理。',needs:'可选的第三方 API Key',status:'optional',boundary:'接口额度与可用性在实际调用时核验；平台账号状态在独立页面查看。'}:pack);
  const statusText={ready:'本机已接入',needs_setup:'需要配置',optional:'按需启用',needs_interaction:'需要人工登录',on_call_check:'调用时核验'};
  const select=id=>{const pack=capabilityPacks.find(row=>row.id===id)||capabilityPacks[0];if(!pack)return;map.querySelectorAll('[data-pack]').forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.pack===pack.id)));const rows=(pack.provider_ids||[]).map(providerId=>guides.find(guide=>guide.id===providerId)).filter(Boolean);const providers=rows.length?'<section class="provider-group"><div class="provider-group-head"><h3>可配置服务</h3><span>按需选择，不必全部填写</span></div><div class="provider-list">'+rows.map(g=>'<article class="provider-row"><div><h4>'+esc(g.label)+'</h4><p>'+esc(g.purpose)+'</p><div class="provider-meta"><span>'+esc(g.tier)+'</span><span class="'+(g.configured?'configured':'needs')+'">'+(g.kind==='library'?(g.configured?'随软件提供':'缺少搜索组件'):g.configured?'已保存到本机':'尚未配置')+'</span><span>'+esc(g.configuration_generation?(g.enabled?'允许任务调用 · 可用性待实测':'未启用'):'按平台合同启用')+'</span></div></div><button class="button" data-guide="'+esc(g.id)+'">查看配置</button></article>').join('')+'</div></section>':'<section class="provider-group"><div class="provider-group-head"><h3>这一包不要求填写 Key</h3><span>状态从本机运行时读取</span></div><p class="notice">'+esc(pack.needs)+'</p></section>';detail.innerHTML='<section class="capability-brief"><div class="pack-top"><span class="pack-index">能力包</span><span class="pack-status '+esc(pack.status)+'">'+esc(statusText[pack.status]||'状态未知')+'</span></div><h3>'+esc(pack.label)+'</h3><p>'+esc(pack.description)+'</p><div class="tool-list">'+(pack.tools||[]).map(tool=>'<code>'+esc(tool)+'</code>').join('')+'</div><p class="notice"><b>使用边界</b><br>'+esc(pack.boundary)+'</p></section>'+readingSteps(pack)+providers;detail.querySelectorAll('[data-guide]').forEach(button=>button.onclick=()=>showGuide(guides.find(guide=>guide.id===button.dataset.guide)));};
  map.innerHTML=capabilityPacks.map((pack,index)=>'<button type="button" class="capability-pack" data-pack="'+esc(pack.id)+'" aria-pressed="false"><div class="pack-top"><span class="pack-index">0'+(index+1)+'</span><span class="pack-status '+esc(pack.status)+'">'+esc(statusText[pack.status]||'状态未知')+'</span></div><h3>'+esc(pack.label)+'</h3><p>'+esc(pack.description)+'</p><div class="pack-meta"><span>'+esc(pack.tool_count)+' 个工具</span><span>'+esc(pack.needs)+'</span></div></button>').join('');map.querySelectorAll('[data-pack]').forEach(button=>button.onclick=()=>select(button.dataset.pack));select(capabilityPacks[0]?.id);
}
function showGuide(g){
  activeGuide=g;$('#drawer-visual').classList.remove('hidden');$('#drawer-safety').classList.toggle('hidden',!g.key);$('#drawer-title').textContent=g.label;$('#drawer-purpose').textContent=g.purpose;$('#drawer-cost').textContent=g.cost_note;$('#drawer-context').innerHTML='<span>'+esc(g.group)+'</span><span>'+esc(g.tier)+'</span><span>前置：'+esc(g.prerequisite)+'</span>';
  $('#drawer-steps').innerHTML=g.steps.map((step,index)=>'<li><b>'+(index+1)+'</b><span>'+esc(step)+'</span></li>').join('');const visual=$('#drawer-visual');visual.innerHTML=g.screenshot?'<img src="'+esc(g.screenshot)+'" alt="'+esc(g.label)+' 官方页面预览"><figcaption>'+esc(g.screenshot_note)+'</figcaption>':'<div class="guide-visual empty">'+esc(g.screenshot_note)+'</div>';
  const input=$('#drawer-input');input.type=g.kind==='url'?'url':'password';input.placeholder=g.configured?'已配置；留空则保持不变':'粘贴后只保存到本机';$('#drawer-input-label').textContent=g.kind==='url'?'服务基础地址':'API Key';$('#drawer-input-wrap').classList.toggle('hidden',g.kind==='library');
  $('#drawer-enable-wrap').classList.toggle('hidden',!g.configuration_generation);$('#drawer-enable').checked=!!g.enabled;
  $('#drawer-delete').classList.toggle('hidden',!g.key||!g.configured);
  const link=$('#drawer-link');if(g.official_url){link.href=g.official_url;link.textContent='打开 '+g.official_label;link.classList.remove('hidden');}else link.classList.add('hidden');$('#drawer-save').classList.remove('hidden');$('#drawer-status').textContent='';openDrawer();input.focus();
}
async function config(){try{const payload=await api('/api/configuration');searchOrder(payload.web_search_mode,payload.configuration_generation,payload);guides=payload.providers||[];capabilityPacks=payload.packs||[];renderCapabilityCatalog();}catch(error){$('#provider-goals').textContent=error.message;}}


function accountDeepLink(){const p=new URLSearchParams(location.hash.split('?')[1]||'').get('profile');if(p){activate('accounts');$('#account-search').value=p;accountFilter='all';renderAccounts();}}
window.addEventListener('hashchange',()=>setTimeout(accountDeepLink,0));

let accountRequest=false,accountFingerprint='',accountFeedback='',accountSnapshot=null,accountFilter='all',accountOffline=false;
const accountBusy=new Set();
function accountStatus(x){
  const state=x.login_status||(x.needs_action?'needs_recovery':'unobserved');
  const labels={verified:'已登录',needs_recovery:'需要恢复',verifying:'正在验证',check_failed:'检查异常',unobserved:'待核验'};
  return {state,label:labels[state]||'待核验'};
}
function renderAccounts(){
  if(!accountSnapshot)return;
  const all=accountSnapshot.accounts||[],query=$('#account-search').value.trim().toLowerCase();
  const matches=x=>accountFilter==='all'||(accountFilter==='recovery'?x.needs_action:accountFilter==='verified'?accountStatus(x).state==='verified':!x.needs_action&&accountStatus(x).state!=='verified');
  const rows=all.filter(x=>matches(x)&&[x.platform_label,x.slot_label,x.display_label,x.account_number,x.profile_id].join(' ').toLowerCase().includes(query));
  const groups=new Map();
  rows.forEach(x=>{const id=x.group_id||'other';if(!groups.has(id))groups.set(id,{id,label:x.group_label||'其他平台',rows:[]});groups.get(id).rows.push(x);});
  const counts={all:all.length,recovery:all.filter(x=>x.needs_action).length,verified:all.filter(x=>accountStatus(x).state==='verified').length,unobserved:all.filter(x=>!x.needs_action&&accountStatus(x).state!=='verified').length};
  Object.entries(counts).forEach(([key,value])=>$('#account-count-'+key).textContent=value);
  document.querySelectorAll('[data-account-filter]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.accountFilter===accountFilter)));
  $('#account-readonly').hidden=!accountSnapshot.read_only;
  $('#account-cards').innerHTML=rows.length?[...groups.values()].sort((a,b)=>b.rows.filter(x=>x.needs_action).length-a.rows.filter(x=>x.needs_action).length).map(group=>
    '<section class="account-group" aria-labelledby="account-group-'+esc(group.id)+'"><div class="account-group-heading"><h3 id="account-group-'+esc(group.id)+'">'+esc(group.label)+'</h3><span>'+group.rows.length+' 个账号</span></div><div class="account-grid">'+group.rows.sort((a,b)=>Number(b.needs_action)-Number(a.needs_action)).map(x=>{
      const status=accountStatus(x),disabled=accountSnapshot.read_only||accountBusy.has(x.profile_id);
      const detail=x.needs_action?(x.reason||'请打开对应窗口，完成登录后验证恢复。'):status.state==='verified'?'最近真实业务通过；状态到期后会重新核验。':status.state==='check_failed'?'检查未完成，请在实际调用时重试。':'暂无认证成功记录，实际调用时会检查。';
      return '<article class="account-card" data-login-status="'+esc(status.state)+'"><div class="account-card-heading"><h4>'+esc(x.platform_label)+(x.slot_label?' <span class="account-slot">'+esc(x.slot_label)+'</span>':'')+'</h4><span class="account-badge '+esc(status.state)+'">'+(accountOffline?'上次：':'')+esc(status.label)+'</span></div><div class="account-identity"><p class="account-name">'+esc(x.display_label)+'</p><p class="account-number">登记编号：<b>'+esc(x.account_number||'未单独登记')+'</b></p></div><div class="account-observation"><p>'+esc(detail)+'</p></div><div class="account-actions"><button type="button" class="button '+(x.needs_action?'account-recover':'')+'" data-account="'+esc(x.profile_id)+'" data-account-action="open" '+(disabled?'disabled':'')+' title="'+(accountSnapshot.read_only?'开发预览只读':x.needs_action?'打开此登记账号的登录窗口':'打开此登记账号的浏览器窗口')+'">'+(x.needs_action?'打开登录窗口':'打开窗口')+'</button><button type="button" class="button account-verify" data-account="'+esc(x.profile_id)+'" data-account-action="verify" '+(disabled?'disabled':'')+' title="'+(accountSnapshot.read_only?'开发预览只读':'检查此登记账号的真实认证状态')+'">验证登录</button>'+(x.needs_action?'<button type="button" class="button" data-account="'+esc(x.profile_id)+'" data-account-action="ack" '+(disabled?'disabled':'')+'>已知晓</button>':'')+'</div></article>';
    }).join('')+'</div></section>').join(''):'<div class="account-empty">'+(all.length?'没有符合条件的账号。':'尚未登记平台账号。')+'</div>';
}
async function refreshAccounts(){
  if(accountRequest)return;accountRequest=true;
  $('#account-refresh').disabled=true;
  const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),6000);
  try{
    const snapshot=await api('/api/account-alerts',undefined,controller.signal);
    const fingerprint=JSON.stringify(snapshot);
    const pending=snapshot.accounts.filter(x=>x.needs_action);
    const banner=$('#account-alert-banner');
    banner.hidden=!pending.length;
    banner.textContent=pending.length?'需要处理 '+pending.length+' 个账号：'+pending.map(x=>x.platform_label+' '+(x.slot_label||'')+' '+x.display_label+(x.account_number?'（'+x.account_number+'）':'')).join('、')+'。点击查看并恢复。':'';
    $('#account-nav-count').hidden=!pending.length;$('#account-nav-count').textContent=pending.length;
    $('#account-status').dataset.state=pending.length?'attention':'connected';
    const message=accountFeedback||(pending.length?'有 '+pending.length+' 个账号需要恢复，已在各分类中优先显示。':'当前没有已记录的账号恢复待办。');
    if($('#account-status').textContent!==message)$('#account-status').textContent=message;
    accountSnapshot=snapshot;
    if(fingerprint!==accountFingerprint||accountOffline){accountFingerprint=fingerprint;accountOffline=false;renderAccounts();accountDeepLink();}
  }catch(error){accountOffline=true;$('#account-status').dataset.state='offline';$('#account-status').textContent=accountSnapshot?'连接中断，以下为上次记录；请刷新状态重试。':'暂时无法读取账号状态；请刷新状态重试。';renderAccounts();}
  finally{clearTimeout(timeout);accountRequest=false;$('#account-refresh').disabled=false;}
}
$('#account-alert-banner').onclick=()=>{activateView('accounts');accountFilter='recovery';renderAccounts();};
$('#account-refresh').onclick=()=>{accountFeedback='';refreshAccounts();};
$('#account-search').oninput=renderAccounts;
document.querySelectorAll('[data-account-filter]').forEach(b=>b.onclick=()=>{accountFilter=b.dataset.accountFilter;renderAccounts();});
$('#account-cards').onclick=async event=>{
  const button=event.target.closest('[data-account]');if(!button)return;
  const profile=button.dataset.account;if(accountSnapshot?.read_only||accountBusy.has(profile))return;
  accountBusy.add(profile);renderAccounts();
  try{const result=await api('/api/account-recovery',{profile_id:button.dataset.account,action:button.dataset.accountAction});accountFeedback=result.detail||result.status||'操作已提交';$('#account-status').textContent=accountFeedback;accountFingerprint='';await refreshAccounts();}
  catch(error){$('#account-status').dataset.state='offline';$('#account-status').textContent=error.message;}finally{accountBusy.delete(profile);renderAccounts();}
};
refreshAccounts();setInterval(refreshAccounts,2000);

$('#components-refresh').onclick=status;

// The network setting affects new requests. A probe never saves a route.
const networkMode=$('#network-mode'), networkResult=$('#network-result');
const networkLabels={system:'跟随系统',off:'不使用额外代理',legacy:'保留原代理',new:'添加本机代理',manual:'手动代理',invalid:'配置异常'};
function networkFields(){
  const adding=networkMode.value==='new';
  $('#network-name-wrap').hidden=$('#network-port-wrap').hidden=!adding;
  $('#network-save').textContent=adding?'保存并使用':networkMode.value==='legacy'?'保留原代理':'应用设置';
}
function paintNetwork(state){
  const legacy=state.upgrade_prompt,mode=state.mode;
  const current=networkLabels[mode]||mode.slice(8);
  const port=state.local_port?' · 本机端口 '+state.local_port:'';
  const route=state.source==='windows_auto'?' · 按网站决定':state.source==='system'?' · 当前直连':'';
  $('#network-current').textContent=(mode==='legacy'?'原代理':current)+port+route;
  $('#network-alert').hidden=!legacy;
  $('#network-alert').textContent='正在沿用旧代理'+port+'，前往配置中心选择是否跟随系统 →';
  $('#network-tip').textContent=legacy?'升级后仍在使用原代理。经常更换加速器时，建议改为跟随系统；也可以选择保留原代理。':
    mode==='invalid'?'代理设置无法使用，请重新选择连接方式。':'跟随系统会使用 Windows 当前代理，未开启时直连。只提供端口的工具可添加本机代理，无需订阅地址。';
  const choices=['system','off',...(mode==='legacy'||state.has_legacy?['legacy']:[]),...state.profiles.map(n=>'profile:'+n),'new'];
  networkMode.replaceChildren(...choices.map(k=>new Option(networkLabels[k]||k.slice(8),k)));
  networkMode.value=legacy?'system':choices.includes(mode)?mode:'system';
  networkFields();
}
async function networkUpdate(payload=null){
  const actions=$('#network-actions'),refresh=$('#network-refresh');
  if(refresh.disabled)return;
  actions.disabled=refresh.disabled=true;
  const checking=!!payload?.target;
  networkResult.textContent=checking?'正在检查连接…':payload?'正在保存…':'正在读取…';
  let editable=true;
  try{
    const result=await api('/api/network',payload);
    if(checking){
      const messages={http_response:'网站已响应，尚未验证搜索功能',upstream_pending:'网站尚未完成处理',redirect:'网站要求跳转',authentication_required:'网站要求认证',access_forbidden:'网站拒绝访问',not_found:'网站已响应，检查地址不存在',method_not_allowed:'网站已响应，不支持此检查方式',rate_limited:'网站正在限流，请稍后再试',upstream_error:'网站服务异常',proxy_authentication_required:'代理要求认证',proxy_error:'代理连接失败',tls_error:'安全连接握手失败',dns_error:'域名解析失败',timeout:'连接超时',connection_refused:'端口拒绝连接，请确认代理已启动'};
      const route=result.local_port?'本机端口 '+result.local_port:result.decision==='direct'?'直连':'代理';
      const detail=messages[result.phase]||(result.http_status?'网站返回异常状态':'连接失败');
      networkResult.textContent=$('#network-target').selectedOptions[0].text+' · '+route+' · '+(result.http_status?'HTTP '+result.http_status+' · ':'')+detail+(result.https_reachable?'。':'。请检查网络或切换连接方式。');
    }else{
      paintNetwork(result);
      editable=result.editable!==false;
      networkResult.textContent=!editable?'此预览只读，请在正式版修改。':payload?'已保存。后续请求使用新设置，可检查当前连接。':'';
    }
  }catch(error){networkResult.textContent=error.message;editable=!!payload;}
  finally{refresh.disabled=false;actions.disabled=!editable;}
}
networkMode.onchange=networkFields;
$('#network-refresh').onclick=()=>networkUpdate();
$('#network-alert').onclick=()=>{activateView('services');networkMode.focus();};
$('#network-check').onclick=()=>networkUpdate({target:$('#network-target').value});
$('#network-save').onclick=()=>{
  const mode=networkMode.value;
  if(mode==='new')return networkUpdate({mode:'profile',name:$('#network-name').value.trim(),port:Number($('#network-port').value)});
  return networkUpdate(mode.startsWith('profile:')?{mode:'profile',name:mode.slice(8)}:{mode});
};
networkUpdate();
