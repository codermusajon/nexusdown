'use strict'
let chosen=0, current=null, tracks=[], trackInfo=null, pendingClip=null, capture=null, clipTimer
function home(){
 main.innerHTML=`<section class="hero stack"><div class="intro">${art}
 <span class="tag" data-act="premium">${ic('star',14)}<span id="quota">${esc(connected?badge():'NexusDown')}</span></span>
 <h1>Video va audio<br><span class="mint">yuklab oling</span></h1></div>
 <form id="inspection" class="stack"><div class="field">${ic('link')}<input type="text" inputmode="url" id="url" autocomplete="off" aria-label="Media havolasi" placeholder="Havolani joylang" value="${esc(draft)}">${button('paste','Joylash','paste')}</div>
 <button class="primary" type="submit">${ic('download')} Media topish</button></form></section>
 <div id="result"></div><div class="platforms">${brands.map(([name,svg],i)=>`<button data-act="platform:${i}"><span><svg width="26" height="26" viewBox="0 0 24 24">${svg}</svg></span>${name}</button>`).join('')}<button data-act="platforms"><span>•••</span>Boshqalar</button></div>
 <button class="cardrow shortcut" data-act="tab-music"><span class="symbol">${ic('music',23)}</span><span class="grow">Musiqani aniqlash<small>Shazam orqali toping</small></span>${eq}${ic('right',17)}</button>
 ${section('Oxirgi amallar',button('tab-time','Barchasi  →','','text'))}<div class="stack" id="recent"></div>`
 $('#inspection').onsubmit=e=>{e.preventDefault();inspectLink()}
 $('#url').oninput=e=>{draft=e.target.value;inspected=null;$('#result').replaceChildren()}
 if(inspected)renderResult()
 if(connected)recentLoad()
 else $('#recent').innerHTML=row('settings','settings','Server ulanishi','USB yoki HTTPS orqali ulaning')
}
async function inspectLink(){
 pasteLink($('#url').value)
 if(!/^https?:\/\/\S+$/i.test(draft))return notify('Media havolasini kiriting.')
 work('Media tekshirilmoqda',async()=>{
   if(!connected) await refresh()
   inspected=await api('mobile/inspect/',{url:draft})
   chosen=inspected.best??inspected.cards.find(c=>!c.locked)?.index??'mp3'
   me.quota=inspected.quota;$('#quota').textContent=badge()
   renderResult()
   $('#result').scrollIntoView({behavior:'smooth'})
   recentLoad()
   if(localStorage.auto==='1'&&!inspected.youtube&&inspected.cards.length&&!inspected.cards.some(c=>c.kind==='file')){
     if(inspected.album.length>1)await saveAlbum()
     else if(inspected.cards[chosen])save(await prepare(inspected.token,chosen))
   }
 })
}
function prepare(token,index='mp3'){return api('mobile/prepare/',{token,index})}
function renderResult(){
 const r=inspected
 const photos=r.cards.filter(c=>c.kind==='photo')
 const list=r.cards.filter(c=>c.kind!=='photo')
 const kind=r.cards[chosen]?.kind
 $('#result').innerHTML=section('Topilgan media',ib('removeResult','close','Yopish','ghost'))+`<div class="panel stack">
 <div id="preview">${kind!=='file'&&safeURL(r.cover)&&!photos.length?`<img class="cover" referrerpolicy="no-referrer" src="${esc(safeURL(r.cover))}" alt="">`:''}</div>
 <div><h2>${esc(r.title)}</h2><small>${esc([r.artist,r.duration].filter(Boolean).join(' • '))}</small></div>
 ${photos.length?`<div class="grid">${photos.map(c=>`<button class="choice stack" data-act="pick:${c.index}"><img class="thumb" loading="lazy" referrerpolicy="no-referrer" src="${esc(safeURL(c.link))}" alt="Rasm ${c.index+1}">${esc(c.label)}</button>`).join('')}</div>`:''}
 ${list.map(c=>`<button data-act="pick:${c.index}" class="choice"><span>${esc(c.label||c.ext)} ${c.locked?ic('lock',15):''}</span><small>${esc([c.ext?.toUpperCase(),size(c.size)].filter(Boolean).join(' • '))}</small></button>`).join('')}
 ${r.audio?`<div class="split">${button('pick:mp3','MP3','music','choice')+button('pick:original','Asl audio','','choice')}</div>`:''}
 <div id="selected" class="stack"></div>
 ${r.album.length>1?button('album','Albomni yuklash ('+r.album.length+')','download')+(me.telegram?button('tgAlbum','Albomni botga yuborish','send'):''):''}
 ${r.audio?button('fromLink','Musiqani aniqlash','mic','alt'):''}</div>`
 selectFormat(chosen)
}
function selectFormat(index){
 const c=inspected.cards[index]
 if(c?.locked)return premium()
 chosen=index
 $$('#result [data-act^="pick:"]').forEach(b=>b.classList.toggle('selected',b.dataset.act==='pick:'+index))
 const preview=$('#preview')
 if(c?.kind==='photo')preview.innerHTML=`<img class="cover" referrerpolicy="no-referrer" style="object-fit:contain" src="${esc(safeURL(c.link))}" alt="Tanlangan rasm">`
 else if(preview.querySelector('audio,video')||preview.querySelector('img')&&inspected.cards.some(c=>c.kind==='photo'))preview.replaceChildren()
 const title=c?.label||(index==='original'?'Asl audio':'MP3')
 $('#selected').innerHTML=`<div class="line">${!['photo','file'].includes(c?.kind)?ib('play','play','Ijro etish'):''}${button('save','Yuklash • '+title,'download','primary grow')}</div>
 <div class="line wrap">${button('links','Havola','link','grow')+button('share','Ulashish','share','grow')}${me.telegram?ib('send','send','Botga yuborish'):''}</div>`
}
function showLinks(){
 const c=inspected.cards[chosen]
 const link=c?.link||(chosen==='original'?inspected.audio:'')
 modal('Yuklash havolasi',`<p>Asl manba havolasi vaqt o‘tishi bilan ishlamay qolishi mumkin.</p>
 ${link?`<input readonly value="${esc(link)}"><div class="split">${button('directCopy','Nusxalash','paste')+button('directOpen','Ochish','link')}</div>`:''}
 ${button('temp','Vaqtinchalik havola yaratish','time','primary')}`)
}
function sendToBot(token,index){
 return work('Telegramga yuborilmoqda',async()=>{
   await api('mobile/telegram/',{action:'send',token,index})
   notify('Bot orqali yuborildi.')
 })
}
function player(container,f,title,artist,cover){
 if(f.kind==='video'){
   container.innerHTML=`<video controls playsinline preload="metadata" src="${esc(f.path)}"></video>`
   container.querySelector('video').play().catch(()=>{})
 }else{
   container.innerHTML=`<div class="player stack"><div class="line">${safeURL(cover)?`<img src="${esc(cover)}" alt="">`:`<span class="symbol">${ic('music')}</span>`}
   <div class="grow"><b class="clamp">${esc(title)}</b><small>${esc(artist)}</small></div>${eq}</div>
   <audio preload="metadata" src="${esc(f.path)}"></audio>
   <div class="line"><button class="icon" aria-label="Ijro / pauza">${ic('play')}</button><input type="range" aria-label="Qo‘shiq vaqti" value="0" min="0" max="1000"><small>0:00</small></div></div>`
   const audio=container.querySelector('audio'),btn=container.querySelector('button'),range=container.querySelector('input')
   btn.onclick=()=>audio.paused?audio.play().catch(()=>notify('Audio ochilmadi.')):audio.pause()
   audio.onplay=()=>btn.innerHTML=ic('pause')
   audio.onpause=()=>btn.innerHTML=ic('play')
   audio.ontimeupdate=()=>{
    range.value=audio.duration?audio.currentTime/audio.duration*1000:0
    range.nextElementSibling.textContent=duration(audio.currentTime)
   }
   range.oninput=()=>{if(audio.duration)audio.currentTime=audio.duration*range.value/1000}
   audio.play().catch(()=>{})
 }
 container.scrollIntoView({behavior:'smooth',block:'center'})
}
async function handleMedia(action){
 const r=inspected,index=chosen
 if(action==='send')return sendToBot(r.token,index)
 return work('Fayl tayyorlanmoqda',async()=>{
   const f=await prepare(r.token,index)
   const link=location.origin+f.path+'?download=1'
   if(action==='save')save(f)
   if(action==='play')player($('#preview'),f,r.title,r.artist,r.cover)
   if(action==='share'||action==='temp'){
     current=link
     modal('Vaqtinchalik havola',`<p>Havolani olgan kishi faylni ${f.hours} soatgacha yuklay oladi.${location.hostname==='127.0.0.1'?' USB rejimida havola faqat shu serverga ulangan qurilmada ishlaydi.':''}</p><input readonly value="${esc(link)}">${button('copyTemp','Nusxalash','paste')+button('shareTemp','Ulashish','share','primary')}`)
   }
 })
}
async function saveAlbum(){
 let count=0
 for(const index of inspected.album){
   try{save(await prepare(inspected.token,index));count++}catch(e){if(e.name==='AbortError')throw e}
 }
 notify(count+' / '+inspected.album.length+' ta fayl yuklashga berildi.')
}
function music(){
 main.innerHTML=headline('Musiqa','Qo‘shiq nomi yoki ijrochi orqali qidiring.')+`<form class="field" id="songForm">${ic('search')}<input required id="query" aria-label="Qo‘shiq yoki ijrochi" placeholder="Masalan, Shahzoda" minlength="2" maxlength="100"><button type="submit" aria-label="Qidirish">${ic('go')}</button></form>
 <div id="tracks"></div>
 ${section('Shazam',eq)}
 <section class="panel stack recorder"><button class="record" data-act="listen" aria-label="Mikrofon">${ic('mic',39)}</button>
 <h2 id="micText">Tinglash uchun bosing</h2><p>15 soniya yoziladi. Aniqlash uchun audio server va Shazam orqali qayta ishlanadi.</p>
 <input hidden id="clip" type="file" accept="audio/*,video/*">
 ${button('file','Audio yoki video tanlash','plus','full')}</section>
 <div id="identified"></div>`
 $('#songForm').onsubmit=e=>{e.preventDefault();findSongs($('#query').value)}
 $('#clip').onchange=e=>{pendingClip=e.target.files[0];if(pendingClip)askRecognize();e.target.value=''}
 if(trackInfo)showTrack()
 if(tracks.length)renderTracks()
}
function findSongs(query,first=false){
 work('Qidirilmoqda',async()=>{
   const response=await api('mobile/search/',{q:query})
   tracks=response.results;me.quota=response.quota;renderTracks()
   $('#tracks').scrollIntoView({behavior:'smooth'})
   if(first)save(await prepare(tracks[0].token))
 })
}
function renderTracks(){
 $('#tracks').innerHTML=section('Natijalar',ib('clearSongs','close','Tozalash','ghost'))+
 `<div id="now"></div><div class="stack">${tracks.map((r,i)=>`<div class="cardrow">${ib('listenSong:'+i,'play','Eshitish')}<div class="grow"><b class="clamp">${esc(r.title)}</b><small>${esc(r.uploader)} • ${duration(r.duration)}</small></div>${ib('downloadSong:'+i,'download','MP3 yuklash','mint ghost')}${me.telegram?ib('songBot:'+i,'send','Botga yuborish','ghost'):''}</div>`).join('')}</div>`
}
function askRecognize(){
 if(pendingClip.size>104857600)return notify('Fayl 100 MB dan katta.')
 modal('Musiqa aniqlansinmi?',`<b>${esc(pendingClip.name)}</b><small>${size(pendingClip.size)}</small><p>Fayl serverga yuboriladi. Shazam qo‘shiqni audio parchadan aniqlaydi.</p>${button('identify','Aniqlash','mic','primary')}`)
}
function recognize(payload){
 work('Shazam tinglamoqda',async()=>{
   trackInfo=(await api('mobile/recognize/',payload)).track
   pendingClip=null
   if(page!=='music')go('music');else showTrack()
   $('#identified').scrollIntoView({behavior:'smooth'})
 })
}
function showTrack(){
 const t=trackInfo
 $('#identified').innerHTML=section('Topilgan qo‘shiq')+`<div class="panel stack"><div class="line">${safeURL(t.cover)?`<img class="avatar" src="${esc(t.cover)}" alt="">`:eq}<div><h2>${esc(t.title)}</h2><p>${esc(t.artist)}</p></div></div>
 <small>${esc([t.album,t.year,t.genre,t.label].filter(Boolean).join(' • '))}</small>${button('trackMP3','MP3 yuklash','download','primary')+button('trackSongs','Variantlarni qidirish','search')}
 <div class="line">${t.shazam_url?button('shazam','Shazam','link','grow'):''}${t.apple_url?button('apple','Apple Music','link','grow'):''}</div></div>`
}
function stopCapture(discard=false){
 if(!capture)return
 capture.discard=discard
 if(capture.state!=='inactive')capture.stop()
 capture.stream.getTracks().forEach(t=>t.stop());capture=null;clearTimeout(clipTimer)
 $('.record')?.classList.remove('live')
 if($('#micText'))$('#micText').textContent='Tinglash uchun bosing'
}
async function listen(){
 if(capture)return stopCapture()
 if(!navigator.mediaDevices||!window.MediaRecorder)return notify('Mikrofon mavjud emas. Audio fayl tanlang.')
 const stream=await navigator.mediaDevices.getUserMedia({audio:true})
 if(page!=='music'){stream.getTracks().forEach(t=>t.stop());return}
 const recorder=new MediaRecorder(stream),chunks=[]
 capture=recorder
 recorder.ondataavailable=e=>chunks.push(e.data)
 recorder.onstop=()=>{
  if(recorder.discard||page!=='music')return
  const form=new FormData();form.append('clip',new Blob(chunks,{type:recorder.mimeType}),'voice.webm')
  recognize(form)
 }
 recorder.start();$('.record').classList.add('live')
 $('#micText').textContent='Tinglanmoqda • to‘xtatish uchun bosing'
 clipTimer=setTimeout(()=>stopCapture(),15000)
}
Object.assign(actions,{
 paste:async()=>native?native.paste():pasteLink(await navigator.clipboard.readText()),
 platform:i=>openLink(['https://youtube.com','https://instagram.com','https://tiktok.com','https://drive.google.com'][i]),
 platforms:()=>modal('Manbalar','<p>YouTube, Instagram, TikTok, Facebook, X, Pinterest, ochiq Google Drive va Docs fayllari hamda yt-dlp qo‘llaydigan boshqa saytlar. Ayrim media fayllariga platforma cheklovlari ta’sir qiladi.</p>'),
 pick:selectFormat,removeResult:()=>{inspected=null;draft='';$('#url').value='';$('#result').replaceChildren()},
 tgAlbum:()=>work('Albom yuborilmoqda',async()=>{const r=await api('mobile/telegram/',{action:'album',token:inspected.token});notify(r.sent+' ta fayl yuborildi.')}),
 album:()=>work('Albom tayyorlanmoqda',saveAlbum),links:showLinks,copyTemp:()=>copy(current),
 shareTemp:()=>native?native.share(current):navigator.share?navigator.share({url:current}):copy(current),
 directCopy:()=>copy(inspected.cards[chosen]?.link||inspected.audio),directOpen:()=>openLink(inspected.cards[chosen]?.link||inspected.audio),
 fromLink:()=>recognize({token:inspected.token}),listen,file:()=>$('#clip').click(),
 identify:()=>{closeSheet();const form=new FormData();form.append('clip',pendingClip);recognize(form)},
 shazam:()=>openLink(trackInfo.shazam_url),apple:()=>openLink(trackInfo.apple_url),
 trackMP3:()=>findSongs(trackInfo.artist+' '+trackInfo.title,true),
 trackSongs:()=>findSongs(trackInfo.artist+' '+trackInfo.title),clearSongs:()=>{tracks=[];$('#tracks').replaceChildren()},
 downloadSong:i=>work('MP3 tayyorlanmoqda',async()=>save(await prepare(tracks[i].token))),
 songBot:i=>sendToBot(tracks[i].token,'mp3'),
 listenSong:i=>work('Audio tayyorlanmoqda',async()=>{
  const t=tracks[i],f=await prepare(t.token)
  player($('#now'),f,t.title,t.uploader,'https://i.ytimg.com/vi/'+encodeURIComponent(t.id)+'/mqdefault.jpg')
 })
})
for(const mode of ['save','play','share','send','temp'])actions[mode]=()=>handleMedia(mode)
