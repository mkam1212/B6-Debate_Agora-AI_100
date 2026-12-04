import { esc, icon } from './ui.js?v=characters-104';
import { wheelRotation, wheelPresentation } from './commerce-utils.js?v=quiet-110';

// Visual motion only. The server supplies the saved prize before a landing is chosen.
export function createPrizeWheel(stage) {
  const wheel = stage.querySelector('.lucky-wheel');
  const pointer = stage.querySelector('.wheel-pointer');
  const motion = matchMedia('(prefers-reduced-motion: reduce)');
  let items = [], fingerprint = '', rotation = 0, finishSpin = null, confettiTimer;
  const select = id => wheel.querySelectorAll('[data-wheel-prize]').forEach(node => node.classList.toggle('is-winner', node.dataset.wheelPrize === id));
  const pose = angle => { rotation = angle; wheel.style.transform = `rotate(${angle}deg)`; };
  function draw(prizes, result) {
    const next = [...prizes, {id:'thanks',label:'Thanks for being here',kind:'thanks'}];
    const key = next.map(p => `${p.id}:${p.label}:${p.remaining}:${p.probability}:${result?.prize===p.id}`).join('|');
    if (key === fingerprint) return;
    fingerprint = key; items = next;
    const step = 360 / items.length;
    const point = angle => [240 + Math.cos(angle * Math.PI / 180) * 237, 240 + Math.sin(angle * Math.PI / 180) * 237];
    wheel.innerHTML = `<svg viewBox="0 0 480 480" aria-hidden="true">${items.map((prize, i) => {
      const a = i * step - 90, b = a + step, p = wheelPresentation(prize);
      const unavailable = prize.id !== result?.prize && (prize.remaining === 0 || prize.probability === 0);
      const unit = unavailable ? (prize.remaining === 0 ? 'Claimed' : 'Unavailable') : p.unit;
      return `<g data-wheel-prize="${esc(prize.id)}" class="${unavailable?'wheel-unavailable':''}"><path class="wheel-wedge" d="M240 240 L${point(a)} A237 237 0 ${step > 180 ? 1 : 0} 1 ${point(b)} Z" fill="${p.fill}"/><g transform="rotate(${a + step / 2 + 90} 240 240)" fill="${p.ink}" style="color:${p.ink}"><svg x="228" y="43" width="24" height="24" viewBox="0 0 24 24">${icon(p.icon)}</svg><text class="wheel-prize-value" x="240" y="101" text-anchor="middle">${esc(p.title)}</text><text class="wheel-prize-unit" x="240" y="123" text-anchor="middle">${esc(unit)}</text></g></g>`;
    }).join('')}</svg>`;
    stage.querySelector('.wheel-lights').innerHTML = `<svg viewBox="0 0 520 520">${Array.from({length:28}, (_, i) => {const a=i/28*Math.PI*2;return `<circle cx="${260+Math.cos(a)*250}" cy="${260+Math.sin(a)*250}" r="3.3"/>`;}).join('')}</svg>`;
    stage.querySelector('.wheel-hub').innerHTML = icon('gift');
  }
  function align(result) {
    if (!result || finishSpin) return;
    const index = items.findIndex(p => p.id === result.prize);
    if (index < 0) return; // An archived prize remains readable without a false landing.
    pose(wheelRotation(index, 0, items.length) % 360);
    select(result.prize);
  }
  function spin(result) {
    const index = items.findIndex(p => p.id === result.prize);
    if (index < 0 || motion.matches || document.hidden) { align(result); return Promise.resolve(); }
    select(null); stage.classList.remove('has-won'); stage.classList.add('is-spinning');
    const from = rotation, target = wheelRotation(index, from, items.length), start = performance.now(), duration = 5400;
    let frame, tick, lastSector = -1;
    return new Promise(resolve => {
      const finish = () => {
        cancelAnimationFrame(frame); tick?.cancel(); pose(target); select(result.prize);
        stage.classList.remove('is-spinning'); finishSpin = null; resolve();
      };
      finishSpin = finish;
      const animate = now => {
        const t = Math.min(1, (now-start)/duration);
        // Smooth acceleration, followed by a long, monotonic deceleration.
        const progress = t < .12 ? 1.5*t*t/.12 : 1 - .82*Math.pow((1-t)/.88, 3.22);
        pose(from + (target-from)*progress);
        const sector = Math.floor(rotation / (360/items.length));
        if (sector !== lastSector) {
          lastSector = sector; tick?.cancel();
          tick = pointer.animate([{transform:'rotate(-16deg)'},{transform:'rotate(0deg)'}],{duration:150,easing:'ease-out'});
        }
        if (t === 1) finish(); else frame = requestAnimationFrame(animate);
      };
      frame = requestAnimationFrame(animate);
    });
  }
  function celebrate(result) {
    if (result.kind === 'thanks') return;
    stage.classList.add('has-won');
    if (motion.matches || document.hidden) return;
    const confetti = stage.querySelector('.wheel-confetti');
    const colors = ['#246cf6','#91b7ff','#c6b1fa','#e7b556','#84c5b0'];
    confetti.innerHTML = Array.from({length:result.kind==='cash'?72:48}, (_, i) => {
      const angle = -Math.PI + Math.random()*Math.PI, radius = 110 + Math.random()*190;
      return `<i style="--dx:${Math.cos(angle)*radius}px;--dy:${Math.sin(angle)*radius}px;--turn:${Math.random()*720-360}deg;--delay:${Math.random()*180}ms;--paper:${colors[i%colors.length]};--drift:${Math.random()*80-40}px"></i>`;
    }).join('');
    clearTimeout(confettiTimer); confettiTimer = setTimeout(()=>confetti.replaceChildren(),2400);
  }
  const visibility = () => { if(document.hidden) finishSpin?.(); };
  const preference = () => { if(motion.matches) { finishSpin?.(); stage.querySelector('.wheel-confetti').replaceChildren(); } };
  document.addEventListener('visibilitychange', visibility);
  motion.addEventListener('change', preference);
  window.addEventListener('pagehide', () => {finishSpin?.();clearTimeout(confettiTimer);document.removeEventListener('visibilitychange',visibility);motion.removeEventListener('change',preference);},{once:true});
  return { draw, align, spin, celebrate, pending: value => stage.classList.toggle('is-pending',value) };
}
