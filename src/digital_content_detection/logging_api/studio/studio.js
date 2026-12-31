'use strict';
const $=id=>document.getElementById(id),all=s=>Array.from(document.querySelectorAll(s)),val=id=>$(id)?.value.trim()||'',app=$('app'),modal=$('modal');
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const path=location.pathname.split('/')[1]||'recordings',param=new URLSearchParams(location.search),rid=param.get('rid'),vid=param.get('vid');
const msg=(t)=>{clearTimeout(msg.timer);$('toast').textContent=t;$('toast').hidden=false;msg.timer=setTimeout(()=>$('toast').hidden=true,5300)};
const wait=t=>new Promise(r=>setTimeout(r,t)),safe=f=>async e=>{try{await f(e)}catch(err){console.error(err);if(modal.open&&$('dialogError'))$('dialogError').textContent=err.message;else msg(err.message)}};
const on=(id,f,type='click')=>{if($(id))$(id)['on'+type]=safe(f)};
const read=(k,d={})=>JSON.parse(sessionStorage.getItem('dai:'+k)||'null')??d,save=(k,d)=>sessionStorage.setItem('dai:'+k,JSON.stringify(d));
const unique=a=>[...new Set(a.filter(Boolean))].sort(),clock=ms=>{let s=Math.max(0,Math.round(ms/1000));return [Math.floor(s/3600),Math.floor(s/60)%60,s%60].map(x=>String(x).padStart(2,'0')).join(':')};
const parse=t=>/^\d{2,}:[0-5]\d:[0-5]\d$/.test(t)?t.split(':').reduce((a,b)=>a*60+Number(b),0)*1000:NaN;
const btn=(id,label,cl='',extra='')=>`<button type="button" class="${cl}" id="${id}" ${extra}>${esc(label)}</button>`;
const link=(href,t,cl='')=>`<a class="button ${cl}" href="${esc(href)}">${esc(t)}</a>`;
const badge=t=>`<span class="pill ${esc((t||'').replace(/[^a-zA-Z_]/g,''))}">${esc(t||'Unknown')}</span>`;
const field=(id,label,value='',type='text',extra='')=>`<label>${esc(label)}<input id="${id}" type="${type}" value="${esc(value)}" ${extra}></label>`;
const box=(id,label,b=false)=>`<label class="check"><input id="${id}" type="checkbox" ${b?'checked':''}>${esc(label)}</label>`;
const options=(items,v,def='All')=>(def===null?'':'<option value="">'+esc(def)+'</option>')+items.map(x=>{let k=x.code??x;return `<option value="${esc(k)}" ${k===v?'selected':''}>${esc(x.label??x)}</option>`}).join('');
const select=(id,label,items,v,def)=>`<label>${label}<select id="${id}">${options(items,v,def)}</select></label>`;
const head=(title,sub='',actions='')=>`<div class="row head"><div><h1>${esc(title)}</h1><p>${esc(sub)}</p></div><div class="actions">${actions}</div></div>`;
const metrics=(obj,labels)=>'<div class="metrics">'+Object.entries(labels).map(([k,name])=>`<div>${name}<b>${esc(obj[k]??0)}</b></div>`).join('')+'</div>';
const json=x=>'<pre>'+esc(JSON.stringify(x,null,2))+'</pre>',details=(title,html,open=false)=>`<details ${open?'open':''}><summary>${esc(title)}</summary>${html}</details>`;
const blank=text=>`<div class="empty">${esc(text)}</div>`,date=t=>t?esc(t.slice(0,19).replace('T',' '))+' UTC':'—';
function dialog(title,html){modal.innerHTML=head(title,'',btn('closeModal','Close'))+html+'<p id="dialogError" class="danger space"></p>';on('closeModal',()=>modal.close());modal.showModal()}
let user,data,tax,rec;
async function api(url,body,method=body===undefined?'GET':'POST',revision,full=false){
 const headers={};if(user)headers['X-CSRF-Token']=user.csrf_token;
 if(body!==undefined)headers['Content-Type']='application/json';
 if(method==='POST')headers['Idempotency-Key']=crypto.randomUUID();
 if(revision)headers['If-Match']='"'+revision+'"';if(full)headers['X-Confirm-Full']='YES';
 const r=await fetch((url.startsWith('!')?'/api/v3'+url.slice(1):'/api/v1'+url),{method,headers,body:JSON.stringify(body)});
 let j=await r.json();if(!r.ok)throw Error([j.error?.code||r.status,Object.keys(j.error?.fields||{}).join(', '),j.error?.message].filter(Boolean).join(' · '));return j
}
const lookup=id=>data.rows.find(r=>r.id===id),scope=()=>rid?[rec]:data.rows,addr=(name,r,v)=>'/'+name+'/?rid='+r+(v?'&vid='+v:'');
const title=r=>r.source+' · '+(r.date||'Date unknown')+' · '+r.title;
const statusLabels={proposals:'Python tags',approved:'Approved',corrected:'Corrected',rejected:'Rejected',pending:'Pending',occurrences:'Verified ads'};
const coverageLabels={duration:'Total footage',selected:'Selected · unique',analyzed:'Analyzed',remaining:'Unanalyzed',verified:'Ad time · summed',unique:'Ad time · unique'};
function pager(n,s){return `<div class="row pad"><span>${n?1+s.page*s.size:0}–${Math.min(n,(s.page+1)*s.size)} of ${n}</span><div class="actions">${select('size','Rows', [10,25,50,100],s.size,null)}${btn('prev','Previous','',s.page?'':'disabled')}${btn('next','Next','',(s.page+1)*s.size>=n?'disabled':'')}</div></div>`}
function pages(s,draw){
 on('prev',()=>{s.page--;return draw()});on('next',()=>{s.page++;return draw()});on('size',()=>{s.page=0;s.size=+val('size');return draw()},'change');
 all('[data-sort]').forEach(el=>el.onclick=safe(()=>{s.dir=s.sort===el.dataset.sort&&s.dir==='asc'?'desc':'asc';s.sort=el.dataset.sort;s.page=0;return draw()}))
}
const columns=(map,s)=>Object.entries(map).map(([key,t])=>`<th><button data-sort="${key}">${t} ${s.sort===key?(s.dir==='desc'?'↓':'↑'):'↕'}</button></th>`).join('');
function remember(key){
 const table=document.querySelector('.table');if(!table)return;
 table.scrollTop=read(key+'scroll',0);table.onscroll=()=>save(key+'scroll',table.scrollTop);
 window.scrollTo(0,read(key+'window',0));window.onscroll=()=>save(key+'window',scrollY)
}
function filterForm(s,draw,key,defaults){
 $('filter').onsubmit=safe(e=>{e.preventDefault();for(let el of all('#filter input,#filter select'))s[el.id]=el.type==='checkbox'?el.checked:el.value.trim();s.page=0;save(key+'scroll',0);return draw()});
 on('reset',()=>{save(key,defaults);save(key+'scroll',0);location.reload()})
}
function scanAction(){on('rescan',async()=>{await api('!/scan',{});msg('Rescanning input folder…');await wait(800);location.reload()})}
function monitor(){if(data.scan.state==='Scanning'||data.rows.some(x=>x.state==='PREPARING'))setTimeout(async()=>{if(!modal.open&&!document.querySelector('input:checked')&&!document.activeElement.matches('input,select'))location.reload()},3500)}
function library(){
 const defaults={page:0,size:25,sort:'title',dir:'asc',flat:false},s=read('library',{...defaults}),allRows=data.rows;
 const selected=new Set(),fold=new Set(read('fold',[])),labels={activity:'Last activity',language:'Language',timezone:'Time zone',creatives:'Creatives',repeats:'Repeats',analyzed:'Analyzed',unique:'Unique ads',continuity:'Next recording',reviewers:'Reviewer'};
 const scan=data.scan;
 app.innerHTML=head(path==='logging'?'Choose a recording':'Recordings',allRows.length+' recordings  ·  '+unique(allRows.map(x=>x.source)).length+' sources  ·  Folder scan '+scan.state,
 link('/imports/','Import health')+btn('rescan','Rescan Folder','primary'))+
 metrics(data.totals,coverageLabels)+details('Review totals, creatives and processing errors',metrics(data.totals,{...statusLabels,creatives:'Ad creatives',stored_creatives:'Catalog creatives',verified_items:'All verified items',repeats:'Repeat ads',errors:'Errors'}))+
 '<form id="filter" class="filters">'+field('q','Recording search',s.q,'search','placeholder="Name or ID"')+
 ['platform','source'].map(k=>select(k,k==='source'?'Channel / account':'Platform',unique(allRows.map(x=>x[k])),s[k])).join('')+
 field('from','From',s.from,'date')+field('to','To',s.to,'date')+select('processing','Analysis',unique(allRows.map(x=>x.processing)),s.processing)+select('qc','QC status',unique(allRows.map(x=>x.qc)),s.qc)+select('reviewer','Reviewer',unique(allRows.flatMap(x=>x.reviewers)),s.reviewer)+
 '<button class="primary">Search</button>'+btn('reset','Reset')+'</form><section class="card"><div class="row pad"><div class="actions"><h2>Recording library</h2>'+btn('flat',s.flat?'Group by source':'Flat view')+btn('cols','Columns')+'</div><div class="actions"><span id="chosen" class="hint"></span>'+btn('assign','Assign metadata')+btn('batch','QC selected')+'</div></div><div id="results"></div></section>';
 function draw(){
  const rows=allRows.filter(r=>['processing','qc','source','platform'].every(k=>!s[k]||s[k]===r[k])&&(!s.reviewer||r.reviewers.includes(s.reviewer))&&(!s.q||(r.title+' '+r.id).toLowerCase().includes(s.q.toLowerCase()))&&(!s.from||r.date&&r.date>=s.from)&&(!s.to||r.date&&r.date<=s.to));
  const group=r=>r.source+'  /  '+(r.date||'Date unknown');
  rows.sort((a,b)=>(!s.flat&&group(a).localeCompare(group(b)))||String(a[s.sort]??'').localeCompare(String(b[s.sort]??''),undefined,{numeric:true})*(s.dir==='desc'?-1:1));
  const extra=s.extra||['activity'],slice=rows.slice(s.page*s.size,(s.page+1)*s.size);
  let html='',last;
  for(const r of slice){
   const k=group(r),id=r.id;
   if(!s.flat&&k!==last){last=k;let ids=rows.filter(x=>group(x)===k).map(x=>x.id);html+=`<tr class="group"><td colspan="30"><button class="link" data-fold="${esc(k)}">${fold.has(k)?'▸':'▾'} &nbsp;${esc(k)} · ${ids.length}</button> ${link('/qc/?ids='+ids.join(','),'Group QC')}</td></tr>`}
   if(!s.flat&&fold.has(k))continue;
   const resume=localStorage.getItem('daiReview:'+id);
   html+=`<tr><td><input aria-label="Select ${esc(r.title)}" type="checkbox" data-rid="${id}" ${selected.has(id)?'checked':''}></td>
   <td class="file">${esc(r.title)}<small>${esc(r.platform)} · ${esc(r.source)} · ${r.date||'Date unknown'} ${esc(r.broadcast_time||'')}</small><small>${esc(r.metadata_status||'Saved metadata')}${r.duplicate_review?' · Check duplicate':''}${r.previous_version?' · Replacement':''}</small></td>
   <td>${badge(r.available?'Ready':r.state==='READY'?'Offline':r.state)}<small>${r.width||'–'} × ${r.height||'–'} · ${r.has_audio?'Audio':'No audio'}</small></td><td>${r.duration||'—'}</td><td>${r.selected}</td>
   <td>${badge(r.processing)}<small>${r.progress}% · ${r.errors} errors</small></td><td>${badge(r.qc)}<small>${r.completed} / ${r.total} done</small></td><td>${r.pending}</td>
   ${extra.map(t=>'<td>'+(t==='activity'?date(r.activity):t==='continuity'?esc(r.continuity?r.continuity.state+' '+r.continuity.duration:'Unverified / none'):esc(r[t]??'—'))+'</td>').join('')}
   <td class="compact">${r.available?link(addr('logging',id),'Open / Log','primary')+link(addr('qc',id),'QC ('+r.pending+')')+'<br>'+link(addr('logging',id,resume),'Resume','link')+link(addr('reports',id),'Reports','link'):link('/imports/','Retry / relink')}</td></tr>`
  }
  $('results').innerHTML=html?'<div class="table"><table><thead><tr><th></th>'+columns({title:'Recording',available:'Video',duration:'Duration',selected:'Selected',processing:'Analysis',total:'QC',pending:'Pending',...Object.fromEntries(extra.map(k=>[k,labels[k]]))},s)+'<th>Actions</th></tr></thead><tbody>'+html+'</tbody></table></div>'+pager(rows.length,s):blank('No recordings found. Reset filters or rescan the input folder.');
  all('[data-fold]').forEach(b=>b.onclick=()=>{let t=b.dataset.fold;fold.has(t)?fold.delete(t):fold.add(t);save('fold',[...fold]);draw()});
  const count=()=>{$('chosen').textContent=selected.size+' selected';$('assign').disabled=$('batch').disabled=!selected.size};
  all('[data-rid]').forEach(b=>b.onchange=()=>{b.checked?selected.add(b.dataset.rid):selected.delete(b.dataset.rid);count()});
  count();save('library',s);pages(s,draw);remember('library')
 }
 on('batch',()=>location.href='/qc/?ids='+[...selected].join(','));
 on('assign',()=>assign([...selected].map(lookup)));
 on('cols',()=>{dialog('Optional columns',Object.entries(labels).map(([k,t])=>box('col'+k,t,(s.extra||['activity']).includes(k))).join('')+btn('apply','Apply','primary space'));on('apply',()=>{s.extra=Object.keys(labels).filter(k=>$('col'+k).checked);modal.close();draw()})});
 on('flat',()=>{s.flat=!s.flat;$('flat').textContent=s.flat?'Group by source':'Flat view';draw()});
 filterForm(s,draw,'library',defaults);scanAction();draw();monitor()
}
function assign(rows){
 let r=rows[0],single=rows.length===1;
 dialog('Assign '+rows.length+' recording(s)','<div class="grid">'+select('src','Platform / channel',data.sources.filter(x=>x.id!=='src_unassigned').map(x=>({code:x.id,label:x.platform+' · '+x.name})),single?r.source_id:'','Choose source')+btn('create','Add channel')+field('tz','Time zone',single?r.timezone:'')+field('lang','Language code',single?r.language:'')+field('day','Verified date','','date')+field('at','Verified start HH:MM:SS')+box('folder','Remember folder mapping')+'</div><p class="hint space">Leave date and time blank to keep saved values. Entering a date alone clears the start clock.</p>'+btn('apply','Save assignment','primary space'));
 on('src',()=>{let s=data.sources.find(x=>x.id===val('src'));if(s){$('tz').value=s.timezone;$('lang').value=s.language}},'change');
 on('create',async()=>{const name=prompt('Channel or account name');if(!name)return;let platform=prompt('Platform');if(!platform)return;
 let source=await api('/sources',{name,platform,code:prompt('Unique channel code'),language:prompt('Language code','hi'),timezone:prompt('IANA time zone','Asia/Kolkata')});data.sources.push(source);$('src').add(new Option(platform+' · '+name,source.id,true,true));$('src').dispatchEvent(new Event('change'))});
 on('apply',async()=>{await api('!/assign',{items:rows.map(({id,revision})=>({id,revision})),source_id:val('src'),language:val('lang'),timezone:val('tz'),date:val('day'),time:val('at'),folder:$('folder').checked});location.reload()})
}
function imports(){
 let s=data.scan;
 app.innerHTML=head('Import health','Last successful scan · '+(s.last_success?.slice(0,19).replace('T',' ')||'Never')+' UTC',link('/','Recordings')+btn('rescan','Rescan Folder','primary'))+
 badge(s.state)+metrics(s.counts||{},{discovered:'Discovered',Indexed:'Newly indexed',Unchanged:'Unchanged',Changed:'Replaced',Relinked:'Relinked',Copying:'Copying',Missing:'Missing',Failed:'Failed'})+
 '<p>Unassigned · '+(s.counts?.unassigned||0)+' (overlapping flag). Restore a missing file or move it under input_videos and rescan to relink matching bytes.</p><section class="card space pad">'+(s.files||[]).map(f=>{
 const r=lookup(f.recording_id);return `<div class="line row"><div><b>${esc(f.name)}</b><small>${esc(f.reason||r?.source||'')}</small></div><div class="actions">${badge(f.state)}${r?.available?link(addr('logging',r.id),'Open / Log'):r&&['PREVIEW_REQUIRED','FAILED'].includes(r.state)?btn('prep'+r.id,'Prepare preview'):btn('retry'+f.location_id,'Retry / relink')}</div></div>`}).join('')+'</section>';
 for(let f of s.files||[]){let r=lookup(f.recording_id);on('retry'+f.location_id,()=>$('rescan').click());if(r)on('prep'+r.id,async()=>{await api('!/prepare/'+r.id,{},'POST',r.revision);location.reload()})}
 for(const target of data.rows.filter(r=>r.alternatives?.length)){
  const donors=target.alternatives.map(lookup).filter(x=>x.available);
  if(!donors.length)continue;
  $('app').insertAdjacentHTML('beforeend','<section class="card pad">'+esc(target.title)+' · offline'+select('donor'+target.id,'Matching recording bytes',donors.map(d=>({code:d.id,label:title(d)})),null,null)+btn('relink'+target.id,'Relink matching media')+'</section>');
  on('relink'+target.id,async()=>{if(confirm('Confirm same asset? Keep both recordings and their own tags.')){await api('!/relink/'+target.id,{from_id:val('donor'+target.id),verified_same_asset:true},'POST',target.revision);location.reload()}})
 }
 scanAction();monitor()
}

async function queue(){
 const group=param.get('ids')?.split(',')||[],ids=rid?[rid]:group,key='queue'+ids.join(),defaults={page:0,size:25,status:'',sort:'start_time',dir:'asc'},s=read(key,{...defaults});
 save('return',location.pathname+location.search);
 app.innerHTML=head('Quality control',rid?title(rec):ids.length?ids.length+' selected recordings':'All channels and recordings',link('/','Recordings')+(rid?link(addr('logging',rid),'Open / Log','primary')+link(addr('reports',rid),'Reports'):''))
 +'<form class="filters" id="filter">'+field('q','Search',s.q,'search')+select('track','Track',['MAIN','OVERLAY','INTEGRATION','AUDIO'],s.track)+select('placement','Placement',tax.positions,s.placement)+select('origin','Origin',['LOCAL','MANUAL'],s.origin)+field('from','Start',s.from,'text','placeholder="HH:MM:SS"')+field('to','End',s.to,'text','placeholder="HH:MM:SS"')+field('brand_name','Brand',s.brand_name)+field('product_name','Product',s.product_name)+field('reviewer','Reviewer',s.reviewer)+box('related','Related',s.related)+box('unknown','Unclassified',s.unknown)+box('thumb','Thumbnails',s.thumb)+'<button class="primary">Search</button>'+btn('reset','Reset')+'</form><div class="card" id="queue"></div>';
 async function draw(){
  save(key,s);let p=new URLSearchParams();ids.forEach(i=>p.append('rid',i));for(let [k,v] of Object.entries(s))if(v)p.set(k,v);
  let {rows,total,counts,order}=await api('!/queue?'+p);
  if(!rows.length&&total&&s.page){s.page--;return draw()}
  save('order',order);save('scope',p.toString());
  let c=['All','Pending','Approved','Corrected','Rejected'];
  $('queue').innerHTML='<div class="row pad"><div class="tabs">'+c.map(t=>btn('tab'+t,t+'  '+(counts[t]||0),(s.status||'All')===t?'on':'')).join('')+'</div><span class="hint">'+((counts.All||0)-(counts.Pending||0))+' completed · '+counts.Related+' related · '+(counts.python||0)+' Python proposals · '+(counts.verified||0)+' verified ads</span></div>'+
  (rows.length?'<div class="table"><table><thead><tr><th></th>'+columns({tag:'Tag ID',source:'Source / file',start_time:'Start',end_time:'End',duration:'Duration',role:'Content',placement:'Position',brand_name:'Brand',product_name:'Product',status:'QC state',origin:'Evidence'},s)+'<th>Details</th></tr></thead><tbody>'+rows.map(x=>`
   <tr tabindex="0" data-open="${x.id}" class="${read('last')===x.id?'chosen':''}"><td>${link(addr('logging',x.rid,x.id),'Inspect','primary')}${s.thumb?'<img class="thumb" data-thumb="'+x.id+'" alt="Source frame">':''}</td><td title="${esc(x.tag)}">${esc(x.tag.slice(-8))}${x.related?'<small>Related</small>':''}</td>
   <td class="file">${esc(x.source)}<small>${esc(x.recording)}</small></td><td class="clock">${x.start_time}</td><td class="clock">${x.end_time}</td><td>${x.duration}${x.legacy_duration?'<small>Clock v2</small>':''}</td>
   <td>${esc(x.role==='UNKNOWN'?'Unclassified':x.role)}</td><td>${esc(x.placement)}</td><td>${esc(x.brand_name||'Unknown')}</td><td>${esc(x.product_name||'Unknown')}</td><td>${badge(x.status)}</td><td>${esc(x.origin)} ${x.readiness==='PARTIAL'?badge('Partial'):''}</td>
   <td>${details('Info','<p>'+esc(x.reason)+'</p><small>'+esc(x.reviewer||'No reviewer')+' · r'+x.revision+' · '+esc(x.confidence)+'</small>'+btn('history'+x.id,'History','link'))}</td></tr>`).join('')+'</tbody></table></div>'+pager(total,s):blank('No matching reviews. Reset filters or open a recording to log a range.'));
  for(let t of c)on('tab'+t,()=>{s.status=t==='All'?'':t;s.page=0;return draw()});
  let thumbs=[];
  for(let x of rows){
   let tr=document.querySelector('[data-open="'+x.id+'"]');
   tr.onclick=e=>{if(!e.target.closest('details,a'))location.href=addr('logging',x.rid,x.id)};
   tr.onkeydown=e=>{if(e.target===tr&&e.key==='Enter')tr.click()};
   on('history'+x.id,async()=>dialog('QC history',json((await api('!/detail/'+x.id)).history)));
   if(s.thumb)thumbs.push(async()=>{let img=tr.querySelector('img');if(img.isConnected){let f=await api('/recordings/'+x.rid+'/frame?'+(x.start_ref?'ref='+x.start_ref:'at='+x.start_time));if(f.image_url)img.src=f.image_url}})
  }
  pages(s,draw);remember(key);for(let f of thumbs)await f().catch(()=>{})
 }
 filterForm(s,draw,key,defaults);await draw()
}
async function reports(){
 let rows=data.rows.filter(x=>x.state==='READY');
 app.innerHTML=head('Reports','One scope for both exports · original proposals stay intact',link('/','Recordings'))+
 '<section class="card pad"><div class="grid"><div>'+rows.map(x=>box(x.id,title(x),rid?x.id===rid:true)).join('<br>')+'</div><div><div class="grid">'+field('from','Date from','','date')+field('to','Date to','','date')+select('format','Format',[{code:'EXCEL',label:'Excel workbook'},{code:'CSV',label:'CSV'}],'EXCEL',null)+'</div><p class="hint space">Dates use the recording calendar. Undated items are excluded when filtering by date. Each recording keeps its own run ID.</p></div></div><div id="counts"></div><div class="actions">'+btn('BEFORE_QC','Download RAW Report','primary')+btn('AFTER_QC','Download After QC Report','green')+'</div><div class="space" id="downloads"></div></section>';
 const scope=()=>({recording_ids:rows.filter(x=>$(x.id).checked).map(x=>x.id),...(val('from')?{date_from:val('from')}:{}),...(val('to')?{date_to:val('to')}:{})});
 async function show(){
  let p=new URLSearchParams();for(let [k,v] of Object.entries(scope()))for(let z of [].concat(v))p.append(k,z);
  $('counts').innerHTML='';if(!scope().recording_ids.length)return;
  let x=await api('/reports/qc-summary?'+p);
  $('counts').innerHTML=metrics(x,{python_count:'Python tags',approved_count:'Approved',corrected_count:'Corrected',rejected_count:'Rejected',pending_count:'Pending'})+'<p class="hint">'+x.recording_ids.length+' recording(s) · '+(x.pending_count?'QC in progress':'Includes only recorded decisions')+'</p>'
 }
 all('main input').forEach(el=>el.onchange=safe(show));
 for(let fmt of ['BEFORE_QC','AFTER_QC'])on(fmt,async()=>{
  $(fmt).disabled=true;
  try{
   msg('Preparing report…');let r=await api('/reports',{...scope(),format:fmt+(val('format')==='CSV'?'_CSV':''),coverage_scope:'FULL_RECORDING',qa:false,include_unresolved:false});
   for(let i=0;r.state==='QUEUED'&&i<150;i++){await wait(700);r=await api('/reports/'+r.id)}
   if(!r.download_url)throw Error('Report '+r.state+' · retry');
   const a=document.createElement('a');a.href=r.download_url;a.download=r.filename;a.textContent=r.filename;a.className='line';a.style.display='block';$('downloads').prepend(a);a.click();msg('Report ready')
  }finally{$(fmt).disabled=false}
 });await show()
}

async function workspace(){
 if(!rec?.available)throw Error('Recording offline. Use Import health to relink it.');
 const base='/recordings/'+rid,revpath='!/draft/'+rid+'/'+(vid||'new');
 const [timeline,arr,resume,d,draft]=await Promise.all([api('!/timeline/'+rid),fetch('/api/v3/frames/'+rid).then(r=>r.arrayBuffer()),api(base+'/resume'),vid?api('!/detail/'+vid):null,api(revpath)]);
 if(d&&d.review.recording_id!==rid)throw Error('Recording does not match review.');
 const pts=Float64Array.from(new BigUint64Array(arr),Number),last=pts.length-1,end=pts[last],r=d?.review,p=d?.proposal,current=d?.final[0]||p;
 const open=r?.state==='OPEN',returnUrl=read('return',addr('qc',rid)),order=read('order',[]),index=order.findIndex(o=>o.id===vid);
 if(vid){save('last',vid);localStorage.setItem('daiReview:'+rid,vid)}
 function route(x){location.href=x?addr('logging',x.rid,x.id):returnUrl}
 const chips=(group,id)=>'<div class="chips" id="'+id+'">'+tax[group].filter(x=>x.active).map(x=>`<label><input type="checkbox" value="${x.code}">${esc(x.label)}</label>`).join('')+'</div>';
 const labelOpts=select('surface_code','In-content surface',tax.surfaces,'','Unassigned')+select('ad_category','Category',tax.ad_categories,'','Unassigned')+select('sentiment','Sentiment',tax.sentiments,'','Unassessed')+field('sentiment_target','Sentiment target')+field('sentiment_evidence','Sentiment evidence');
 const idShort=x=>x?x.slice(-9):'Unassigned';
 const rel=d?.links.find(x=>x.child===vid),editable=!vid||open;
 app.innerHTML=head(vid?'Review · '+idShort(p.id):'Advertisement logging',title(rec)+' · '+rec.duration,
 link('/','Recordings')+(vid?link(returnUrl,'Back to list')+btn('previous','Previous','',index>0?'':'disabled')+btn('nextPending','Next pending')+link(addr('logging',rid),'Log'):link(addr('qc',rid),'QC queue'))+link(addr('reports',rid),'Reports'))+
 `<div class="split" id="split"><div class="player"><section class="card">
 <div class="row controls"><div class="tabs">${btn('full','Full Video')}${vid?btn('inspect','Inspect'):''}</div>
 <span id="clock" class="clock"></span><label>Width <input aria-label="Player width" id="width" type="range" min="40" max="72" value="57"></label></div>
 <div class="picture" id="picture"><video id="video" playsinline preload="auto"></video><img hidden id="still" style="position:absolute;width:100%;height:100%;object-fit:contain" alt="Exact frame"><canvas id="draw"></canvas></div>
 <input id="seek" type="range" aria-label="Seek by frame" min="0" max="${last-1}" value="0">
 <div class="controls">${btn('play','Play','primary')}${btn('replay','Replay')}${btn('back','−1 frame')}${btn('forward','+1 frame')}<select aria-label="Speed" id="speed">${[.5,1,1.5,2,4,8].map(n=>'<option value="'+n+'">'+n+'×</option>').join('')}</select>${btn('mute','Mute')}${btn('fs','Fullscreen')}${btn('drawMode','Draw region')}${btn('undo','Undo box')}</div>
 <div class="timeline"><div class="row"><small id="frameHint"></small><label>Zoom <input id="zoom" type="range" min="1" max="100" value="1"></label></div>
 ${['MAIN','Overlay','Marks'].map(k=>'<div class="track">'+k+'<div class="lane '+k.toLowerCase()+'" id="'+k+'"></div></div>').join('')}
 <small id="rangeHint"></small></div></section>
 <div id="evidence" class="card pad evidence"></div></div>
 <aside class="card side"><div class="pad"><div class="row"><h2>${vid?'Manual QC':'New mark'}</h2>${vid?badge(open?'Pending':r.action):btn('clear','New mark','link')}</div>
 <div id="draftNote"></div><div id="form"><div class="grid space">
 ${field('start_time','Start · HH:MM:SS')}${field('end_time','End · HH:MM:SS')}
 ${btn('start','Set start  [S]')}${btn('end','Set end  [E]')}</div>
 <div class="row line"><b id="duration">—</b><span class="hint" id="broadcast"></span>${btn('eof','Use recording end','link')}</div>
 ${vid?'<div class="grid space">'+select('role','Content type',['COMMERCIAL','SPONSOR','PROMO','EDITORIAL','UNKNOWN'])+select('placement','Placement',tax.positions)+field('brand_name','Brand')+field('product_name','Product')+field('variant','Variant')+field('offer','Offer')+'</div><div class="space soft" id="mapping"></div>'+box('map','Confirm product mapping on save'):
 '<div class="space">'+select('scope','Mark type',tax.scopes,'RANGE',null)+'</div>'+details('Advertisement positions',chips('positions','positions'),true)}
 <div class="grid space">${labelOpts}</div>
 ${details('Advertisement tags',chips('types','types'),!vid)}
 ${vid?'<label>Corrected transcript<textarea id="transcript" placeholder="Blank keeps original evidence"></textarea></label>':box('incomplete','Incomplete · wait for more selected footage')}
 <label class="space">Notes<textarea id="notes"></textarea></label>
 ${vid?field('reason','Decision or rejection reason')+box('adjust','Correct boundaries within selection')+box('rejectNext','Reject with reason on Save & Next'):''}
 </div><div id="context"></div></div>
 <div class="actions foot">${editable?btn('draft','Save draft'):''}
 ${!vid?btn('save','Save mark','primary'):open?btn('approve','Approve','green')+btn('correct','Correct & Save')+btn('reject','Reject','danger')+btn('cut','Split')+btn('merge','Merge','',d.peers.length?'':'disabled')+btn('saveNext','Save & Next','primary'):btn('reopen','Reopen for correction','primary')}
 </div><div class="pad" id="marks"></div></aside></div>`;
 const v=$('video'),canvas=$('draw'),seek=$('seek'),still=$('still'),ctx=canvas.getContext('2d');
 let mode=false,offset=0,low=0,high=last-1,idx=0,focus=0,zoom=1,regions=[],refs={},editing=null,dirty=false,generation=0,drawStart,drag,clip=null,seq=0,holding=false;
 let savedSpeed=resume.speed||1; $('speed').value=savedSpeed;
 const frame=i=>api(base+'/frame?frame_index='+i);
 function at(t){let a=0,b=last;while(a<b){let m=Math.ceil((a+b)/2);if(pts[m]<=t)a=m;else b=m-1}return a}
 const clamp=n=>Math.max(low,Math.min(n,high)),exact=k=>refs[k]?pts[refs[k].index]:parse(val(k+'_time'));
 const labels=['ad_category','sentiment','surface_code','sentiment_target','sentiment_evidence'];
 const checked=id=>all('#'+id+' input:checked').map(x=>x.value);
 function sourceTime(t){
  if(!rec.recording_start_utc||rec.metadata_status==='Inferred'||!Number.isFinite(t))return '';
  return new Date(Date.parse(rec.recording_start_utc)+t).toLocaleString('sv-SE',{timeZone:rec.timezone,hour12:false})+' · '+rec.timezone
 }
 function sizes(){
  let factor=Math.min(v.clientWidth/rec.width,v.clientHeight/rec.height);canvas.width=Math.round(rec.width*factor);canvas.height=Math.round(rec.height*factor);paint()
 }
 function paint(extra){
  ctx.clearRect(0,0,canvas.width,canvas.height);ctx.strokeStyle='#2dfac8';ctx.lineWidth=2;
  for(let b of (regions.length?regions:d?.masks||[]).concat(extra||[])){ctx.strokeRect(b.x*canvas.width,b.y*canvas.height,b.w*canvas.width,b.h*canvas.height)}
 }
 new ResizeObserver(sizes).observe(v);
 on('width',()=>$('split').style.setProperty('--left',val('width')+'%'),'input');
 const point=e=>{let b=canvas.getBoundingClientRect();return [Math.min(1,Math.max(0,(e.clientX-b.left)/b.width)),Math.min(1,Math.max(0,(e.clientY-b.top)/b.height))]};
 const rect=e=>{let [x,y]=point(e),[a,b]=drawStart;return {group:'region-1',x:Math.min(a,x),y:Math.min(b,y),w:Math.abs(x-a),h:Math.abs(y-b)}};
 on('drawMode',()=>{v.pause();canvas.classList.toggle('draw');$('drawMode').classList.toggle('on')});
 canvas.onpointerdown=e=>{drawStart=point(e);canvas.setPointerCapture(e.pointerId)};
 canvas.onpointermove=e=>{if(drawStart)paint(rect(e))};
 canvas.onpointerup=e=>{if(drawStart){let b=rect(e);if(b.w>.003&&b.h>.003){regions.push(b);dirty=true}drawStart=null;paint();crop();tick()}};
 on('undo',()=>{regions.pop();dirty=true;paint();crop();tick()});
 function crop(){
  if(!$('crop'))return;
  $('crop').replaceChildren();for(let b of (regions.length?regions:d?.masks||[])){
   let c=document.createElement('canvas');c.width=Math.max(1,b.w*rec.width);c.height=Math.max(1,b.h*rec.height);
   const source=still.hidden||!still.naturalWidth?v:still;if(source===v&&v.readyState<2)continue;
   c.getContext('2d').drawImage(source,b.x*rec.width,b.y*rec.height,c.width,c.height,0,0,c.width,c.height);
   let img=new Image();img.src=c.toDataURL();img.alt='Region crop';$('crop').append(img)
  }
 }
 function windowRange(){let w=end/zoom;let a=Math.max(0,Math.min(end-w,focus-w/2));return [a,a+w]}
 function lanes(){
  let [a,b]=windowRange(),pos=t=>100*(t-a)/(b-a),L=exact('start'),H=exact('end');
  for(let key of ['MAIN','Overlay','Marks']){
   let lane=$(key);lane.replaceChildren();
   let items=key==='Marks'?timeline.marks.filter(x=>x.state!=='DELETED'):timeline.lanes.filter(x=>(['MAIN','AUDIO'].includes(x.track))===(key==='MAIN'));
   for(let x of items){
    let lo=pts[x.first],hi=pts[x.limit];if(lo>=b||hi<=a)continue;
    let z=document.createElement('button');z.title=[x.start_time,x.end_time,x.placement||x.scope,x.status||x.state].join(' · ');z.setAttribute('aria-label',z.title);z.style.left=pos(lo)+'%';z.style.width=100*(hi-lo)/(b-a)+'%';
    z.onclick=e=>{e.stopPropagation();if(x.vid)location.href=addr('logging',rid,x.vid);else if(!vid)loadMark(x);else go(x.first)};lane.append(z)
   }
   if(H>L)lane.insertAdjacentHTML('beforeend',`<span class="interval" style="left:${pos(L)}%;width:${pos(H)-pos(L)}%"></span>`);
   if(key==='Marks'&&editable)for(let side of ['start','end']){
    let edge=document.createElement('span');edge.className='edge';edge.style.left='calc('+pos(exact(side))+'% - 4px)';edge.onpointerdown=e=>{e.stopPropagation();drag=side;v.pause()};lane.append(edge)
   }
   lane.insertAdjacentHTML('beforeend','<span class="needle"></span>');lane.onclick=e=>go(at(a+(b-a)*e.offsetX/lane.clientWidth))
  }
  $('rangeHint').textContent=clock(a)+' — '+clock(b)+' · Gold = selected interval   /   Red = playhead';
  $('duration').textContent=current?.parts?'Combined airing · '+current.duration:H>L?'Duration '+clock(parse(val('end_time'))-parse(val('start_time')))+' · '+(at(H)-at(L))+' frames':'Select start and end';
  $('broadcast').textContent=sourceTime(L);tick()
 }
 window.addEventListener('pointermove',e=>{if(!drag)return;let [a,b]=windowRange(),box=$('Marks').getBoundingClientRect();setPoint(drag,Math.max(0,Math.min(last,at(a+(b-a)*(e.clientX-box.left)/box.width))))});
 window.addEventListener('pointerup',()=>drag=null);
 on('zoom',()=>{zoom=+val('zoom');focus=pts[idx];lanes()},'input');
 function tick(){
  seek.value=idx;$('clock').textContent=clock(pts[idx])+' / '+rec.duration;
  $('frameHint').textContent='Frame '+(idx+1)+' / '+last+' · '+(mode?'Inspect '+clip.start_time+' – '+clip.end_time:'Full recording')+' · '+regions.length+' boxes';
  let [a,b]=windowRange();all('.needle').forEach(el=>el.style.left=(100*(pts[idx]-a)/(b-a))+'%')
 }
 async function hold(i){
  let id=++seq;holding=true;idx=clamp(i);tick();let f=await frame(idx);
  if(id!==seq||!holding)return;
  still.onload=()=>{if(seq===id&&holding){still.hidden=false;crop()}};still.src=f.image_url
 }
 function go(i,freeze=true){
  v.pause();seq++;still.hidden=true;holding=false;idx=clamp(i);v.currentTime=Math.max(0,(pts[idx]-offset)/1000);tick();if(freeze)hold(idx).catch(e=>msg(e.message))
 }
 function transport(interval,initial){
  const g=++generation;seq++;holding=false;still.hidden=true;v.pause();clip=interval;mode=!!interval;
  low=mode?interval.first:0;high=mode?Math.min(last-1,interval.limit-1):last-1;
  offset=mode?pts[low]:-timeline.offset;seek.min=low;seek.max=high;
  $('full').classList.toggle('on',!mode);$('inspect')?.classList.toggle('on',mode);
  v.onloadedmetadata=()=>{if(g!==generation)return;v.playbackRate=savedSpeed;sizes();go(initial??low,!!interval);crop()};
  v.onended=()=>{if(g===generation)hold(high).catch(e=>msg(e.message))};
  v.onerror=()=>{if(g===generation)msg('Playback unavailable. Use frame stepping or check Import health.')};
  v.src=mode?'/api/v3/clip/'+rid+'/'+vid+(interval===p?'':'?event='+interval.id):baseUrl();
  idx=clamp(initial??low);focus=pts[idx];zoom=mode?Math.min(100,Math.max(1,Math.floor(end/Math.max(1,2*(pts[high+1]-pts[low]))))):1;$('zoom').value=zoom;lanes()
 }
 function baseUrl(){return '/api/v1'+base+'/preview'}
 function update(){
  if(!holding&&!v.seeking&&v.readyState>=2){idx=clamp(at(v.currentTime*1000+offset+0.1));tick()}
  requestAnimationFrame(update)
 }
 v.onplay=()=>{$('play').textContent='Pause';holding=false;seq++;still.hidden=true};
 v.onpause=()=>{$('play').textContent='Play';crop()};
 async function play(restart=false){
  if(!restart&&!v.paused){v.pause();return}
  if(restart||idx>=high||v.ended)go(low,false);
  await v.play()
 }
 on('play',()=>play());on('replay',()=>play(true));on('full',()=>transport(null,idx));on('inspect',()=>transport(current));
 on('seek',()=>go(+seek.value,false),'input');on('seek',()=>go(+seek.value),'change');
 on('back',()=>go(idx-1));on('forward',()=>go(idx+1));
 on('speed',()=>{v.playbackRate=savedSpeed=+val('speed')},'change');
 on('mute',()=>{v.muted=!v.muted;$('mute').textContent=v.muted?'Unmute':'Mute'});
 on('fs',()=>$('picture').requestFullscreen());
 function setPoint(side,i){$(''+side+'_time').value=clock(pts[i]);refs[side]={index:i};dirty=true;lanes()}
 on('start',()=>setPoint('start',idx));on('end',()=>setPoint('end',idx));on('eof',()=>setPoint('end',last));
 document.addEventListener('keydown',e=>{if(modal.open||e.altKey||e.metaKey||e.ctrlKey||e.target.closest('input:not([type=range]):not([type=checkbox]),select,textarea,[contenteditable]')||(!['s','e'].includes(e.key.toLowerCase())&&e.target.closest('button,input')))return;let id=({s:'start',e:'end',' ':'play',arrowleft:'back',arrowright:'forward'})[e.key.toLowerCase()];if(id){e.preventDefault();$(id).click()}});
 $('form').oninput=e=>{dirty=true;if(e.target.id.endsWith('_time')){delete refs[e.target.id.split('_')[0]];lanes()}};
 window.onbeforeunload=e=>{if(dirty){e.preventDefault();e.returnValue=true}};
 function fill(x){
  for(let el of all('#form input,#form select,#form textarea')){
   if(el.type==='checkbox')el.checked=el.id?!!x[el.id]:(x[el.closest('.chips').id==='positions'?'position_codes':'type_codes']||x.features||[]).includes(el.value);
   else el.value=x[el.id]??(el.id==='notes'?x.note:el.id==='scope'?'RANGE':'')??''
  }
  refs={};for(let k of ['start','end'])if(x[k+'_ref'])refs[k]={index:k==='start'?x.first:x.limit,token:x[k+'_ref']};
  regions=[...(x.regions||[])];dirty=false;paint();lanes()
 }
 function loadMark(m){
  if(dirty&&!confirm('Discard unsaved edits?'))return;
  editing=m;fill(m||{start_time:clock(pts[idx])});$('save').textContent=m?'Update mark':'Save mark';if(m)go(m.first)
 }
 on('clear',()=>loadMark(null));
 async function bounds(){
  let obj={};for(let k of ['start','end']){
   obj[k+'_time']=val(k+'_time');obj[k+'_ref']=refs[k]?(refs[k].token||(await frame(refs[k].index)).frame_ref):null
  }return obj
 }
 const readLabels=()=>Object.fromEntries(labels.map(k=>[k,k.startsWith('sentiment_')&&!val('sentiment')?null:k==='surface_code'&&val('placement')!=='IN_SCENE'&&!checked('positions').includes('IN_SCENE')?null:val(k)||null]));
 async function values(){
  return {...await bounds(),...readLabels(),regions,scope:val('scope'),type_codes:checked('types'),position_codes:checked('positions'),incomplete:!!$('incomplete')?.checked,note:val('notes')||null,
  ...Object.fromEntries(['role','placement','brand_name','product_name','variant','offer','transcript','reason','adjust','map'].filter(k=>$(k)).map(k=>[k,$(k).type==='checkbox'?$(k).checked:val(k)])),first:refs.start?.index,limit:refs.end?.index}
 }
 async function storeDraft(clear=false){
  await api(revpath,{version:rec.media_version,revision:r?.revision,mark:editing?.id,markRevision:editing?.revision,values:clear?null:await values()},'PUT');dirty=false
 }
 on('draft',async()=>{await storeDraft();msg('Draft saved')});
 if(draft.values&&draft.version===rec.media_version&&draft.revision===r?.revision){
  $('draftNote').innerHTML=btn('recover','Recover saved draft','link');on('recover',()=>{editing=timeline.marks.find(x=>x.id===draft.mark);if(draft.mark&&draft.markRevision!==editing?.revision)throw Error('Stale draft');fill(draft.values);dirty=true;msg('Draft restored')})
 }
 function resumeHere(){
  if(mode||!v.readyState||end<500)return;
  fetch('/api/v1'+base+'/resume',{method:'PUT',headers:{'Content-Type':'application/json','X-CSRF-Token':user.csrf_token},body:JSON.stringify({position:clock(Math.min(pts[idx],end-500)),speed:savedSpeed}),keepalive:true}).catch(()=>{})
 }
 window.addEventListener('pagehide',resumeHere);
 if(!vid){
  $('evidence').innerHTML='<h2>Selection</h2><p class="hint">Set the first included frame with S and the first excluded frame with E. Save marks, then select only the intervals to submit.</p><div id="crop"></div><div id="estimate"></div><div id="jobs"></div>';
  fill({start_time:clock(0)});transport(null,at(parse(resume.position||clock(0))));update();
  on('save',async()=>{
   let b=await values();delete b.first;delete b.limit;
   b.media_version=rec.media_version;b.taxonomy_version='v2';
   let saved=await api(editing?'/annotations/'+editing.id:base+'/annotations',b,editing?'PATCH':'POST',editing?.revision);
   await storeDraft(true);editing=null;await refresh();fill({start_time:saved.end_time,start_ref:saved.end_ref,first:timeline.marks.find(m=>m.id===saved.id).limit});$('save').textContent='Save mark';msg('Saved · '+saved.duration+' · Select to submit')
  });
  await refresh();await jobs();return
 }

 async function refresh(){
  Object.assign(timeline,await api('!/timeline/'+rid));lanes();
  $('marks').innerHTML=head('Saved marks',timeline.marks.filter(x=>x.state!=='DELETED').length+' active · none selected by default')+
   timeline.marks.map((m,i)=>`<div class="line"><div class="row">${m.state==='DELETED'?'Removed':box('pick'+i,m.start_time+' – '+m.end_time)}${badge(m.state)}</div><small>${esc([m.scope,...m.position_codes||[],m.incomplete?'Incomplete':'',m.note].filter(Boolean).join(' · '))}</small>
    ${m.state==='DELETED'?btn('restore'+i,'Restore','link'):!m.linked_airing?btn('edit'+i,'Edit','link')+btn('remove'+i,'Remove','link danger'):badge('Linked')}</div>`).join('')+
    select('schedule','Processing mode',[{code:'AUTO',label:'Auto'},{code:'LOW_MEMORY',label:'Low memory'},{code:'PERFORMANCE',label:'Performance'},{code:'TRANSCRIPTION_ONLY',label:'Transcription only'},{code:'VISUAL_ONLY',label:'Visual analysis only'}],read('schedule','AUTO'),null)+
    '<small>Mode applies to new submissions. Resume keeps the original scope. Auto, Low memory and Performance can adjust resume scheduling.</small>'+
    '<div class="actions space">'+btn('submit','Submit selected · offline','primary')+btn('manual','Manual review')+btn('join','Join across recordings')+'</div>';
  timeline.marks.forEach((m,i)=>{
   on('edit'+i,()=>loadMark(m));on('pick'+i,()=>preview(),'change');
   for(let [action,url,method] of [['restore','/restore','POST'],['remove','','DELETE']])on(action+i,async()=>{
    if(!confirm(action+' this mark? History is retained.'))return;
    await api('/annotations/'+m.id+url,{},method,m.revision);await refresh();loadMark(null);await preview()
   })
  });
  on('schedule',()=>save('schedule',val('schedule')),'change');
  on('submit',()=>submit(false));on('manual',()=>submit(true));on('join',join);await preview()
 }
 function chosen(){return timeline.marks.filter((m,i)=>$('pick'+i)?.checked)}
 function items(){return chosen().map(m=>({annotation_id:m.id,revision:m.revision}))}
 async function preview(selection=items()){
  if(!selection.length){$('estimate').innerHTML='<small>No footage selected for analysis.</small>';return}
  let t=await api('!/estimate/'+rid,{items:selection});
  $('estimate').innerHTML=metrics(t,{total:'Recording',summed_duration:'Selected',unique_duration:'Unique selected',processed:'Previously analyzed',remaining:'Unanalyzed'})+
    '<p>'+t.model+' · '+t.recordings+' recording · '+t.count+' marks. Speech eligibility is checked after matching.</p>';return t
 }
 async function submit(manual){
  let selection=items(),t=await preview(selection);if(!t)throw Error('Select saved marks first.');
  if(!confirm(manual?'Send selected complete items for human review without inference?':[val('schedule'),t.model,t.recordings+' recording · '+t.count+' marks','Recording '+t.total,'Selected '+t.summed_duration,'Unique '+t.unique_duration,'Previously analyzed '+t.processed,'Unanalyzed '+t.remaining,'Start offline analysis?'].join('\n')))return;
  if(!manual&&t.full&&!confirm('Confirm analysis of the ENTIRE recording?'))return;
  await api('/submissions',{recording_id:rid,items:selection,mode:manual?'MANUAL':'DEFAULT',...(manual?{}:{processing_mode:val('schedule')})},'POST',null,!manual&&t.full);
  await refresh();await jobs();msg(manual?'Sent to manual review':'Offline job submitted')
 }
 async function jobs(){
  clearTimeout(jobs.timer);
  let list=[],cursor;
  do{
   const page=await api(base+'/jobs?limit=200'+(cursor?'&cursor='+encodeURIComponent(cursor):''));
   list.push(...page.items.filter(j=>j.state!=='SUPERSEDED'));cursor=page.next_cursor
  }while(cursor);
  const status=j=>j.processing?.state||j.state;
  const n=(...states)=>list.filter(j=>states.includes(status(j))).length;
  const resources=await api('!/resources').catch(()=>null);
  const closed=['COMPLETED','REVIEW_REQUIRED'],active=['RUNNING','QUEUED','BACKOFF'];
  const resume=list.filter(j=>status(j)==='PAUSED');
  const showMode=()=>['AUTO','LOW_MEMORY','PERFORMANCE'].includes(val('schedule'))?{processing_mode:val('schedule')}:{};
  const memory=resources?.memory,engine=resources?.engine;
  const expanded=new Set(all('#jobs details[open]').map(x=>x.closest('[data-job]')?.dataset.job));
  $('jobs').innerHTML='<div class="row space"><h2>Processing</h2>'+link(addr('qc',rid),'Open QC')+'</div>'+
   (resources?'<div class="soft space"><b>'+esc(resources.model)+' · '+esc(resources.device)+'</b> · '+(engine.loaded?'Loaded':esc(engine.phase))+
    '<small>Available RAM '+memory.available+' / '+memory.total+' MiB · CPU '+memory.cpu+'% · Worker '+memory.worker+' MiB</small>'+
    details('Resource details',json(resources),expanded.has(undefined))+'</div>':'<p>Restart the backend to enable processing controls.</p>')+
   metrics({all:list.length,wait:n('QUEUED','BACKOFF','WAITING_CONTEXT'),running:n('RUNNING','CANCELLING'),paused:n('PAUSED'),failed:n('FAILED'),done:n(...closed)},
    {all:'Submitted',wait:'Waiting',running:'Running',paused:'Paused',failed:'Failed',done:'Completed'})+
   '<div class="row space"><small>'+list.filter(j=>j.state==='REVIEW_REQUIRED').length+' awaiting QC · '+n('CANCELLED')+' cancelled</small>'+
   (resume.length&&resources?btn('resumePending','Resume unfinished work ('+resume.length+')'):'')+'</div>'+
   list.map(j=>{
    const m=j.measurement||{},p=j.processing||{},s=status(j),stages=j.stages||{};
    const elapsed=s==='RUNNING'&&j.started_at?clock((j.slice_base?parse(j.slice_base):0)+Math.max(0,Date.now()-Date.parse(j.started_at))):j.elapsed;
    const action=(a,label)=>btn(a+j.id,label,'link');
    return '<div class="line" data-job="'+j.id+'"><div class="row">'+badge(s)+'<b>'+esc(j.stage)+' · '+j.progress_pct+'%</b><progress value="'+j.progress_pct+'" max="100"></progress></div>'+
     '<small>'+esc(j.selection||'')+' · '+esc(j.mode||'Existing')+' · '+esc(j.id.slice(4,12))+'</small>'+
     '<small>Elapsed '+esc(elapsed)+' · Completed '+(m.completed||'—')+' · Remaining '+(m.remaining||'—')+' · ASR '+(m.processed||'—')+' · Reused '+(m.reused||'—')+' · Matched '+(m.matched??'—')+'</small>'+
     '<small>Checkpoint '+esc(p.checkpoint||m.segments?.map(x=>x.end).sort().at(-1)||'—')+' · '+(m.throughput?m.throughput+'× real time':'Throughput pending')+(s==='RUNNING'&&m.eta?' · Estimated remaining '+m.eta:'')+'</small>'+
     (stages.qc?'<p>'+Object.entries(stages).map(([k,v])=>esc(k.replaceAll('_',' '))+' '+badge(v)).join(' ')+'</p>':'')+
     esc(j.stage==='ASR_RESOURCE_LIMIT'?'Legacy pause · memory and timeout were not recorded separately. Saved audio will be reused.':j.next_action||j.error?.message||'')+(s==='BACKOFF'?'<small>Waiting for memory recovery · retry '+p.retries+' of 2</small>':'')+
     (resources?'<div class="actions">'+(active.includes(s)?action('pause','Pause'):'')+
      (s==='PAUSED'||s==='CANCELLED'?action('resume','Resume'):'')+
      (s==='FAILED'?action('retry','Retry failed stage'):'')+
      ([...active,'PAUSED','FAILED'].includes(s)?action('cancel','Cancel'):'')+
      (closed.includes(s)&&stages.ocr==='FAILED'?action('ocr','Retry OCR'):'')+
      (closed.includes(s)&&stages.audio_fingerprint==='FAILED'?action('audio_fingerprint','Retry audio fingerprint'):'')+
      (j.mode==='VISUAL_ONLY'&&closed.includes(s)?action('speech','Transcribe missing audio'):'')+
      '</div>':'')+(j.transcript?details('Transcript','<p>'+esc(j.transcript)+'</p>'):'')+
     details('Interval log',json([j.inputs,j.warnings,m]),expanded.has(j.id))+'</div>'
   }).join('');
  const control=(j,a)=>api('!/jobs/'+j.id+'/'+a,['resume','retry'].includes(a)?showMode():{});
  for(const j of list)for(const a of ['pause','cancel','resume','retry','speech','ocr','audio_fingerprint'])on(a+j.id,async()=>{
   if(a==='cancel'&&!confirm('Cancel processing and retain saved evidence?'))return;
   if(a==='speech'&&!confirm('Transcribe missing eligible audio in this job?'))return;
   await control(j,a);await jobs()
  });
  on('resumePending',async()=>{
   if(!confirm('Resume '+resume.length+' paused jobs for this recording only? Saved checkpoints will be reused.'))return;
   try{for(const j of resume)await control(j,'resume')}finally{await jobs()}
  });
  if(list.some(j=>active.includes(status(j)))||engine?.loaded)jobs.timer=setTimeout(safe(jobs),3000);
  else if(resources)jobs.timer=setTimeout(safe(jobs),15000)
 }
 async function join(){
  let selected=chosen();if(selected.length!==1||selected[0].scope!=='ITEM')throw Error('Select one ITEM ending at the recording boundary.');
  let next=rec.continuity;if(next?.state!=='Adjacent')throw Error('Verify channel and broadcast times. '+(next?.state||'No adjacent recording.'));
  let other=lookup(next.next_id),candidates=(await api('!/timeline/'+other.id)).marks.filter(x=>x.scope==='ITEM'&&x.first===0&&x.state!=='DELETED'&&!x.linked_airing);
  if(!candidates.length)throw Error('Log a matching ITEM at the start of '+other.title+' first.');
  dialog('Join one verified airing',esc(title(other))+select('other','Second mark',candidates.map(x=>({code:x.id,label:x.end_time+' · '+x.position_codes.join(',')+' '+(x.note||'')})),null,null)+select('joinedRole','Type',['COMMERCIAL','SPONSOR'],null,null)+field('jb','Brand')+field('jp','Product')+field('jr','Review reason')+box('confirmJoin','I inspected both sides and confirm this is the same advertisement')+btn('apply','Confirm & publish one airing','green space'));
  on('apply',async()=>{let out=await api('!/join',{items:[selected[0],candidates.find(x=>x.id===val('other'))].map(({id,revision})=>({id,revision})),role:val('joinedRole'),brand_name:val('jb')||null,product_name:val('jp')||null,reason:val('jr'),confirm_same_ad:$('confirmJoin').checked});modal.close();await refresh();msg('Joined · '+out.duration)})
 }
 const evidence={...d.evidence[0],...d.additional};
 fill({...current,regions:current.regions||d.regions});transport(current);update();
 $('mapping').textContent='Product ID · '+(current.product_id||'Unassigned')+'  /  Creative ID · '+(current.creative_id||r.match?.creative_id||'Unassigned');
 if(!open)all('#form input,#form textarea,#form select,#form button').forEach(el=>el.disabled=el.id!=='reason');
 $('evidence').innerHTML='<div class="row"><h2>Source evidence</h2>'+badge(r.confidence)+'</div><p class="space">'+esc(r.reason)+'</p><div class="actions">'+btn('point','Original · '+p.start_time,'link')+btn('endFrame','Last included frame','link')+'</div><div id="crop"></div>'+
 [['Transcript',evidence.transcript],['Roman Hindi',evidence.roman_hindi],['Screen OCR',evidence.ocr_text?.join?.(' · ')||evidence.ocr_text]].map(([k,t])=>'<p class="line"><b>'+k+'</b> &nbsp; '+esc(t||'Unavailable')+'</p>').join('')+details('Fingerprint and detection reasons',json({match:r.match,evidence:d.evidence}))+details('Highlighted regions',json(d.regions.length?d.regions:{comparison_masks:d.masks,source:'Fingerprint geometry, verify manually'}));
 if(d.stages)$('evidence').insertAdjacentHTML('afterbegin','<p class="soft">QC '+badge(d.stages.qc)+' · Transcription '+badge(d.stages.transcription)+'</p>'+ (d.additional?details('Later machine evidence',json(d.additional)):''));
 on('point',()=>transport(p));on('endFrame',()=>go(high));v.onseeked=crop;
 $('context').innerHTML='<div class="space soft"><b>'+esc(p.start_time+' – '+p.end_time+' · '+p.duration)+'</b> · '+esc(p.placement)+' · '+esc(p.brand_name||'Unclassified')+'<small>'+esc(r.reason_for_decision||'No decision yet')+'</small>'+
 (p.legacy_duration?'<small>Clock v2 · historical duration '+p.legacy_duration+' retained</small>':'')+'</div>'+
 details('Original manual selections',json(d.marks))+details(r.origin==='LOCAL'?'Original Python proposal':'Manual proposal',json(p))+
 details('Provider suggestion',json(r.suggestion||r.routing||'Unavailable · external AI disabled'))+details('Final QC values',json(d.final))+
 details('QC history · revision '+r.revision,json(d.history))+
 details('Linked candidates ('+d.links.length+')',d.links.map(l=>link(addr('logging',rid,l.child===vid?l.parent:l.child),l.relation+' · '+idShort(l.child===vid?l.parent:l.child))+json(l.reason)).join(''),!!rel)+
 (open&&rel?select('parent','Main candidate',d.links.filter(x=>x.child===vid&&x.eligible).map(x=>({code:x.parent,label:x.label})),null,'Choose a verified main ad')+btn('part','Part of main ad')+btn('separate','Separate advertisement')+btn('move','Correct placement'):'')+(r.previous_decision&&open?btn('prior','Preserve prior decision'):'')+
 (d.final.length>1?d.final.map((x,i)=>btn('partPlay'+i,'Inspect part '+(i+1))).join(''):'');
 d.final.forEach((x,i)=>on('partPlay'+i,()=>transport(x)));
 if(current.parts){
  $('duration').textContent='Combined airing · '+current.duration;
  for(let part of current.parts){
   const id='show'+part.mark;
   $('context').insertAdjacentHTML('beforeend',btn(id,'Play '+part.start+' – '+part.end+' · '+part.broadcast,'link'));
   on(id,()=>{v.pause();dialog('Airing source interval','<video controls autoplay src="/api/v3/clip/'+rid+'/'+vid+'?event='+current.id+'&part='+part.recording_id+'"></video>');modal.onclose=()=>{modal.replaceChildren();modal.onclose=null}})
  }
 }
 on('previous',()=>route(order[index-1]));on('nextPending',()=>advance(true));on('move',()=>$('placement').focus());
 async function advance(pending=false){
  let q=read('scope','');if(!q||index<0){location.href=returnUrl;return}
  let fresh=await api('!/queue?'+q),valid=new Set(fresh.order.filter(x=>!pending||x.status==='Pending').map(x=>x.id));
  let next=order.slice(index+1).find(x=>valid.has(x.id));
  if(!next&&pending)next=order.slice(0,index).find(x=>valid.has(x.id));
  if(!pending&&!valid.has(vid))save('notice','Saved · previous review left the current filter');
  route(next)
 }
 async function decision(action,next=false){
  let reason=val('reason');if(!reason)throw Error('Enter a decision reason first.');
  let b={reason,action,proposal_ids:[p.id]},url='/reviews/'+vid+'/decision';
  if(['PART_OF','SEPARATE','REOPEN'].includes(action)){url='!/relation/'+vid;b.parent=val('parent')||rel?.parent;if(action==='PART_OF'&&!val('parent'))throw Error('Choose the corresponding main ad.');if(action==='REOPEN'&&!confirm('Reopen this decision and any linked split or merge for review?'))return}
  else if(['EDIT','SPLIT','MERGE'].includes(action)){
   let role=val('role'),placement=val('placement'),track=({FS:'MAIN',INT:'MAIN',IN_SCENE:role==='EDITORIAL'?'MAIN':'INTEGRATION',SPOKEN:'AUDIO'})[placement]||'OVERLAY';
   let product_name=val('product_name')||null,brand_name=val('brand_name')||null;
   let item={role,placement,track,brand_name,product_name,product_id:!$('map').checked&&brand_name===p.brand_name&&product_name===p.product_name?p.product_id:null,...await bounds(),...readLabels(),features:checked('types'),evidence_ids:p.evidence_ids};
   for(let name of ['transcript','offer','variant','notes'])if(val(name))item[name]=val(name);
   b.items=[item];if($('adjust').checked)b.adjust=true;
   if($('map').checked)b.confirm_product=true;
   if(JSON.stringify(regions)!==JSON.stringify(d.regions))b.regions=regions;
   if(action==='SPLIT'){
    let t=prompt('Split at HH:MM:SS',clock(pts[idx]));if(!t)return;
    b.items=[{...item,end_time:t,end_ref:null},{...item,start_time:t,start_ref:null,brand_name:prompt('Second brand',brand_name||'')||null,product_name:prompt('Second product',product_name||'')||null,product_id:null}]
   }
   if(action==='MERGE'){
    let peer=d.peers[0];if(!confirm('Merge adjacent proposal '+peer.start_time+' – '+peer.end_time+' · '+(peer.brand_name||'unknown brand')+'?'))return;
    b.proposal_ids.push(peer.id);item.end_time=peer.end_time;item.end_ref=peer.end_ref;item.evidence_ids=[...p.evidence_ids,...peer.evidence_ids]
   }
  }else if(action==='ACCEPT_PROPOSAL'&&dirty&&!confirm('Approve the original proposal without applying edits?'))return;
  await api(url,b,'POST',r.revision);await storeDraft(true);
  if(next)return advance();save('notice','Saved · '+action);location.reload()
 }
 for(let [id,action] of Object.entries({approve:'ACCEPT_PROPOSAL',correct:'EDIT',reject:'REJECT',cut:'SPLIT',merge:'MERGE',reopen:'REOPEN',part:'PART_OF',separate:'SEPARATE',prior:'PRESERVE_PRIOR'}))on(id,()=>decision(action));
 on('saveNext',()=>decision($('rejectNext').checked?'REJECT':'EDIT',true));
}
async function boot(){
 document.querySelector('nav a[href="/'+path+'/"]')?.classList.add('active');
 try{user=await api('/session')}catch{user=await api('/session',{email:'demo@demo.local',password:(await fetch('/api/v1/',{headers:{'X-DAI-Local':'bootstrap'}})).headers.get('X-DAI-Local')})}
 [data,tax]=await Promise.all([api('!/library'),api('/taxonomy')]);rec=lookup(rid);
 if(rid&&!rec)throw Error('This recording is not available in this workspace.');
 if(path==='qc')await queue();else if(path==='imports')imports();else if(path==='reports')await reports();else if(path==='logging'&&rec)await workspace();else library();
 const notice=read('notice','');if(notice){msg(notice);save('notice','')}
}
boot().catch(err=>{console.error(err);app.innerHTML=head('Unable to load this view',err.message,link('/','Return to recordings')+btn('retry','Retry','primary'));on('retry',()=>location.reload())});
