const fs = require("fs");
const path = require("path");

const APP = process.env.APP_URL || "http://127.0.0.1:5174";
const STORE = path.join(__dirname, "") + path.sep;
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

async function connect() {
  const tabs = await (await fetch("http://127.0.0.1:9333/json/list")).json();
  const ws = new WebSocket(tabs.find((t) => t.type === "page").webSocketDebuggerUrl);
  await new Promise((r) => (ws.onopen = r));
  let id = 0;
  const pending = {};
  const problems = [];
  ws.onmessage = (e) => {
    const m = JSON.parse(e.data);
    if (m.id && pending[m.id]) {
      pending[m.id](m);
      delete pending[m.id];
    }
    if (m.method === "Runtime.exceptionThrown") problems.push("JS EXCEPTION " + (m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text).split("\n")[0]);
    if (m.method === "Runtime.consoleAPICalled" && m.params.type === "error") problems.push("CONSOLE " + m.params.args.map((a) => a.value || a.description).join(" ").slice(0, 300));
    if (m.method === "Network.responseReceived" && m.params.response.url.includes("/api/") && m.params.response.status >= 400)
      problems.push(`HTTP ${m.params.response.status} ${m.params.response.url.replace(APP, "")}`);
  };
  const send = (method, params = {}) => new Promise((r) => { const i = ++id; pending[i] = r; ws.send(JSON.stringify({ id: i, method, params })); });
  const ev = async (expr) => {
    const r = await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true });
    return r.result?.result?.value ?? r.result?.exceptionDetails?.exception?.description;
  };
  await send("Runtime.enable");
  await send("Page.enable");
  await send("Network.enable");
  await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false });

  const visible = `(el)=>el.offsetParent!==null && !el.closest('[aria-hidden=true]')`;
  const page = {
    problems,
    ev,
    send,
    async login(username) {
      await send("Page.navigate", { url: APP + "/login" });
      await wait(1200);
      await ev(`fetch('/api/v1/auth/login/',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:'${username}',password:'demo1234'})}).then(r=>r.json()).then(d=>localStorage.setItem('course-adaptation-token',d.token))`);
    },
    async go(path, ms = 2000) {
      await send("Page.navigate", { url: APP + path });
      await wait(ms);
    },
    async click(text, ms = 900) {
      const r = await ev(`(()=>{const vis=${visible}; const els=[...document.querySelectorAll('button,a,[role=tab]')].filter(vis); const el=els.reverse().find(b=>b.textContent.trim()===${JSON.stringify(text)})||els.find(b=>b.textContent.trim().startsWith(${JSON.stringify(text)})); if(!el) return 'MISSING: '+els.map(b=>b.textContent.trim()).filter(Boolean).slice(0,40).join(' | '); if(el.disabled) return 'DISABLED'; el.click(); return 'ok'})()`);
      await wait(ms);
      return r;
    },
    async buttons() {
      return ev(`(()=>{const vis=${visible}; return [...document.querySelectorAll('button')].filter(vis).map(b=>b.textContent.trim()+(b.disabled?' (disabled)':'')).filter(Boolean)})()`);
    },
    async fill(label, value) {
      return ev(`(()=>{const span=[...document.querySelectorAll('label > span')].reverse().find(s=>s.textContent.trim()===${JSON.stringify(label)} && s.offsetParent!==null); if(!span) return 'NO FIELD ${label}'; const el=span.parentElement.querySelector('input,textarea,select'); const v=${JSON.stringify(value)};
        if(el.tagName==='SELECT'){const opt=[...el.options].find(o=>o.value===v||o.text.includes(v)); if(!opt) return 'NO OPTION '+v+' in '+[...el.options].map(o=>o.text).join('|'); Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,'value').set.call(el,opt.value); el.dispatchEvent(new Event('change',{bubbles:true})); return 'ok '+opt.text}
        const proto=el.tagName==='TEXTAREA'?HTMLTextAreaElement.prototype:HTMLInputElement.prototype; Object.getOwnPropertyDescriptor(proto,'value').set.call(el,v); el.dispatchEvent(new Event('input',{bubbles:true})); return 'ok'})()`);
    },
    async fillAria(label, value) {
      return ev(`(()=>{const el=[...document.querySelectorAll('[aria-label="${label}"]')].reverse().find(e=>e.offsetParent!==null); if(!el) return 'NO ARIA ${label}'; const v=${JSON.stringify(value)};
        if(el.tagName==='SELECT'){const opt=[...el.options].find(o=>o.value===v||o.text.includes(v)); Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,'value').set.call(el,opt.value); el.dispatchEvent(new Event('change',{bubbles:true})); return 'ok '+opt.text}
        const proto=el.tagName==='TEXTAREA'?HTMLTextAreaElement.prototype:HTMLInputElement.prototype; Object.getOwnPropertyDescriptor(proto,'value').set.call(el,v); el.dispatchEvent(new Event('input',{bubbles:true})); return 'ok'})()`);
    },
    async check(text) {
      return ev(`(()=>{const l=[...document.querySelectorAll('label')].find(l=>l.textContent.includes(${JSON.stringify(text)}) && l.querySelector('input[type=checkbox]')); if(!l) return 'NO CHECKBOX'; const c=l.querySelector('input'); if(c.disabled) return 'DISABLED'; c.click(); return 'ok'})()`);
    },
    async upload(ariaLabel, file) {
      const doc = await send("DOM.getDocument", { depth: -1 });
      const q = await send("DOM.querySelectorAll", { nodeId: doc.result.root.nodeId, selector: `input[type=file][aria-label="${ariaLabel}"]` });
      const ids = q.result.nodeIds;
      if (!ids.length) return "NO FILE INPUT";
      await send("DOM.setFileInputFiles", { nodeId: ids[ids.length - 1], files: [STORE + file] });
      await wait(300);
      return "ok";
    },
    async text() {
      return ev(`document.body.innerText`);
    },
    async has(text) {
      return ev(`document.body.innerText.includes(${JSON.stringify(text)})`);
    },
    async url() {
      return ev(`location.pathname`);
    },
    async shot(name) {
      const r = await send("Page.captureScreenshot", { format: "png" });
      fs.writeFileSync(STORE + "screens/" + name, Buffer.from(r.result.data, "base64"));
    },
    flush(tag) {
      const out = problems.splice(0);
      console.log(`[${tag}] problems: ${out.length ? "\n  " + out.join("\n  ") : "none"}`);
    },
    close: () => ws.close(),
  };
  return page;
}

module.exports = { connect, wait };
