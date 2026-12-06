(function(){
  const SK_MAX=5, ST_MAX=6;
  const form=document.getElementById('heroes-form');
  if(!form) return;
  function rows(){ return [...form.querySelectorAll('.hero-row')]; }
  function skillInputs(row){ return [...row.querySelectorAll('.stepper input')]; }
  function setLevel(stepper, v){
    v=Math.max(0,Math.min(SK_MAX,v));
    stepper.querySelector('.lvl').textContent=v;
    stepper.querySelector('input').value=v;
    const ic=stepper.parentElement.querySelector('.skill-ic');
    if(ic) ic.classList.toggle('max', v===SK_MAX);
  }
  function syncAwaken(row){
    const inp=row.querySelector('[data-awk]'); if(!inp) return;
    const hidden=row.querySelector('input[name$="_awk"]');
    const maxed=skillInputs(row).every(i=>+i.value===SK_MAX);
    const dot=row.querySelector('.awk-dot');
    if(!maxed){ dot.classList.remove('on'); dot.disabled=true; hidden.value=''; hidden.disabled=true; }
    else { dot.disabled=false; }
  }
  function setStars(row, v){
    v=Math.max(0,Math.min(ST_MAX,v));
    row.querySelector('input[name$="_stars"]').value=v;
    row.querySelectorAll('.star').forEach(b=>b.classList.toggle('on', +b.dataset.star<=v));
  }
  function isMaxed(row){
    const sk=skillInputs(row).every(i=>+i.value===SK_MAX);
    const st=+row.querySelector('input[name$="_stars"]').value===ST_MAX;
    const needAwk=row.dataset.awaken==='1';
    const awk=!needAwk || row.querySelector('.awk-dot').classList.contains('on');
    return sk && st && awk;
  }
  form.addEventListener('click', e=>{
    const row=e.target.closest('.hero-row'); if(!row) return;
    const step=e.target.closest('[data-step]');
    if(step){ const st=step.closest('.stepper'); setLevel(st,+st.querySelector('input').value + (+step.dataset.step)); syncAwaken(row); markDirty(); return; }
    const star=e.target.closest('[data-star]');
    if(star){ const cur=+row.querySelector('input[name$="_stars"]').value; const v=+star.dataset.star; setStars(row, v===cur? v-1 : v); markDirty(); return; }
    const dot=e.target.closest('[data-awk]');
    if(dot && !dot.disabled){ const on=dot.classList.toggle('on'); const h=row.querySelector('input[name$="_awk"]'); h.disabled=!on; h.value=on?'1':''; markDirty(); return; }
    if(e.target.closest('.max')){ row.querySelectorAll('.stepper').forEach(s=>setLevel(s,SK_MAX)); const dd=row.querySelector('.awk-dot'); if(dd){dd.disabled=false; dd.classList.add('on'); const h=row.querySelector('input[name$="_awk"]'); h.disabled=false; h.value='1';} setStars(row,ST_MAX); markDirty(); return; }
    if(e.target.closest('.reset')){ row.querySelectorAll('.stepper').forEach(s=>setLevel(s,0)); syncAwaken(row); setStars(row,0); markDirty(); return; }
  });
  const search=document.getElementById('hero-search');
  const hideMax=document.getElementById('hide-maxed');
  function applyFilter(){
    const q=(search.value||'').trim().toLowerCase();
    rows().forEach(r=>{
      const okText=!q || r.dataset.name.includes(q);
      const okMax=!hideMax.checked || !isMaxed(r);
      r.style.display=(okText&&okMax)?'':'none';
    });
    form.querySelectorAll('.grp-head').forEach(h=>{
      let n=h.nextElementSibling, any=false;
      while(n && n.classList.contains('hero-row')){ if(n.style.display!=='none'){any=true;break;} n=n.nextElementSibling; }
      h.style.display=any?'':'none';
    });
  }
  search.addEventListener('input', applyFilter);
  hideMax.addEventListener('change', applyFilter);
  let dirty=false;
  function markDirty(){ if(!dirty){ dirty=true; document.getElementById('dirty').textContent='Unsaved changes'; } if(hideMax.checked) applyFilter(); }
  rows().forEach(syncAwaken);

  // CSP blocks inline onerror, so hide broken images here (reveals the fallback)
  form.querySelectorAll('img').forEach(img=>{
    const hide=()=>{ img.style.display='none'; };
    if(img.complete && img.naturalWidth===0) hide();
    img.addEventListener('error', hide);
    img.addEventListener('load', ()=>{ if(img.naturalWidth===0) hide(); });
  });
})();
