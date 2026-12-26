const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage();
  for (const n of ['blank', 'example']) {
    await p.goto(`file://${__dirname}/out/${n}.html`);
    await p.pdf({ path: `${__dirname}/out/${n}.pdf`, format: 'A4', landscape: true, printBackground: true });
  }
  await b.close();
})();
