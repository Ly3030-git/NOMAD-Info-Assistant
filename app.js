'use strict';
const $ = id => document.getElementById(id);
const all = selector => Array.from(document.querySelectorAll(selector));
const escHtml = value => String(value??'').replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
const safeUrl = value => {
  try { const url=new URL(value); return /^https?:$/.test(url.protocol)?url.href:''; }
  catch { return ''; }
};
function pref(key, value) {
  try {
    if(value!==undefined) localStorage.setItem(key,value);
    return localStorage.getItem(key);
  } catch { return null; }
}
function spaceId(){
  const url=new URL(location.href);
  const requested=url.searchParams.get('space');
  if(requested){
    url.searchParams.delete('space');
    history.replaceState(null,'',url);
  }
  let id=[requested,pref('nomad_space_id')].find(s=>s && /^[a-z0-9_-]{1,40}$/i.test(s));
  if(!id) id='s_'+Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,'0')).join('');
  pref('nomad_space_id',id);
  return id;
}
const SPACE_ID=spaceId();
const TOKEN=document.querySelector('meta[name="nomad-token"]').content;
function withSpace(path){return path+(path.includes('?')?'&':'?')+'sid='+encodeURIComponent(SPACE_ID)}
async function api(path,opt={}){
  const headers={...opt.headers};
  if(opt.method==='POST') headers['X-NOMAD-Token']=TOKEN;
  const r=await fetch(withSpace(path),{...opt,headers});
  if(!r.ok) throw new Error(r.status===403?'请刷新页面后重试':'请求失败 ('+r.status+')');
  return r.json();
}
async function post(path,body={}){
  const result=await api(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  if(result.ok===false) throw new Error(result.error||'操作失败');
  return result;
}
let toastTimer;
function toast(message,undo){
  $('appToast').textContent=message;
  if(undo){
    const button=document.createElement('button');
    button.textContent='撤销';
    button.onclick=()=>whileBusy(button,undo);
    $('appToast').append(button);
  }
  $('appToast').classList.add('show');
  clearTimeout(toastTimer);
  toastTimer=setTimeout(()=>$('appToast').classList.remove('show'),undo?6500:3000);
}
function report(error){
  const msg=error?.message||'暂时无法连接，请重试';
  const modal=document.querySelector('dialog[open]');
  if(!modal) return toast(msg);
  let status=modal.querySelector('.field-error');
  if(!status){status=document.createElement('div');status.className='field-error';status.setAttribute('role','alert');modal.append(status)}
  status.textContent=msg;
}
window.addEventListener('unhandledrejection',e=>report(e.reason));
all('dialog').forEach(modal=>modal.addEventListener('close',()=>modal.querySelector('.field-error')?.remove()));
async function whileBusy(btn,fn){
  if(btn.disabled) return;
  btn.disabled=true;
  try { await fn(); } catch(e) {report(e)} finally {btn.disabled=false}
}
function submit(id,fn){
  $(id).addEventListener('submit',e=>{
    e.preventDefault();
    whileBusy(e.submitter||$(id).querySelector('.primary'),fn);
  });
}
function isoDay(d=new Date()){
  return [d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-');
}
function theme(){
  const dark=document.documentElement.dataset.theme==='dark';
  document.querySelector('meta[name="theme-color"]').content=dark?'#1c1e29':'#ffffff';
  all('.themeBtn').forEach(b=>{
    b.innerHTML=icon(dark?'sun':'moon')+'深色模式<span class="switch"></span>';
    b.setAttribute('aria-pressed',String(dark));
  });
}
function toggleTheme(){
  const next=document.documentElement.dataset.theme==='dark'?'light':'dark';
  pref('nomad_theme',next);
  document.documentElement.dataset.theme=next;
  theme();
}

const pages={feed:'信息流',opportunity:'信息助手',starred:'我的收藏',saved:'资料库',manual:'我的记录',ask:'智能问询',digest:'每日简报',persona:'个人设置',source:'信息源管理',export:'数据导出'};
const isReader=()=>['feed','starred','saved','manual'].includes(page);
const view=()=>page==='feed'?feedView:page;
let page='feed',feedView='recommended',query='',source='',semanticMode=false;
let groupBySource=pref('nomad_group')==='1',zhEnabled=pref('nomad_zh_on')!=='0';
let stats={},sources=[],persona={},rows=[],listVersion=0,totalResults=0;
let hasMore=false,fetching=false;
const pageSize=30;
function route(){return {page,feedView,query,source,semanticMode}}
function navigate(target,options={},historyMode='push'){
  const previous=JSON.stringify(route());
  page=target;
  feedView=options.feedView||'recommended';
  source=options.source||'';
  query=options.query||'';
  dismissSearch();
  semanticMode=options.semanticMode??semanticMode;
  if(historyMode==='push' && JSON.stringify(route())!==previous) history.pushState(route(),'');
  if(historyMode==='replace') history.replaceState(route(),'');
  const reading=isReader();
  all('main > section').forEach(el=>el.hidden=el.id!==(reading?'reader':page));
  all('nav [data-page],.account').forEach(b=>{
    const extra=b.closest('.bottom-nav')&&['starred','manual','export','source'].includes(page);
    b.classList.toggle('active',b.dataset.page===(extra?'persona':page));
    if(b.classList.contains('active')) b.setAttribute('aria-current','page');else b.removeAttribute('aria-current');
  });
  document.title=pages[page]+' · NOMAD';
  $('search-q').value=query;
  syncSearch();
  window.scrollTo(0,0);
  listVersion++;
  if(reading){
    rows=[];hasMore=false;
    $('items').innerHTML='<div class="loading">正在读取…</div>';
    $('more').hidden=true;
    $('resultInfo').textContent='';
    renderHeading();
    loadItems();
  }
  if(page==='persona') fillPreferences();
  if(page==='opportunity') openBoard();
  if(page==='source') loadSources();
  if(page==='digest') loadDigest();
  if(page==='ask') loadTavilyConfig();
}
window.addEventListener('popstate',e=>{
  all('dialog[open]').forEach(d=>d.close());
  const state=e.state||{};
  navigate(Object.hasOwn(pages,state.page)?state.page:'feed',state,'pop');
});
document.addEventListener('click',event=>{
  const btn=event.target.closest('button');
  if(!btn) return;
  const {page:target,view:tab,close,source:src,word}=btn.dataset;
  if(close!==undefined) btn.closest('dialog').close();
  if(target) navigate(target);
  if(tab) navigate('feed',{...route(),feedView:tab});
  if(src!==undefined) navigate('feed',{source:src,feedView:'all'});
  if(word) navigate('feed',{query:word,feedView:'all'});
});
function syncSearch(){
  const q=$('search-q');
  q.placeholder=page==='feed'&&feedView==='filtered'?'在已过滤的信息中搜索…':
    page==='feed'||!isReader()?'搜索标题、正文、批注…':'在「'+pages[page]+'」中搜索…';
  $('clearSearch').hidden=!q.value;
  $('semToggle').textContent=semanticMode?'语义':'全文';
  $('semToggle').setAttribute('aria-pressed',String(semanticMode));
}
function focusSearch(){
  document.querySelector('header').classList.add('searching');
  $('search-q').focus();$('search-q').select();
}
function dismissSearch(){
  document.querySelector('header').classList.remove('searching');
  $('search-q').blur();
}
function search(){
  const text=$('search-q').value.trim();
  if(!text && !query) return focusSearch();
  dismissSearch();
  const scope=page==='feed'&&(query||feedView==='filtered')?feedView:'all';
  navigate(isReader()?page:'feed',{...route(),query:text,feedView:scope});
}
function clearSearch(){
  $('search-q').value='';
  if(query) navigate(page,{...route(),query:''});else syncSearch();
}
function toggleSemantic(){
  semanticMode=!semanticMode;
  syncSearch();
  if($('search-q').value.trim()) search();else focusSearch();
}
$('searchForm').onsubmit=e=>{e.preventDefault();search()};
$('search-q').oninput=()=>{syncSearch();if(!$('search-q').value && query) clearSearch()};
$('clearSearch').onclick=clearSearch;
document.addEventListener('keydown',e=>{
  if(document.querySelector('dialog[open]')) return;
  if(e.key==='Escape'){dismissSearch();clearSearch()}
  if(e.key==='/' && !e.ctrlKey && !e.metaKey && !e.altKey && !e.target.matches('input, textarea, select')){
    e.preventDefault();focusSearch();
  }
});
function openFilters(){
  const list=[...sources,{id:'manual',name:'我的记录'},{id:'saved_web',name:'联网搜索'}];
  $('filterSource').innerHTML='<option value="">所有来源</option>'+list.map(s=>'<option value="'+escHtml(s.id)+'">'+escHtml(s.name)+'</option>').join('');
  $('filterSource').value=source;
  $('filterSource').disabled=page==='manual';
  $('groupCheck').checked=groupBySource;
  $('showZh').checked=zhEnabled;
  $('filterModal').showModal();
}
function resetFilters(){
  $('filterSource').value='';$('groupCheck').checked=false;$('showZh').checked=true;
}
function applyFilters(){
  groupBySource=$('groupCheck').checked;zhEnabled=$('showZh').checked;
  pref('nomad_group',Number(groupBySource));pref('nomad_zh_on',Number(zhEnabled));
  $('filterModal').close();
  navigate(page,{...route(),source:$('filterSource').value});
}
function toggleGroup(){
  groupBySource=!groupBySource;
  pref('nomad_group',Number(groupBySource));
  renderItems();
}
function renderHeading(){
  renderOpportunityNotice();
  $('today').textContent=new Date().toLocaleDateString('zh-CN',{year:'numeric',month:'long',day:'numeric',weekday:'long'}).replace('星期','  星期');
  $('heading').textContent=page==='feed'?'我的信息流':pages[page];
  const n=stats[page]??0;
  const time=new Date(stats.last_fetch);
  const updateTime=isNaN(time)?'尚未更新':(isoDay(time)===isoDay()?'今天':(time.getMonth()+1)+'月'+time.getDate()+'日')+' '+time.toTimeString().slice(0,5)+' 更新';
  const description={
    feed:'已收录 '+(stats.total??0)+' 条信息<span class="middot">·</span>'+ (stats.sources??0)+' 个信息源',
    starred:'已收藏 '+n+' 条信息',saved:'已存入 '+n+' 条资料',manual:'已记录 '+n+' 条内容'
  };
  $('heroSub').innerHTML=description[page]+(page==='feed'?'<span class="middot">·</span>'+(fetching?'更新中…':updateTime):'');
  $('feedTabs').hidden=page!=='feed';
  $('smartSort').hidden=view()!=='recommended'||!!query;
  showSortMode();
  $('viewLabel').hidden=page==='feed';
  $('viewLabel').textContent=pages[page]+' ('+n+')';
  all('#feedTabs [data-view]').forEach(b=>{
    b.setAttribute('aria-pressed',String(b.dataset.view===feedView));
    const count=b.querySelector('.count')||document.createElement('span');
    count.className='count';
    count.hidden=!stats.total||!!source||!!query;
    count.textContent=stats[b.dataset.view==='all'?'total':b.dataset.view]??0;
    if(!count.parentNode) b.appendChild(count);
  });
  $('filterBtn').classList.toggle('chosen',!!source);
}
function renderStats(){
  all('[data-stat]').forEach(el=>el.textContent=stats[el.dataset.stat]??0);
  if(isReader()) renderHeading();
  const errors=stats.fetch_errors||[];
  const box=$('fetchErrors');
  box.hidden=!errors.length;
  box.innerHTML=errors.length?'<details><summary>上次更新有 '+errors.length+' 项未完成，查看详情</summary>'+errors.map(e=>'<p>'+escHtml(e)+'</p>').join('')+'</details>':'';
}
let statsVersion=0;
async function loadStats(){
  const version=++statsVersion;
  const s=await api('/api/stats');
  if(version===statsVersion){stats=s;renderStats();loadBoard()}
}
async function loadItems(append=false,keep=false){
  if(!isReader()) return;
  const version=++listVersion;
  // 打开记录可能改变下页排序，扩展推荐列表时重取前缀，避免分页重复或遗漏。
  const refreshPrefix=append && view()==='recommended' && !query;
  const limit=refreshPrefix?rows.length+pageSize:keep?Math.max(pageSize,rows.length):pageSize;
  const params=new URLSearchParams({view:view(),limit:String(limit+1),offset:String(append&&!refreshPrefix?rows.length:0),source});
  let path='/api/items';
  if(query){params.set('q',query);path=semanticMode?'/api/semantic-search':'/api/search'}
  $('more').disabled=true;
  try{
    const result=await api(path+'?'+params);
    if(version!==listVersion) return;
    const list=query?result.items:result;
    if(!Array.isArray(list)) throw new Error('列表暂不可用');
    totalResults=result.count||0;
    hasMore=list.length>limit;
    rows=(append&&!refreshPrefix?rows:[]).concat(list.slice(0,limit));
    renderItems();
  }catch(e){
    if(version!==listVersion) return;
    if(!rows.length) $('items').innerHTML='<div class="panel empty"><h2>读取失败</h2><p>请检查本地服务或网络连接。</p><button class="outline" onclick="reloadReader()">重新加载</button></div>';
    report(e);
  }finally{if(version===listVersion) $('more').disabled=false}
}
async function reloadReader(){
  await Promise.all([loadStats(),loadItems(false,true)]);
}
function h(text){
  const tokens=query.slice(0,512).match(/[a-z0-9]+|[\u4e00-\u9fff]+/gi);
  if(!tokens) return escHtml(text);
  return String(text??'').split(new RegExp('('+tokens.join('|')+')','ig')).map((s,i)=>i%2?'<mark>'+escHtml(s)+'</mark>':escHtml(s)).join('');
}
function rowHtml(d){
  const url=safeUrl(d.url);
  const title=url?'<a href="'+escHtml(url)+'" target="_blank" rel="noopener noreferrer">'+h(d.title)+'</a>':'<button data-action="read">'+h(d.title)+'</button>';
  const date=d.date||(d.first_seen||'').slice(0,10);
  const text=(d.snippet||d.summary||'').trim();
  const tag=d.source_id==='manual'?'手记':d.interest<0?'已隐藏':!d.recommended?'已过滤':
    d.interest>0?'已喜欢':!d.why&&d.score>0?'关键词匹配':'';
  const act=(action,name,label,on=false,small=false)=>'<button data-action="'+action+'" title="'+label+'" aria-label="'+label+'" class="'+(on?'on ':'')+(small?'iconOnly':'')+'">'+icon(name,16)+(small?'':'<span>'+label+'</span>')+'</button>';
  const feedback=d.source_id==='manual'?'':(
    '<div class="reactions">'+act('like','like',d.interest===1?'取消喜欢':'喜欢',d.interest===1)+
    act('dislike','dislike',d.interest===-1?'恢复推荐':'不感兴趣',d.interest===-1)+'</div>');
  return '<article class="panel article" data-id="'+escHtml(d.id)+'">'+
    '<div class="meta">'+sourceIcon(d.source_id)+'<span class="byline">'+h(d.source_name)+'</span>'+
    (date?'<time>'+escHtml(date)+'</time>':'')+(tag?'<span class="tag">'+tag+'</span>':'')+
    act('star','star',d.starred?'取消收藏':'收藏',d.starred,true)+'</div>'+
    '<h3>'+title+'</h3>'+
    (zhEnabled&&d.zh?'<div class="translation">'+h(d.zh)+'</div>':'')+
    (text&&text!==d.title?'<p>'+h(text)+'</p>':'')+
    (d.user_note?'<div class="annotation">'+h(d.user_note)+'</div>':'')+
    (d.why?'<div class="why">'+icon('spark',14)+escHtml(d.why)+'</div>':'')+
    '<div class="actions">'+act('read','read','详情')+act('save','bookmark',d.saved?(page==='saved'?'移出库':'已入库'):'存入库',d.saved)+act('comment','comment','批注',!!d.user_note)+
    (d.source_id==='manual'?act('edit','note','编辑',false,true)+act('delete','trash','删除',false,true):'')+
    feedback+act('share','share','分享',false,true)+'</div></article>';
}
function renderItems(){
  if(!isReader()) return;
  $('grpToggle').setAttribute('aria-pressed',String(groupBySource));
  const src=sources.find(s=>s.id===source)?.name||({manual:'我的记录',saved_web:'联网搜索'})[source]||source;
  $('resultInfo').innerHTML=(source?'<button class="tag" onclick="navigate(page,{...route(),source:\'\'})">'+escHtml(src)+icon('x',14)+'</button>':'')+
    (query?'<button class="tag" onclick="clearSearch()">'+(semanticMode?'语义':'全文')+' · '+escHtml(query)+' · '+totalResults+' 条'+icon('x',14)+'</button>':'');
  $('more').hidden=!hasMore;
  const box=$('items');
  if(!rows.length){box.innerHTML=emptyReader();setFetchBusy(fetching);return}
  if(!groupBySource){box.innerHTML=rows.map(rowHtml).join('');return}
  const collapsed=new Set(all('#items details:not([open])').map(d=>d.dataset.group));
  const groups=new Map();
  for(const d of rows){
    const name=d.source_name||'其他来源';
    if(!groups.has(name)) groups.set(name,[]);
    groups.get(name).push(d);
  }
  box.innerHTML=Array.from(groups,([key,list])=>'<details class="group" data-group="'+escHtml(key)+'" '+(collapsed.has(key)?'':'open')+'><summary>'+escHtml(key)+' · '+list.length+'</summary>'+list.map(rowHtml).join('')+'</details>').join('');
}

// First-run guide stays separate from the user's real library.
function emptyReader(){
  if(!source&&!query&&page==='feed'&&feedView!=='filtered'&&!stats.total){
    const enabled=stats.sources??sources.filter(x=>x.enabled).length;
    const action=enabled?'<button class="primary" data-fetch onclick="doFetch()"></button>':'<button class="primary" data-page="source">选择信息源</button>';
    const title=fetching?'正在更新信息流':!enabled?'先选择感兴趣的信息源':stats.last_fetch&&stats.last_fetch!=='尚未抓取'?'暂未收录新内容':'开启你的信息流';
    const desc=fetching?'可以继续浏览，更新完成后内容会自动出现。':enabled?'已启用 '+enabled+' 个信息源，更新后即可在这里阅读。':'启用内置来源，或添加你经常访问的网站。';
    return '<div class="panel welcome"><svg viewBox="0 0 206 108" width="206" height="108" aria-hidden="true">'+
      '<path fill="none" stroke="#aca5ff" stroke-width="1.6" stroke-dasharray="4 5" stroke-linecap="round" d="M7 85C47 108 81 63 53 65S54 112 93 68"/>'+
      '<path fill="#9188fc" d="M95 53 91 83 116 64 157 10Z"/><path fill="#584bd0" d="m91 83 11-25 45-38z"/>'+
      '<path fill="#bcb9ff" d="m53 41 104-31-62 43z"/><path fill="#756af4" d="m102 58 55-48-24 77z"/>'+
      '<path fill="#dedcff" d="m53 41 104-31-66 34z"/><path fill="#8179fa" d="m133 87 7-48 17-29z"/>'+
      '<path fill="#f6ba6e" d="M55 10q1 9 9 10-8 1-9 10-1-9-9-10 8-1 9-10"/><path fill="#b9b1fe" d="M175 41q1 10 10 11-9 1-10 11-1-10-10-11 9-1 10-11"/>'+
      '<circle cx="25" cy="52" r="3" fill="#cfcdff"/><circle cx="155" cy="84" r="2" fill="#f6bd81"/></svg>'+
      '<h2>'+title+'</h2><p>'+desc+'</p>'+action+'</div>'+
      '<div class="panel shortcuts"><button data-page="persona"><i data-icon="sliders">'+icon('sliders',19)+'</i><span><b>设置推荐偏好</b><small>用关键词筛选感兴趣的内容</small></span>'+icon('right')+'</button>'+
      '<button onclick="openNoteModal()"><i>'+icon('note',19)+'</i><span><b>写下第一条记录</b><small>保存灵感、摘录与笔记</small></span>'+icon('right')+'</button></div>';
  }
  const [name,title,sub]=query?['search','没有匹配的结果','试试更短的关键词，或切换搜索模式。']:
    source?['rss','这个来源下还没有内容','可以更新信息源或清除筛选。']:{
      filtered:['sliders','暂无被过滤的信息','未达到推荐分数的内容会出现在这里。'],
      recommended:['compass','还没有匹配的推荐','试试放宽关键词，或浏览全部信息。'],
      starred:['star','还没有收藏','点亮条目右上角的星星，即可在这里找到它。'],
      saved:['library','资料库还是空的','把信息流或联网搜索结果存入库，方便集中阅读。'],
      manual:['note','还没有手动记录','写下灵感或摘录，之后可以随时搜索。']
    }[view()]||['inbox','暂无内容','更新后再来看看。'];
  const cta=query?'<button class="outline" onclick="clearSearch()">清除搜索</button>':source?'<button class="outline" onclick="navigate(page,{...route(),source:\'\'})">清除筛选</button>':page==='manual'?'<button class="primary" onclick="openNoteModal()">记一条</button>':'<button class="outline" data-view="all">浏览全部信息</button>';
  return '<div class="panel empty">'+icon(name,36)+'<h2>'+title+'</h2><p>'+sub+'</p>'+cta+'</div>';
}
function setFetchBusy(on){
  fetching=on;
  all('#fetchBtn,[data-fetch]').forEach(btn=>{
    btn.disabled=on;
    btn.innerHTML=icon('refresh',17)+'<span>'+(on?'更新中…':'立即更新')+'</span>';
    btn.setAttribute('aria-label',on?'正在更新':'立即更新');
  });
  if(isReader()) renderHeading();
}
let poll;
async function watchFetch(failures=0){
  clearTimeout(poll);
  let status;
  try{status=await api('/api/fetch/status')}
  catch(e){
    if(failures<3){poll=setTimeout(()=>watchFetch(failures+1),2300);return}
    setFetchBusy(false);report(e);return;
  }
  if(status.running){
    setFetchBusy(true);
    poll=setTimeout(()=>watchFetch(),1800);
  }else if(fetching){
    setFetchBusy(false);
    await reloadReader();
    if(page==='digest') loadDigest();
    toast(status.error?'更新失败，请检查信息源':'更新完成，新增 '+(status.result?.added??0)+' 条信息');
  }
}
async function doFetch(){
  if(fetching) return;
  if(stats.sources===0){navigate('source');toast('请先启用信息源');return}
  setFetchBusy(true);
  if(!rows.length && isReader()) renderItems();
  try{await post('/api/fetch');await watchFetch()}
  catch(e){setFetchBusy(false);if(isReader()) renderItems();report(e)}
}

// 个性化推荐。手动反馈始终可撤销，打开记录需用户主动启用。
function showSortMode(){
  const b=$('smartSort');
  const enabled=persona.smart!==false;
  b.querySelector('span').textContent=enabled?'智能排序':'时间排序';
  b.classList.toggle('paused',!enabled);
  b.title=(enabled?'智能排序':'时间排序')+' · 推荐设置';
}
function syncLearningSwitch(){
  $('learnOpens').disabled=!$('smartEnabled').checked;
}
$('smartEnabled').onchange=syncLearningSwitch;
function showSignals(){
  const {likes=0,dislikes=0,kept=0,opens=0}=stats.feedback||{};
  $('signals').innerHTML=[['喜欢',likes],['收藏或入库',kept],['不感兴趣',dislikes],['打开记录',opens]]
    .map(([name,count])=>'<span><b>'+count+'</b>'+name+'</span>').join('');
  $('clearFeedback').disabled=likes+dislikes+opens===0;
}
async function openRecommendations(){
  await loadStats();
  $('smartEnabled').checked=persona.smart!==false;
  $('learnOpens').checked=!!persona.learn_opens;
  syncLearningSwitch();
  showSignals();
  $('recommendModal').showModal();
}
submit('recommendForm',async()=>{
  persona=await post('/api/recommend/settings',{
    smart:$('smartEnabled').checked,learn_opens:$('learnOpens').checked
  });
  $('recommendModal').close();
  showSortMode();
  loadBoard();
  await loadItems(false,true);
  toast(persona.smart?'已开启智能排序':'已按时间排序');
});
async function clearLearning(btn){
  if(!confirm('清除本空间所有喜欢、不感兴趣和打开记录？隐藏的文章会重新参与筛选。收藏和资料库会保留，仍可用于智能排序。')) return;
  await whileBusy(btn,async()=>{
    await post('/api/recommend/clear',{confirm:true});
    await reloadReader();
    $('recommendModal').close();
    toast('已清除反馈和打开记录，收藏与资料库未改变');
  });
}
async function reactToItem(d,action){
  const previous=d.interest>0?'like':d.interest<0?'dislike':'neutral';
  const next=action===previous?'neutral':action;
  await post('/api/recommend/feedback',{id:d.id,action:next});
  await reloadReader();
  const smart=persona.smart!==false;
  const message=next==='like'?(smart?'已喜欢，将优先推荐相似内容':'已喜欢，开启智能排序后生效'):
    next==='dislike'?(smart?'已隐藏，将减少同类推荐':'已从推荐中隐藏'):
    previous==='like'?'已取消喜欢':'已取消隐藏，重新按偏好筛选';
  toast(message,async()=>{
    await post('/api/recommend/feedback',{id:d.id,action:previous});
    await reloadReader();
    toast('已撤销反馈');
  });
}
function learnFromOpen(d){
  if(!d||d.opened||d.source_id==='manual'||persona.smart===false||!persona.learn_opens) return;
  api('/api/recommend/feedback',{method:'POST',keepalive:true,headers:{'Content-Type':'application/json'},
    body:JSON.stringify({id:d.id,action:'open'})
  }).then(r=>{if(r.recorded){d.opened=true;loadBoard()}}).catch(()=>{});
}
function learnFromLink(event){
  const article=event.target.closest('article');
  if(article&&event.target.closest('h3 a')) learnFromOpen(rows.find(d=>d.id===article.dataset.id));
}
$('items').addEventListener('click',learnFromLink);
$('items').addEventListener('auxclick',event=>{if(event.button===1)learnFromLink(event)});

function openNoteModal(d){
  $('noteForm').dataset.id=d?.id||'';
  $('noteTitleLabel').textContent=d?'编辑记录':'记一条';
  $('noteTitle').value=d?.title||'';
  $('noteContent').value=d?.content||'';
  $('noteSource').value=d?.source_name||'我的记录';
  $('noteDate').value=d?.date||isoDay();
  $('noteModal').showModal();
}
submit('noteForm',async()=>{
  const id=$('noteForm').dataset.id;
  const title=$('noteTitle').value.trim(),content=$('noteContent').value.trim();
  if(!title&&!content) throw new Error('标题和正文至少填一项');
  const body={id,title,content,source_name:$('noteSource').value.trim(),date:$('noteDate').value};
  await post(id?'/api/note/update':'/api/note/add',body);
  $('noteModal').close();
  toast(id?'记录已更新':'已保存到「我的记录」');
  if(!id && (!isReader()||!['recommended','all','manual'].includes(view())||query||source||body.date!==isoDay())) navigate('manual');
  await reloadReader();
});
async function readItem(id){
  const item=await api('/api/item?id='+encodeURIComponent(id));
  if(!item.id) throw new Error('这条信息已不存在');
  return item;
}
function openComment(d){
  $('detailTitle').textContent='批注';
  $('detailBody').innerHTML='<p>'+escHtml(d.title)+'</p><form id="commentForm"><textarea id="commentText" rows="6" aria-label="批注" placeholder="写下你的想法…" autofocus></textarea><div class="savebar end"><button class="outline" type="button" data-close>取消</button><button class="primary">保存批注</button></div></form>';
  $('commentText').value=d.user_note||'';
  submit('commentForm',async()=>{
    await post('/api/item/update',{id:d.id,updates:{user_note:$('commentText').value.trim()}});
    $('detail').close();toast('批注已更新');await loadItems(false,true);
  });
  $('detail').showModal();
}
async function openDetail(d){
  const item=await readItem(d.id);
  const url=safeUrl(item.url);
  const attachments=(item.attachments||[]).map(safeUrl).filter(Boolean);
  const link=(url,label)=>'<a href="'+escHtml(url)+'" target="_blank" rel="noopener noreferrer">'+label+' ↗</a>';
  $('detailTitle').textContent=d.title;
  $('detailBody').innerHTML='<p>'+escHtml(d.source_name)+' · '+escHtml(d.date||'日期未知')+'</p>'+
    '<div class="body">'+escHtml(item.content||item.summary||'暂无正文存档')+'</div>'+
    (d.user_note?'<div class="annotation">'+escHtml(d.user_note)+'</div>':'')+
    (d.why?'<div class="why">'+icon('spark',15)+escHtml(d.why)+'</div>':'')+
    '<p class="hint">'+(d.interest<0?'已标记为不感兴趣 · ':'')+escHtml(d.reason)+' · 关键词得分 '+Number(d.score)+'</p>'+
    '<div class="savebar">'+(url?link(url,'阅读原文'):'')+attachments.map((a,i)=>link(a,'附件 '+(i+1))).join('')+'</div>';
  $('detail').showModal();
  learnFromOpen(d);
}
$('items').addEventListener('click',e=>{
  const btn=e.target.closest('[data-action]');
  if(!btn) return;
  const id=btn.closest('article').dataset.id;
  const d=rows.find(row=>row.id===id);
  if(!d) return;
  const action=btn.dataset.action;
  whileBusy(btn,async()=>{
    if(action==='like'||action==='dislike') return reactToItem(d,action);
    if(action==='read') return openDetail(d);
    if(action==='comment') return openComment(d);
    if(action==='edit') return openNoteModal(await readItem(id));
    if(action==='share'){
      const url=safeUrl(d.url);
      const data={title:d.title,text:[d.title,zhEnabled&&d.zh||d.summary].filter(Boolean).join('\n')};
      if(url) data.url=url;
      if(navigator.share){
        try{await navigator.share(data);return}catch(err){if(err.name==='AbortError') return}
      }
      return copyText([data.text,url].filter(Boolean).join('\n'));
    }
    if(action==='delete'){
      if(!confirm('永久删除这条记录及其批注？')) return;
      await post('/api/note/delete',{id});toast('已删除');
    } else if(action==='star'){
      await post('/api/item/update',{id,updates:{starred:!d.starred}});
      toast(d.starred?'已取消收藏':'已收藏');
    } else if(action==='save'){
      if(d.saved&&page!=='saved') return toast('已保存，可在资料库中移出');
      await post('/api/item/update',{id,updates:{saved:!d.saved}});
      toast(d.saved?'已移出资料库，原条目仍保留':'已存入资料库');
    }
    await reloadReader();
  });
});

function terms(value){return Array.isArray(value)?value:String(value||'').split(/[,，;；、\s/|]+/).filter(Boolean)}
function fillPreferences(){
  for(const key of ['school','major','grade']) $('p-'+key).value=persona[key]||'';
  $('p-min').value=persona.min_score??1;
  $('p-strict').checked=!!persona.strict;
  for(const key of ['care','ignore','goals']) $('p-'+key).value=terms(persona[key]).join('，');
  $('space-code').value=SPACE_ID;
}
function renderInterests(){
  const words=terms(persona.care);
  $('interests').innerHTML=words.length?words.map(w=>'<button class="tag" data-word="'+escHtml(w)+'">'+escHtml(w)+'</button>').join(''):'<p class="hint">添加关注词，找到与你相关的内容。</p>';
}
submit('preferences',async()=>{
  const body={...persona,strict:$('p-strict').checked,min_score:Number($('p-min').value)};
  for(const key of ['school','major','grade','care','ignore','goals']) body[key]=$('p-'+key).value.trim();
  persona=await post('/api/persona',body);
  fillPreferences();renderInterests();await loadStats();toast('已保存，筛选已更新');
});
function mySpaceLink(){
  const url=new URL(location.href);
  url.searchParams.set('space',SPACE_ID);
  return url.href;
}
function joinSpace(){
  let sid=$('space-join').value.trim();
  try{sid=new URL(sid).searchParams.get('space')||''}catch{}
  if(!/^[a-z0-9_-]{1,40}$/i.test(sid)) return toast('空间码或专属链接格式不正确');
  if(!confirm('切换前请确认已保存当前空间码，方便以后返回。继续切换？')) return;
  const url=new URL(location.href);url.searchParams.set('space',sid);location.replace(url);
}
async function copyText(text){
  try{await navigator.clipboard.writeText(text)}
  catch{
    const ta=document.createElement('textarea');
    ta.value=text;ta.style.position='fixed';ta.style.opacity=0;document.body.append(ta);
    ta.select();
    try{if(!document.execCommand('copy')) throw new Error('复制失败，请检查剪贴板权限')}
    finally{ta.remove()}
  }
  toast('已复制到剪贴板');
}
function renderSources(){
  const enabled=sources.filter(s=>s.enabled!==false);
  $('sourceShortcuts').innerHTML=enabled.map(s=>'<button data-source="'+escHtml(s.id)+'">'+sourceIcon(s.id)+'<span>'+escHtml(s.name)+'</span>'+icon('right',14)+'</button>').join('')||'<p>暂未启用信息源</p>';
  $('srcList').innerHTML=sources.map(s=>'<div class="src" data-id="'+escHtml(s.id)+'">'+sourceIcon(s.id)+
    '<div class="info"><b>'+escHtml(s.name)+'</b><small>'+escHtml(s.url)+' · '+escHtml(s.pages)+' 页</small></div>'+
    '<button role="switch" aria-label="'+escHtml(s.name)+'" aria-checked="'+(s.enabled!==false)+'"><span class="switch"></span></button>'+
    '<button class="tool danger" aria-label="删除来源">'+icon('trash',17)+'</button></div>').join('')||'<p>还没有信息源</p>';
}
async function loadSources(){
  sources=await api('/api/sources');renderSources();
}
$('srcList').addEventListener('click',async e=>{
  const b=e.target.closest('button');if(!b) return;
  const id=b.closest('.src').dataset.id;
  if(b.classList.contains('danger')&&!confirm('确定删除这个来源？已收录的条目会保留。')) return;
  all('#srcList button').forEach(btn=>btn.disabled=true);
  try{
    if(b.classList.contains('danger')) await post('/api/source/remove',{id});
    else await post('/api/sources',sources.map(s=>s.id===id?{...s,enabled:s.enabled===false}:s));
    await Promise.all([loadSources(),loadStats()]);
  }finally{all('#srcList button').forEach(btn=>btn.disabled=false)}
});
function openSourceForm(){
  $('sourceForm').reset();$('testResult').textContent='';$('sourceModal').showModal();
}
function sourceValues(){
  const url=safeUrl($('new-url').value.trim());
  if(!url) throw new Error('请输入完整的 HTTP 或 HTTPS 地址');
  return {url,pages:Number($('new-pages').value),name:$('new-name').value.trim()||new URL(url).hostname};
}
async function testSource(btn){
  if(!$('sourceForm').reportValidity()) return;
  await whileBusy(btn,async()=>{
    const payload=sourceValues();
    $('testResult').textContent='正在试抓…';
    try{
      const r=await post('/api/source/test',payload);
      $('testResult').innerHTML=r.count?'找到 '+r.count+' 条内容'+r.items.map(it=>'<p>'+escHtml(it.title)+'</p>').join(''):'未解析到内容，请检查地址。';
    }catch(e){$('testResult').textContent='试抓失败，'+e.message}
  });
}
submit('sourceForm',async()=>{
  await post('/api/source/add',sourceValues());
  $('sourceModal').close();await Promise.all([loadSources(),loadStats()]);
  if(isReader()) renderItems();
  toast('信息源已添加，点击「立即更新」抓取内容');
});
function exportUrl(){
  const view=$('exp-view').value, format=$('exp-format').value;
  const content=$('exp-content').checked?'1':'0';
  return '/api/export?format='+format+'&view='+view+'&content='+content;
}
function expTip(t){ const el=$('expTip'); if(el) el.textContent=t; }
async function doExport(){
  const url=exportUrl();
  expTip('正在生成导出文件…');
  try{
    const r=await fetch(withSpace(url));
    if(!r.ok) throw new Error('HTTP '+r.status);
    const blob=await r.blob();
    const dispo=r.headers.get('Content-Disposition')||'';
    let name=(dispo.match(/filename\*=UTF-8''([^;]+)/)||[])[1];
    if(name){ try{ name=decodeURIComponent(name); }catch(e){} }
    name=name||('NOMAD-导出.'+($('exp-format').value==='md'?'md':'json'));
    const a=document.createElement('a'); a.href=URL.createObjectURL(blob); a.download=name;
    document.body.appendChild(a); a.click();
    setTimeout(()=>{ URL.revokeObjectURL(a.href); document.body.removeChild(a); },1500);
    expTip('已生成 '+name+'（'+(blob.size/1024).toFixed(1)+' KB）。');
  }catch(e){ expTip('导出失败：'+(e&&e.message||e)); }
}
async function copyExport(){
  expTip('正在生成文本…');
  try{
    const r=await fetch(withSpace(exportUrl()));
    if(!r.ok) throw new Error("HTTP "+r.status);
    const text=await r.text();
    await copyText(text);
    expTip('已复制 '+(text.length/1024).toFixed(1)+' KB 文本到剪贴板。');
  }catch(e){ expTip('复制失败：'+(e&&e.message||e)); }
}

async function init(){
  theme();setFetchBusy(false);
  if('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').catch(()=>{});
  const initial=history.state;
  const loadSettings=api('/api/persona').then(p=>{persona=p;renderInterests();fillPreferences();showSortMode()});
  navigate(initial&&Object.hasOwn(pages,initial.page)?initial.page:'feed',initial||{},'replace');
  const status=await Promise.allSettled([loadStats(),loadSources(),loadSettings,watchFetch()]);
  if(status.some(s=>s.status==='rejected')) toast('部分数据未加载，请检查服务后刷新');
  if(!rows.length && isReader() && $('items').querySelector('.welcome,.empty')) renderItems();
}
document.addEventListener('DOMContentLoaded',init);

