const CONTACT={name:'Nicole',email:'abd.yusuf.ibrahim.mustafa@gmail.com',phoneDisplay:'+86 139 2338 7986',phone:'+8613923387986',phoneLabel:'Phone / WeChat',wechat:'13923387986'};
const SITE_LOCALES=['zh','ja','ru','es','pt'];

function localizedEquivalent(path,code){
  const m=path.match(/^\/(zh|ja|ru|es|pt)(\/.*|\/$)/);let base=m?(m[2]||'/'):path;
  if(base==='/en/'||base==='/')base='/';
  const deep=new Set(['/services/','/about/','/resources/','/contact/','/cases/']);
  const guide=base.match(/^\/resources\/guides\/(.*)$/);
  if(code==='en'){
    if(base==='/')return '/en/';
    if(deep.has(base)||guide)return base;
    return '/en/';
  }
  if(base==='/')return `/${code}/`;
  if(deep.has(base))return `/${code}${base}`;
  if(guide)return `/${code}${base}`;
  return `/${code}/`;
}

(()=>{
  const nav=document.querySelector('[data-nav]');
  if(!nav) return;
  [...nav.querySelectorAll('a')].forEach(a=>{const h=a.getAttribute('href')||'';if(['/zh/','/en/','/ja/','/ru/','/es/','/pt/'].includes(h)&&!a.classList.contains('nav-cta'))a.remove();});
  const path=location.pathname;let active='EN';if(path.startsWith('/zh/'))active='中文';else if(path.startsWith('/ja/'))active='日本語';else if(path.startsWith('/ru/'))active='RU';else if(path.startsWith('/es/'))active='ES';else if(path.startsWith('/pt/'))active='PT';
  const lang=document.createElement('details');lang.className='lang-menu';
  lang.innerHTML=`<summary>${active}</summary><div class="lang-popover"><a href="${localizedEquivalent(path,'zh')}">中文</a><a href="${localizedEquivalent(path,'en')}">English</a><a href="${localizedEquivalent(path,'ja')}">日本語</a><a href="${localizedEquivalent(path,'ru')}">Русский</a><a href="${localizedEquivalent(path,'es')}">Español</a><a href="${localizedEquivalent(path,'pt')}">Português</a></div>`;
  const cta=nav.querySelector('.nav-cta');nav.insertBefore(lang,cta||null);
})();

const menuButton=document.querySelector('[data-menu]');const nav=document.querySelector('[data-nav]');if(menuButton&&nav){menuButton.addEventListener('click',()=>nav.classList.toggle('open'));}

function trackEvent(event,target=''){
  const payload=JSON.stringify({event,page:location.pathname,target,language:document.documentElement.lang||''});
  try{
    if(navigator.sendBeacon){const blob=new Blob([payload],{type:'application/json'});if(navigator.sendBeacon('/api/event',blob))return;}
    fetch('/api/event',{method:'POST',headers:{'content-type':'application/json'},body:payload,keepalive:true,credentials:'same-origin'}).catch(()=>{});
  }catch(_e){}
}

document.addEventListener('click',(e)=>{
  const a=e.target.closest&&e.target.closest('a');if(!a)return;
  const href=a.getAttribute('href')||'';
  if(href.startsWith('https://wa.me/'))trackEvent('whatsapp_click','whatsapp');
  else if(href.startsWith('mailto:'))trackEvent('email_click','email');
  else if(href.startsWith('tel:'))trackEvent('phone_click','phone');
  else if(/^\/resources\/.*\.(?:csv|xlsx|pdf)(?:$|\?)/i.test(href))trackEvent('resource_download',href.split('?')[0]);
  else if(/^\/(?:(?:zh|ja|ru|es|pt)\/)?contact\//.test(href))trackEvent('contact_click',href.split('?')[0]);
},true);

const inquiry=document.querySelector('[data-inquiry-form]');
if(inquiry){
  trackEvent('rfq_open','contact-form');
  inquiry.addEventListener('submit',async (e)=>{
    e.preventDefault();
    const data=new FormData(inquiry);
    const status=inquiry.querySelector('[data-inquiry-status]');
    const button=inquiry.querySelector('button[type="submit"]');
    const original=button.textContent;
    button.disabled=true;
    if(status)status.textContent=inquiry.dataset.sending||'Sending…';
    try{
      const response=await fetch('/api/inquiry',{method:'POST',headers:{'content-type':'application/json'},credentials:'same-origin',body:JSON.stringify({
        name:data.get('name'),company:data.get('company'),email:data.get('email'),market:data.get('market'),product:data.get('product'),
        quantity:data.get('quantity'),timing:data.get('timing'),message:data.get('message'),consent:data.get('consent')==='on',website:data.get('website'),page:location.pathname
      })});
      if(!response.ok)throw new Error('submission_failed');
      trackEvent('rfq_submit','contact-form');
      inquiry.reset();
      if(status)status.textContent=inquiry.dataset.success||'Sent.';
    }catch(_error){
      if(status)status.textContent=inquiry.dataset.error||'Unable to send. Please email Nicole directly.';
    }finally{
      button.disabled=false;
      button.textContent=original;
    }
  });
}
