import { createAccount } from './account.js?v=commerce-105';
import { esc, icon } from './ui.js?v=characters-104';
import { donationCents, wheelRotation, operationId } from './commerce-utils.js?v=1';
const basePath = document.body.dataset.base;
const page = document.body.dataset.page;
const dialog = document.querySelector('#workspace-dialog');
const toast = document.querySelector('#workspace-toast');
const globalError = document.querySelector('#commerce-global-error');
let toastTimer, account, billing, giveaway, rotating = false, rotation = 0, pendingCheckout = null;
function notify(message) { toast.textContent = message; toast.hidden = false; clearTimeout(toastTimer); toastTimer = setTimeout(() => { toast.hidden = true; }, 5000); }
function open(title, body, className = '') {
  dialog.className = `workspace-dialog ${className}`;
  dialog.innerHTML = `<div class="dialog-heading"><h2 id="workspace-dialog-title">${esc(title)}</h2><button class="icon-button" data-workspace="close" aria-label="Close">${icon('close')}</button></div>${body}`;
  if (!dialog.open) dialog.showModal();
  dialog.querySelector('input')?.focus();
}
account = createAccount({basePath, open, dialog, notify, beforeSignOut:async()=>{}, afterSignOut:()=>location.reload(), changed:()=>{
  document.querySelector('#commerce-account').textContent = account?.user()?.name || 'Log in';
}});
document.addEventListener('click', event => {
  if (event.target.closest('[data-workspace="close"]')) dialog.close();
  const action = event.target.closest('[data-account]');
  if (action) { event.preventDefault(); void account.handleAction(action); }
});
dialog.addEventListener('click', event => { if (event.target === dialog) { const rect=dialog.getBoundingClientRect(); if(event.clientX<rect.left||event.clientX>rect.right||event.clientY<rect.top||event.clientY>rect.bottom) dialog.close(); }});
dialog.addEventListener('submit', event => { const form=event.target.closest('[data-account-form]'); if(form){event.preventDefault();void account.handleSubmit(form);} });
document.querySelector('#commerce-account').addEventListener('click',async()=>{await account.ready;if(account.user()) await account.handleAction({dataset:{account:'settings'}});else await account.ensureSignedIn();await refresh();});
async function api(path, data) {
  const controller=new AbortController();const timer=setTimeout(()=>controller.abort(),25000);
  try {
    let csrf='';
    if(data) {
      const auth=await fetch(`${basePath}api/account/session`,{cache:'no-store',signal:controller.signal});
      if(!auth.ok)throw new Error('Please sign in again.');
      csrf=(await auth.json()).csrfToken;
    }
    const response=await fetch(`${basePath}api/${path}`,{method:data?'POST':'GET',cache:'no-store',signal:controller.signal,headers:{Accept:'application/json',...(data?{'Content-Type':'application/json','X-CSRF-Token':csrf}:{})},...(data?{body:JSON.stringify(data)}:{})});
    const result=await response.json();if(!response.ok){const error=new Error(result.error||'Please try again.');error.status=response.status;throw error;}return result;
  } catch(error) { if(error.name==='AbortError')throw new Error('This is taking longer than usual. Try again to check the same result.');throw error; }
  finally{clearTimeout(timer);}
}
function planCards() {
  document.querySelector('#membership-tax-note').hidden = !billing.managedPayments;
  document.querySelector('#plan-grid').innerHTML=billing.plans.map(plan=>`<article class="plan-card${plan.id==='explore'?' featured':''}"><div class="plan-top"><h2>${esc(plan.name)}</h2>${plan.id==='explore'?'<span class="plan-badge">A little more room</span>':''}</div><p class="plan-description">${esc(plan.description)}</p><div class="plan-price"><strong>$${plan.amount/100}</strong><span>CAD / month</span></div><p class="plan-replies"><strong>${plan.replies}</strong> AI replies each month</p><button type="button" class="commerce-primary" data-plan="${esc(plan.id)}" ${billing.enabled?'':'disabled'}>${billing.enabled?'Choose '+esc(plan.name):'Opening soon'}</button></article>`).join('');
  const current=document.querySelector('#membership-current');const membership=billing.membership;
  const items=[];
  if(membership?.subscription){const sub=membership.subscription;items.push(`<p><strong>${esc(sub.name)}</strong> · ${esc(sub.status.replaceAll('_',' '))}${sub.periodEnd?`<br>${sub.cancelAtEnd?'Current period ends':'Paid through'} ${new Date(sub.periodEnd*1000).toLocaleDateString('en-CA',{month:'short',day:'numeric',year:'numeric'})}`:''}</p>`);if(billing.portalAvailable)items.push('<button type="button" class="commerce-primary" id="manage-membership">Manage membership</button>');}
  for(const gift of membership?.gifts||[])items.push(`<p>Your ${esc(gift.name)} gift is active through ${new Date(gift.endsAt*1000).toLocaleDateString('en-CA',{month:'short',day:'numeric',year:'numeric'})}.</p>`);
  current.innerHTML=items.join('');current.hidden=!items.length;
  document.querySelector('#manage-membership')?.addEventListener('click',async event=>{event.target.disabled=true;try{location.assign((await api('membership/portal',{})).url);}catch(error){notify(error.message);event.target.disabled=false;}});
}
async function checkout(kind, plan, amount, button) {
  if(!await account.ensureSignedIn()) return;
  const signature=`${kind}:${plan||''}:${amount||''}`;
  if(!pendingCheckout||pendingCheckout.signature!==signature)pendingCheckout={signature,operation:operationId()};
  button.disabled=true;
  try { const result=await api('membership/checkout',{kind,plan,amount,operation:pendingCheckout.operation});location.assign(result.url); }
  catch(error){if(error.status===409)pendingCheckout=null;notify(error.message);button.disabled=false;}
}
document.querySelector('#plan-grid')?.addEventListener('click',event=>{const button=event.target.closest('[data-plan]');if(button)void checkout('membership',button.dataset.plan,null,button);});
if(page==='donate') {
  document.querySelector('#support-icon').innerHTML=icon('gift');
  const amount=document.querySelector('#donation-amount');const submit=document.querySelector('#donation-submit');
  const sync=()=>{const cents=donationCents(amount.value);submit.textContent=!billing?.donationsEnabled?'Support opens soon':cents?`Tip $${(cents/100).toLocaleString('en-CA',{maximumFractionDigits:2})} CAD`:'Leave a tip';submit.disabled=!billing?.donationsEnabled||cents===null;document.querySelectorAll('[data-donation]').forEach(b=>b.setAttribute('aria-pressed',String(cents===Number(b.dataset.donation)*100)));};
  amount.addEventListener('input',sync);
  document.querySelectorAll('[data-donation]').forEach(button=>button.addEventListener('click',()=>{amount.value=Number(button.dataset.donation).toFixed(2);sync();}));
  document.querySelector('#donation-form').addEventListener('submit',event=>{event.preventDefault();const cents=donationCents(amount.value);if(cents===null){document.querySelector('#donation-error').textContent='Enter CAD $2–$1,000, with up to two decimal places.';return;}document.querySelector('#donation-error').textContent='';void checkout('donation',null,cents,submit);});
}
const wheelPrizes=['cash','six-months','one-month','candy','hundred','thirty','thanks'];
function drawWheel(){
  const names=['$20','6 months','1 month','A treat','100 replies','30 replies','Thank you'];
  const colors=['#e3ebf9','#d6e5ff','#e9efff','#edf2e9','#deedf2','#e8e4f5','#f0f1f4'];
  const point=(angle,r)=>[180+Math.cos(angle)*r,180+Math.sin(angle)*r];
  document.querySelector('#lucky-wheel').innerHTML=`<svg viewBox="0 0 360 360">${names.map((name,i)=>{const a=(i/7*2-.5)*Math.PI,b=((i+1)/7*2-.5)*Math.PI;const start=point(a,178),end=point(b,178),mid=point((a+b)/2,119);return `<path d="M180 180 L${start} A178 178 0 0 1 ${end} Z" fill="${colors[i]}" stroke="#fff" stroke-width="2"/><text x="${mid[0]}" y="${mid[1]}" text-anchor="middle" dominant-baseline="middle" fill="#647eaa" font-size="12" font-family="Arial,sans-serif" transform="rotate(${i*360/7+180/7},${mid[0]},${mid[1]})">${name}</text>`;}).join('')}</svg>`;
  document.querySelector('#wheel-hub').innerHTML=icon('gift');
}
function renderResult(result){
  if(!result){document.querySelector('#spin-result').innerHTML='';return;}
  const texts={thanks:'No prize this time. Thanks for giving us a little of your day.',credits:'Already added to your balance. Put them toward a good question.',membership:'Your first 250 replies are ready. More arrive each month of your gift. No card, no automatic charge.',candy:'Show this code to the organizer to collect your treat.',cash:'Save your e-transfer email below. The organizer will send your prize manually.'};
  document.querySelector('#spin-result').innerHTML=`<h2>${esc(result.label)}</h2><p>${texts[result.kind]}</p>${result.claimCode?`<strong class="claim-code">${esc(result.claimCode)}</strong>`:''}${result.fulfilled?'<p>Your prize has been marked as delivered.</p>':''}${result.kind==='cash'&&!result.fulfilled?`<form class="claim-form" id="claim-form"><label for="claim-email">E-transfer email</label><input id="claim-email" name="email" type="email" autocomplete="email" required maxlength="254"><button class="commerce-primary" type="submit">${result.contactSaved?'Update email':'Save email'}</button><p role="status" id="claim-message">${result.contactSaved?'Your email is saved. Only the organizer can see it.':'Only the organizer can see this address.'}</p></form>`:''}`;
  document.querySelector('#claim-form')?.addEventListener('submit',async event=>{event.preventDefault();const button=event.target.querySelector('button');button.disabled=true;try{await api('giveaway/claim',{email:new FormData(event.target).get('email')});document.querySelector('#claim-message').textContent='Your email is saved. The organizer will arrange your prize.';}catch(error){document.querySelector('#claim-message').textContent=error.message;}finally{button.disabled=false;}});
}
function renderGiveaway(){
  const button=document.querySelector('#spin-button');button.disabled=rotating||giveaway.state!=='open'||Boolean(giveaway.result);
  button.textContent=giveaway.result?'Your spin is saved':giveaway.state==='upcoming'?'See you at 1 pm':giveaway.state==='closed'?'Thanks for joining us':giveaway.state==='paused'?'Taking a short pause':account.user()?'Give it a spin':'Sign in for your free spin';
  document.querySelector('#spin-status').textContent=giveaway.result?'One free spin per verified account.':giveaway.state==='open'?`${giveaway.entriesLeft} entries left · Free to enter`:'December 4, 1 pm–midnight · Vancouver time';
  const all=[...giveaway.prizes,{id:'thanks',label:'Thanks for being here',probability:giveaway.thanksPercent,remaining:null}];
  document.querySelector('#prize-list').innerHTML=all.map(p=>`<div class="prize-row${p.remaining===0?' sold-out':''}"><span>${esc(p.label)}${p.remaining!==null?` <small>· ${p.remaining} left</small>`:''}</span><span>${Number(p.probability).toLocaleString('en',{maximumFractionDigits:2})}%</span></div>`).join('');
  if(!rotating)renderResult(giveaway.result);
}
if(page==='spin') {
  drawWheel();
  document.querySelector('#spin-button').addEventListener('click',async()=>{
    if(rotating)return;if(!await account.ensureSignedIn())return;
    rotating=true;renderGiveaway();
    try {
      const response=await api('giveaway/spin',{revision:giveaway.revision});
      const index=wheelPrizes.indexOf(response.result.prize);
      rotation=wheelRotation(index,rotation);const wheel=document.querySelector('#lucky-wheel');wheel.style.transform=`rotate(${rotation}deg)`;
      if(!matchMedia('(prefers-reduced-motion: reduce)').matches)await new Promise(resolve=>setTimeout(resolve,4400));
      giveaway.result=response.result;await account.refreshUsage();
    }catch(error){notify(error.message);}finally{rotating=false;await refresh();}
  });
}
async function refresh(){
  try {
    if(page==='spin'){giveaway=await api('giveaway');renderGiveaway();}
    else {billing=await api('membership');if(page==='membership')planCards();else{document.querySelector('#donation-submit').disabled=!billing.donationsEnabled||donationCents(document.querySelector('#donation-amount').value)===null; if(!billing.donationsEnabled){document.querySelector('#donation-submit').textContent='Support opens soon';}}}
    globalError.textContent='';
  }catch(error){globalError.textContent=error.message;}
}
await account.ready;await refresh();
const payment=new URL(location.href).searchParams.get('payment');
if(payment&&page!=='spin'){const note=document.querySelector('#payment-note');note.hidden=false;note.textContent=payment==='cancelled'?'Checkout closed. You can come back whenever you like.':page==='donate'?'Back from checkout. We’ll email you once Stripe confirms your support payment. This may take a moment.':'Back from checkout. We’ll add replies and email you once Stripe confirms your payment. This may take a moment.';}
if(page==='spin')setInterval(()=>{if(!document.hidden&&!rotating)void refresh();},30000);
