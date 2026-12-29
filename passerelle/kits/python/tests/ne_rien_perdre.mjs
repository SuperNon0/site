// Kit Node 1.5.0 : export complet, journaux partagés entre processus, notifications renvoyées, erreurs « depuis ».
// Lancé par test_kit.py ; à la main : node --no-warnings kits/python/tests/ne_rien_perdre.mjs <dossier vide>
import assert from "node:assert/strict";
import { appendFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { Kit } from "../../node/passerelle-kit.ts";

const dossier = process.argv[2];
delete process.env.PASSERELLE_DONNEES;
writeFileSync(join(dossier, "nouveautes.json"), '[{"version": "1.2.3"}]');
const app = new Proxy({}, { get: () => () => undefined });
const creer = () => new Kit(app, { id: "essai", nom: "Essai", racine: dossier });
const a = creer(), b = creer();

// 1. Export complet
const t = a.typeDonnees("mesure", "Mesures", { n: "nombre" });
const ajout = a.registre().prepare("INSERT INTO registre (type, proprietaire, auteur, via, cree, modifie, valeurs) VALUES ('mesure', 'moi', 'moi', 'site', 'x', 'x', ?)");
a.registre().exec("BEGIN");
for (let i = 0; i < 5200; i++) ajout.run(JSON.stringify({ n: i }));
a.registre().exec("COMMIT");
assert.equal(t.tout().length, 5200);
assert.equal(t.tout()[5199].n, 5199);
assert.equal(t.liste(undefined, {}, { tous: true }).length, 200);
assert.equal(t.liste(undefined, {}, { tous: true, limite: 1 })[0].n, 5199);

// 2. Deux processus notent à tour de rôle : rien ne s'efface
for (let i = 0; i < 20; i++) (i % 2 ? a : b).noterErreur(`erreur ${i}`);
const messages = (k) => k.erreurs().map((e) => e.message);
assert.deepEqual(messages(a), messages(b));
assert.equal(messages(a).length, 20);
appendFileSync(join(dossier, "donnees", "erreurs.jsonl"), "ligne abîmée\n");
assert.equal(messages(b).length, 20);
const depuis = a.erreurs()[0].t;
await new Promise((f) => setTimeout(f, 5));
b.noterErreur("la dernière");
assert.deepEqual(a.erreurs(depuis).map((e) => e.message), ["la dernière"]);
for (let i = 0; i < 700; i++) a.noterErreur("longue", "x".repeat(4000));
assert.equal(b.erreurs(1).length, 200);

// 3. Version relue seulement quand le fichier change
assert.equal(a.version(), "1.2.3");
writeFileSync(join(dossier, "nouveautes.json"), '[{"version": "1.2.40"}]');
assert.equal(a.version(), "1.2.40");

// 4. Le hub ne répond pas, puis revient : la même notification repart
a.notification("alerte", "Alerte", { variables: { quoi: "Quoi" } });
a.siteJson = () => ({ jeton: "x".repeat(30), hub: "https://hub.exemple", modules: { botpanel: { actif: true } } });
const recus = [], reponses = [[502, {}], [200, { message: "Envoyée." }]];
a.appelerHub = async (_m, _c, corps) => { recus.push(corps); return reponses.shift(); };
const vraiTimeout = globalThis.setTimeout;
globalThis.setTimeout = (f, ms) => vraiTimeout(f, Math.min(ms, 5));
const garde = vraiTimeout(() => {}, 5000);
assert.deepEqual(await a.notifier("alerte", { quoi: "x" }), [true, "Envoyée."]);
clearTimeout(garde);
assert.equal(recus.length, 2);
assert.equal(recus[0].cle, recus[1].cle);
reponses.push([502, { erreur: "non" }]);
assert.deepEqual(await a.notifier("alerte", { quoi: "y" }, { attendre: true }), [false, "non"]);
console.log("tout est bon");
