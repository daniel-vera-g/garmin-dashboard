// Tooltips: hover with a mouse, tap on a phone. Text only, never markup.
(function(){
  var tip=document.getElementById('tip');
  function hide(){tip.classList.remove('on');}
  function show(e){
    var t=e.target.closest&&e.target.closest('[data-tip]');
    if(!t)return hide();
    var lines=t.getAttribute('data-tip').split('\n');
    tip.textContent='';
    lines.forEach(function(l,i){var p=document.createElement(i?'span':'b');p.textContent=l;tip.appendChild(p);});
    tip.classList.add('on');
    var w=tip.offsetWidth,h=tip.offsetHeight;
    tip.style.left=Math.max(8,Math.min(e.clientX-w/2,window.innerWidth-w-8))+'px';
    tip.style.top=(e.clientY-h-16<8?e.clientY+22:e.clientY-h-16)+'px';
  }
  document.addEventListener('pointermove',function(e){if(e.pointerType==='mouse')show(e);});
  document.addEventListener('click',show);
  window.addEventListener('scroll',hide,{passive:true});
})();

// Open and closed sections are remembered per browser (assets/keep.js restores them).
(function(){
  var all=[].slice.call(document.querySelectorAll('details[data-keep]'));
  all.forEach(function(d){
    var s=d.querySelector('summary');
    s.addEventListener('click',function(){
      var saved={};
      try{saved=JSON.parse(localStorage.getItem('open')||'{}')||{};}catch(e){}
      saved[d.getAttribute('data-keep')]=d.open?0:1;            // the click is about to flip it
      try{localStorage.setItem('open',JSON.stringify(saved));}catch(e){}
    });
  });
})();

// A block in the week strip opens its session.
(function(){
  function go(){
    var d=location.hash.indexOf('#s-')===0&&document.getElementById(location.hash.slice(1));
    if(d){d.open=true;d.scrollIntoView({block:'center'});}
  }
  document.querySelectorAll('.strip a').forEach(function(a){
    a.addEventListener('click',function(e){
      e.preventDefault();
      history.replaceState(null,'',a.getAttribute('href'));
      go();
    });
  });
  go();
})();

// How old the data is, next to the time it was read.
(function(){
  var t=document.getElementById('syncedat'),at=t&&parseFloat(t.getAttribute('data-at'));
  if(!at)return;
  var base=t.textContent;
  function age(){
    var min=Math.floor((Date.now()/1000-at)/60);
    if(min<0||t.classList.contains('failed'))return;
    var s=min<1?'just now':min<60?min+' min ago':min<2880?Math.floor(min/60)+' h ago':Math.floor(min/1440)+' days ago';
    t.textContent=base+' ('+s+')';
    t.classList.toggle('stale',min>=1440);
  }
  age();setInterval(age,60000);
})();

// Alerts marked as viewed: kept per browser, keyed by what the alert says.
(function(){
  var box=document.getElementById('alerts'); if(!box)return;
  var KEY='alertsViewed',seen={};
  try{seen=JSON.parse(localStorage.getItem(KEY)||'{}')||{};}catch(e){}
  var items=[].slice.call(box.querySelectorAll('li[data-id]')); if(!items.length)return;
  var live={};items.forEach(function(li){live[li.getAttribute('data-id')]=1;});
  Object.keys(seen).forEach(function(k){if(!live[k])delete seen[k];});     // forget alerts that are gone
  function part(k){return box.querySelector('.al-g[data-lvl="'+k+'"]');}
  function render(){
    var n={act:0,warn:0,seen:0};
    items.forEach(function(li){
      var on=!!seen[li.getAttribute('data-id')],k=on?'seen':li.classList.contains('al-act')?'act':'warn',b=li.querySelector('.al-v');
      n[k]++;
      part(k).querySelector('.als').appendChild(li);
      b.setAttribute('aria-pressed',on?'true':'false');
      b.title=on?'Viewed - click to mark as new':'Mark as viewed';
      b.setAttribute('aria-label',b.title);
    });
    ['act','warn','seen'].forEach(function(k){
      var p=part(k); if(!p)return;
      p.hidden=!n[k];p.querySelector('.n').textContent=n[k];
    });
    box.querySelector('.clear').hidden=n.act+n.warn>0;
  }
  function store(){try{localStorage.setItem(KEY,JSON.stringify(seen));}catch(e){}}
  items.forEach(function(li){li.querySelector('.al-v').addEventListener('click',function(){
    var id=li.getAttribute('data-id');
    if(seen[id])delete seen[id];else seen[id]=new Date().toISOString().slice(0,10);
    store();render();});});
  store();render();
})();

// The Coach popup: copy the prompt, check the answer, apply it.
(function(){
  var dlg=document.getElementById('coachdlg'),btn=document.getElementById('coachbtn');
  if(!dlg||!btn)return;
  var data=JSON.parse(document.getElementById('coachdata').textContent);
  var served=location.protocol==='http:'||location.protocol==='https:';
  var ans=document.getElementById('coachans'),out=document.getElementById('coachout'),
      chk=document.getElementById('coachchk'),app=document.getElementById('coachapply');
  document.getElementById('coachprompt').value=data.prompt;
  if(!served)document.getElementById('coachpaste').hidden=true;
  function open(){ if(typeof dlg.showModal==='function')dlg.showModal(); else dlg.setAttribute('open',''); }
  btn.addEventListener('click',open);
  document.getElementById('coachclose').addEventListener('click',function(){dlg.close();});
  // pop up by itself once a day while this or next week is missing a target
  var key='coachSeen',stamp=data.today+'|'+data.signature;
  try{ if(data.urgent&&localStorage.getItem(key)!==stamp){ open(); localStorage.setItem(key,stamp); } }catch(e){}
  document.getElementById('coachcopy').addEventListener('click',function(){
    var t=document.getElementById('coachprompt'),b=this;
    function done(){b.textContent='Copied';setTimeout(function(){b.textContent='Copy prompt';},1500);}
    if(navigator.clipboard){navigator.clipboard.writeText(t.value).then(done,function(){t.select();document.execCommand('copy');done();});}
    else{t.select();document.execCommand('copy');done();}
  });
  function esc(s){var d=document.createElement('div');d.textContent=s;return d.innerHTML;}
  function show(r,applied){
    var h='';
    if(!r.ok)h+='<p class="t-act">'+esc(r.error||'failed')+'</p>';
    else if(!r.changes.length)h+='<p>Nothing to change: the dashboard already has these values.</p>';
    else h+='<p>'+(applied?'Saved:':'This will change:')+'</p><ul>'+r.changes.map(function(c){return '<li>'+esc(c)+'</li>';}).join('')+'</ul>';
    if(r.warnings&&r.warnings.length)h+='<p class="t-warn">Not taken over:</p><ul>'+r.warnings.map(function(c){return '<li>'+esc(c)+'</li>';}).join('')+'</ul>';
    if(r.notes)h+='<p>Notes from the coach'+(applied?' (saved to private/notes/coach/)':'')+':</p><pre class="cnotes">'+esc(r.notes)+'</pre>';
    out.innerHTML=h;
  }
  function post(mode){
    return fetch('/api/coach/'+mode,{method:'POST',headers:{'X-Sync':'1','Content-Type':'application/json'},
      body:JSON.stringify({text:ans.value})}).then(function(r){if(!r.ok)throw new Error(r.status);return r.json();});
  }
  ans.addEventListener('input',function(){app.disabled=true;});
  chk.addEventListener('click',function(){
    chk.disabled=true;out.innerHTML='<p>Checking…</p>';
    post('preview').then(function(r){show(r,false);app.disabled=!(r.ok&&r.changes.length);})
      .catch(function(e){out.innerHTML='<p class="t-act">Could not reach serve.py ('+esc(String(e.message))+')</p>';})
      .then(function(){chk.disabled=false;});
  });
  app.addEventListener('click',function(){
    app.disabled=true;chk.disabled=true;out.innerHTML='<p>Saving and rebuilding…</p>';
    post('apply').then(function(r){show(r,true);if(r.ok&&r.changes.length){setTimeout(function(){location.reload();},1800);}})
      .catch(function(e){out.innerHTML='<p class="t-act">Could not reach serve.py ('+esc(String(e.message))+')</p>';})
      .then(function(){chk.disabled=false;});
  });
})();

// Sync through the local server; not on the hosted copy or a page opened as a file.
(function(){
  if(location.protocol!=='http:'&&location.protocol!=='https:')return;
  if(document.body.getAttribute('data-hosted')==='1')return;     // hosted copy: synced by the scheduled job
  var AUTO=parseFloat(document.body.getAttribute('data-auto-sync')||'0');
  var btn=document.getElementById('syncbtn'),at=document.getElementById('syncedat');
  btn.hidden=false;
  function busy(on){btn.disabled=on;btn.innerHTML=on?'<span class="spin"></span>Syncing…':'Sync';}
  function fail(m){busy(false);at.className='failed';at.textContent='Sync failed: '+m;}
  function poll(){fetch('/api/status').then(function(r){return r.json();}).then(function(s){
    if(s.running){setTimeout(poll,1500);return;} if(s.error){fail(s.error);return;} location.reload();
  }).catch(function(){fail('lost contact with serve.py');});}
  function sync(){busy(true);fetch('/api/sync',{method:'POST',headers:{'X-Sync':'1'}})
    .then(function(r){if(!r.ok)throw new Error(r.status);setTimeout(poll,1500);})
    .catch(function(){fail('could not reach serve.py');});}
  btn.addEventListener('click',sync);
  fetch('/api/status').then(function(r){return r.json();}).then(function(s){
    if(s.running){busy(true);setTimeout(poll,1500);}
    else if(AUTO>0&&s.age_seconds!==null&&s.age_seconds>AUTO*3600){sync();}
  }).catch(function(){});
})();
