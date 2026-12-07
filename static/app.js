const $=id=>document.getElementById(id);
let profiles=[], activeUpload=null, activeRun=null, lastRunOptions=null;
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money=x=>Number(x).toLocaleString('es-ES',{minimumFractionDigits:2,maximumFractionDigits:2});
async function api(url, opts={}) {const response=await fetch(url,opts); let data;try{data=await response.json()}catch{data={detail:'Server error'}} if(!response.ok)throw Error(typeof data.detail==='string'?data.detail:JSON.stringify(data.detail));return data}
function changeTab(name){document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('active',b.dataset.tab===name));document.querySelectorAll('.view').forEach(v=>v.classList.toggle('active',v.id==='view-'+name));if(name==='history')refreshHistory();if(name==='mapping')refreshMappings()}
document.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>changeTab(b.dataset.tab));document.querySelectorAll('[data-go]').forEach(b=>b.onclick=()=>changeTab(b.dataset.go));
function alertError(err){window.alert(err.message||String(err))}
async function refreshProfiles(){profiles=await api('/api/profiles');for(const id of ['import-profile','map-profile']){const el=$(id),before=el.value;el.innerHTML=profiles.map(p=>`<option value="${p.id}">${esc(p.name)} (${p.accounts} cuentas)</option>`).join('');if(profiles.some(p=>String(p.id)===before))el.value=before}}
$('add-profile').onclick=async()=>{try{const name=$('new-profile').value.trim();const p=await api('/api/profiles',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name})});await refreshProfiles();$('map-profile').value=p.id;$('new-profile').value='';refreshMappings()}catch(e){alertError(e)}};
async function refreshMappings(){try{const id=$('map-profile').value;if(!id)return;const data=await api(`/api/profiles/${id}/accounts`);$('mapping-count').textContent=data.length+' cuentas';$('map-rows').innerHTML=data.length?data.map(m=>`<tr><td>${esc(m.local_account)}</td><td>${esc(m.group_account)}</td><td>${esc(m.updated_at.slice(0,16).replace('T',' '))}</td></tr>`).join(''):'<tr><td colspan="3">Todavía no hay cuentas mapeadas.</td></tr>';}catch(e){alertError(e)}}
$('map-profile').onchange=refreshMappings;
$('bulk-upload').onclick=async()=>{try{const file=$('bulk-file').files[0];if(!file)throw Error('Selecciona el fichero de mapping');const form=new FormData();form.append('file',file);const result=await api(`/api/profiles/${$('map-profile').value}/bulk`,{method:'POST',body:form});window.alert(`${result.imported} mapeos guardados`);await refreshMappings();await refreshProfiles()}catch(e){alertError(e)}};
$('upload').onclick=async()=>{try{const file=$('import-file').files[0];if(!file)throw Error('Selecciona un Excel o CSV');const form=new FormData();form.append('file',file);form.append('entity',$('entity').value);form.append('period',$('period').value);form.append('profile_id',$('import-profile').value);form.append('sheet',$('sheet').value);activeUpload=await api('/api/imports',{method:'POST',body:form});$('uploaded-config').classList.remove('hidden');$('upload-message').classList.remove('hidden');$('upload-message').textContent=`Archivo ${activeUpload.filename} guardado. ID: ${activeUpload.id}`;$('upload-count').textContent=activeUpload.rows+' filas';for(const name of ['account','signed','debit','credit']){$('col-'+name).innerHTML=activeUpload.headers.map((h,i)=>`<option value="${i}">${esc(h)}</option>`).join('')};setSuggestedColumns(activeUpload.headers)}catch(e){alertError(e)}};
function setSuggestedColumns(headers){const find=(terms,fallback)=>{const index=headers.findIndex(h=>terms.some(t=>h.toLowerCase().includes(t)));return index>=0?index:fallback};$('col-account').value=find(['cuenta','account','code'],0);$('col-debit').value=find(['debe','debit'],1);$('col-credit').value=find(['haber','credit'],2);$('col-signed').value=find(['saldo','balance','amount','importe'],1)}
$('layout').onchange=()=>{document.querySelectorAll('.dc').forEach(x=>x.classList.toggle('hidden',$('layout').value!=='debit_credit'));document.querySelectorAll('.signed').forEach(x=>x.classList.toggle('hidden',$('layout').value!=='signed'))};
async function generateJournal(){
  if(!activeUpload)throw Error('Sube primero un fichero');
  const mode=$('layout').value;
  const fields=mode==='signed'?['account','signed']:['account','debit','credit'];
  const columns=Object.fromEntries(fields.map(f=>[f,Number($('col-'+f).value)]));
  lastRunOptions={upload_id:activeUpload.id,mode,columns};
  activeRun=await api('/api/journal',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(lastRunOptions)});
  const missing=[...new Set(activeRun.normalized.filter(r=>r.group===null).map(r=>r.local))];
  if(missing.length){
    $('unmapped-panel').classList.remove('hidden');
    $('unmapped-count').textContent=missing.length+' cuentas';
    $('unmapped-rows').innerHTML=missing.map((x,i)=>`<tr><td>${esc(x)}</td><td><input class="unmapped-group" data-index="${i}" data-local="${esc(x)}" placeholder="Cuenta de grupo" maxlength="80"></td></tr>`).join('');
    $('unmapped-panel').scrollIntoView({behavior:'smooth',block:'start'});
  }else{
    $('unmapped-panel').classList.add('hidden');
    showJournal(activeRun);changeTab('journal');
  }
}
$('generate').onclick=async()=>{try{await generateJournal()}catch(e){alertError(e)}};
$('save-unmapped').onclick=async()=>{
  try{
    if(!activeUpload)throw Error('Importación no encontrada');
    const inputs=[...document.querySelectorAll('.unmapped-group')];
    if(inputs.some(input=>!input.value.trim()))throw Error('Indica la cuenta de grupo de cada cuenta sin correspondencia');
    const profile=$('import-profile').value;
    for(const input of inputs){await api(`/api/profiles/${profile}/accounts`,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({local_account:input.dataset.local,group_account:input.value.trim()})})}
    await refreshProfiles();await generateJournal();
  }catch(e){alertError(e)}
};
function showJournal(run){$('journal-empty').classList.add('hidden');$('journal-result').classList.remove('hidden');$('j-debit').textContent=money(run.debit);$('j-credit').textContent=money(run.credit);$('j-valid').textContent=run.valid?'Validated':'Review';$('j-valid').style.color=run.valid?'#167444':'#b42318';$('j-rows').innerHTML=run.journal.length?run.journal.map(r=>`<tr><td>${esc(r.account)}</td><td class="num">${money(r.debit)}</td><td class="num">${money(r.credit)}</td></tr>`).join(''):'<tr><td colspan="3">Sin apuntes válidos</td></tr>';$('j-normalized').innerHTML=run.normalized.map(r=>`<tr><td>${r.row}</td><td>${esc(r.local)}</td><td>${esc(r.group??'SIN MAPEAR')}</td><td class="num">${money(r.amount)}</td></tr>`).join('');$('j-errors').classList.toggle('hidden',!run.errors.length);$('j-errors').textContent=run.errors.join('\n');$('j-download').classList.toggle('hidden',!run.valid);$('j-download').href=`/api/runs/${run.id}/download`;$('j-trace').textContent=`Run: ${run.id} · Origen: ${run.upload_id} · ${run.normalized.length} filas útiles. El mapping utilizado queda congelado en el histórico.`}
async function refreshHistory(){try{const h=await api('/api/history');$('h-files').innerHTML=h.uploads.length?h.uploads.map(f=>`<tr><td>${esc(f.filename)}<br><small>${esc(f.id.slice(0,8))}</small></td><td>${esc(f.entity)} / ${esc(f.period)}</td><td>${esc(f.uploaded_at.slice(0,16))}</td><td>${esc(f.status)}</td><td><a href="/api/imports/${f.id}/download">Excel original</a></td></tr>`).join(''):'<tr><td colspan="5">Sin importaciones</td></tr>';$('h-runs').innerHTML=h.runs.length?h.runs.map(r=>`<tr><td>${esc(r.id.slice(0,8))}</td><td>${esc(r.filename)} · ${esc(r.period)}</td><td>${r.valid?'Sí':'No'}</td><td>${money(r.debit)} / ${money(r.credit)}</td><td><button class="show-run" data-run="${r.id}">Ver</button> ${r.valid?`<a href="/api/runs/${r.id}/download">CSV</a>`:''}</td></tr>`).join(''):'<tr><td colspan="5">Sin ejecuciones</td></tr>';document.querySelectorAll('.show-run').forEach(b=>b.onclick=async()=>{try{const r=await api(`/api/runs/${b.dataset.run}`);showJournal({id:r.id,upload_id:r.upload_id,journal:r.journal_json,normalized:r.normalized_json,errors:r.errors_json,valid:!!r.valid,debit:r.debit,credit:r.credit});changeTab('journal')}catch(e){alertError(e)}})}catch(e){alertError(e)}}
$('refresh-history').onclick=refreshHistory;
refreshProfiles().then(refreshMappings).catch(alertError);
