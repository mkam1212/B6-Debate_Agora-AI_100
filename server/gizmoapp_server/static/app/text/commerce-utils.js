export function donationCents(value) {
  if (typeof value !== 'string' || !/^\d{1,4}(\.\d{1,2})?$/.test(value.trim())) return null;
  const [whole, fraction = ''] = value.trim().split('.');
  const cents = Number(whole) * 100 + Number(fraction.padEnd(2, '0'));
  return cents >= 200 && cents <= 100000 ? cents : null;
}
export function wheelRotation(index, previous = 0, count = 7) {
  if (!Number.isInteger(index) || index < 0 || index >= count) throw new Error('Unknown prize');
  const target = (360 - (index + .5) * 360 / count) % 360;
  return Math.ceil(previous / 360) * 360 + 1440 + target;
}
export const operationId = () => crypto.randomUUID().replaceAll('-', '');

export function wheelPresentation(prize) {
  const styles = {
    cash: {title:'$20',unit:'CAD',icon:'gift',fill:'#f4db9a',ink:'#73521d'},
    'six-months': {title:'6 months',unit:'Explore',icon:'compass',fill:'#cfddff',ink:'#294c94'},
    'one-month': {title:'1 month',unit:'Explore',icon:'compass',fill:'#e2d8f8',ink:'#68508f'},
    ten: {title:'10',unit:'AI replies',icon:'chat',fill:'#cce7e4',ink:'#366963'},
    hundred: {title:'100',unit:'AI replies',icon:'chat',fill:'#bcd2ff',ink:'#294c94'},
    thirty: {title:'30',unit:'AI replies',icon:'chat',fill:'#d8e7ff',ink:'#426499'},
    thanks: {title:'Thank you',unit:'for joining',icon:'gift',fill:'#edf0f6',ink:'#78849c'},
    candy: {title:'A treat',unit:'For you',icon:'gift',fill:'#e4edce',ink:'#647441'}
  };
  return styles[prize.id] || {title:prize.label,unit:'',icon:'gift',fill:'#e4ebfa',ink:'#426499'};
}
