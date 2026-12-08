const { chromium } = require('playwright');
const fs = require('fs');
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 1123, height: 794 }, deviceScaleFactor: 1.5 });
  for (const f of fs.readdirSync(__dirname).filter(f => f.endsWith('.html'))) {
    const name = f.replace('.html', '');
    await p.goto('file://' + __dirname + '/' + f);
    await p.pdf({ path: `${__dirname}/${name}.pdf`, format: 'A4', landscape: true, printBackground: true });
    const pages = await p.$$('section.page');
    for (let i = 0; i < pages.length; i++) await pages[i].screenshot({ path: `${__dirname}/${name}-p${i + 1}.png` });
  }
  await b.close();
})();
