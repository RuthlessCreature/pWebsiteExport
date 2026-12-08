const SITE_LANGUAGES = {
  en: { name: 'English', badge: 'EN', language: 'Language', menu: 'Menu' },
  'zh-cn': { name: '简体中文', badge: '中文', language: '语言', menu: '菜单' },
  ja: { name: '日本語', badge: '日本語', language: '言語', menu: 'メニュー' },
  ru: { name: 'Русский', badge: 'RU', language: 'Язык', menu: 'Меню' },
  es: { name: 'Español', badge: 'ES', language: 'Idioma', menu: 'Menú' },
  pt: { name: 'Português', badge: 'PT', language: 'Idioma', menu: 'Menu' }
};

const nav = document.querySelector('[data-nav]');
const menuButton = document.querySelector('[data-menu]');
if (nav) {
  const activeLanguage = document.documentElement.lang.toLowerCase();
  const ui = SITE_LANGUAGES[activeLanguage] || SITE_LANGUAGES.en;
  const alternates = new Map(
    [...document.querySelectorAll('link[rel="alternate"][hreflang][href]')].map(link => [
      link.hreflang.toLowerCase(),
      new URL(link.href).pathname
    ])
  );

  for (const link of nav.querySelectorAll('a')) {
    if (/^\/(?:en|zh|ja|ru|es|pt)\/$/.test(link.getAttribute('href')) && !link.classList.contains('nav-cta')) {
      link.remove();
    }
  }

  const languageMenu = document.createElement('details');
  languageMenu.className = 'lang-menu';
  const summary = languageMenu.appendChild(document.createElement('summary'));
  summary.textContent = ui.badge;
  summary.setAttribute('aria-label', ui.language + ': ' + ui.name);

  const options = languageMenu.appendChild(document.createElement('div'));
  options.className = 'lang-popover';
  for (const [code, language] of Object.entries(SITE_LANGUAGES)) {
    const link = options.appendChild(document.createElement('a'));
    const fallback = code === activeLanguage ? location.pathname : '/' + code.split('-')[0] + '/';
    link.href = alternates.get(code) || fallback;
    link.hreflang = code;
    link.lang = code;
    link.textContent = language.name;
    if (code === activeLanguage) link.setAttribute('aria-current', 'page');
  }
  nav.insertBefore(languageMenu, nav.querySelector('.nav-cta'));

  if (menuButton) {
    nav.id = 'site-navigation';
    menuButton.setAttribute('aria-controls', nav.id);
    menuButton.setAttribute('aria-label', ui.menu);
    menuButton.setAttribute('aria-expanded', 'false');
    menuButton.addEventListener('click', () => {
      const open = nav.classList.toggle('open');
      menuButton.setAttribute('aria-expanded', String(open));
      if (!open) languageMenu.open = false;
    });
  }
}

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
  const button=inquiry.querySelector('button[type="submit"]');
  inquiry.addEventListener('submit',async (e)=>{
    e.preventDefault();
    const data=new FormData(inquiry);
    const status=inquiry.querySelector('[data-inquiry-status]');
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
      if(status)status.textContent=inquiry.dataset.error||'Unable to send. Please email Yusuf directly.';
    }finally{
      button.disabled=false;
    }
  });
  button.disabled = false;
}
