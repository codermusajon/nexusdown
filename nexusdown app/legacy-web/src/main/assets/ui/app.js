'use strict'
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)]
const main=$('main'), sheet=$('#sheet'), toast=$('#toast'), wait=$('#wait')
const native=window.Nexus
let me={}, connected=false, page='home', draft='', inspected=null, job=null, timer, lastView=0, recent=[]
const tabs=[['home','Asosiy'],['music','Musiqa'],['image','Rasmlar'],['time','Tarix'],['person','Hisob']]
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const safeURL=u=>{try{let url=new URL(u);return url.protocol==='https:' || url.origin===location.origin?url.href:''}catch{return ''}}
const button=(id,text,icon='',cls='')=>`<button type="button" data-act="${esc(id)}" class="${cls}">${icon?ic(icon,19):''}${esc(text)}</button>`
const ib=(id,icon,title,cls='')=>`<button type="button" class="icon ${cls}" aria-label="${esc(title)}" title="${esc(title)}" data-act="${esc(id)}">${ic(icon)}</button>`
const headline=(title,info='')=>`<div class="title"><h1>${esc(title)}</h1>${info?`<p>${esc(info)}</p>`:''}</div>`
const section=(title,extra='')=>`<div class="line between section"><h2>${esc(title)}</h2>${extra}</div>`
const empty=(msg,icon='time')=>`<div class="empty">${ic(icon,25)}${esc(msg)}</div>`
const row=(act,icon,title,subtitle='')=>`<button type="button" class="cardrow" data-act="${esc(act)}"><span class="symbol">${ic(icon)}</span><span class="grow"><span class="clamp">${esc(title)}</span><small>${esc(subtitle)}</small></span>${ic('right',16)}</button>`
const size=bytes=>bytes>0?(bytes<1048576?Math.ceil(bytes/1024)+' KB':(bytes/1048576).toFixed(1)+' MB'):''
const duration=s=>Math.floor(s/60)+':'+String(Math.floor(s%60)).padStart(2,'0')
function floating(el){(sheet.open?sheet:document.body).append(el)}
function notify(message){
 clearTimeout(timer);floating(toast);toast.textContent=message;toast.hidden=false
 timer=setTimeout(()=>toast.hidden=true,4200)
}
function closeSheet(){
 sheet.querySelectorAll('video,audio').forEach(x=>x.pause())
 if(sheet.open)sheet.close()
 document.body.append(wait,toast);sheet.replaceChildren()
}
function modal(title,html){
 closeSheet()
 sheet.innerHTML=`<div class="stack"><div class="line between"><h2>${esc(title)}</h2>${ib('close','close','Yopish','ghost')}</div>${html}</div>`
 sheet.showModal();sheet.scrollTop=0
 if(job)floating(wait)
}
function confirmAction(text,action,caption='Tasdiqlash'){
 modal('Tasdiqlash',`<p>${esc(text)}</p><div class="split">${button('close','Bekor qilish')}${button(action,caption,'','primary')}</div>`)
}
function cancelJob(){job?.abort();job=null;wait.hidden=true}
async function work(label,fn){
 if(job)return
 const ctl=new AbortController();job=ctl
 wait.innerHTML=eq+`<span>${esc(label)}</span>`+ib('cancel','close','Bekor qilish','ghost')
 floating(wait);wait.hidden=false
 try{return await fn(ctl.signal)}
 catch(e){if(!ctl.signal.aborted)notify(e.message||'Amal bajarilmadi.')}
 finally{if(job===ctl){job=null;wait.hidden=true}}
}
async function api(path,data,background=false){
 const opt={headers:{Accept:'application/json'},cache:'no-store',signal:background?undefined:job?.signal}
 if(data!==undefined){
   opt.method='POST';opt.headers['X-CSRFToken']=document.cookie.match(/(?:^|; )csrftoken=([^;]+)/)?.[1]||''
   if(data instanceof FormData)opt.body=data
   else{opt.headers['Content-Type']='application/json';opt.body=JSON.stringify(data)}
 }
 let res
 try{res=await fetch('/'+path,opt)}catch(e){
   if(e.name==='AbortError')throw e
   throw Error('Serverga ulanib bo‘lmadi. USB va Start-NexusDown.cmd oynasini tekshiring.')
 }
 const value=await res.json().catch(()=>({error:'Server javobi noto‘g‘ri ('+res.status+'). Mobil serverni tekshiring.'}))
 if(!res.ok||value.error)throw Error(value.error||value.detail||'Amal bajarilmadi.')
 return value
}
function topbar(){
 $('header').innerHTML=`<div class="brand">${logo}<span>Nexus<span>Down</span></span></div>
  <button id="server" data-act="settings"><i class="dot ${connected?'':'off'}"></i>${connected?(location.hostname==='127.0.0.1'?'USB':'Onlayn'):'Ulanish'}</button>${ib('help','settings','Sozlamalar va yordam','ghost')}`
 $('nav').innerHTML=tabs.map(([id,title])=>`<button data-act="tab-${id}" class="${id===page?'active':''}"><span>${ic(id,21)}</span>${title}</button>`).join('')
}
function badge(){
 const q=me.quota
 return !q?'Serverni tekshiring':q.is_premium?'Premium • cheksiz':`Bugun ${q.searches_today} / ${q.max_searches}`
}
async function refresh(){
 try{
   me=await api('mobile/me/',undefined,true);connected=true
   if($('#quota'))$('#quota').textContent=badge()
 }catch{connected=false;me={}}
 topbar()
}
function go(tab){
 cancelJob();closeSheet();stopCapture(true)
 if($('#url'))draft=$('#url').value
 $$('audio,video').forEach(e=>e.pause())
 page=tab;lastView++;topbar();scrollTo(0,0)
 ;({home,music,image:images,time:historyPage,person:account})[tab]()
}
function backApp(){
 if(job)cancelJob()
 else if(sheet.open)closeSheet()
 else if(page!=='home')go('home')
 else if(inspected){inspected=null;go('home')}
 else native?.exit()
}
function openLink(url){
 const u=safeURL(url)
 if(!u)return notify('Havola mavjud emas.')
 if(native)native.open(u);else window.open(u,'_blank','noopener')
}
async function copy(text){
 if(!text)return
 if(native)native.copy(text);else await navigator.clipboard.writeText(text)
 notify('Nusxalandi')
}
function save(file){
 if(native)native.save(file.path,file.name)
 else{const a=document.createElement('a');a.href=file.path+'?download=1';a.download=file.name;a.click()}
 notify('Yuklash boshlandi • '+file.name)
}
function settings(){
 modal('Server',`<span class="tag">${connected?'Ulangan':'Ulanmagan'}</span><b>${esc(location.origin)}</b><p>USB kabelni ulang va kompyuterda Start-NexusDown.cmd faylini oching. Oynani ochiq qoldiring.</p>${button('reconnect','Qayta ulanish','rotate','primary')}${native?button('change','Server manzilini o‘zgartirish','settings'):''}`)
}
function help(){
 modal('NexusDown 2.0',`<p>Havolani joylang yoki boshqa ilovada “Ulashish” tugmasini bosib NexusDown’ni tanlang.</p>
 <details><summary>Yuklangan fayllar qayerda?</summary><p>Fayllar → Download → NexusDown. Vaqtinchalik havolalar server qayta ishga tushsa yoki muddati tugasa ishlamaydi.</p></details>
 <details><summary>Musiqa qanday aniqlanadi?</summary><p>10–15 soniya musiqa yozing yoki fayl tanlang. Audio serverda qayta ishlanadi va qo‘shiqni aniqlash uchun Shazam xizmatidan foydalaniladi.</p></details>
 <label class="line"><input type="checkbox" id="auto" ${localStorage.auto==='1'?'checked':''}>YouTube’dan tashqari eng yaxshi sifatni avtomatik yuklash</label>
 ${button('settings','Server sozlamalari','settings')+button('support','Admin bilan bog‘lanish','send')}
 <small>Interfeys • Uiverse Bloom, uiverse-astronaut va Kokonut UI audio pleyeri asosida.</small>`)
 $('#auto').onchange=e=>localStorage.auto=e.target.checked?'1':'0'
}
function pasteLink(text){
 let value=String(text||'').match(/https?:\/\/[^\s<>"']+/i)?.[0]?.replace(/[.,!]+$/,'')||String(text||'').trim()
 if(page!=='home')go('home')
 draft=value;$('#url').value=value
}
async function receiveShared(text,files){
 if(!files.length){inspected=null;go('home');pasteLink(text);return}
 try{
   const incoming=[]
   for(const key of files){
     const file=await (await fetch(key)).blob()
     incoming.push(new File([file],'Media-'+(incoming.length+1)+'.'+file.type.split('/').pop(),{type:file.type}))
   }
   if(incoming[0].type.startsWith('image/')){go('image');addImages(incoming)}
   else{go('music');pendingClip=incoming[0];askRecognize()}
 }catch{notify('Faylni ilova ichidan tanlang.')}
}
async function recentLoad(telegram=false){
 const v=lastView
 try{
  const data=telegram?await api('mobile/telegram/',{action:'history'}):await api('api/history/',undefined,true)
  if(v!==lastView||!$('#recent'))return
  recent=data.history
  const shown=page==='home'?recent.slice(0,3):recent
  $('#recent').innerHTML=shown.map((r,i)=>row('recent:'+i,({audio:'music',image_pdf:'image',file:'doc'})[r.media_type]||'play',r.title,[r.format_label,r.created_at].filter(Boolean).join(' • '))).join('')||empty('Hozircha tarix bo‘sh. Birinchi yuklashdan boshlang.')
 }catch(e){if(v===lastView&&$('#recent'))$('#recent').innerHTML=empty(e.message)}
}
let tgHistory=false
function historyPage(){
 main.innerHTML=headline('Tarix')+`<div class="pills">${button('h-site','Ilova va sayt','','on')}${me.telegram?button('h-bot','Telegram'):''}</div><div id="historyTools"></div><div class="stack" id="recent"></div>`
 historyList(false)
}
function historyList(tg){
 tgHistory=tg
 $$('.pills button').forEach((b,i)=>b.classList.toggle('on',i===Number(tg)))
 $('#historyTools').innerHTML=section(tg?'Bot yuklamalari':'Oxirgi amallar',ib('repeat','rotate','Yangilash','ghost')+(tg?'':ib('clear','delete','Tozalash','ghost danger')))
 $('#recent').replaceChildren();lastView++;recentLoad(tg)
}
function recentMenu(i){
 const r=recent[i],fromBot=page==='time'&&tgHistory
 modal('Tafsilotlar',`<b>${esc(r.title)}</b><small>${esc(r.created_at)} • ${esc(r.format_label)}</small>
 ${r.original_url?button('again:'+i,'Qayta qidirish','search','primary')+button('original:'+i,'Manbani ochish','link'):''}
 ${r.download_url?.startsWith('/download/')?button('old:'+i,'Yuklab olish','download','primary'):''}
 ${me.telegram&&r.download_url?.startsWith('/download/')&&r.media_type==='image_pdf'?button('tgDoc:'+i,'Botga yuborish','send'):''}
 ${fromBot?'':button('remove:'+i,'Tarixdan o‘chirish','delete','danger')}`)
}
const actions={
 close:closeSheet,cancel:cancelJob,settings,help,change:()=>native.settings(),
 reconnect:async()=>{await refresh();if(connected)go(page);else notify('Server topilmadi.')},
 support:()=>openLink('https://t.me/'+(me.support||'@coder_ismoil').replace(/^@/,'')),
 recent:recentMenu,original:i=>openLink(recent[i].original_url),
 again:i=>{const url=recent[i].original_url;inspected=null;go('home');pasteLink(url)},
 tgDoc:i=>work('Yuborilmoqda',async()=>{await api('mobile/telegram/',{action:'document',id:recent[i].id});notify('Hujjat yuborildi.')}),
 old:i=>save({path:recent[i].download_url,name:recent[i].title}),
 'h-site':()=>historyList(false),'h-bot':()=>historyList(true),repeat:()=>historyList(tgHistory),
 clear:()=>confirmAction('Sayt va ilovadagi tarix tozalansinmi?','do-clear','Tozalash'),
 remove:i=>confirmAction('Bu yozuv o‘chirilsinmi?','do-delete:'+i,'O‘chirish'),
 'do-delete':i=>deleteHistory(recent[i].id),'do-clear':()=>deleteHistory()
}
function deleteHistory(id){
 work('O‘chirilmoqda',async()=>{
   await api('api/history/'+(id?'delete/':'clear/'),id?{id}:{})
   go(page)
 })
}
document.addEventListener('click',async e=>{
 const b=e.target.closest('[data-act]')
 if(!b)return
 const [id,arg]=b.dataset.act.split(':')
 try{
   if(id.startsWith('tab-'))return go(id.slice(4))
   if(id==='close')cancelJob()
   await actions[id]?.(arg,b)
 }catch(err){notify(err.message)}
})
sheet.addEventListener('cancel',e=>{e.preventDefault();cancelJob();closeSheet()})
document.addEventListener('DOMContentLoaded',()=>{
 go('home')
 refresh().then(()=>{
   if(page==='home'&&connected)recentLoad()
   if(page==='person'&&connected&&!$('#auth'))account()
   if(!connected&&$('#quota'))$('#quota').textContent='Serverga ulaning'
 })
})
