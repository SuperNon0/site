// Kit Node 1.6.0 : un site node:http nu (appHttp), avec une partie ouverte (/jouer) qui n'atteint jamais le kit.
// Lancé par test_kit.py ; à la main : node --no-warnings kits/python/tests/sans_express.mjs <dossier vide>
import assert from "node:assert/strict";
import { mkdirSync, writeFileSync } from "node:fs";
import { createServer, request } from "node:http";
import { join } from "node:path";
import { appHttp, creerKit } from "../../node/passerelle-kit.ts";

const dossier = process.argv[2], CLE = "cle-des-essais-" + "k".repeat(30);
for (const k of ["PASSERELLE_DONNEES", "PASSERELLE_DEV_EMAIL", "PASSERELLE_URL_SITE", "PASSERELLE_HUB_URL"]) delete process.env[k];
process.env.PASSERELLE_CLE = CLE;
process.env.PASSERELLE_SITE_JSON = join(dossier, "etat", "site.json");
writeFileSync(join(dossier, "nouveautes.json"), '[{"version": "1.2.3"}]');

let joueurs = 0, hotes = 0;
const app = appHttp({ ouverts: { "/jouer": (req, res) => {
  joueurs++;
  // La demande arrive telle que Node la donne : rien du kit dessus.
  assert.equal(req.path, undefined);
  assert.equal(res.send, undefined);
  assert.deepEqual(Object.getOwnPropertySymbols(req).filter((s) => s.description === "passerelle-kit"), []);
  if (req.url.endsWith("/casse")) throw new Error("joueur cassé");
  res.end("joueur");
} } });
const kit = creerKit(app, { id: "jeux", nom: "Jeux", racine: dossier, identite: "seul" });
kit.menu({ nom: "Accueil", adresse: "/", icone: "home" });
kit.terminer();
async function hote(req, res) {
  hotes++;
  assert.ok(kit.utilisateur(req));
  if (req.url === "/casse") throw new Error("hôte cassé");
  if (req.url === "/casse-tard") { res.write("début"); throw new Error("hôte cassé tard"); }
  let corps = "";
  for await (const m of req) corps += m;
  res.writeHead(200, { "Content-Type": "text/plain" });
  res.end("hote:" + corps);
}
const serveur = createServer((req, res) => app(req, res, hote));
await new Promise((ok) => serveur.listen(0, "127.0.0.1", ok));
const port = serveur.address().port;
const CONNU = { "X-Passerelle-Cle": CLE, "X-Authentik-Email": "noe@exemple.fr", "X-Authentik-Groups": "authentik Admins" };
// node:http et pas fetch : l'adresse part telle quelle (« .. » compris).
const appeler = (path, { headers = {}, method = "GET", corps } = {}) => new Promise((ok, non) => {
  const r = request({ host: "127.0.0.1", port, path, method, headers, agent: false }, (rep) => {
    let t = "";
    rep.on("data", (m) => { t += m; }).on("end", () => ok({ statut: rep.statusCode, texte: t, h: rep.headers })).on("error", non);
  });
  r.on("error", non).end(corps);
});
const muet = console.error, dites = [];
console.error = (e) => dites.push(String(e?.message ?? e));

// 1. Les joueurs : ouverts, jamais dans le kit, même avec les en-têtes d'une personne ou en maintenance
for (const p of ["/jouer", "/jouer/", "/jouer/ABCD?x=1"]) assert.equal((await appeler(p)).texte, "joueur");
assert.equal((await appeler("/jouer/ABCD", { headers: CONNU, method: "POST", corps: "x" })).texte, "joueur");
assert.equal(joueurs, 4);
assert.equal((await appeler("/jouer/casse")).statut, 500);
assert.deepEqual(kit.erreurs(), []);

// 2. Rien ne passe de l'ouvert vers le reste
for (const p of ["/jouer/../", "/jouer/..", "/jouer/%2e%2e/api/x", "/jouer/..%2Fapi", "/jouer//api", "/jouer/..\\api"]) assert.equal((await appeler(p)).statut, 400, p);
for (const p of ["/", "/api/x", "/jouerie", "/Jouer", "//jouer", "/x/jouer", "http://a/api/x"]) assert.equal((await appeler(p)).statut, 401, p);
assert.equal((await appeler("/", { headers: { ...CONNU, "X-Passerelle-Cle": "fausse-" + "x".repeat(40) } })).statut, 401);
assert.equal(hotes, 0);
assert.equal(joueurs, 5);

// 3. L'hôte : personne vérifiée, corps intact, erreurs notées dans le journal du site
assert.equal((await appeler("/api/partie", { headers: CONNU, method: "POST", corps: "salut" })).texte, "hote:salut");
assert.equal((await appeler("/casse", { headers: CONNU })).statut, 500);
assert.match(kit.erreurs()[0].message, /hôte cassé/);
await assert.rejects(appeler("/casse-tard", { headers: CONNU }));
assert.equal((await appeler("/", { headers: CONNU })).statut, 200);        // le serveur tient toujours

// 4. Les adresses du kit
const st = JSON.parse((await appeler("/statut")).texte);
assert.equal(st.version, "1.2.3");
const contrat = await appeler("/api/commun/contrat", { headers: CONNU });
assert.ok(contrat.texte.includes("Accueil"));
const encore = await appeler("/api/commun/contrat", { headers: { ...CONNU, "If-None-Match": contrat.h.etag } });
assert.equal(encore.statut, contrat.h.etag ? 304 : 200);
assert.equal((await appeler("/sante", { method: "HEAD" })).texte, "");
assert.equal((await appeler("/api/commun/maj/%E0", { headers: { ...CONNU, "X-Site": "1" }, method: "POST" })).statut, 200);   // adresse mal codée : page du site
// Sans agent (pas de site.json) : l'IA répond non sans exception
const ia = await kit.ia("Bonjour");
assert.equal(ia.ok, false);
assert.ok(ia.message);

// 5. Maintenance : l'hôte attend, les joueurs continuent
mkdirSync(join(dossier, "etat"), { recursive: true });
writeFileSync(process.env.PASSERELLE_SITE_JSON, JSON.stringify({ format: 1, site: "jeux", cles: [{ valeur: CLE }],
  maintenance: { actif: true, message: "", fin: null }, groupes: { admins: "authentik Admins" } }));
await new Promise((ok) => setTimeout(ok, 1100));
assert.equal((await appeler("/", { headers: { ...CONNU, "X-Authentik-Groups": "Membres" } })).statut, 503);
assert.equal((await appeler("/jouer/ABCD")).texte, "joueur");

// 6. « ouverts » refuse ce qui ouvrirait le kit ou tout le site
for (const p of ["/", "", "/api", "/api/commun", "/api/commun/x", "/commun/v1", "/parametres", "jouer", "/a/../b"]) {
  assert.throws(() => appHttp({ ouverts: { [p]: () => {} } }), undefined, p);
}
assert.deepEqual(dites, ["joueur cassé", "hôte cassé tard"]);
console.error = muet;
serveur.close();
console.log("tout est bon");
