// The bathroom: draws both Romans, moves them every frame, and makes the noises.
// index.html only says who is seated and what each of them is doing.

// Some browsers block storage. The game still works then, it just forgets.
const store = {
  get(key) { try { return localStorage.getItem(key); } catch { return null; } },
  set(key, value) { try { localStorage.setItem(key, value); } catch {} },
};

const Scene = (() => {
  const SKINS = ["#f0c9a4", "#d9a273", "#a86f47", "#734628"];
  const TRIMS = ["#8e2a5b", "#2f6f73", "#c2571a", "#4a5a9a", "#5c7a2e"];
  const HAIRS = ["#2b1a12", "#6b3f1d", "#8d8478", "#b5651d"];
  const MOUTHS = {
    calm: "M-7 11 Q0 14 7 11", strain: "M-9 9 H9 V15 H-9Z M-3 9 V15 M3 9 V15", happy: "M-10 8 Q0 22 10 8Z",
    sad: "M-8 15 Q0 7 8 15", oh: "M-4 12 a4 5 0 1 0 8 0 a4 5 0 1 0 -8 0",
  };
  const SEAT = [115, 285], SEAT_Y = 215;
  const calm = matchMedia("(prefers-reduced-motion: reduce)");
  let svg, stick, water, romans = [], stickPos = { x: 200, y: 150 }, pos = 0, last = 0;

  const hash = text => [...text].reduce((h, c) => (h * 31 + c.codePointAt()) >>> 0, 7);
  const hole = x => `<path d="M${x - 9} 236 a9 9 0 1 1 18 0 l-3 26 h-12z" fill="#3a2a22"/>`;
  const lamp = x => `<circle class="glow" cx="${x}" cy="92" r="46" fill="url(#glow)"/>
    <path d="M${x} 44 V84" stroke="#3a2a22" stroke-width="2"/>
    <path d="M${x - 15} 88 q15 16 30 0 l5 -5 h-40z" fill="#b8792f" stroke="#3a2a22" stroke-width="2"/>
    <path class="flame" d="M${x + 14} 84 q-6 -9 1 -17 q7 9 2 17z" fill="#ffd25e"/>`;

  function room() {
    const tiles = Array.from({ length: 21 }, (_, i) => `<path d="M${i * 20 - 10} 356 l10 -8 l10 8 l-10 8z" fill="#3a2a22"/>`).join("");
    const meander = Array.from({ length: 17 }, (_, i) => `<path d="M${i * 24} 188 v-10 h16 v6 h-8" />`).join("");
    return `
    <defs>
      <radialGradient id="glow"><stop offset="0" stop-color="#ffd98a" stop-opacity=".75"/><stop offset="1" stop-color="#ffd98a" stop-opacity="0"/></radialGradient>
      <linearGradient id="marble" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f6efe0"/><stop offset="1" stop-color="#d3c6ae"/></linearGradient>
    </defs>
    <rect width="400" height="370" fill="#93301f"/>
    <rect width="400" height="46" fill="#d9a441"/><rect y="43" width="400" height="4" fill="#3a2a22"/>
    <g fill="none" stroke="#d9a441" stroke-width="2"><rect x="12" y="58" width="120" height="106"/><rect x="144" y="58" width="112" height="106"/><rect x="268" y="58" width="120" height="106"/></g>
    <rect y="170" width="400" height="50" fill="#2e1d18"/><g fill="none" stroke="#d9a441" stroke-width="2">${meander}</g>
    <g class="sage">
      <circle cx="200" cy="90" r="27" fill="#e9c98d" stroke="#3a2a22" stroke-width="2"/>
      <path d="M180 108 q20 -14 40 0 q-8 9 -20 9 t-20 -9" fill="#f3ead7"/>
      <circle cx="200" cy="85" r="12" fill="#c98f5e"/><path d="M188 87 q2 24 12 24 t12 -24 q-12 8 -24 0" fill="#efe6d6"/>
      <path d="M187 82 q3 -13 13 -13 t13 13 q-13 -8 -26 0" fill="#efe6d6"/><circle cx="196" cy="84" r="1.6"/><circle cx="204" cy="84" r="1.6"/>
    </g>
    ${lamp(30)}${lamp(370)}
    <rect y="214" width="400" height="14" fill="#fbf6ea" stroke="#3a2a22" stroke-width="2"/>
    <rect y="228" width="400" height="74" fill="url(#marble)" stroke="#3a2a22" stroke-width="2"/>
    <path d="M60 230 q14 30 -4 70 M232 230 q-16 26 4 70 M345 230 q12 34 -6 70" fill="none" stroke="#bfb196" stroke-width="2"/>
    ${hole(28)}${hole(115)}${hole(200)}${hole(285)}${hole(372)}
    <rect y="302" width="400" height="68" fill="#cdbd9f"/>
    <rect y="318" width="400" height="22" fill="#24565c" stroke="#3a2a22" stroke-width="2"/>
    <g class="water" fill="none" stroke="#7fd0cf" stroke-width="3" stroke-linecap="round"><path d="M-80 325 h560" stroke-dasharray="26 34"/><path d="M-80 333 h560" stroke-dasharray="14 46"/></g>
    ${tiles}
    <g class="rat"><path d="M0 0 q-16 -4 -24 4" fill="none" stroke="#b98a83" stroke-width="2"/><path d="M0 4 q2 -12 14 -11 q9 1 13 9 l-4 3 h-22z" fill="#5a4a44"/><circle cx="17" cy="-6" r="3.5" fill="#7a645c"/><circle cx="22" cy="-1" r="1.2"/></g>`;
  }

  function body(i) {
    return `
    <g class="legs" stroke="#3a2a22" stroke-width="2"><rect data-skin x="-37" y="30" width="15" height="54" rx="6"/><rect data-skin x="22" y="30" width="15" height="54" rx="6"/>
      <path d="M-39 82 h19 v8 h-24z M20 82 h19 l5 8 h-24z" fill="#7a4a24"/></g>
    <g data-lean>
      <path d="M-29 8 L-25 -60 Q0 -74 25 -60 L29 8Z" fill="#f7f1e3" stroke="#3a2a22" stroke-width="2.5"/>
      <path data-trim d="M-25 -60 L-13 -65 L29 -4 L29 8 L20 8Z" stroke="#3a2a22" stroke-width="1.5"/>
      <path d="M-14 -4 Q-10 -30 -18 -48 M4 6 Q4 -12 -4 -26" fill="none" stroke="#cfc3aa" stroke-width="2"/>
      <g data-head transform="translate(0 -88)">
        <path data-bun d="M-10 -24 a10 9 0 1 1 20 0z" stroke="#3a2a22" stroke-width="2"/>
        <circle data-skin cx="-23" cy="2" r="5" stroke="#3a2a22" stroke-width="2"/><circle data-skin cx="23" cy="2" r="5" stroke="#3a2a22" stroke-width="2"/>
        <circle data-skin r="23" stroke="#3a2a22" stroke-width="2.5"/>
        <path data-beard d="M-22 4 Q-20 32 0 33 Q20 32 22 4 Q12 10 0 6 Q-12 10 -22 4Z" stroke="#3a2a22" stroke-width="2"/>
        <circle data-red r="22" fill="#e0301e" opacity="0"/>
        <path data-hair d="M-23 -2 Q-26 -26 0 -26 Q26 -26 23 -2 Q16 -14 0 -13 Q-16 -14 -23 -2Z" stroke="#3a2a22" stroke-width="2"/>
        <path data-wreath d="M-23 -9 Q0 -22 23 -9" fill="none" stroke="#5c8a3a" stroke-width="6" stroke-dasharray="7 3"/>
        <g data-eyes><ellipse cx="-8" cy="-2" rx="5" ry="5.5" fill="#fff" stroke="#3a2a22" stroke-width="1.5"/><ellipse cx="8" cy="-2" rx="5" ry="5.5" fill="#fff" stroke="#3a2a22" stroke-width="1.5"/><g data-pupils><circle cx="-8" cy="-2" r="2.2"/><circle cx="8" cy="-2" r="2.2"/></g></g>
        <path data-brows fill="none" stroke="#3a2a22" stroke-width="3" stroke-linecap="round"/>
        <path data-mouth fill="#7c2018" stroke="#3a2a22" stroke-width="2" stroke-linejoin="round"/>
        <g data-sweat class="sweat" fill="#8fdcf0" stroke="#2f7f95"><path d="M-30 -14 q-6 9 0 11 q6 -2 0 -11"/><path d="M31 -20 q-6 9 0 11 q6 -2 0 -11"/></g>
        <g data-stars class="stars" fill="#ffd25e" stroke="#3a2a22"><path d="M-18 -36 l3 6 6 1 -5 4 1 6 -5 -3 -6 3 2 -6 -5 -4 6 -1z"/><path d="M16 -40 l3 6 6 1 -5 4 1 6 -5 -3 -6 3 2 -6 -5 -4 6 -1z"/></g>
      </g>
    </g>
    <path d="M-30 -4 Q0 -14 30 -4 Q48 6 47 34 Q45 48 30 48 Q16 48 12 36 Q0 28 -12 36 Q-16 48 -30 48 Q-45 48 -47 34 Q-48 6 -30 -4Z" fill="#fbf6ea" stroke="#3a2a22" stroke-width="2.5"/>
    <path data-trim d="M-46 38 Q-44 47 -30 47 Q-17 47 -13 37 L-15 33 Q-20 41 -30 41 Q-41 41 -46 34Z M46 38 Q44 47 30 47 Q17 47 13 37 L15 33 Q20 41 30 41 Q41 41 46 34Z"/>`;
  }

  class Roman {
    constructor(i, layer, arms) {
      this.i = i; this.side = i ? 1 : -1;
      this.g = layer.appendChild(document.createElementNS(svg.namespaceURI, "g"));
      this.g.innerHTML = body(i);
      this.arms = arms.appendChild(document.createElementNS(svg.namespaceURI, "g"));
      this.arms.innerHTML = [0, 1].map(() => `<path data-out fill="none" stroke="#3a2a22" stroke-width="15" stroke-linecap="round"/><path data-in fill="none" stroke-width="10.5" stroke-linecap="round"/>`).join("");
      this.at = name => this.g.querySelector(`[data-${name}]`);
      this.parts = Object.fromEntries(["lean", "head", "red", "pupils", "eyes", "brows", "mouth", "sweat", "stars"].map(n => [n, this.at(n)]));
      this.outs = this.arms.querySelectorAll("[data-out]"); this.ins = this.arms.querySelectorAll("[data-in]");
      this.x = SEAT[i] + this.side * 260; // off stage
      this.lean = 0; this.red = 0; this.bob = 0; this.hands = [[this.x - 20, 205], [this.x + 20, 205]];
      this.doing = { mode: "away" }; this.clapUntil = this.flinchUntil = 0; this.blinkAt = 1;
    }
    dress(name) {
      const h = hash(name), fill = (sel, color) => [this.g, this.arms].forEach(g => g.querySelectorAll(sel).forEach(el => el.setAttribute("fill", color)));
      const hair = HAIRS[(h >>> 5) % 4], bun = (h >>> 8) % 3 === 0;
      fill("[data-skin]", SKINS[h % 4]);
      this.ins.forEach(el => el.setAttribute("stroke", SKINS[h % 4]));
      fill("[data-trim]", TRIMS[(h >>> 2) % 5]);
      fill("[data-hair],[data-beard],[data-bun]", hair);
      this.at("bun").style.display = bun ? "" : "none";
      this.at("beard").style.display = !bun && h & 1024 ? "" : "none";
      this.at("wreath").style.display = h & 2048 ? "" : "none";
    }
    frame(t, dt) {
      const d = this.doing, s = this.side, home = SEAT[this.i], wob = calm.matches ? 0 : 1;
      let lean = Math.sin(t * 1.3 + this.i * 2) * 1.5 * wob, red = 0, bob = 0, mouth = "calm", brows = 0, look = -s * 1.5, down = false;
      let hands = [[home - 22, 214], [home + 22, 214]];
      if (d.mode === "push") {
        red = d.effort; bob = Math.sin(t * 24) * 2 * d.effort * wob; lean = 0; mouth = d.effort > .1 ? "strain" : "calm"; brows = 1; look = 0;
        hands = [[home - 38, 218], [home + 38, 218]];
      } else if (d.mode === "duel") {
        lean = s * d.pull * 20; red = Math.max(0, 1 - d.energy) * .9; mouth = d.pull > .15 ? "strain" : "calm"; brows = d.pull > .15 ? 1 : 0;
        bob = Math.sin(t * 30) * 1.5 * (d.pull > .75) * wob;
        hands = [[stickPos.x + s * 56, stickPos.y], [stickPos.x + s * 38, stickPos.y]];
        if (d.down) { down = true; lean = s * 66; mouth = "oh"; brows = -1; hands = [[home + s * 70, 105 + Math.sin(t * 14) * 9 * wob], [home + s * 20, 110 - Math.sin(t * 14) * 9 * wob]]; }
      } else if (d.mode === "win") {
        mouth = "happy"; bob = -Math.abs(Math.sin(t * 7)) * 7 * wob; lean = Math.sin(t * 7) * 5 * wob; brows = -1;
        hands = [[home - 34, 78 + bob], [home + 34, 78 + bob]];
      } else if (d.mode === "lose") { mouth = "sad"; brows = -1; lean = s * 5; look = s * 2; bob = 7; }
      if (t < this.flinchUntil) { lean = s * 14; mouth = "oh"; brows = -1; }
      if (t < this.clapUntil) { const gap = 6 + Math.abs(Math.sin(t * 16)) * 20; mouth = "happy"; hands = [[home - gap, 172], [home + gap, 172]]; }

      const k = calm.matches ? 1 : 1 - Math.exp(-dt * 13), move = (a, b, f = k) => a + (b - a) * f;
      this.x = move(this.x, d.mode === "away" ? home + s * 260 : home, calm.matches ? 1 : 1 - Math.exp(-dt * 4));
      this.lean = move(this.lean, lean); this.red = move(this.red, red); this.bob = move(this.bob, bob);
      const p = this.parts, shift = this.x - home;
      this.g.setAttribute("transform", `translate(${this.x} ${SEAT_Y})`);
      p.lean.setAttribute("transform", `rotate(${this.lean})`);
      p.head.setAttribute("transform", `translate(0 ${-88 + this.bob})`);
      p.red.setAttribute("opacity", this.red * .6);
      p.pupils.setAttribute("transform", `translate(${look} 0)`);
      p.mouth.setAttribute("d", MOUTHS[mouth]);
      p.brows.setAttribute("d", brows > 0 ? "M-15 -13 L-4 -9 M15 -13 L4 -9" : brows < 0 ? "M-14 -11 L-5 -15 M14 -11 L5 -15" : "M-14 -12 H-4 M14 -12 H4");
      p.sweat.style.display = this.red > .35 ? "" : "none";
      p.stars.style.display = down ? "" : "none";
      if (t > this.blinkAt + .12) this.blinkAt = t + 2 + Math.random() * 3;
      p.eyes.setAttribute("transform", t > this.blinkAt ? "translate(0 -2) scale(1 .1)" : "");
      const a = this.lean * Math.PI / 180;
      hands.forEach((hand, n) => {
        const h = this.hands[n]; h[0] = move(h[0], hand[0] + shift); h[1] = move(h[1], hand[1]);
        // on a stick both hands reach the same way, so the arm nearest to it goes first
        const lx = d.mode === "duel" ? (n ? -s : s) * 20 : (n ? 20 : -20), ly = -52;
        const x = this.x + lx * Math.cos(a) - ly * Math.sin(a), y = SEAT_Y + lx * Math.sin(a) + ly * Math.cos(a);
        const path = `M${x} ${y} Q${(x + h[0]) / 2 + (lx > 0 ? 8 : -8)} ${(y + h[1]) / 2 + 14} ${h[0]} ${h[1]}`;
        this.outs[n].setAttribute("d", path); this.ins[n].setAttribute("d", path);
      });
    }
  }

  function frame(ms) {
    const t = ms / 1000, dt = Math.min(.1, t - last); last = t;
    const holder = romans.find(r => r.doing.sponge), duel = romans.some(r => r.doing.mode === "duel");
    const to = holder ? { x: SEAT[holder.i], y: 74 } : { x: 200 - pos * 62, y: 152 }, k = 1 - Math.exp(-dt * 13);
    stickPos.x += (to.x - stickPos.x) * k; stickPos.y += (to.y - stickPos.y) * k;
    stick.style.display = duel || holder ? "" : "none";
    stick.setAttribute("transform", `translate(${stickPos.x} ${stickPos.y})`);
    romans.forEach(r => r.frame(t, dt));
    requestAnimationFrame(frame);
  }

  // --- sound, made on the spot so there is nothing to download ---
  let audio, muted = store.get("muted") === "yes";
  addEventListener("pointerdown", () => { audio ??= new AudioContext(); audio.resume(); });
  function tone(from, to, length, { type = "sine", volume = .25, delay = 0 } = {}) {
    const o = audio.createOscillator(), g = audio.createGain(), t = audio.currentTime + delay;
    o.type = type; o.frequency.setValueAtTime(from, t); o.frequency.exponentialRampToValueAtTime(to, t + length);
    g.gain.setValueAtTime(volume, t); g.gain.exponentialRampToValueAtTime(.001, t + length);
    o.connect(g).connect(audio.destination); o.start(t); o.stop(t + length);
  }
  function noise(length, pitch, { volume = .3, delay = 0 } = {}) {
    const b = audio.createBuffer(1, audio.sampleRate * length, audio.sampleRate), data = b.getChannelData(0);
    for (let i = 0; i < data.length; i++) data[i] = (Math.random() * 2 - 1) * (1 - i / data.length) ** 2;
    const s = audio.createBufferSource(), f = audio.createBiquadFilter(), g = audio.createGain();
    s.buffer = b; f.type = "bandpass"; f.frequency.value = pitch; g.gain.value = volume;
    s.connect(f).connect(g).connect(audio.destination); s.start(audio.currentTime + delay);
  }
  const SOUNDS = {
    plop: () => { tone(420, 90, .16, { volume: .4 }); noise(.25, 900, { delay: .1 }); },
    applause: () => { for (let i = 0; i < 12; i++) noise(.06, 1600, { delay: i * .09 + Math.random() * .03 }); },
    courtesy: () => { noise(2, 700, { volume: .5 }); noise(1.6, 300, { volume: .5, delay: .2 }); },
    arrive: () => { tone(140, 260, .5, { type: "sawtooth", volume: .05 }); noise(.12, 200, { volume: .6, delay: .55 }); },
    fall: () => { tone(500, 70, .35, { type: "triangle" }); noise(.2, 160, { volume: .9, delay: .3 }); },
    grunt: () => tone(120, 75, .3, { type: "sawtooth", volume: .12 }),
    win: () => [392, 523, 659, 784].forEach((f, i) => tone(f, f, .25, { type: "square", volume: .08, delay: i * .12 })),
    lose: () => tone(300, 90, .7, { type: "sawtooth", volume: .08 }),
  };
  const sound = name => { if (audio?.state === "running" && !muted) SOUNDS[name](); };

  return {
    start(el) {
      el.innerHTML = `<svg viewBox="0 0 400 370" aria-hidden="true">${room()}<g class="bodies"></g>
        <g class="stick"><rect x="-68" y="-4" width="136" height="8" rx="4" fill="#9a6a35" stroke="#3a2a22" stroke-width="2"/><path d="M-17 -10 q5 -9 13 -5 q9 -6 15 1 q9 3 5 12 q4 10 -7 11 q-8 7 -15 1 q-11 2 -11 -8 q-6 -6 0 -12z" fill="#e8c65a" stroke="#3a2a22" stroke-width="2.5"/><g fill="#b8923a"><circle cx="-7" cy="-4" r="2"/><circle cx="4" cy="3" r="2.4"/><circle cx="6" cy="-6" r="1.6"/><circle cx="-5" cy="5" r="1.5"/></g></g>
        <g class="arms"></g><g class="drops"></g></svg>`;
      svg = el.firstElementChild; stick = svg.querySelector(".stick"); water = svg.querySelector(".water");
      romans = [0, 1].map(i => new Roman(i, svg.querySelector(".bodies"), svg.querySelector(".arms")));
      requestAnimationFrame(frame);
    },
    // names: [mine, theirs], null for an empty seat
    seat(names) {
      names.forEach((name, i) => {
        const r = romans[i];
        if (name && name !== r.name) { r.dress(name); r.doing = { mode: "idle" }; if (i) sound("arrive"); }
        if (!name) r.doing = { mode: "away" };
        r.name = name;
      });
      svg.classList.toggle("alone", !!names[0] && !names[1]);
    },
    do(i, doing) {
      if (doing.down && !romans[i].doing.down) sound("fall");
      romans[i].doing = doing;
    },
    sponge(value) { pos = value; },
    react(i, kind) {
      const now = performance.now() / 1000;
      sound(kind);
      if (kind === "applause") romans[i].clapUntil = now + 1.3;
      if (kind === "plop") {
        romans[1 - i].flinchUntil = now + .8;
        const drops = svg.querySelector(".drops");
        drops.innerHTML = `<g transform="translate(${SEAT[i]} 326)" fill="#a9ecea" stroke="#2f7f95">${[-26, -12, 0, 13, 27].map(x => `<circle class="drop" style="--x:${x}px" r="5"/>`).join("")}</g>`;
      }
      if (kind === "courtesy") { water.classList.remove("rush"); void water.getBoundingClientRect(); water.classList.add("rush"); }
    },
    sound,
    get muted() { return muted; },
    set muted(value) { muted = value; store.set("muted", value ? "yes" : "no"); },
  };
})();
