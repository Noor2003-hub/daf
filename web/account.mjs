// the account this token belongs to, and the free address of the site (made once if the account has none)
const H = { Authorization: `Bearer ${process.env.CLOUDFLARE_API_TOKEN}`, "Content-Type": "application/json" }, A = "https://api.cloudflare.com/client/v4";
const call = async (p, o) => { const r = await fetch(A + p, { headers: H, ...o }), j = await r.json().catch(() => ({})); return { ok: r.ok && j.success, j } };
const stop = m => { console.log("::error::" + m); process.exit(1) };
let id = process.env.CLOUDFLARE_ACCOUNT_ID;
if (!id) { const { ok, j } = await call("/accounts"); if (!ok) stop("Cloudflare refused the token: " + JSON.stringify(j.errors)); if (j.result.length != 1) stop(`the token reaches ${j.result.length} accounts, one is needed`); id = j.result[0].id }
let s = await call(`/accounts/${id}/workers/subdomain`);
if (!s.ok || !s.j.result?.subdomain) { const name = "duff-" + Math.random().toString(36).slice(2, 7); s = await call(`/accounts/${id}/workers/subdomain`, { method: "PUT", body: JSON.stringify({ subdomain: name }) }); if (!s.ok) stop("no workers.dev address: " + JSON.stringify(s.j.errors)) }
const { appendFileSync } = await import("node:fs"); appendFileSync(process.env.GITHUB_ENV, `CLOUDFLARE_ACCOUNT_ID=${id}\n`); console.log(`site: https://daf.${s.j.result.subdomain}.workers.dev`);
