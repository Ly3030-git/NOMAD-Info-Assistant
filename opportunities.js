'use strict';
// Discoveries use the current space only. Scanning never sends a search request.
let board=null, boardVersion=0, opportunityScope='active', opportunityLimit=20;
const types={'竞赛':['cup','violet'],'科研':['scope','blue'],'实习':['case','green'],'奖助':['school','amber']};
const isPending=c=>!c.expired && c.done!==7;
const dueSoon=c=>isPending(c)&&c.days!==null&&c.days<=3;
const stepCount=c=>[1,2,4].filter(bit=>bit&c.done).length;

function dueLabel(c){
  if(c.closed) return '已结束';
  if(c.days===null) return '截止日待核实';
  if(c.expired) return c.deadline+' 已截止';
  if(c.days===0) return '今天截止';
  if(c.days===1) return '明天截止';
  if(c.days<=7) return '还有 '+c.days+' 天截止';
  return c.deadline+' 截止';
}
function renderOpportunityNotice(){
  const banner=$('oppTeaser');
  const top=board?.items.find(isPending);
  banner.hidden=!top||page!=='feed'||feedView!=='recommended'||!!query||!!source;
  for(const badge of all('.opp-count')){
    badge.hidden=!board?.urgent;
    badge.textContent=board?.urgent||'';
    badge.setAttribute('aria-label',(board?.urgent||0)+' 项近期截止');
  }
  if(banner.hidden) return;
  banner.classList.toggle('urgent',!!board.urgent);
  const label=board.urgent?board.urgent+' 项机会将在 3 天内截止':'发现 '+board.active+' 条机会';
  banner.innerHTML='<i>'+icon(board.urgent?'clock':'target',21)+'</i><span><b>'+label+'</b><small>'+
    escHtml(top.title)+'</small></span>'+icon('right');
}
function openBoard(){
  opportunityScope='active';opportunityLimit=20;
  $('oppCategory').value='';
  if(board) renderBoard();
  loadBoard();
}
$('profileToggle').closest('h2').onclick=()=>{
  const expanded=$('oppProfile').classList.toggle('open');
  $('profileToggle').textContent=expanded?'收起':'展开';
  $('profileToggle').setAttribute('aria-expanded',String(expanded));
};
async function loadBoard(){
  const version=++boardVersion;
  try{
    const result=await api('/api/opportunities');
    if(version!==boardVersion) return;
    board=result;
    renderOpportunityNotice();
    if(page==='opportunity') renderBoard();
  }catch{
    if(version!==boardVersion||page!=='opportunity') return;
    $('oppSummary').innerHTML='暂时无法更新机会列表。<button class="link" onclick="loadBoard()">重试</button>';
  }
}
function renderProfile(p){
  const learned=p.inferred.map(t=>'<details class="learned"><summary><b>'+escHtml(t.topic)+'</b><span>'+t.count+' 篇</span>'+icon('down',14)+'</summary>'+
    '<p>参考文章《'+escHtml(t.example)+'》</p></details>').join('');
  const chips=words=>words.map(s=>'<span class="tag">'+escHtml(s)+'</span>').join('');
  const explicit=[...new Set([p.major,...p.goals,...p.care].filter(Boolean))];
  $('profileContent').innerHTML='<h3>专业、目标与关注词</h3><div class="opp-chips">'+
    (chips(explicit)||'<button class="link" data-page="persona">添加目标，帮助筛选机会</button>')+'</div>'+
    '<h3>从反馈中发现的兴趣</h3>'+(learned||'<p>'+(p.smart?'喜欢、收藏或存入几篇文章后，这里会显示识别出的主题。':'智能排序已关闭，仅参考你填写的偏好。')+'</p>')+
    '<p class="profile-foot">根据当前空间的反馈更新。推断的兴趣不会改写你设置的关注词。</p>'+
    '<button class="link" onclick="openRecommendations()">'+icon('sliders',15)+'管理推荐设置</button>';
}
function linkToSource(c){
  const url=safeUrl(c.url);
  return url?'<a target="_blank" rel="noopener noreferrer" href="'+escHtml(url)+'">查看原文 ↗</a>':'';
}
function opportunityCard(c){
  const [name,tone]=types[c.category];
  const when=dueLabel(c);
  const progress=c.done===7?'清单已完成':c.tracked?'已完成 '+stepCount(c)+'/3':'';
  return '<article class="panel opp-card" data-opportunity="'+escHtml(c.id)+'">'+
    '<div class="opp-meta"><span class="kind '+tone+'">'+icon(name,16)+escHtml(c.category)+'</span>'+
    '<span class="opp-source">'+escHtml(c.source)+'</span>'+
    '<span class="opp-time '+(dueSoon(c)?'urgent':'')+'">'+icon('clock',14)+when+'</span></div>'+
    '<h3><button data-opp="plan">'+escHtml(c.title)+'</button></h3>'+
    '<div class="opp-why">'+icon(c.matched?'spark':'info',15)+escHtml(c.why)+'</div>'+
    '<p>'+escHtml(c.prompt)+'</p>'+
    '<div class="opp-actions">'+(progress?'<span class="progress">'+progress+'</span>':'')+
    (isPending(c)?'<button data-opp="track" class="track" aria-pressed="'+c.tracked+'">'+icon(c.tracked?'check':'plus',16)+(c.tracked?'已跟进':'加入跟进')+'</button>':'')+
    '<button data-opp="plan" class="open-plan">'+(c.expired?'查看详情':'行动建议')+icon('arrow',16)+'</button></div></article>';
}
function renderBoard(){
  if(!board) return;
  const {active,urgent,items,profile}=board;
  $('oppSummary').textContent='发现 '+active+' 条待办机会'+(urgent?'，其中 '+urgent+' 条将在 3 天内截止':'')+'。日期与资格请以原文为准。';
  renderProfile(profile);
  all('[data-scope]').forEach(b=>b.setAttribute('aria-pressed',String(opportunityScope===b.dataset.scope)));
  const selected=$('oppCategory').value;
  const cards=items.filter(c=>{
    if(selected && c.category!==selected) return false;
    if(opportunityScope==='archive') return !isPending(c);
    return isPending(c) && (opportunityScope==='active'||(opportunityScope==='matched'?c.matched:c.tracked));
  });
  $('moreOpp').hidden=cards.length<=opportunityLimit;
  if(cards.length){
    $('oppCards').innerHTML=cards.slice(0,opportunityLimit).map(opportunityCard).join('');
    return;
  }
  const empty={
    tracked:['还没有跟进中的机会','点「加入跟进」或勾选行动清单，就能在这里继续。'],
    matched:['还没有匹配当前兴趣的机会','填写专业与目标，或收藏感兴趣的内容。'],
    archive:['暂时没有已结束的机会','截止日期已过或清单已完成的机会会保留在这里。'],
    active:['还没有找到可跟进的机会','更新信息源后会自动查找竞赛、实习、科研和奖助通知。也可以添加学校、学院或实验室的公告页。']
  }[opportunityScope];
  const action=selected?'<button class="outline" onclick="resetOpportunityType()">查看全部类型</button>':
    opportunityScope==='matched'?'<button class="outline" data-page="persona">编辑目标</button>':
    opportunityScope==='active'?'<button class="primary" data-page="source">管理信息源</button>':
    '<button class="outline" onclick="openBoard()">浏览机会</button>';
  $('oppCards').innerHTML='<div class="panel empty">'+icon('target',36)+'<h2>'+empty[0]+'</h2><p>'+empty[1]+'</p>'+action+'</div>';
}
function resetOpportunityType(){
  $('oppCategory').value='';opportunityLimit=20;renderBoard();
}
$('oppCategory').onchange=()=>{opportunityLimit=20;renderBoard()};
$('moreOpp').onclick=()=>{opportunityLimit+=20;renderBoard()};
all('[data-scope]').forEach(b=>b.onclick=()=>{
  opportunityScope=b.dataset.scope;opportunityLimit=20;renderBoard();
});
function searchOpportunities(){
  const p=board?.profile||{};
  const words=[...(p.goals||[]),p.major,...(p.inferred||[]).map(x=>x.topic),...(p.care||[])].filter(Boolean);
  const terms=[...new Set(words)].slice(0,2).join(' ');
  navigate('ask');
  const field=$('ask-q');
  if(!field.value.trim()||field.value===field.dataset.suggested){
    field.value=(terms?terms+' ':'')+'近期开放申请的竞赛、实习或科研项目，报名截止时间和官方链接';
    field.dataset.suggested=field.value;
  }
  field.focus();
  toast('可编辑问题后再搜索，相关网页存入库后会自动识别机会');
}
function renderPlan(c){
  const list=c.steps.map((step,i)=>'<label class="plan-step"><input type="checkbox" data-step="'+i+'" '+
    (c.done&(1<<i)?'checked':'')+(c.expired?' disabled':'')+'><span>'+escHtml(step)+'</span></label>').join('');
  const deadline=c.deadline&&c.days>=0&&c.days<=7&&!c.closed?c.deadline+' · '+dueLabel(c):dueLabel(c);
  $('planBody').innerHTML='<h3>'+escHtml(c.title)+'</h3>'+
    '<div class="plan-source"><span>'+escHtml(c.source)+(c.date?' · '+escHtml(c.date):'')+'</span>'+linkToSource(c)+'</div>'+
    '<div class="plan-due '+(dueSoon(c)?'urgent':'')+'"><b>'+icon('calendar',17)+escHtml(deadline)+'</b>'+
    (c.evidence?'<p>'+escHtml(c.evidence)+'</p>':'')+'</div>'+
    '<div class="opp-why">'+icon('spark',15)+escHtml(c.why)+'</div><p class="advice">'+escHtml(c.prompt)+'</p>'+
    '<div class="panel-head"><h3>建议清单</h3><span class="progress">'+stepCount(c)+' / 3</span></div>'+
    '<div class="plan-steps">'+list+'</div><p class="hint">实际要求以官方通知为准。'+
    (c.expired?'本次机会已结束，已保留原有进度。':c.done===7?'取消勾选任一步，可重新加入跟进。':'勾选会自动加入跟进，完成全部步骤后移入「已结束」。')+'</p>'+
    (isPending(c)?'<div class="savebar">'+(c.deadline?'<button class="outline" id="icsBtn">'+icon('calendar',16)+'导出日历</button>':'')+
    '<button class="primary" id="planTrack">'+(c.tracked?'取消跟进':'加入跟进')+'</button></div>':'');
  $('planBody').dataset.id=c.id;
  if($('icsBtn')) $('icsBtn').onclick=()=>exportCalendar(c);
  if($('planTrack')) $('planTrack').onclick=()=>changeOpportunity(c,'track',!c.tracked);
}
function openPlan(c){
  renderPlan(c);
  $('planModal').showModal();
  $('planModal').scrollTop=0;
}
$('oppCards').onclick=e=>{
  const btn=e.target.closest('[data-opp]');
  if(!btn) return;
  const c=board.items.find(item=>item.id===btn.closest('article').dataset.opportunity);
  if(!c) return;
  if(btn.dataset.opp==='plan') openPlan(c);
  else changeOpportunity(c,'track',!c.tracked);
};
$('planBody').onchange=e=>{
  const c=board.items.find(item=>item.id===$('planBody').dataset.id);
  if(c && e.target.matches('[data-step]')) changeOpportunity(c,'step',{index:Number(e.target.dataset.step),checked:e.target.checked});
};
let updatingOpportunity=false;
async function changeOpportunity(c,action,value){
  if(updatingOpportunity) return;
  updatingOpportunity=true;
  const focus=document.activeElement?.dataset.step;
  all('#planBody input,#planTrack,[data-opp="track"]').forEach(el=>el.disabled=true);
  try{
    const result=await post('/api/opportunities/update',{id:c.id,action,value});
    ++boardVersion;
    const item=board.items.find(it=>it.id===c.id);
    if(item){item.tracked=result.tracked;item.done=result.done}
    await loadBoard();
    if(!$('planModal').open) toast(result.tracked?'已加入跟进':'已取消跟进，保留清单进度');
  }catch(e){report(e)}
  finally{
    updatingOpportunity=false;
    const latest=board.items.find(it=>it.id===c.id);
    if($('planModal').open&&$('planBody').dataset.id===c.id){
      renderPlan(latest||c);
      if(focus!==undefined) document.querySelector('#planBody [data-step="'+focus+'"]')?.focus({preventScroll:true});
    }
    all('[data-opp="track"]').forEach(el=>el.disabled=false);
  }
}
function exportCalendar(c){
  // A date-only event avoids inventing a submission time. No external calendar API.
  if(!c.deadline||c.expired) return;
  const escape=value=>String(value).replace(/\\/g,'\\\\').replace(/\r?\n|\r/g,'\\n').replace(/[,;]/g,'\\$&');
  const fold=line=>{
    const chunks=[];let size=0,s='';
    for(const ch of line){
      const bytes=new TextEncoder().encode(ch).length;
      if(size+bytes>75){chunks.push(s);s=' ';size=1}
      s+=ch;size+=bytes;
    }
    return [...chunks,s].join('\r\n');
  };
  const day=c.deadline.replaceAll('-','');
  const stamped=new Date().toISOString().replace(/[-:]/g,'').replace(/\.\d+Z/,'Z');
  const lines=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//NOMAD//Opportunities//ZH','BEGIN:VEVENT',
    'UID:'+encodeURIComponent(c.id)+'@nomad.local','DTSTAMP:'+stamped,'DTSTART;VALUE=DATE:'+day,
    'SUMMARY:'+escape('截止提醒 · '+c.title),'DESCRIPTION:'+escape('请核对官方通知中的截止时刻和时区。\n'+safeUrl(c.url))];
  if(c.days>1) lines.push('BEGIN:VALARM','ACTION:DISPLAY','TRIGGER:-P1D','DESCRIPTION:核对明日截止事项','END:VALARM');
  lines.push('END:VEVENT','END:VCALENDAR','');
  const file=new Blob([lines.map(fold).join('\r\n')],{type:'text/calendar;charset=utf-8'});
  const a=document.createElement('a');
  a.download='NOMAD-'+day+'.ics';a.href=URL.createObjectURL(file);
  document.body.append(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(a.href),2000);
}
function refreshCalendarDay(){
  if(board && document.visibilityState==='visible' && board.today!==isoDay()){
    loadBoard();
    if(page==='digest') loadDigest();
  }
}
document.addEventListener('visibilitychange',refreshCalendarDay);
setInterval(refreshCalendarDay,60000);
