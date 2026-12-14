'use strict'
let signupData=null, sentAt=0, countdown, users=[], currentAdmin, audit=[], broadcastTimer
const dateText=value=>value?new Date(value).toLocaleDateString('uz-UZ'):''
function field(name,title,type='text',value='',extra=''){
 return `<label>${esc(title)}<input name="${name}" type="${type}" value="${esc(value)}" ${extra}></label>`
}
function password(confirm=false){
 return `<div class="field"><input name="${confirm?'confirm':'password'}" type="password" required minlength="6" placeholder="${confirm?'Parolni takrorlang':'Parol'}" autocomplete="${confirm?'new-password':'off'}">${ib('see','eye','Parolni ko‘rsatish')}</div>`
}
function form(id,content,title,submit){
 const node=$(id)
 node.innerHTML=`<form class="stack">${content}<button class="primary" type="submit">${esc(title)}</button></form>`
 node.querySelector('form').onsubmit=e=>{
   e.preventDefault()
   const data=Object.fromEntries(new FormData(e.currentTarget))
   if(data.confirm!==undefined&&data.password!==data.confirm)return notify('Parollar bir xil emas.')
   delete data.confirm
   submit(data)
 }
}
function premium(){
 const u=me.using_tg?me.telegram:me.user
 modal('NexusDown Premium',`<span class="tag">${ic('star')} ${esc(badge())}</span>
 <h2>Cheksiz qidiruvlar va yuqori sifat</h2><p>Manbada mavjud bo‘lsa, 1080p dan yuqori formatlarni ham yuklab olasiz.</p>
 ${u?.is_premium?`<p class="mint">Faol • ${u.until?dateText(u.until)+' gacha':'muddatsiz'}</p>`:''}
 <p>Premium uchun adminga ${me.using_tg?'Telegram ID raqamingizni':'hisob emailingizni'} yuboring.</p>
 ${button('support',me.support||'Telegram','send','primary')}${!me.user?button('tab-person','Hisobga kirish','person'):''}`)
}
function account(){
 clearInterval(countdown)
 if(!connected){
   main.innerHTML=headline('Hisob')+row('settings','settings','Serverga ulanish','USB yoki HTTPS')
   return
 }
 const u=me.user,t=me.telegram
 main.innerHTML=headline('Hisob')+`<div class="stack"><div class="panel stack"><div class="line">
 ${safeURL(u?.avatar)?`<img class="avatar" src="${esc(u.avatar)}" alt="">`:`<span class="symbol">${ic('person',24)}</span>`}
 <div class="grow"><h2>${esc(u?.name||'Mehmon')}</h2><small>${esc(u?.email||'Qidiruvlaringizni hisobda saqlang')}</small></div></div>
 <div class="line between"><span class="tag">${esc(badge())}</span>${button('premium','Premium','star','text')}</div>
 ${u?`<small>${u.count} ta yozuv • ${u.is_premium?'Premium '+(u.until?dateText(u.until)+' gacha':'muddatsiz'):'Bepul hisob'}</small>`:''}</div>
 ${!u?'<div id="auth" class="panel stack"></div>':t?`<div class="panel stack"><div class="line">${ic('send')}<h2>${esc(t.name||t.username||'Telegram')}</h2></div>
 <small>ID ${esc(t.id)} • ${t.is_premium?'Premium '+(t.until?dateText(t.until)+' gacha':'muddatsiz'):'Bepul'}</small>
 <div class="split"><div><b class="counter">${t.downloads}</b><p>Yuklangan</p></div><div><b class="counter">${t.shazam}</b><p>Shazam</p></div></div>
 <p>Botda bugun ${t.today.used} / ${t.today.limit??'∞'} ta qidiruv</p>
 <h3>Qidiruvlar uchun hisob</h3><div class="pills">${button('mode:web','Sayt','',!me.using_tg?'on':'')+button('mode:tg','Telegram','',me.using_tg?'on':'')}</div>
 ${button('unlink','Telegramni uzish','','danger')}</div>`:row('pair','send','Telegramni ulash','Bot tarixi, statistika va Premium')}
 ${u?.is_staff?row('admin:web','settings','Sayt boshqaruvi','Foydalanuvchilar, limitlar va tarix'):''}
 ${t?.admin?row('admin:bot','settings','Bot boshqaruvi','Statistika, Premium, bloklash va xabarlar'):''}
 ${row('help','settings','Sozlamalar va yordam','Server, avtomatik yuklash va aloqa')}
 ${u?button('logout','Chiqish','','danger'):''}</div>`
 if(!u)auth('login')
}
function resetMedia(){tracks=[];inspected=null;recent=[];trackInfo=null;pendingClip=null;draft=''}
async function signedIn(){
 signupData=null;resetMedia();await refresh();go('person')
}
function auth(mode){
 clearInterval(countdown)
 const signup=mode==='signup',authBox=$('#auth')
 authBox.innerHTML=`<div class="pills">${button('auth:login','Kirish','',signup?'':'on')+button('auth:signup','Ro‘yxatdan o‘tish','',signup?'on':'')}</div>
 <div id="loginForm"></div>
 ${!signup?button('reset','Parolni unutdingizmi?','','text'):''}
 ${button('googleLogin','Google orqali kirish','','full')}`
 const content=signup?`<div class="split">${field('first_name','Ism')+field('last_name','Familiya')}</div>${field('username','Login','text','','required minlength="3"')+field('email','Email','email','','required')+password()}<small id="strength">Kamida 6 belgi</small>${password(true)}`:
 field('login_id','Login yoki email','text','','required autocomplete="username"')+password().replace('minlength="6"','')
 form('#loginForm',content,signup?'Kod olish':'Kirish',data=>{
   if(signup){signupData=data;sendCode()}
   else work('Kirilmoqda',async()=>{await api('api/auth/login/',data);await signedIn()})
 })
 if(signup)$('[name=password]').oninput=e=>{
  const v=e.target.value,n=[v.length>=8,/[A-Z]/.test(v),/\d/.test(v),/[^a-z0-9]/i.test(v)].filter(Boolean).length
  $('#strength').textContent=v.length<6?'Kamida 6 belgi':n>2?'Kuchli parol':n>1?'O‘rtacha parol':'Zaif parol'
 }
}
function sendCode(){
 work('Email yuborilmoqda',async()=>{
  await api('api/auth/register/send-code/',signupData)
  sentAt=Date.now();clearInterval(countdown)
  $('#auth').innerHTML=`<h2>Email tasdig‘i</h2><p>${esc(signupData.email)} manziliga yuborilgan kodni kiriting.</p>
  <div id="verify"></div><small id="expires"></small>${button('resend','Yangi kod olish')+button('auth:signup','Ortga','','ghost')}`
  form('#verify',field('code','6 xonali kod','text','','required inputmode="numeric" pattern="[0-9]{6}" autocomplete="one-time-code"'),'Tasdiqlash',d=>
    work('Tekshirilmoqda',async()=>{await api('api/auth/register/verify/',{email:signupData.email,code:d.code});await signedIn()}))
  function tick(){
   if(!$('#expires'))return clearInterval(countdown)
   const seconds=Math.floor((Date.now()-sentAt)/1000)
   $('#expires').textContent=seconds>=600?'Kod muddati tugadi':'Qolgan vaqt • '+duration(600-seconds)
   const resend=$('[data-act=resend]')
   resend.disabled=seconds<120
   resend.textContent=seconds<120?'Qayta yuborish • '+duration(120-seconds):'Yangi kod olish'
  }
  tick();countdown=setInterval(tick,1000)
 })
}
function resetPassword(){
 modal('Parolni tiklash',`<div id="resetMail"></div><hr><p>Emaildagi havolani to‘liq ko‘chirib, quyida yangi parolni belgilang.</p><div id="setPass"></div>`)
 form('#resetMail',field('email','Email','email','','required'),'Havola yuborish',data=>
  work('Yuborilmoqda',async()=>{await api('api/auth/password-reset/',data);notify('Hisob mavjud bo‘lsa, emailga havola keladi.')}))
 form('#setPass',field('url','Tiklash havolasi','url','','required')+password()+password(true),'Parolni yangilash',d=>{
  const m=d.url.match(/\/reset\/([\w-]+)\/([\w-]+)\/?$/)
  if(!m)return notify('Havolani tekshiring.')
  work('Yangilanmoqda',async()=>{await api('api/auth/password-reset/confirm/',{uid:m[1],token:m[2],password:d.password});closeSheet();notify('Yangi parol bilan kiring.')})
 })
}
function googleLogin(){
 if(!me.google)return notify('Serverda Google mijoz ID si sozlanmagan.')
 modal('Google orqali kirish',`<p>Brauzerda Google hisobingizni tanlang. Keyin NexusDown’ga qaytib, vaqtinchalik kodni kiriting.</p>${button('browserGoogle','Google’ni ochish','link')}<div id="googleCode"></div>`)
 form('#googleCode',field('code','Bir martalik kod','text','','required autocomplete="one-time-code"'),'Kirish',data=>
  work('Kirilmoqda',async()=>{
   const cred=await api('mobile/google/',data)
   await api('api/auth/google/',cred)
   await signedIn()
  }))
 openLink(location.origin+'/mobile/google-login/')
}
function pair(){
 modal('Telegramni ulash','<p>Botga /start, so‘ng /me yuboring. Telegram ID raqamingizni kiriting. Tasdiqlash kodi shaxsiy chatga keladi. Ulanish joriy sessiya davomida amal qiladi.</p><div id="pair"></div>')
 form('#pair',field('id','Telegram ID yoki @username','text','','required'),'Botdan kod olish',data=>
  work('Kod yuborilmoqda',async()=>{
   await api('mobile/telegram/',{action:'start',id:data.id})
   form('#pair',field('code','Telegramdagi 6 xonali kod','text','','required inputmode="numeric" pattern="[0-9]{6}"'),'Ulash',d=>changeTG({action:'verify',code:d.code}))
  }))
}
function changeTG(payload){
 work('Yangilanmoqda',async()=>{
   me=await api('mobile/telegram/',payload);resetMedia();go('person')
 })
}
Object.assign(actions,{auth,premium,pair,resend:sendCode,reset:resetPassword,googleLogin,
 browserGoogle:()=>openLink(location.origin+'/mobile/google-login/'),
 see:(_,b)=>{const p=b.previousElementSibling;p.type=p.type==='password'?'text':'password'},
 mode:x=>changeTG({action:'mode',enabled:x==='tg'}),
 unlink:()=>confirmAction('Telegram sessiyasini uzasizmi?','unlinkOK'),unlinkOK:()=>changeTG({action:'unlink'}),
 logout:()=>work('Chiqilmoqda',async()=>{await api('api/auth/logout/',{});await signedIn()})
})
const botPost=(action,data={})=>api('mobile/bot-admin/',{...data,action})
function admin(kind,q=''){
 const bot=kind==='bot'
 currentAdmin=kind
 closeSheet()
 work('Boshqaruv yuklanmoqda',async()=>{
   const result=bot?await botPost('list',{q}):await api('api/admin/users/')
   users=result.users
   const stats=result.stats
   const cards=bot?{'Hisoblar':stats.users,'Faol • 24 soat':stats.active_24h,'Premium':stats.premium,'Yangi':stats.new_today,
     'Bugun yuklandi':stats.downloads_today,'Jami yuklandi':stats.downloads_total,'Botni bloklagan':stats.blocked,'Kesh':stats.cached_files}:
     {'Hisoblar':users.length,'Premium':users.filter(u=>u.is_premium).length,
      'Bugungi qidiruvlar':users.reduce((s,u)=>s+u.search_count_today,0),'Yuklanmalar':users.reduce((s,u)=>s+u.total_downloads,0)}
   main.innerHTML=`<div class="line section">${ib('tab-person','left','Hisob')}<h2>${bot?'Telegram bot':'Sayt'} boshqaruvi</h2></div>
    <div class="split">${Object.entries(cards).map(([k,v])=>`<div class="panel"><small>${k}</small><div class="counter">${v}</div></div>`).join('')}</div>
    <div class="split section">${button('limits','Limitlar','settings')+(bot?button('broadcast','Xabar','send'):button('audit','Tarix','time'))}</div>
    ${section('Foydalanuvchilar',bot?button('newTelegram','ID bilan qo‘shish','plus','text'):'')}<form id="userSearch" class="field"><input name="q" placeholder="ID, ism yoki login" value="${esc(q)}"><button aria-label="Qidirish">${ic('search')}</button></form>
    <div id="adminRows" class="stack section"></div>`
   $('#userSearch').onsubmit=e=>{
     e.preventDefault()
     const query=e.target.elements.q.value
     if(bot)admin(kind,query);else renderUsers(query)
   }
   scrollTo(0,0);renderUsers(q)
 })
}
function renderUsers(q){
 $('#adminRows').innerHTML=users.map((u,i)=>{
  if(currentAdmin==='web'&&![u.email,u.username,u.name,u.id].join(' ').toLowerCase().includes(q.toLowerCase()))return ''
  return row('user:'+i,u.banned?'lock':u.is_premium?'star':'person',u.name||u.username||u.id,
   [u.email||'ID '+u.id,u.banned?'Bloklangan':u.is_premium?'Premium':'Bepul'].join(' • '))
 }).join('')||empty('Foydalanuvchi topilmadi.','person')
}
function newTelegram(){
 modal('Telegram ID bo‘yicha Premium','<p>Botni hali ochmagan foydalanuvchining ID raqamini ham kiritish mumkin. Raqamni tekshiring.</p><div id="addID"></div>')
 form('#addID',field('id','Telegram ID','text','','required inputmode="numeric" pattern="[0-9]{1,18}"')+
    field('days','Kunlar • 0 muddatsiz','number','30','required min="0" max="3650"'),'Premium berish',d=>
  work('Saqlanmoqda',async()=>{
    await botPost('premium',{...d,create:true,enabled:true})
    cancelJob();admin('bot',d.id)
  }))
}
function user(i){
 const u=users[i],bot=currentAdmin==='bot'
 modal(u.name||u.username||'Foydalanuvchi',`<p>${esc(u.username)} • ID ${esc(u.id)}</p>
 <p>${bot?'Shazam • '+u.shazam+' / Yuklashlar • '+u.downloads:'Bugungi qidiruv • '+u.search_count_today+' / Yuklashlar • '+u.total_downloads}</p>
 <b>${u.is_premium?'Premium • '+esc(u.premium_expires_at||dateText(u.until)||'muddatsiz'):'Bepul hisob'}</b>
 <label>Muddat<select id="days"><option value="30">30 kun</option><option value="90">90 kun</option><option value="180">180 kun</option><option value="365">365 kun</option><option value="0">Muddatsiz</option></select></label>
 ${bot?'<label class="line"><input type="checkbox" id="adminNotify">Premium haqida botdan xabar yuborish</label>':''}
 ${button('give:'+i,u.is_premium?'Premiumni yangilash':'Premium berish','star','primary')}
 ${u.is_premium?button('revoke:'+i,'Premiumni bekor qilish','','danger'):''}
 ${bot?button('ban:'+i,u.banned?'Blokdan chiqarish':'Bloklash','lock','danger'):''}`)
}
function changeUser(i,enabled,ban=false){
 const u=users[i],days=Number($('#days')?.value||0)
 work('Saqlanmoqda',async()=>{
   if(currentAdmin==='bot'){
     const result=await botPost(ban?'ban':'premium',{id:u.id,enabled,days,notify:!!$('#adminNotify')?.checked})
     if(result.warning)notify(result.warning)
   }
   else await api('mobile/site-premium/',{user_id:u.id,is_premium:enabled,days})
   await refresh();cancelJob();admin(currentAdmin)
 })
}
function limits(){
 work('Limitlar olinmoqda',async()=>{
  const bot=currentAdmin==='bot'
  const values=bot?(await botPost('list')).stats:await api('api/admin/limits/')
  modal('Kunlik qidiruvlar','<div id="limits"></div>')
  const options='required min="0" max="1000"'
  form('#limits',(bot?'':field('guest_daily_limit','Mehmon','number',values.guest_daily_limit,options))+
   field('free_daily_limit','Bepul hisob','number',bot?values.free_limit:values.free_daily_limit,options),'Saqlash',d=>{
    work('Saqlanmoqda',async()=>{
     if(bot)await botPost('limit',{limit:d.free_daily_limit})
     else await api('api/admin/limits/',d)
     await refresh();closeSheet();notify('Limitlar saqlandi.')
    })
   })
 })
}
function auditLog(q=''){
 work('Tarix olinmoqda',async()=>{
  audit=(await api('api/admin/history/?query='+encodeURIComponent(q))).history
  modal('Umumiy tarix','<div id="filter"></div>'+audit.map((r,i)=>row('auditRow:'+i,'doc',r.title,[r.created_at,r.user_id,r.format_label].join(' • '))).join(''))
  form('#filter',field('q','Ism, email, IP yoki sarlavha','search',q),'Qidirish',d=>auditLog(d.q))
 })
}
function broadcast(){
 modal('Ommaviy xabar',`<p>Botdagi barcha faol va bloklanmagan foydalanuvchilarga boradi. Matn yozing yoki bot bilan shaxsiy chatdagi xabar ID sini kiriting.</p>
 <textarea maxlength="4096" id="announcement" rows="4" placeholder="Xabar matni"></textarea><input type="number" placeholder="Yoki xabar ID" id="message">
 ${button('review','Oldindan ko‘rish','eye','primary')}`)
}
let announcement=null
function review(){
 announcement={text:$('#announcement').value.trim(),message_id:$('#message').value.trim()}
 if(!!announcement.text===!!announcement.message_id)return notify('Faqat bitta maydonni to‘ldiring.')
 confirmAction('Barcha faol bot foydalanuvchilariga yuborilsinmi? '+(announcement.text||'Xabar ID '+announcement.message_id),'publish','Yuborish')
}
async function progress(){
 if(!$('#progress'))return
 try{
  const state=await botPost('progress')
  if(!$('#progress'))return
  $('#progress').textContent=`${state.done?'Tugadi':'Yuborilmoqda'} • ${state.sent} / ${state.total}. Bloklaganlar ${state.blocked}. Xatolar ${state.failed}.`
  if(!state.done)broadcastTimer=setTimeout(progress,1800)
 }catch(e){notify(e.message)}
}
Object.assign(actions,{newTelegram,admin:kind=>admin(kind),user,limits,audit:()=>auditLog(),broadcast,review,
 auditRow:i=>{const r=audit[i];modal(r.title,`<p>${esc([r.user_id,r.client_ip,r.media_type,r.format_label,r.status,r.created_at].join(' • '))}</p>${r.original_url?button('auditOpen:'+i,'Manba','link'):''}${button('audit','Tarixga qaytish','left')}`)},
 auditOpen:i=>openLink(audit[i].original_url),
 give:i=>changeUser(i,true),revoke:i=>confirmAction('Premium bekor qilinsinmi?','removePro:'+i),
 removePro:i=>changeUser(i,false),ban:i=>confirmAction('Bloklash holati o‘zgartirilsinmi?','block:'+i),block:i=>changeUser(i,!users[i].banned,true),
 publish:()=>work('Tayyorlanmoqda',async()=>{
   await botPost('broadcast',{...announcement,confirm:true})
   announcement=null;modal('Tarqatish','<div id="progress"></div>');clearTimeout(broadcastTimer);setTimeout(progress,300)
 })
})
