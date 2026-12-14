'use strict'
const shapes={
 home:'M3 10 12 3l9 7v10q0 1-1 1h-5v-7H9v7H4q-1 0-1-1z',
 music:'M9 17V5l12-2v12M9 17a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0m12-2a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0M9 9l12-2',
 image:'M5 3h14q2 0 2 2v14q0 2-2 2H5q-2 0-2-2V5q0-2 2-2ZM3 17l5-5 4 4 5-6 4 5M10 8a1.5 1.5 0 1 1-3 0 1.5 1.5 0 0 1 3 0',
 time:'M3 11a9 9 0 1 1 2 7M2 5v6h6m4-4v6l3 2',
 person:'M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0M4 21v-2a8 6 0 0 1 16 0v2',
 download:'M12 3v12m-5-5 5 5 5-5M3 15v4q0 2 2 2h14q2 0 2-2v-4',
 link:'M9 14a5 5 0 0 0 7.5.5l4-4a5 5 0 0 0-7-7L11 6m2 12-2.5 2.5a5 5 0 0 1-7-7l4-4A5 5 0 0 1 15 10',
 paste:'M9 5H6q-2 0-2 2v13q0 2 2 2h12q2 0 2-2V7q0-2-2-2h-3M9 3h6v4H9zM9 12h6m-6 4h4',
 right:'M9 5l7 7-7 7',left:'M15 5l-7 7 7 7',close:'M6 6l12 12M18 6 6 18',
 go:'M4 12h16m-7-7 7 7-7 7',mic:'M9 5a3 3 0 1 1 6 0v7a3 3 0 1 1-6 0zM5 11a7 7 0 1 0 14 0M12 18v4m-4 0h8',
 search:'M18 10a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0M16 16l5 5',
 play:'M6 4v16l14-8z',pause:'M8 5v14M16 5v14',
 delete:'M3 6h18M9 6V3h6v3m-10 0 1 15h12l1-15m-9 4v7m4-7v7',
 rotate:'M3 11a9 9 0 1 1 2 7M2 5v6h6',plus:'M5 12h14M12 5v14',
 doc:'M5 2h9l5 5v15H5zM13 2v6h6M9 13h6m-6 4h4',
 share:'M9 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0M21 5a3 3 0 1 1-6 0 3 3 0 0 1 6 0M21 19a3 3 0 1 1-6 0 3 3 0 0 1 6 0M9 11l6-5M9 13l6 5',
 send:'M2 11 22 3l-5 18-7-6-4 4 1-5-5-3ZM7 14l10-7-7 8',
 star:'M12 2Q13 11 22 12 13 13 12 22 11 13 2 12 11 11 12 2Z',
 lock:'M5 10h14v11H5ZM8 10V7a4 4 0 0 1 8 0v3m-4 5v2',
 settings:'M3 7h4m4 0h10M3 17h10m4 0h4M11 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0m6 10a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
 eye:'M2 12q10-15 20 0-10 15-20 0M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0'
}
function ic(name,size=20){return `<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round"><path d="${shapes[name]||shapes.star}"/></svg>`}
const logo=`<svg width="35" height="35" viewBox="0 0 36 36" fill="none"><rect width="36" height="36" rx="12" fill="#b7fa76"/><path d="M11 9v10l7 7 7-7V9m-7 1v15" stroke="#101621" stroke-width="3.3" stroke-linecap="round" stroke-linejoin="round"/></svg>`
const art=`<svg viewBox="0 0 182 168" class="art" aria-hidden="true">
 <defs>
 <linearGradient id="side"><stop stop-color="#34257a"/><stop offset=".48" stop-color="#7456f5"/><stop offset=".52" stop-color="#4733a4"/><stop offset="1" stop-color="#231958"/></linearGradient>
 <linearGradient id="top" x2=".75" y2=".9"><stop stop-color="#cabaff"/><stop offset=".5" stop-color="#8d71fb"/><stop offset="1" stop-color="#5b43bc"/></linearGradient>
 <linearGradient id="mint" x2=".4" y2="1"><stop stop-color="#efffb7"/><stop offset=".62" stop-color="#b8fe75"/><stop offset="1" stop-color="#72e09c"/></linearGradient>
 <g id="slab"><path d="M24 92v11q0 5 7 9l50 27q11 6 22 0l50-27q7-4 7-9V92Z" fill="url(#side)" stroke="#8267db"/><path d="M31 85l50-26q11-6 22 0l50 26q14 7 0 14l-50 27q-11 6-22 0L31 99q-14-7 0-14Z" fill="url(#top)" stroke="#c1adff" stroke-width="1.3"/></g>
 <path id="arr" d="M80 16q0-5 5-5h15q5 0 5 5v36h13q8 0 3 7L98 85q-6 7-12 0L63 59q-5-7 3-7h14Z"/>
 </defs>
 <g fill="none" stroke="#9881ff" stroke-dasharray="3 6" opacity=".5"><ellipse cx="92" cy="110" rx="87" ry="46"/><path d="M29 90V50m121 48V39M92 151v15"/></g>
 <use href="#slab" transform="translate(0 13)" opacity=".55"/><use href="#slab" transform="translate(0 -3)"/>
 <ellipse cx="92" cy="94" rx="32" ry="9" fill="#433290" opacity=".72"/>
 <use href="#arr" fill="#369476" transform="translate(5 6)"/><use href="#arr" fill="url(#mint)" stroke="#e6ffb6"/>
 <path fill="#ceff83" d="M39 28q1 10 10 11-9 1-10 11-1-10-10-11 9-1 10-11m111-13q1 7 8 8-7 1-8 9-1-8-8-9 7-1 8-8"/>
 <circle cx="137" cy="48" r="3" fill="#b3a0ff"/><circle cx="18" cy="72" r="2" fill="#bdff95"/>
</svg>`
const brands=[
 ['YouTube','<rect y="4" width="24" height="16" rx="5" fill="#ff3345"/><path d="M10 8v8l7-4" fill="white"/>'],
 ['Instagram','<defs><linearGradient id="ig" x2=".6" y2="1"><stop stop-color="#8f56ff"/><stop offset=".5" stop-color="#fc3064"/><stop offset="1" stop-color="#ffb643"/></linearGradient></defs><rect x="1" y="1" width="22" height="22" rx="6" fill="url(#ig)"/><g fill="none" stroke="white" stroke-width="1.6"><rect x="5" y="5" width="14" height="14" rx="4"/><circle cx="12" cy="12" r="3.4"/></g><circle cx="16.5" cy="7.7" r="1" fill="white"/>'],
 ['TikTok','<path id="tt" d="M12 2h4q0 5 5 5v4q-3 0-5-2v7a6.5 6.5 0 1 1-7-7v4a2.6 2.6 0 1 0 3 3Z" fill="#27edec"/><use href="#tt" transform="translate(1 1)" fill="red"/><path fill="white" d="M13 3h3q0 5 5 5v3q-3 0-5-2v7a6 6 0 1 1-7-6v3a2.8 2.8 0 1 0 4 3Z"/>'],
 ['Drive','<path d="M8 2h8L4 22l-4-7Z" fill="#41cb82"/><path d="M8 2h8l8 13h-8Z" fill="#ffd550"/><path d="M4 22l4-7h16l-4 7Z" fill="#579aff"/>']
]
const eq=`<div class="eq" aria-hidden="true">${[2,4,6,1,5,3,0].map(i=>`<i style="animation-delay:-${i*.14}s"></i>`).join('')}</div>`
