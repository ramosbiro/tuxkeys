// TuxKeys in the page. Keys, labels and words are exported from the program itself.
const $ = s => document.querySelector(s), board = $('#board'), text = $('#text')
const THEMES = { black: '#000000 #1b1d20 #000000 #ebebeb #999999 #3daee9 #2b2d30', navy: '#0d1c45 #1f3879 #182f68 #f5f7fb #9db0dd #ffcb57 #35518f', plum: '#2e0f22 #4b1c38 #3a142b #fbf3f0 #c79ab1 #ff9270 #6b2f52',
  forest: '#14231a #22392a #1a2d21 #eaf2e6 #93ac97 #a7d46f #35523e', lavender: '#e2dcf2 #faf8ff #d0c6ea #2a2140 #776b96 #7a4fd0 #bcb0dc', paper: '#d9d2c5 #f6f1e6 #c9bfac #2d2a24 #7a7163 #a8452c #b9ae9a' }
const MARKS = { '´': '́', '`': '̀', '^': '̂', '~': '̃', '¨': '̈', 'ˇ': '̌', '¸': '̧', '˚': '̊', '˛': '̨', '˝': '̋' }
const G1 = ['W', 'A', 'S', 'D', 'UP', 'LEFT', 'DOWN', 'RIGHT'], G2 = ['Q', 'E', 'R', 'F', 'SPACE', 'LEFTSHIFT', 'LEFTCTRL', 'TAB', 'ESC', '1', '2', '3', '4', '5']
const EMOJI = [...'😀😂😍🥰😎🤔😭🥳👍🙏👏💪❤🔥🎉🐧☕🍕🎮🚀'], HOLD = ['LEFTSHIFT', 'LEFTCTRL', 'LEFTALT', 'LEFTMETA', 'RIGHTALT']
const ICON = { layout: '<circle cx="12" cy="12" r="9"/><ellipse cx="12" cy="12" rx="4" ry="9"/><path d="M3 12h18"/>', size: '<path d="M3 12h18M7 8l-4 4 4 4M17 8l4 4-4 4"/>', settings: '<path d="M4 6h16M4 12h16M4 18h16"/><circle cx="15" cy="6" r="1.5"/><circle cx="8" cy="12" r="1.5"/><circle cx="14" cy="18" r="1.5"/>',
  hide: '<path d="M3 4h18v9H3zM8 17l4 4 4-4"/>', emoji: '<circle cx="12" cy="12" r="9"/><path d="M8 14q4 4 8 0M9 9v.5M15 9v.5"/>' }
let data, layout, words = [], shape = innerWidth < 820 ? 'phone' : 'whole', mods = new Set(), caps = false, symbols = false, dead = '', typed = '', smiles = true, pt = false, tongue = 'en', tell = t => t

const label = n => layout.k[n] || []
const flags = n => Array.isArray(label(n).at(-1)) ? label(n).at(-1) : []
const texts = n => label(n).filter(x => typeof x === 'string')
function shown(n) {
  const [a = '', b = '', c = '', d = ''] = texts(n), f = flags(n), shift = mods.has('LEFTSHIFT'), alt = mods.has('RIGHTALT')
  if (alt) return shift && d ? [d, f[3]] : [c, f[2]]
  const letter = a.toUpperCase() === b && a !== b
  if (letter) return shift !== caps ? [b, f[1]] : [a, f[0]]
  return shift && b ? [b, f[1]] : [a, f[0]]
}
const el = (tag, cls, html) => { const e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e }
const esc = s => s.replace(/[&<>]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' })[c])

function key([name, weight, kind, legend]) {
  const b = el('button', 'key' + (kind === 'char' ? '' : ' sp')); b.type = 'button'; b.tabIndex = -1; b.dataset.n = name; b.style.setProperty('--w', weight)
  if (kind === 'char') {
    const [main, isDead] = shown(name), [a, top, third] = texts(name), plain = !mods.size, letter = a && a.toUpperCase() === top && a !== top
    const t = plain && !letter && top !== a ? top : '', c = plain && third !== a && third !== top ? third : ''
    b.innerHTML = `<b>${esc(main || '')}</b>` + (t ? `<small class="t">${esc(t)}</small>` : '') + (c ? `<small class="b">${esc(c)}</small>` : '')
    if (isDead) b.classList.add('dead'); if (t || c) b.classList.add('two'); b.setAttribute('aria-label', main || 'space')
  } else if (kind === 'action') { b.innerHTML = `<svg viewBox="0 0 24 24">${ICON[legend]}</svg>`; b.setAttribute('aria-label', legend); if (name === '@hide') b.classList.add('leave') }
  else { b.textContent = legend; if ('←↑↓→❖⌫⇧☰↵'.includes(legend)) b.classList.add('big') }
  const n = name === 'RIGHTSHIFT' ? 'LEFTSHIFT' : name
  if (mods.has(n) || name === 'CAPSLOCK' && caps) b.classList.add('on')
  if (G1.includes(name)) b.classList.add('g1'); else if (G2.includes(n)) b.classList.add('g2')
  return b
}
const row = (keys, fn) => { const r = el('div', 'row' + (fn ? ' fn' : '')); r.append(...keys.map(key)); return r }
function halves(keys, widest) {
  const left = [], right = []; let x = (widest - keys.reduce((s, k) => s + k[1], 0)) / 2
  for (const k of keys) { const mid = widest / 2, end = x + k[1]
    if (x < mid && mid < end && k[0] === 'SPACE') { left.push([k[0], mid - x, k[2], k[3]]); right.push([k[0], end - mid, k[2], k[3]]) } else (x + k[1] / 2 <= mid ? left : right).push(k)
    x = end }
  return [left, right]
}
function bar(full = true) {
  const b = el('div', 'bar'), s = el('div', 'slots'); fill(s); b.append(s)
  if (full) b.append(smile()); return b
}
function smile() { const k = key(['@smile', 100, 'action', 'emoji']); if (smiles) k.classList.add('on'); return k }
function fill(s) {
  const found = suggest(); s.className = 'slots' + (found.length ? ' words' : ''); s.replaceChildren()
  for (const w of found.length ? found : smiles ? EMOJI : []) { const b = el('button'); b.type = 'button'; b.tabIndex = -1; b.textContent = w; b.dataset[found.length ? 'w' : 'e'] = w; s.append(b) }
}
function draw() {
  board.className = shape + ($('#game').ariaPressed === 'true' ? ' game' : ''); board.replaceChildren()
  if (shape === 'whole') board.append(bar(), ...data.whole[layout.std].map((r, i) => row(r, !i)))
  else {
    const rows = symbols ? data.symbols : layout.phone, widest = Math.max(...rows.map(r => r.reduce((s, k) => s + k[1], 0)))
    if (shape === 'phone') board.append(bar(), ...rows.map(r => row(r)))
    else { const a = el('div', 'half'), b = el('div', 'half'), right = el('div', 'bar'); right.style.justifyContent = 'flex-end'; right.append(smile()); a.append(bar(false)); b.append(right)
      for (const r of rows) { const [x, y] = halves(r, widest); a.append(row(x)); b.append(row(y)) } board.append(a, b) }
  }
}
const fold = s => s.toLowerCase().normalize('NFD').replace(/\p{M}/gu, '')
function suggest() {
  if (typed.length < 2 || !words.length || $('#game').ariaPressed === 'true') return []
  const f = fold(typed), hit = words.filter(w => w[0].startsWith(f)); hit.sort((a, b) => (b[0] === f) - (a[0] === f))
  const big = typed[0] !== typed[0].toLowerCase(); return [...new Set(hit.slice(0, 8).map(w => big ? w[1][0].toUpperCase() + w[1].slice(1) : w[1]))].filter(w => w !== typed).slice(0, innerWidth < 820 ? 3 : 4)
}
const refresh = () => { const s = board.querySelector('.slots'); if (s) fill(s); $('#sheet').scrollTop = 1e6 }
const put = s => { text.textContent += s }
const chop = n => { text.textContent = [...text.textContent].slice(0, -n || undefined).join('') }

function strike(name) {
  const base = name === 'RIGHTSHIFT' ? 'LEFTSHIFT' : name
  if (HOLD.includes(base)) { mods.has(base) ? mods.delete(base) : mods.add(base); return draw() }
  if (name === 'CAPSLOCK') { caps = !caps; return draw() }
  if (name === '@smile') { smiles = !smiles; return draw() }
  if (name === '@symbols') { symbols = !symbols; return draw() }
  if (name === '@layout') { const o = $('#layout'); o.selectedIndex = (o.selectedIndex + 1) % o.options.length; return choose(o.value) }
  if (name === '@size') return setShape({ whole: 'split', split: 'phone', phone: 'whole' }[shape])
  if (name === '@hide') return $('.fits').scrollIntoView()
  if (name === '@settings') return $('#themes button:not([aria-pressed=true])').click()
  const chord = [...mods].some(m => m !== 'LEFTSHIFT' && m !== 'RIGHTALT')
  if (name === 'BACKSPACE') { chop(1); typed = typed.slice(0, -1) } else if (name === 'ENTER') { put('\n'); typed = '' } else if (name === 'TAB') { put('    '); typed = '' }
  else if (name === 'SPACE') { put(dead || ' '); dead = ''; typed = '' }
  else if (layout.k[name] && !chord) {
    const [c, isDead] = shown(name)
    if (isDead) dead = c
    else if (c) { const s = (c + (MARKS[dead] || '')).normalize('NFC'); dead = ''; put(s); typed = /\p{L}/u.test(s) ? typed + s : '' }
  } else typed = ''
  if (mods.size) { mods.clear(); draw() }
  refresh()
}
board.addEventListener('pointerdown', e => {
  const b = e.target.closest('button'); if (!b) return; e.preventDefault()
  if (b.dataset.w) { chop([...typed].length); put(b.dataset.w + ' '); typed = ''; return refresh() }
  if (b.dataset.e) { put(b.dataset.e); typed = ''; return refresh() }
  b.classList.add('down'); const up = () => board.querySelectorAll('.down').forEach(k => k.classList.remove('down')); addEventListener('pointerup', up, { once: true }); addEventListener('pointercancel', up, { once: true })
  strike(b.dataset.n)
})
// a real keyboard types here too, through the layout on the screen
const CODE = c => c.startsWith('Key') ? c.slice(3) : c.startsWith('Digit') ? c.slice(5) : { Minus: 'MINUS', Equal: 'EQUAL', BracketLeft: 'LEFTBRACE', BracketRight: 'RIGHTBRACE', Semicolon: 'SEMICOLON', Quote: 'APOSTROPHE', Backquote: 'GRAVE', Backslash: 'BACKSLASH', Comma: 'COMMA', Period: 'DOT', Slash: 'SLASH',
  IntlBackslash: '102ND', IntlRo: 'RO', Space: 'SPACE', Enter: 'ENTER', Backspace: 'BACKSPACE' }[c]
$('#sheet').addEventListener('keydown', e => {
  const n = CODE(e.code); if (!n || e.ctrlKey || e.metaKey) return; e.preventDefault()
  if (e.shiftKey) mods.add('LEFTSHIFT'); strike(n); const k = board.querySelector(`[data-n="${n}"]`); if (k) { k.classList.add('down'); setTimeout(() => k.classList.remove('down'), 110) }
})
async function choose(id) {
  layout = data.layouts.find(l => l.id === id) || data.layouts[1]; $('#layout').value = layout.id; mods.clear(); dead = typed = ''; words = []
  text.dir = 'auto'; draw()
  const r = ['br', 'us', 'es', 'fr', 'de', 'it', 'ru'].includes(layout.id) && await fetch(`words-${layout.id}.txt`)
  if (r && r.ok) words = (await r.text()).split('\n').map(w => [fold(w), w])
}
function setShape(v) { shape = v; symbols = false; for (const b of $('#shape').children) b.ariaPressed = b.dataset.v === v; draw() }
$('#shape').onclick = e => e.target.dataset.v && setShape(e.target.dataset.v)
$('#game').onclick = e => { e.currentTarget.ariaPressed = e.currentTarget.ariaPressed !== 'true'; draw() }
$('#layout').onchange = e => choose(e.target.value)
for (const [name, value] of Object.entries(THEMES)) {
  const c = value.split(' '), b = el('button', '', `<i style="--b:${c[0]};--k:${c[1]};--a:${c[5]}"></i>`); b.type = 'button'; b.ariaLabel = name; b.ariaPressed = name === 'black'
  b.onclick = () => { ['bg', 'key', 'sp', 'tx', 'so', 'ac', 'ln'].forEach((v, i) => board.style.setProperty('--' + v, c[i])); for (const o of $('#themes').children) o.ariaPressed = o === b }
  $('#themes').append(b)
}

const w = (p, e) => pt ? p : tell(e)
const SYSTEMS = [['Debian, Ubuntu, Mint', 'sudo apt install ./tuxkeys_*_all.deb'], ['Fedora', 'sudo dnf install ./tuxkeys-*.noarch.rpm'], ['Bazzite', 'sudo rpm-ostree install ./tuxkeys-*.noarch.rpm', 'Restart afterwards.', 'Reinicie depois.'],
  ['openSUSE', 'sudo zypper install --allow-unsigned-rpm ./tuxkeys-*.noarch.rpm'], ['Arch, CachyOS', 'curl -LO https://raw.githubusercontent.com/ramosbiro/tuxkeys/main/packaging/PKGBUILD && makepkg -si'],
  ['Home folder only', 'git clone https://github.com/ramosbiro/tuxkeys && cd tuxkeys && make install-user', 'For read-only systems such as SteamOS. Nothing outside your folder changes.', 'Para sistemas protegidos, como o SteamOS. Nada fora da sua pasta muda.', 'Só na sua pasta']]
let system = 0
function install(i) {
  system = i; const [, cmd, en, br] = SYSTEMS[i]; $('#cmd').textContent = cmd
  const needs = i < 4; $('#note').innerHTML = (needs ? w('Antes, baixe o pacote na <a href="https://github.com/ramosbiro/tuxkeys/releases/latest">versão mais recente</a> e abra o terminal nessa pasta. ', 'First download the package from the <a href="https://github.com/ramosbiro/tuxkeys/releases/latest">latest release</a> and open a terminal in that folder. ') : '') + (en ? w(br, en) : '')
  $('#tabs').replaceChildren(...SYSTEMS.map((s, j) => { const b = el('button'); b.type = 'button'; b.role = 'tab'; b.ariaSelected = j === i; b.textContent = s[4] ? w(s[4], s[0]) : s[0]; b.onclick = () => install(j); return b }))
}
$('#copy').onclick = async e => { const b = e.currentTarget, old = b.textContent; try { await navigator.clipboard.writeText($('#cmd').textContent); b.textContent = w('Copiado', 'Copied') } catch { getSelection().selectAllChildren($('#cmd')) } setTimeout(() => b.textContent = old, 1500) }

function speak(portuguese) {
  pt = portuguese; document.documentElement.lang = pt ? 'pt-BR' : 'en'; const b = $('.lang'); if (b) { b.textContent = pt ? 'EN' : 'PT'; b.ariaLabel = pt ? 'English' : 'Português' }
  document.title = w('TuxKeys: o teclado completo na tela do Linux', 'TuxKeys: a full on-screen keyboard for Linux')
  for (const e of document.querySelectorAll('[data-pt]')) { e.dataset.en ??= e.innerHTML; e.innerHTML = pt ? e.dataset.pt : e.dataset.en }
  install(system)
}
$('.lang').onclick = () => { speak(!pt); tongue = pt ? 'pt' : 'en'; history.replaceState(null, '', pt ? '?lang=pt' : '?lang=en') }
const asked = new URLSearchParams(location.search)
speak(asked.get('lang') ? asked.get('lang').startsWith('pt') : navigator.language.startsWith('pt')); tongue = pt ? 'pt' : asked.get('lang') || navigator.language.slice(0, 2)
const own = () => asked.get('layout') || { pt: 'br', es: 'es', fr: 'fr', de: 'de', it: 'it', ru: 'ru', pl: 'pl', tr: 'tr', uk: 'ua', el: 'gr', ar: 'ara', hi: 'in', ja: 'jp', ko: 'kr' }[tongue] || 'us'
// the other languages, with the flags; without them the button above goes on. The layout of the keyboard goes with the language
import('/idiomas/vida.js?v=2').then(m => m.page($('.lang'), new URL('textos.js?v=1', document.baseURI).href, (k, say) => { const before = own(); tongue = k; tell = say; speak(k === 'pt'); if (data && own() !== before) choose(own()) },
  { cards: '.trio figure, .pair, .play > *, .made dl > div, .gift', leads: '.fits > h2, .install > h2, .made > h2' })).catch(() => {})
fetch('layouts.json').then(r => r.json()).then(d => {
  data = d; $('#layout').append(...d.layouts.map(l => new Option(l.name, l.id))); layout = d.layouts[0]; setShape(shape)
  choose(own())
})
