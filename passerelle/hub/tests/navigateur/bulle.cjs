/* La bulle « ? » sur ordinateur : elle suit son bouton, et part avec lui (Ciné, 29/12/2026 : elle restait seule en haut de
   l'écran). Lancé par test_pages.py : node bulle.cjs <dossier où est l'interface commune>. */
const assert = require("node:assert/strict");
const path = require("node:path");
const { chromium } = require("playwright");
const COMMUN = process.argv[2];

(async () => {
  const nav = await chromium.launch();
  try {
    const p = await nav.newPage({ viewport: { width: 1200, height: 700 } });
    const erreurs = [];
    p.on("pageerror", (e) => erreurs.push(e.message));
    await p.route("**/*", (r) => r.fulfill({ contentType: "text/html", body: '<!doctype html><html lang="fr"><body><div class="app"></div></body></html>' }));
    const bulles = () => p.locator(".bulle").count();
    const preparer = async (dansUneFiche) => {
      await p.goto("http://essai.test/");
      await p.addStyleTag({ path: path.join(COMMUN, "commun.css") });
      await p.addScriptTag({ path: path.join(COMMUN, "commun.js") });
      await p.evaluate((f) => {
        const html = '<div id="zone"><p>Avant</p><button type="button" class="q" data-t="Aide" data-d="Texte">?</button><p id="long">Après</p></div>';
        if (f) window.fiche = Encre.feuille({ titre: "Fiche", html });
        else document.body.insertAdjacentHTML("beforeend", html);
        document.querySelector("#long").style.height = "3000px";
      }, dansUneFiche);
      await p.waitForTimeout(400);
      await p.click(".q");
      assert.equal(await bulles(), 1);
    };

    await preparer(false);
    await p.evaluate(() => scrollTo(0, 1500));
    await p.waitForTimeout(150);
    assert.equal(await bulles(), 1, "sortir de l'écran en défilant ne ferme pas la bulle");
    await p.evaluate(() => scrollTo(0, 0));
    await p.click(".bulle-x");
    assert.equal(await bulles(), 0);
    await p.click(".q");
    assert.equal(await bulles(), 1, "elle se rouvre");
    await p.evaluate(() => { document.querySelector("#zone").style.display = "none"; });
    await p.waitForTimeout(150);
    assert.equal(await bulles(), 0, "bouton caché (onglet changé)");

    await preparer(false);
    await p.evaluate(() => document.querySelector("#zone").remove());
    await p.waitForTimeout(150);
    assert.equal(await bulles(), 0, "bouton retiré, sans défilement");

    await preparer(true);
    await p.evaluate(() => window.fiche.fermer());
    await p.waitForTimeout(900);
    assert.equal(await bulles(), 0, "fiche refermée");
    assert.deepEqual(erreurs, []);
    console.log("✓ la bulle part avec son bouton");
  } finally { await nav.close(); }
})().catch((e) => { console.error(e); process.exit(1); });
