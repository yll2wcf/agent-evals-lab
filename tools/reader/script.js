const $=i=>document.getElementById(i), all=q=>[...document.querySelectorAll(q)];
$('menu').onclick=()=>document.querySelector('aside').classList.toggle('shown');
const sections=all('section'),links=all('nav a');
links.forEach(a=>a.onclick=()=>document.querySelector('aside').classList.remove('shown'));
$('find').oninput=()=>{let q=$('find').value.trim().toLowerCase();links.forEach((a,i)=>a.hidden=!(a.textContent+sections[i].textContent).toLowerCase().includes(q))};
let last=0;
function update(){
 let n=sections.filter(s=>s.getBoundingClientRect().top<190).length-1;
 n=Math.max(0,n);links.forEach((a,i)=>a.classList.toggle('active',i===n));
 $('bar').style.width=(100*scrollY/Math.max(1,document.body.scrollHeight-innerHeight))+'%';
 if(n!==last){let a=links[n],nav=document.querySelector('aside');if(a.offsetTop-nav.scrollTop>nav.clientHeight-38||a.offsetTop<nav.scrollTop)nav.scrollTop=a.offsetTop-nav.clientHeight/2;last=n}
}
window.addEventListener('scroll',update,{passive:true});update();
let size=17;
function change(d){size=Math.min(22,Math.max(15,size+d));document.documentElement.style.setProperty('--size',size+'px')}
$('larger').onclick=()=>change(1);$('smaller').onclick=()=>change(-1);
$('print').onclick=()=>window.print();
for(const b of all('.copy'))b.onclick=async()=>{
 let code=b.closest('.code').querySelector('code');
 try{await navigator.clipboard.writeText(code.textContent); b.textContent='已复制'}
 catch{let r=document.createRange();r.selectNodeContents(code);let s=window.getSelection();s.removeAllRanges();s.addRange(r);b.textContent='已选中，请复制'}
 setTimeout(()=>b.textContent='复制',2000)
};
function comb(n,k){let v=1;for(let j=1;j<=k;j++)v*=((n-j+1)/j);return v}
function pct(p){return (100*p).toFixed(1)+'%'}
function pass(){let c=+$('hits').value,k=+$('tries').value;$('hv').textContent=c;$('tv').textContent=k;
$('passout').textContent='至少一次成功  '+pct(1-comb(4-c,k)/comb(4,k))+'　·　全部成功  '+pct(comb(c,k)/comb(4,k))}
$('hits').oninput=$('tries').oninput=pass;pass();
function gate(){let d=+$('lost').value-20, hard=$('hard').checked;$('lv').textContent=d+20;
$('gateout').textContent=(480-d)+'/500　变化 '+(-d/5).toFixed(1)+' 个百分点　·　'+(hard?'关键规则阻断':d>10?'工具门槛阻断':'放行')}
$('lost').oninput=$('hard').onchange=gate;gate();
function cost(){let v=+$('goal').value,l=+$('limit').value;$('gv').textContent=v+'%';$('ms').textContent=l+' ms';
let a=points.filter(x=>x.success*100>=x.n*v && x.p95_ms<=l);
let min=k=>a.slice().sort((x,y)=>x[k]-y[k])[0].plan;
$('costout').textContent=a.length?'账单最低  '+min('micro_yuan')+'　·　用量最少  '+min('tokens')+'　·　达标 '+a.length+' 项':'没有达标方案，请保留原约束并检查瓶颈。'}
$('goal').oninput=$('limit').oninput=cost;cost();
