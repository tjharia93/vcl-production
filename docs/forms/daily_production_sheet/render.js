const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 1123, height: 794 }, deviceScaleFactor: 1.5 });
  await p.goto('file://' + __dirname + '/daily_production_sheet.html');
  await p.pdf({ path: __dirname + '/daily_production_sheet.pdf', format: 'A4', landscape: true, printBackground: true });
  const pages = await p.$$('section.page');
  for (let i = 0; i < pages.length; i++) await pages[i].screenshot({ path: `/tmp/dps-p${i + 1}.png` });
  await b.close();
})();
