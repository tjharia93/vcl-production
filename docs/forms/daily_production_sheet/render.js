const { chromium } = require('playwright');
const fs = require('fs');
const out = __dirname + '/out';
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 1123, height: 794 }, deviceScaleFactor: 1.5 });
  for (const f of fs.readdirSync(out).filter(f => f.endsWith('.html'))) {
    const name = f.replace('.html', '');
    await p.goto('file://' + out + '/' + f);
    await p.pdf({ path: `${out}/${name}.pdf`, format: 'A4', landscape: true, printBackground: true });
    if (name.startsWith('0_')) continue;
    const pages = await p.$$('section.page');
    for (let i = 0; i < pages.length; i++) await pages[i].screenshot({ path: `${out}/${name}-p${i + 1}.png` });
  }
  await b.close();
})();
