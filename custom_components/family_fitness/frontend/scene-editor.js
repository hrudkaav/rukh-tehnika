/* Transactional decoration draft. Coordinates are percentages of the source art. */
export const createSceneEditor=({esc,icon,resource})=>({
 startTouchAction(event){
  const node=event.target.closest?.('[data-action]');
  if(event.pointerType!=='touch'||!node||node.disabled||!['scene-save','scene-cancel','scene-add','scene-remove','scene-reset','scene-reset-confirm','scene-leave-save','scene-leave-discard','scene'].includes(node.dataset.action))return;
  this.touchAction={node,pointer:event.pointerId,x:event.clientX,y:event.clientY};
 },
 endTouchAction(event){
  const tap=this.touchAction;this.touchAction=null;
  if(!tap||tap.pointer!==event.pointerId||!tap.node.isConnected||tap.node.disabled||Math.hypot(tap.x-event.clientX,tap.y-event.clientY)>8)return;
  // Activate on release: mobile browsers may suppress a compatibility click
  // after a captured drag. Ignore the corresponding native click if it arrives.
  this.touchClickGuard={node:tap.node,at:Date.now()};this.click({target:tap.node});
 },
 ignoreTouchClick(event){
  return this.touchClickGuard&&event.pointerType!=='mouse'&&event.detail!==0&&Date.now()-this.touchClickGuard.at<800&&event.target.closest?.('[data-action]')===this.touchClickGuard.node;
 },
 beginScene(){
  const p=this.profile;
  this.sceneDraft={profileId:p.id,expected_revision:p.scene_revision,objects:JSON.parse(JSON.stringify(p.objects)),heroes:JSON.parse(JSON.stringify(p.heroes)),finish:{...p.finish}};
  this.decorating=true;this.selectedObject='hero';this.sceneError='';this.render();
 },
 projectPoint(scene,id,pos){
  const item=this.data.catalog.find(i=>i.id===id),kind=item?.kind;
  const poly=this.data.scene_zones[scene][kind==='wall'?'wall':'floor'];
  let inside=false,best=pos,dist=Infinity;
  for(let i=0;i<poly.length;i++){
   const [ax,ay]=poly[i],[bx,by]=poly[(i+1)%poly.length],dx=bx-ax,dy=by-ay;
   if((ay>pos.y)!==(by>pos.y)&&pos.x<(bx-ax)*(pos.y-ay)/(by-ay)+ax)inside=!inside;
   const t=Math.max(0,Math.min(1,((pos.x-ax)*dx+(pos.y-ay)*dy)/(dx*dx+dy*dy)));
   const x=ax+t*dx,y=ay+t*dy,d=(x-pos.x)**2+(y-pos.y)**2;
   if(d<dist){best={x,y};dist=d;}
  }
  return inside||dist<1e-8?pos:best;
 },
 objectPoint(id){return id==='hero'?this.sceneDraft.heroes[this.scene]:this.sceneDraft.objects[this.scene][id];},
 setObjectPoint(id,pos){
  const p=this.projectPoint(this.scene,id,pos);
  if(id==='hero')this.sceneDraft.heroes[this.scene]=p;else this.sceneDraft.objects[this.scene][id]=p;
  return p;
 },
 startDrag(event){
  if(!this.sceneDraft||!this.writable||this.disabled||event.button>0||event.isPrimary===false)return;
  const node=event.target.closest?.('[data-object]');if(!node)return;
  const id=node.dataset.object;this.selectedObject=id;
  const rect=node.closest('.scene').getBoundingClientRect(),point={...this.objectPoint(id)};
  this.drag={id,node,rect,point,x:event.clientX,y:event.clientY,pointer:event.pointerId};
  node.setPointerCapture(event.pointerId);
 },
 moveDrag(event){
  const d=this.drag;if(!d||event.pointerId!==d.pointer)return;
  const p=this.setObjectPoint(d.id,{x:d.point.x+(event.clientX-d.x)/d.rect.width*100,y:d.point.y+(event.clientY-d.y)/d.rect.height*100});
  d.node.style.left=p.x+'%';d.node.style.top=p.y+'%';
  d.node.style.zIndex=this.objectLayer(d.id,p);
 },
 endDrag(event){
  if(!this.drag||event.pointerId!==this.drag.pointer)return;
  if(event.type==='pointercancel')this.setObjectPoint(this.drag.id,this.drag.point);
  const id=this.drag.id;this.drag=null;
  // Keep the capture target and action buttons alive through touch completion.
  // Replacing the whole scene on pointerup can swallow the next mobile tap.
  for(const node of this.shadowRoot.querySelectorAll('[data-object]'))node.classList.toggle('object-selected',node.dataset.object===id);
  const point=this.objectPoint(id),object=this.shadowRoot.querySelector(`[data-object="${id}"]`);
  if(object){object.style.left=point.x+'%';object.style.top=point.y+'%';object.style.zIndex=this.objectLayer(id,point);}
  const controls=this.shadowRoot.querySelector('.position-controls');
  if(controls){
   controls.querySelector('[name=object-x]').value=point.x.toFixed(1);
   controls.querySelector('[name=object-y]').value=point.y.toFixed(1);
   controls.querySelector('[data-action=scene-remove]')?.remove();
   if(id!=='hero')controls.insertAdjacentHTML('beforeend',this.button('scene-remove','У колекцію','','small'));
  }
 },
 sceneKey(event){
  const node=event.target.closest?.('[data-object]');
  if(!this.sceneDraft||this.disabled||!node||!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(event.key))return;
  event.preventDefault();this.selectedObject=node.dataset.object;
  const p={...this.objectPoint(this.selectedObject)},step=event.shiftKey?5:1;
  if(event.key==='ArrowLeft')p.x-=step;if(event.key==='ArrowRight')p.x+=step;
  if(event.key==='ArrowUp')p.y-=step;if(event.key==='ArrowDown')p.y+=step;
  this.setObjectPoint(this.selectedObject,p);this.render();
  this.shadowRoot.querySelector(`[data-object="${this.selectedObject}"]`)?.focus();
 },
 objectLayer(id,pos){
  const kind=this.data.catalog.find(i=>i.id===id)?.kind;
  return kind==='rug'?2:kind==='wall'?3:100+Math.round(pos.y*10);
 },
 world(){
  const p=this.profile,scene=this.scene,draft=this.sceneDraft,view=draft||p,editing=!!draft;
  const draw=(id,pos)=>{
   const item=id==='hero'?{sprite:p.avatar,cols:2,rows:2,sheet:'avatars.png',kind:'hero',name:'Герой'}:this.data.catalog.find(i=>i.id===id);
   if(!item)return '';
   const width=this.data.scene_widths[item.kind]*(scene==='island'&&item.kind==='hero'?.7:scene==='island'&&item.kind==='pet'?.85:1);
   const style=`left:${pos.x}%;top:${pos.y}%;width:${width}%;z-index:${this.objectLayer(id,pos)};`;
   return `<button type="button" class="scene-object object-${item.kind} ${editing&&this.selectedObject===id?'object-selected':''}" data-action="scene-select" data-object="${id}" ${editing?'':'disabled'} style="${style}" aria-label="${esc(item.name)}${editing?' — перетягніть або рухайте стрілками':''}">${this.art(item,'object-art')}</button>`;
  };
  const selected=editing?this.objectPoint(this.selectedObject):null;
  const available=this.data.catalog.filter(i=>p.inventory.includes(i.id)&&(i.scene===scene||i.scene==='both'));
  return `<div class="world panel"><div class="world-heading"><span>${editing?'Твоя оселя — твої правила':scene==='room'?'Тепло починається вдома':'Твій маленький острів'}</span><div class="segmented">${this.button('scene',`${icon('home')} Кімната`,'data-scene="room"',scene==='room'?'active':'')}${this.button('scene',`${icon('island')} Острів`,'data-scene="island"',scene==='island'?'active':'')}</div></div>
   <div class="scene ${scene} ${editing?'scene-editing':''}" style="background-image:url('${resource('assets/'+scene+'-base.png')}')" role="group" aria-label="${scene==='room'?'Кімната':'Острів'} ${esc(p.name)}">
   ${scene==='room'?`<div class="wall-finish finish-${esc(view.finish.wall)}"></div><div class="floor-finish finish-${esc(view.finish.floor)}"></div>`:''}
   ${Object.entries(view.objects[scene]).map(([id,pos])=>draw(id,pos)).join('')}${draw('hero',view.heroes[scene])}</div>
   <div class="world-bottom">${this.writable?editing?`<div class="editor-actions">${this.button('scene-save','Зберегти','','gold')}${this.button('scene-cancel','Скасувати')}${this.button('scene-reset','Початкове розташування','','small bare')}</div>`:this.button('decorate',`${icon('brush')} Прикрасити`,'','gold decorate'):'<span class="muted">Оселя відкрита для гостей</span>'}
   ${editing?`<p>Перетягни предмет пальцем або мишкою. Можна вибрати його й рухати стрілками клавіатури.</p>${this.sceneError?`<p class="scene-save-error" role="alert">${esc(this.sceneError)}</p>`:''}
   ${selected?`<div class="position-controls">${this.field('Ліворуч / праворуч, %','object-x',selected.x.toFixed(1),'number','min="0" max="100" step="0.5"')}${this.field('Ближче / далі, %','object-y',selected.y.toFixed(1),'number','min="0" max="100" step="0.5"')}${this.selectedObject!=='hero'?this.button('scene-remove','У колекцію','','small'):''}</div>`:''}
   ${scene==='room'?`<div class="finish-controls">${this.select('Стіни','finish-wall',[['warm','Теплий'],['lavender','Лаванда'],['sage','Шавлія']],view.finish.wall)}${this.select('Підлога','finish-floor',[['oak','Дуб'],['honey','Медова'],['dark','Темна']],view.finish.floor)}</div>`:''}
   <h3 class="collection-title">Твоя колекція</h3><div class="editor-inventory">${available.map(i=>this.button('scene-add',`${this.art(i,'mini-product')}<span>${esc(i.name)}</span><small>${view.objects[scene][i.id]?'У сцені':'Поставити'}</small>`,`data-item="${i.id}"`,view.objects[scene][i.id]?'placed':'')).join('')}</div>`:'<p>Трохи руху сьогодні — більше затишку завтра.</p>'}</div></div>`;
 },
 async saveScene(){
  if(!this.sceneDraft)return false;
  const d=this.sceneDraft;
  const ok=await this.act('scene_save',{profile_id:d.profileId,expected_revision:d.expected_revision,objects:d.objects,heroes:d.heroes,finish:d.finish},'Оселю збережено');
  if(ok){this.sceneDraft=null;this.decorating=false;}else this.sceneError=this.lastError||'Збереження не вдалося. Чернетка залишилася.';
  this.render();return ok;
 },
 async sceneAction(action,d){
  if(action==='decorate'){this.beginScene();return true;}
  if(action==='scene-save'){await this.saveScene();return true;}
  if(action==='scene-cancel'){this.sceneDraft=null;this.decorating=false;this.render();return true;}
  if(action==='scene-select'){if(this.sceneDraft){this.selectedObject=d.object;this.render();}return true;}
  if(action==='scene-add'){
   const item=this.data.catalog.find(i=>i.id===d.item);
   if(!this.sceneDraft)return true;
   if(!this.sceneDraft.objects[this.scene][item.id]){
    for(const scene of ['room','island'])delete this.sceneDraft.objects[scene][item.id];
    this.sceneDraft.objects[this.scene][item.id]=this.projectPoint(this.scene,item.id,{x:60,y:item.kind==='wall'?48:74});
   }
   this.selectedObject=item.id;this.render();return true;
  }
  if(action==='scene-remove'){delete this.sceneDraft.objects[this.scene][this.selectedObject];this.selectedObject='hero';this.render();return true;}
  if(action==='scene-reset'){
   this.modal('Повернути початкове розташування?',`<p>Предмети залишаться в оселі й колекції. Зміняться їхні позиції в чернетці.</p>${this.button('scene-reset-confirm','Повернути','','gold')}`);return true;
  }
  if(action==='scene-reset-confirm'){
   for(const scene of ['room','island']){
    this.sceneDraft.heroes[scene]={...this.data.hero_defaults[scene]};
    for(const id of Object.keys(this.sceneDraft.objects[scene])){
     const item=this.data.catalog.find(i=>i.id===id),slot=Object.values(this.data.slots[scene]).find(s=>s.kinds.includes(item.kind));
     this.sceneDraft.objects[scene][id]=this.projectPoint(scene,id,{x:slot?.x||60,y:slot?.y||74});
    }
   }
   this.closeModal();this.render();return true;
  }
  if(action==='scene-leave-discard'){this.sceneDraft=null;this.decorating=false;this.closeModal();const node=this.leaveSceneNode;this.leaveSceneNode=null;await this.click({target:node});return true;}
  if(action==='scene-leave-save'){if(await this.saveScene()){this.closeModal();const node=this.leaveSceneNode;this.leaveSceneNode=null;await this.click({target:node});}return true;}
  return false;
 },
});
