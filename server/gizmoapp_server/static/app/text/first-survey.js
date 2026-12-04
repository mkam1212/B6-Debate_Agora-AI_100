(() => {
  const base = new URL(document.querySelector('base').href, location.href);
  const endpoint = new URL('api/account/first-survey', base);
  let eligible = false, busy = false, accountId = null;
  const dialog = document.createElement('dialog');
  dialog.className = 'polished-dialog first-survey';
  dialog.setAttribute('aria-labelledby', 'first-survey-title');
  document.body.append(dialog);
  async function account() {
    const response = await fetch(new URL('api/account/session', base), {cache:'no-store'});
    if (!response.ok) throw new Error('Please sign in again.');
    const result = await response.json();
    if (!result.user) throw new Error('Please sign in again.');
    return result;
  }
  async function call(data, auth) {
    const response = await fetch(endpoint, {cache:'no-store', signal:AbortSignal.timeout(15000),
      ...(data ? {method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':auth.csrfToken},body:JSON.stringify(data)} : {})});
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || 'Could not save your feedback. Try again.');
    return result;
  }
  function entry() {
    const footer = document.querySelector('#summary-dialog .summary-dialog-actions');
    const old = document.querySelector('[data-first-survey]');
    if (!eligible) { old?.remove(); return; }
    if (footer && !old) {
      const button = document.createElement('button');
      button.type='button'; button.className='dialog-text-button'; button.dataset.firstSurvey='';
      button.textContent='Feedback · +50 credits';
      button.addEventListener('click', () => { document.querySelector('#summary-dialog [data-action="close-summary"]')?.click(); void check(true); });
      footer.append(button);
    }
  }
  function show(questions) {
    dialog.innerHTML = `<form><header class="summary-dialog-header"><h2 id="first-survey-title">How was your first conversation?</h2><button class="dialog-text-button" type="button" data-close>Close</button></header><p class="survey-intro">Four quick questions. Get 50 credits.</p><div class="survey-questions"></div><label class="survey-comment">Anything else? <span>Optional</span><textarea name="comment" rows="2" maxlength="2000" placeholder="What worked, or what could be better?"></textarea></label><p class="survey-error" role="alert" hidden></p><footer class="survey-actions"><span>+50 credits</span><button class="button button-primary" type="submit">Send feedback</button></footer></form>`;
    questions.forEach((question, index) => {
      const field = document.createElement('fieldset');
      const legend = document.createElement('legend'); legend.textContent=question; field.append(legend);
      const choices = document.createElement('div'); choices.className='survey-choices';
      for (let value=1; value<=5; value++) {
        const label=document.createElement('label');
        const input=document.createElement('input'); input.type='radio'; input.name=`q${index}`; input.value=String(value); input.required=true;
        input.setAttribute('aria-label', `${value} out of 5`);
        const mark=document.createElement('span'); mark.textContent=String(value); label.append(input,mark); choices.append(label);
      }
      field.append(choices);
      const scale=document.createElement('div');scale.className='survey-scale';scale.innerHTML='<span>Not at all</span><span>Very much</span>';field.append(scale);
      dialog.querySelector('.survey-questions').append(field);
    });
    dialog.querySelector('[data-close]').onclick=()=>dialog.close();
    dialog.querySelector('form').onsubmit=async event=>{
      event.preventDefault();
      const button=dialog.querySelector('[type=submit]'); if(button.disabled)return;
      const error=dialog.querySelector('.survey-error');error.hidden=true;
      const data=new FormData(event.currentTarget);button.disabled=true;button.textContent='Saving…';
      try {
        const auth=await account(); if(auth.user.id!==accountId)throw new Error('Your account changed. Reopen the survey.');
        await call({action:'submit',answers:[0,1,2,3].map(i=>Number(data.get(`q${i}`))),comment:data.get('comment')},auth);
        eligible=false;entry();window.dispatchEvent(new Event('agora-survey-reward'));
        dialog.innerHTML='<div class="survey-thanks"><h2 id="first-survey-title">Thank you.</h2><p>Your feedback is saved. 50 credits added to your account.</p><button class="button button-primary" type="button">Done</button></div>';
        dialog.querySelector('button').onclick=()=>dialog.close();dialog.querySelector('button').focus();
      } catch(failure) {error.textContent=failure.message;error.hidden=false;button.disabled=false;button.textContent='Send feedback';}
    };
    dialog.showModal();
  }
  async function check(manual=false) {
    if(busy || dialog.open || new URL(location.href).searchParams.has('demo'))return;
    busy=true;
    try {
      const status=await call(); eligible=status.eligible;entry();
      if(!eligible || (!manual && !status.autoShow) || document.querySelector('dialog[open]'))return;
      const auth=await account();accountId=auth.user.id;
      if(!manual && !(await call({action:'show'},auth)).show)return;
      if(manual)await call({action:'show'},auth);
      show(status.questions);
    } catch { /* Surveys must never prevent reading or using a conversation. */ }
    finally {busy=false;}
  }
  document.addEventListener('close',event=>{if(event.target!==dialog)void check();},true);
  window.addEventListener('agora-survey-check',()=>void check());
  window.addEventListener('storage',event=>{if(event.key==='agora-auth-change'){dialog.close();eligible=false;entry();}});
  new MutationObserver(entry).observe(document.getElementById('summary-dialog'),{childList:true,subtree:true});
  setTimeout(()=>void check(),800);
})();
