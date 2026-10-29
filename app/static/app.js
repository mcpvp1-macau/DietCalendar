'use strict';

const view = document.querySelector('#view');
const nav = document.querySelector('#nav');
const overlay = document.querySelector('#overlay');
const notice = document.querySelector('#notice');
const photoInput = document.querySelector('#photo-input');
const galleryInput = document.querySelector('#gallery-input');
const slots = {breakfast:'早餐', lunch:'午餐', dinner:'晚餐', snack:'加餐'};
const methods = ['蒸','煮','炒','煎','炸','烤','生','其他'];
const state = {page:'calendar', month:monthKey(new Date()), date:dateKey(new Date()), days:[], targets:{kcal:2100,protein_g:130}, period:7, meal:null, items:[], poll:null, pollCount:0, searchTimer:null, searchSeq:0, replace:null};
let noticeTimer;

function dateKey(d) { return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`; }
function monthKey(d) { return dateKey(d).slice(0,7); }
function localDate(s) { const p = s.split('-').map(Number); return new Date(p[0],p[1]-1,p[2]); }
function localTime(s) { if (!s) return '时间未知'; const d = new Date(s); return Number.isNaN(d.getTime()) ? '时间未知' : `${String(d.getHours()).padStart(2,'0')}:${String(d.getMinutes()).padStart(2,'0')}`; }
function esc(s) { return String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
function kcal(n) { return Math.round(Number(n) || 0); }
function protein(n) { return (Number(n) || 0).toFixed(1); }
function showNotice(message, retry) { clearTimeout(noticeTimer); notice.hidden=false; notice.innerHTML=`<span>${esc(message)}</span>${retry ? '<button type="button">重试</button>' : '<button type="button" aria-label="关闭">×</button>'}`; notice.querySelector('button').onclick=()=>{ notice.hidden=true; if (retry) retry(); }; if (!retry) noticeTimer=setTimeout(()=>{notice.hidden=true;},3000); }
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
function run(fn) { Promise.resolve().then(fn).catch(error=>{ if (error.message==='请重新登录') return; showNotice(error.network ? '网络不可用，请检查 Tailscale 连接' : error.message || '操作失败，请稍后再试',()=>run(fn)); }); }
function json(method, body) { return {method,headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}; }
function setPage(page) { clearTimeout(state.poll); state.page=page; overlay.hidden=true; renderNav(); }
function renderNav() { nav.hidden=state.page==='meal'; nav.innerHTML=`<button data-nav="calendar" class="${state.page==='calendar'||state.page==='day'?'active':''}"><span class="nav-icon">▦</span>日历</button><button data-nav="stats" class="${state.page==='stats'?'active':''}"><span class="nav-icon">▥</span>统计</button><button class="add" data-action="photo" aria-label="拍照">＋</button><button data-nav="settings" class="${state.page==='settings'?'active':''}"><span class="nav-icon">⚙</span>设置</button>`; }
function image(url, cls, alt='餐食照片') { return url ? `<img class="${cls}" src="${esc(url)}" alt="${alt}" loading="lazy">` : `<div class="${cls}" aria-label="暂无照片"></div>`; }
function loading() { view.innerHTML='<div class="loading">加载中…</div>'; }
async function calendar() {
  setPage('calendar'); loading(); const month=state.month;
  const data=await api(`/api/calendar?month=${encodeURIComponent(month)}`); if(state.page!=='calendar'||state.month!==month)return;
  state.days=data.days || []; state.targets=data.targets || state.targets;
  const [year,mon]=month.split('-').map(Number), first=new Date(year,mon-1,1), count=new Date(year,mon,0).getDate(), offset=(first.getDay()+6)%7;
  let cells=Array(offset).fill('<div class="day empty"></div>');
  for(let n=1;n<=count;n++) { const date=`${month}-${String(n).padStart(2,'0')}`, day=state.days.find(d=>d.date===date), has=day && Number(day.count)>0, ratio=has && Number(state.targets.kcal)>0 ? Number(day.kcal)/Number(state.targets.kcal) : 0, color=!has?'':ratio>=1.1?'bad':ratio>=0.9?'ok':'low'; cells.push(`<button class="day ${color} ${date===dateKey(new Date())?'today':''}" data-date="${date}" aria-label="${date}${has?`，${kcal(day.kcal)} 千卡`: '，无记录'}"><span class="day-num">${n}</span>${has?`${image(day.thumb_url,'day-thumb')}<span class="cal-value">${kcal(day.kcal)}</span>`:''}</button>`); }
  view.innerHTML=`<div class="calendar-head"><div class="month-controls"><button class="icon-button" data-month="-1" aria-label="上个月">‹</button><h1>${year}年${mon}月</h1><button class="icon-button" data-month="1" aria-label="下个月">›</button></div><button class="text-button" data-action="today">今天</button></div><p class="sub">本月平均 ${kcal(data.month_kcal_avg)} kcal / 记录 ${Number(data.logged_days)||0} 天</p><div class="week">${['一','二','三','四','五','六','日'].map(d=>`<span>周${d}</span>`).join('')}</div><div class="calendar-grid">${cells.join('')}</div><div class="legend"><span><i class="dot" style="color:var(--blue)"></i>低于目标</span><span><i class="dot" style="color:var(--ok)"></i>接近目标</span><span><i class="dot" style="color:var(--bad)"></i>高于目标</span></div>`;
}
async function dayPage() {
  setPage('day'); loading(); const date=state.date;
  const data=await api(`/api/calendar?month=${date.slice(0,7)}`); const day=(data.days||[]).find(d=>d.date===date); const ids=day?.meal_ids || [];
  const meals=await Promise.all(ids.map(id=>api(`/api/meals/${encodeURIComponent(id)}`))); if(state.page!=='day'||state.date!==date)return;
  state.targets=data.targets || state.targets; const target=Number(state.targets.kcal)||0, d=localDate(date);
  const groups=Object.entries(slots).map(([key,label])=>{ const list=meals.filter(m=>(m.slot in slots ? m.slot : 'snack')===key); return list.length?`<section class="section"><h2 class="section-title">${label}</h2>${list.map(m=>`<button class="card meal-card" data-meal="${esc(m.id)}">${image(m.thumb_url,'thumb')}<span class="meal-info"><strong>${kcal(m.totals?.kcal ?? m.est_kcal)} kcal · 蛋白 ${protein(m.totals?.protein ?? m.est_protein)} g</strong><small>${localTime(m.eaten_at)}${m.status==='pending'?' · 识别中':m.status==='failed'?' · 识别失败':''}</small></span><span class="muted">›</span></button>`).join('')}</section>`:''; }).join('');
  view.innerHTML=`<div class="row"><button class="icon-button" data-nav="calendar" aria-label="返回日历">‹</button><h1>${d.getMonth()+1}月${d.getDate()}日</h1></div><div class="card section"><div class="row between"><strong>${kcal(day?.kcal)} <span class="muted small">/ ${kcal(target)} kcal</span></strong><span class="small muted">今日摄入</span></div><div class="progress"><span style="width:${target?Math.min(100,(Number(day?.kcal)||0)/target*100):0}%"></span></div><p class="sub">蛋白 ${protein(day?.protein)} / ${protein(state.targets.protein_g)} g</p></div>${groups || '<div class="empty-state"><div class="empty-icon">◌</div><p>今天还没有记录</p><button class="primary" data-action="photo">拍照记录</button><p class="sub" id="drop-hint" hidden>把照片拖到这里</p></div>'}`;
  const hint=view.querySelector('#drop-hint'); if(hint) hint.hidden=window.innerWidth<=640;
}
function normalizeItem(i) { const grams=Number(i.grams)||0; return {...i,grams,baseGrams:grams,baseKcal:Number(i.kcal)||0,baseProtein:Number(i.protein)||0,baseFat:Number(i.fat)||0,baseCarb:Number(i.carb)||0}; }
async function openMeal(id) { setPage('meal'); loading(); state.pollCount=0; await loadMeal(id); }
async function loadMeal(id) {
  const meal=await api(`/api/meals/${encodeURIComponent(id)}`); if(state.page!=='meal')return;
  state.meal=meal; state.items=(meal.items||[]).map(normalizeItem); renderMeal();
  if(meal.status==='pending') { if(state.pollCount<60) { state.pollCount++; state.poll=setTimeout(()=>run(()=>loadMeal(id)),1500); } else { showNotice('识别等待超时，请稍后重试',()=>run(()=>openMeal(id))); } }
}
function itemValues(i) { const scale=i.manual ? 1 : i.baseGrams ? (Number(i.grams)||0)/i.baseGrams : 0; return {kcal:i.baseKcal*scale, protein:i.baseProtein*scale, fat:i.baseFat*scale, carb:i.baseCarb*scale}; }
function totals() { return state.items.reduce((sum,i)=>{const v=itemValues(i);sum.kcal+=v.kcal;sum.protein+=v.protein;return sum;},{kcal:0,protein:0}); }
function renderMeal() {
  const m=state.meal, pending=m.status==='pending', failed=m.status==='failed', unmatched=state.items.filter(i=>i.matched===false && !i.manual).length, sum=totals();
  let content;
  if(pending) content='<div class="status-state"><div class="status-icon">◌</div><strong>本地识别中…（首次约 1 分钟）</strong><div class="skeleton"></div><div class="skeleton"></div><div class="skeleton"></div></div>';
  else if(failed) content='<div class="status-state error-state"><div class="status-icon">!</div><strong>识别失败，照片已保留</strong><p class="sub">可以尝试重新识别这张照片</p><button class="secondary" data-action="retry-recognition">重试识别</button></div>';
  else content=`${unmatched?`<div class="warning">${unmatched} 项没匹配到食物库，热量按 0 计，点行内名称选择</div>`:''}<h2>食物明细</h2><div id="items">${state.items.map((i,index)=>{const v=itemValues(i);return `<div class="item"><div class="item-main"><span class="${i.matched===false?'unmatched':'muted'}">${i.matched===false?'●':''}</span><button class="item-name" data-replace="${index}">${esc(i.name_norm || i.name_raw || '选择食物')}</button><input aria-label="克数" type="number" min="0" step="10" value="${esc(i.grams)}" data-grams="${index}"><span class="small muted">g</span><select aria-label="烹饪方法" data-method="${index}">${methods.map(method=>`<option ${i.method===method?'selected':''}>${method}</option>`).join('')}</select><button class="icon-button" data-edit="${index}" aria-label="编辑营养数据">✎</button><button class="remove" data-remove="${index}" aria-label="删除食物">×</button></div><div class="item-meta">${kcal(v.kcal)} kcal · 蛋白 ${protein(v.protein)} g${i.is_oil?' · 烹调油':''}${i.manual?' · 手动':''}</div></div>`;}).join('')}</div><button class="text-button section" data-action="add-food">＋ 添加食物</button>`;
  const low=kcal(sum.kcal*.85), high=kcal(sum.kcal*1.15);
  view.innerHTML=`<div class="row between"><button class="icon-button" data-action="back-day" aria-label="返回当天">‹</button><h2>餐食详情</h2><button class="text-button danger" data-action="delete-ask">删除这一餐</button></div><div id="delete-confirm"></div>${image(m.photo_url,'meal-photo')}${content}${!pending&&!failed?`<div class="save-bar"><div><strong>${kcal(sum.kcal)} kcal</strong><small>${low!==null&&high!==null?`区间 ${low}–${high} · `:''}蛋白 ${protein(sum.protein)} g</small></div><button class="primary" data-action="save-meal">保存</button></div>`:''}`;
}
function sheet(html) { overlay.hidden=false; overlay.innerHTML=`<div class="backdrop"><div class="sheet" role="dialog" aria-modal="true">${html}</div></div>`; }
function editItem(index) { const i=state.items[index], v=itemValues(i); sheet(`<div class="sheet-head"><h2>编辑食物</h2><button class="icon-button" data-action="close-sheet" aria-label="关闭">×</button></div><form id="item-form" data-index="${index}" class="form-grid section"><label class="field wide">名称<input name="name" value="${esc(i.name_raw || i.name_norm || '')}" required></label>${[['grams','克数',i.grams],['kcal','热量 kcal',v.kcal],['protein','蛋白 g',v.protein],['fat','脂肪 g',v.fat],['carb','碳水 g',v.carb]].map(([n,l,value])=>`<label class="field">${l}<input name="${n}" type="number" min="0" step="any" value="${esc(value)}" required></label>`).join('')}<p class="small muted wide">手改后不再按食物库换算</p><button class="primary wide" type="submit">保存</button></form>`); }
function foodSheet(replace=null) { state.replace=replace; sheet(`<div class="sheet-head"><h2>${replace===null?'添加食物':'替换食物'}</h2><button class="icon-button" data-action="close-sheet" aria-label="关闭">×</button></div><input class="search" id="food-search" placeholder="搜索食物" autocomplete="off"><div id="food-results" class="muted small">输入名称搜索食物库</div><button class="text-button section" data-action="create-food">没找到？自建食物</button>`); overlay.querySelector('#food-search').focus(); }
async function searchFoods(q, seq) { const data=await api(`/api/foods/search?q=${encodeURIComponent(q)}&limit=20`); if(seq!==state.searchSeq||overlay.hidden||!overlay.querySelector('#food-results'))return; const results=overlay.querySelector('#food-results'); results.innerHTML=(data.items||[]).map((f,i)=>`<button class="food-result" data-food-index="${i}"><strong>${esc(f.name)}</strong><small>${esc(f.category || '未分类')} · ${kcal(f.kcal100)} kcal/100g · 默认 ${kcal(f.default_g)} g<br>按 100 g 数据换算</small></button>`).join('') || '没有找到食物'; results.foods=data.items||[]; }
async function chooseFood(f) { if(f.fat100==null || f.carb100==null) f={...f,...await api(`/api/foods/${encodeURIComponent(f.id)}/nutrition`)}; const old=state.replace===null?null:state.items[state.replace], grams=old ? Number(old.grams)||0 : Number(f.default_g)||100; const item=normalizeItem({name_raw:f.name,name_norm:f.name,food_id:f.id,grams,method:old?.method || '其他',kcal:(Number(f.kcal100)||0)*grams/100,protein:(Number(f.protein100)||0)*grams/100,fat:(Number(f.fat100)||0)*grams/100,carb:(Number(f.carb100)||0)*grams/100,matched:true}); if(state.replace===null)state.items.push(item);else state.items[state.replace]=item; overlay.hidden=true; renderMeal(); }
function createFoodForm() { sheet(`<div class="sheet-head"><h2>自建食物</h2><button class="icon-button" data-action="close-sheet" aria-label="关闭">×</button></div><form id="food-form" class="form-grid section"><label class="field wide">名称<input name="name" required></label><label class="field wide">分类<input name="category" required></label>${[['kcal100','热量 kcal / 100g'],['protein100','蛋白 g / 100g'],['fat100','脂肪 g / 100g'],['carb100','碳水 g / 100g']].map(([n,l])=>`<label class="field">${l}<input name="${n}" type="number" min="0" step="any" required></label>`).join('')}<button class="primary wide" type="submit">保存并加入</button></form>`); }
async function stats() {
  setPage('stats'); loading(); const period=state.period, end=new Date(), start=new Date(end.getFullYear(),end.getMonth(),end.getDate()-(period-1)); const data=await api(`/api/stats?from=${dateKey(start)}&to=${dateKey(end)}`); if(state.page!=='stats'||state.period!==period)return;
  const series=data.series||[], width=480,height=160, left=32,right=8,top=12,bottom=25, max=Math.max(1,Number(data.target_kcal)||0,...series.map(d=>Number(d.kcal)||0))*1.1, plotH=height-top-bottom, plotW=width-left-right, step=plotW/Math.max(1,series.length), y=n=>top+plotH-(Number(n)||0)/max*plotH;
  const bars=series.map((d,i)=>d.kcal==null?'':`<rect x="${left+i*step+step*.15}" y="${y(d.kcal)}" width="${Math.max(1,step*.7)}" height="${Math.max(0,top+plotH-y(d.kcal))}" rx="2" fill="var(--accent)"/>`).join(''); const labels=series.map((d,i)=>i===0||i===series.length-1|| (series.length<=30 && i%Math.ceil(series.length/5)===0)?`<text x="${left+i*step}" y="${height-5}">${esc(d.date.slice(5))}</text>`:'').join('');
  const macro=data.macro_ratio||{}, values=['protein','fat','carb'].map(k=>Math.max(0,Number(macro[k])||0)), total=values.reduce((a,b)=>a+b,0), colors=['var(--accent)','var(--warn)','var(--blue)'], names=['蛋白','脂肪','碳水'];
  const slotData=data.avg_by_slot||{}, slotMax=Math.max(1,...Object.keys(slots).map(k=>Number(slotData[k]?.kcal)||0));
  view.innerHTML=`<h1>统计</h1><div class="segmented">${[7,30,90].map(n=>`<button data-period="${n}" class="${period===n?'active':''}">${n} 天</button>`).join('')}</div><div class="metrics"><div class="card metric"><span class="small muted">日均热量</span><strong>${kcal(data.avg_kcal)}</strong><span class="small muted">目标 ${kcal(data.target_kcal)} kcal</span></div><div class="card metric"><span class="small muted">记录天数</span><strong>${Number(data.logged_days)||0} <span class="small">天</span></strong><span class="small muted">共 ${Number(data.days)||period} 天</span></div><div class="card metric"><span class="small muted">热量达标</span><strong>${Number(data.on_target_days)||0} <span class="small">天</span></strong><span class="small muted">蛋白达标 ${Number(data.protein_hit_days)||0} 天</span></div><div class="card metric"><span class="small muted">日均蛋白</span><strong>${protein(data.avg_protein)} <span class="small">g</span></strong><span class="small muted">目标 ${protein(data.target_protein)} g</span></div></div><section class="card section"><h2>每日热量</h2><p class="sub">虚线为每日目标 · kcal</p><svg class="chart" viewBox="0 0 ${width} ${height}" role="img" aria-label="每日热量柱状图"><line x1="${left}" x2="${width-right}" y1="${y(data.target_kcal)}" y2="${y(data.target_kcal)}" stroke="var(--warn)" stroke-dasharray="4 4"/><text x="0" y="${y(data.target_kcal)+3}">${kcal(data.target_kcal)}</text>${bars}${labels}</svg></section><section class="card section"><h2>营养素供能占比</h2><div class="macro-bar">${values.map((v,i)=>`<span style="width:${total?v/total*100:0}%;background:${colors[i]}"></span>`).join('')}</div><div class="macro-legend">${values.map((v,i)=>`<span><i class="dot" style="color:${colors[i]}"></i>${names[i]} ${total?Math.round(v/total*100):0}%</span>`).join('')}</div></section><section class="card section"><h2>餐段分布</h2>${Object.entries(slots).map(([key,label])=>`<div class="slot-row"><span>${label}</span><div class="slot-track"><span style="width:${(Number(slotData[key]?.kcal)||0)/slotMax*100}%"></span></div><span class="muted">${kcal(slotData[key]?.kcal)} kcal</span></div>`).join('')}</section>`;
}
async function settings() {
  setPage('settings'); loading(); const [targets,health]=await Promise.all([api('/api/targets'),api('/healthz')]); if(state.page!=='settings')return; state.targets=targets;
  view.innerHTML=`<h1>设置</h1><section class="card section"><h2>每日目标</h2><form id="targets-form" class="form-grid section">${[['kcal','热量 kcal'],['protein_g','蛋白 g'],['carb_g','碳水 g'],['fat_g','脂肪 g']].map(([n,l])=>`<label class="field">${l}<input name="${n}" type="number" min="0" step="any" value="${esc(targets[n] ?? '')}" required></label>`).join('')}<button class="primary wide" type="submit">保存目标</button></form></section><section class="card section"><a class="setting-link" href="/api/export.csv" download>导出 CSV <span class="muted">↓</span></a></section><section class="card section stack"><h2>本地服务</h2><div class="row between"><span>识别模型</span><span class="muted">${esc(health.model || '未知')}</span></div><div class="row between"><span>容器状态</span><span class="muted">${health.ok?'正常':'异常'}</span></div></section><p class="sub section">版本 1.0 · 照片只存本机</p>`;
}

function shiftMonth(delta) { const [y,m]=state.month.split('-').map(Number); state.month=monthKey(new Date(y,m-1+delta,1)); run(calendar); }
function backToDay() { if(state.meal?.eaten_at) { const d=new Date(state.meal.eaten_at); if(!Number.isNaN(d.getTime()))state.date=dateKey(d); } state.month=state.date.slice(0,7); run(dayPage); }
document.addEventListener('click', event=>{
  const button=event.target.closest('button'); if(!button)return;
  if(button.dataset.nav) { const page=button.dataset.nav; run(page==='calendar'?calendar:page==='stats'?stats:settings); return; }
  if(button.dataset.month) { shiftMonth(Number(button.dataset.month)); return; }
  if(button.dataset.date) { state.date=button.dataset.date; run(dayPage); return; }
  if(button.dataset.meal) { run(()=>openMeal(button.dataset.meal)); return; }
  if(button.dataset.period) { state.period=Number(button.dataset.period); run(stats); return; }
  if(button.dataset.replace!==undefined) { foodSheet(Number(button.dataset.replace)); return; }
  if(button.dataset.edit!==undefined) { editItem(Number(button.dataset.edit)); return; }
  if(button.dataset.remove!==undefined) { state.items.splice(Number(button.dataset.remove),1); renderMeal(); return; }
  if(button.dataset.foodIndex!==undefined) { const f=overlay.querySelector('#food-results')?.foods?.[Number(button.dataset.foodIndex)]; if(f)run(()=>chooseFood(f)); return; }
  const action=button.dataset.action;
  if(action==='photo') sheet('<div class="stack"><button class="secondary" data-action="camera">拍照</button><button class="secondary" data-action="gallery">从相册选</button><button class="secondary" data-action="close-sheet">取消</button></div>');
  else if(action==='camera'||action==='gallery') { const input=action==='camera'?photoInput:galleryInput; overlay.hidden=true; input.value=''; input.click(); }
  else if(action==='today') { state.month=monthKey(new Date()); run(calendar); }
  else if(action==='back-day') backToDay();
  else if(action==='close-sheet') { overlay.hidden=true; state.searchSeq++; }
  else if(action==='add-food') foodSheet();
  else if(action==='create-food') createFoodForm();
  else if(action==='delete-ask') { document.querySelector('#delete-confirm').innerHTML='<div class="confirm-strip"><span>确定删除这一餐？</span><div class="row"><button data-action="delete-cancel">取消</button><button class="danger" data-action="delete-confirm">确定删除</button></div></div>'; }
  else if(action==='delete-cancel') document.querySelector('#delete-confirm').innerHTML='';
  else if(action==='delete-confirm') run(async()=>{ await api(`/api/meals/${encodeURIComponent(state.meal.id)}`,{method:'DELETE'}); backToDay(); showNotice('已删除这一餐'); });
  else if(action==='retry-recognition') run(async()=>{ await api(`/api/meals/${encodeURIComponent(state.meal.id)}/retry`,{method:'POST'}); state.pollCount=0; await loadMeal(state.meal.id); });
  else if(action==='save-meal') run(async()=>{ const items=state.items.map(i=>{const v=itemValues(i), item={name_raw:i.name_raw,name_norm:i.name_norm,grams:Number(i.grams)||0,method:i.method || '其他',manual:!!i.manual,kcal:v.kcal,protein:v.protein,fat:v.fat,carb:v.carb}; if(i.food_id!=null)item.food_id=i.food_id; return item;}); await api(`/api/meals/${encodeURIComponent(state.meal.id)}`,json('PATCH',{items})); backToDay(); showNotice('已保存'); });
});
overlay.addEventListener('click',event=>{ if(event.target.classList.contains('backdrop')) { overlay.hidden=true; state.searchSeq++; } });
document.addEventListener('input',event=>{
  const el=event.target;
  if(el.id==='food-search') { clearTimeout(state.searchTimer); const q=el.value.trim(), seq=++state.searchSeq; if(!q) { overlay.querySelector('#food-results').textContent='输入名称搜索食物库'; return; } state.searchTimer=setTimeout(()=>run(()=>searchFoods(q,seq)),300); }
  if(el.dataset.grams!==undefined) { const i=state.items[Number(el.dataset.grams)]; i.grams=Math.max(0,Number(el.value)||0); if(i.manual&&!i.gramsNoticeShown){i.gramsNoticeShown=true;showNotice('克数已改，热量未跟着变');} const v=itemValues(i), meta=el.closest('.item').querySelector('.item-meta'); meta.textContent=`${kcal(v.kcal)} kcal · 蛋白 ${protein(v.protein)} g${i.is_oil?' · 烹调油':''}${i.manual?' · 手动':''}`; const sum=totals(), bar=view.querySelector('.save-bar'); if(bar){bar.querySelector('strong').textContent=`${kcal(sum.kcal)} kcal`; bar.querySelector('small').textContent=`区间 ${kcal(sum.kcal*.85)}–${kcal(sum.kcal*1.15)} · 蛋白 ${protein(sum.protein)} g`; } }
});
document.addEventListener('change',event=>{ const el=event.target; if(el.dataset.method!==undefined)state.items[Number(el.dataset.method)].method=el.value; });
document.addEventListener('submit',event=>{
  event.preventDefault(); const form=event.target;
  if(form.id==='item-form') { const f=new FormData(form), i=state.items[Number(form.dataset.index)], name=String(f.get('name')).trim(); if(!name){showNotice('请填写名称');return;} if(name!==i.name_raw){i.name_raw=name;i.name_norm=name;} i.grams=Number(f.get('grams')); i.manual=true; i.baseGrams=i.grams; i.baseKcal=Number(f.get('kcal')); i.baseProtein=Number(f.get('protein')); i.baseFat=Number(f.get('fat')); i.baseCarb=Number(f.get('carb')); i.gramsNoticeShown=false; overlay.hidden=true; renderMeal(); }
  if(form.id==='targets-form') run(async()=>{const f=new FormData(form), body={}; ['kcal','protein_g','carb_g','fat_g'].forEach(k=>body[k]=Number(f.get(k))); await api('/api/targets',json('PUT',body)); state.targets=body; showNotice('已更新');});
  if(form.id==='food-form') run(async()=>{const f=new FormData(form), body={name:String(f.get('name')).trim(),category:String(f.get('category')).trim()}; ['kcal100','protein100','fat100','carb100'].forEach(k=>body[k]=Number(f.get(k))); if(!body.name||!body.category){showNotice('请填写名称和分类');return;} const created=await api('/api/foods',json('POST',body)); let food=created?.id!=null?{...body,...created}:null; if(!food){const found=await api(`/api/foods/search?q=${encodeURIComponent(body.name)}&limit=20`); food=(found.items||[]).find(i=>i.name===body.name);} if(!food){showNotice('食物已创建，请搜索后加入');foodSheet(state.replace);return;} await chooseFood(food);});
});
function uploadFile(file) { if(!file)return; const date=state.page==='day'?state.date:dateKey(new Date()), now=new Date(), time=`${String(now.getHours()).padStart(2,'0')}:${String(now.getMinutes()).padStart(2,'0')}:${String(now.getSeconds()).padStart(2,'0')}`; const form=new FormData(); form.append('photo',file); form.append('eaten_at',`${date}T${time}`); run(async()=>{showNotice('正在上传照片…'); const result=await api('/api/meals',{method:'POST',body:form}); state.date=date; await openMeal(result.id);}); }
[photoInput,galleryInput].forEach(input=>input.addEventListener('change',()=>uploadFile(input.files[0])));
view.addEventListener('dragover',event=>{if(state.page==='day' && window.innerWidth>640 && event.target.closest('.empty-state')){event.preventDefault();}});
view.addEventListener('drop',event=>{if(state.page==='day' && window.innerWidth>640 && event.target.closest('.empty-state')){event.preventDefault();uploadFile(event.dataTransfer.files[0]);}});
let touchStartX=0, touchStartY=0;
view.addEventListener('touchstart',event=>{touchStartX=event.changedTouches[0].clientX;touchStartY=event.changedTouches[0].clientY;},{passive:true});
view.addEventListener('touchend',event=>{if(state.page!=='calendar')return; const dx=event.changedTouches[0].clientX-touchStartX,dy=event.changedTouches[0].clientY-touchStartY; if(Math.abs(dx)>70&&Math.abs(dx)>Math.abs(dy)*1.5)shiftMonth(dx<0?1:-1);},{passive:true});
run(calendar);

if ('serviceWorker' in navigator) {
  let refreshing = false;
  const showServiceWorkerUpdate = registration => {
    if (document.querySelector('#sw-update-notice')) return;
    const bar = document.createElement('div');
    bar.id = 'sw-update-notice';
    bar.className = 'notice';
    bar.innerHTML = '<span>有新版本，点此刷新</span><button type="button">刷新</button>';
    bar.querySelector('button').addEventListener('click', () => {
      refreshing = true;
      registration.waiting?.postMessage({type: 'SKIP_WAITING'});
    });
    document.body.appendChild(bar);
  };
  navigator.serviceWorker.addEventListener('controllerchange', () => {
    if (refreshing) window.location.reload();
  });
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/static/sw.js').then(registration => {
      if (registration.waiting) showServiceWorkerUpdate(registration);
      registration.addEventListener('updatefound', () => {
        const worker = registration.installing;
        if (!worker) return;
        worker.addEventListener('statechange', () => {
          if (worker.state === 'installed' && navigator.serviceWorker.controller) {
            showServiceWorkerUpdate(registration);
          }
        });
      });
    }).catch(() => {});
  });
}
