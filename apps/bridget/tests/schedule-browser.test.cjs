const {readFileSync} = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');

class Element {
  constructor(tag = '') {this.tagName = tag; this.children = []; this.textContent = ''; this.value = ''; this.hidden = false; this.disabled = false;}
  append(...children) {this.children.push(...children);}
  replaceChildren(...children) {this.children = children;}
  set innerHTML(value) {throw new Error('Registry data must never become HTML');}
}
async function harness(configured = true) {
  const elements = new Map(); const requests = []; let destination;
  const get = id => {if (!elements.has(id)) elements.set(id, new Element()); return elements.get(id);};
  const calendars = ['Family', 'Sam', 'Katie', 'Audrey', 'Robbie', 'CJ'].map((name, i) => ({
    key: name.toLowerCase(), name: i === 1 ? '<script>untrusted name</script>' : name,
    owner_name: i === 0 ? null : name, kind: i === 0 ? 'family' : 'individual',
    timezone: 'America/Denver', enabled: true, use_for: ['agenda', 'search', 'availability'],
    description: 'Display data only', google_calendar_id: 'id' + i,
  }));
  const context = vm.createContext({
    document: {getElementById: get, createElement: tag => new Element(tag)},
    location: {assign(value) {destination = value;}},
    Intl, Date,
    fetch: async (url, options = {}) => {
      requests.push({url, options});
      const body = url === '/api/me' ? {id: 'member0', csrf_token: 'csrf'} :
        url === '/api/calendar/registry' ? {configured, timezone: 'America/Denver', calendars} :
        url === '/api/calendar/connect' ? {url: 'https://accounts.google.com/authorize'} :
        {connected: true, calendars, timezone: 'America/Denver', fetched_at: '2026-12-30T22:00:00Z',
         family_calendar_id: 'family', personal_calendar_id: 'sam'};
      return {ok: true, status: options.method === 'DELETE' ? 204 : 200, json: async () => body};
    },
  });
  vm.runInContext(readFileSync(path.join(__dirname, '../src/household/static/schedule.js'), 'utf8'), context);
  await new Promise(setImmediate);
  return {get, requests, destination: () => destination};
}
(async () => {
  const household = await harness();
  assert.equal(household.get('calendar-selection').hidden, true);
  assert.equal(household.get('calendar-registry').hidden, false);
  assert.equal(household.get('registry-calendars').children.length, 6);
  assert.equal(household.get('registry-calendars').children[1].children[0].textContent, '<script>untrusted name</script>');
  assert.match(household.get('registry-policy').textContent, /all household members in Family chat/);
  assert.equal(household.get('disconnect').textContent, 'Delete household snapshot');
  await household.get('connect').onclick();
  const connection = household.requests.find(r => r.url === '/api/calendar/connect');
  assert.equal(connection.options.body, undefined, 'Household refresh must not send legacy calendar fields');
  assert.equal(connection.options.headers['X-CSRF-Token'], 'csrf');
  assert.equal(household.destination(), 'https://accounts.google.com/authorize');

  const legacy = await harness(false);
  assert.equal(legacy.get('calendar-selection').hidden, false);
  assert.equal(legacy.get('calendar-registry').hidden, true);
  await legacy.get('connect').onclick();
  assert.deepEqual(JSON.parse(legacy.requests.find(r => r.url === '/api/calendar/connect').options.body),
    {family_calendar_id: 'family', personal_calendar_id: 'sam'});
  console.log('Household registry rendering, safe text, refresh payload and legacy selection checks passed');
})().catch(error => {console.error(error); process.exitCode = 1;});
