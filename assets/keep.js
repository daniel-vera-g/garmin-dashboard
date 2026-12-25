// Runs in the head, and once right after the sections it opens: a section is open on a
// wide screen and closed on a phone (data-start overrides that) until you change it. Called before the first paint,
// so nothing jumps.
function keep(){
  var saved={};
  try{saved=JSON.parse(localStorage.getItem('open')||'{}')||{};}catch(e){}
  document.querySelectorAll('details[data-keep]').forEach(function(d){
    var k=d.getAttribute('data-keep');
    var start=d.getAttribute('data-start');
    d.open=k in saved?!!saved[k]:start?start==='open':window.innerWidth>=900;
  });
}
