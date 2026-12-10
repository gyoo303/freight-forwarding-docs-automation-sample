// Build script: renders every case to PDF with headless Chromium.
// Usage (any Playwright-like env): concatenate cases.js + templates.js + build.js, then
//   await buildAll({ page, fs, pdf, ROOT, TMP })
// where pdf.renderPages(filePath -> PNG) is used only for the scanned (image-only) variants.

async function buildAll({ page, fs, pdf, ROOT, TMP }) {
  const toPdf = async (html, out) => {
    await page.evaluate((h) => { document.open(); document.write(h); document.close(); }, html);
    await page.evaluate(() => document.fonts.ready);
    await page.pdf({ path: out, format: 'A4', printBackground: true, margin: { top: '0', bottom: '0', left: '0', right: '0' } });
  };
  const out = [];
  for (const c of CASES) {
    const slug = `${c.id}_${c.mode}-${c.load}_${c.polCode || c.depCode}-${c.podCode || c.destCode}`;
    const dir = `${ROOT}/${slug}`;
    await fs.mkdir(dir, { recursive: true });
    for (const f of await fs.readdir(dir)) if (f.endsWith('.pdf')) await fs.unlink(`${dir}/${f}`);
    const hbl = c.hblForm === 'A' ? renderHBL_A(c, FORWARDER_KR) : c.hblForm === 'B' ? renderHBL_B(c, FORWARDER_KR) : renderHAWB(c, FORWARDER_KR);
    const docs = { [c.mode === 'AIR' ? 'HAWB' : 'HBL']: hbl, CI: renderCI(c), PL: renderPL(c) };
    for (const [k, html] of Object.entries(docs)) {
      const base = `${c.id}_${k}_${k === 'CI' || k === 'PL' ? c.invoiceNo : c.hblNo}`;
      if (!c.scanned) { const f = `${dir}/${base}.pdf`; await toPdf(html, f); out.push(f); continue; }
      // Scanned variant: rasterize, then add skew, grayscale, blur and paper noise (no text layer -> OCR required)
      const clean = `${TMP}/${base}_clean.pdf`;
      await toPdf(html, clean);
      const r = await pdf.renderPages({ filePath: clean, outputDir: `${TMP}/scan_${base}`, pages: [1], maxDimension: 1700 });
      const b64 = (await fs.readFile(r.pages[0].path)).toString('base64');
      const rot = { HBL: 0.7, CI: -0.5, PL: 0.4 }[k];
      const scanHtml = `<!doctype html><html><head><style>@page{size:A4;margin:0}body{margin:0;background:#e9e7e2}
.pg{width:210mm;height:297mm;overflow:hidden;position:relative;background:#efede8}
img{width:206mm;position:absolute;left:2.5mm;top:3mm;transform:rotate(${rot}deg);filter:grayscale(1) contrast(1.35) brightness(1.02) blur(0.45px);mix-blend-mode:multiply}
svg{position:absolute;inset:0;width:100%;height:100%;opacity:.22;mix-blend-mode:multiply}</style></head><body><div class="pg">
<img src="data:image/png;base64,${b64}">
<svg xmlns="http://www.w3.org/2000/svg"><filter id="n"><feTurbulence type="fractalNoise" baseFrequency="1.6" numOctaves="2" seed="${k.length * 7}"/><feColorMatrix values="0 0 0 0 0.3  0 0 0 0 0.3  0 0 0 0 0.3  0 0 0 -1.6 1.1"/></filter><rect width="100%" height="100%" filter="url(#n)"/></svg>
</div></body></html>`;
      // Flatten to a single 150dpi JPEG (like a real office scanner) to keep the file small
      await page.setViewportSize({ width: 1240, height: 1754 });
      await page.evaluate((h) => { document.open(); document.write(h); document.close(); }, scanHtml.replace('.pg{width:210mm;height:297mm', '.pg{width:1240px;height:1754px').replace('img{width:206mm;position:absolute;left:2.5mm;top:3mm', 'img{width:1216px;position:absolute;left:15px;top:18px'));
      const jpg = await page.screenshot({ type: 'jpeg', quality: 72, clip: { x: 0, y: 0, width: 1240, height: 1754 } });
      const f = `${dir}/${base}_SCAN.pdf`;
      await toPdf(`<!doctype html><html><head><style>@page{size:A4;margin:0}body{margin:0}img{width:210mm;height:297mm;display:block}</style></head><body><img src="data:image/jpeg;base64,${Buffer.from(jpg).toString('base64')}"></body></html>`, f);
      out.push(f);
    }
    await fs.writeFile(`${dir}/_answer_key.json`, JSON.stringify(groundTruth(c), null, 2));
  }
  return out;
}
