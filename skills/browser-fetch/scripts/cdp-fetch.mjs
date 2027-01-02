#!/usr/bin/env node
// Minimal Chrome DevTools Protocol client (Node 22+, global WebSocket, no deps).
// Drives the headed Chrome started by browser-session.sh / agent-gui browser.
//
// Usage:
//   node cdp-fetch.mjs state <port>
//   node cdp-fetch.mjs nav <port> <url>
//   node cdp-fetch.mjs eval <port> <js>
//   node cdp-fetch.mjs click <port> <x> <y>
//   node cdp-fetch.mjs click-selector <port> <css>
//   node cdp-fetch.mjs type <port> <text>
//   node cdp-fetch.mjs press <port> <Enter|Tab|Escape|Backspace>
//   node cdp-fetch.mjs wait <port> <seconds>
//   node cdp-fetch.mjs shot <port> <file.png>
//   node cdp-fetch.mjs save-text <port> <file.txt>
//   node cdp-fetch.mjs fetch-save <port> <url> <file>   (same-origin, in-page)
import fs from "node:fs";

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function connect(port) {
  const targets = await (await fetch(`http://127.0.0.1:${port}/json`)).json();
  const t = targets.find((x) => x.type === "page");
  if (!t) throw new Error(`no page target on CDP :${port}`);
  const ws = new WebSocket(t.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
  let id = 0;
  const pending = new Map();
  ws.onmessage = (m) => {
    const d = JSON.parse(m.data);
    if (d.id && pending.has(d.id)) { pending.get(d.id)(d); pending.delete(d.id); }
  };
  const send = (method, params = {}) =>
    new Promise((resolve, reject) => {
      const myId = ++id;
      pending.set(myId, (d) => d.error ? reject(new Error(d.error.message)) : resolve(d.result ?? {}));
      ws.send(JSON.stringify({ id: myId, method, params }));
    });
  const ev = async (expression) =>
    (await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true }))?.result?.value;
  return { send, ev, close: () => ws.close() };
}

const [cmd, portArg, ...rest] = process.argv.slice(2);
if (!cmd || !portArg) { console.error("usage: cdp-fetch.mjs <state|nav|eval|click|click-selector|type|press|wait|shot|save-text|fetch-save> <port> ..."); process.exit(2); }
const port = Number(portArg);
const c = await connect(port);

try {
  if (cmd === "state") {
    console.log(JSON.stringify(await c.ev(`(() => {
      const iframes = [...document.querySelectorAll('iframe')].map(f => ({src: (f.src||'').slice(0,120), w: f.offsetWidth, h: f.offsetHeight}));
      const body = document.body ? document.body.innerText : '';
      return { url: location.href, title: document.title,
        status: performance.getEntriesByType('navigation')[0]?.responseStatus ?? null,
        webdriver: navigator.webdriver, text_head: body.slice(0, 600),
        iframes, challenge: /recaptcha|hcaptcha|turnstile/i.test(document.documentElement.innerHTML)
          || /verify you are human|complete the security check|just a moment|one more step/i.test(body) };
    })()`), null, 1));
  } else if (cmd === "nav") {
    await c.send("Page.navigate", { url: rest[0] });
    await sleep(3000);
  } else if (cmd === "eval") {
    console.log(JSON.stringify(await c.ev(rest.join(" "))));
  } else if (cmd === "click") {
    const [x, y] = rest.map(Number);
    for (const type of ["mouseMoved", "mousePressed", "mouseReleased"])
      await c.send("Input.dispatchMouseEvent", { type, x, y, button: type === "mouseMoved" ? "none" : "left", clickCount: 1 });
    await sleep(500);
  } else if (cmd === "click-selector") {
    const r = await c.ev(`(() => { const el = document.querySelector(${JSON.stringify(rest[0])});
      if (!el) return null; const b = el.getBoundingClientRect(); return {x: b.x + b.width/2, y: b.y + b.height/2, w: b.width, h: b.height}; })()`);
    if (!r) { console.error("no match for " + rest[0]); process.exit(1); }
    for (const type of ["mouseMoved", "mousePressed", "mouseReleased"])
      await c.send("Input.dispatchMouseEvent", { type, x: r.x, y: r.y, button: type === "mouseMoved" ? "none" : "left", clickCount: 1 });
    await sleep(500);
    console.log(JSON.stringify(r));
  } else if (cmd === "type") {
    for (const ch of rest.join(" ")) {
      const k = { key: ch, code: ch === " " ? "Space" : "Key" + ch.toUpperCase(), windowsVirtualKeyCode: ch === " " ? 32 : ch.toUpperCase().charCodeAt(0) };
      await c.send("Input.dispatchKeyEvent", { type: "keyDown", text: ch, ...k });
      await c.send("Input.dispatchKeyEvent", { type: "keyUp", ...k });
      await sleep(40);
    }
  } else if (cmd === "press") {
    const k = rest[0] || "Enter";
    const codes = { Enter: ["Enter", "Enter", 13], Tab: ["Tab", "Tab", 9], Escape: ["Escape", "Escape", 27], Backspace: ["Backspace", "Backspace", 8] };
    const [key, code, vk] = codes[k] ?? [k, k, 0];
    await c.send("Input.dispatchKeyEvent", { type: "keyDown", key, code, windowsVirtualKeyCode: vk });
    await c.send("Input.dispatchKeyEvent", { type: "keyUp", key, code, windowsVirtualKeyCode: vk });
    await sleep(400);
  } else if (cmd === "wait") {
    await sleep(Number(rest[0] || 2) * 1000);
  } else if (cmd === "shot") {
    const { data } = await c.send("Page.captureScreenshot", { format: "png" });
    fs.writeFileSync(rest[0], Buffer.from(data, "base64"));
    console.log(rest[0]);
  } else if (cmd === "save-text") {
    fs.writeFileSync(rest[0], String(await c.ev("document.body ? document.body.innerText : ''")));
    console.log(rest[0]);
  } else if (cmd === "fetch-save") {
    const b64 = await c.ev(`(async () => {
      const r = await fetch(${JSON.stringify(rest[0])}, { credentials: 'include' });
      if (!r.ok) return 'HTTP_' + r.status;
      const buf = new Uint8Array(await r.arrayBuffer());
      let bin = ''; for (let i = 0; i < buf.length; i += 32768) bin += String.fromCharCode(...buf.subarray(i, i + 32768));
      return btoa(bin); })()`);
    if (typeof b64 !== "string" || b64.startsWith("HTTP_")) { console.error("fetch-save failed: " + b64); process.exit(1); }
    fs.writeFileSync(rest[1], Buffer.from(b64, "base64"));
    console.log(rest[1]);
  } else {
    console.error("unknown command: " + cmd); process.exit(2);
  }
} finally { c.close(); }
