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
