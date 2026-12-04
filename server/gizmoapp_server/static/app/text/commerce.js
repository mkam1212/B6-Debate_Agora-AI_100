import { createAccount } from './account.js?v=commerce-105';
import { esc, icon } from './ui.js?v=characters-104';
import { donationCents, operationId } from './commerce-utils.js?v=quiet-110';
import { createPrizeWheel } from './commerce-wheel.js?v=quiet-110';
const basePath = document.body.dataset.base;
const page = document.body.dataset.page;
const dialog = document.querySelector('#workspace-dialog');
const toast = document.querySelector('#workspace-toast');
const globalError = document.querySelector('#commerce-global-error');
let toastTimer, account, billing, giveaway, rotating = false, pendingCheckout = null, renderedResultKey = null;
const prizeWheel = page === 'spin' ? createPrizeWheel(document.querySelector('#wheel-stage')) : null;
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
  document.querySelector('#plan-grid').innerHTML=billing.plans.map(plan=>`<article class="plan-card${plan.id==='explore'?' featured':''}"><div class="plan-heading"><h2>${esc(plan.name)}</h2></div><div class="plan-price"><strong>$${plan.amount/100}</strong><span>CAD / month</span></div><p class="plan-replies"><strong>${plan.replies}</strong> AI replies / month</p><button type="button" class="commerce-primary" data-plan="${esc(plan.id)}" ${billing.enabled?'':'disabled'}>${billing.enabled?'Choose '+esc(plan.name):'Opening soon'}</button></article>`).join('');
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
function renderResult(result, reveal=false){
  const key=JSON.stringify(result);
  if(key===renderedResultKey&&!reveal)return;
  renderedResultKey=key;
  if(!result){document.querySelector('#spin-result').innerHTML='';return;}
  const texts={thanks:'No prize this time.',credits:'Added to your reply balance.',membership:result.value>1?`250 replies added each month for ${result.value} months.`:'250 replies added. One month of Explore, on us.',candy:'Show this code to the organizer to collect your treat.',cash:result.fulfilled?'Your prize has been sent.':'Where should we send your prize?'};
  document.querySelector('#spin-result').innerHTML=`<span class="result-mark" aria-hidden="true">${icon(result.kind==='thanks'?'chat':'gift')}</span>${result.kind==='thanks'?'':'<p class="result-eyebrow">You won!</p>'}<h2>${esc(result.label)}</h2><p>${texts[result.kind]}</p>${result.claimCode?`<strong class="claim-code">${esc(result.claimCode)}</strong>`:''}${result.fulfilled&&result.kind!=='cash'?'<p>Your prize has been delivered.</p>':''}${result.kind==='cash'&&!result.fulfilled?`<form class="claim-form" id="claim-form"><label for="claim-email">E-transfer email</label><input id="claim-email" name="email" type="email" autocomplete="email" required maxlength="254"><button class="commerce-primary" type="submit">${result.contactSaved?'Update email':'Save email'}</button><p role="status" id="claim-message">${result.contactSaved?'Your email is saved. Only the organizer can see it.':'Only the organizer can see this address.'}</p></form>`:''}`;
  const surface=document.querySelector('#spin-result');
  surface.classList.toggle('is-thanks',result.kind==='thanks');
  surface.classList.remove('is-revealing');
  if(reveal){surface.classList.add('is-revealing');prizeWheel.celebrate(result);}
  document.querySelector('#claim-form')?.addEventListener('submit',async event=>{event.preventDefault();const button=event.target.querySelector('button');button.disabled=true;try{await api('giveaway/claim',{email:new FormData(event.target).get('email')});document.querySelector('#claim-message').textContent='Your email is saved. The organizer will arrange your prize.';}catch(error){document.querySelector('#claim-message').textContent=error.message;}finally{button.disabled=false;}});
}
function renderGiveaway(){
  const button=document.querySelector('#spin-button');button.disabled=rotating||giveaway.state!=='open'||Boolean(giveaway.result);
  button.textContent=rotating?'Finding your little luck…':giveaway.result?'Your spin is saved':giveaway.state==='upcoming'?'See you at 1 pm':giveaway.state==='closed'?'Thanks for joining us':giveaway.state==='paused'?'Taking a short pause':account.user()?'Give it a spin':'Sign in for your free spin';
  button.hidden=Boolean(giveaway.result)&&!rotating;
  button.setAttribute('aria-busy',String(rotating));
  document.querySelector('#spin-status').textContent=giveaway.result?'Your result is saved.':giveaway.state==='open'?`${giveaway.entriesLeft} entries left · Free to enter`:'December 4, 1 pm–midnight · Vancouver time';
  const all=[...giveaway.prizes,{id:'thanks',label:'Thanks for being here',probability:giveaway.thanksPercent,remaining:null}];
  document.querySelector('#prize-list').innerHTML=all.map(p=>`<div class="prize-row${p.remaining===0?' sold-out':''}"><span>${esc(p.label)}${p.remaining!==null?` <small>· ${p.remaining} left</small>`:''}</span><span>${Number(p.probability).toLocaleString('en',{maximumFractionDigits:2})}%</span></div>`).join('');
  if(!rotating){prizeWheel.draw(giveaway.prizes,giveaway.result);prizeWheel.align(giveaway.result);renderResult(giveaway.result);}
}
if(page==='spin') {
  document.querySelector('#spin-button').addEventListener('click',async()=>{
    if(rotating)return;
    // Lock before the asynchronous sign-in step, too: one gesture, one draw.
    rotating=true;renderGiveaway();
    try {
      if(!await account.ensureSignedIn())return;
      prizeWheel.pending(true);
      const response=await api('giveaway/spin',{revision:giveaway.revision});
      giveaway.result=response.result; // Keep the confirmed result even if a later refresh fails.
      prizeWheel.pending(false);
      await prizeWheel.spin(response.result);
      renderResult(response.result,true);
      await account.refreshUsage();
    }catch(error){notify(error.message);}finally{
      rotating=false;prizeWheel.pending(false);renderGiveaway();await refresh();
    }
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
if(payment&&page!=='spin'){const note=document.querySelector('#payment-note');note.hidden=false;note.textContent=payment==='cancelled'?'Checkout closed.':page==='donate'?'Confirming your tip. We’ll email you when it’s complete.':'Confirming your payment. We’ll email you when it’s complete.';}
if(page==='spin')setInterval(()=>{if(!document.hidden&&!rotating)void refresh();},30000);
