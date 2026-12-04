const accountApi = document.body.dataset.accountApi;
async function jsonResponse(response) {
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || data.message || `Request failed (${response.status}).`);
  return data;
}
const login = document.querySelector('#admin-login');
login?.addEventListener('submit', async event => {
  event.preventDefault();
  const button = login.querySelector('button');
  const error = login.querySelector('.feedback');
  button.disabled = true;
  error.textContent = '';
  try {
    const state = await jsonResponse(await fetch(`${accountApi}session`, {cache: 'no-store'}));
    const result = await jsonResponse(await fetch(`${accountApi}sign-in`, {method: 'POST', headers: {'Content-Type':'application/json','X-CSRF-Token':state.csrfToken}, body:JSON.stringify(Object.fromEntries(new FormData(login)))}));
    if (!result.user?.isAdmin) throw new Error('This account does not have administrator access.');
    window.location.reload();
  } catch (failure) { error.textContent = failure.message; }
  finally { button.disabled = false; }
});
const dialog = document.querySelector('#confirm-dialog');
let pending;
for (const form of document.querySelectorAll('.command')) {
  form.addEventListener('submit', event => {
    event.preventDefault();
    pending = form;
    dialog.querySelector('#confirm-title').textContent = form.dataset.label;
    dialog.querySelector('#confirm-description').textContent = form.elements.action.value === 'credits'
      ? `Set the available balance to ${form.elements.amount.value} replies. Pending AI replies will be cancelled and refunded first.`
      : 'This change applies immediately on the website and school workspace. It will be recorded in Activity.';
    dialog.querySelector('.feedback').textContent = '';
    dialog.querySelector('#change-reason').value = '';
    dialog.showModal();
    dialog.querySelector('#change-reason').focus();
  });
}
document.querySelector('#cancel-change')?.addEventListener('click', () => dialog.close());
document.querySelector('#confirm-form')?.addEventListener('submit', async event => {
  event.preventDefault();
  if (!pending) return;
  const buttons = [...dialog.querySelectorAll('button')];
  buttons.forEach(button => {button.disabled = true;});
  const payload = new FormData(pending);
  payload.set('reason', document.querySelector('#change-reason').value);
  try {
    await jsonResponse(await fetch(pending.getAttribute('action'), {method:'POST',body:payload}));
    window.location.reload();
  } catch (failure) { dialog.querySelector('.feedback').textContent = failure.message; }
  finally { buttons.forEach(button => {button.disabled = false;}); }
});
