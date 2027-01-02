(() => {
  const visible = (el) => !!el && !!el.getBoundingClientRect && el.getBoundingClientRect().width > 0 && el.getBoundingClientRect().height > 0;
  const txt = (root, selectors) => {
    for (const selector of selectors) {
      const el = root.querySelector(selector);
      if (visible(el) && (el.innerText || '').trim()) return el.innerText.trim();
    }
    return '';
  };
  const bodyText = () => (document.body && document.body.innerText || '').trim();
  const riskText = () => [...document.querySelectorAll('body,[role="dialog"]')].map(e => e.innerText || '').join(' ').slice(0, 30000);
  const pageState = () => {
    const text = [...document.querySelectorAll('.sign-dialog,.sign-form,.login-dialog,[role="dialog"],.geetest_panel,.verify-wrap,.captcha-container')].filter(visible).map(e => e.innerText || '').join(' ');
    const path = location.pathname;
    const risk = /安全验证|访问过于频繁|操作太频繁|滑动验证|访问受限|点击验证/.test(text) || /captcha|\/verify\b|\/safe\/|^\/web\/passport\/zp\/security\.html$/.test(path);
    const authenticated_ui = [...document.querySelectorAll('.nav-figure img,.user-name')].some(visible);
    const login = !authenticated_ui && (/扫码登录|微信登录|密码登录|验证码登录|登录.*注册/.test(text) || /^\/web\/user\//.test(path));
    return {risk, login, authenticated_ui, url: location.href, title: document.title};
  };
  const extractSearch = () => {
    const state = pageState();
    const seen = new Set();
    const items = [];
    for (const a of [...document.querySelectorAll('a[href*="/job_detail/"]')]) {
      if (!visible(a)) continue;
      const href = new URL(a.getAttribute('href'), location.href);
      if (!/^\/job_detail\/[^/?]+\.html$/.test(href.pathname)) continue;
      if (!['www.zhipin.com', 'zhipin.com'].includes(href.hostname) || seen.has(href.pathname)) continue;
      seen.add(href.pathname);
      const card = a.closest('.job-card-wrapper,.job-card-box,.job-primary,li') || a;
      const take = (selectors) => txt(card, selectors);
      const salary = take(['.salary','.job-salary']);
      items.push({
        id: (href.pathname.match(/\/job_detail\/([^/.]+)/) || [])[1] || '',
        title: take(['.job-name','.job-title']) || (a.innerText || '').trim().split('\n')[0],
        url: href.href,
        company: take(['.company-name','.company-text a','.company-title','a[href*="/gongsi/"]','a[href*="/gongsir/"]','.boss-name .company-name']),
        salary,
        city: take(['.job-area','.company-location']),
        experience: take(['.tag-list li:nth-child(1)','.job-limit .tag-list li']),
        education: take(['.tag-list li:nth-child(2)']),
        desc: (card.innerText || '').trim(),
        salary_status: /[\uE000-\uF8FF]/u.test(salary) ? 'obfuscated_dom' : (salary ? 'readable_dom' : 'missing'),
        platform: 'BOSS直聘', content_type: 'recruitment_job_candidate'
      });
    }
    const empty = !!document.querySelector('.job-empty-wrapper,.search-job-result-empty') || /暂无职位|没有找到/.test(bodyText());
    return { ...state, items, empty, query: new URL(location.href).searchParams.get('query') || '' };
  };
  const extractDetail = () => {
    const state = pageState();
    const salary = txt(document, ['.job-detail-box .job-salary','.salary','.job-salary']);
    const content = txt(document, ['.job-sec-text','.job-detail-box .job-detail-body .desc','.job-detail-section','.job-detail .text','.detail-content']);
    const primary = txt(document, ['.job-sec-text','.job-detail-box .job-detail-body .desc']);
    const title = txt(document, ['.job-detail-box .job-name','h1','.job-name','.name']);
    const company = txt(document, ['.company-name','.company-info .name','.company-info a','.sider-company .company-info','.company-title','a[href*="/gongsi/"]']);
    const privateUse = /[\uE000-\uF8FF]/u.test(salary);
    const salaryEl = ['.job-detail-box .job-salary','.salary','.job-salary'].map(s=>document.querySelector(s)).find(visible);
    const salaryRect = salaryEl?.getBoundingClientRect();
    const salaryCapture = privateUse && salaryRect && salaryRect.x>=0 && salaryRect.y>=0 ? {
      x:salaryRect.x,y:salaryRect.y,width:salaryRect.width,height:salaryRect.height} : null;
    const detailGate = txt(document, ['.zp-more-info-layer-wrapper','.zp-more-info-layer-text']);
    const section = ['.job-sec-text','.job-detail-box .job-detail-body .desc'].map(s=>document.querySelector(s)).find(visible);
    const extent = section && primary && primary === content && section.innerText.trim() === primary && section.clientHeight > 0 ?
      (section.scrollHeight > section.clientHeight + 1 || /展开全文|展开更多|查看完整|查看更多|…$|\.\.\.$/u.test(primary) ||
       [...(section.parentElement?.querySelectorAll('button,a,[role=button],.more,.expand') || [])].some(el=>visible(el) && /展开|查看更多|查看完整/.test(el.innerText)) ? 'collapsed' : 'visible_section') : 'unknown';
    const detailLogin = /登录.*(?:查看|更多|完整)|(?:查看|更多|完整).*登录/.test(detailGate);
    return {
      ...state, title, company, salary, content, url: location.href,
      content_source: primary && primary === content ? 'job_intro_primary' : 'content_script_dom',
      detail_login_required: detailLogin,
      intro_extent: detailLogin ? 'login_gate' : extent,
      salary_status: privateUse ? 'obfuscated_dom' : (salary ? 'readable_dom' : 'missing'),
      salary_raw: salary,
      salary_capture: salaryCapture,
      content_type: 'recruitment_job_detail', platform: 'BOSS直聘'
    };
  };
// A late response, a recommendation or another city must never become a hit.
// Keep only fields from rows joined to this query's rendered job IDs.
const enrich = (rows, state) => {
  if (!state?.items?.length || !state.query || state.url !== location.href) return {};
  const params = new URL(state.url).searchParams;
  const byId = new Map();
  const filterNames = ['experience','degree','industry','salary'].filter(name => params.has(name));
  const verifiedIds = new Set();
  const conflictingIds = new Set();
  const disputed = new Set();
  let observation = 'no_list_response';
  for (const row of rows) {
    try {
      const url = new URL(row.url);
      observation = 'nonmatching_list';
      if (url.origin !== 'https://www.zhipin.com' || url.pathname !== '/wapi/zpgeek/search/joblist.json' ||
          row.status !== 200 || (url.searchParams.has('query') && url.searchParams.get('query') !== state.query) ||
          (params.has('city') && url.searchParams.has('city') && url.searchParams.get('city') !== params.get('city'))) continue;
      observation = row.responseBodyTruncated?'truncated':'invalid_response';
      if (row.responseBodyTruncated) continue;
      const body = typeof row.responsePreview==='string'?JSON.parse(row.responsePreview):row.responsePreview;
      if (body?.code !== 0 || !Array.isArray(body.zpData?.jobList)) continue;
      observation = 'no_matching_id';
      const matches = filterNames.length > 0 && ['query','city',...filterNames].every(name =>
        !params.has(name) || (params.getAll(name).length === 1 && url.searchParams.getAll(name).length === 1 &&
                              url.searchParams.get(name) === params.get(name)));
      for (const job of body.zpData.jobList) {
        const id = job?.encryptJobId;
        if (!id) continue;
        (matches ? verifiedIds : conflictingIds).add(id);
        const prior = byId.get(id);
        if (prior?.salaryDesc && job.salaryDesc && prior.salaryDesc !== job.salaryDesc) disputed.add(id);
        byId.set(id,job);
      }
    } catch { /* Invalid previews leave the visible result intact. */ }
  }
  let matched_jobs = 0;
  const items = state.items.map(item => {
    const job = byId.get(item.id);
    if (!job) return item;
    matched_jobs++;
    const clean = value => typeof value === 'string' ? value.trim() : '';
    const city = clean(job.cityName);
    const listed = clean(job.salaryDesc);
    const masked = /[\uE000-\uF8FF]/u.test(item.salary || '');
    const useList = !disputed.has(item.id) && (!item.salary || masked) && /^(?:面议|\d+(?:\.\d+)?(?:[-~]\d+(?:\.\d+)?)?(?:[Kk万]|元)(?:[·•]\d+薪|\/[天月年时])?)$/.test(listed);
    const conflict = !masked && item.salary && listed && !/[\uE000-\uF8FF]/u.test(listed) && item.salary !== listed;
    return {...item, title:item.title || clean(job.jobName), company:item.company || clean(job.brandName),
      city:city || item.city, rendered_location:item.city, location_source:city?'job_list':'dom',
      salary:useList?listed:item.salary, salary_source:useList?'job_list':'dom',
      salary_status:useList?'readable_list':item.salary_status, salary_conflict:disputed.has(item.id) || Boolean(conflict)};
  });
  const filter_match = filterNames.length && items.every(x => verifiedIds.has(x.id) && !conflictingIds.has(x.id));
  return {items, matched_jobs, filtered_list_joined:Boolean(filter_match), list_observation:matched_jobs?'joined':observation};
};
return {
 enrich,
 extract: async operation => {
   if (operation === 'search') return extractSearch();
   if (operation === 'probe') return pageState();
   if (operation !== 'auth_verify') return extractDetail();
   let state = pageState();
   for (let i=0; i<12 && !state.risk && !state.authenticated_ui; i++) {
     if (state.login && i>=2) break;
     await new Promise(resolve=>setTimeout(resolve,200));
     state = pageState();
   }
   return {...state,auth_loading:!state.risk && !state.login && !state.authenticated_ui};
 },
 ready: (d, op) => op === 'search' ? !!(d.items?.length || d.empty) : op === 'probe' || op === 'auth_verify' ? !!d.authenticated_ui : !!(d.title && d.content && (d.company || d.content.length >= 40)),
};
})();
