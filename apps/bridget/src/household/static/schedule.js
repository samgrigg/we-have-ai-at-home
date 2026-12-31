'use strict';
const el = id => document.getElementById(id);
let csrf;
let registryConfigured = false;
async function request(path, options = {}) {
  const response = await fetch(path, {...options, headers: {'Content-Type': 'application/json', 'X-CSRF-Token': csrf || ''}});
  if (response.status === 401) { location.assign('/signin'); throw new Error('Sign in required'); }
  if (!response.ok) { const body = await response.json(); throw new Error(typeof body.detail === 'string' ? body.detail : 'Check the date window and hours.'); }
  return response.status === 204 ? null : response.json();
}
function clearResults() { el('suggestions').replaceChildren(); el('schedule-notice').textContent = ''; }
async function load() {
  const me = await request('/api/me'); csrf = me.csrf_token;
  const registry = await request('/api/calendar/registry');
  registryConfigured = registry.configured;
  el('calendar-selection').hidden = registryConfigured;
  el('calendar-registry').hidden = !registryConfigured;
  el('registry-calendars').replaceChildren();
  if (registryConfigured) {
    el('registry-policy').textContent = `Event details are shared with all household members in Family chat. Planning time zone: ${registry.timezone}.`;
    for (const calendar of registry.calendars) {
      const item = document.createElement('li');
      const name = document.createElement('strong'); name.textContent = calendar.name;
      const description = document.createElement('p');
      description.textContent = `${calendar.kind} · ${calendar.owner_name || 'Whole family'} · ${calendar.timezone} · ${calendar.enabled ? 'Enabled' : 'Disabled'} · ${calendar.use_for.join(', ')}. ${calendar.description}`;
      const details = document.createElement('details');
      const summary = document.createElement('summary'); summary.textContent = 'Google Calendar ID';
      const id = document.createElement('code'); id.textContent = calendar.google_calendar_id;
      details.append(summary, id); item.append(name, description, details);
      el('registry-calendars').append(item);
    }
  }
  el('disconnect').textContent = registryConfigured ? 'Delete household snapshot' : 'Delete my snapshot';
  const status = await request('/api/calendar');
  el('calendar-status').textContent = status.connected ? `Calendars: ${(status.calendars || [{name: "Primary calendar"}]).map(c => c.name).join(" + ")} · ${status.timezone} · refreshed ${new Date(status.fetched_at).toLocaleString()}` : (registryConfigured ? 'Household registry is configured. Refresh to load all enabled calendars.' : 'Connect your Google calendar to begin.');
  el('disconnect').disabled = !status.connected;
  el('family-calendar').value = status.family_calendar_id || '';
  el('personal-calendar').value = status.personal_calendar_id || '';
}
el('connect').onclick = async () => {
  clearResults(); el('connect').disabled = true;
  try { const result = await request('/api/calendar/connect', {method: 'POST', ...(registryConfigured ? {} : {body: JSON.stringify({family_calendar_id: el('family-calendar').value.trim() || null, personal_calendar_id: el('personal-calendar').value.trim() || null})})}); location.assign(result.url); }
  catch (e) { el('schedule-notice').textContent = e.message; el('connect').disabled = false; }
};
el('disconnect').onclick = async () => {
  clearResults();
  try { await request('/api/calendar', {method: 'DELETE'}); await load(); }
  catch (e) { el('schedule-notice').textContent = e.message; }
};
el('schedule-form').onsubmit = async event => {
  event.preventDefault(); clearResults();
  try {
    const result = await request('/api/calendar/suggestions', {method: 'POST', body: JSON.stringify({
      start: new Date(el('start').value).toISOString(), end: new Date(el('end').value).toISOString(),
      duration_minutes: Number(el('duration').value), day_start: Number(el('day-start').value), day_end: Number(el('day-end').value)
    })});
    el('schedule-notice').textContent = `${result.notice} ${result.suggestions.length ? '' : 'No matching times found.'}`;
    for (const slot of result.suggestions) {
      const item = document.createElement('li');
      const format = value => new Date(value).toLocaleString(undefined, {timeZone: result.timezone, dateStyle: 'medium', timeStyle: 'short'});
      item.textContent = `${format(slot.start)} – ${format(slot.end)} (${result.timezone})`;
      el('suggestions').append(item);
    }
  } catch (e) { el('schedule-notice').textContent = e.message; }
};
el('local-zone').textContent = `The From/Until fields use your browser time zone: ${Intl.DateTimeFormat().resolvedOptions().timeZone}. Daily hours use your calendar time zone.`;
load().catch(e => { el('schedule-notice').textContent = e.message; });
