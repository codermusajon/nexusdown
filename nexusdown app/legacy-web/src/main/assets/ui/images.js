'use strict'
const photos=[]
const pdf={target_format:'pdf',page_size:'a4',orientation:'auto',margin:'0',quality:'90',output_mode:'single_pdf',page_numbers:false}
function option(key,label,choices){
 return `<label>${label}<select data-setting="${key}">${Object.entries(choices).map(([id,title])=>`<option value="${id}" ${id===pdf[key]?'selected':''}>${title}</option>`).join('')}</select></label>`
}
function images(){
 const isPDF=pdf.target_format==='pdf'
 main.innerHTML=headline('Rasmlar','Tartiblang, aylantiring va kerakli formatda saqlang.')+
 `<div class="stack"><input type="file" accept="image/*" multiple hidden id="pickImages">
 <button data-act="addPhotos" class="drop">${ic('image',35)}${photos.length?'Yana rasm qo‘shish':'Rasmlarni tanlash'}<small>JPG, PNG yoki WebP</small></button>
 <div id="photos"></div><div class="panel stack"><h2>Natija formati</h2>
 <div class="pills">${['pdf','jpg','png','webp'].map(t=>button('format:'+t,t.toUpperCase(),'',t===pdf.target_format?'on':'')).join('')}</div>
 <div class="split">${isPDF?option('page_size','Sahifa',{a4:'A4',letter:'Letter',legal:'Legal',fit:'Asl o‘lcham'})+
 option('orientation','Yo‘nalish',{auto:'Avtomatik',portrait:'Tik',landscape:'Yotiq'})+
 option('margin','Hoshiya',{'0':'Hoshiyasiz','5':'5 mm','10':'10 mm','20':'20 mm'}):''}
 ${option('quality','Sifat',{'100':'100%','90':'90%','75':'75%','50':'50%'})}</div>
 ${isPDF?option('output_mode','Saqlash usuli',{single_pdf:'Bitta PDF',zip:'Alohida PDF fayllari • ZIP'})+
 `<label class="line"><input type="checkbox" data-setting="page_numbers" ${pdf.page_numbers?'checked':''}>Sahifa raqamlari</label>`:'<small>Bir nechta rasm ZIP arxiviga joylanadi.</small>'}
 ${button('convert','Aylantirish va yuklash','download','primary')}</div></div>`
 $('#pickImages').onchange=e=>{addImages([...e.target.files]);e.target.value=''}
 $$('[data-setting]').forEach(el=>el.onchange=()=>pdf[el.dataset.setting]=el.type==='checkbox'?el.checked:el.value)
 renderPhotos()
}
function addImages(files){
 for(const file of files){
   if(!file.type.startsWith('image/'))continue
   photos.push({file,src:URL.createObjectURL(file),rotation:0})
 }
 renderPhotos()
}
function renderPhotos(){
 $('#photos').innerHTML=photos.length?`<div class="stack">
 <div class="line between"><h3>${photos.length} ta rasm</h3><div class="line">${button('sort','A–Z')+ib('rotateAll','rotate','Hammasini aylantirish')+ib('dropAll','delete','Tozalash','danger')}</div></div>
 <div class="grid">${photos.map((f,i)=>`<div class="panel photo" draggable="true" data-pos="${i}">
 <img data-act="large:${i}" class="thumb" style="transform:rotate(${f.rotation}deg) scale(${f.rotation%180?.72:1})" src="${f.src}" alt="${i+1}">
 <small class="filename">${i+1}. ${esc(f.file.name)}</small><div class="line">${ib('prev:'+i,'left','Oldinga')+ib('rot:'+i,'rotate','Aylantirish')+ib('next:'+i,'right','Orqaga')+ib('drop:'+i,'delete','Olib tashlash','danger')}</div></div>`).join('')}</div></div>`:''
 $$('[data-pos]').forEach(el=>{
   el.ondragstart=e=>e.dataTransfer.setData('text/plain',el.dataset.pos)
   el.ondragover=e=>e.preventDefault()
   el.ondrop=e=>{e.preventDefault();move(Number(e.dataTransfer.getData('text/plain')),Number(el.dataset.pos))}
 })
}
function move(i,j){
 if(!photos[i]||!photos[j])return
 photos.splice(j,0,photos.splice(i,1)[0]);renderPhotos()
}
function rotatePhoto(f,angle=90){f.rotation=(f.rotation+angle+360)%360}
function convert(){
 if(!photos.length)return notify('Rasmlarni tanlang.')
 const form=new FormData()
 for(const [key,value] of Object.entries(pdf))form.append(key,key==='output_mode'&&pdf.target_format!=='pdf'?'separate':value)
 form.append('rotations',JSON.stringify(photos.map(f=>f.rotation)))
 photos.forEach(({file},i)=>form.append('images',file,'photo_'+(i+1)+'.'+(file.type.split('/')[1]||'jpg').replace(/[^a-z0-9]/gi,'')))
 work('Fayl yaratilmoqda',async()=>{
   const r=await api('api/convert-images/',form)
   save({path:r.download_url,name:r.title})
 })
}
Object.assign(actions,{
 addPhotos:()=>$('#pickImages').click(),format:t=>{pdf.target_format=t;images()},
 prev:i=>move(+i,+i-1),next:i=>move(+i,+i+1),rot:i=>{rotatePhoto(photos[i]);renderPhotos()},
 sort:()=>{photos.sort((a,b)=>a.file.name.localeCompare(b.file.name,undefined,{numeric:true}));renderPhotos()},
 drop:i=>{URL.revokeObjectURL(photos.splice(+i,1)[0].src);renderPhotos()},
 rotateAll:()=>{photos.forEach(f=>rotatePhoto(f));renderPhotos()},
 dropAll:()=>{photos.splice(0).forEach(f=>URL.revokeObjectURL(f.src));renderPhotos()},
 large:i=>{const f=photos[i];modal(f.file.name,`<img class="thumb" style="object-fit:contain;transform:rotate(${f.rotation}deg)" src="${f.src}" alt=""> <div class="split">${button('ccw:'+i,'−90°','rotate')+button('cw:'+i,'+90°','rotate')}</div>`)},
 ccw:i=>{rotatePhoto(photos[i],-90);renderPhotos();actions.large(i)},
 cw:i=>{rotatePhoto(photos[i]);renderPhotos();actions.large(i)},convert
})
