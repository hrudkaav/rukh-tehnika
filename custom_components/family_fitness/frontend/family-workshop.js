/* One atomic family command, separate immutable runs for each participant. */
export const createFamilyWorkshop=({esc,icon})=>({
 familyTasks(){
  const groups=new Map();
  for(const t of this.data.tasks)if(t.group_id&&!groups.has(t.group_id))groups.set(t.group_id,t);
  return `<section class="panel family-workshop"><div class="section-title"><h2>${icon('family')} Завдання сім’ї</h2>${this.button('family-task-new','Вправа для всіх','','gold')}</div><p class="muted">Одна вправа — різні цілі для кожного учасника.</p>${[...groups.values()].map(t=>`<div class="admin-row"><span><strong>${esc(t.name)}</strong><small>${this.data.tasks.filter(x=>x.group_id===t.group_id).length} учасників</small></span>${this.button('family-task-edit','Налаштувати',`data-group="${t.group_id}"`)}</div>`).join('')||'<p class="muted">Створіть першу спільну вправу або виберіть «Для всіх» біля особистого завдання.</p>'}</section>`;
 },
 familyTaskForm(groupId=null,sourceId=null){
  const group=this.data.tasks.filter(t=>groupId&&t.group_id===groupId);
  const source=this.data.tasks.find(t=>t.id===sourceId),base=group[0]||source;
  this.familyEdit={groupId,sourceId};
  const mode=base?.repetitions?'sets':base?.kind||'sets';
  this.modal('Вправа для сім’ї',
   this.field('Назва вправи','name',base?.name||'','text','required maxlength="80"')+
   `<label>Пояснення<textarea name="description" maxlength="500">${esc(base?.description||'')}</textarea></label>`+
   this.select('Спосіб виконання','family-kind',[['sets','Підходи × повторення'],['count','Кількість / відстань'],['timer','Таймер, хвилини'],['check','Позначка «Виконано»']],mode)+
   this.field('Одиниця для кількості','family-unit',base?.unit||'разів','text','maxlength="20" required')+
   `<div class="family-matrix">${this.data.profiles.map(p=>{
    const t=group.find(t=>t.profile_id===p.id)||(source?.profile_id===p.id?source:null),enabled=groupId?!!t:true;
    return `<fieldset class="member-goal" data-member="${p.id}"><legend>${esc(p.name)}</legend><label class="check-label"><input type="checkbox" name="member-enabled" ${enabled?'checked':''}> Призначити</label>${this.field('Ціль / підходів','member-target',t?.target||base?.target||3,'number','min="0.01" max="10000" step="0.01" required')}${this.field('Повторень у підході','member-reps',t?.repetitions||base?.repetitions||10,'number','min="1" max="1000" step="1" required')}</fieldset>`;
   }).join('')}</div>`+
   this.select('Спільний розклад','family-schedule',[['daily','Щодня'],['days','Вибрані дні'],['weekly','Кілька разів на тиждень']],base?.schedule||'daily')+
   `<fieldset data-family-days><legend>Дні тижня</legend><div class="weekdays">${['Пн','Вт','Ср','Чт','Пт','Сб','Нд'].map((label,i)=>`<label><input name="family-days" type="checkbox" value="${i}" ${(base?.days||[0,1,2,3,4,5,6]).includes(i)?'checked':''}>${label}</label>`).join('')}</div></fieldset>`+
   this.field('Виконань за тиждень','family-weekly',base?.weekly_goal||3,'number','min="1" max="7" step="1" required')+
   this.field('Винагорода кожному: XP / монети','family-reward',base?.reward??10,'number','min="0" max="1000" step="1" required')+
   `<label class="check-label"><input type="checkbox" name="family-approval" ${base?.approval?'checked':''}> Потрібне підтвердження батьків</label><p class="muted">Підходи відмічаються окремо. Зміни стосуються наступних виконань; уже початі зберігають свої умови. Вимкнення учасника прибере його майбутні завдання цієї групи, історія залишиться.</p>`,'family-task');
  const form=this.shadowRoot.querySelector('form[data-form=family-task]');
  form.querySelector('[type=submit]').textContent='Зберегти для всіх';
  // Kind changes after assignment need a new group so old timers and runs stay coherent.
  if(groupId)form.elements['family-kind'].disabled=true;
  this.updateFamilyFields();
 },
 updateFamilyFields(){
  const form=this.shadowRoot.querySelector('form[data-form=family-task]');if(!form)return;
  const kind=form.elements['family-kind'].value,schedule=form.elements['family-schedule'].value;
  for(const member of form.querySelectorAll('[data-member]')){
   const enabled=member.querySelector('[name=member-enabled]').checked;
   for(const [name,show] of [['member-target',kind!=='check'],['member-reps',kind==='sets']]){
    const input=member.querySelector(`[name=${name}]`);input.disabled=!enabled||!show;input.closest('label').hidden=!show;
    if(name==='member-target'){input.closest('label').firstChild.textContent=kind==='sets'?'Підходів':kind==='timer'?'Хвилин':'Кількість / відстань';input.step=kind==='sets'?'1':'0.01';input.min=kind==='sets'?'1':'0.01';}
   }
  }
  const unit=form.elements['family-unit'];unit.disabled=kind!=='count';unit.closest('label').hidden=kind!=='count';
  const days=form.querySelector('[data-family-days]');days.hidden=schedule!=='days';days.querySelectorAll('input').forEach(x=>x.disabled=schedule!=='days');
  const weekly=form.elements['family-weekly'];weekly.disabled=schedule!=='weekly';weekly.closest('label').hidden=schedule!=='weekly';
 },
 async submitFamily(form){
  const kind=form.elements['family-kind'].value,fd=new FormData(form),members=[];
  for(const node of form.querySelectorAll('[data-member]'))if(node.querySelector('[name=member-enabled]').checked){
   members.push({profile_id:node.dataset.member,target:kind==='check'?1:Number(node.querySelector('[name=member-target]').value),repetitions:kind==='sets'?Number(node.querySelector('[name=member-reps]').value):0});
  }
  return this.act('tasks_save_family',{name:fd.get('name'),description:fd.get('description'),kind:kind==='sets'?'count':kind,
   unit:kind==='sets'?'підходів':kind==='timer'?'хв':kind==='count'?fd.get('family-unit'):'раз',
   schedule:fd.get('family-schedule'),days:fd.getAll('family-days').map(Number),weekly_goal:Number(fd.get('family-weekly')||3),
   reward:Number(fd.get('family-reward')),approval:fd.has('family-approval'),members,
   ...(this.familyEdit.groupId?{group_id:this.familyEdit.groupId}:{}),...(this.familyEdit.sourceId?{source_task_id:this.familyEdit.sourceId}:{})},'Спільну вправу збережено для сім’ї');
 },
});
