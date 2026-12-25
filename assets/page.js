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
    if(min<0)return;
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
      b.textContent=on?'Undo':'Got it';
      b.title=on?'Mark as new again':'Mark as viewed';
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

// The Coach popup: what's missing and the prompt to copy.
(function(){
  var dlg=document.getElementById('coachdlg'),btn=document.getElementById('coachbtn');
  if(!dlg||!btn)return;
  var data=JSON.parse(document.getElementById('coachdata').textContent);
  document.getElementById('coachprompt').value=data.prompt;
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
})();
