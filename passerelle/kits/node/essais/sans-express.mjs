// Pour les essais seulement (kits/tester.py node-http) : « import express » du site d'essai donne appHttp() du kit, avec le
// peu que le site d'essai demande lui-même à Express (static, json, listen). Express n'est jamais chargé.
import { createServer } from "node:http";
import { registerHooks } from "node:module";
import { join } from "node:path";
import { appHttp } from "../passerelle-kit.ts";

export default function express() {
  const app = appHttp();
  const use = app.use;
  app.use = (a, f) => f === undefined ? use(a)
    : use((req, res, next) => req.path.startsWith(a + "/") ? f(req, res, req.path.slice(a.length + 1)) : next());
  app.disable = () => app;
  app.listen = (port, pret) => createServer((req, res) => app(req, res)).listen(port, pret);
  return app;
}
express.static = (dossier) => (_req, res, chemin) => {
  if (!/^[a-z0-9][a-z0-9._-]*(\/[a-z0-9][a-z0-9._-]*)*$/.test(chemin)) return res.status(404).send("Introuvable.");
  return res.sendFile(join(dossier, chemin), { headers: { "Cache-Control": "no-cache" } });
};
express.json = () => async (req, _res, next) => {
  const morceaux = [];
  for await (const m of req) morceaux.push(m);
  req.body = JSON.parse(Buffer.concat(morceaux).toString("utf8") || "{}");
  next();
};

registerHooks({ resolve: (nom, contexte, suite) => nom === "express" ? { url: import.meta.url, shortCircuit: true } : suite(nom, contexte) });
