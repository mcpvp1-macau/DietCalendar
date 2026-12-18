const BUILD='__BUILD__';
// T220: seed nutrition and historical migration release.
'use strict';

const themeOptions = ['light', 'dark', 'system'];
let theme = 'system';
try { const saved = localStorage.getItem('dietcal.theme'); if (themeOptions.includes(saved)) theme = saved; } catch (_) {}
function applyTheme() {
  if (theme === 'system') delete document.documentElement.dataset.theme;
  else document.documentElement.dataset.theme = theme;
}
applyTheme();
window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => { if (theme === 'system') applyTheme(); });

const view = document.querySelector('#view');
const nav = document.querySelector('#nav');
const overlay = document.createElement('div');
overlay.id = 'sheet-layer';
overlay.hidden = true;
document.body.appendChild(overlay);
const slots = {breakfast:'早餐', lunch:'午餐', dinner:'晚餐', snack:'加餐'};
// 与 app/routers/meals.py::_slot_for 保持一致
const slotBoundaries = {breakfastStart:'05:00', breakfastEnd:'10:30', lunchEnd:'15:00', dinnerEnd:'21:30'};
function slotForTime(time) { return time<slotBoundaries.breakfastStart ? 'snack' : time<slotBoundaries.breakfastEnd ? 'breakfast' : time<slotBoundaries.lunchEnd ? 'lunch' : time<slotBoundaries.dinnerEnd ? 'dinner' : 'snack'; }
const methods = ['蒸','煮','炒','煎','炸','烤','生','其他'];
const state = {page:'calendar', dirty:false, touched:false, savedThisVisit:false, month:monthKey(new Date()), date:dateKey(new Date()), days:[], targets:{kcal:2100,protein_g:130}, period:7, meal:null, items:[], poll:null, pollCount:0, lastMealSig:null, mealId:null, pendingSince:null, searchTimer:null, searchSeq:0, replace:null, pantryItems:[], pantrySelected:[], pantrySeq:0, pantryTimer:null};
let noticeTimer;
let activePicker = null;
let methodTimer = null;
let headTimer = null;
let methodSaving = false, mealEditVersion = 0, pendingOilMode = null;
let typingGuard = false, typingTimer = null, mealRenderDeferred = false;
function editable(el) { return !!el && el.matches?.('input:not([type=hidden]):not([type=file]),textarea,select'); }
function withFocusGuard(mutate) {
  const active=document.activeElement;
  let snap=null;
  if(editable(active)) {
    const key=active.dataset.grams!==undefined?['grams',active.dataset.grams]:active.id?['id',active.id]:active.name?['name',active.name]:null;
    let start=null, end=null, direction=null;
    try { start=active.selectionStart; end=active.selectionEnd; direction=active.selectionDirection; } catch(_) {}
    if(key) snap={active,key,value:active.value,start,end,direction,scope:active.closest('form')?.id || null};
  }
  try { return mutate(); } finally {
    if(snap && document.activeElement!==snap.active) {
      const root=snap.scope ? document.getElementById(snap.scope) : document;
      const el=snap.active.isConnected ? snap.active : [...(root?.querySelectorAll('input,textarea,select')||[])].find(e=>snap.key[0]==='grams'?e.dataset.grams===snap.key[1]:snap.key[0]==='id'?e.id===snap.key[1]:e.name===snap.key[1]);
      if(el && !el.disabled) { el.value=snap.value; el.focus({preventScroll:true}); if(snap.start!==null) try { el.setSelectionRange(snap.start,snap.end,snap.direction); } catch(_) {} }
    }
  }
}
document.addEventListener('focusin',event=>{if(editable(event.target)){clearTimeout(typingTimer);typingGuard=true;}});
document.addEventListener('focusout',event=>{if(!editable(event.target))return; clearTimeout(typingTimer);typingTimer=setTimeout(()=>{if(editable(document.activeElement))return;typingGuard=false;if(mealRenderDeferred){mealRenderDeferred=false;if(state.page==='meal' && state.meal)renderMeal();}},300);});

const capsule=document.createElement('button');
capsule.type='button'; capsule.className='task-capsule'; capsule.hidden=true; capsule.setAttribute('aria-label','查看识别进度');

const tasks=new Map(), photoStarts=new Map(), tickers=new Set();
let clockTimer=null, taskPoll=null, scanning=false, scanAgain=false, capsuleDrag=null, capsuleMoved=false;
let handingOff=false, activeHandoff=null, resultBar=null;
const resultQueue=[];
const reducedMotion=()=>matchMedia('(prefers-reduced-motion: reduce)').matches;
function closeResult(forget=true) {
  clearTimeout(noticeTimer);
  if(forget)localStorage.removeItem('dietcal.lastResult');
  resultBar?.remove(); resultBar=null; view.classList.remove('has-result');
}
function removeResultNow() { closeResult(); }
function renderNotice({text, action, persistent=false, swipe=false}) {
  closeResult();
  const bar=document.createElement('div'); resultBar=bar; bar.className='notice result-bar'; bar.setAttribute('role','status');
  bar.innerHTML=`<span class="notice-text">${esc(text)}</span>${action?`<button type="button" class="notice-action">${esc(action.label)}</button><button type="button" class="result-close" aria-label="关闭">×</button>`:''}`;
  document.querySelector('#app').appendChild(bar); view.classList.add('has-result');
  if(action){bar.querySelector('.notice-action').onclick=()=>{closeResult();action.onClick();};bar.querySelector('.result-close').onclick=()=>closeResult();}
  if(swipe){
    let drag=null, suppressClick=false; bar.addEventListener('click',e=>{if(suppressClick){e.preventDefault();e.stopImmediatePropagation();suppressClick=false;}},true);
    bar.addEventListener('pointerdown',e=>{drag={x:e.clientX,y:e.clientY,t:Date.now(),active:false};});
    bar.addEventListener('pointermove',e=>{if(!drag)return; const dx=e.clientX-drag.x,dy=e.clientY-drag.y; if(!drag.active && Math.abs(dx)>6 && Math.abs(dx)>Math.abs(dy)){drag.active=true; bar.setPointerCapture(e.pointerId);} if(drag.active){suppressClick=true;bar.style.transition='none';bar.style.transform=`translateX(calc(-50% + ${dx}px))`;}});
    const endDrag=(e,cancel=false)=>{if(!drag)return; const dx=e.clientX-drag.x, speed=Math.abs(dx)/Math.max(1,Date.now()-drag.t), active=drag.active; drag=null; if(!active)return; if(!cancel&&(Math.abs(dx)>40 || speed>.5))closeResult(); else bar.style.transform=''; setTimeout(()=>{suppressClick=false;},300);};
    bar.addEventListener('pointerup',e=>endDrag(e)); bar.addEventListener('pointercancel',e=>endDrag(e,true));
  }
  if(document.hidden)bar.classList.add('shown'); else setTimeout(()=>bar.classList.add('shown'),16);
  if(!persistent)noticeTimer=setTimeout(()=>closeResult(),4000);
}
function showResult(result, persist=true) {
  const action=state.page==='meal'||!result.id?null:{label:'查看 ›',onClick:()=>run(async()=>{await openMeal(result.id); const target=view.querySelector('#food-details')||view.querySelector('.status-state'); if(target)window.scrollBy(0,target.getBoundingClientRect().top-8);})};
  renderNotice({text:result.text,action,persistent:!result.success,swipe:true});
  resultBar.dataset.recognition='true';
  if(!result.success && persist)localStorage.setItem('dietcal.lastResult',JSON.stringify(result));
}
function finishTask(task, uploadFailure=false) {
  if(task.finishing)return; task.finishing=true; resultQueue.push({task,uploadFailure}); handoffNext();
}
function handoffNext() {
  if(handingOff||!resultQueue.length)return;
  handingOff=true;
  const handoff={started:Date.now(),done:false,result:null,timers:[]}; activeHandoff=handoff;
  const finish=()=>{
    if(handoff.done)return;
    handoff.done=true; handoff.timers.forEach(clearTimeout);
    try {
      capsule.remove(); capsule.classList.remove('capsule-exit');
      if(handoff.task)tasks.delete(handoff.task.id||'upload');
      if(handoff.result)showResult(handoff.result);
    } finally {
      handingOff=false; if(activeHandoff===handoff)activeHandoff=null;
      try {renderCapsule();} finally {handoffNext();}
    }
  };
  handoff.finish=finish;
  handoff.timers.push(setTimeout(finish,1800));
  try {
    const {task,uploadFailure}=resultQueue.shift(); handoff.task=task;
    const photos=(task.meal?.photos||[]).filter(p=>p.role==='recognize'), failed=photos.filter(p=>p.status==='failed').length, total=photos.length, good=total-failed;
    const text=uploadFailure?'上传失败':failed?(good?`${good} 张已识别，${failed} 张失败`:`${total} 张都没识别出来，可手动添加或重试`):`已识别 ${total} 张 · ${(task.meal?.items||[]).filter(i=>!i.is_oil).length} 项 · ${kcal(task.meal?.est_kcal)} kcal`;
    handoff.result={id:task.id,text,success:!failed&&!uploadFailure,time:Date.now()};
    if(resultBar)removeResultNow();
    if(document.hidden||state.page==='meal'){finish();return;}
    if(!capsule.isConnected)document.querySelector('#app').insertBefore(capsule,nav);
    capsule.hidden=false; capsule.classList.remove('capsule-exit'); capsule.innerHTML=capsuleRing(100, uploadFailure||failed?'!':'✓', uploadFailure?'上传失败':failed?'识别失败':'完成'); placeCapsule();
    handoff.timers.push(setTimeout(()=>{
      if(handoff.done)return;
      try {capsule.classList.add('capsule-exit'); handoff.timers.push(setTimeout(finish,reducedMotion()?0:240));}
      catch(error) {finish(); throw error;}
    },1200));
  } catch(error) {finish(); throw error;}
}
function restoreResult() { try {const r=JSON.parse(localStorage.getItem('dietcal.lastResult')); if(r&&!r.success&&Date.now()-r.time<86400000)showResult(r,false); else localStorage.removeItem('dietcal.lastResult');} catch(_) {localStorage.removeItem('dietcal.lastResult');} }

function syncClock() {
  clearInterval(clockTimer); clockTimer=null;
  if(!document.hidden && (tickers.size || [...tasks.values()].some(t=>t.pending))) clockTimer=setInterval(tick,1000);
}
function addTick(fn) { tickers.add(fn); syncClock(); return fn; }
function stopTick(fn) { tickers.delete(fn); syncClock(); }
function seconds(p) { return Math.max(0,Math.floor((Date.now()-(photoStarts.get(String(p.id))||Date.now()))/1000)); }
function rememberPhotos(meal) {
  for(const p of meal.photos||[]) if(p.status==='pending' && p.processing_at) {
    const key=String(p.id), start=Date.now()-(Number(p.processing_seconds)||0)*1000, old=photoStarts.get(key);
    if(!old || Math.abs(old-start)>2000)photoStarts.set(key,start);
  }
}
function badgeText(p) { if(!p.processing_at)return '排队中'; const n=seconds(p); return `识别中 · ${n} 秒${n>180?'<small> · 超时，可重试</small>':n>60?'<small> · 比平时慢，仍在识别</small>':''}`; }
function tick() {
  tickers.forEach(fn=>fn());
  if(state.page==='meal' && state.meal) {
    view.querySelectorAll('[data-pending-photo]').forEach(el=>{const p=state.meal.photos?.find(x=>String(x.id)===el.dataset.pendingPhoto); if(p)el.innerHTML=badgeText(p);});
    const elapsed=view.querySelector('#recognition-elapsed'), p=state.meal.photos?.find(x=>x.status==='pending'&&x.processing_at); if(elapsed&&p)elapsed.textContent=`${seconds(p)} 秒`;
  }
  renderCapsule();
}
function capsuleRing(progress, value, label, queued=false) {
  return `<svg class="capsule-ring" viewBox="0 0 64 64" aria-hidden="true"><circle class="ring-track" cx="32" cy="32" r="28"></circle><circle class="ring-progress${queued?' queued':''}" cx="32" cy="32" r="28" pathLength="100" stroke-dasharray="${queued?'2 5':`${Math.max(0,Math.min(100,progress))} 100`}"></circle></svg><span class="capsule-content"><b>${esc(String(value))}</b><small>${esc(label)}</small></span>`;
}
function renderCapsule() {
  if(state.page==='meal'){capsule.hidden=true; return;}
  if(handingOff)return;
  const task=[...tasks.values()].find(t=>!t.finishing && (t.upload?.running || t.pending));
  capsule.hidden=!task; if(!task){capsule.remove();return;}
  if(resultBar)removeResultNow(); if(!capsule.isConnected)document.querySelector('#app').insertBefore(capsule,nav);
  let progress=0, value='', label='', queued=false;
  if(task.upload?.running) {
    const u=task.upload; progress=u.percent; value=`${Math.round(u.percent)}%`; label=`上传中 ${u.index+1}/${u.total}`;
  } else {
    const photos=(task.meal?.photos||[]).filter(p=>p.role==='recognize');
    const pending=photos.filter(p=>p.status==='pending'), running=pending.find(p=>p.processing_at), done=photos.length-pending.length;
    progress=photos.length?done/photos.length*100:0; queued=!running;
    value=running?String(seconds(running)):'排队'; label=running?`分析中 ${done+1}/${photos.length}`:`排队 ${pending.length}`;
  }
  capsule.innerHTML=capsuleRing(progress,value,label,queued);
  capsule.setAttribute('aria-label',`${label} ${value}，查看识别进度`);
  placeCapsule();
}
function placeCapsule(left, top, snap=false) {
  if(capsule.hidden)return;
  let saved={}; try { saved=JSON.parse(localStorage.getItem('dietcal.capsule.pos')||'{}'); } catch(_) {}
  const rect=capsule.getBoundingClientRect(), navHeight=nav.hidden?0:nav.getBoundingClientRect().height, maxTop=Math.max(8,innerHeight-navHeight-8-rect.height);
  top=Math.max(8,Math.min(maxTop,top??saved.top??maxTop));
  left=Math.max(8,Math.min(Math.max(8,innerWidth-rect.width-8),left??(saved.side==='left'?12:innerWidth-rect.width-12)));
  if(snap) {saved={side:left+rect.width/2<innerWidth/2?'left':'right',top}; localStorage.setItem('dietcal.capsule.pos',JSON.stringify(saved)); left=saved.side==='left'?12:Math.max(8,innerWidth-rect.width-12);}
  capsule.style.left=`${left}px`; capsule.style.top=`${top}px`;
}
capsule.addEventListener('pointerdown',e=>{if(e.button!==0)return; const r=capsule.getBoundingClientRect(); capsuleDrag={x:e.clientX,y:e.clientY,left:r.left,top:r.top}; capsuleMoved=false; capsule.setPointerCapture(e.pointerId); e.preventDefault();});
capsule.addEventListener('pointermove',e=>{if(!capsuleDrag)return; const dx=e.clientX-capsuleDrag.x,dy=e.clientY-capsuleDrag.y; if(Math.abs(dx)+Math.abs(dy)>5)capsuleMoved=true; if(capsuleMoved)placeCapsule(capsuleDrag.left+dx,capsuleDrag.top+dy); e.preventDefault();});
capsule.addEventListener('pointerup',e=>{if(!capsuleDrag)return; if(capsuleMoved){const r=capsule.getBoundingClientRect();placeCapsule(r.left,r.top,true);} else {const task=[...tasks.values()].find(t=>t.upload?.running||t.pending||t.failed||t.doneUntil>Date.now()); if(task?.id)run(()=>openMeal(task.id));} capsuleDrag=null; e.preventDefault();});
capsule.addEventListener('pointercancel',()=>{capsuleDrag=null;});
window.addEventListener('resize',()=>placeCapsule());
document.addEventListener('visibilitychange',()=>{syncClock(); if(!document.hidden){updateStickyHeads(); const h=activeHandoff; if(h && (Date.now()-h.started>=1800 || (!capsule.isConnected && !document.querySelector('.result-bar'))))h.finish(); if(!resultBar)restoreResult(); refreshTasks();}});
function updateTask(meal, discover=false) {
  rememberPhotos(meal); const id=String(meal.id), photos=(meal.photos||[]).filter(p=>p.role==='recognize'), pending=photos.some(p=>p.status==='pending'), failed=photos.filter(p=>p.status==='failed').length;
  let task=tasks.get(id); if(!task && !pending && !discover)return; if(!task && !pending)return;
  if(!task){task={id};tasks.set(id,task);} const wasPending=task.pending; task.meal=meal; task.pending=pending; task.failed=failed;
  if((wasPending||task.uploadFinished)&&!pending&&!task.upload?.running) {task.uploadFinished=false; finishTask(task);}
  renderCapsule(); syncClock();
}
async function refreshTasks() {
  if(scanning){scanAgain=true;return;} scanning=true; clearTimeout(taskPoll);
  try {const meals=await api('/api/meals'); meals.slice().reverse().forEach(m=>updateTask(m,true)); const ids=new Set(meals.map(m=>String(m.id))); for(const [id,t] of tasks)if(id!=='upload'&&!ids.has(id)&&!t.upload?.running)tasks.delete(id); renderCapsule();}
  catch(_) {} finally {scanning=false; if(scanAgain){scanAgain=false; refreshTasks();} else if([...tasks.values()].some(t=>t.pending||t.upload?.running))taskPoll=setTimeout(refreshTasks,1500);}
}
function disposePicker() {
  const p=activePicker;
  if(!p)return;
  activePicker=null;
  clearTimeout(p.timer);
  window.removeEventListener('focus',p.onFocus);
  p.input.removeEventListener('cancel',disposePicker);
  p.input.remove();
}
function pickFile({accept='image/*', id='file-input', onPick, multiple=false}) {
  disposePicker();
  const input=document.createElement('input');
  input.type='file'; input.accept=accept; input.id=id; input.multiple=multiple;
  Object.assign(input.style,{position:'fixed',left:'-9999px',top:'0',width:'1px',height:'1px',opacity:'0'});
  input.setAttribute('aria-hidden','true');
  const p={input,timer:0,onFocus:null};
  const finish=file=>{disposePicker(); if(file)onPick?.(file);};
  input.addEventListener('change',()=>finish(multiple ? Array.from(input.files || []) : input.files && input.files[0]));
  input.addEventListener('cancel',disposePicker);
  p.onFocus=()=>{clearTimeout(p.timer); p.timer=setTimeout(()=>{if(document.visibilityState==='visible' && activePicker===p && (!input.files || !input.files.length))disposePicker();},300000);};
  p.timer=setTimeout(()=>{if(activePicker===p)disposePicker();},300000);
  window.addEventListener('focus',p.onFocus);
  document.body.appendChild(input);
  activePicker=p;
  input.click();
  return input;
}
function pickImage(onPick, id) { return pickFile({accept:'image/*',id,onPick}); }
function signed(n, plus=false) { if(n==null)return '—'; const v=Math.round(Number(n)); return `${v<0?'−':plus&&v>0?'+':''}${Math.abs(v).toLocaleString('en-US')}`; }
function sourceLabel(source) { return source==='apple'?'Apple':'手动'; }
function openCropSheet(file) { openLabelCrop(file,overlay.querySelector('#pantry-form')); }

function dateKey(d) { return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`; }
function voiceEatenAt(dateStr) {
  const now = new Date();
  if (dateStr === dateKey(now)) {
    const hh = String(now.getHours()).padStart(2,'0');
    const mm = String(now.getMinutes()).padStart(2,'0');
    const ss = String(now.getSeconds()).padStart(2,'0');
    return `${dateStr}T${hh}:${mm}:${ss}`;
  }
  return `${dateStr}T12:00:00`;
}
function monthKey(d) { return dateKey(d).slice(0,7); }
function localDate(s) { const p = s.split('-').map(Number); return new Date(p[0],p[1]-1,p[2]); }
function localTime(s) { if (!s) return '时间未知'; const d = new Date(s); return Number.isNaN(d.getTime()) ? '时间未知' : `${String(d.getHours()).padStart(2,'0')}:${String(d.getMinutes()).padStart(2,'0')}`; }
function esc(s) { return String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
function kcal(n) { return Math.round(Number(n) || 0); }
function protein(n) { return (Number(n) || 0).toFixed(1); }
function showNotice(message, retry) { renderNotice({text:message,action:retry?{label:'重试',onClick:retry}:null,persistent:!!retry}); }
async function api(url, options={}) {
  let response;
  try { response=await fetch(url,{...options,credentials:'same-origin'}); }
  catch (error) { error.network=true; throw error; }
  if (response.status===401) { location.href='/login'; throw new Error('请重新登录'); }
  if (!response.ok) { const error=new Error('请求失败，请稍后再试'); error.status=response.status; throw error; }
  if (response.status===204) return null;
  const type=response.headers.get('content-type') || '';
  return type.includes('json') ? response.json() : null;
}
function run(fn) { return Promise.resolve().then(fn).catch(error=>{ if (error.message==='请重新登录') return; showNotice(error.network ? '网络不可用，请检查 Tailscale 连接' : error.message || '操作失败，请稍后再试',()=>run(fn)); }); }
function json(method, body) { return {method,headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}; }
async function setPage(page) { if(state.page==='meal' && page!=='meal' && state.dirty) await commitItems('leave'); if(calendarObserver){calendarObserver.disconnect();calendarObserver=null;} view.classList.remove('meal-transition'); view.classList.toggle('pantry-view',page==='pantry'); clearTimeout(methodTimer); cleanupPantry(); clearTimeout(state.poll); state.page=page; if(page==='meal' && resultBar?.dataset.recognition==='true')resultBar.querySelectorAll('button').forEach(button=>button.remove()); hideOverlay(); renderNav(); renderCapsule(); updateStickyHeads(); if(page!=='meal')handoffNext(); syncClock(); refreshTasks(); }
function icon(name) { return `<svg class="nav-icon" aria-hidden="true"><use href="#icon-${name}"></use></svg>`; }
function renderNav() { nav.hidden=state.page==='meal'; nav.innerHTML=`<button data-nav="calendar" class="${state.page==='calendar'||state.page==='day'?'active':''}">${icon('calendar')}<span>日历</span></button><button data-nav="stats" class="${state.page==='stats'?'active':''}">${icon('stats')}<span>统计</span></button><button class="add fab" data-action="add-meal" aria-label="添加一餐">${icon('plus')}</button><button data-nav="pantry" class="${state.page==='pantry'?'active':''}">${icon('pantry')}<span>储藏库</span></button><button data-nav="settings" class="${state.page==='settings'?'active':''}">${icon('settings')}<span>设置</span></button>`; }

function image(url, cls, alt='餐食照片') { return url ? `<img class="${cls}" src="${esc(url)}" alt="${alt}" loading="lazy">` : `<div class="${cls}" aria-label="暂无照片"></div>`; }
function loading() { view.innerHTML='<div class="loading">加载中…</div>'; }
async function calendar() {
  await setPage('calendar'); loading(); const month=state.month;
  const data=await api(`/api/calendar?month=${encodeURIComponent(month)}`); if(state.page!=='calendar'||state.month!==month)return;
  state.days=data.days || []; state.targets=data.targets || state.targets;
  const [year,mon]=month.split('-').map(Number), first=new Date(year,mon-1,1), count=new Date(year,mon,0).getDate(), offset=(first.getDay()+6)%7;
  let cells=Array(offset).fill('<div class="day empty"></div>');
  for(let n=1;n<=count;n++) { const date=`${month}-${String(n).padStart(2,'0')}`, day=state.days.find(d=>d.date===date), has=day && Number(day.count)>0, ratio=has && Number(state.targets.kcal)>0 ? Number(day.kcal)/Number(state.targets.kcal) : 0, color=!has?'':ratio>=1.1?'bad':ratio>=0.9?'ok':'low'; cells.push(`<button class="day ${color} ${date===dateKey(new Date())?'today':''}" data-date="${date}" aria-label="${date}${has?`，${kcal(day.kcal)} 千卡`: '，无记录'}"><span class="day-num">${n}</span>${has?`${day.thumb_url ? image(day.thumb_url,'day-thumb') : ''}<span class="cal-value">${kcal(day.kcal)}</span><span class="cal-protein">${Math.round(Number(day.protein))} g</span><span class="meal-dots" aria-hidden="true">${'<i></i>'.repeat(1)}</span>`:''}</button>`); }
  view.innerHTML=`<div class="calendar-content ${view.dataset.direction||''}"><div class="calendar-sentinel" aria-hidden="true"></div><div class="calendar-sticky"><div class="calendar-head"><div class="month-controls"><button class="icon-button" data-month="-1" aria-label="上个月">‹</button><h1>${year}年${mon}月</h1><button class="icon-button" data-month="1" aria-label="下个月">›</button></div><button class="text-button" data-action="today">今天</button></div><p class="sub">本月平均 ${kcal(data.month_kcal_avg)} kcal / 记录 ${Number(data.logged_days)||0} 天</p></div><div class="week">${['一','二','三','四','五','六','日'].map(d=>`<span>周${d}</span>`).join('')}</div><div class="calendar-grid">${cells.join('')}</div><div class="legend"><span><i class="dot" style="color:var(--blue)"></i>低于目标</span><span><i class="dot" style="color:var(--ok)"></i>接近目标</span><span><i class="dot" style="color:var(--bad)"></i>高于目标</span></div></div>`; delete view.dataset.direction;
  updateCalendarSticky();
}
let calendarObserver;
function updateCalendarSticky() {
  const head=view.querySelector('.calendar-sticky'), sentinel=view.querySelector('.calendar-sentinel');
  if(calendarObserver)calendarObserver.disconnect();
  if(!head || !sentinel)return;
  calendarObserver=new IntersectionObserver(([entry])=>{
    head.classList.toggle('stuck',!entry.isIntersecting && entry.boundingClientRect.bottom<=0);
  });
  calendarObserver.observe(sentinel);
}
function updateStickyHeads() {
  clearTimeout(headTimer);
  headTimer=setTimeout(()=>{
    for(const sel of ['.day-head','.meal-head','.pantry-sticky']) {
      const el=view.querySelector(sel);
      if(!el)continue;
      const sentinel=el.previousElementSibling;
      if(!sentinel || !sentinel.classList.contains('stick-sentinel'))continue;
      el.classList.toggle('stuck',sentinel.getBoundingClientRect().top<=0);
    }
  },60);
}
window.addEventListener('scroll',updateStickyHeads,{passive:true});
function energyPercentages(values) {
  const energy=values.map((v,i)=>Math.max(0,Number.isFinite(Number(v))?Number(v):0)*[4,9,4][i]), total=energy.reduce((a,b)=>a+b,0);
  if(!total)return [0,0,0];
  const exact=energy.map(v=>v/total*100), result=exact.map(Math.floor);
  exact.map((v,i)=>({i,remainder:v-result[i]})).sort((a,b)=>b.remainder-a.remainder||a.i-b.i).slice(0,100-result.reduce((a,b)=>a+b,0)).forEach(x=>result[x.i]++);
  return result;
}
const nutrientPaths=['M12 3.5a6 8.5 0 1 0 0 17a6 8.5 0 1 0 0-17Z M9.25 8.5a1.5 .75 0 0 1 2.75 0','M12 3C10 6 7 9 7 13.5a5 5 0 1 0 10 0C17 9 14 6 12 3Z','M5 10a7 7 0 0 1 14 0M6 11c1 5 3 8 6 8s5-3 6-8M9 8a1.5 .75 0 0 1 3 0M13 8a1.5 .75 0 0 1 3 0'];
function compositionCard(summary) {
  const targets=summary.targets||{}, keys=['protein_g','fat_g','carb_g'], names=['蛋白','脂肪','碳水'], colors=['var(--ok)','var(--warn)','var(--blue)'];
  const format=(n,round=true)=>n>=1e4?`${Number((n/(n>=1e8?1e8:1e4)).toPrecision(3))}${n>=1e8?'亿':'万'}`:String(round?Math.round(n):n);
  const values=keys.map(k=>Math.min(1e12,Math.max(0,Number.isFinite(Number(summary[k]))?Number(summary[k]):0)));
  const percentages=energyPercentages(values);
  const columns=keys.map((key,i)=>{const target=Number(targets[key]), valid=Number.isFinite(target)&&target>0, over=valid&&values[i]>target, ratio=valid?Math.min(values[i]/target,1):0; return `<div class="composition-column"><div class="composition-ring"><svg width="72" height="72" viewBox="0 0 72 72" aria-hidden="true"><circle cx="36" cy="36" r="32.5" fill="none" stroke="var(--line)" stroke-width="7"/>${ratio>0?`<circle cx="36" cy="36" r="32.5" fill="none" stroke="${colors[i]}" stroke-width="7" stroke-linecap="round" pathLength="100" stroke-dasharray="${ratio*100} 100" transform="rotate(-90 36 36)"/>`:''}</svg><div class="composition-center" aria-label="${names[i]} ${values[i]} g"><strong style="color:${over?'var(--bad)':'var(--fg)'};${format(values[i]).length>5?'font-size:11px':''}">${format(values[i])}</strong><small>g</small></div></div><div class="composition-name"><svg class="composition-icon" style="color:${colors[i]}" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path vector-effect="non-scaling-stroke" d="${nutrientPaths[i]}"/></svg><span>${names[i]}</span></div><div class="composition-target"${valid?` aria-label="${names[i]}目标 ${target} g${over?' · 超':''}"`:''}>${valid?`目标 ${format(target,false)} g${over?` <span style="color:var(--bad)">· 超</span>`:''}`:'未设目标'}</div></div>`;}).join('');
  const intake=Number(summary.intake_kcal), hasEnergy=Number.isFinite(intake)&&intake>0&&values.some(Boolean);
  const segments=hasEnergy?percentages.map((percentage,i)=>`<span style="width:${percentage}%;background:${colors[i]}"></span>`).join(''):'';
  const energy=hasEnergy?`<div class="composition-legend">${names.map((name,i)=>{const amount=values[i]*[4,9,4][i]; return `<div class="composition-legend-item"><div class="composition-legend-top"><span>${name}</span><strong>${percentages[i]}%</strong></div><small aria-label="${name} ${amount} kcal">${format(amount)} kcal</small></div>`;}).join('')}</div>`:'<div class="composition-empty">今日还没有营养素记录</div>';
  return `<section class="card section composition-card"><h2>今日构成</h2><div class="composition-body">${columns}</div><div class="composition-heading"><span>总热量构成</span>${Number.isFinite(intake)&&intake>0?`<strong aria-label="总热量 ${intake} kcal">${format(intake)} kcal</strong>`:''}</div><div class="composition-bar">${segments}</div>${energy}</section>`;
}
async function dayPage() {
  await setPage('day'); loading(); const date=state.date;
  const [data,summary,expData,weightData,targets]=await Promise.all([api(`/api/calendar?month=${date.slice(0,7)}`),api(`/api/day/${date}`),api(`/api/expenditure?from=${date}&to=${date}`),api(`/api/weight?from=${date}&to=${date}`),api('/api/targets')]);
  const day=(data.days||[]).find(d=>d.date===date), ids=day?.meal_ids || [];
  const meals=await Promise.all(ids.map(id=>api(`/api/meals/${encodeURIComponent(id)}`))); if(state.page!=='day'||state.date!==date)return;
  state.targets=targets; state.expenditure=(expData.days||[]).find(d=>d.date===date)||null; state.weight=(weightData.days||[]).find(d=>d.date===date)||null;
  const d=localDate(date), exp=state.expenditure, weight=state.weight, difference=summary.expenditure_kcal==null?null:Number(summary.expenditure_kcal)-Number(summary.intake_kcal||0);
  const groups=Object.entries(slots).map(([key,label])=>{ const list=meals.filter(m=>(m.slot in slots ? m.slot : 'snack')===key); return list.length?`<section class="section"><h2 class="section-title">${label}</h2>${list.map(m=>`<button class="card meal-card" data-meal="${esc(m.id)}">${image(m.thumb_url,'thumb')}<span class="meal-info"><strong>${kcal(m.totals?.kcal ?? m.est_kcal)} kcal</strong><span class="small muted">蛋白 ${protein(m.totals?.protein ?? 0)} · 脂肪 ${protein(m.totals?.fat ?? 0)} · 碳水 ${protein(m.totals?.carb ?? 0)} g</span><small>${localTime(m.eaten_at)}${m.status==='pending'?' · 识别中':m.status==='failed'?' · 识别失败':''}</small></span><span class="muted">›</span></button>`).join('')}</section>`:''; }).join('');
  view.innerHTML=`<div class="stick-sentinel" aria-hidden="true"></div><div class="day-head"><div class="row"><button class="icon-button" data-nav="calendar" aria-label="返回日历">‹</button><h1>${d.getMonth()+1}月${d.getDate()}日</h1></div></div><div class="card section summary-card"><div class="day-summary"><div><span class="small muted">摄入</span><strong>${summary.intake_kcal==null?'—':kcal(summary.intake_kcal)}</strong><small>kcal</small></div><button data-action="expenditure-edit"><span class="small muted">消耗</span><strong>${summary.expenditure_kcal==null?'—':kcal(summary.expenditure_kcal)}</strong>${summary.expenditure_partial?`<small>截至 ${esc(exp?.last_sample_at || '未知')}</small>`:''}<small>${exp?sourceLabel(exp.source)+' · ':''}点此修改</small></button><div><span class="small muted">还能吃</span><strong>${summary.remaining_kcal==null?'—':signed(summary.remaining_kcal)}</strong><small>kcal</small></div></div><p class="sub ${difference==null?'':difference>=0?'balance-good':'balance-bad'}">差额（消耗−摄入） ${difference==null?'—':signed(difference,true)+' kcal'}</p><p class="sub">${summary.target_mode==='deficit'?`动态目标：消耗 −${kcal(targets.deficit_kcal ?? 500)}`:`固定目标 ${kcal(targets.kcal)}`}</p><p class="sub">蛋白 ${protein(day?.protein)} / ${protein(targets.protein_g)} g</p></div>${compositionCard(summary)}<div class="card weight-card"><span>体重 ${weight?`${Number(weight.kg).toFixed(1)} kg · ${sourceLabel(weight.source)}`:'暂无记录'}</span><button class="text-button" data-action="weight-edit">记录</button></div>${groups || '<div class="empty-state"><div class="empty-icon">◌</div><p>今天还没有记录</p><button class="primary" data-action="add-meal">添加这一餐</button><p class="sub" id="drop-hint" hidden>把照片拖到这里</p></div>'}`;
  updateStickyHeads();
  const hint=view.querySelector('#drop-hint'); if(hint) hint.hidden=window.innerWidth<=640;
}
function normalizeItem(i) { const grams=Number(i.grams)||0; return {...i,hasPer100:i.hasPer100 === true,is_oil:!!i.is_oil,grams,baseGrams:grams,baseKcal:Number(i.kcal)||0,baseProtein:Number(i.protein)||0,baseFat:Number(i.fat)||0,baseCarb:Number(i.carb)||0}; }
async function openMeal(id) { await setPage('meal'); loading(); view.classList.add('meal-entry'); setTimeout(()=>view.classList.remove('meal-entry'),260); state.pollCount=0; state.lastMealSig=null; state.meal=null; state.mealId=String(id); state.pendingSince=null; await loadMeal(id); }
async function loadMeal(id) {
  const meal=await api(`/api/meals/${encodeURIComponent(id)}`); if(state.page!=='meal'||state.mealId!==String(id))return;
  clearTimeout(state.poll);
  updateTask(meal); const photos=meal.photos||[], pending=photos.some(p=>p.status==='pending') || (!photos.length && meal.status==='pending');
  const sig=JSON.stringify([meal.status,meal.eaten_at,meal.slot,meal.items,meal.est_kcal,meal.est_protein,meal.photo_url,meal.oil_mode,photos.map(({pending_seconds,processing_seconds,...p})=>p)]);
  if(pending) state.poll=setTimeout(()=>run(()=>loadMeal(id)),1500);
  if(sig===state.lastMealSig)return;
  if(state.lastMealSig===null && state.meal===null){state.touched=false; state.savedThisVisit=false;}
  state.lastMealSig=sig; mealEditVersion++; state.dirty=false; state.meal=meal; state.items=(meal.items||[]).map(normalizeItem);
  renderMeal();
}
function itemValues(i) { const g=Number(i.grams)||0; if(i.hasPer100 && i.per100) return Object.fromEntries(['kcal','protein','fat','carb'].map(k=>[k,(Number(i.per100[k])||0)*g/100])); const scale=i.hasPer100 && i.baseGrams ? g/i.baseGrams : 1; return {kcal:i.baseKcal*scale, protein:i.baseProtein*scale, fat:i.baseFat*scale, carb:i.baseCarb*scale}; }
function itemBadges(i) { if(i.is_oil && state.meal?.oil_mode==='manual') return ' <span class="oil-badge oil-badge-manual">手动</span>'; if(i.rough && !i.manual) return ` <span class="rough-badge">粗估${i.rough_category ? '·' + esc(i.rough_category) : ''}${i.rough_match_name ? '（种子库：' + esc(i.rough_match_name) + '）' : ''}</span>`; if(i.hasPer100===false && !i.rough) return ' <span class="oil-badge oil-badge-manual">手动</span>'; if(i.user_edited && i.hasPer100===true) return ' <span class="edited-badge">已改</span>'; if(i.matched && Number(i.confidence)<0.7) return ' <span class="oil-badge">低置信</span>'; return ''; }
function totals() { return state.items.reduce((sum,i)=>{const v=itemValues(i);sum.kcal+=v.kcal;sum.protein+=v.protein;return sum;},{kcal:0,protein:0}); }
function mealBounds(total) {
  if(state.items.some(i=>i.rough)) return [total*.7,total*1.35];
  if(state.items.length && state.items.every(i=>i.manual && i.food_id==null && i.pantry_id==null && !String(i.name_raw||'').startsWith('__pantry__:'))) return [total,total];
  return [total*.85,total*1.15];
}
function mealSummary(sum) {
  const [low,high]=mealBounds(sum.kcal);
  const savedBounds=state.meal && !state.dirty && state.meal.est_kcal_low===state.meal.est_kcal_high;
  return `${low===high||savedBounds?'':`区间 ${kcal(low)}–${kcal(high)} · `}蛋白 ${protein(sum.protein)} g`;
}
function mealNutrition() {
  const colors=['var(--ok)','var(--warn)','var(--blue)'], names=['蛋白','脂肪','碳水'];
  return `<div class="meal-nutrition"><div class="meal-nutrition-bar">${colors.map(color=>`<span style="width:0%;background:${color}"></span>`).join('')}</div><div class="meal-nutrition-legend">${names.map((name,i)=>`<div><svg class="composition-icon" style="color:${colors[i]}" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path vector-effect="non-scaling-stroke" d="${nutrientPaths[i]}"/></svg><span>${name} 0 g · 0%</span></div>`).join('')}</div><div class="meal-nutrition-empty">这一餐还没有营养素数据</div></div>`;
}
function updateMealNutrition() {
  const root=view.querySelector('.meal-nutrition'); if(!root)return;
  const nutrients=['protein','fat','carb'].map(key=>state.items.reduce((total,i)=>total+(Number(itemValues(i)[key])||0),0)), percentages=energyPercentages(nutrients), has=percentages.some(Boolean), names=['蛋白','脂肪','碳水'];
  root.querySelector('.meal-nutrition-legend').hidden=!has;
  root.querySelector('.meal-nutrition-empty').hidden=has;
  root.querySelectorAll('.meal-nutrition-bar span').forEach((el,i)=>{el.hidden=!has;el.style.width=`${percentages[i]}%`;});
  root.querySelectorAll('.meal-nutrition-legend div > span').forEach((el,i)=>{el.firstChild.nodeValue=`${names[i]} ${protein(nutrients[i])} g · ${percentages[i]}%`;});
}
function refreshOilRow() {
  const idx=state.items.findIndex(i=>i.is_oil), row=view.querySelector('.item[data-oil]');
  if(idx<0) { if(row)row.remove(); return; }
  if(!row) { withFocusGuard(()=>renderMeal(true)); return; }
  const v=itemValues(state.items[idx]), meta=row.querySelector('.item-meta-values'), grams=row.querySelector('[data-grams]');
  meta.firstChild.nodeValue=`${Number((v.kcal||0).toFixed(1))} kcal · 蛋白 ${protein(v.protein)} · 脂肪 ${protein(v.fat)} · 碳水 ${protein(v.carb)} g`;
  if(grams!==document.activeElement)grams.value=state.items[idx].grams;
}
function renderMeal(force=false) {
  if(typingGuard&&!force){mealRenderDeferred=true;return;}
  mealRenderDeferred=false;
  return withFocusGuard(()=>{
  const m=state.meal, photos=m.photos||[], pending=m.status==='pending' && !state.items.length, failed=m.status==='failed' && !state.items.length && !photos.length, unmatched=state.items.filter(i=>i.matched===false && !i.manual && !i.is_oil).length, sum=totals();
  const duplicate=state.items.filter(i=>i.possible_duplicate).length, processing=photos.filter(p=>p.status==='pending').length, recognized=photos.filter(p=>p.role==='recognize');
  let content;
  if(pending) content=`<div class="status-state"><div class="status-icon recognition-icon ${photos.some(p=>p.status==='pending'&&p.processing_at)?'is-running':'is-queued'}"><svg class="recognition-ring" viewBox="0 0 64 64" aria-hidden="true"><circle class="recognition-track" cx="32" cy="32" r="28"/><circle class="recognition-arc" cx="32" cy="32" r="28" pathLength="100"/></svg>${photos.some(p=>p.status==='pending'&&p.processing_at)?`<span id="recognition-elapsed">${seconds(photos.find(p=>p.status==='pending'&&p.processing_at))} 秒</span>`:''}</div><strong>${photos.some(p=>p.status==='pending'&&p.processing_at)?'本地识别中…':'排队中'}</strong><div class="skeleton"></div><div class="skeleton"></div><div class="skeleton"></div></div>`;
  else if(failed) content='<div class="status-state error-state"><div class="status-icon">!</div><strong>识别失败，照片已保留</strong><p class="sub">可以尝试重新识别这张照片</p><button class="secondary" data-action="retry-recognition">重试识别</button></div>';
  else content=`${duplicate?`<div class="warning">有 ${duplicate} 项来自不同照片但名称相同，可能是重复，请自行删除多余的一条</div>`:''}${unmatched?`<div class="warning">${unmatched} 项没匹配到食物库，已按类别粗估，点替换可选择准确食物</div>`:''}<div class="row between"><h2 id="food-details">食物明细</h2><div class="meal-heading-right">${m.oil_mode!=='auto'?'<button class="text-button" data-action="oil-auto">恢复自动</button>':''}<strong class="meal-nutrition-kcal">${kcal(sum.kcal)} kcal</strong></div></div>${mealNutrition()}<div id="items">${state.items.map((i,index)=>{const v=itemValues(i);return `<div class="item" data-item-index="${index}" ${i.is_oil?'data-oil':''}><div class="item-main"><span class="${i.matched===false && !i.manual && !i.is_oil?'unmatched':'muted'}">${i.matched===false && !i.manual && !i.is_oil?'●':''}</span>${i.thumb_url?image(i.thumb_url,'item-thumb','食物照片'):''}<button class="item-name" data-edit="${index}">${esc(i.name_norm || i.name_raw || '选择食物')}</button><input aria-label="克数" type="number" min="0" step="10" value="${esc(i.grams)}" data-grams="${index}"><span class="small muted">g</span>${hidesMethod(i)?'<span class="method-placeholder small muted">—</span>':`<select aria-label="烹饪方法" data-method="${index}">${methods.map(method=>`<option ${i.method===method?'selected':''}>${method}</option>`).join('')}</select>`}<button class="icon-button replace-item" data-action="replace-item" data-index="${index}" aria-label="替换食物" ${i.is_oil?'disabled':''}><svg class="replace-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 8h13M13 4l4 4-4 4M20 16H7M11 20l-4-4 4-4" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg></button><button class="remove" data-remove="${index}" aria-label="删除食物">×</button></div><div class="item-meta"><span class="item-meta-values">${Number((v.kcal||0).toFixed(1))} kcal · 蛋白 ${protein(v.protein)} · 脂肪 ${protein(v.fat)} · 碳水 ${protein(v.carb)} g</span>${itemBadges(i)}</div></div>`;}).join('')}</div><button class="text-button section" data-action="add-food">＋ 添加食物</button>`;
  const [, month, day]=String(m.eaten_at).slice(0,10).split('-');
  view.innerHTML=`<div class="stick-sentinel" aria-hidden="true"></div><div class="meal-head"><div class="row between"><button class="icon-button" data-action="back-day" aria-label="返回当天">‹</button><h2>餐食详情</h2><button class="text-button danger" data-action="delete-ask">删除这一餐</button></div><div class="meal-time"><span>${Number(month)}月${Number(day)}日 · ${esc(localTime(m.eaten_at))}</span><button class="icon-button" data-action="meal-time" aria-label="修改用餐时间">✎</button></div></div><div id="delete-confirm"></div>${m.note?.startsWith("语音转写：")?`<details class="voice-transcript"><summary>语音转写</summary>${esc(m.note.slice(5))}</details>`:""}${photos.length?`<div class="photo-strip">${photos.map((p,i)=>`<div class="photo-tile"><button class="photo-open" data-photo-open="${i}">${image(p.thumb_url||p.photo_url,'photo-thumb')}<span ${p.status==='pending'?`data-pending-photo="${esc(p.id)}"`:``} class="photo-badge ${p.status==='pending'?'photo-warn':p.status==='failed'?'photo-bad':''}">${p.role==='archive'?'仅存档':p.status==='pending'?badgeText(p):p.status==='failed'?'失败':`已识别 ${Number(p.result_count)||0} 项`}</span></button><button class="photo-menu" data-photo-menu="${i}" aria-label="照片操作">⋯</button></div>`).join('')}</div>`:m.photo_url?image(m.photo_url,'meal-photo'):''}<div id="photo-upload-status"></div>${processing?`<p class="sub">识别中 ${recognized.length-processing}/${recognized.length}</p>`:''}<button class="text-button" data-action="meal-photo">＋ 添加照片</button>${content}${!pending&&!failed&&!processing?`<div class="save-bar"><div><strong>${kcal(sum.kcal)} kcal</strong><small>${mealSummary(sum)}</small></div><button class="primary" data-action="save-meal" ${state.savedThisVisit||!(state.touched||state.dirty)?'disabled':''} aria-disabled="${state.savedThisVisit||!(state.touched||state.dirty)}">${state.savedThisVisit||!(state.touched||state.dirty)?'已保存':'保存'}</button></div>`:''}`;
  updateMealNutrition();
  updateStickyHeads();
  updatePhotoUploadUI();
  });
}
function hidesMethod(i) { return i.is_oil === true || i.category === '油/调味'; }
function mealItemsPayload() { return state.items.map(i=>{const v=itemValues(i), item={id:i.id,name_raw:i.name_raw,name_norm:i.name_norm,grams:Number(i.grams)||0,method:hidesMethod(i) ? '其他' : (i.method || '其他'),manual:!!i.manual,user_edited:!!(i.user_edited || i.userModified),rough:!!i.rough,rough_category:i.rough_category,is_oil:!!i.is_oil,confidence:i.confidence,kcal:v.kcal,protein:v.protein,fat:v.fat,carb:v.carb}; if(i.per100_override)item.per100_override=i.per100; if(i.source_photo_id!=null)item.source_photo_id=i.source_photo_id; if(i.food_id!=null)item.food_id=i.food_id; if(i.pantry_id!=null)item.pantry_id=i.pantry_id; return item;}); }
function updateMealTotals() {
  const sum=totals(), heading=view.querySelector('.meal-nutrition-kcal'), bar=view.querySelector('.save-bar');
  if(heading) heading.textContent=`${kcal(sum.kcal)} kcal`;
  if(bar) {
    bar.querySelector('strong').textContent=`${kcal(sum.kcal)} kcal`;
    bar.querySelector('small').textContent=mealSummary(sum);
    const button=bar.querySelector('[data-action="save-meal"]'), showSaved=state.savedThisVisit||!(state.touched||state.dirty); button.textContent=showSaved?'已保存':'保存'; button.disabled=showSaved; button.setAttribute('aria-disabled',String(showSaved));
  }
}
async function commitItems(reason, oilMode) {
  const mealId=state.meal?.id; if(mealId==null)return false;
  state.dirty=true; if(reason!=='button' && reason!=='leave'){state.touched=true; state.savedThisVisit=false;} updateMealTotals();
  oilMode=oilMode || pendingOilMode;
  clearTimeout(methodTimer);
  while(methodSaving) await new Promise(resolve=>setTimeout(resolve,20));
  if(String(state.meal?.id)!==String(mealId))return false;
  methodSaving=true;
  const version=mealEditVersion;
  try {
    const meal=await api(`/api/meals/${encodeURIComponent(mealId)}`,json('PATCH',{items:mealItemsPayload(),...(oilMode?{oil_mode:oilMode}:{})}));
    if(String(state.meal?.id)===String(mealId)) {
      state.meal=meal;
      if(version===mealEditVersion) {
        state.items=(meal.items||[]).map(normalizeItem); state.dirty=false; pendingOilMode=null;
        if(state.page==='meal') { refreshOilRow(); updateMealNutrition(); updateMealTotals(); }
      }
    }
    return version===mealEditVersion;
  } catch(error) {
    state.dirty=true; if(state.page==='meal')updateMealTotals();
    if(error.message!=='请重新登录')showNotice('保存失败，请重试',()=>commitItems(reason,oilMode));
    return false;
  } finally { methodSaving=false; }
}
async function saveMethod(mealId, oilMode, notice) {
  if(state.page!=='meal' || String(state.meal?.id)!==String(mealId))return;
  if(methodSaving){clearTimeout(methodTimer);methodTimer=setTimeout(()=>saveMethod(mealId,oilMode,notice),500);return;}
  if(!['ready','confirmed'].includes(state.meal.status)){showNotice('请先完成识别');return;}
  methodSaving=true;
  const version=mealEditVersion;
  try {
    const meal=await api(`/api/meals/${encodeURIComponent(mealId)}`,json('PATCH',{items:mealItemsPayload(),...(oilMode?{oil_mode:oilMode}:{})}));
    if(state.page==='meal' && String(state.meal?.id)===String(mealId)) withFocusGuard(()=>{
      state.meal=meal;
      if(version===mealEditVersion) {
        state.items=(meal.items||[]).map(normalizeItem);
        refreshOilRow();
        updateMealNutrition();
        state.dirty=false; pendingOilMode=null; updateMealTotals();
      }
      if(notice)showNotice(notice);
    });
  } catch(error) {
    state.dirty=true; updateMealTotals(); if(error.message!=='请重新登录')showNotice('保存失败，请重试',()=>saveMethod(mealId, oilMode, notice));
  } finally { methodSaving=false; }
}
function reportGeometry(tag){
  try{
    const s=document.querySelector('.sheet'), sh=document.querySelector('.sheet-head'),
          sr=document.querySelector('.sheet-search'), sb=document.querySelector('.sheet-body');
    const r=e=>{ if(!e) return null; const b=e.getBoundingClientRect(); return [Math.round(b.top),Math.round(b.bottom),Math.round(b.height)]; };
    const vv=window.visualViewport;
    fetch('/api/debug/geometry',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({
      tag, build: typeof BUILD!=='undefined'?BUILD:null,
      innerHeight: window.innerHeight, scrollY: Math.round(window.scrollY),
      vv: vv? {h:Math.round(vv.height), top:Math.round(vv.offsetTop), scale:+vv.scale.toFixed(2)} : null,
      sheet:r(s), head:r(sh), search:r(sr), body:r(sb),
      bodyScroll: sb? [sb.scrollHeight, sb.clientHeight] : null,
      visual: window.getComputedStyle(document.body).overflow
    })}).catch(()=>{});
  }catch(e){}
}
let lastSheetH='', lastSheetT='', lockedScrollY=null;
overlay.addEventListener('touchmove',event=>{
  if (lockedScrollY===null) return;
  const body=event.target.closest('.sheet-body');
  if (!body || body.scrollHeight<=body.clientHeight) event.preventDefault();
},{passive:false});
function sheetViewportValues() {
  const vv=window.visualViewport;
  const vh=Math.round(Math.min(window.innerHeight,vv ? vv.height : Infinity));
  const top=vv ? Math.max(0,vv.offsetTop) : 0;
  return [vh+'px',top+'px'];
}
function syncSheetViewport() {
  if (overlay.hidden) return;
  const [h,t]=sheetViewportValues();
  const backdrop=overlay.querySelector(':scope > .backdrop');
  if (!backdrop) return;
  if (h!==lastSheetH) { backdrop.style.height=h; lastSheetH=h; }
  if (t!==lastSheetT) { backdrop.style.top=`calc(100px + ${t})`; lastSheetT=t; }
}
let sheetFocusTimers=[], sheetOpenTimers=[];
let sheetPointerFocus=null, sheetFocusFrame=0;
const sheetSyncDelays=[0,50,100,200,300,500,800];
function alignSheetInput(el) {
  if (!el.matches('input,textarea,select')) return null;
  if (el.closest('.sheet-search')) {
    const body=overlay.querySelector('.sheet-body'), vv=window.visualViewport;
    if (body && el.getBoundingClientRect().bottom>(vv ? vv.height : window.innerHeight)-4) body.scrollTop=body.scrollHeight;
    return body;
  }
  const body=el.closest('.sheet-body');
  if (!body) return null;
  const br=body.getBoundingClientRect(), er=el.getBoundingClientRect(), pad=12;
  if (er.top<br.top+pad) body.scrollTop-=br.top+pad-er.top;
  else if (er.bottom>br.bottom-pad) body.scrollTop+=er.bottom-(br.bottom-pad);
  return body;
}
function sheetPointerDown(event) {
  cancelAnimationFrame(sheetFocusFrame);
  const el=event.target, body=alignSheetInput(el);
  sheetPointerFocus=body ? {el,body,top:body.scrollTop} : null;
}
function sheetFocusIn(event) {
  cancelAnimationFrame(sheetFocusFrame);
  keepPageFrozen();
  const el=event.target, body=alignSheetInput(el);
  if (body) {
    const top=sheetPointerFocus?.el===el && sheetPointerFocus.body===body ? sheetPointerFocus.top : body.scrollTop;
    sheetFocusFrame=requestAnimationFrame(()=>{
      if (document.activeElement===el && body.isConnected) body.scrollTop=top;
    });
  }
  sheetPointerFocus=null;
  sheetFocusTimers.forEach(clearTimeout); sheetFocusTimers=[];
  const [h,t]=sheetViewportValues();
  if (document.activeElement?.closest('.sheet') && h===lastSheetH && t===lastSheetT) return;
  syncSheetViewport();
  reportGeometry('sheet-focusin');
  sheetFocusTimers=[0,300].map(delay=>setTimeout(syncSheetViewport,delay));
}
function syncSheetViewportOnce(event) { syncSheetViewport(); reportGeometry(event.type==='resize'?'vv-resize':'vv-scroll'); }
function keepPageFrozen(event) {
  if (overlay.hidden || lockedScrollY===null) return;
  if (Math.abs(window.scrollY-lockedScrollY)>1) window.scrollTo(0,lockedScrollY);
  syncSheetViewport();
  if (event?.currentTarget===window.visualViewport) reportGeometry('vv-scroll');
}
function detachSheetViewport(preserveGeometry=false) {
  const vv=window.visualViewport;
  window.removeEventListener('resize',syncSheetViewport);
  document.removeEventListener('scroll',keepPageFrozen);
  window.removeEventListener('orientationchange',syncSheetViewport);
  sheetOpenTimers.forEach(clearTimeout); sheetOpenTimers=[];
  if (vv) { vv.removeEventListener('resize',syncSheetViewportOnce); vv.removeEventListener('scroll',keepPageFrozen); }
  overlay.removeEventListener('pointerdown',sheetPointerDown); cancelAnimationFrame(sheetFocusFrame); sheetPointerFocus=null;
  overlay.removeEventListener('focusin',sheetFocusIn); sheetFocusTimers.forEach(clearTimeout); sheetFocusTimers=[];
  if (!preserveGeometry) { overlay.style.height=''; overlay.style.transform=''; }
  lastSheetH=''; lastSheetT='';
}
function releaseSheetScroll() {
  const top=lockedScrollY; lockedScrollY=null;
  if (top!==null) window.scrollTo(0,top);
}
let closingSheet=false;
function hideOverlay(cleanup) {
  if (overlay.hidden || closingSheet) return;
  if (voiceSession?.down) voiceRelease({pointerId:voiceSession.id},true);
  closingSheet=true;
  overlay.style.opacity='0';
  overlay.style.pointerEvents='none';
  try {
    if (cleanup) cleanup();
    if (overlay.querySelector('.sheet')) reportGeometry('sheet-close');
    detachSheetViewport(true);
    document.activeElement?.blur();
    overlay.style.transform=''; overlay.style.height='';
    releaseSheetScroll();
  } finally {
    setTimeout(()=>{
      overlay.hidden=true;
      overlay.style.opacity=''; overlay.style.pointerEvents='';
      overlay.innerHTML='';
      closingSheet=false;
    },100);
  }
}
function sheet(html, structured=false) {
  if (closingSheet) return;
  if (lockedScrollY===null) lockedScrollY=window.scrollY;
  detachSheetViewport(); cleanupPantry();
  overlay.innerHTML=`<div class="dialog-veil"></div><div class="backdrop"><div class="sheet${structured?'':' sheet-legacy'}" role="dialog" aria-modal="true"><div class="sheet-handle" aria-hidden="true"></div>${html}</div></div>`;
  overlay.style.opacity='';
  overlay.hidden=false;
  syncSheetViewport();
  reportGeometry('sheet-shown');
  sheetOpenTimers=sheetSyncDelays.map(delay=>setTimeout(()=>{
    if (overlay.hidden) return;
    syncSheetViewport();
  },delay));
  sheetOpenTimers.push(setTimeout(()=>reportGeometry('sheet-shown+400'),400));
  window.addEventListener('resize',syncSheetViewport);
  document.addEventListener('scroll',keepPageFrozen,{passive:true});
  window.addEventListener('orientationchange',syncSheetViewport);
  if (window.visualViewport) { window.visualViewport.addEventListener('resize',syncSheetViewportOnce); window.visualViewport.addEventListener('scroll',keepPageFrozen,{passive:true}); }
  overlay.addEventListener('pointerdown',sheetPointerDown,{passive:true});
  overlay.addEventListener('focusin',sheetFocusIn);
}
function mealTimeSheet() { sheet(`<div class="sheet-head"><h2>修改用餐时间</h2><button class="icon-button" data-action="close-sheet" aria-label="关闭">×</button></div><form id="meal-time-form" class="form-grid section"><label class="field wide">日期<input name="date" type="date" value="${esc(String(state.meal.eaten_at||'').slice(0,10))}" required></label><label class="field wide">时间<input name="time" type="time" value="${esc(localTime(state.meal.eaten_at))}" required></label><button class="primary wide" type="submit">保存</button></form>`); }
function expenditureSheet(mode) {
  const e=state.expenditure, split=mode ? mode==='split' : e?.basal_kcal!=null && e?.active_kcal!=null;
  sheet(`<div class="sheet-head"><h2>记录消耗</h2><button class="icon-button" data-action="close-sheet" aria-label="关闭">×</button></div><div class="segmented"><button data-exp-mode="total" class="${!split?'active':''}">填总数</button><button data-exp-mode="split" class="${split?'active':''}">分静息+活动</button></div><form id="expenditure-form" data-mode="${split?'split':'total'}" class="form-grid">${split?`<label class="field">静息 kcal<input name="basal_kcal" type="number" min="500" max="4000" step="any" value="${esc(e?.basal_kcal ?? '')}" required></label><label class="field">活动 kcal<input name="active_kcal" type="number" min="0" max="5000" step="any" value="${esc(e?.active_kcal ?? '')}" required></label><p class="sub wide" id="exp-total">合计 ${kcal(Number(e?.basal_kcal||0)+Number(e?.active_kcal||0))} kcal</p>`:`<label class="field wide">总消耗 kcal<input name="total_kcal" type="number" min="800" max="8e3" step="any" value="${esc(e?.total_kcal ?? '')}" required></label>`}<button class="primary wide" type="submit">保存</button>${e?'<button type="button" class="text-button danger wide" data-action="expenditure-delete">删除</button>':''}</form>`);
}
function weightSheet() { const w=state.weight; sheet(`<div class="sheet-head"><h2>记录体重</h2><button class="icon-button" data-action="close-sheet" aria-label="关闭">×</button></div><form id="weight-form" class="form-grid section"><label class="field wide">体重 kg<input name="kg" type="number" min="20" max="300" step="0.1" value="${w?esc(Number(w.kg).toFixed(1)):''}" required></label><button class="primary wide" type="submit">保存</button>${w?'<button type="button" class="text-button danger wide" data-action="weight-delete">删除</button>':''}</form>`); }
async function importHealth(file) {
  if(!file || state.importing)return; state.importing=true; const button=view.querySelector('[data-action="health-import"]'); if(button){button.disabled=true;button.textContent='解析中…（大文件约 1 分钟）';}
  try {const body=new FormData();body.append('file',file);const result=await api('/api/expenditure/import',{method:'POST',body}); if(state.page==='settings')await settings(); showNotice(`导入 ${result.days_imported} 天${result.days_kept>0?`，保留 ${result.days_kept} 天更新数据`:``} · 跳过 ${result.days_skipped} 天（手动已存在）· 体重 ${result.weight_days} 天${(result.warnings||[]).filter(w=>!/^保留 \d+ 天已有更新数据$/.test(w)).slice(0,3).map(w=>' · '+w).join('')}`);}
  finally {state.importing=false;const current=view.querySelector('[data-action="health-import"]');if(current){current.disabled=false;current.textContent='导入健康数据';}}
}
function lineChart(dates, lines, unit) {
  const width=480,height=160,left=38,right=12,top=12,bottom=25, values=lines.flatMap(l=>l.values.filter(v=>v!=null).map(Number)).filter(Number.isFinite);
  if(!values.length)return '<p class="sub">暂无数据</p>';
  let min=unit==='kg'?Math.min(...values):0, max=Math.max(...values); if(max===min){min-=1;max+=1;} const pad=(max-min)*.1; max+=pad; if(unit==='kg')min-=pad;
  const first=localDate(dates[0]).getTime(), last=localDate(dates[dates.length-1]).getTime(), x=i=>left+(width-left-right)*(last===first?0:(localDate(dates[i]).getTime()-first)/(last-first)), y=v=>top+(height-top-bottom)*(max-Number(v))/(max-min);
  const paths=lines.map(l=>{let drawing=false;const path=l.values.map((v,i)=>{if(v==null || !Number.isFinite(Number(v))){if(!l.connectNulls)drawing=false;return '';} const cmd=drawing?'L':'M';drawing=true;return `${cmd}${x(i).toFixed(1)},${y(v).toFixed(1)}`;}).join(' ');return `<path d="${path}" fill="none" stroke="${l.color}" stroke-width="2"/>${l.points?l.values.map((v,i)=>v==null?'':`<circle cx="${x(i)}" cy="${y(v)}" r="3" fill="${l.color}"/>`).join(''):''}`;}).join('');
  const labels=dates.map((d,i)=>i===0||i===dates.length-1?`<text x="${x(i)}" y="${height-5}" text-anchor="${i===0?'start':'end'}">${esc(d.slice(5))}</text>`:'').join('');
  return `<svg class="chart" viewBox="0 0 ${width} ${height}" role="img" aria-label="${unit==='kg'?'体重趋势':'消耗与摄入趋势'}"><text x="0" y="${top+5}">${unit==='kg'?max.toFixed(1):kcal(max)}</text><text x="0" y="${height-bottom}">${unit==='kg'?min.toFixed(1):kcal(min)}</text>${paths}${labels}</svg>`;
}
function closeSheet() { hideOverlay(()=>{clearPhotoSelection(); cleanupPantry();}); state.searchSeq++; }
function editItem(index) { const i=state.items[index], v=itemValues(i); sheet(`<div class="sheet-head"><h2>编辑食物</h2><button class="icon-button" data-action="close-sheet" aria-label="关闭">×</button></div><div class="sheet-body compact-body"><form id="item-form" data-index="${index}" class="form-grid section"><label class="field wide">名称<input name="name" value="${esc(i.name_raw || i.name_norm || '')}" required></label>${[['grams','克数',i.grams],['kcal','热量 kcal',v.kcal],['protein','蛋白 g',v.protein],['fat','脂肪 g',v.fat],['carb','碳水 g',v.carb]].map(([n,l,value])=>`<label class="field">${l}<input name="${n}" type="number" min="0" step="any" value="${esc(value)}" required></label>`).join('')}<p class="small muted wide">${i.hasPer100?'营养按食物库每 100 克数据换算':'手填营养为固定值，克数变化不会改变热量'}</p></form></div><button class="primary sheet-save" type="submit" form="item-form">保存</button>`, true); }
function foodSheet(replace=null) { state.replace=replace; sheet(`<div class="sheet-head"><h2>${replace===null?'添加食物':'替换食物'}</h2><button class="icon-button" data-action="close-sheet" aria-label="关闭">×</button></div><div class="sheet-body"><div id="food-results" class="muted small">输入名称搜索食物库</div><button class="text-button" data-action="create-food">没找到？自建食物</button></div><div class="sheet-search"><input class="search" id="food-search" placeholder="搜索食物" autocomplete="off"></div>`, true); overlay.querySelector('#food-search')?.focus({preventScroll:true}); }
async function foodSourceSheet() {
  const data=await api('/api/pantry?limit=100'); if(state.page!=='meal')return;
  const n=(data.items||[]).length;
  sheet(`<div class="source-sheet"><div class="sheet-head"><h2>添加食物</h2><button class="icon-button" data-action="close-sheet" aria-label="关闭">×</button></div><div class="source-cards"><button class="source-card" data-action="food-library"><span class="source-icon">🔍</span><span><strong>搜索食物库</strong><small>公共成分表 · 按 100 g 换算</small></span></button><button class="source-card" data-action="meal-pantry" ${n?'':'disabled'}><span class="source-icon">📦</span><span><strong>从储藏库选择</strong><small>${n?`你自己存的 ${n} 条`:'储藏库还是空的，去设置页添加'}</small></span></button></div><button class="text-button source-custom" data-action="meal-custom">＋ 自建食物（只记这一次）</button></div>`);
}
async function replaceSourceSheet() {
  const mealId=state.meal?.id, index=state.replace, data=await api('/api/pantry?limit=100');
  if(state.page!=='meal'||state.meal?.id!==mealId||state.replace!==index)return;
  const n=(data.items||[]).length;
  sheet(`<div class="source-sheet"><div class="sheet-head"><h2>替换食物</h2><button class="icon-button" data-action="close-sheet" aria-label="关闭">×</button></div><div class="source-cards"><button class="source-card" data-action="replace-food"><span class="source-icon">🔍</span><span><strong>食物库</strong><small>公共成分表 · 按 100 g 换算</small></span></button><button class="source-card" data-action="replace-pantry" ${n?'':'disabled'}><span class="source-icon">📦</span><span><strong>储藏库</strong><small>${n?`你自己存的 ${n} 条`:'储藏库还是空的'}</small></span></button></div></div>`);
}
function replacePickSheet(source) {
  state.searchSeq++; state.pantrySeq++;
  const food=source==='food';
  sheet(`<div class="sheet-head"><button class="icon-button" data-action="replace-back" aria-label="返回">‹</button><h2>替换为${food?'食物库':'储藏库'}的</h2><button class="icon-button" data-action="close-sheet" aria-label="关闭">×</button></div><div class="sheet-body"><div id="${food?'food-results':'meal-pantry-results'}" class="${food?'muted small':'meal-pantry-results'}">${food?'输入名称搜索食物库':''}</div></div><div class="sheet-search"><input class="search" id="${food?'food-search':'meal-pantry-search'}" placeholder="搜索${food?'食物库':'储藏库'}" autocomplete="off"></div>`,true);
  overlay.querySelector('.search')?.focus({preventScroll:true});
  if(!food)run(()=>searchMealPantry('',++state.pantrySeq));
}
async function replaceChoose(f, source) {
  if(state.replace===null || !state.items[state.replace])return;
  if(source==='food') return chooseFood(f);
  return chooseMealPantry(f);
}
function mealPantrySheet() {
  sheet(`<div class="sheet-head"><h2>从储藏库选择</h2><button class="icon-button" data-action="close-sheet" aria-label="关闭">×</button></div><div class="sheet-body"><div id="meal-pantry-results" class="meal-pantry-results"></div></div><div class="sheet-search"><input class="search" id="meal-pantry-search" placeholder="搜索储藏库" autocomplete="off"></div>`, true);
  overlay.querySelector('#meal-pantry-search')?.focus({preventScroll:true});
  run(()=>searchMealPantry('',++state.pantrySeq));
}
async function searchMealPantry(q,seq) {
  const data=await api(`/api/pantry?q=${encodeURIComponent(q)}&limit=100`), results=overlay.querySelector('#meal-pantry-results');
  if(seq!==state.pantrySeq||overlay.hidden||!results)return;
  results.items=data.items||[]; results.innerHTML=pantryRows(results.items,true)||'<span class="muted small">没有找到食物</span>';
}
function isOilFood(f) { return f.category === '油/调味' && (/油$/.test(f.name) || ['花生油','菜籽油','橄榄油','玉米油','大豆油','葵花籽油','猪油','黄油','香油','芝麻油'].includes(f.name)); }
async function chooseMealPantry(f) {
  const old=state.replace===null?null:state.items[state.replace], grams=old ? Number(old.grams)||0 : Number(f.default_g)||100, item={hasPer100:true,per100:Object.fromEntries(['kcal','protein','fat','carb'].map(k=>[k,Number(f[k+'100'])||0])),pantry_id:f.id,name_raw:f.name,name_norm:f.name,category:f.category || '',grams,method:old?.method || '其他',source_photo_id:old?.source_photo_id,user_edited:!!old,manual:false,confidence:1,thumb_url:f.photo_key?'/api/media/'+encodeURIComponent(f.photo_key):''};
  for(const key of ['kcal','protein','fat','carb'])item[key]=(Number(f[key+'100'])||0)*grams/100;
  if(state.page!=='meal') { const meal=await api('/api/meals/quick',json('POST',{items:[{pantry_id:f.id,grams}]})); hideOverlay(); await openMeal(meal.id); return; }
  const oil=f.category==='油/调味' && /油$/.test(f.name); item.is_oil=oil;
  mealEditVersion++; if(state.replace===null)state.items.push(normalizeItem(item));else state.items[state.replace]=normalizeItem(item); if(oil)state.items=state.items.filter(i=>!i.is_oil || i===state.items[state.replace===null?state.items.length-1:state.replace]); state.dirty=true; hideOverlay(); renderMeal(); await commitItems('pantry',oil?'manual':undefined);
}
async function searchFoods(q, seq) { const data=await api(`/api/foods/search?q=${encodeURIComponent(q)}&limit=20`); if(seq!==state.searchSeq||overlay.hidden||!overlay.querySelector('#food-results'))return; const results=overlay.querySelector('#food-results'); results.innerHTML=(data.items||[]).map((f,i)=>`<button class="food-result" data-food-index="${i}"><strong>${esc(f.name)}</strong><small>${esc(f.category || '未分类')} · ${kcal(f.kcal100)} kcal/100g · 默认 ${kcal(f.default_g)} g<br>按 100 g 数据换算</small></button>`).join('') || '没有找到食物'; results.foods=data.items||[]; }
async function chooseFood(f) { if(state.page!=='meal') { const meal=await api('/api/meals/quick',json('POST',{items:[{food_id:f.id,grams:Number(f.default_g)||100}]})); await openMeal(meal.id); return; } if(f.fat100==null || f.carb100==null) f={...f,...await api(`/api/foods/${encodeURIComponent(f.id)}/nutrition`)}; const old=state.replace===null?null:state.items[state.replace], grams=old ? Number(old.grams)||0 : Number(f.default_g)||100; const item=normalizeItem({hasPer100:true,per100:Object.fromEntries(['kcal','protein','fat','carb'].map(k=>[k,Number(f[k+'100'])||0])),name_raw:f.name,name_norm:f.name,food_id:f.id,category:f.category || '',grams,method:old?.method || '其他',source_photo_id:old?.source_photo_id,user_edited:!!old,kcal:(Number(f.kcal100)||0)*grams/100,protein:(Number(f.protein100)||0)*grams/100,fat:(Number(f.fat100)||0)*grams/100,carb:(Number(f.carb100)||0)*grams/100,confidence:1,manual:false,rough:false,matched:true,is_oil:isOilFood(f)}); mealEditVersion++; if(state.replace===null)state.items.push(item);else state.items[state.replace]=item; if(item.is_oil)state.items=state.items.filter(i=>!i.is_oil || i===item); state.dirty=true; hideOverlay(); renderMeal(); await commitItems('food',item.is_oil?'manual':undefined); }
function createFoodForm() { sheet(`<div class="sheet-head"><h2>自建食物</h2><button class="icon-button" data-action="close-sheet" aria-label="关闭">×</button></div><div class="sheet-body"><form id="food-form" class="form-grid section"><label class="field wide">名称<input name="name" required></label><label class="field wide">分类<input name="category" required></label>${[['kcal100','热量 kcal / 100g'],['protein100','蛋白 g / 100g'],['fat100','脂肪 g / 100g'],['carb100','碳水 g / 100g']].map(([n,l])=>`<label class="field">${l}<input name="${n}" type="number" min="0" step="any" required></label>`).join('')}</form></div><button class="primary sheet-save" type="submit" form="food-form">保存并加入</button>`, true); }
async function stats() {
  await setPage('stats'); loading(); const period=state.period, end=new Date(), start=new Date(end.getFullYear(),end.getMonth(),end.getDate()-(period-1)); const data=await api(`/api/stats?from=${dateKey(start)}&to=${dateKey(end)}`); if(state.page!=='stats'||state.period!==period)return;
  const series=data.series||[], width=480,height=160, left=32,right=8,top=12,bottom=25, max=Math.max(1,Number(data.target_kcal)||0,...series.map(d=>Number(d.kcal)||0))*1.1, plotH=height-top-bottom, plotW=width-left-right, step=plotW/Math.max(1,series.length), y=n=>top+plotH-(Number(n)||0)/max*plotH;
  const bars=series.map((d,i)=>d.kcal==null?'':`<rect x="${left+i*step+step*.15}" y="${y(d.kcal)}" width="${Math.max(1,step*.7)}" height="${Math.max(0,top+plotH-y(d.kcal))}" rx="2" fill="var(--accent)"/>`).join(''); const labels=series.map((d,i)=>i===0||i===series.length-1|| (series.length<=30 && i%Math.ceil(series.length/5)===0)?`<text x="${left+i*step}" y="${height-5}">${esc(d.date.slice(5))}</text>`:'').join('');
  const macro=data.macro_ratio||{}, values=['protein','fat','carb'].map(k=>Math.max(0,Number(macro[k])||0)), total=values.reduce((a,b)=>a+b,0), colors=['var(--accent)','var(--warn)','var(--blue)'], names=['蛋白','脂肪','碳水'];
  const slotData=data.avg_by_slot||{}, slotMax=Math.max(1,...Object.keys(slots).map(k=>Number(slotData[k]?.kcal)||0));
  const comparisonData=(data.comparison_series||[]).slice().sort((a,b)=>a.date.localeCompare(b.date)), dates=comparisonData.map(d=>d.date);
  const weights=(data.weight_series||[]).filter(d=>d.kg!=null).slice().sort((a,b)=>a.date.localeCompare(b.date));
  const comparison=lineChart(dates,[{values:comparisonData.map(d=>d.intake),color:'var(--accent)',points:true},{values:comparisonData.map(d=>d.expenditure),color:'var(--muted)',points:true,connectNulls:true}],'kcal');
  const weightChart=weights.length<2?'<p class="sub">数据不足，导入 Apple 健康后再看</p>':lineChart(weights.map(d=>d.date),[{values:weights.map(d=>d.kg),color:'var(--accent)',points:true}],'kg');
  const effectiveDays=Number(data.effective_days ?? data.logged_days ?? 0), daysWithExpenditure=Number(data.days_with_expenditure ?? 0), noExpenditure=effectiveDays>0 && daysWithExpenditure===0;
  const metricCard=(label,value,unit)=>{const noValue=noExpenditure&&['日均消耗','日均差额','累计赤字'].includes(label); const formatted=noValue?'—':value==null?'—':label==='蛋白均值'?protein(value):label==='日均差额'?signed(value):label==='累计赤字'?signed(value,true):kcal(value); const sub=noValue?'这段时间没有消耗数据':['日均摄入','日均消耗','日均差额'].includes(label)?`按 ${label==='日均摄入'?effectiveDays:daysWithExpenditure} 个有记录的日子`:''; return `<div class="card metric"><span class="small muted">${label}</span><strong>${formatted} <span class="small">${unit}</span></strong>${sub?`<span class="small muted">${sub}</span>`:''}</div>`;};
  const metrics=`<div class="metrics">${[['日均摄入',data.avg_kcal,'kcal'],['日均消耗',data.avg_expenditure,'kcal'],['日均差额',data.avg_delta,'kcal'],['累计赤字',data.cumulative_deficit,'kcal'],['记录天数',data.logged_days,'天'],['蛋白均值',data.avg_protein,'g']].map(row=>metricCard(...row)).join('')}</div>`;
  const dietStats=effectiveDays===0?'<section class="card section stats-empty empty-state"><div class="empty-icon" aria-hidden="true">◌</div><p>还没有饮食记录</p><p class="sub">记下第一餐后，这里会出现日均摄入、消耗与差额</p><button class="primary" data-action="add-meal">记一餐</button></section>':`${metrics}<section class="card section"><h2>每日热量</h2><p class="sub">虚线为每日目标 · kcal</p><svg class="chart" viewBox="0 0 ${width} ${height}" role="img" aria-label="每日热量柱状图"><line x1="${left}" x2="${width-right}" y1="${y(data.target_kcal)}" y2="${y(data.target_kcal)}" stroke="var(--warn)" stroke-dasharray="4 4"/><text x="0" y="${y(data.target_kcal)+3}">${kcal(data.target_kcal)}</text>${bars}${labels}</svg></section><section class="card section"><h2>消耗 vs 摄入</h2><p class="sub">摄入 · 消耗</p><div class="chart-legend"><span><i class="dot" style="color:var(--accent)"></i>摄入</span><span><i class="dot" style="color:var(--muted)"></i>消耗</span></div>${comparison}</section><section class="card section"><h2>营养素供能占比</h2><div class="macro-bar">${values.map((v,i)=>`<span style="width:${total?v/total*100:0}%;background:${colors[i]}"></span>`).join('')}</div><div class="macro-legend">${values.map((v,i)=>`<span><i class="dot" style="color:${colors[i]}"></i>${names[i]} ${total?Math.round(v/total*100):0}%</span>`).join('')}</div></section><section class="card section"><h2>餐段分布</h2>${Object.entries(slots).map(([key,label])=>`<div class="slot-row"><span>${label}</span><div class="slot-track"><span style="width:${(Number(slotData[key]?.kcal)||0)/slotMax*100}%"></span></div><span class="muted">${kcal(slotData[key]?.kcal)} kcal</span></div>`).join('')}</section>`;
  const weightSection=`<section class="card section"><h2>体重趋势</h2><p class="sub">区间变化 ${data.weight_change==null?'—':`${Number(data.weight_change)<0?'−':Number(data.weight_change)>0?'+':''}${Math.abs(Number(data.weight_change)).toFixed(1)} kg`}</p>${weightChart}</section>`;
  view.innerHTML=`<h1>统计</h1><div class="segmented">${[7,30,90].map(n=>`<button data-period="${n}" class="${period===n?'active':''}">${n} 天</button>`).join('')}</div>${dietStats}${weightSection}`;
}
function backupSize(size) { return size>=1048576 ? `${(size/1048576).toFixed(1)} MB` : `${(size/1024).toFixed(1)} KB`; }
async function settings() {
  await setPage('settings'); loading(); const [targets,health,imports,backups]=await Promise.all([api('/api/targets'),api('/healthz'),api('/api/imports?limit=10'),api('/api/backup')]); if(state.page!=='settings')return; state.targets=targets;
  view.innerHTML=`<h1>设置</h1><section class="card section"><h2>外观</h2><div class="segmented" role="group" aria-label="主题">${[['light','亮色'],['dark','暗色'],['system','跟随系统']].map(([value,label])=>`<button type="button" data-theme-set="${value}" class="${theme===value?'active':''}" aria-pressed="${theme===value}">${label}</button>`).join('')}</div></section><section class="card section"><h2>每日目标</h2><form id="targets-form" class="form-grid section">${[['kcal','热量 kcal'],['protein_g','蛋白 g'],['carb_g','碳水 g'],['fat_g','脂肪 g']].map(([n,l])=>`<label class="field">${l}<input name="${n}" type="number" min="0" step="any" value="${esc(n!=='kcal' && Number(targets[n])<=0 ? '' : targets[n] ?? '')}" ${n==='kcal'?'required':'placeholder="留空 = 不设目标"'}></label>`).join('')}<label class="field wide">赤字目标 kcal<input name="deficit_kcal" type="number" min="200" max="1500" step="1" value="${esc(targets.deficit_kcal ?? 500)}" required></label><p class="small muted wide">有消耗数据时，今天还能吃 = 消耗 − 赤字目标 − 已摄入</p><button class="primary wide" type="submit">保存目标</button></form></section><section class="card section"><h2>Apple 健康</h2><p class="sub">文件只在本机解析，解析后立即删除。</p><button class="primary health-import" data-action="health-import" ${state.importing?'disabled':''}>${state.importing?'解析中…（大文件约 1 分钟）':'导入健康数据'}</button><h3>最近导入</h3><div class="import-list">${(imports.items||[]).slice(0,5).map(i=>`<div class="import-row"><strong>${esc(i.filename)}</strong><small>${esc(i.imported_at)} · 导入 ${Number(i.days_imported)||0} 天 / 跳过 ${Number(i.days_skipped)||0} 天</small></div>`).join('') || '<p class="sub">还没有导入过</p>'}</div></section><section class="card section"><button class="setting-link list-row pantry-setting" data-action="pantry">储藏库 <span class="muted">管理 ›</span></button></section><section class="card section"><h2>数据备份</h2><h3 class="section">备份记录</h3><div class="backup-list">${(backups.items||[]).map((b,i)=>`<div class="backup-row"><div><strong>${esc(b.created_at.slice(0,16).replace('T',' '))}</strong><small>${backupSize(b.size)} · ${Number(b.counts.meals)||0}餐/${Number(b.counts.photos)||0}图</small></div><a class="text-button" href="/api/backup/${encodeURIComponent(b.id)}/download" download>下载</a><button class="text-button danger" data-backup-ask="${i}">删除</button><div id="backup-confirm-${i}" class="backup-confirm"></div></div>`).join('')||'<p class="sub">还没有备份</p>'}</div><div class="row section"><button class="primary" data-action="backup-create">立即备份</button><button class="secondary" data-action="backup-import">导入备份包</button></div></section><section class="card section stack"><h2>本地服务</h2><div class="row between"><span>识别模型</span><span class="muted">${esc(health.model || '未知')}</span></div><div class="row between"><span>容器状态</span><span class="muted">${health.ok?'正常':'异常'}</span></div></section><p class="sub section">版本 v2.2 · build ${BUILD} · 照片只存本机</p>`;
  state.backups=backups.items || [];
  setupImportControls(imports.items || []);
}

function setupImportControls(items) {
  if (!items.length) return;
  const heading = view.querySelector('h3');
  const list = view.querySelector('.import-list');
  if (!heading || !list) return;
  const row = document.createElement('div');
  row.className = 'row between import-heading';
  heading.parentNode.insertBefore(row, heading);
  row.append(heading);
  row.insertAdjacentHTML('beforeend', '<button class="text-button muted" data-action="clear-imports">清除记录</button>');
  const confirm = document.createElement('div');
  confirm.id = 'imports-confirm';
  row.parentNode.insertBefore(confirm, list);
}


function pantryRows(items, selector=false) {
  return items.map((item,index)=>`<div class="pantry-row list-row">${item.photo_key?(selector?image('/api/media/'+String(item.photo_key).replace(/^\/+/,''),'pantry-thumb','食物照片'):`<button class="pantry-photo-button" data-pantry-photo="${index}" aria-label="查看 ${esc(item.name)} 的照片">${image('/api/media/'+String(item.photo_key).replace(/^\/+/,''),'pantry-thumb','食物照片').replace('<img ',`<img data-pantry-photo="${index}" `)}</button>`):selector?'':`<button class="pantry-photo-add" data-action="pantry-photo-add" data-index="${index}" aria-label="加照片">＋</button>`}<button class="pantry-main" data-pantry-${selector?'choose':'edit'}="${index}"><strong>${esc(item.name)}</strong><small>每 100g ${kcal(item.kcal100)} kcal · 蛋白 ${protein(item.protein100)} · 脂肪 ${protein(item.fat100)} · 碳水 ${protein(item.carb100)} g</small></button>${item.serving_label?`<span class="pantry-serving">${esc(item.serving_label)}</span>`:''}${selector?'':`<button class="remove" data-pantry-delete="${index}" aria-label="删除 ${esc(item.name)}">×</button>`}</div><div id="pantry-confirm-${index}"></div>`).join('');
}
function pickPantryPhoto(item) {
  if(!item)return;
  pickImage(file=>run(async()=>{const body=new FormData(); body.append('photo',file); await api(`/api/pantry/${encodeURIComponent(item.id)}/photo`,{method:'POST',body}); if(!overlay.hidden)hideOverlay(); if(state.page==='pantry')await searchPantry(view.querySelector('#pantry-search')?.value.trim()||'',++state.pantrySeq,false); showNotice('照片已保存');}),'pantry-photo-input');
}
async function pantryPage() {
  await setPage('pantry'); view.innerHTML=`<div class="stick-sentinel" aria-hidden="true"></div><div class="pantry-sticky"><div class="row between"><button class="icon-button" data-nav="settings" aria-label="返回设置">‹</button><h1>储藏库</h1><button class="icon-button" data-action="pantry-new" aria-label="新增">＋</button></div><input class="search" id="pantry-search" placeholder="搜索储藏库" autocomplete="off"></div><div id="pantry-list" class="muted">加载中…</div>`;
  updateStickyHeads();
  await searchPantry('',++state.pantrySeq,false);
}
async function searchPantry(q, seq, selector) {
  const data=await api(`/api/pantry?q=${encodeURIComponent(q)}&limit=50`);
  const container=selector?overlay.querySelector('#pantry-results'):view.querySelector('#pantry-list');
  if(seq!==state.pantrySeq||!container||(selector&&overlay.hidden)||(!selector&&state.page!=='pantry'))return;
  state.pantryItems=data.items||[];
  container.innerHTML=pantryRows(state.pantryItems,selector) || (q?'没有找到食物':selector?'还没有储藏的食物':'<div class="empty-state"><p>还没有储藏的食物</p><button class="primary" data-action="pantry-new">新增</button></div>');
}
const customNutrients=['kcal100','protein100','fat100','carb100'];
async function searchCustomFoods(q, seq, form) {
  const data=await api(`/api/foods/search?q=${encodeURIComponent(q)}&limit=20`);
  if(seq!==state.searchSeq||overlay.hidden||overlay.querySelector('#pantry-form')!==form)return;
  const results=overlay.querySelector('#custom-food-results'); results.foods=data.items||[];
  results.innerHTML=results.foods.map((f,i)=>`<button type="button" class="food-result" data-custom-food-index="${i}"><strong>${esc(f.name)}</strong><small>${kcal(f.kcal100)} kcal/100g</small></button>`).join('')||'没有找到食物';
}
function updateCustomPreview(form, updateFields=false) {
  const preview=form.querySelector('#custom-food-preview'), grams=Number(form.elements.default_g.value);
  if(!form.seedBasis||form.dataset.mode!=='serving'||!(grams>0)) {preview.textContent='';return;}
  if(updateFields) customNutrients.forEach(k=>{form.elements[k].value=form.seedBasis[k]===null?'':String(Number((form.seedBasis[k]*grams/100).toFixed(6)));});
  const energy=form.seedBasis.kcal100, protein=form.seedBasis.protein100||0;
  preview.textContent=energy===null?'':`≈ ${Math.round(grams*energy/100)} kcal · 蛋白 ${(Math.round(grams*protein/10)/10).toFixed(1)} g`;
}
async function selectCustomFood(food, form) {
  const seq=++state.searchSeq, nutrition=await api(`/api/foods/${encodeURIComponent(food.id)}/nutrition`);
  if(seq!==state.searchSeq||overlay.hidden||overlay.querySelector('#pantry-form')!==form)return;
  const f={...food,...nutrition}, grams=Number(f.default_g)||100;
  form.elements.default_g.value=grams;
  if(form.dataset.mode!=='serving') form.querySelector('[data-action="custom-mode"]').click();
  form.elements.name.value=f.name; form.elements.category.value=f.category||'';
  form.seedBasis=Object.fromEntries(customNutrients.map(k=>[k,Number(f[k])||0]));
  form.elements.fiber100.value=''; form.querySelector('#custom-food-source').textContent=`来自食物库：${f.name}`;
  overlay.querySelector('#custom-food-search').value=f.name; overlay.querySelector('#custom-food-results').innerHTML=''; ++state.searchSeq;
  updateCustomPreview(form,true);
}
function pantryForm(item=null, custom=false) {
  if(custom) {
    sheet(`<div class="sheet-head"><h2>自定义食物</h2><button class="icon-button" data-action="close-sheet" aria-label="关闭">×</button></div><div class="sheet-body"><div id="custom-food-results" class="muted small"></div><div id="label-preview"></div><button class="secondary section" data-action="custom-photo">＋ 加一张照片（可选）</button><form id="pantry-form" data-custom="true" data-mode="serving" class="form-grid section"><label class="field wide">名称<input name="name" required></label><label class="field wide">分类<input name="category"></label><div id="custom-food-source" class="wide muted small"></div><button type="button" class="text-button wide" data-action="custom-mode">按每 100 g 填</button>${[['kcal100','这一份多少 kcal'],['protein100','这一份蛋白 g'],['fat100','这一份脂肪 g'],['carb100','这一份碳水 g'],['fiber100','这一份膳食纤维 g'],['default_g','份量克数']].map(([n,l])=>`<label class="field"><span data-label="${n}">${l}</span><input name="${n}" type="number" min="${n==='default_g'?'1':n==='kcal100'?'0.000001':'0'}" ${n==='default_g'?'max="2000"':''} step="any" value="${n==='default_g'?100:''}" ${n==='kcal100'||n==='default_g'?'required':''}></label>`).join('')}<div id="custom-food-preview" class="wide muted small" aria-live="polite"></div><label class="field wide">份量描述<input name="serving_label" placeholder="如 1 瓶 500 ml"></label></form></div><button class="primary sheet-save" type="submit" form="pantry-form">保存并加入</button><div class="sheet-search"><input class="search" id="custom-food-search" placeholder="从种子库搜索，可直接带出营养（可跳过）" autocomplete="off"></div>`, true);
    overlay.querySelector('#custom-food-search')?.focus({preventScroll:true});
    return;
  }
  sheet(`<div class="sheet-head"><h2>${item?'编辑食物':'新增食物'}</h2><button class="icon-button" data-action="close-sheet" aria-label="关闭">×</button></div><div id="label-preview"></div><button class="secondary section" data-action="label-photo" aria-label="拍营养成分表">拍营养成分表</button><button class="secondary section" data-action="pantry-product-form">加产品照片</button><div id="product-message" class="small muted"></div><div id="label-message"></div><form id="pantry-form" data-id="${item?esc(item.id):''}" class="form-grid section"><label class="field wide">名称<input name="name" value="${esc(item?.name||'')}" required></label><label class="field wide">分类<input name="category" value="${esc(item?.category||'')}"></label>${[['kcal100','热量 kcal / 100g'],['protein100','蛋白 g / 100g'],['fat100','脂肪 g / 100g'],['carb100','碳水 g / 100g'],['fiber100','膳食纤维 g / 100g'],['default_g','每份克数']].map(([n,l])=>`<label class="field">${l}<input name="${n}" type="number" min="${n==='default_g'?'0.001':'0'}" step="any" value="${esc(item?.[n]??(n==='default_g'?100:n==='kcal100'?'':0))}" ${n==='kcal100'||n==='default_g'?'required':''}></label>`).join('')}<label class="field wide">份量描述<input name="serving_label" placeholder="如 1 瓶 500 ml" value="${esc(item?.serving_label||'')}"></label><button class="primary wide" type="submit">保存</button></form>`);
}
function pantryPicker(preserve=false) {
  if(!preserve) state.pantrySelected=[];
  sheet(`<div class="sheet-head"><h2>从储藏库添加</h2><button class="icon-button" data-action="close-sheet" aria-label="关闭">×</button></div><input class="search" id="pantry-picker-search" placeholder="搜索储藏库" autocomplete="off"><div id="pantry-results" class="pantry-results muted">加载中…</div><div id="pantry-selected"></div><div class="pantry-total"><strong id="pantry-total"></strong><button class="primary" data-action="pantry-submit" disabled></button></div>`);
  renderPantrySelected(); run(()=>searchPantry('',++state.pantrySeq,true));
}
function renderPantrySelected() {
  const selected=overlay.querySelector('#pantry-selected'); if(!selected)return;
  selected.innerHTML=state.pantrySelected.length?`<h3 class="section">待添加清单</h3>${state.pantrySelected.map((i,index)=>`<div class="pantry-selected-row"><strong>${esc(i.name)}</strong><input aria-label="${esc(i.name)} 克数" type="number" min="0.001" step="any" value="${esc(i.grams)}" data-pantry-grams="${index}"><span>g</span><button class="remove" data-pantry-unselect="${index}" aria-label="移除 ${esc(i.name)}">×</button></div>`).join('')}`:'';
  updatePantryTotal();
}
function updatePantryTotal() {
  const total=state.pantrySelected.reduce((sum,i)=>sum+(Number(i.grams)||0)*(Number(i.kcal100)||0)/100,0), button=overlay.querySelector('[data-action="pantry-submit"]');
  overlay.querySelector('#pantry-total').textContent=`合计 ${kcal(total)} kcal`;
  button.textContent=`添加 ${state.pantrySelected.length} 项到这一餐`;
  button.disabled=!state.pantrySelected.length||state.pantrySelected.some(i=>!Number.isFinite(Number(i.grams))||Number(i.grams)<=0);
}
function cleanupPantry() {
  const crop=overlay.querySelector('.crop-backdrop');
  if(crop?.cleanup) crop.cleanup();
  const form=overlay.querySelector('#pantry-form');
  if(form?.previewUrl) { URL.revokeObjectURL(form.previewUrl); form.previewUrl=null; }
}
async function customPhoto(file) {
  const form=overlay.querySelector('#pantry-form'); if(!file||!form)return;
  const submit=Array.from(form.elements).find(el=>el.type==='submit'); submit.disabled=true;
  let source;
  try {
    try {source=await createImageBitmap(file,{imageOrientation:'from-image'});}
    catch {const url=URL.createObjectURL(file); try {source=await new Promise((resolve,reject)=>{const img=new Image();img.onload=()=>resolve(img);img.onerror=reject;img.src=url;});} finally {URL.revokeObjectURL(url);}}
    const w=source.width||source.naturalWidth,h=source.height||source.naturalHeight,scale=Math.min(1,1024/Math.max(w,h)),canvas=document.createElement('canvas');
    canvas.width=Math.max(1,Math.round(w*scale));canvas.height=Math.max(1,Math.round(h*scale));canvas.getContext('2d').drawImage(source,0,0,canvas.width,canvas.height);
    const blob=await new Promise((resolve,reject)=>canvas.toBlob(b=>b?resolve(b):reject(new Error('导出失败')),'image/jpeg',0.9));
    if(!form.isConnected||overlay.hidden)return;
    if(form.previewUrl)URL.revokeObjectURL(form.previewUrl);form.cropBlob=blob;form.previewUrl=URL.createObjectURL(blob);
    overlay.querySelector('#label-preview').innerHTML=`<div class="label-preview"><img class="label-preview-img" src="${form.previewUrl}" alt="食物照片"><span class="small muted">已选择照片</span></div>`;
  } catch {showNotice('无法读取照片，请重试');} finally {source?.close?.(); if(form.isConnected)submit.disabled=false;}
}
async function openLabelCrop(file, form) {
  if(!file||!form || !form.isConnected)return;
  let source;
  try {
    try { source=await createImageBitmap(file,{imageOrientation:'from-image'}); }
    catch(error) {
      const url=URL.createObjectURL(file);
      try { source=await new Promise((resolve,reject)=>{const img=new Image(); img.onload=()=>resolve(img); img.onerror=reject; img.src=url;}); }
      finally { URL.revokeObjectURL(url); }
    }
    if(!form.isConnected || overlay.hidden) { source.close?.(); return; }
    overlay.querySelector('.crop-backdrop')?.cleanup();
    const layer=document.createElement('div'); layer.className='backdrop crop-backdrop';
    layer.innerHTML=`<div class="sheet crop-sheet" role="dialog" aria-modal="true" aria-label="框出营养成分表"><div class="sheet-head crop-head"><button class="text-button" data-crop="retake" aria-label="重拍">‹ 重拍</button><h2>框出营养成分表</h2><button class="text-button" data-crop="done" aria-label="完成裁剪">完成</button></div><div class="crop-image-wrap"><div class="crop-stage"><img class="crop-image" alt="待裁剪的营养成分表"><div class="crop-box" aria-label="裁剪区域"><span class="crop-handle nw" data-corner="nw"></span><span class="crop-handle ne" data-corner="ne"></span><span class="crop-handle sw" data-corner="sw"></span><span class="crop-handle se" data-corner="se"></span></div></div></div><div class="crop-controls"><button class="secondary" data-crop="all" aria-label="全选图片">全选</button><button class="secondary" data-crop="rotate" aria-label="旋转 90 度">旋转 90°</button><button class="secondary" data-crop="reset" aria-label="重置裁剪">重置</button><button class="secondary" data-crop="cancel" aria-label="取消裁剪">取消</button></div><p class="crop-status small muted" aria-live="polite"></p></div>`;
    overlay.appendChild(layer);
    const stage=layer.querySelector('.crop-stage'), img=layer.querySelector('.crop-image'), box=layer.querySelector('.crop-box');
    const canvas=document.createElement('canvas'); let turns=0, rect={x:.1,y:.1,w:.8,h:.8}, busy=false, drag=null, disposed=false, recognitionTimer=null;
    layer.cleanup=()=>{stopTick(recognitionTimer); recognitionTimer=null; if(disposed)return; disposed=true; source.close?.(); layer.remove();};
    function drawImage() {
      const w=source.width||source.naturalWidth, h=source.height||source.naturalHeight;
      canvas.width=turns%2?h:w; canvas.height=turns%2?w:h;
      const ctx=canvas.getContext('2d'); ctx.translate(canvas.width/2,canvas.height/2); ctx.rotate(turns*Math.PI/2); ctx.drawImage(source,-w/2,-h/2);
      img.src=canvas.toDataURL('image/png');
    }
    function renderBox() { box.style.left=`${rect.x*100}%`; box.style.top=`${rect.y*100}%`; box.style.width=`${rect.w*100}%`; box.style.height=`${rect.h*100}%`; }
    img.addEventListener('load',()=>{const bounds=stage.getBoundingClientRect(); if(!bounds.width||!bounds.height)return; const w=Math.min(1,Math.max(rect.w,80/bounds.width)), h=Math.min(1,Math.max(rect.h,80/bounds.height)); rect={x:Math.min(rect.x,1-w),y:Math.min(rect.y,1-h),w,h}; renderBox();});
    drawImage(); renderBox();
    box.addEventListener('pointerdown',event=>{if(busy)return; event.preventDefault(); const bounds=stage.getBoundingClientRect(); drag={x:event.clientX,y:event.clientY,rect:{...rect},corner:event.target.dataset.corner,bounds}; box.setPointerCapture(event.pointerId);});
    box.addEventListener('pointermove',event=>{
      if(!drag)return; event.preventDefault();
      const dx=(event.clientX-drag.x)/drag.bounds.width, dy=(event.clientY-drag.y)/drag.bounds.height, r=drag.rect, clamp=(v,min,max)=>Math.max(min,Math.min(max,v));
      if(!drag.corner) rect={...r,x:clamp(r.x+dx,0,1-r.w),y:clamp(r.y+dy,0,1-r.h)};
      else { const minW=Math.min(1,80/drag.bounds.width), minH=Math.min(1,80/drag.bounds.height); let left=r.x, right=r.x+r.w, top=r.y, bottom=r.y+r.h;
        if(drag.corner.includes('w')) left=clamp(r.x+dx,0,right-minW); else right=clamp(right+dx,left+minW,1);
        if(drag.corner.includes('n')) top=clamp(r.y+dy,0,bottom-minH); else bottom=clamp(bottom+dy,top+minH,1);
        rect={x:left,y:top,w:right-left,h:bottom-top}; }
      renderBox();
    });
    box.addEventListener('pointerup',()=>{drag=null;}); box.addEventListener('pointercancel',()=>{drag=null;});
    layer.addEventListener('click',async event=>{
      if(busy)return; if(event.target===layer){layer.cleanup();return;}
      const action=event.target.closest('[data-crop]')?.dataset.crop;
      if(action==='cancel'){layer.cleanup();return;}
      if(action==='retake'){pickImage(openCropSheet,'label-input');}
      if(action==='all'){rect={x:0,y:0,w:1,h:1};renderBox();}
      if(action==='reset'){turns=0;rect={x:.1,y:.1,w:.8,h:.8};drawImage();renderBox();}
      if(action==='rotate'){rect={x:1-rect.y-rect.h,y:rect.x,w:rect.h,h:rect.w};turns=(turns+1)%4;drawImage();renderBox();}
      if(action==='done'){
        busy=true; layer.querySelectorAll('button').forEach(b=>b.disabled=true);
        const status=layer.querySelector('.crop-status'), message=overlay.querySelector('#label-message');
        if(message)message.textContent='';
        let elapsed=0; status.textContent='识别中 0 秒…';
        recognitionTimer=addTick(()=>{elapsed+=1;status.textContent=`识别中 ${elapsed} 秒…`;});
        try {
          const sw=rect.w*canvas.width, sh=rect.h*canvas.height, scale=Math.min(1,1600/Math.max(sw,sh)), out=document.createElement('canvas');
          out.width=Math.max(1,Math.round(sw*scale)); out.height=Math.max(1,Math.round(sh*scale));
          out.getContext('2d').drawImage(canvas,rect.x*canvas.width,rect.y*canvas.height,sw,sh,0,0,out.width,out.height);
          const blob=await new Promise((resolve,reject)=>out.toBlob(b=>b?resolve(b):reject(new Error('导出失败')),'image/jpeg',0.92));
          const body=new FormData(); body.append('photo',blob,'label.jpg');
          const controller=new AbortController(), requestTimer=setTimeout(()=>controller.abort(),30000);
          let draft;
          try { draft=await api('/api/pantry/label',{method:'POST',body,signal:controller.signal}); }
          finally { clearTimeout(requestTimer); }
          if(!form.isConnected || disposed){stopTick(recognitionTimer);recognitionTimer=null;return;}
          if(form.previewUrl)URL.revokeObjectURL(form.previewUrl); form.cropBlob=blob; form.previewUrl=URL.createObjectURL(blob);
          overlay.querySelector('#label-preview').innerHTML=`<div class="label-preview"><img class="label-preview-img" src="${form.previewUrl}" alt="裁剪后的标签"><span class="small muted">已按裁剪区域识别</span></div>`;
          const keys=['kcal100','protein100','fat100','carb100','fiber100','serving_label']; let found=0;
          if(draft) keys.forEach(key=>{if(draft[key]!=null&&draft[key]!==''){form.elements[key].value=draft[key];if(key==='serving_label'?String(draft[key]).trim()!=='':Number(draft[key])>0)found+=1;}});
          message.innerHTML=found>=2?`<div class="label-message-success small">已识别 ${found} 项，请核对后保存</div>`:'<div class="label-message-failure small">没识别到，请手动填写</div>';
          layer.cleanup();
        } catch(error) { if(!disposed){stopTick(recognitionTimer);recognitionTimer=null;busy=false;layer.querySelectorAll('button').forEach(b=>b.disabled=false);status.textContent='识别失败，请重试';} }
      }
    });
  } catch(error) { source?.close?.(); showNotice('无法读取照片，请重试'); }
}
async function uploadMealPhoto(file,id) {
  if(!file)return; if(file.size>20*1024*1024){showNotice('图片不能大于 20 MB');return;} const button=view.querySelector('[data-action="meal-photo"]'); if(button){button.disabled=true;button.textContent='上传中…';}
  try { const body=new FormData(); body.append('photo',file); await api(`/api/meals/${encodeURIComponent(id)}/photo`,{method:'POST',body}); if(state.page==='meal'&&String(state.meal?.id)===String(id))await loadMeal(id); }
  catch(error){if(button?.isConnected){button.disabled=false;button.innerHTML='＋ 加一张照片（仅存档）<small>照片不做识别，不改变营养数值</small>';} if(error.message!=='请重新登录')showNotice('照片上传失败，请重试',()=>run(()=>uploadMealPhoto(file,id)));}
}

let photoSelection=null;
let photoUpload=null;
function clearPhotoSelection() { if(photoSelection)photoSelection.files.forEach(p=>URL.revokeObjectURL(p.url)); photoSelection=null; }
function choosePhotos(append=false) {
  if(photoUpload?.running) { showNotice('照片正在上传'); return; }
  if(!append) { clearPhotoSelection(); photoSelection={mealId:state.page==='meal'?state.meal.id:null,files:[],date:state.page==='day'?state.date:dateKey(new Date()),processing:false}; }
  pickFile({multiple:true,onPick:files=>run(()=>preparePhotos(files,photoSelection))});
}
async function preparePhotos(files,selected) {
  if(!selected || !files.length || selected.processing)return;
  selected.processing=true; selected.message='正在处理照片…'; renderPhotoSelection();
  for(let i=0;i<files.length;i++) {
    if(photoSelection!==selected)break;
    selected.message=`正在处理照片 ${i+1}/${files.length}…`; updatePhotoUploadUI();
    const file=files[i];
    if(file.size>20*1024*1024){showNotice('图片不能大于 20 MB');continue;}
    const photo=await uploadPhoto(file);
    if(photoSelection!==selected)break;
    selected.files.push({file:files[i],photo,url:URL.createObjectURL(photo),role:selected.mealId?'archive':'recognize',status:'pending'});
  }
  selected.processing=false; selected.message=''; if(photoSelection===selected)renderPhotoSelection();
}
function uploadStatusMarkup(upload) {
  if(!upload)return '';
  const progress=upload.running && upload.current ? `<div class="photo-progress"><div>正在上传 ${upload.index+1}/${upload.total} · ${upload.percent}%</div><div class="photo-progress-track"><div style="width:${upload.percent}%"></div></div><div>已传 ${(upload.loaded/1048576).toFixed(1)} MB / ${(upload.bytes/1048576).toFixed(1)} MB <button class="text-button" data-action="photo-cancel">取消</button></div></div>` : '';
  const failed=upload.files.map((p,i)=>p.status==='failed'?`<div class="preview-row"><img src="${esc(p.url)}" class="preview-thumb" alt=""><span class="preview-name">${esc(p.file.name)} · 待上传（失败）</span><button class="secondary" data-upload-retry="${i}" ${upload.running?'disabled':''}>重试这张</button></div>`:'').join('');
  return progress+failed;
}
function updatePhotoUploadUI() {
  renderCapsule();
  const preview=overlay.querySelector('#photo-selection-status');
  if(preview)preview.innerHTML=photoSelection?.processing?esc(photoSelection.message):uploadStatusMarkup(photoUpload);
  const detail=view.querySelector('#photo-upload-status');
  if(detail)detail.innerHTML=photoUpload && String(photoUpload.mealId)===state.mealId?uploadStatusMarkup(photoUpload):'';
  const add=view.querySelector('[data-action="meal-photo"]'); if(add)add.disabled=!!photoUpload?.running;
}
function renderPhotoSelection() {
  const selected=photoSelection; if(!selected)return;
  const existing=selected.mealId?(state.meal?.photos||[]):[], count=selected.files.filter(p=>p.role==='recognize').length, over=selected.files.length+existing.length>10 || count+existing.filter(p=>p.role==='recognize').length>5, busy=selected.processing||photoUpload?.running;
  sheet(`<div class="sheet-head"><h2>已选 ${selected.files.length} 张 · 识别 ${count} 张</h2><button class="icon-button" data-action="close-photo-preview" aria-label="关闭" ${selected.processing?'disabled':''}>×</button></div><div id="photo-leave-confirm"></div><p class="sub">营养成分表请选「仅存档」，并用设置→储藏库→拍营养成分表</p><div class="preview-list">${selected.files.map((p,i)=>`<div class="preview-row"><img src="${esc(p.url)}" alt="" class="preview-thumb"><span class="preview-name">${esc(p.file.name||`照片 ${i+1}`)}</span><button class="secondary" data-preview-role="${i}" aria-label="切换照片角色" ${busy?'disabled':''}>${p.role==='recognize'?'识别':'仅存档'}</button><button class="remove" data-preview-remove="${i}" aria-label="删除照片" ${busy?'disabled':''}>×</button></div>`).join('')}</div><button class="text-button" data-action="photo-add-more" ${busy?'disabled':''}>＋ 继续添加</button>${over?'<p class="danger small">最多 10 张，其中识别最多 5 张</p>':''}<div id="photo-selection-status" aria-live="polite"></div><button class="primary photo-submit" data-action="photo-submit" ${over||!selected.files.length||busy?'disabled':''}>上传 ${selected.files.length} 张</button>`);
  updatePhotoUploadUI();
}
function totalUploadPercent(previous, index, total, fraction) { return Math.max(previous, Math.round((index+fraction)/total*100)); }
function postPhoto(upload,p) {
  const form=new FormData(); form.append('photos',p.photo,p.photo===p.file?p.file.name:'photo.jpg'); form.append('roles',JSON.stringify([p.role]));
  if(!upload.mealId)form.append('eaten_at',upload.eatenAt);
  return new Promise((resolve,reject)=>{
    const xhr=new XMLHttpRequest(); upload.xhr=xhr;
    xhr.open('POST',upload.mealId?`/api/meals/${encodeURIComponent(upload.mealId)}/photos`:'/api/meals/batch'); xhr.timeout=60000;
    xhr.upload.onprogress=e=>{if(e.lengthComputable){upload.loaded=e.loaded; upload.bytes=e.total; upload.percent=totalUploadPercent(upload.percent,upload.index,upload.total,e.loaded/e.total); updatePhotoUploadUI();}};
    xhr.onload=()=>{if(xhr.status===401){location.href='/login';reject(new Error('请重新登录'));return;} if(xhr.status<200||xhr.status>=300){reject(new Error('上传失败'));return;} try {const data=JSON.parse(xhr.responseText); if(!upload.mealId&&!data.id)throw new Error('上传失败'); resolve(data);}catch(_){reject(new Error('上传失败'));}};
    xhr.onerror=xhr.ontimeout=xhr.onabort=()=>reject(new Error('上传失败')); xhr.send(form);
  });
}
async function submitPhotos(button, retryIndex=null) {
  if(photoUpload?.running)return;
  const selected=photoSelection;
  if(retryIndex===null) {
    if(!selected||selected.processing||!selected.files.length)return;
    if(photoUpload && photoUpload.files!==selected.files)photoUpload.files.forEach(p=>URL.revokeObjectURL(p.url));
    const now=new Date(), time=`${String(now.getHours()).padStart(2,'0')}:${String(now.getMinutes()).padStart(2,'0')}:${String(now.getSeconds()).padStart(2,'0')}`;
    photoUpload={files:selected.files,mealId:selected.mealId,eatenAt:`${selected.date}T${time}`,running:false}; photoSelection=null;
  }
  const upload=photoUpload, indexes=retryIndex===null?upload.files.map((_,i)=>i):[retryIndex];
  upload.cancelled=false; upload.running=true; upload.total=indexes.length; upload.index=0; upload.percent=0; const taskKey=upload.mealId?String(upload.mealId):'upload', task=tasks.get(taskKey)||{id:upload.mealId?String(upload.mealId):null,pending:false,failed:0}; task.upload=upload; tasks.set(taskKey,task); renderCapsule(); if(button)button.disabled=true;
  if(retryIndex===null && selected) { photoSelection=selected; renderPhotoSelection(); photoSelection=null; }
  for(let n=0;n<indexes.length;n++) {
    if(upload.cancelled)break;
    const p=upload.files[indexes[n]]; upload.index=n; upload.current=p; upload.loaded=0; upload.bytes=p.photo.size; p.status='uploading'; updatePhotoUploadUI();
    try {
      const result=await postPhoto(upload,p); p.status='success';
      if(!upload.mealId) { upload.mealId=result.id; task.id=String(result.id); tasks.delete('upload'); tasks.set(task.id,task); refreshTasks(); photoSelection=null; hideOverlay(); }
      else if(state.page==='meal'&&state.mealId===String(upload.mealId)) { hideOverlay(); state.lastMealSig=null; loadMeal(upload.mealId).catch(()=>{}); }
    } catch(error) { p.status='failed'; if(error.message==='请重新登录')break; }
    upload.xhr=null; updatePhotoUploadUI();
  }
  upload.running=false; upload.current=null; if(upload.mealId && retryIndex===null && !upload.cancelled && state.page!=='meal')openMeal(upload.mealId).catch(()=>showNotice('加载餐食失败')); task.upload=null; task.uploadFinished=!upload.cancelled; if(task.id)refreshTasks(); updatePhotoUploadUI();
  const success=upload.files.filter(p=>p.status==='success').length, failed=upload.files.filter(p=>p.status!=='success').length;
  if(!upload.mealId) { photoSelection={mealId:null,files:upload.files,date:upload.eatenAt.slice(0,10),processing:false}; renderPhotoSelection(); }
  if(failed&&!upload.cancelled){task.uploadFinished=false; hideOverlay(); finishTask(task,true);} else if(upload.cancelled&&!task.id){tasks.delete('upload');renderCapsule();}
  if(!failed) { upload.files.forEach(p=>URL.revokeObjectURL(p.url)); if(photoSelection?.files===upload.files)photoSelection=null; photoUpload=null; updatePhotoUploadUI(); }
}
function photoActionSheet(index) {
  const p=state.meal.photos[index]; if(!p)return;
  sheet(`<div class="sheet-head"><h2>照片操作</h2><button class="icon-button" data-action="close-sheet">×</button></div><button class="action-row" data-photo-role="${index}">${p.role==='recognize'?'识别 → 仅存档':'仅存档 → 识别'}</button>${(p.status==='failed'||(p.status==='pending'&&p.processing_at&&seconds(p)>=180))?`<button class="action-row" data-photo-retry="${index}">重试识别</button>`:''}<button class="action-row danger" data-photo-delete-ask="${index}">删除这张照片</button><div id="photo-confirm"></div>`);
}
function showPhotoViewer(index, pantryItem=null) {
  if (closingSheet) return;
  const photos=pantryItem?[{photo_url:'/api/media/'+String(pantryItem.photo_key).replace(/^\/+/, '')}]:state.meal.photos; if(!photos[index])return;
  detachSheetViewport(); releaseSheetScroll(); overlay.innerHTML=`<div class="dialog-veil"></div><div class="photo-viewer" data-viewer-close><div class="photo-viewer-strip">${photos.map(p=>image(p.view_url||p.photo_url,'viewer-image')).join('')}</div><button class="photo-viewer-close" data-action="close-sheet" aria-label="关闭">×</button>${pantryItem?`<button class="photo-viewer-replace" data-action="pantry-photo-replace" data-index="${state.pantryItems.indexOf(pantryItem)}">更换照片</button>`:''}</div>`;
  overlay.style.opacity='';
  overlay.hidden=false;
  const strip=overlay.querySelector('.photo-viewer-strip'); setTimeout(()=>{strip.scrollLeft=index*strip.clientWidth;},0);
}
async function showPantryViewer(item, index=0) {
  const data=await api(`/api/pantry/${encodeURIComponent(item.id)}/photos`), photos=data.items;
  index=Math.max(0,Math.min(index,photos.length-1));
  detachSheetViewport(); releaseSheetScroll(); overlay.hidden=false; overlay.style.opacity='';
  overlay.innerHTML=`<div class="pantry-viewer" role="dialog" aria-modal="true" aria-label="储藏库照片"><div class="pantry-viewer-top"><button data-pv-prev aria-label="上一张">‹</button><span class="pantry-viewer-count"></span><button data-pv-next aria-label="下一张">›</button><button data-action="close-sheet" aria-label="关闭">关闭 ×</button></div><div class="pantry-viewer-image"></div><div class="pantry-viewer-caption"></div><div class="pantry-viewer-actions"><button data-pv-add="label">营养成分表 <span>${photos.some(p=>p.kind==='label')?'已有 1/1':'0/1'}</span> ＋</button><button data-pv-add="product">产品外观 <span>${photos.filter(p=>p.kind==='product').length}/5</span> ＋</button><button class="danger" data-pv-delete>当前照片：删除</button><div class="pantry-viewer-confirm"></div></div></div>`;
  const root=overlay.querySelector('.pantry-viewer');
  function render() {const p=photos[index];root.querySelector('.pantry-viewer-count').textContent=photos.length?`${index+1}/${photos.length}`:'0/0';root.querySelector('.pantry-viewer-image').innerHTML=p?image(p.url,'pantry-viewer-img','储藏库照片'):'<span>暂无照片</span>';const same=p?photos.filter(x=>x.kind===p.kind):[];root.querySelector('.pantry-viewer-caption').textContent=p?`${p.kind==='product'?'产品外观':'营养成分表'} · ${same.indexOf(p)+1}/${same.length}`:'';root.querySelector('[data-pv-delete]').hidden=!p;}
  render();
  root.querySelector('[data-pv-prev]').onclick=()=>{if(index>0){index--;render();}};
  root.querySelector('[data-pv-next]').onclick=()=>{if(index<photos.length-1){index++;render();}};
  root.querySelectorAll('[data-pv-add]').forEach(button=>button.onclick=()=>{const kind=button.dataset.pvAdd;if(kind==='label'&&photos.some(p=>p.kind==='label')&&!confirm('会替换现有营养成分表，继续吗？'))return;if(kind==='product'&&photos.filter(p=>p.kind==='product').length>=5){showNotice('产品外观最多 5 张');return;}pickImage(file=>run(async()=>{const body=new FormData();body.append('photo',file);await api(`/api/pantry/${encodeURIComponent(item.id)}/photos?kind=${kind}`,{method:'POST',body});await searchPantry(view.querySelector('#pantry-search')?.value.trim()||'',++state.pantrySeq,false);await showPantryViewer(item,kind==='product'?0:photos.length);}),`pantry-${kind}-input`);});
  root.querySelector('[data-pv-delete]').onclick=()=>{root.querySelector('.pantry-viewer-confirm').innerHTML='<span>确定删除当前照片？</span><button data-pv-cancel>取消</button><button class="danger" data-pv-confirm>确定删除</button>';root.querySelector('[data-pv-cancel]').onclick=()=>root.querySelector('.pantry-viewer-confirm').innerHTML='';root.querySelector('[data-pv-confirm]').onclick=()=>run(async()=>{await api(`/api/pantry/${encodeURIComponent(item.id)}/photos/${photos[index].id}`,{method:'DELETE'});await searchPantry(view.querySelector('#pantry-search')?.value.trim()||'',++state.pantrySeq,false);await showPantryViewer(item,index);});};
  let startX=0;root.querySelector('.pantry-viewer-image').addEventListener('touchstart',e=>startX=e.changedTouches[0].clientX,{passive:true});root.querySelector('.pantry-viewer-image').addEventListener('touchend',e=>{const delta=e.changedTouches[0].clientX-startX;if(Math.abs(delta)>40){index=Math.max(0,Math.min(photos.length-1,index+(delta<0?1:-1)));render();}},{passive:true});
  root.onkeydown=e=>{if(e.key==='ArrowLeft')root.querySelector('[data-pv-prev]').click();if(e.key==='ArrowRight')root.querySelector('[data-pv-next]').click();};
}
function shiftMonth(delta) { view.dataset.direction=delta>0?'next':'prev'; const [y,m]=state.month.split('-').map(Number); state.month=monthKey(new Date(y,m-1+delta,1)); run(calendar); }
function backToDay() { if(state.meal?.eaten_at) { const d=new Date(state.meal.eaten_at); if(!Number.isNaN(d.getTime()))state.date=dateKey(d); } state.month=state.date.slice(0,7); run(dayPage); }
document.addEventListener('click', event=>{
  const button=event.target.closest('button'); if(!button)return;
  if(button.dataset.themeSet && themeOptions.includes(button.dataset.themeSet)) {
    theme=button.dataset.themeSet; applyTheme();
    try { localStorage.setItem('dietcal.theme',theme); } catch (_) {}
    view.querySelectorAll('[data-theme-set]').forEach(item=>{ const active=item.dataset.themeSet===theme; item.classList.toggle('active',active); item.setAttribute('aria-pressed',String(active)); });
    return;
  }
  if(button.dataset.uploadRetry!==undefined) { run(()=>submitPhotos(null,Number(button.dataset.uploadRetry))); return; }
  if(button.dataset.previewRole!==undefined) { const p=photoSelection.files[Number(button.dataset.previewRole)]; p.role=p.role==='archive'?'recognize':'archive'; renderPhotoSelection(); return; }
  if(button.dataset.previewRemove!==undefined) { const [p]=photoSelection.files.splice(Number(button.dataset.previewRemove),1); URL.revokeObjectURL(p.url); renderPhotoSelection(); return; }
  if(button.dataset.photoOpen!==undefined) { showPhotoViewer(Number(button.dataset.photoOpen)); return; }
  if(button.dataset.pantryPhoto!==undefined) { const item=state.pantryItems[Number(button.dataset.pantryPhoto)]; if(item?.photo_key)run(()=>showPantryViewer(item)); return; }
  if(button.dataset.photoMenu!==undefined) { photoActionSheet(Number(button.dataset.photoMenu)); return; }
  if(button.dataset.photoDeleteAsk!==undefined) { overlay.querySelector('#photo-confirm').innerHTML=`<div class="confirm-strip"><span>只删除照片，已记录的食物保留</span><div class="row"><button data-action="close-sheet">取消</button><button class="danger" data-photo-delete="${button.dataset.photoDeleteAsk}">确定删除</button></div></div>`; return; }
  if(button.dataset.photoRole!==undefined || button.dataset.photoRetry!==undefined || button.dataset.photoDelete!==undefined) { const index=Number(button.dataset.photoRole ?? button.dataset.photoRetry ?? button.dataset.photoDelete), p=state.meal.photos[index], id=state.meal.id, base=`/api/meals/${encodeURIComponent(id)}/photos/${encodeURIComponent(p.id)}`; run(async()=>{button.disabled=true; try { await api(base+(button.dataset.photoRetry!==undefined?'/retry':''),button.dataset.photoRole!==undefined?json('PATCH',{role:p.role==='archive'?'recognize':'archive'}):{method:button.dataset.photoDelete!==undefined?'DELETE':'POST'}); hideOverlay(); state.lastMealSig=null; await loadMeal(id); showNotice(button.dataset.photoRole!==undefined?'照片角色已切换':button.dataset.photoRetry!==undefined?'已重试识别':'照片已删除'); } finally {if(button.isConnected)button.disabled=false;} }); return; }
  if(button.dataset.nav) { const page=button.dataset.nav; run(page==='calendar'?calendar:page==='stats'?stats:page==='pantry'?pantryPage:settings); return; }
  if(button.dataset.month) { shiftMonth(Number(button.dataset.month)); return; }
  if(button.dataset.date) { state.date=button.dataset.date; run(dayPage); return; }
  if(button.dataset.meal) { run(()=>openMeal(button.dataset.meal)); return; }
  if(button.dataset.period) { state.period=Number(button.dataset.period); run(stats); return; }
  if(button.dataset.edit!==undefined) { editItem(Number(button.dataset.edit)); return; }
  if(button.dataset.remove!==undefined) { navigator.vibrate?.(10); const index=Number(button.dataset.remove), oil=state.items[index].is_oil; mealEditVersion++; state.items.splice(index,1); state.dirty=true; if(oil)pendingOilMode='off'; renderMeal(); run(async()=>{if(await commitItems('remove',oil?'off':undefined) && oil)showNotice('已改为不放油，加工方式不再自动加油');}); return; }
  if(button.dataset.customFoodIndex!==undefined) { const results=overlay.querySelector('#custom-food-results'), form=overlay.querySelector('#pantry-form'), f=results?.foods?.[Number(button.dataset.customFoodIndex)]; if(f&&form)run(()=>selectCustomFood(f,form)); return; }
  if(button.dataset.mealPantryIndex!==undefined) { const f=overlay.querySelector('#meal-pantry-results')?.items?.[Number(button.dataset.mealPantryIndex)]; if(f){if(state.replace!==null)run(()=>replaceChoose(f,'pantry'));else run(()=>chooseMealPantry(f));} return; }
  if(button.dataset.foodIndex!==undefined) { const f=overlay.querySelector('#food-results')?.foods?.[Number(button.dataset.foodIndex)]; if(f)run(()=>state.replace!==null?replaceChoose(f,'food'):chooseFood(f)); return; }
  if(button.dataset.backupAsk!==undefined) { const i=Number(button.dataset.backupAsk); view.querySelector(`#backup-confirm-${i}`).innerHTML=`<div class="confirm-strip"><span>确定删除这个备份？</span><div class="row"><button data-backup-cancel="${i}">取消</button><button class="danger" data-backup-delete="${i}">确定删除</button></div></div>`; return; }
  if(button.dataset.backupCancel!==undefined) { view.querySelector(`#backup-confirm-${button.dataset.backupCancel}`).innerHTML=''; return; }
  if(button.dataset.backupDelete!==undefined) { const item=state.backups[Number(button.dataset.backupDelete)]; run(async()=>{button.disabled=true; await api(`/api/backup/${encodeURIComponent(item.id)}`,{method:'DELETE'}); await settings(); showNotice('备份已删除');}); return; }
  if(button.dataset.pantryEdit!==undefined) { pantryForm(state.pantryItems[Number(button.dataset.pantryEdit)]); return; }
  if(button.dataset.pantryChoose!==undefined) { const mealResults=button.closest('#meal-pantry-results'), items=mealResults?.items||state.pantryItems, item=items[Number(button.dataset.pantryChoose)]; if(!item)return; if(mealResults){if(state.replace!==null)run(()=>replaceChoose(item,'pantry'));else run(()=>chooseMealPantry(item));} else {state.pantrySelected.push({...item,grams:Number(item.default_g)||100}); renderPantrySelected();} return; }
  if(button.dataset.pantryUnselect!==undefined) { state.pantrySelected.splice(Number(button.dataset.pantryUnselect),1); renderPantrySelected(); return; }
  if(button.dataset.pantryDelete!==undefined) { const index=Number(button.dataset.pantryDelete); view.querySelector(`#pantry-confirm-${index}`).innerHTML=`<div class="confirm-strip"><span>确定删除 ${esc(state.pantryItems[index].name)}？</span><div class="row"><button data-pantry-cancel="${index}">取消</button><button class="danger" data-pantry-confirm="${index}">确定删除</button></div></div>`; return; }
  if(button.dataset.pantryCancel!==undefined) { view.querySelector(`#pantry-confirm-${button.dataset.pantryCancel}`).innerHTML=''; return; }
  if(button.dataset.pantryConfirm!==undefined) { const item=state.pantryItems[Number(button.dataset.pantryConfirm)]; run(async()=>{await api(`/api/pantry/${encodeURIComponent(item.id)}`,{method:'DELETE'}); await searchPantry(view.querySelector('#pantry-search').value.trim(),++state.pantrySeq,false); showNotice('已删除');}); return; }
  if(button.dataset.expMode) { expenditureSheet(button.dataset.expMode); return; }
  const action=button.dataset.action;
  if(action==='pantry-photo-add') { run(()=>showPantryViewer(state.pantryItems[Number(button.dataset.index)])); return; }
  if(action==='replace-item') { state.replace=Number(button.dataset.index); run(replaceSourceSheet); return; }
  if(action==='expenditure-edit') { expenditureSheet(); return; }
  if(action==='weight-edit') { weightSheet(); return; }
  if(action==='backup-create') { run(async()=>{button.disabled=true; try {const result=await api('/api/backup',{method:'POST'}); await settings(); showNotice(`已备份 ${backupSize(result.size)}`);} finally {if(button.isConnected)button.disabled=false;}}); return; }
  if(action==='backup-import') { pickFile({accept:'.zip',onPick:file=>run(async()=>{const form=new FormData(); form.append('file',file); const result=await api('/api/backup/import',{method:'POST',body:form}); showNotice(`已恢复 ${result.restored.meals} 餐 / ${result.restored.photos} 张照片`); setTimeout(()=>location.reload(),1800);})}); return; }
  if(action==='health-import') { if(!state.importing)pickFile({accept:'.zip,.xml',onPick:file=>run(()=>importHealth(file))}); return; }
  if(action==='clear-imports') { view.querySelector('#imports-confirm').innerHTML='<div class="confirm-strip"><span>只清除导入记录，消耗与体重数据会保留。确定？</span><div class="row"><button data-action="clear-imports-cancel">取消</button><button class="danger" data-action="clear-imports-confirm">确定清除</button></div></div>'; return; }
  if(action==='clear-imports-cancel') { view.querySelector('#imports-confirm').innerHTML=''; return; }
  if(action==='clear-imports-confirm') { run(async()=>{button.disabled=true; try {const result=await api('/api/imports',{method:'DELETE'}); await settings(); showNotice(`已清除 ${Number(result?.cleared)||0} 条导入记录（数据保留）`);} finally {if(button.isConnected)button.disabled=false;}}); return; }
  if(action==='expenditure-delete'||action==='weight-delete') { const type=action==='expenditure-delete'?'expenditure':'weight', date=state.date; run(async()=>{await api(`/api/${type}/${date}`,{method:'DELETE'});hideOverlay();await dayPage();showNotice('已删除');}); return; }
  if(action==='add-meal') sheet('<div class="sheet-head"><h2>添加一餐</h2><button class="icon-button" data-action="close-sheet" aria-label="关闭">×</button></div><div class="entry-list"><button class="entry-row" data-action="photo"><span>📷</span><span>拍照识别</span></button><button class="entry-row" data-action="entry-food"><span>📚</span><span>从种子库选择</span></button><button class="entry-row" data-action="entry-pantry"><span>📦</span><span>从储藏库选择</span></button><button class="entry-row" data-action="custom-food"><span>✏️</span><span>自定义餐</span></button><button class="entry-row" data-voice><span>🎤</span><span>按住说话</span></button></div><div class="voice-popup" hidden><div class="voice-wave"><span></span><span></span><span></span><span></span><span></span></div><div class="voice-time">0:00</div><div class="voice-hint">松开发送 · 上滑取消</div></div>');
  else if(action==='photo') choosePhotos();
  else if(action==='photo-add-more') choosePhotos(true);
  else if(action==='photo-submit') run(()=>submitPhotos(button));
  else if(action==='photo-cancel') photoUpload?.xhr?.abort();
  else if(action==='close-photo-preview') {if(photoUpload?.running){const left=photoUpload.files.filter(p=>p.status!=='success').length; overlay.querySelector('#photo-leave-confirm').innerHTML=`<div class="confirm-strip">还有 ${left} 张没传完，离开会中断<div class="row"><button data-action="photo-leave-cancel">继续上传</button><button data-action="photo-leave-confirm">离开</button></div></div>`;} else {clearPhotoSelection(); hideOverlay();}}
  else if(action==='photo-leave-cancel') overlay.querySelector('#photo-leave-confirm').innerHTML='';
  else if(action==='photo-leave-confirm') {photoUpload.cancelled=true; photoUpload.xhr?.abort(); hideOverlay();}
  else if(action==='pantry') run(pantryPage);
  else if(action==='pantry-new') pantryForm();
  else if(action==='custom-food') pantryForm(null,true);
  else if(action==='custom-photo') pickImage(customPhoto,'custom-photo-input');
  else if(action==='custom-mode') {const form=overlay.querySelector('#pantry-form'), grams=Number(form.elements.default_g.value); if(!(grams>0)){showNotice('请填写有效的份量克数');return;} const serving=form.dataset.mode==='serving'; ['kcal100','protein100','fat100','carb100','fiber100'].forEach(k=>{const input=form.elements[k];if(input.value!=='')input.value=String(Number((Number(input.value)*(serving?100/grams:grams/100)).toFixed(6)));}); form.dataset.mode=serving?'per100':'serving'; const labels={kcal100:'热量 kcal',protein100:'蛋白 g',fat100:'脂肪 g',carb100:'碳水 g',fiber100:'膳食纤维 g'};Object.entries(labels).forEach(([k,label])=>form.querySelector(`[data-label="${k}"]`).textContent=serving?`${label} / 100g`:`这一份${label}`);button.textContent=serving?'按这一份填':'按每 100 g 填'; updateCustomPreview(form);}
  else if(action==='pantry-picker') pantryPicker();
  else if(action==='pantry-product-form') pickImage(file=>{const form=overlay.querySelector('#pantry-form'); if(!form)return; form.productFiles=form.productFiles||[]; if(form.productFiles.length>=5){showNotice('产品外观最多 5 张');return;} form.productFiles.push(file); overlay.querySelector('#product-message').textContent=`待保存 ${form.productFiles.length} 张产品照片`;},'pantry-product-input');
  else if(action==='label-photo') { pickImage(openCropSheet,'label-input'); }
  else if(action==='meal-photo') choosePhotos();
  else if(action==='pantry-submit') run(async()=>{button.disabled=true; try {const now=new Date(), eaten_at=`${dateKey(now)}T${String(now.getHours()).padStart(2,'0')}:${String(now.getMinutes()).padStart(2,'0')}:${String(now.getSeconds()).padStart(2,'0')}`; const meal=await api('/api/meals/quick',json('POST',{eaten_at,items:state.pantrySelected.map(i=>({pantry_id:i.id,grams:Number(i.grams)}))})); await openMeal(meal.id);} finally {if(button.isConnected)button.disabled=false;}});
  else if(action==='today') { state.month=monthKey(new Date()); run(calendar); }
  else if(action==='back-day') backToDay();
  else if(action==='meal-time') mealTimeSheet();
  else if(action==='close-sheet') closeSheet();
  else if(action==='add-food') {state.replace=null; run(foodSourceSheet);}
  else if(action==='replace-food'||action==='replace-pantry') replacePickSheet(action==='replace-food'?'food':'pantry');
  else if(action==='replace-back') {state.searchSeq++; state.pantrySeq++; run(replaceSourceSheet);}
  else if(action==='food-library') foodSheet();
  else if(action==='entry-food') foodSheet();
  else if(action==='meal-pantry') mealPantrySheet();
  else if(action==='entry-pantry') mealPantrySheet();
  else if(action==='meal-custom') { pantryForm(null,true); overlay.querySelector('#pantry-form').dataset.mealCustom='true'; overlay.querySelector('[data-action=custom-photo]').remove(); }
  else if(action==='create-food') createFoodForm();
  else if(action==='delete-ask') { document.querySelector('#delete-confirm').innerHTML='<div class="confirm-strip"><span>确定删除这一餐？</span><div class="row"><button data-action="delete-cancel">取消</button><button class="danger" data-action="delete-confirm">确定删除</button></div></div>'; }
  else if(action==='delete-cancel') document.querySelector('#delete-confirm').innerHTML='';
  else if(action==='delete-confirm') run(async()=>{ await api(`/api/meals/${encodeURIComponent(state.meal.id)}`,{method:'DELETE'}); tasks.delete(String(state.meal.id)); state.dirty=false; renderCapsule(); backToDay(); showNotice('已删除这一餐'); });
  else if(action==='retry-recognition') run(async()=>{ await api(`/api/meals/${encodeURIComponent(state.meal.id)}/retry`,{method:'POST'}); state.pollCount=0; await loadMeal(state.meal.id); });
  else if(action==='oil-auto') { clearTimeout(methodTimer); run(()=>saveMethod(state.meal.id,'auto')); }
  else if(action==='save-meal') run(async()=>{ if(await commitItems('button')){ state.savedThisVisit=true; updateMealTotals(); const inMeal=state.page==='meal'; backToDay(); if(inMeal)showNotice('已保存'); } });
});
document.addEventListener('keydown',event=>{ if(event.key==='Escape' && !overlay.hidden) { event.preventDefault(); closeSheet(); } });
overlay.addEventListener('click',event=>{ if(event.target.hasAttribute('data-viewer-close') || event.target.classList.contains('photo-viewer-strip') || event.target.classList.contains('viewer-image')) {hideOverlay(); return;} if(event.target.classList.contains('dialog-veil')) { closeSheet(); } });
document.addEventListener('input',event=>{
  const el=event.target;
  if(editable(el)){clearTimeout(typingTimer);typingGuard=true;}
  if(el.closest('#expenditure-form')?.dataset.mode==='split') {const f=el.closest('form');f.querySelector('#exp-total').textContent=`合计 ${kcal(Number(f.elements.basal_kcal.value||0)+Number(f.elements.active_kcal.value||0))} kcal`;}
  if(el.id==='pantry-search'||el.id==='pantry-picker-search') { clearTimeout(state.pantryTimer); const selector=el.id==='pantry-picker-search', q=el.value.trim(), seq=++state.pantrySeq; state.pantryTimer=setTimeout(()=>run(()=>searchPantry(q,seq,selector)),300); }
  if(el.dataset.pantryGrams!==undefined) {state.pantrySelected[Number(el.dataset.pantryGrams)].grams=el.value; updatePantryTotal();}
  if(el.id==='meal-pantry-search') { clearTimeout(state.pantryTimer); const q=el.value.trim(), seq=++state.pantrySeq; state.pantryTimer=setTimeout(()=>run(()=>searchMealPantry(q,seq)),300); }
  if(el.id==='custom-food-search') { clearTimeout(state.searchTimer); const q=el.value.trim(), seq=++state.searchSeq, form=overlay.querySelector('#pantry-form'); if(!q){overlay.querySelector('#custom-food-results').textContent='';return;} state.searchTimer=setTimeout(()=>run(()=>searchCustomFoods(q,seq,form)),300); }
  const customForm=el.closest('#pantry-form[data-custom]');
  if(customForm?.seedBasis) {
    const grams=Number(customForm.elements.default_g.value);
    if(customNutrients.includes(el.name) && (customForm.dataset.mode==='per100'||grams>0)) customForm.seedBasis[el.name]=el.value===''?null:Number(el.value)*(customForm.dataset.mode==='serving'?100/grams:1);
    updateCustomPreview(customForm,el.name==='default_g');
  }
  if(el.id==='food-search') { clearTimeout(state.searchTimer); const q=el.value.trim(), seq=++state.searchSeq; if(!q) { overlay.querySelector('#food-results').textContent='输入名称搜索食物库'; return; } state.searchTimer=setTimeout(()=>run(()=>searchFoods(q,seq)),300); }
  if(el.dataset.grams!==undefined) withFocusGuard(()=>{ const i=state.items[Number(el.dataset.grams)]; mealEditVersion++; state.dirty=true; state.touched=true; state.savedThisVisit=false; if(i.is_oil)pendingOilMode='manual'; i.grams=Math.max(0,Number(el.value)||0); if(i.hasPer100===false&&!i.gramsNoticeShown){i.gramsNoticeShown=true;showNotice('克数已改，热量未跟着变');} const v=itemValues(i), meta=el.closest('.item').querySelector('.item-meta-values'); meta.firstChild.nodeValue=`${Number((v.kcal||0).toFixed(1))} kcal · 蛋白 ${protein(v.protein)} · 脂肪 ${protein(v.fat)} · 碳水 ${protein(v.carb)} g`; const sum=totals(), heading=view.querySelector('.meal-nutrition-kcal'), bar=view.querySelector('.save-bar'); updateMealNutrition(); if(heading)heading.firstChild.nodeValue=`${kcal(sum.kcal)} kcal`; if(bar){bar.querySelector('strong').firstChild.nodeValue=`${kcal(sum.kcal)} kcal`; bar.querySelector('small').firstChild.nodeValue=mealSummary(sum); } updateMealTotals(); clearTimeout(methodTimer); const id=state.meal.id; methodTimer=setTimeout(()=>saveMethod(id,i.is_oil?'manual':undefined),500); });
});
document.addEventListener('change',event=>{ const el=event.target; if(el.dataset.method!==undefined){ if(!['ready','confirmed'].includes(state.meal?.status)){showNotice('请先完成识别');return;} state.items[Number(el.dataset.method)].method=el.value; mealEditVersion++; state.dirty=true; state.touched=true; state.savedThisVisit=false; updateMealTotals(); clearTimeout(methodTimer); const id=state.meal.id; methodTimer=setTimeout(()=>saveMethod(id),400); } });
document.addEventListener('submit',event=>{
  event.preventDefault(); const form=event.target;
  if(form.id==='meal-time-form') run(async()=>{const meal=state.meal, value=form.elements.time.value, dateValue=form.elements.date&&form.elements.date.value||''; const [hh,mm]=value.split(':'); if(!/^\d{2}:\d{2}$/.test(value)||!/^\d{4}-\d{2}-\d{2}$/.test(dateValue))return; const button=form.querySelector('[type=submit]'); button.disabled=true; try {const updated=await api(`/api/meals/${encodeURIComponent(meal.id)}`,json('PATCH',{eaten_at:`${dateValue}T${hh}:${mm}:00`,slot:slotForTime(value)})); if(state.page==='meal' && String(state.meal?.id)===String(meal.id)){state.meal={...state.meal,eaten_at:updated.eaten_at,slot:updated.slot}; state.lastMealSig=null; hideOverlay(); renderMeal();}} finally {button.disabled=false;} });
  if(form.id==='expenditure-form'||form.id==='weight-form') run(async()=>{const date=state.date, isWeight=form.id==='weight-form', f=new FormData(form), body=isWeight?{kg:Number(f.get('kg'))}:form.dataset.mode==='split'?{basal_kcal:Number(f.get('basal_kcal')),active_kcal:Number(f.get('active_kcal'))}:{total_kcal:Number(f.get('total_kcal'))}; const button=form.querySelector('[type=submit]');button.disabled=true;try {await api(`/api/${isWeight?'weight':'expenditure'}/${date}`,json('PUT',body));hideOverlay();await dayPage();showNotice('已保存');} finally {button.disabled=false;}});
  if(form.id==='pantry-form') run(async()=>{
    const f=new FormData(form), body={name:String(f.get('name')).trim(),category:String(f.get('category')).trim(),serving_label:String(f.get('serving_label')).trim()};
    if(!body.name){showNotice('请填写名称');return;}
    ['kcal100','protein100','fat100','carb100','fiber100','default_g'].forEach(k=>body[k]=Number(f.get(k)));
    if(form.dataset.custom && (!(body.kcal100>0)||body.default_g<1||body.default_g>2000)){showNotice('热量须大于 0，份量须为 1–2000 克');return;}
    const custom=!!form.dataset.custom;
    const factor=form.dataset.mode==='serving'?1:body.default_g/100;
    const pantryItem={name:body.name||0,grams:body.default_g||0,kcal:(body.kcal100||0)*factor,protein:(body.protein100||0)*factor,fat:(body.fat100||0)*factor,carb:(body.carb100||0)*factor,method:'其他'};
    if(form.dataset.mealCustom) {mealEditVersion++; state.items.push(normalizeItem({...pantryItem,hasPer100:false,name_raw:body.name,name_norm:body.name,manual:true,confidence:1})); state.dirty=true; hideOverlay(); renderMeal(); await commitItems('custom'); return;}
    if(custom && form.dataset.mode==='serving'){for(const [per,serving] of [['kcal100','serving_kcal'],['protein100','serving_protein'],['fat100','serving_fat'],['carb100','serving_carb']]){body[serving]=body[per];delete body[per];} body.fiber100=body.fiber100*100/body.default_g;}
    const button=Array.from(form.elements).find(el=>el.type==='submit'); button.disabled=true;
    try {
      let saved, photoFailed=false;
      if(!custom){
        saved=await api(form.dataset.id?`/api/pantry/${encodeURIComponent(form.dataset.id)}`:'/api/pantry',json(form.dataset.id?'PUT':'POST',body));
        if(form.cropBlob){try {const photo=new FormData();photo.append('photo',form.cropBlob,'label.jpg');await api(`/api/pantry/${encodeURIComponent(saved.id ?? form.dataset.id)}/photos?kind=label`,{method:'POST',body:photo});} catch(error){photoFailed=true;}}
        for(const file of form.productFiles||[]){try {const photo=new FormData();photo.append('photo',file);await api(`/api/pantry/${encodeURIComponent(saved.id ?? form.dataset.id)}/photos?kind=product`,{method:'POST',body:photo});} catch(error){photoFailed=true;showNotice(error.message);break;}}
      }
      if(custom){
        const meal=await api('/api/meals/quick',json('POST',{items:[pantryItem]}));
        let photoNotice='';
        if(form.cropBlob){
          if(meal.photo_key || meal.photo_url) photoNotice='这一餐已有照片，自定义图片未保存';
          else try {const photo=new FormData();photo.append('photo',form.cropBlob,'photo.jpg');await api(`/api/meals/${encodeURIComponent(meal.id)}/photo`,{method:'POST',body:photo});} catch(error){photoNotice='餐食已保存，照片上传失败';}
        }
        await openMeal(meal.id); if(photoNotice)showNotice(photoNotice);
      } else {cleanupPantry(); hideOverlay(); await searchPantry(view.querySelector('#pantry-search').value.trim(),++state.pantrySeq,false); showNotice(photoFailed?'标签照片未保存':'已保存');}
    } catch(error){if(error.status===409){showNotice('名称已存在');return;} throw error;} finally {button.disabled=false;}
  });
  if(form.id==='item-form') { const f=new FormData(form), i=state.items[Number(form.dataset.index)], name=String(f.get('name')).trim(); if(!name){showNotice('请填写名称');return;} mealEditVersion++; if(name!==i.name_raw){i.name_raw=name;i.name_norm=name;} const oldValues=itemValues(i), sourced=i.food_id!=null||i.pantry_id!=null||i.rough_match_food_id!=null||i.rough||i.hasPer100===true, grams=Number(f.get('grams')); const changed=['kcal','protein','fat','carb'].some(k=>Math.abs(Number(f.get(k))-oldValues[k])>1e-8); if(sourced && changed && grams<=0){showNotice('修改营养时克数须大于 0');return;} i.grams=grams; if(sourced){i.manual=false; i.hasPer100=true; if(changed && grams>0){i.per100=Object.fromEntries(['kcal','protein','fat','carb'].map(k=>[k,Number(f.get(k))*100/grams])); i.per100_override=true;}} else i.manual=true; i.user_edited=1; i.baseGrams=i.grams; i.baseKcal=Number(f.get('kcal')); i.baseProtein=Number(f.get('protein')); i.baseFat=Number(f.get('fat')); i.baseCarb=Number(f.get('carb')); i.gramsNoticeShown=false; state.dirty=true; if(i.is_oil)pendingOilMode='manual'; hideOverlay(); renderMeal(); run(()=>commitItems('item-form',i.is_oil?'manual':undefined)); }
  if(form.id==='targets-form') run(async()=>{const f=new FormData(form), body={}; ['kcal','protein_g','carb_g','fat_g','deficit_kcal'].forEach(k=>body[k]=k!=='kcal'&&k!=='deficit_kcal'&&String(f.get(k)).trim()===''?null:Number(f.get(k))); await api('/api/targets',json('PUT',body)); state.targets=body; showNotice('已更新');});
  if(form.id==='food-form') run(async()=>{const f=new FormData(form), body={name:String(f.get('name')).trim(),category:String(f.get('category')).trim()}; ['kcal100','protein100','fat100','carb100'].forEach(k=>body[k]=Number(f.get(k))); if(!body.name||!body.category){showNotice('请填写名称和分类');return;} const created=await api('/api/foods',json('POST',body)); let food=created?.id!=null?{...body,...created}:null; if(!food){const found=await api(`/api/foods/search?q=${encodeURIComponent(body.name)}&limit=20`); food=(found.items||[]).find(i=>i.name===body.name);} if(!food){showNotice('食物已创建，请搜索后加入');foodSheet(state.replace);return;} await chooseFood(food);});
});
async function compressImage(file, maxSide=2048, quality=0.85) {
  let source;
  try {
    try { source=await createImageBitmap(file,{imageOrientation:'from-image'}); }
    catch (_) {
      const url=URL.createObjectURL(file);
      try { source=await new Promise((resolve,reject)=>{const img=new Image(); img.onload=()=>resolve(img); img.onerror=()=>reject(new Error('无法解码图片')); img.src=url;}); }
      finally { URL.revokeObjectURL(url); }
    }
    const scale=Math.min(1,maxSide/Math.max(source.width,source.height));
    const width=Math.max(1,Math.round(source.width*scale)), height=Math.max(1,Math.round(source.height*scale));
    if(Math.max(width,height)<1024 || quality<0.8) { console.warn('图片压缩低于质量下限，使用原图', {width,height,quality}); return {blob:file,width,height}; }
    const canvas=document.createElement('canvas'); canvas.width=width; canvas.height=height;
    const ctx=canvas.getContext('2d'); if(!ctx)throw new Error('无法压缩图片');
    ctx.drawImage(source,0,0,width,height);
    const blob=await new Promise((resolve,reject)=>canvas.toBlob(b=>b?resolve(b):reject(new Error('无法压缩图片')),'image/jpeg',quality));
    return {blob,width,height};
  } finally { source?.close?.(); }
}
async function uploadPhoto(file) {
  try {
    const out=await compressImage(file,2048,0.85);
    return out.blob.size<=file.size?out.blob:file;
  } catch (_) { return file; }
}
function uploadFile(file) {
  if(!file)return;
  const date=state.page==='day'?state.date:dateKey(new Date()), now=new Date(), time=`${String(now.getHours()).padStart(2,'0')}:${String(now.getMinutes()).padStart(2,'0')}:${String(now.getSeconds()).padStart(2,'0')}`;
  const status=message=>{showNotice(message);};
  (async()=>{
    if(file.size>20*1024*1024){showNotice('图片不能大于 20 MB');return;}
    status('正在处理照片…');
    const photo=await uploadPhoto(file);
    const form=new FormData(); form.append('photo',photo,photo===file?file.name:'photo.jpg'); form.append('eaten_at',`${date}T${time}`);
    const progress=percent=>status(`正在上传 ${percent}%`);
    progress(0);
    let result;
    try { result=await new Promise((resolve,reject)=>{
      const xhr=new XMLHttpRequest(); xhr.open('POST','/api/meals'); xhr.timeout=60000;
      xhr.upload.onprogress=event=>{if(event.lengthComputable)progress(Math.round(event.loaded/event.total*100));};
      xhr.onload=()=>{if(xhr.status===401){location.href='/login'; reject(new Error('请重新登录')); return;} if(xhr.status<200||xhr.status>=300){reject(new Error('上传失败')); return;} try {const data=JSON.parse(xhr.responseText); if(!data.id)throw new Error('上传失败'); resolve(data);} catch (_) {reject(new Error('上传失败'));}};
      xhr.onerror=xhr.ontimeout=xhr.onabort=()=>reject(new Error('上传失败')); xhr.send(form);
    }); } catch(error) { if(error.message!=='请重新登录')showNotice('上传失败，请重试',()=>uploadFile(file)); return; }
    notice.hidden=true; state.date=date; run(()=>openMeal(result.id));
  })();
}
view.addEventListener('dragover',event=>{if(state.page==='day' && window.innerWidth>640 && event.target.closest('.empty-state')){event.preventDefault();}});
view.addEventListener('drop',event=>{if(state.page==='day' && window.innerWidth>640 && event.target.closest('.empty-state')){event.preventDefault();uploadFile(event.dataTransfer.files[0]);}});
let touchStartX=0, touchStartY=0, touchItem=null;
view.addEventListener('touchstart',event=>{touchStartX=event.changedTouches[0].clientX;touchStartY=event.changedTouches[0].clientY;touchItem=event.target.closest('.item');},{passive:true});
view.addEventListener('touchend',event=>{const dx=event.changedTouches[0].clientX-touchStartX,dy=event.changedTouches[0].clientY-touchStartY; if(Math.abs(dx)>70&&Math.abs(dx)>Math.abs(dy)*1.5) { if(state.page==='calendar') shiftMonth(dx<0?1:-1); else if(state.page==='meal'&&touchItem) touchItem.classList.toggle('swiped',dx<0); }},{passive:true});
run(calendar).then(()=>setTimeout(()=>{if(!resultBar)restoreResult();},0));

if ('serviceWorker' in navigator) {
  navigator.serviceWorker.addEventListener('controllerchange', () => {
    if (sessionStorage.getItem('sw-controller-reloaded')) return;
    sessionStorage.setItem('sw-controller-reloaded', '1');
    window.location.reload();
  });
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').then(registration => {
      registration.update().catch(() => {});
      if (registration.waiting) registration.waiting.postMessage({type: 'SKIP_WAITING'});
      registration.addEventListener('updatefound', () => {
        const worker = registration.installing;
        if (!worker) return;
        worker.addEventListener('statechange', () => {
          if (worker.state === 'installed' && navigator.serviceWorker.controller) {
            worker.postMessage({type: 'SKIP_WAITING'});
          }
        });
      });
    }).catch(() => {});
  });
}


let voiceSession=null;
overlay.addEventListener('pointerdown', async event=>{
  const button=event.target.closest('[data-voice]'); if(!button || voiceSession || event.button!==0)return;
  event.preventDefault(); button.setPointerCapture(event.pointerId);
  const session={id:event.pointerId,startY:event.clientY,down:true,cancel:false,stream:null,recorder:null,chunks:[]}; voiceSession=session;
  try {
    session.stream=await navigator.mediaDevices.getUserMedia({audio:true});
    if(!session.down || voiceSession!==session){session.stream.getTracks().forEach(t=>t.stop());return;}
    const mime=MediaRecorder.isTypeSupported('audio/mp4')?'audio/mp4':'audio/webm';
    session.recorder=new MediaRecorder(session.stream,{mimeType:mime});
    session.recorder.ondataavailable=e=>{if(e.data.size)session.chunks.push(e.data);};
    session.recorder.onstop=async()=>{
      session.stream.getTracks().forEach(t=>t.stop());
      if(session.cancel){voiceFinish(session);return;}
      const popup=overlay.querySelector('.voice-popup'); if(popup){popup.querySelector('.voice-wave').classList.remove('recording');popup.querySelector('.voice-wave').classList.add('processing');popup.querySelector('.voice-hint').textContent='正在识别，请稍候';const t0=Date.now();session.processTimer=setInterval(()=>{const sec=Math.floor((Date.now()-t0)/1000);const el=popup.querySelector('.voice-time');if(el)el.textContent=`识别中 ${sec} 秒`;},250);}
      try {const form=new FormData();form.append('audio',new Blob(session.chunks,{type:mime}),mime==='audio/mp4'?'voice.m4a':'voice.webm'); if(state.page==='day')form.append('eaten_at',voiceEatenAt(state.date)); const controller=new AbortController(); const timer=setTimeout(()=>controller.abort(),150000); let result; try {result=await api('/api/meals/voice',{method:'POST',body:form,signal:controller.signal});} finally {clearTimeout(timer);} voiceFinish(session);await openMeal(result.meal_id);if(result.warnings?.length)showNotice(result.warnings.join("；"));}
      catch(e){voiceFinish(session);showNotice('语音识别失败，请检查本地服务后重试');}
    };
    session.recorder.start(); const popup=overlay.querySelector('.voice-popup'); if(!popup){session.cancel=true;session.recorder.stop();return;} popup.hidden=false;popup.querySelector('.voice-wave').classList.add('recording'); const started=Date.now();session.timer=setInterval(()=>{const seconds=Math.floor((Date.now()-started)/1000);const el=popup.querySelector('.voice-time');if(el)el.textContent=`${Math.floor(seconds/60)}:${String(seconds%60).padStart(2,'0')}`;},250);
  } catch(e){session.stream?.getTracks().forEach(t=>t.stop());voiceFinish(session);showNotice('无法使用麦克风，请检查权限');}
});
overlay.addEventListener('pointermove',event=>{const s=voiceSession;if(!s||s.id!==event.pointerId||!s.down)return;s.cancel=s.startY-event.clientY>80;const popup=overlay.querySelector('.voice-popup');if(popup){popup.classList.toggle('cancel',s.cancel);popup.querySelector('.voice-hint').textContent=s.cancel?'松开取消':'松开发送 · 上滑取消';}});
function voiceRelease(event, cancel=false){const s=voiceSession;if(!s||s.id!==event.pointerId||!s.down)return;s.down=false;s.cancel ||= cancel;clearInterval(s.timer);if(s.recorder?.state==='recording')s.recorder.stop();else if(!s.recorder)voiceFinish(s);}
overlay.addEventListener('pointerup',e=>voiceRelease(e));
overlay.addEventListener('pointercancel',e=>voiceRelease(e,true));
function voiceFinish(s){clearInterval(s.timer);clearInterval(s.processTimer);if(voiceSession===s)voiceSession=null;const popup=overlay.querySelector('.voice-popup');if(popup){popup.hidden=true;const w=popup.querySelector('.voice-wave');w.classList.remove('recording','processing');const t=popup.querySelector('.voice-time');if(t)t.textContent='0:00';}}
