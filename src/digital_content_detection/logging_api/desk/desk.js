'use strict';
const $=id=>document.getElementById(id), all=s=>Array.from(document.querySelectorAll(s));
const val=id=>$(id).value.trim()||null, video=$('video'), apiRoot='/api/v1';
let user, taxonomy, sources, rec, marks=[], reviews=[], jobs=[], editing, review, tab='log';
let regions=[], frame, refs={}, selected=new Set(), timer, poll, version=0;
let readyIds=[],qcVersion=0;
function element(tag,text,cls){
  const el=document.createElement(tag);
  if(text!=null) el.textContent=text;
  if(cls) el.className=cls;
  return el;
}
function notice(text){
  clearTimeout(timer);
  $('toast').textContent=text;
  $('toast').hidden=false;
  timer=setTimeout(()=>$('toast').hidden=true,5500);
}
function run(fn){return async function(e){
  e?.preventDefault();
  if(this?.disabled)return;
  if(this?.tagName==='BUTTON')this.disabled=true;
  try{await fn(e)}catch(err){notice(err.message)}
  finally{if(this?.tagName==='BUTTON')this.disabled=false}
}}
function btn(text,fn,cls){
  const b=element('button',text,cls);b.onclick=run(fn);return b;
}
async function api(path,data,method=data===undefined?'GET':'POST',revision,full=false){
  
  const headers=full?{'X-Confirm-Full':'YES'}:{};
  if(user)headers['X-CSRF-Token']=user.csrf_token;
  let retry;
  if(method==='POST'&&path!=='/session'){
    const fingerprint=data instanceof FormData?[data.get('metadata'),data.get('file').name,data.get('file').size,data.get('file').lastModified]:data;
    const hash=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify([user.user.id,path,fingerprint,revision])));
    retry='dai-retry:'+Array.from(new Uint8Array(hash)).join('.');
    headers['Idempotency-Key']=sessionStorage.getItem(retry)||crypto.randomUUID();
    sessionStorage.setItem(retry,headers['Idempotency-Key']);
  }
  if(revision)headers['If-Match']='"'+revision+'"';
  let body=data;
  if(data!==undefined && !(data instanceof FormData)){
    headers['Content-Type']='application/json';body=JSON.stringify(data);
  }
  const res=await fetch((path.startsWith("/estimate/")?"/api/v3":apiRoot)+path,{method,headers,body});
  const json=await res.json();
  if(retry&&res.status<500)sessionStorage.removeItem(retry);
  if(!res.ok){
    const err=json.error||{};
    const help={STALE_REVISION:'This item changed. Refresh before editing.',CHOOSE_AIRING:'Already uploaded. Reopen it from the recording list or confirm a distinct airing.',
      SIGN_IN:'Session expired. Reload to sign in.',INVALID_INTERVAL:'Check start and end times.',COMPLETE_ITEM_REQUIRED:'Select complete single items with one position each.',
      PROTECTED_DECISION:'A verified decision already exists for this time and track.',INVALID_ASSESSMENT:'Sentiment needs a target and supporting words.'};
    throw new Error(help[err.code]||[err.code,err.message,Object.keys(err.fields||{}).join(', ')].filter(Boolean).join(' · '));
  }
  return json;
}
async function list(path){
  const rows=[];let cursor='';
  do{
    const r=await api(path+(cursor?(path.includes('?')?'&':'?')+'cursor='+encodeURIComponent(cursor):''));
    rows.push(...r.items);cursor=r.next_cursor;
  }while(cursor);
  return rows;
}
const base=()=>'/recordings/'+rec.id;
const seconds=s=>s.split(':').reduce((a,b)=>60*a+Number(b),0);
function time(t){
  t=Math.max(0,Math.floor(t));
  return [Math.floor(t/3600),Math.floor(t/60)%60,t%60].map(n=>String(n).padStart(2,'0')).join(':');
}
function options(id,group,first='Unassessed'){
  $(id).replaceChildren(new Option(first,''));
  for(const t of taxonomy[group])if(t.active)$(id).add(new Option(t.label,t.code));
}
function condition(){
  $('surfaceBox').hidden=val('position')!=='IN_SCENE';
  $('assessment').hidden=!val('sentiment');
  $('target').required=$('evidence').required=!$('assessment').hidden;
  $('mapLabel').hidden=user.simulation;
}
// Read presentation order from our own fast-start, no-B-frame MP4 proxy.
// Only the ordinal is sent to the lookup API. Original PTS stay server-side.
let frameTable,frameRequest=0,expectedSeek=null;
async function indexPreview(url){
  const res=await fetch(url,{headers:{Range:'bytes=0-4194303'}});
  if(res.status!==206)throw Error('Preview range unavailable');
  const view=new DataView(await res.arrayBuffer());
  const num=i=>view.getUint32(i);
  const text=i=>String.fromCharCode(...new Uint8Array(view.buffer,i,4));
  function boxes(start,end,name){
    const matches=[];
    for(let i=start;i+8<=end;){
      const len=num(i);
      if(len<8||i+len>end)break;
      if(text(i+4)===name)matches.push([i+8,i+len]);
      i+=len;
    }
    return matches;
  }
  const find=(parent,name)=>boxes(...parent,name)[0];
  const movie=find([0,view.byteLength],'moov');
  for(const track of boxes(...movie,'trak')){
    const media=find(track,'mdia');
    if(text(find(media,'hdlr')[0]+8)!=='vide')continue;
    const header=find(media,'mdhd')[0];
    const scale=num(header+(view.getUint8(header)===1?20:12));
    const samples=find(find(media,'minf'),'stbl');
    if(!scale||find(samples,'ctts'))break;
    const [offset,end]=find(samples,'stts');
    let tick=0;
    const pts=[];
    for(let i=offset+8;i+8<=end;i+=8){
      const n=num(i),step=num(i+4);
      if(!step||pts.length+n>2000000)throw Error('Unsupported frame table');
      for(let j=0;j<n;j++){pts.push(tick/scale);tick+=step}
    }
    if(!pts.length)break;
    pts.push(tick/scale);
    return pts;
  }
  throw Error('No presentation index');
}
function indexAt(table,time){
  let lo=0,hi=table.length;
  while(lo+1<hi){
    const mid=(lo+hi)>>1;
    if(table[mid]<=time+0.000001)lo=mid;else hi=mid;
  }
  return lo;
}
function clearFrame(){
  frameRequest++;expectedSeek=null;
  frame=null;$('still').hidden=true;$('frameInfo').textContent='';
}
function seek(t){video.pause();clearFrame();video.currentTime=seconds(t)}
function toggle(){
  clearFrame();stopDrawing();
  if(video.paused)return video.play();
  video.pause();
}
function stamp(side){
  const at=frame?.time||(video.ended?rec.duration:time(video.currentTime));
  $(side).value=at;refs[side]=frame?.frame_ref||(video.ended?rec.eof_ref:null);
}
async function step(dir){
  video.pause();stopDrawing();
  const token=++frameRequest,source=rec.id,playhead=video.currentTime;
  const get=q=>api(base()+'/frame?'+q);
  const pts=await frameTable;
  if(token!==frameRequest||rec.id!==source)return;
  const index=frame?.index??(pts?indexAt(pts,playhead):null);
  const current=frame||await get(index===null?'at='+time(playhead):'frame_index='+index);
  if(token!==frameRequest||rec.id!==source)return;
  const ref=current[dir+'_ref'];
  if(!ref)return notice('Recording boundary reached.');
  const result=await get('ref='+encodeURIComponent(ref));
  if(token!==frameRequest||rec.id!==source||Math.abs(video.currentTime-playhead)>.001)return;
  frame=result;
  frame.index=pts?index+(dir==='next'?1:-1):null;
  expectedSeek=pts?pts[frame.index]:seconds(frame.time);
  video.currentTime=expectedSeek;
  $('still').hidden=!frame.image_url;
  if(frame.image_url)$('still').src=frame.image_url;
  $('frameInfo').textContent=(pts?'Frame '+frame.index:'Stepped from whole second')+' · '+frame.time;
  $('clock').textContent=frame.time;
}
function paint(extra){
  const c=$('draw'), ctx=c.getContext('2d');
  ctx.clearRect(0,0,c.width,c.height);
  ctx.strokeStyle='#62fff4';ctx.lineWidth=Math.max(c.width/320,1);ctx.fillStyle='#42fbe826';
  for(const r of extra?[...regions,extra]:regions){
    const vals=[r.x*c.width,r.y*c.height,r.w*c.width,r.h*c.height];
    ctx.fillRect(...vals);ctx.strokeRect(...vals);
  }
  $('regions').textContent=regions.length?regions.length+' selected':'';
}
function stopDrawing(){$('draw').hidden=true;$('box').classList.remove('active')}
function drawMode(){
  const c=$('draw');
  if(!c.hidden)return stopDrawing();
  if(!video.videoWidth)return;
  video.pause();c.hidden=false;$('box').classList.add('active');
  c.width=video.videoWidth;c.height=video.videoHeight;
  const scale=Math.min(video.clientWidth/c.width,video.clientHeight/c.height);
  c.style.width=c.width*scale+'px';c.style.height=c.height*scale+'px';paint();
  let start;
  const point=e=>[e.offsetX/c.clientWidth,e.offsetY/c.clientHeight].map(v=>Math.max(0,Math.min(v,1)));
  function rect(e){
    const [x,y]=point(e),[a,b]=start;
    return {group:'g1',x:Math.min(x,a),y:Math.min(y,b),w:Math.abs(a-x),h:Math.abs(b-y)};
  }
  c.onpointerdown=e=>{start=point(e);c.setPointerCapture(e.pointerId)};
  c.onpointermove=e=>{if(start)paint(rect(e))};
  c.onpointerup=e=>{if(!start)return;const r=rect(e);if(r.w&&r.h)regions.push(r);start=null;paint()};
}
function fill(data={}){
  $('editor').reset();stopDrawing();
  $('start').value=data.start_time||time(video.currentTime);
  $('end').value=data.end_time||'';
  refs={start:data.start_ref,end:data.end_ref};
  regions=[...(data.regions||[])];paint();
  for(const i of all('[name=scope]'))i.checked=i.value===(data.scope||'ITEM');
  for(const i of all('#features input'))i.checked=(data.type_codes||data.features||[]).includes(i.value);
  $('incomplete').checked=!!data.incomplete;
  $('position').value=data.placement||data.position_codes?.[0]||'';
  for(const [id,k] of Object.entries({category:'ad_category',surface:'surface_code',target:'sentiment_target',evidence:'sentiment_evidence',sentiment:'sentiment',brand:'brand_name',product:'product_name',role:'role',note:'note'}))$(id).value=data[k]||'';
  $('map').checked=!!data.product_id;
  condition();
}
function edit(m){
  if(m && (m.taxonomy_version!=='v2'||m.position_codes.length>1))return notice('Use the API to edit multi-position or legacy marks without losing fields.');
  editing=m;review=null;
  if(m)seek(m.start_time);
  fill(m);$('heading').textContent=m?'Edit mark':'New mark';
  $('save').textContent=m?'Update mark':'Save mark';
}
function segmentDetails(r,e){
  const p=r.proposal,d=e.diagnostics,missing='Unavailable';
  const rows=[];
  if(d){
    for(const s of d.manual_selections)rows.push('Manual '+s.scope+'  '+s.start_time+' – '+s.end_time);
    rows.push('Processed  '+d.processed_start+' – '+d.processed_end,
      'Detected  '+(d.detected?d.detected_start+' – '+d.detected_end+'  ('+p.duration+')':'No automatic boundary'),
      'Method  '+d.method+' · '+r.confidence+(d.cache_hit?' · local cache':''),
      'Scene changes  '+(d.scene_change_count??missing),
      'Boundary cues  '+(d.boundary_cues.join(', ')||missing),
      'Audio  '+(d.audio?d.audio.db+' dB · flux '+d.audio.flux+' (recording mix)':missing));
    if(d.transcription)rows.push('Speech · '+d.transcription+' · '+(d.speech_model||missing));
    if(d.warnings.length)rows.push('Warnings  '+d.warnings.join(', '));
  }else{
    rows.push('Source  '+r.origin+' · '+p.start_time+' – '+p.end_time+'  ('+p.duration+')');
  }
  if(e.view)rows.push('View  '+e.view);
  if(e.english)rows.push('English  '+e.english);
  if(e.mixed)rows.push('Mixed  '+e.mixed);
  rows.push('OCR  '+(e.ocr_text?.join(' · ')||missing),
    'Transcript  '+(e.transcript||missing)+(e.speech_source?' · '+e.speech_source:''),
    'Roman Hindi  '+(e.roman_hindi||missing),
    'Brand  '+(p.brand_name||'Unidentified'),
    'Product  '+(p.product_name||'Unidentified')+' · '+(p.product_id||'Unmapped'),
    'Database match  '+(r.match?.state||'Not run'),
    'External AI  '+(d?.external_ai||'DISABLED')+' · Review  '+r.state);
  if(r.routing){
    const route=r.routing;
    rows.push('Routing  '+[route.reason,route.state,route.error].filter(Boolean).join(' · '));
    if(route.suggestion)rows.push('Mock suggestion · '+route.provider+' · pending human review\n'+JSON.stringify(route.suggestion));
  }
  return rows.join('\n');
}
function inspect(r){
  const rejected=r?.action==='REJECT';
  $('reopen').hidden=!rejected;
  $('reject').hidden=$('save').hidden=rejected;
  review=r;editing=null;
  $('preserve').hidden=!r?.previous_decision;
  $('editor').hidden=!r;
  $('heading').textContent=r?'Verify item':'No pending reviews';
  if(!r)return;
  const p=r.proposal;
  video.pause();clearFrame();fill(p);
  if(p.start_ref){
    const requestId=frameRequest;
    Promise.all([api(base()+'/frame?ref='+encodeURIComponent(p.start_ref)),frameTable]).then(([exact,pts])=>{
      if(review!==r||requestId!==frameRequest||!video.paused)return;
      frame=exact;
      frame.index=exact.frame_index;
      expectedSeek=pts?.[exact.frame_index]??seconds(p.start_time);
      video.currentTime=expectedSeek;
      if(exact.image_url){$('still').src=exact.image_url;$('still').hidden=false}
    }).catch(()=>{if(review===r){seek(p.start_time);notice('Exact frame unavailable. Check the timeline.')}});
  }else seek(p.start_time);
  $('proposal').textContent=p.start_time+' – '+p.end_time+' · '+r.origin+'\nOperator: '+[...(r.manual.position_codes||[]),...r.manual.type_codes,r.manual.note].filter(Boolean).join(' · ')+'\nProposal: '+[p.role,p.placement,p.brand_name,p.product_name,p.ad_category,p.sentiment].filter(Boolean).join(' · ')+'\n'+r.reason;
  $('save').textContent='Verify & publish';
  const describe=t=>[t.surface_code,t.ad_category,t.sentiment,t.sentiment_target,t.sentiment_evidence].filter(Boolean).join(' · ')||'Unassessed';
  $('proposal').textContent+='\nOperator labels: '+describe(r.manual)+'\nProposed labels: '+describe(p);
  if(rejected){
    $('proposal').textContent+='\nRejected by '+r.decided_by+' · '+r.reason_for_decision;
    $('note').value='';
    $('preserve').hidden=true;
  }
  if(r.previous_decision)$('proposal').textContent+='\nPrior decision: '+r.previous_decision.action+' (protected)';
  $('details').textContent='Loading evidence…';
  Promise.all(p.evidence_ids.map(id=>api('/evidence/'+id))).then(items=>{
    if(review!==r)return;
    $('details').textContent=items.map(e=>segmentDetails(r,e)).join('\n\n');
  }).catch(err=>{if(review===r)$('details').textContent=err.message});
}
function labels(){
  const sentiment=val('sentiment');
  return {surface_code:val('position')==='IN_SCENE'?val('surface'):null,ad_category:val('category'),
    sentiment,sentiment_target:sentiment?val('target'):null,sentiment_evidence:sentiment?val('evidence'):null};
}
async function save(){
  const source=rec.id,original=editing;
  const body={start_time:val('start'),end_time:val('end'),start_ref:refs.start||null,end_ref:refs.end||(val('end')===rec.duration?rec.eof_ref:null),
    taxonomy_version:'v2',media_version:rec.media_version,scope:document.querySelector('[name=scope]:checked').value,
    position_codes:val('position')?[val('position')]:[],type_codes:all('#features input:checked').map(i=>i.value),
    note:val('note'),incomplete:$('incomplete').checked,regions,...labels()};
  const result=editing?await api('/annotations/'+editing.id,body,'PATCH',editing.revision):await api(base()+'/annotations',body);
  if(source!==rec.id||tab!=='log'||editing!==original)return;
  if(result.state!=='SAVED'){notice('Already submitted. Check Review for this interval.');return refresh()}
  edit();$('start').value=result.end_time;refs.start=result.end_ref;
  notice('Saved. Select to submit · '+result.duration);await refresh();
}
async function decide(action){
  if(!review)return;
  if(review.action==='REJECT'&&action!=='REOPEN')throw Error('Reopen this rejection first.');
  const currentReview=review,p=currentReview.proposal;
  const body={proposal_ids:[p.id],reason:val('note'),action};
  if(!body.reason)throw Error('Add a short decision reason.');
  if(action==='EDIT'){
    const role=val('role'),placement=val('position'),brand_name=val('brand'),product_name=val('product');
    if(!role||role==='UNKNOWN'||!placement||placement==='UNKNOWN')throw Error('Choose a content type and confirmed position.');
    let product_id=null;
    if($('map').checked&&!user.simulation){
      if(!['COMMERCIAL','SPONSOR'].includes(role)||!brand_name||!product_name)throw Error('Catalog mapping needs a commercial or sponsor with brand and product.');
      body.confirm_product=true;
    }
    const track=({FS:'MAIN',INT:'MAIN',IN_SCENE:role==='EDITORIAL'?'MAIN':'INTEGRATION',SPOKEN:'AUDIO'})[placement]||'OVERLAY';
    body.items=[{role,placement,track,brand_name,product_name,product_id,start_time:p.start_time,end_time:p.end_time,
      start_ref:p.start_ref,end_ref:p.end_ref,evidence_ids:p.evidence_ids,features:all('#features input:checked').map(i=>i.value),...labels()}];
  }
  await api('/reviews/'+currentReview.id+'/decision',body,'POST',currentReview.revision);
  if(review!==currentReview)return refresh();
  if(action==='REOPEN')$('qcFilter').value='OPEN';
  notice(action==='REOPEN'?'Reopened for QC':action==='EDIT'?'Verified · see Reports':action==='PRESERVE_PRIOR'?'Previous decision retained':'Rejected');review=null;await refresh();
}
async function send(mode){
  const items=marks.filter(m=>selected.has(m.id)).map(m=>({annotation_id:m.id,revision:m.revision}));
  if(!items.length)throw Error('Select saved marks first.');
  let full=false;
  if(!user.simulation&&mode!=='MANUAL'){
    const t=await api('/estimate/'+rec.id, {items});
    full=t.full;
    if(!confirm([t.model,'1 recording / '+t.count+' marks','Recording '+t.total,'Selected '+t.summed_duration,'Unique '+t.unique_duration,'Processed '+t.processed,'Unprocessed '+t.remaining,'Submit analysis?'].join('\n')))return;
    if(full&&!confirm('Confirm analysis of the ENTIRE recording?'))return;
  }
  await api('/submissions',{recording_id:rec.id,items,mode},'POST',null,full);
  selected.clear();await refresh();
  if(mode==='MANUAL')await switchTab('queue');
  else notice('Queued. Check Processing jobs below.');
}
let rejectedRows=[];
function visibleReviews(){return $('qcFilter').value==='REJECT'?rejectedRows:reviews}
function count(){$('selected').textContent=selected.size+' selected'}
function render(){
  const q=tab==='queue', rows=q?visibleReviews():marks.filter(m=>m.state!=='DELETED'||$('deleted').checked);
  $('listTitle').textContent=(q?($('qcFilter').value==='REJECT'?'Rejected':'Pending reviews'):'Saved marks')+' ('+rows.length+')';
  $('list').replaceChildren();$('timeline').replaceChildren();
  if(!rows.length)$('list').append(element('p',q?'No matching reviews for this recording.':'Set start and end, choose a position, then save your first mark.'));
  for(const item of rows){
    const m=q?item.proposal:item;
    const row=element('div',null,'row');
    const open=()=>q?inspect(item):seek(m.start_time);
    const bar=btn('',open);
    bar.title=m.start_time+' – '+m.end_time;
    bar.style.left=100*seconds(m.start_time)/Math.max(1,seconds(rec.duration))+'%';
    bar.style.width=100*seconds(m.duration)/Math.max(1,seconds(rec.duration))+'%';
    if(m.state!=='DELETED')$('timeline').append(bar);
    if(!q){
      const check=element('input');check.type='checkbox';check.checked=selected.has(m.id);
      check.disabled=m.state!=='SAVED'&&!jobs.some(j=>j.state==='WAITING_CONTEXT'&&j.inputs.some(a=>a.annotation_id===m.id));
      check.setAttribute('aria-label','Select '+m.start_time);
      check.onchange=()=>{if(check.checked)selected.add(m.id);else selected.delete(m.id);count()};
      row.append(check);
    }
    row.append(btn(bar.title,open,'time'),element('span',q?m.placement+' · '+item.origin+(m.role==='UNKNOWN'?' · Unclassified — review required':''):[m.scope,...(m.position_codes||[]),...m.type_codes,m.state].join(' · '),'grow'));
    if(q)row.append(btn('Inspect',open));
    else if(m.state==='DELETED')row.append(btn('Restore',async()=>{await api('/annotations/'+m.id+'/restore',{},'POST',m.revision);await refresh()}));
    else{
      row.append(btn('Edit',()=>edit(m)));
      // A revision change invalidates the entire job. Keep shared jobs and published items protected.
      const linked=jobs.filter(j=>j.inputs.some(a=>a.annotation_id===m.id&&a.revision===m.revision));
      const pending=m.state==='SUBMITTED'&&linked.length===1&&linked[0].inputs.length===1
        &&linked[0].state==='REVIEW_REQUIRED'&&linked[0].review_ids.every(id=>reviews.some(r=>r.id===id));
      if(m.state==='SAVED'||pending)row.append(btn('Delete',async()=>{
        const warning=pending?'Pending reviews for this mark will close. Restoring it requires resubmission for analysis.\n':'';
        if(!confirm('Delete mark '+bar.title+'?\n'+warning+'You can restore the mark using Show removed.'))return;
        await api('/annotations/'+m.id,{},'DELETE',m.revision);
        if(editing?.id===m.id)edit();await refresh();
      }));
    }
    $('list').append(row);
  }
  count();
}
async function refresh(){
  if(rec?.state!=='READY')return;
  clearTimeout(poll);
  const token=++version;
  const [a,r,j]=await Promise.all([list(base()+'/annotations?deleted=true'),list('/reviews?recording_id='+rec.id),list(base()+'/jobs')]);
  if(token!==version)return;
  marks=a;r.sort((l,h)=>seconds(l.proposal.start_time)-seconds(h.proposal.start_time));jobs=j;
  reviews=r.filter(x=>x.state==='OPEN');
  rejectedRows=r.filter(x=>x.state==='RESOLVED'&&x.action==='REJECT');
  $('qcFilter').options[0].textContent='Pending ('+reviews.length+')';
  $('qcFilter').options[1].textContent='Rejected ('+rejectedRows.length+')';
  for(const id of selected)if(!a.some(x=>x.id===id&&x.state!=='DELETED'))selected.delete(id);
  $('badge').textContent=reviews.length;
  $('jobs').replaceChildren();
  for(const job of jobs){
    const row=element('div',null,'row');
    row.append(element('span',[job.stage,job.state,job.progress_pct+'%',job.error?.message].filter(Boolean).join(' · ')));
    if(job.state==='FAILED'&&job.error?.retryable)row.append(btn('Retry',async()=>{await api('/jobs/'+job.id+'/retry',{});await refresh()}));
    $('jobs').append(row);
  }
  const busy=j.filter(x=>['RUNNING','QUEUED','PROCESSING'].includes(x.state));
  $('status').textContent=busy.length?busy.length+' processing':a.filter(x=>x.state!=='DELETED').length+' marks · '+reviews.length+' pending';
  if(busy.length)poll=setTimeout(run(refresh),4000);
  if(tab==='reports')return analytics();
  render();
  if(tab==='queue'&&(!review||!visibleReviews().some(x=>x.id===review.id&&x.revision===review.revision)))inspect(visibleReviews()[0]);
}
async function switchTab(name){
  tab=name;
  for(const id of ['log','queue','reports'])$(id).classList.toggle('active',id===name);
  if(rec?.state!=='READY')return;
  const q=name==='queue', rep=name==='reports';
  $('studio').hidden=rep;$('results').hidden=!rep;
  if(rep){video.pause();return analytics()}
  for(const id of ['reset','send','markFields','showDeleted','areas'])$(id).hidden=q;
  $('reject').hidden=$('reviewFields').hidden=!q;
  $('preserve').hidden=true;
  $('noteLabel').textContent=q?'Decision reason':'Notes · optional';
  $('editor').hidden=false;
  $('qcFilter').hidden=!q;
  $('reopen').hidden=true;$('save').hidden=false;
  if(q)inspect(visibleReviews()[0]);else edit();
  render();
}
function filters(){
  const body={recording_ids:[rec.id],coverage_scope:'FULL_RECORDING'};
  for(const filter of all('#filters select'))if(filter.value)body[filter.name]=filter.value;
  return body;
}
function qcScope(){
  const recording_ids=val('qcScope')==='all'?readyIds:[rec.id];
  const scope={recording_ids};
  if(val('qcFrom'))scope.date_from=val('qcFrom');
  if(val('qcTo'))scope.date_to=val('qcTo');
  return scope;
}
async function qcSummary(){
  const requestId=++qcVersion,scope=qcScope(),note=$('qcScopeNote');
  $('beforeQc').disabled=$('afterQc').disabled=true;
  $('qcCounts').replaceChildren();
  note.textContent='Loading review counts…';
  if(scope.recording_ids.length>100){
    note.textContent='Select the current recording. Each export supports up to 100 recordings.';return;
  }
  if(scope.date_from && scope.date_to && scope.date_from>scope.date_to){
    note.textContent='Choose a through date on or after the from date.';return;
  }
  const params=new URLSearchParams();
  for(const rid of scope.recording_ids)params.append('recording_ids',rid);
  for(const key of ['date_from','date_to'])if(scope[key])params.set(key,scope[key]);
  const result=await api('/reports/qc-summary?'+params).catch(err=>{
    if(requestId===qcVersion)note.textContent=err.message;
  });
  if(!result||requestId!==qcVersion)return;
  const n=result.recording_ids.length;
  note.textContent=(n?n+' recording(s) selected. ':'No matching recordings. ')+
    'Dates use the local recording start. Clear dates to include undated recordings.';
  if(val('qcScope')==='current'&&!rec.recording_start_utc)note.textContent+=' Current recording is undated.';
  const labels={python_count:'Python-generated tags',approved_count:'Approved tags',corrected_count:'Corrected tags',
    rejected_count:'Rejected tags',pending_count:'Pending reviews'};
  for(const [key,label] of Object.entries(labels)){
    const card=element('div',label);
    card.append(element('strong',String(result[key])));
    $('qcCounts').append(card);
  }
  $('beforeQc').disabled=$('afterQc').disabled=!n;
}
async function analytics(){
  const counts=qcSummary();
  const id=++version;
  const result=await api('/analytics?'+new URLSearchParams(filters()));
  await counts;
  if(id!==version)return;
  $('metrics').replaceChildren();
  const labels={count:'Verified items',marked_time:'Marked',unique_selected_time:'Unique selected',summed_ad_time:'Ad time · summed',any_ad_visible:'Any ad visible',main_track_coverage:'Main track'};
  for(const [k,label] of Object.entries(labels)){
    const div=element('div',label);div.append(element('strong',k==='count'?result.verified_count:result.totals[k]));$('metrics').append(div);
  }
  const c=result.coverage[0];
  $('coverage').textContent=[result.simulation?'SIMULATED QA':'Verified only',result.coverage_scope,c.unresolved+' pending',c.processing+' processing',c.failed_jobs+' failed',c.waiting_context+' waiting for context','Unreviewed footage is unassessed.'].join(' · ');
  const table=element('table'),head=element('tr');
  const cols={start_time:'Start',end_time:'End',duration:'Duration',role:'Content type',brand_name:'Brand',product_name:'Product',placement:'Ad Position',surface_code:'In-Content Surface',ad_category:'Ad Category',sentiment:'Sentiment',sentiment_target:'Sentiment Target',sentiment_evidence:'Sentiment Evidence',product_id:'Product ID',id:'Occurrence ID',origin:'Origin'};
  for(const label of Object.values(cols))head.append(element('th',label));
  table.append(head);
  for(const r of result.items){
    const row=element('tr');for(const k of Object.keys(cols))row.append(element('td',r[k]??'—'));table.append(row);
  }
  $('table').replaceChildren(result.items.length?table:element('p','No verified items for these filters. Publish a decision in Review first.'));
}
async function exportFile(format,pending=false){
  const qc=['BEFORE_QC','AFTER_QC'].includes(format);
  const target=$(qc?'qcDownloads':'download'),status=element('p','Generating '+format+'…');
  target.prepend(status);
  const scope=qc?{...qcScope(),coverage_scope:'FULL_RECORDING'}:filters();
  if(qc)format+=$('qcFormat').value;
  let r;
  try{
    r=await api('/reports',{...scope,format,qa:user.simulation||pending,include_unresolved:pending});
  }catch(err){
    status.textContent='Export failed · '+err.message;
    throw err;
  }
  const deadline=Date.now()+60000;
  while(r.state==='QUEUED'){
    if(Date.now()>deadline){
      const link=element('a','Still queued · check report status');
      link.href=apiRoot+'/reports/'+r.id;link.target='_blank';status.replaceChildren(link);return;
    }
    await new Promise(resolve=>setTimeout(resolve,1200));
    r=await api('/reports/'+r.id);
  }
  if(r.state!=='READY'){status.textContent='Export failed. Check worker status.';return}
  const link=element('a',(r.qa?'QA · ':'')+'Download '+format+' · '+r.verified_count+' verified');
  if(r.qc_revision)link.textContent='Download '+format.replaceAll('_',' ')+' · '+r.recording_ids.length+' recording(s) · QC '+r.qc_revision;
  link.href=r.download_url;link.download='';status.replaceChildren(link);link.click();
}
async function library(id){
  clearTimeout(poll);version++;
  const items=await list('/recordings');
  readyIds=items.filter(item=>item.state==='READY').map(item=>item.id);
  $('recordings').replaceChildren(...items.map(r=>new Option(r.title,r.id)));
  const next=items.find(r=>r.id===id)||items[0];
  $('work').hidden=next?.state!=='READY';$('empty').hidden=!$('work').hidden;
  if(!next)return;
  $('recordings').value=next.id;
  $('meta').textContent=[sources.find(s=>s.id===next.source_id)?.name,next.platform,next.language,next.state,next.run_id||next.id].join('  /  ');
  const changed=rec?.id!==next.id||rec.state!==next.state;
  rec=next;
  history.replaceState(null,'','?recording='+encodeURIComponent(rec.id));
  if(changed){video.pause();clearFrame();selected.clear();review=editing=null;marks=[];jobs=[];reviews=[];$('download').replaceChildren()}
  if(rec.state!=='READY'){
    $('empty').textContent=rec.state==='FAILED'?'Media preparation failed. Check the file and codec.':'Preparing local playback. You can switch recordings while this runs.';
    if(rec.state==='PREPARING')poll=setTimeout(run(()=>library(rec.id)),3500);
    return;
  }
  if(changed){
    qcVersion++;$('qcDownloads').replaceChildren();$('qcScope').value='current';
    $('qcFrom').value=$('qcTo').value='';
    const resume=await api(base()+'/resume');
    if(rec.id!==next.id)return;
    video.onloadedmetadata=()=>{video.currentTime=seconds(resume.position||'00:00:00');$('speed').value=String(resume.speed);video.playbackRate=resume.speed};
    video.src=rec.preview_url;
    frameTable=indexPreview(rec.preview_url).catch(()=>null);
    $('length').textContent='/ '+rec.duration;
    for(const filter of all('#filters select'))filter.value='';
    await switchTab('log');
  }
  await refresh();
}
function sourceFields(){
  const src=sources.find(s=>s.id===val('source'));
  $('addSource').hidden=!!src;$('station').required=$('code').required=!src;
  if(src){$('language').value=src.language;$('timezone').value=src.timezone}
}
async function upload(){
  const button=$('uploadBtn');
  if(button.disabled)return;
  button.disabled=true;$('uploadMsg').textContent='Uploading to the local backend…';
  try{
    const file=$('file').files[0],meta={language:val('language'),timezone:val('timezone')};
    if(file.size>user.capabilities.max_upload_bytes)throw Error('File exceeds the 2 GiB limit.');
    if(!val('source')){
      const s=await api('/sources',{...meta,name:val('station'),code:val('code'),platform:val('platform')});
      sources.push(s);$('source').add(new Option(s.name,s.id));$('source').value=s.id;sourceFields();
    }
    if(val('recordingStart'))meta.recording_start_utc=new Date(val('recordingStart')+'Z').toISOString();
    const data=new FormData();
    data.append('metadata',JSON.stringify({...meta,title:val('name'),programme_name:val('programme'),input_kind:'UPLOAD',source_id:val('source'),distinct_airing:$('distinct').checked}));
    data.append('file',file);
    const uploaded=await api('/recordings',data);
    $('upload').close();await library(uploaded.id);
  }catch(err){$('uploadMsg').textContent=err.message}
  finally{button.disabled=false}
}
async function start(){
  try{user=await api('/session')}catch{user=await api('/session',{email:'demo@demo.local',password:(await fetch('/api/v1/',{headers:{'X-DAI-Local':'bootstrap'}})).headers.get('X-DAI-Local')})}
  if(user.user.role!=='admin')throw Error('The local desk uses the demo admin. Open a separate browser profile for this desk.');
  $('mode').textContent=user.simulation?'● Simulation only':'● Offline';
  if(user.simulation)$('analyse').textContent='Simulate';
  [taxonomy,sources]=await Promise.all([api('/taxonomy'),list('/sources')]);
  for(const s of sources)$('source').add(new Option(s.name,s.id));
  $('source').add(new Option('＋ Add source',''));
  options('position','positions','Choose a position');options('category','ad_categories');options('sentiment','sentiments');options('surface','surfaces');
  for(const [key,group,label] of [['placement','positions','All positions'],['surface_code','surfaces','All surfaces'],['ad_category','ad_categories','All categories'],['sentiment','sentiments','All sentiments']]){
    const el=element('select');el.id='f'+key;el.name=key;el.setAttribute('aria-label',label);$('filters').append(el);
    options(el.id,group,label);el.add(new Option('Unassessed','null'));el.onchange=run(analytics);
  }
  for(const f of taxonomy.types.filter(t=>t.active)){
    const label=element('label',f.label),i=element('input');i.type='checkbox';i.value=f.code;
    label.prepend(i);$('features').append(label);
  }
  $('source').onchange=sourceFields;
  $('file').onchange=()=>$('name').value=$('file').files[0]?.name.replace(/\.[^.]+$/,'')||'';
  $('import').onsubmit=run(upload);
  $('new').onclick=()=>{$('import').reset();sourceFields();$('uploadMsg').textContent='';$('upload').showModal()};
  $('close').onclick=()=>$('upload').close();
  $('recordings').onchange=run(()=>library(val('recordings')));
  $('refresh').onclick=run(()=>library(rec?.id));
  for(const name of ['log','queue','reports'])$(name).onclick=run(()=>switchTab(name));
  $('position').onchange=$('sentiment').onchange=condition;
  $('deleted').onchange=render;
  $('timeline').onclick=e=>{
    if(e.target!==$('timeline')||rec?.state!=='READY')return;
    const box=e.target.getBoundingClientRect();
    video.pause();clearFrame();
    video.currentTime=seconds(rec.duration)*Math.min(1,Math.max(0,(e.clientX-box.left)/box.width));
  };
  $('editor').onsubmit=run(async()=>{
    if($('save').disabled)return;
    $('save').disabled=true;
    try{if(tab==='queue')await decide('EDIT');else await save()}finally{$('save').disabled=false}
  });
  $('qcFilter').onchange=()=>{inspect(visibleReviews()[0]);render()};
  $('reopen').onclick=run(()=>decide('REOPEN'));
  $('beforeQc').onclick=run(()=>exportFile('BEFORE_QC'));
  $('afterQc').onclick=run(()=>exportFile('AFTER_QC'));
  for(const id of ['qcScope','qcFrom','qcTo'])$(id).onchange=run(qcSummary);
  $('clearDates').onclick=run(async()=>{$('qcFrom').value=$('qcTo').value='';await qcSummary()});
  $('reject').onclick=run(()=>decide('REJECT'));
  $('preserve').onclick=run(()=>decide('PRESERVE_PRIOR'));
  $('reset').onclick=()=>edit();
  $('analyse').onclick=run(()=>send('DEFAULT'));$('submit').onclick=run(()=>send('MANUAL'));
  $('csv').onclick=run(()=>exportFile('AUDIT_CSV'));$('qa').onclick=run(()=>exportFile('AUDIT_CSV',true));
  $('excel').onclick=run(()=>exportFile('EXPRESS_XLSX'));
  $('play').onclick=run(toggle);
  $('speed').onchange=()=>video.playbackRate=Number(val('speed'));
  $('prev').onclick=run(()=>step('previous'));$('next').onclick=run(()=>step('next'));
  $('box').onclick=drawMode;$('undo').onclick=()=>{regions.pop();paint()};
  $('in').onclick=()=>stamp('start');$('out').onclick=()=>stamp('end');
  for(const side of ['start','end'])$(side).oninput=()=>refs[side]=null;
  video.ontimeupdate=()=>$('clock').textContent=frame?.time||time(video.currentTime);
  video.onseeking=()=>{if(expectedSeek===null||Math.abs(video.currentTime-expectedSeek)>.001)clearFrame()};
  video.onseeked=()=>{expectedSeek=null};
  $('still').onerror=()=>{clearFrame();notice('Frame unavailable. Step again before marking.')};
  video.onplay=()=>{clearFrame();stopDrawing();$('play').textContent='Ⅱ Pause'};
  video.onpause=()=>{
    $('play').textContent='▶ Play';
    if(rec?.state==='READY'&&video.currentSrc===location.origin+rec.preview_url)
      api(base()+'/resume',{position:time(video.currentTime),speed:video.playbackRate},'PUT').catch(err=>notice(err.message));
  };
  document.addEventListener('keydown',e=>{
    if(e.target.closest('input:not([type=radio]):not([type=checkbox]),select,textarea,dialog')||e.ctrlKey||e.altKey||e.metaKey||tab==='reports'||rec?.state!=='READY')return;
    if(e.code==='Space'&&!e.target.closest('input,button,video')){e.preventDefault();$('play').click()}
    // Some keyboards supply a character without a physical key code.
    const code=(!e.code||e.code==='Unidentified')?'Key'+e.key?.toUpperCase():e.code;
    if(tab==='log'&&!e.isComposing&&['KeyS','KeyE'].includes(code))stamp(code==='KeyS'?'start':'end');
  });
  const query=new URLSearchParams(location.search);
  await library(query.get('recording'));
  if(rec?.id===query.get('recording')&&rec.state==='READY'&&/^\d{2,}:[0-5]\d:[0-5]\d$/.test(query.get('at'))){
    const src=rec.id,at=query.get('at'),ref=query.get('frame');
    const jump=async()=>{
      if(src!==rec.id)return;
      const pts=await frameTable;
      const f=ref?await api(base()+'/frame?ref='+encodeURIComponent(ref)):null;
      if(src===rec.id)video.currentTime=pts?.[f?.frame_index]??seconds(at);
    };
    if(video.readyState)await jump();else video.addEventListener('loadedmetadata',run(jump),{once:true});
  }
}
start().catch(err=>{notice(err.message);$('status').textContent=err.message});
