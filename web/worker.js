// دف on Cloudflare: the page and the songs are files; one small object remembers the password, who may listen, and what was changed by hand
import { DurableObject } from "cloudflare:workers";
import { scryptSync, randomBytes, createHmac, timingSafeEqual } from "node:crypto";
import login from "./login.html";

const DAYS = 90, same = (a, b) => { a = Buffer.from(String(a)); b = Buffer.from(String(b)); return a.length == b.length && timingSafeEqual(a, b) };
const json = (o, status = 200, more = {}) => new Response(JSON.stringify(o), { status, headers: { "Content-Type": "application/json", "Cache-Control": "no-store", ...more } });
const fail = (error, status = 400) => json({ error }, status), num = x => typeof x == "number" && isFinite(x);

export class Site extends DurableObject {
  constructor(ctx, env) { super(ctx, env); this.tries = [] }
  async who(cookie) {  // "owner", "guest" or nothing
    // a forgotten password: the reset button on GitHub publishes the site with a new RESET, and that forgets it once
    if (this.env.RESET && await this.ctx.storage.get("reset") !== this.env.RESET) { await this.ctx.storage.delete("auth"); await this.ctx.storage.put("reset", this.env.RESET) }
    const c = await this.ctx.storage.get("auth"); if (!c) return { set: false };
    const [role, exp, sig] = cookie.split("."); const ok = (role == "owner" || role == "guest") && +exp > Date.now() / 1000 && same(sig || "", this.sign(c, role, exp));
    return { set: true, role: ok ? role : null };
  }
  sign(c, role, exp) { return createHmac("sha256", c.key).update(`${role}.${exp}.${role == "guest" ? c.share : ""}`).digest("hex") }
  ticket(c, role) { const exp = Math.floor(Date.now() / 1000) + DAYS * 86400; return `${role}.${exp}.${this.sign(c, role, exp)}` }
  async fresh(pw, old) { const salt = randomBytes(16).toString("hex"), c = { salt, hash: this.hash(pw, salt), key: randomBytes(32).toString("hex"), share: old?.share || randomBytes(12).toString("hex") }; await this.ctx.storage.put("auth", c); return c }
  hash(pw, salt) { return scryptSync(pw, Buffer.from(salt, "hex"), 32, { N: 16384, r: 8, p: 1 }).toString("hex") }
  check(c, pw) {
    const now = Date.now(); this.tries = this.tries.filter(t => t > now - 6e5); if (this.tries.length >= 10) return { error: "محاولات كتير غلط. استنى 10 دقايق", status: 429 };
    if (!same(this.hash(pw, c.salt), c.hash)) { this.tries.push(now); return { error: "كلمة السر غلط", status: 403 } }
  }
  async enter(pw) {
    let c = await this.ctx.storage.get("auth");
    if (!c) { if (pw.length < 8) return { error: "اختار كلمة سر من 8 حروف على الأقل", status: 400 }; c = await this.fresh(pw) } else { const bad = this.check(c, pw); if (bad) return bad }
    return { ticket: this.ticket(c, "owner") };
  }
  async change(old, pw) { const c = await this.ctx.storage.get("auth"), bad = this.check(c, old); if (bad) return bad; if (pw.length < 8) return { error: "اختار كلمة سر من 8 حروف على الأقل", status: 400 }; return { ticket: this.ticket(await this.fresh(pw, c), "owner") } }
  async invited(k) { const c = await this.ctx.storage.get("auth"); return c && same(k, c.share) ? this.ticket(c, "guest") : null }
  async share(renew) { const c = await this.ctx.storage.get("auth"); if (renew) { c.share = randomBytes(12).toString("hex"); await this.ctx.storage.put("auth", c) } return c.share }
  async all() { return Object.fromEntries([...await this.ctx.storage.list({ prefix: "song:" })].map(([k, v]) => [k.slice(5), v])) }
  async save(id, change) { const k = "song:" + id; await this.ctx.storage.put(k, { ...await this.ctx.storage.get(k), ...change }) }
}

const safe = r => { r = new Response(r.body, r); for (const [k, v] of Object.entries({ "X-Robots-Tag": "noindex, nofollow", "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY", "X-Content-Type-Options": "nosniff" })) r.headers.set(k, v); return r };
const html = (s, more) => new Response(s, { headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store", ...more } });

async function answer(q, env) {
  const u = new URL(q.url), p = u.pathname, M = q.method, site = env.SITE.get(env.SITE.idFromName("daf")), file = f => env.ASSETS.fetch(new URL(f, u.origin));
  const cookie = t => ({ "Set-Cookie": `daf=${t}; Max-Age=${DAYS * 86400}; Path=/; HttpOnly; SameSite=Lax${u.protocol == "https:" ? "; Secure" : ""}` }), go = (to, more) => new Response(null, { status: 303, headers: { Location: to, "Cache-Control": "no-store", ...more } });
  // a page on another site cannot add this header without permission it never gets
  if (M != "GET" && M != "HEAD" && q.headers.get("X-Daf") != "1") return fail("طلب مرفوض", 403);
  const body = async () => { try { return await q.json() || {} } catch { return {} } };
  if (p == "/" && u.searchParams.has("k")) { const t = await site.invited(u.searchParams.get("k")), now = await site.who((q.headers.get("Cookie") || "").match(/(?:^|; )daf=([^;]*)/)?.[1] || ""); return now.role == "owner" ? go("/") : t ? go("/", cookie(t)) : go("/login") }
  const { set, role } = await site.who((q.headers.get("Cookie") || "").match(/(?:^|; )daf=([^;]*)/)?.[1] || "");
  if (p == "/login") {
    if (M == "GET") return html(login.replace("__MODE__", set ? "enter" : "create"));
    const r = await site.enter(String((await body()).password ?? "")); return r.ticket ? json({}, 200, cookie(r.ticket)) : fail(r.error, r.status);
  }
  if (!role) return p == "/" ? go("/login") : fail("ادخل بكلمة السر الأول", 401);
  const owner = role == "owner";
  if (p == "/") { const r = await file("/index.html"), s = await r.text(); return html(owner ? s : s.replace('class="online cloud"', 'class="online cloud guest"')) }
  if (p == "/password") {
    if (!owner) return go("/"); if (M == "GET") return html(login.replace("__MODE__", "change"));
    const j = await body(), r = await site.change(String(j.old ?? ""), String(j.password ?? "")); return r.ticket ? json({}, 200, cookie(r.ticket)) : fail(r.error, r.status);
  }
  if (p == "/api/share") return owner ? json({ link: `${u.origin}/?k=${await site.share(M == "POST")}` }) : fail("مش متاحة", 403);
  const library = async () => (await (await file("/songs.json")).json()).songs;
  if (p == "/api/songs" && M == "GET") {
    const [songs, mine] = await Promise.all([library(), site.all()]);
    return json({ songs: songs.map(s => { const m = mine[s.id] || {}, c = { ...s, ...m }; c.edited = "edit" in m ? !!m.edit : s.edited; delete c.edit; c.length = c.cut ? c.cut[1] - c.cut[0] : s.full; return c }).filter(s => !s.gone).sort((a, b) => b.stars - a.stars || b.at - a.at) });
  }
  const a = p.match(/^\/api\/songs\/([0-9a-f]{12})(?:\/(edit|stars|clap|cut))?$/);
  if (a) {
    const [, id, what] = a, song = (await library()).find(s => s.id == id); if (!song) return fail("الأغنية دي مش في المكتبة", 404);
    if (M == "GET" && what == "edit") { const e = (await site.all())[id]?.edit; if (e !== undefined) return json(e || {}); return song.edited ? file(`/s/${id}/edit.json`) : json({}) }
    if (M != "POST" && M != "DELETE") return fail("مش متاحة", 404);
    if (!owner) return what == "clap" ? json({}) : fail("اللينك ده للسماع بس", 403);  // a listener's own choice of claps stays on their screen
    if (M == "DELETE" && !what) { await site.save(id, { gone: true }); return json({}) }
    const j = await body(), full = song.full;
    if (what == "stars") { if (![0, 1, 2, 3, 4, 5].includes(j.stars)) return fail("التقييم من 1 لـ 5"); await site.save(id, { stars: j.stars }) }
    else if (what == "clap") await site.save(id, { clap: j.on === true });
    else if (what == "cut") {
      const { from: x = null, to: y = null } = j, whole = x === null && y === null;
      if (!whole && (!num(x) || !num(y) || x < 0 || y > full + .1 || y - x < 3)) return fail("أقل طول للأغنية بعد القص 3 ثواني");
      await site.save(id, { cut: !whole && (x > .05 || y < full - .05) ? [+x.toFixed(2), +Math.min(y, full).toFixed(2)] : null });
    } else if (what == "edit") {
      const { hits: h, claps: c } = j, e = {};
      if (h !== undefined) { if (!Array.isArray(h) || h.length > 6000 || !h.every(x => Array.isArray(x) && x.length == 3 && x.every(num) && x[0] >= 0 && x[0] <= full && [0, 1, 2].includes(x[1]) && x[2] > 0 && x[2] <= 3)) return fail("التعديل مش مظبوط"); e.hits = h.map(([t, k, v]) => [+t.toFixed(4), k, +v.toFixed(3)]).sort((p, q) => p[0] - q[0]) }
      if (c !== undefined) { if (!Array.isArray(c) || c.length > 4000 || !c.every(t => num(t) && t >= 0 && t <= full)) return fail("التعديل مش مظبوط"); e.claps = c.map(t => +t.toFixed(4)).sort((p, q) => p - q) }
      await site.save(id, { edit: e.hits || e.claps ? e : null });
    } else return fail("مش متاحة", 404);
    return json({});
  }
  if (p.startsWith("/api/")) return fail("مش متاحة", 404);
  if (M != "GET" && M != "HEAD") return fail("مش متاحة", 404);
  const r = await env.ASSETS.fetch(q); if (!/^\/s\/[0-9a-f]{12}\/[a-z]+\.m4a$/.test(p) || !r.ok) return r;
  const k = new Response(r.body, r); k.headers.set("Cache-Control", "private, max-age=2592000"); return k;
}

export default { async fetch(q, env) { try { return safe(await answer(q, env)) } catch (e) { console.error(e); return safe(fail("حصلت مشكلة، جرب تاني", 500)) } } };
