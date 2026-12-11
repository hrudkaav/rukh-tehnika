/* Рух - ТЕХНіКА. Local HA panel. No external scripts, fonts or analytics. */
const BASE = new URL('.', import.meta.url).pathname;
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const paths = {
 home:'M3 11 12 3l9 8v10h-6v-6H9v6H3Z',
 tasks:'M9 5H5v16h14V5h-4M9 3h6v4H9ZM8 13l3 3 5-6',
 family:'M16 21v-2a4 4 0 0 0-8 0v2M12 4a4 4 0 1 0 0 8 4 4 0 0 0 0-8ZM3 21v-2a4 4 0 0 1 3-4m15 6v-2a4 4 0 0 0-3-4',
 shop:'M3 9h18l-2-6H5ZM4 9v12h16V9M9 21v-7h6v7',
 trophy:'M8 3h8v8a4 4 0 0 1-8 0ZM8 5H4v3a4 4 0 0 0 4 4m8-7h4v3a4 4 0 0 1-4 4m-4 3v6m-4 0h8',
 coin:'M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20Zm0 4 2 4 4 .5-3 3 .7 4.5-3.7-2-3.7 2 .7-4.5-3-3L10 10Z',
 play:'m8 4 12 8-12 8Z',pause:'M7 4h3v16H7ZM14 4h3v16h-3Z',
 check:'m5 12 4 4L20 5',plus:'M12 4v16M4 12h16', close:'m5 5 14 14M19 5 5 19',
 brush:'m14 3 7 7-9 9-7-7ZM5 13c-5 2 0 8-3 8 9 2 8-6 6-6',
 settings:'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8ZM9 2h6l1 4 4 1 2 5-3 3 1 4-5 3-3-3-4 1-3-5 3-3-1-4Z',
 island:'M2 18q10-6 20 0M13 17V6m0 2Q8 2 4 7m9 1q6-7 9-1M13 8q0-6 4-6',
 timer:'M9 2h6m-3 0v3m7 0 2 2M12 6a8 8 0 1 0 0 16 8 8 0 0 0 0-16Zm0 3v5l3 2',
 walk:'m12 8-3 6-4 2m7-8 4 5h4M10 14l5 3 1 5M10 14l-2 8M15 2a2 2 0 1 0 0 4 2 2 0 0 0 0-4Z',
 menu:'M3 6h18M3 12h18M3 18h18', arrow:'m9 5 7 7-7 7', back:'m15 5-7 7 7 7',
 leaf:'M20 3C4 1 1 13 9 19 17 23 22 12 20 3ZM4 22 17 7',
};
const icon = (name, cls='') => `<svg class="icon ${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[name]||paths.tasks}"/></svg>`;
const fmt = n => Number(n || 0).toLocaleString('uk-UA', {maximumFractionDigits:1});
const dateLabel = day => new Date(`${day}T12:00:00`).toLocaleDateString('uk-UA',{day:'numeric',month:'long'});

// getRandomValues works on local HTTP too; randomUUID requires a secure context.
const createRequestId = () => {
 const bytes = new Uint8Array(16);globalThis.crypto.getRandomValues(bytes);
 bytes[6]=(bytes[6]&15)|64;bytes[8]=(bytes[8]&63)|128;
 return [...bytes].map(b=>b.toString(16).padStart(2,'0')).join('');
};

class FamilyFitnessPanel extends HTMLElement {
 constructor() {
  super(); this.attachShadow({mode:'open'});
  this.tab='home'; this.scene='room'; this.shopFilter=null; this.profileId=null; this.busy=false; this.online=true; this.decorating=false;
  this.shadowRoot.innerHTML=`<link rel="stylesheet" href="${BASE}style.css"><div class="app"></div><div class="overlay" hidden></div><div class="toast" role="status" aria-live="polite"></div>`;
  this.shadowRoot.addEventListener('click', e=>this.click(e));
  this.shadowRoot.addEventListener('submit', e=>this.submit(e));
  this.shadowRoot.addEventListener('change', e=>this.change(e));
  this._ready=()=>{this.online=true;this.refresh();};
  this._offline=()=>{this.online=false;this.render();};
  this._visibility=()=>{if(!document.hidden)this.refresh();};
 }
 set hass(hass) {
  this._hass=hass;
  if(this.isConnected && this._connection!==hass.connection) this.connect();
 }
 connectedCallback() {
  this._timer=setInterval(()=>this.tick(),1000);
  document.addEventListener('visibilitychange',this._visibility);
  this.render(); if(this._hass)this.connect();
 }
 disconnectedCallback() {
  clearInterval(this._timer);clearTimeout(this._toastTimer);
  document.removeEventListener('visibilitychange',this._visibility);this.disconnect();
 }
 disconnect() {
  this._unsubscribe?.();this._unsubscribe=null;
  this._connection?.removeEventListener?.('ready',this._ready);
  this._connection?.removeEventListener?.('disconnected',this._offline);
  this._connection=null;this._generation=(this._generation||0)+1;
 }
 async connect() {
  this.disconnect();const generation=this._generation;
  this._connection=this._hass.connection;
  this._connection?.addEventListener?.('ready',this._ready);
  this._connection?.addEventListener?.('disconnected',this._offline);
  await this.refresh();
  try {
   const unsubscribe=await this._connection.subscribeMessage(s=>{this.online=true;this.receive(s);},{type:'family_fitness/subscribe'});
   if(generation!==this._generation){unsubscribe();return;} this._unsubscribe=unsubscribe;
  } catch(e){this.message(e.message||'Не вдалося підписатися на оновлення.');}
 }
 async refresh() {
  if(!this._hass)return;
  try{const state=await this._hass.callWS({type:'family_fitness/state'});this.online=true;this.loadError=null;this.receive(state);}
  catch(e){this.online=false;this.loadError=e.message||'Немає зв’язку з HA.';this.render();}
 }
 receive(state) {
  this.data=state;this.offset=Date.parse(state.now)-Date.now();
  if(!state.profiles.some(p=>p.id===this.profileId))this.profileId=state.profiles.find(p=>p.own)?.id||state.profiles[0]?.id;
  this.render();this.tick();
 }
 get profile(){return this.data?.profiles.find(p=>p.id===this.profileId);}
 get writable(){return !!this.profile && (this.profile.own || (this.data.parent && this.manageGuest));}
 get disabled(){return this.busy||!this.online;}
 button(action,content,extra='',cls=''){
  return `<button type="button" class="${cls}" data-action="${action}" ${extra} ${(this.busy||(!this.online&&!['refresh','close','tab','scene','shop-filter','menu','visit','my-home'].includes(action)))?'disabled':''}>${content}</button>`;
 }
 art(item,cls='',style='') {
  if(!item)return '';
  const col=item.sprite%item.cols,row=Math.floor(item.sprite/item.cols);
  return `<span class="sprite ${cls}" style="background-image:url('${BASE}assets/${item.sheet}');background-size:${item.cols*100}% ${item.rows*100}%;background-position:${col*100/(item.cols-1)}% ${row*100/(item.rows-1)}%;${style}"></span>`;
 }
 avatar(p,cls='') {return `<span class="avatar ${cls}">${this.art({sprite:p?.avatar||0,cols:2,rows:2,sheet:'avatars.png'})}</span>`;}
 runFor(t){return this.data.runs.find(r=>r.id===t.run_id);}
 runArgs(t){const r=this.runFor(t);return r?{run_id:r.id}:{task_id:t.id};}
 render() {
  const root=this.shadowRoot.querySelector('.app');
  if(!this.data){root.innerHTML=`<div class="loading">${icon('home')}<h1>Рух - ТЕХНіКА</h1><p>${esc(this.loadError||'Відкриваємо вашу оселю…')}</p>${this.button('refresh','Спробувати ще')}</div>`;return;}
  const p=this.profile;
  const title={home:'Мій затишок',tasks:'Мої завдання',family:'Наша сім’я',shop:'Крамниця',admin:'Батьківська майстерня'}[this.tab];
  root.innerHTML=`<div class="shell">
   <header><div class="brand">${this.button('menu',icon('menu'),'aria-label="Меню Home Assistant"','bare')}<div><div class="eyebrow">РУХ - ТЕХНіКА</div><h1>${title}</h1></div></div><div class="header-actions">${this.data.parent?this.button('admin',icon('settings'),'aria-label="Батьківські налаштування"','round'):''}</div></header>
   ${!this.online?'<div class="notice danger">Немає зв’язку з HA. Зміни тимчасово недоступні.</div>':''}
   ${p?`<section class="profile-bar">${this.avatar(p)}<div class="profile-name"><strong>${esc(p.name)}</strong><span class="level">Рівень ${p.level}</span></div><div class="experience"><div><span>Досвід</span><b>${Math.max(0,p.xp)%100} / 100 XP</b></div><div class="progress xp"><i style="width:${Math.max(0,p.xp)%100}%"></i></div></div><div class="wallet">${icon('coin')}<strong>${fmt(p.coins)}</strong><span>${p.coins<0?'борг':'монет'}</span></div></section>`:''}
   ${p&&!p.own?`<div class="visit-note">${icon('family')}<span>${this.manageGuest?'Керування профілем':'У гостях'} · ${esc(p.name)}</span>${this.data.parent?this.button('manage',this.manageGuest?'Лише перегляд':'Керувати','','small'):''}${this.data.profiles.some(x=>x.own)?this.button('my-home','До себе','','small bare'):''}</div>`:''}
   <main>${p?this.content():`<div class="empty"><h2>Створіть перший профіль</h2>${this.data.parent?this.button('profile-new','Додати профіль','','gold'):''}</div>`}</main>
   <nav aria-label="Розділи гри">${[['home','Дім','home'],['tasks','Завдання','tasks'],['family','Сім’я','family'],['shop','Крамниця','shop']].map(([t,label,i])=>this.button('tab',`${icon(i)}<span>${label}</span>`,`data-tab="${t}" aria-current="${t===this.tab?'page':'false'}"`,this.tab===t?'selected':'')).join('')}</nav>
   <footer>Власний світ — крок за кроком <span>α ${esc(this.data.version)}</span></footer>
  </div>`;
 }
 content(){
  if(this.tab==='home')return `<div class="home-grid"><section class="home-world">${this.world()}</section><section class="home-quests"><div class="section-title"><h2>${icon('tasks')} Завдання на сьогодні</h2><span>${dateLabel(this.data.day)}</span></div>${this.taskList(false)}${this.leaderboard(true)}</section></div>`;
  if(this.tab==='tasks')return `<div class="section-title"><h2>${icon('tasks')} Особистий план</h2><span>${dateLabel(this.data.day)}</span></div><div class="notice">Мета — регулярність. Відпочинок і хворобу можна позначити без втрати заробленого.</div>${this.taskList(true)}${this.history()}`;
  if(this.tab==='family')return `${this.leaderboard(false)}<div class="section-title"><h2>Зазирнути в гості</h2><span>Кожен будує по-своєму</span></div><div class="family-grid">${this.data.profiles.map(p=>`<article class="panel person">${this.avatar(p,'large')}<h3>${esc(p.name)}</h3><p>Рівень ${p.level} · ${fmt(p.points)} очок тижня</p><p class="muted">Сьогодні: ${p.plan.done} / ${p.plan.total}${p.plan.skipped?` · пропущено ${p.plan.skipped}`:''}</p>${this.button('visit',`${icon('home')} До оселі`,`data-id="${p.id}"`,'gold')}</article>`).join('')}</div>`;
  if(this.tab==='shop')return this.shop();
  return this.admin();
 }
 world(){
  const p=this.profile,scene=this.scene,items=Object.fromEntries(this.data.catalog.map(i=>[i.id,i]));
  const slots=this.data.slots[scene],layout=p.layout[scene];
  return `<div class="world panel"><div class="world-heading"><span>${scene==='room'?'Тепло починається вдома':'Твій маленький острів'}</span><div class="segmented">${this.button('scene',`${icon('home')} Кімната`,'data-scene="room"',scene==='room'?'active':'')}${this.button('scene',`${icon('island')} Острів`,'data-scene="island"',scene==='island'?'active':'')}</div></div>
   <div class="scene ${scene}" style="background-image:url('${BASE}assets/${scene}-base.png')" role="group" aria-label="${scene==='room'?'Кімната':'Острів'} ${esc(p.name)}">
   ${scene==='room'?`<div class="wall-finish finish-${esc(p.finish?.wall||'warm')}"></div><div class="floor-finish finish-${esc(p.finish?.floor||'oak')}"></div>`:''}
   ${Object.entries(slots).map(([id,s])=>{
    const item=items[layout[id]],coords=`left:${s.x}%;top:${s.y}%;width:${s.w}%;z-index:${s.layer};`;
    return `${item?this.art(item,`piece kind-${item.kind}`,coords):''}${this.decorating&&this.writable?this.button('slot',`${icon('plus')}<span>${esc(s.label)}</span>`,`data-slot="${id}" style="left:${s.x}%;top:${s.y}%;"`,'slot-target'):''}`;
   }).join('')}
   ${this.art({sprite:p.avatar,cols:2,rows:2,sheet:'avatars.png'},'piece hero',`left:${scene==='room'?61:52}%;top:${scene==='room'?79:70}%;width:${scene==='room'?22:15}%;z-index:5;`)}
   </div><div class="world-bottom">${this.writable?this.button('decorate',`${icon('brush')} ${this.decorating?'Готово':'Прикрасити'}`,'','gold decorate'): '<span class="muted">Оселя відкрита для гостей</span>'}<p>${this.decorating?'Вибери місце — приміряй предмет зі своєї колекції.':'Трохи руху сьогодні — більше затишку завтра.'}</p>${this.decorating&&this.writable&&scene==='room'?`<div class="finish-controls">${this.select('Відтінок стін','finish-wall',[['warm','Теплий'],['lavender','Лаванда'],['sage','Шавлія']],p.finish?.wall||'warm')}${this.select('Деревина підлоги','finish-floor',[['oak','Дуб'],['honey','Медова'],['dark','Темна']],p.finish?.floor||'oak')}</div>`:''}</div></div>`;
 }
 taskList(all){
  const tasks=this.data.tasks.filter(t=>t.profile_id===this.profileId && (all||t.due));
  if(!tasks.length)return `<div class="panel empty">${icon('leaf')}<h3>${this.writable?'Почнемо з маленького кроку':'Затишного відпочинку!'}</h3><p>${this.data.parent?'Додайте персональні завдання в батьківській майстерні.':'Ваші завдання з’являться після налаштування батьками.'}</p>${this.data.parent?this.button('task-new','Додати завдання','','gold'):''}</div>`;
  return `<div class="task-list">${tasks.map(t=>this.taskCard(t)).join('')}</div>`;
 }
 taskCard(task){
  const r=this.runFor(task),t=r?.terms||task,status=r?.status||'ready';
  const done=status==='approved',pending=status==='pending',skipped=status==='skipped';
  const weeklyDone=task.schedule==='weekly'&&task.weekly_done+task.weekly_pending>=task.weekly_goal&&!r;
  const value=t.kind==='timer'?((r?.elapsed_now||0)/60):(r?.progress||0);
  const percent=done||pending?100:t.kind==='check'?0:Math.min(100,value/t.target*100);
  const label=done?'Виконано':pending?'Чекає підтвердження':skipped?`Пропуск: ${r.reason}`:weeklyDone?'Ціль тижня закрита':t.kind==='check'?'Готові до маленької перемоги?':`${fmt(value)} / ${fmt(t.target)} ${t.unit}`;
  const active=r?.started;
  return `<article class="task-card ${done?'completed':''}" data-card="${task.id}"><div class="task-icon ${t.kind}">${icon(t.kind==='timer'?'timer':t.kind==='count'?'walk':'check')}</div><div class="task-main"><div class="task-title"><h3>${esc(t.name)}</h3><span class="reward">${icon('coin')} +${t.reward}</span></div><div class="task-status" ${t.kind==='timer'&&!done&&!pending?`data-clock="${task.id}"`:''}>${esc(label)}</div><div class="progress"><i ${t.kind==='timer'&&!done&&!pending?`data-bar="${task.id}"`:''} style="width:${percent}%"></i></div>${task.schedule==='weekly'?`<div class="muted week-line">За тиждень ${task.weekly_done} / ${task.weekly_goal}${task.weekly_pending?` · очікує ${task.weekly_pending}`:''} · бонус +20</div>`:''}${r?.reason&&status==='rejected'?`<div class="reason">${esc(r.reason)}</div>`:''}</div>
  <div class="task-actions">${this.writable&&task.due&&!weeklyDone?done?icon('check'):pending?'<span class="pill">Очікує</span>':skipped?this.button('run','Відновити',`data-cmd="reopen" data-task="${task.id}"`,'small'): `${t.kind==='timer'?this.button('run',icon(active?'pause':'play'),`data-cmd="${active?'pause':'start'}" data-task="${task.id}" aria-label="${active?'Пауза':'Почати'} ${esc(t.name)}"`,'round'):''}${t.kind==='count'?`${this.button('count','−',`data-task="${task.id}" data-delta="-1" aria-label="Зменшити кількість"`,'round')}${this.button('count','+',`data-task="${task.id}" data-delta="1" aria-label="Додати один"`,'round')}${this.button('quantity','Ввести',`data-task="${task.id}"`,'small bare')}`:''}${this.button('finish',t.kind==='check'?'Виконано':icon('check'),`data-task="${task.id}" aria-label="Підтвердити ${esc(t.name)}"`,'gold small')}${this.button('skip','Пропустити',`data-task="${task.id}"`,'small bare')}`:done?icon('check'):''}</div></article>`;
 }
 leaderboard(compact){
  return `<section class="panel leaderboard"><div class="section-title"><h2>${icon('trophy')} Рейтинг тижня</h2>${!compact?`<span>Від ${dateLabel(this.data.week)}</span>`:''}</div><div class="scores">${this.data.profiles.map(p=>this.button('visit',`${this.avatar(p)}<div><strong>${fmt(p.points)}</strong><span>${esc(p.name)}</span></div><small>${p.rank}</small>`,`data-id="${p.id}" aria-label="Оселя ${esc(p.name)}, ${p.points} очок"`,p.rank===1?'leader':'')).join('')}</div>${!compact?'<p class="muted">Покупки не впливають на рейтинг. За однакових очок — спільне місце. Основний план: до 30 очок на день.</p>':''}</section>`;
 }
 shop(){
  const p=this.profile;
  return `<div class="section-title"><h2>${icon('shop')} Затишок на твій смак</h2><span>${p.inventory.length} / ${this.data.catalog.length} у колекції</span></div><div class="segmented shop-switch">${this.button('scene','Кімната','data-scene="room"',this.scene==='room'&&this.shopFilter!=='pets'?'active':'')}${this.button('scene','Острів','data-scene="island"',this.scene==='island'&&this.shopFilter!=='pets'?'active':'')}${this.button('shop-filter','Тваринки','data-filter="pets"',this.shopFilter==='pets'?'active':'')}</div><div class="shop-grid">${this.data.catalog.filter(i=>this.shopFilter==='pets'?i.kind==='pet':i.scene===this.scene).map(i=>{
   const owned=p.inventory.includes(i.id),locked=p.level<i.level;
   return `<article class="panel shop-item">${this.art(i,'product')}<h3>${esc(i.name)}</h3><p>${owned?'<span class="owned">У колекції</span>':locked?`Відкриється · рівень ${i.level}`:`${icon('coin')} ${i.price} монет`}</p>${owned?this.button('use','Розмістити',`data-item="${i.id}"`,this.writable?'':'hidden'):this.writable?this.button('buy',locked?'Ще попереду':`${p.coins<i.price?'Накопичуємо':i.price===0?'Забрати безкоштовно':'Придбати'}`,`data-item="${i.id}" ${locked||p.coins<i.price?'disabled':''}`,'gold'):''}</article>`;
  }).join('')}</div>`;
 }
 history(){
  const entries=this.data.ledger.filter(e=>e.profile_id===this.profileId).slice(-15).reverse();
  return `<section class="panel history"><h2>Останні події</h2>${entries.length?entries.map(e=>`<div><span>${esc(e.label)}<small>${new Date(e.at).toLocaleString('uk-UA')}</small></span><b>${e.coins?`${e.coins>0?'+':''}${e.coins} ◉`:''}</b></div>`).join(''):'<p class="muted">Тут почнеться ваша історія.</p>'}</section>`;
 }
 admin(){
  if(!this.data.parent)return '<div class="notice">Потрібні батьківські права.</div>';
  const pending=this.data.runs.filter(r=>r.status==='pending');
  const old=this.data.runs.filter(r=>r.date!==this.data.day&&['active','ready','rejected'].includes(r.status));
  const p=this.profile;
  const tasks=this.data.tasks.filter(t=>t.profile_id===p.id);
  const budget=tasks.filter(t=>t.due).reduce((s,t)=>s+t.reward,0);
  return `<div class="admin-actions">${this.button('profile-new',`${icon('plus')} Профіль`,'','gold')}${this.button('task-new',`${icon('plus')} Завдання`,'','gold')}${this.button('adjust','Коригування монет')}${this.button('refresh',icon('arrow'),'aria-label="Оновити"','round')}</div>
   <section class="panel"><h2>Сімейні профілі</h2><div class="profile-list">${this.data.profiles.map(x=>`<div>${this.avatar(x)}<div><strong>${esc(x.name)}</strong><small>${x.role==='parent'?'Батьки':'Учасник'}${this.data.admin?(x.user_id?' · HA прив’язано':' · без прив’язки'):''}</small></div>${this.button('profile-edit','Змінити',`data-id="${x.id}"`,'small')}</div>`).join('')}</div></section>
   <section class="panel"><div class="section-title"><h2>Завдання · ${esc(p.name)}</h2>${this.button('examples','Додати 3 приклади','','small')}</div><p class="muted">План на сьогодні: ${budget} можливих очок до обмеження ${this.data.daily_cap}. Узгодьте однаковий бюджет для всіх. Приклади потребують ваших особистих цілей.</p>${tasks.map(t=>`<div class="admin-row"><span><strong>${esc(t.name)}</strong><small>${({check:'Позначка',timer:'Таймер',count:'Кількість'})[t.kind]} · ${t.schedule==='weekly'?`${t.weekly_goal} за тиждень`:t.schedule==='days'?'вибрані дні':'щодня'} · +${t.reward}</small></span>${this.button('task-edit','Змінити',`data-id="${t.id}"`,'small')}${this.button('task-archive','В архів',`data-id="${t.id}"`,'small bare')}</div>`).join('')||'<p>Завдань поки немає.</p>'}</section>
   <section class="panel"><h2>Очікують підтвердження · ${pending.length}</h2>${pending.map(r=>`<div class="admin-row"><span><strong>${esc(r.terms.name)}</strong><small>${esc(this.data.profiles.find(x=>x.id===r.profile_id)?.name)} · ${r.date}</small></span>${this.button('approval','Зарахувати',`data-id="${esc(r.id)}" data-cmd="approve"`,'gold small')}${this.button('approval','Відхилити',`data-id="${esc(r.id)}" data-cmd="reject"`,'small')}</div>`).join('')||'<p class="muted">Усі підтвердження опрацьовані.</p>'}</section>
   ${old.length?`<section class="panel"><h2>Таймери минулих днів</h2>${old.map(r=>`<div class="admin-row"><span>${esc(r.terms.name)} · ${r.date}</span>${this.button('old-pause','Пауза',`data-id="${esc(r.id)}"`,'small')}${this.button('old-finish','Підтвердити заняття',`data-id="${esc(r.id)}"`,'small gold')}</div>`).join('')}</section>`:''}
   <section class="panel"><h2>Зараховані виконання</h2>${this.data.runs.filter(r=>r.profile_id===p.id&&r.status==='approved').slice(-10).reverse().map(r=>`<div class="admin-row"><span>${esc(r.terms.name)}<small>${r.date}</small></span>${this.button('revoke','Виправити',`data-id="${esc(r.id)}"`,'small')}</div>`).join('')||'<p class="muted">Зарахувань поки немає.</p>'}</section>${this.history()}`;
 }
 tick(){
  if(!this.data)return;
  for(const el of this.shadowRoot.querySelectorAll('[data-clock]')){
   const task=this.data.tasks.find(t=>t.id===el.dataset.clock),r=this.runFor(task),t=r?.terms||task;
   const seconds=Math.min(t.target*60,(r?.elapsed||0)+(r?.started?Math.max(0,(Date.now()+this.offset-Date.parse(r.started))/1000):0));
   const remaining=Math.max(0,Math.ceil(t.target*60-seconds));
   el.textContent=`${String(Math.floor(remaining/60)).padStart(2,'0')}:${String(remaining%60).padStart(2,'0')} ${seconds>=t.target*60?'· можна підтвердити':'· залишилось'}`;
   this.shadowRoot.querySelector(`[data-bar="${task.id}"]`)?.style.setProperty('width',`${seconds/(t.target*60)*100}%`);
  }
 }
 message(message){
  const node=this.shadowRoot.querySelector('.toast');node.textContent=message;node.classList.add('visible');
  clearTimeout(this._toastTimer);this._toastTimer=setTimeout(()=>node.classList.remove('visible'),4200);
 }
 async act(command,args,success='Збережено',requestId=null){
  if(this.disabled)return false;this.busy=true;this.render();
  try{
   const id=requestId||createRequestId();
   const response=await this._hass.callWS({type:'family_fitness/action',command,args,request_id:id});
   this.receive(response.state);this.message(response.result?.pending?'Виконання чекає підтвердження':response.result?.reward?`Чудово! +${response.result.reward} XP та монет`:success);return true;
  }catch(e){const message=e.message||'Дію не збережено. Перевірте зв’язок.';this.message(message);const error=this.shadowRoot.querySelector('.form-error');if(error){error.textContent=message;error.hidden=false;}return false;}
  finally{this.busy=false;this.render();}
 }
 modal(title,body,form=null){
  const overlay=this.shadowRoot.querySelector('.overlay');overlay.hidden=false;
  overlay.innerHTML=`<section class="modal" role="dialog" aria-modal="true" aria-label="${esc(title)}"><div class="modal-heading"><h2>${esc(title)}</h2>${this.button('close',icon('close'),'aria-label="Закрити"','round')}</div><p class="form-error" role="alert" hidden></p>${form?`<form data-form="${form}">${body}<button class="gold submit" type="submit">Зберегти</button></form>`:body}</section>`;
  this._returnFocus=this.shadowRoot.activeElement;
  overlay.querySelector('input,select,button')?.focus();
  overlay.onkeydown=e=>{
   if(e.key==='Escape'){this.closeModal();return;}
   if(e.key==='Tab'){
    const focusable=[...overlay.querySelectorAll('button,input,select,textarea')].filter(x=>!x.disabled&&!x.hidden);
    const first=focusable[0],last=focusable.at(-1);
    if(e.shiftKey&&this.shadowRoot.activeElement===first){e.preventDefault();last?.focus();}
    else if(!e.shiftKey&&this.shadowRoot.activeElement===last){e.preventDefault();first?.focus();}
   }
  };
 }
 closeModal(){if(this.busy)return;this.shadowRoot.querySelector('.overlay').hidden=true;this._returnFocus?.focus();}
 field(label,name,value='',type='text',extra='') {return `<label>${label}<input name="${name}" type="${type}" value="${esc(value)}" ${extra}></label>`;}
 select(label,name,options,value){return `<label>${label}<select name="${name}">${options.map(([id,label])=>`<option value="${esc(id)}" ${String(value)===String(id)?'selected':''}>${esc(label)}</option>`).join('')}</select></label>`;}
 async profileForm(id){
  const p=this.data.profiles.find(p=>p.id===id);this.editProfile=id;
  let users=[];
  if(this.data.admin){try{users=await this._hass.callWS({type:'family_fitness/users'});}catch(e){this.message(e.message);return;}}
  this.modal(p?'Змінити профіль':'Новий учасник',this.field('Ім’я','name',p?.name||'','text','required maxlength="40"')+
   this.select('Герой','avatar',[[0,'Герой'],[1,'Героїня'],[2,'Хлопчик'],[3,'Дівчинка']],p?.avatar||0)+
   (this.data.admin?this.select('Користувач HA','user_id',[['','Поки без прив’язки'],...users.map(u=>[u.id,u.name])],p?.user_id||'')+
   this.select('Права у грі','role',[['member','Учасник'],['parent','Батьки']],p?.role||'member'):'<p class="muted">Прив’язки до HA та ролі налаштовує адміністратор HA.</p>'),'profile');
 }
 taskForm(id){
  const t=this.data.tasks.find(t=>t.id===id);this.editTask=id;
  this.modal(t?'Змінити завдання':'Особисте завдання',
   this.select('Для кого','profile_id',this.data.profiles.map(p=>[p.id,p.name]),t?.profile_id||this.profileId)+
   this.field('Назва','name',t?.name||'','text','required maxlength="80"')+
   `<label>Коротка інструкція<textarea name="description" maxlength="500">${esc(t?.description||'')}</textarea></label>`+
   this.select('Як виконуємо','kind',[['check','Позначка «Виконано»'],['timer','Таймер у хвилинах'],['count','Кількість / підходи / відстань']],t?.kind||'check')+
   `<div class="form-row" data-task-fields="target">${this.field('Ціль','target',t?.target||1,'number','min="0.01" max="10000" step="0.01" required')}${this.field('Одиниця','unit',t?.unit||'разів','text','required maxlength="20"')}</div>`+
   this.select('Розклад','schedule',[['daily','Щодня'],['days','Вибрані дні'],['weekly','Кілька разів на тиждень']],t?.schedule||'daily')+
   `<fieldset data-task-fields="days"><legend>Дні для розкладу «Вибрані дні»</legend><div class="weekdays">${['Пн','Вт','Ср','Чт','Пт','Сб','Нд'].map((label,i)=>`<label><input name="days" type="checkbox" value="${i}" ${(t?.days||[0,1,2,3,4,5,6]).includes(i)?'checked':''}>${label}</label>`).join('')}</div></fieldset>`+
   `<div class="form-row"><span data-task-fields="weekly">${this.field('Виконань на тиждень','weekly_goal',t?.weekly_goal||3,'number','min="1" max="7" step="1" required')}</span>${this.field('Винагорода XP / монети','reward',t?.reward??10,'number','min="0" max="1000" step="1" required')}</div>`+
   `<label class="check-label"><input name="approval" type="checkbox" ${t?.approval?'checked':''}> Потрібне підтвердження батьків</label><p class="muted">Таймер використовує хвилини. Зміни не переписують уже початі виконання; тижневі умови зберігаються до кінця поточного тижня.</p>`,'task');
  this.updateTaskFields();
 }
 slotForm(slotId,itemId=null){
  const slot=this.data.slots[this.scene][slotId],p=this.profile;
  this.editSlot=slotId;
  const items=this.data.catalog.filter(i=>p.inventory.includes(i.id)&&(i.scene===this.scene||i.scene==='both')&&slot.kinds.includes(i.kind));
  this.modal(slot.label,`<p class="muted">Виберіть предмет для попереднього перегляду. Зміна збережеться після «Поставити».</p><div class="inventory-grid">${items.map(i=>this.button('preview-item',`${this.art(i,'product')}<span>${esc(i.name)}</span>`,`data-item="${i.id}"`)).join('')||'<p>Сумісних предметів поки немає.</p>'}</div><div class="item-preview"></div>${this.button('remove-item','Прибрати предмет у колекцію','','small bare')}${this.button('open-shop','До крамниці','','small')}`);
  if(itemId)this.previewItem(itemId);
 }
 previewItem(id){
  const i=this.data.catalog.find(i=>i.id===id);this.previewId=id;
  this.shadowRoot.querySelector('.item-preview').innerHTML=`${this.art(i,'product')}<strong>${esc(i.name)}</strong>${this.button('place-item','Поставити сюди','','gold')}`;
 }
 async submit(event){
  event.preventDefault();if(this.disabled)return;
  const error=this.shadowRoot.querySelector('.form-error');if(error)error.hidden=true;
  const form=event.target,fd=new FormData(form),kind=form.dataset.form;let ok=false;
  const submit=form.querySelector('[type=submit]');if(submit)submit.disabled=true;
  try{
   if(kind==='profile'){
    const args={name:fd.get('name'),avatar:Number(fd.get('avatar'))};
    if(this.editProfile)args.id=this.editProfile;
    if(this.data.admin){args.user_id=fd.get('user_id');args.role=fd.get('role');}
    ok=await this.act('profile_save',args,'Профіль збережено');
   }else if(kind==='task'){
    const args=Object.fromEntries(fd);args.days=fd.getAll('days').map(Number);args.approval=fd.has('approval');
    for(const k of ['target','weekly_goal','reward'])args[k]=Number(args[k]??({target:1,weekly_goal:3,reward:10})[k]);
    if(args.kind==='timer')args.unit='хв';else if(args.kind==='check')args.unit='раз';
    if(this.editTask)args.id=this.editTask;
    ok=await this.act('task_save',args,'Завдання збережено');
   }else if(kind==='reason'){
    ok=await this.act(this.reasonCommand,{...this.reasonArgs,reason:fd.get('reason')});
   }else if(kind==='adjust'){
    ok=await this.act('adjust',{profile_id:fd.get('profile_id'),amount:Number(fd.get('amount')),reason:fd.get('reason')});
   }else if(kind==='quantity'){
    const t=this.data.tasks.find(t=>t.id===this.quantityTask),r=this.runFor(t);
    ok=await this.act('progress',{...this.runArgs(t),delta:Number(fd.get('quantity'))-(r?.progress||0)});
   }
   if(ok)this.closeModal();
  }finally{if(submit)submit.disabled=false;}
 }
 reason(command,args,title){
  this.reasonCommand=command;this.reasonArgs=args;
  this.modal(title,this.field('Причина','reason','','text','required maxlength="250"'),'reason');
 }
 updateTaskFields(){
  const form=this.shadowRoot.querySelector('form[data-form=task]');if(!form)return;
  const kind=form.elements.kind.value,schedule=form.elements.schedule.value;
  for(const [group,visible] of [['target',kind!=='check'],['days',schedule==='days'],['weekly',schedule==='weekly']]){
   const node=form.querySelector(`[data-task-fields="${group}"]`);node.hidden=!visible;
   node.querySelectorAll('input').forEach(input=>input.disabled=!visible);
  }
  form.elements.unit.disabled=kind!=='count';
  if(kind==='timer')form.elements.unit.value='хв';
 }
 change(event){
  if(event.target.name?.startsWith('finish-')){
   this.act('finish',{profile_id:this.profileId,surface:event.target.name.slice(7),value:event.target.value},'Оздоблення оновлено');return;
  }
  const form=event.target.closest('form');
  if(form?.dataset.form==='task')this.updateTaskFields();
 }
 async click(event){
  if(event.target===this.shadowRoot.querySelector('.overlay')){this.closeModal();return;}
  const node=event.target.closest?.('[data-action]');if(!node||node.disabled)return;
  const action=node.dataset.action,d=node.dataset;
  if(action==='menu'){this.dispatchEvent(new Event('hass-toggle-menu',{bubbles:true,composed:true}));return;}
  if(action==='close'){this.closeModal();return;}
  if(action==='refresh'){await this.refresh();return;}
  if(action==='tab'){this.tab=d.tab;this.decorating=false;this.render();return;}
  if(action==='scene'){this.shopFilter=null;this.scene=d.scene;this.render();return;}
  if(action==='admin'){this.tab='admin';this.render();return;}
  if(action==='visit'){this.profileId=d.id;this.manageGuest=false;this.tab='home';this.decorating=false;this.render();return;}
  if(action==='my-home'){this.profileId=this.data.profiles.find(p=>p.own)?.id;this.manageGuest=false;this.render();return;}
  if(action==='manage'){this.manageGuest=!this.manageGuest;this.render();return;}
  if(action==='decorate'){this.decorating=!this.decorating;this.render();return;}
  if(action==='profile-new'||action==='profile-edit'){await this.profileForm(d.id);return;}
  if(action==='task-new'||action==='task-edit'){this.taskForm(d.id);return;}
  if(action==='task-archive'){
   this.modal('Перенести завдання в архів?',`<p>Історія виконань і зароблені винагороди збережуться.</p>${this.button('archive-confirm','В архів',`data-id="${d.id}"`,'gold')}`);return;
  }
  if(action==='archive-confirm'){if(await this.act('task_archive',{task_id:d.id}))this.closeModal();return;}
  if(action==='slot'){this.slotForm(d.slot);return;}
  if(action==='preview-item'){this.previewItem(d.item);return;}
  if(action==='place-item'||action==='remove-item'){
   if(await this.act('place',{profile_id:this.profileId,scene:this.scene,slot:this.editSlot,item_id:action==='place-item'?this.previewId:null},'Оселю оновлено'))this.closeModal();return;
  }
  if(action==='shop-filter'){this.shopFilter=d.filter;this.render();return;}
  if(action==='open-shop'){this.closeModal();this.tab='shop';this.render();return;}
  if(action==='use'){
   const i=this.data.catalog.find(i=>i.id===d.item);if(i.scene!=='both')this.scene=i.scene;this.tab='home';this.decorating=true;this.render();
   const slots=Object.entries(this.data.slots[this.scene]).filter(([,s])=>s.kinds.includes(i.kind));
   this.modal('Куди поставити?',`<div class="place-options">${slots.map(([id,s])=>this.button('choose-slot',s.label,`data-slot="${id}" data-item="${i.id}"`)).join('')}</div>`);return;
  }
  if(action==='choose-slot'){this.slotForm(d.slot,d.item);return;}
  if(action==='buy'){
   const i=this.data.catalog.find(i=>i.id===d.item);
   this.modal('Додати затишку?',`${this.art(i,'product big')}<h3>${esc(i.name)}</h3><p>Вартість: ${i.price} монет. Предмет залишиться у вашій колекції.</p>${this.button('buy-confirm',`Придбати за ${i.price} ◉`,`data-item="${i.id}"`,'gold')}`);return;
  }
  if(action==='buy-confirm'){if(await this.act('buy',{profile_id:this.profileId,item_id:d.item},'Предмет у колекції! Можна розмістити.'))this.closeModal();return;}
  if(action==='run'||action==='count'){
   const t=this.data.tasks.find(t=>t.id===d.task);
   await this.act(action==='count'?'progress':d.cmd,{...this.runArgs(t),...(action==='count'?{delta:Number(d.delta)}:{})});return;
  }
  if(action==='quantity'){
   const task=this.data.tasks.find(t=>t.id===d.task),r=this.runFor(task),t=r?.terms||task;this.quantityTask=task.id;
   this.modal('Ваш прогрес',this.field(`${esc(t.name)} · ${esc(t.unit)}`,'quantity',r?.progress||0,'number',`min="0" max="${t.target}" step="0.01" required`),'quantity');return;
  }
  if(action==='finish'){
   const task=this.data.tasks.find(t=>t.id===d.task),t=this.runFor(task)?.terms||task;this.finishTask=task.id;
   this.modal('Заняття виконано?',`<h3>${esc(t.name)}</h3><p>${esc(t.description)||'Підтвердіть фактичне виконання завдання.'}</p><p class="muted">${t.approval?'Після цього батьки зможуть зарахувати винагороду.':`Винагорода: ${t.reward} XP та ${t.reward} монет.`}</p>${this.button('finish-confirm','Так, я виконав / виконала','','gold')}`);return;
  }
  if(action==='finish-confirm'){const t=this.data.tasks.find(t=>t.id===this.finishTask);if(await this.act('complete',this.runArgs(t)))this.closeModal();return;}
  if(action==='skip'){const t=this.data.tasks.find(t=>t.id===d.task);this.reason('skip',this.runArgs(t),'Відпочинок, хвороба або інша причина');return;}
  if(action==='approval'){
   if(d.cmd==='reject')this.reason('reject',{run_id:d.id},'Що потрібно виправити?');
   else await this.act('approve',{run_id:d.id});return;
  }
  if(action==='revoke'){this.reason('revoke',{run_id:d.id},'Виправити помилкове зарахування');return;}
  if(action==='old-pause'){await this.act('pause',{run_id:d.id});return;}
  if(action==='old-finish'){
   this.modal('Зарахувати минуле заняття?',`<p>Підтвердіть, що заняття фактично відбулось. Винагорода належатиме дню початку завдання.</p>${this.button('old-confirm','Підтвердити',`data-id="${esc(d.id)}"`,'gold')}${this.button('old-skip','Позначити пропуск',`data-id="${esc(d.id)}"`,'small')}`);return;
  }
  if(action==='old-confirm'){if(await this.act('complete',{run_id:d.id}))this.closeModal();return;}
  if(action==='old-skip'){this.reason('skip',{run_id:d.id},'Причина пропуску минулого заняття');return;}
  if(action==='adjust'){
   this.modal('Коригування монет',this.select('Учасник','profile_id',this.data.profiles.map(p=>[p.id,p.name]),this.profileId)+this.field('Монети (+ або −)','amount',10,'number','min="-10000" max="10000" required')+this.field('Причина','reason','','text','required maxlength="250"')+'<p class="muted">Досвід і рейтинг не змінюються. Від’ємний баланс показує борг до наступних надходжень.</p>','adjust');return;
  }
  if(action==='examples'){
   this.modal('Три приклади завдань',`<p>Додамо розминку з таймером, прогулянку з позначкою та три підходи вправ. Відредагуйте цілі під учасника перед початком.</p>${this.button('examples-confirm','Додати приклади','','gold')}`);return;
  }
  if(action==='examples-confirm'){
   this.closeModal();
   for(const [name,kind,target,unit] of [['Приклад · Розминка','timer',5,'хв'],['Приклад · Прогулянка','check',1,'раз'],['Приклад · Мої вправи','count',3,'підходи']]){
    if(this.data.tasks.some(t=>t.profile_id===this.profileId&&t.name===name))continue;
    if(!await this.act('task_save',{profile_id:this.profileId,name,kind,target,unit,reward:10,schedule:'daily',approval:!this.profile.own,description:'Приклад: налаштуйте особисту ціль перед початком.'}))break;
   }return;
  }
 }
}
if(!customElements.get('family-fitness-panel'))customElements.define('family-fitness-panel',FamilyFitnessPanel);
