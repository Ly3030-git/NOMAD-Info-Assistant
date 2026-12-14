// Inline line icons use the surrounding theme and need no font or remote requests.
const paths = {
  target:'M21 12a9 9 0 1 1-9-9m5 9a5 5 0 1 1-5-5m0 5 9-9m-1 1V1m0 3h3',
  cup:'M6 4h12v5a6 6 0 0 1-12 0zM6 6H2q0 6 5 6M18 6h4q0 6-5 6M12 15v5m-5 1h10',
  case:'M5 7h14a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2ZM9 7V4h6v3M3 12q9 5 18 0M12 12v3',
  scope:'M10 3h5v10h-5zM8 8H6a6 6 0 0 0 0 12h15M7 16h12M13 16v4',
  like:'M7 10v11H3V10h4Zm0 0 4-7q.8-1.5 2-.6t1 3L13 9h6q3 0 2 4l-1.4 6Q19 21 17 21H7',
  dislike:'M7 14V3H3v11h4Zm0 0 4 7q.8 1.5 2 .6t1-3L13 15h6q3 0 2-4l-1.4-6Q19 3 17 3H7',
  compass:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM16.5 7.5 13.6 13.6 7.5 16.5l2.9-6.1z',
  paper:'M5 20h14a2 2 0 0 0 2-2V8h-4M3 18V4h14v14a2 2 0 0 0 2 2M3 18q0 2 2 2M7 8h6M7 12h6M7 16h3',
  spark:'M10 3c1 6 2 8 8 9-6 1-7 2-8 9-1-7-2-8-8-9 6-1 7-3 8-9ZM19 2v6M16 5h6M19 17v4M17 19h4',
  star:'m12 2 3.1 6.4 7 1-5 4.9 1.1 7-6.2-3.4-6.2 3.4 1.1-7-5-4.9 7-1z',
  library:'M4 4v16M8 4v16M12 7v13M16 4l5 15',
  note:'M11 4H5a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h13a2 2 0 0 0 2-2v-7M18 3a2.12 2.12 0 0 1 3 3l-10 10-4 1 1-4z',
  rss:'M4 4a16 16 0 0 1 16 16M4 10a10 10 0 0 1 10 10M7 18.5a1.5 1.5 0 1 1-3 0 1.5 1.5 0 1 1 3 0Z',
  settings:'M9.4 3 10 1.8h4l1 2.6 2 .9 2.6-.9 2 3.5-1.8 2.2v3.6l1.8 2.2-2 3.5-2.6-.9-2 .9-1 2.6h-4l-1-2.6-2-.9-2.6.9-2-3.5 1.8-2.2v-3.6L2.4 8l2-3.5 2.6.9 2-.9zM15.4 12a3.4 3.4 0 1 1-6.8 0 3.4 3.4 0 1 1 6.8 0Z',
  moon:'M21 13A9 9 0 1 1 11 3a7.5 7.5 0 0 0 10 10Z',
  sun:'M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0ZM12 1v2m0 18v2M1 12h2m18 0h2M4 4l2 2m12 12 2 2M4 20l2-2M18 6l2-2',
  search:'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0ZM16 16l5 5',
  refresh:'M20.5 10a8.5 8.5 0 0 0-14-4.5L3 9m0-5v5h5m-4.5 5a8.5 8.5 0 0 0 14 4.5L21 15m0 5v-5h-5',
  plus:'M5 12h14M12 5v14', x:'M6 6l12 12M18 6 6 18', check:'m4 12 5 5L20 6',
  calendar:'M5 5h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V7q0-2 2-2ZM7 3v4M17 3v4M3 10h18M7 15h2',
  down:'m6 9 6 6 6-6', right:'m9 6 6 6-6 6', arrow:'M4 12h16m-6-6 6 6-6 6',
  sliders:'M3 7h3m4 0h11M3 17h11m4 0h3M10 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0ZM18 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0Z',
  layers:'m12 3 10 5-10 5L2 8zM2 12l10 5 10-5M2 16l10 5 10-5',
  grid:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  clock:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM12 7v5l3 2',
  bookmark:'M5 21V5q0-2 2-2h10q2 0 2 2v16l-7-5z',
  comment:'M21 15q0 3-3 3H9l-6 4V6q0-3 3-3h12q3 0 3 3zM7 8h10m-10 5h6',
  share:'M12 15V2m-5 5 5-5 5 5M6 10H5q-2 0-2 2v7q0 2 2 2h14q2 0 2-2v-7q0-2-2-2h-1',
  trash:'M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7',
  read:'M12 6Q8 3 2 5v14q6-2 10 1 4-3 10-1V5q-6-2-10 1v14',
  link:'M9 15l6-6M9 7l2-2a5.66 5.66 0 0 1 8 8l-2 2M7 9l-2 2a5.66 5.66 0 0 0 8 8l2-2',
  user:'M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0ZM4 21a8 6 0 1 1 16 0',
  download:'M12 3v12m-5-5 5 5 5-5M4 16v3q0 2 2 2h12q2 0 2-2v-3',
  copy:'M10 8h9q2 0 2 2v9q0 2-2 2h-9q-2 0-2-2v-9q0-2 2-2ZM15 5V3H3v12h2',
  globe:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM2 12h20M12 2q-9 10 0 20 9-10 0-20',
  school:'M2 9 12 4l10 5-10 5ZM6 11v6q6 5 12 0v-6m4-2v7',
  info:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM12 11v5m0-9v.3',
  inbox:'M3 13l4-9h10l4 9v7H3ZM3 13h5l1 3h6l1-3h5'
};
function icon(name, size=18) {
  return '<svg aria-hidden="true" width="'+size+'" height="'+size+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="'+paths[name]+'"/></svg>';
}
document.querySelectorAll('[data-icon]').forEach(el=>el.insertAdjacentHTML('afterbegin',icon(el.dataset.icon, el.dataset.size || 18)));
function sourceIcon(id=''){
  const key = id.split('_')[0];
  const glyph = {
    gh: '<svg viewBox="0 0 24 24" width="21" height="21" aria-hidden="true" fill="currentColor"><path d="M12 1a11 11 0 0 0-3.5 21.4c.6.1.8-.2.8-.6v-2c-3 .7-3.8-1.2-3.8-1.2-.5-1.3-1.2-1.6-1.2-1.6-1-.8.1-.8.1-.8 1 .1 1.7 1.2 1.7 1.2 1 1.7 2.5 1.2 3.2.9a2.5 2.5 0 0 1 .8-1.5c-2.5-.3-5-1.2-5-5.6 0-1.2.4-2.2 1.1-3-.1-.3-.5-1.4.1-3 0 0 1-.3 3.2 1a11 11 0 0 1 5.2 0c2.2-1.3 3.2-1 3.2-1 .6 1.6.2 2.7.1 3 .7.8 1.1 1.8 1.1 3 0 4.4-2.6 5.3-5 5.6.4.4.8 1.1.8 2.1v2.9c0 .4.2.7.8.6A11 11 0 0 0 12 1Z"/></svg>',
    arxiv:'<svg width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round"><path d="M4 2l11 16M16 3 5 17"/></svg>',
    nature:'n', ieee:'<b>IEEE</b>', moe:icon('school'), shedu:icon('school'), manual:icon('note'), saved:icon('globe')
  };
  const type=Object.hasOwn(glyph,key)?key:'web';
  return '<span aria-hidden="true" class="source-icon '+type+'">'+(glyph[type]||icon('rss',16))+'</span>';
}
