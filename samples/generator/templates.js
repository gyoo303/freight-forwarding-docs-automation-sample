// HTML templates for trade documents. Rendered to A4 PDF by headless Chromium.
// Layouts follow common industry practice:
//  - Commercial Invoice / Packing List: KITA(한국무역협회) 실무서식 항목 구성
//  - House B/L form A: FIATA FBL-style box layout (forwarder as carrier), own wording
//  - House B/L form B: carrier-style "combined transport" B/L layout, own wording
//  - House AWB: IATA Resolution 600a box layout (neutral air waybill)

const esc = (s) => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const n = (v, d = 0) => Number(v).toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d });
const sum = (arr, k) => arr.reduce((a, x) => a + x[k], 0);
const SIGNERS = { C01: 'Zhang Wei', C02: 'K. Hoffmann', C03: 'S. Kraemer', C04: 'Chen Lei', C05: 'Nguyen Thi Lan' };
const br = (lines) => lines.map(esc).join('<br>');

// ISO 6346 container check digit
function isoCheckDigit(code10) {
  const map = {}; let v = 10;
  for (const ch of 'ABCDEFGHIJKLMNOPQRSTUVWXYZ') { if (v % 11 === 0) v++; map[ch] = v++; }
  let total = 0;
  [...code10].forEach((ch, i) => { const val = /\d/.test(ch) ? Number(ch) : map[ch]; total += val * 2 ** i; });
  return (total % 11) % 10;
}
const containerNo = (c) => `${c.owner}${c.serial}${isoCheckDigit(c.owner + c.serial)}`;
const awbCheckDigit = (serial7) => Number(serial7) % 7;

const ONES = ['ZERO', 'ONE', 'TWO', 'THREE', 'FOUR', 'FIVE', 'SIX', 'SEVEN', 'EIGHT', 'NINE', 'TEN', 'ELEVEN', 'TWELVE', 'THIRTEEN', 'FOURTEEN', 'FIFTEEN', 'SIXTEEN', 'SEVENTEEN', 'EIGHTEEN', 'NINETEEN'];
const TENS = ['', '', 'TWENTY', 'THIRTY', 'FORTY', 'FIFTY', 'SIXTY', 'SEVENTY', 'EIGHTY', 'NINETY'];
function words(x) {
  x = Math.floor(x);
  if (x < 20) return ONES[x];
  if (x < 100) return TENS[Math.floor(x / 10)] + (x % 10 ? '-' + ONES[x % 10] : '');
  if (x < 1000) return ONES[Math.floor(x / 100)] + ' HUNDRED' + (x % 100 ? ' AND ' + words(x % 100) : '');
  if (x < 1e6) return words(Math.floor(x / 1000)) + ' THOUSAND' + (x % 1000 ? (x % 1000 < 100 ? ' AND ' : ' ') + words(x % 1000) : '');
  return words(Math.floor(x / 1e6)) + ' MILLION' + (x % 1e6 ? ' ' + words(x % 1e6) : '');
}
function amountWords(amount, cur) {
  const whole = Math.floor(amount + 1e-9); const cents = Math.round((amount - whole) * 100);
  const unit = { USD: 'US DOLLARS', EUR: 'EUROS' }[cur] || cur;
  return `SAY ${unit} ${words(whole)}${cents ? ` AND CENTS ${words(cents)}` : ''} ONLY.`;
}
const fmtDate = (iso) => { const d = new Date(iso + 'T00:00:00Z'); return d.toLocaleDateString('en-US', { month: 'short', day: '2-digit', year: 'numeric', timeZone: 'UTC' }).toUpperCase().replace(',', '.'); };

function totals(c) {
  const pkgTypes = [...new Set(c.items.map((i) => i.pkgType.replace(/S$/, '')))];
  return {
    qtyByUnit: c.items.reduce((m, i) => ((m[i.unit] = (m[i.unit] || 0) + i.qty), m), {}),
    amount: c.items.reduce((a, i) => a + i.qty * i.price, 0),
    pkgs: sum(c.items, 'pkgs'), nw: sum(c.items, 'nw'), gw: sum(c.items, 'gw'), cbm: sum(c.items, 'cbm'),
    pkgUnit: c.items.every((i) => i.pkgType === c.items[0].pkgType) ? c.items[0].pkgType : 'PACKAGES',
    pkgTypes,
  };
}

const BASE_CSS = `
@page { size: A4; margin: 0; }
* { box-sizing: border-box; }
body { margin: 0; font-family: Arial, Helvetica, sans-serif; color: #111; }
.page { width: 210mm; min-height: 297mm; padding: 10mm 10mm 8mm; position: relative; }
.lbl { font-size: 6.6pt; color: #333; text-transform: none; letter-spacing: .1px; margin-bottom: 1.2mm; }
.val { font-family: 'Courier New', Courier, monospace; font-size: 8.6pt; line-height: 1.32; font-weight: 600; }
table { border-collapse: collapse; width: 100%; }
td, th { border: 0.8pt solid #000; vertical-align: top; padding: 1.4mm 1.8mm; }
.noB td, .noB th { border: none; }
.r { text-align: right; } .c { text-align: center; }
.stamp { position: absolute; border: 2.2pt solid #c0262d; color: #c0262d; border-radius: 50%; width: 30mm; height: 30mm; display: flex; align-items: center; justify-content: center; text-align: center; font-size: 6.4pt; font-weight: 700; transform: rotate(-14deg); opacity: .78; line-height: 1.25; padding: 3mm; }
.sig { font-family: 'Brush Script MT', 'Segoe Script', cursive; font-size: 15pt; color: #1f2f7a; }
.small { font-size: 6.2pt; line-height: 1.3; color: #222; }
`;

const wrap = (title, css, body) => `<!doctype html><html><head><meta charset="utf-8"><title>${esc(title)}</title><style>${BASE_CSS}${css}</style></head><body>${body}</body></html>`;

// ============================================================ Commercial Invoice
function renderCI(c) {
  const t = totals(c);
  const css = `
  h1 { text-align:center; font-size: 17pt; letter-spacing: 3px; margin: 0 0 4mm; font-weight: 700; }
  .grid td { height: 18mm; }
  .items th { font-size: 7pt; background: #f2f2f2; font-weight: 700; }
  .items td { font-family: 'Courier New', monospace; font-size: 8.2pt; font-weight: 600; border-top: none; border-bottom: none; }
  .items tr.tot td { border-top: 0.8pt solid #000; border-bottom: 0.8pt solid #000; }
  .items tr.fill td { height: 40mm; }`;
  const rows = c.items.map((i, k) => `<tr><td>${k === 0 ? br(c.marks) : ''}</td><td>${esc(i.desc)}<br>HS CODE: ${esc(i.hs)}</td><td class="r">${n(i.qty)} ${esc(i.unit)}</td><td class="r">${c.currency} ${n(i.price, 2)}</td><td class="r">${c.currency} ${n(i.qty * i.price, 2)}</td></tr>`).join('');
  const qtyTxt = Object.entries(t.qtyByUnit).map(([u, q]) => `${n(q)} ${u}`).join('<br>');
  const transport = c.mode === 'AIR'
    ? `BY AIR<br>FROM: ${esc(c.departure)}<br>TO: ${esc(c.destination)}<br>FLIGHT: ${esc(c.flight)}/${esc(c.flightDate)}`
    : `BY SEA<br>VESSEL: ${esc(c.vessel)} V.${esc(c.voyage)}<br>FROM: ${esc(c.pol)}<br>TO: ${esc(c.pod)}`;
  const body = `<div class="page">
  <h1>COMMERCIAL INVOICE</h1>
  <table class="grid">
    <tr><td style="width:52%"><div class="lbl">① Shipper/Exporter</div><div class="val">${esc(c.shipper.name)}<br>${br(c.shipper.addr)}<br>${esc(c.shipper.tel)}</div></td>
        <td><div class="lbl">⑧ No. &amp; date of invoice</div><div class="val">${esc(c.invoiceNo)}<br>${fmtDate(c.invoiceDate)}</div></td></tr>
    <tr><td rowspan="2"><div class="lbl">② For account &amp; risk of Messrs.</div><div class="val">${esc(c.consignee.name)}<br>${br(c.consignee.addr)}<br>${esc(c.consignee.tel)}</div></td>
        <td><div class="lbl">⑨ No. &amp; date of L/C / Contract</div><div class="val">${esc(c.contractNo)}<br>${c.payment.startsWith('L/C') ? esc(c.payment.replace('L/C AT SIGHT NO. ', 'L/C NO. ')) : ''}</div></td></tr>
    <tr><td><div class="lbl">⑩ L/C issuing bank</div><div class="val">${c.payment.startsWith('L/C') ? 'SAMPLE BANK KOREA, SEOUL BRANCH' : ''}</div></td></tr>
    <tr><td><div class="lbl">③ Notify party</div><div class="val">${esc(c.notify)}</div></td>
        <td rowspan="3"><div class="lbl">⑪ Remarks</div><div class="val">TERMS OF DELIVERY: ${esc(c.incoterms)}<br>TERMS OF PAYMENT: ${esc(c.payment)}<br>COUNTRY OF ORIGIN: ${esc(c.origin)}${c.dg ? `<br><br>DANGEROUS GOODS: ${c.dg.un}, ${c.dg.psn},<br>CLASS ${c.dg.cls}, PG ${c.dg.pg}` : ''}</div></td></tr>
    <tr><td><div class="lbl">④ Port of loading / ⑤ Final destination</div><div class="val">${esc(c.mode === 'AIR' ? c.departure : c.pol)}<br>${esc(c.mode === 'AIR' ? c.destination : c.pod)}</div></td></tr>
    <tr><td><div class="lbl">⑥ Carrier / ⑦ Sailing on or about</div><div class="val">${transport}<br>ON OR ABOUT ${fmtDate(c.onBoard)}</div></td></tr>
  </table>
  <table class="items" style="margin-top:-0.8pt">
    <tr><th style="width:18%">⑫ Marks and numbers<br>of PKGS</th><th>⑬ Description of goods</th><th style="width:14%">⑭ Quantity</th><th style="width:15%">⑮ Unit price</th><th style="width:17%">⑯ Amount</th></tr>
    <tr><td></td><td style="padding-top:2mm">${esc(c.incoterms)}</td><td></td><td></td><td></td></tr>
    ${rows}
    <tr class="fill"><td></td><td></td><td></td><td></td><td></td></tr>
    <tr class="tot"><td colspan="2" class="r">TOTAL :</td><td class="r">${qtyTxt}</td><td></td><td class="r">${c.currency} ${n(t.amount, 2)}</td></tr>
  </table>
  <div class="val" style="margin-top:3mm;font-size:8pt">${amountWords(t.amount, c.currency)}</div>
  <div class="val" style="margin-top:2mm;font-size:8pt">TOTAL PACKAGES: ${n(t.pkgs)} ${esc(t.pkgUnit)} / N.W.: ${n(t.nw, 3)} KGS / G.W.: ${n(t.gw, 3)} KGS</div>
  <div style="position:absolute; right:14mm; bottom:22mm; width:72mm; text-align:center">
    <div class="lbl" style="text-align:left">Signed by</div>
    <div class="sig">${esc(SIGNERS[c.id] || 'Authorized')} </div>
    <div style="border-top:0.8pt solid #000; font-size:7.5pt; padding-top:1mm">${esc(c.shipper.name)}</div>
  </div>
  <div class="stamp" style="right:62mm; bottom:8mm">${esc(c.shipper.name)}<br>EXPORT DEPT.</div>
</div>`;
  return wrap(`CI ${c.invoiceNo}`, css, body);
}

// ============================================================ Packing List
function renderPL(c) {
  const t = totals(c);
  const css = `
  h1 { text-align:center; font-size: 17pt; letter-spacing: 3px; margin: 0 0 4mm; font-weight: 700; }
  .grid td { height: 17mm; }
  .items th { font-size: 6.8pt; background: #f2f2f2; font-weight: 700; }
  .items td { font-family: 'Courier New', monospace; font-size: 8pt; font-weight: 600; border-top: none; border-bottom: none; }
  .items tr.tot td { border-top: 0.8pt solid #000; border-bottom: 0.8pt solid #000; }
  .items tr.fill td { height: 46mm; }`;
  let from = 1;
  const rows = c.items.map((i, k) => {
    const range = `${from}-${from + i.pkgs - 1}`; from += i.pkgs;
    return `<tr><td>${k === 0 ? br(c.marks) : ''}</td><td>${esc(i.desc)}</td><td class="c">${range}</td><td class="r">${n(i.qty)}<br>${esc(i.unit)}</td><td class="r">${n(i.pkgs)}<br>${esc(i.pkgType)}</td><td class="r">${n(i.nw, 3)}</td><td class="r">${n(i.gw, 3)}</td><td class="r">${n(i.cbm, 3)}</td></tr>`;
  }).join('');
  const body = `<div class="page">
  <h1>PACKING LIST</h1>
  <table class="grid">
    <tr><td style="width:52%"><div class="lbl">① Seller</div><div class="val">${esc(c.shipper.name)}<br>${br(c.shipper.addr)}</div></td>
        <td><div class="lbl">⑦ Invoice No. and date</div><div class="val">${esc(c.invoiceNo)}<br>${fmtDate(c.invoiceDate)}</div></td></tr>
    <tr><td><div class="lbl">② Consignee</div><div class="val">${esc(c.consignee.name)}<br>${br(c.consignee.addr)}</div></td>
        <td><div class="lbl">⑧ Buyer (if other than consignee)</div><div class="val">SAME AS CONSIGNEE</div></td></tr>
    <tr><td><div class="lbl">③ Departure date</div><div class="val">${fmtDate(c.onBoard)}</div></td>
        <td rowspan="3"><div class="lbl">⑨ Other references</div><div class="val">CONTRACT NO.: ${esc(c.contractNo)}<br>COUNTRY OF ORIGIN: ${esc(c.origin)}${c.containers ? `<br>${c.containers.map((x) => `CNTR: ${containerNo(x)} / ${esc(x.type)}<br>SEAL: ${esc(x.seal)}`).join('<br>')}` : ''}${c.dg ? `<br><br>** DANGEROUS GOODS **<br>${c.dg.un} ${c.dg.psn}<br>CLASS ${c.dg.cls} / PG ${c.dg.pg} / EMS ${c.dg.ems}` : ''}</div></td></tr>
    <tr><td><div class="lbl">④ Vessel/flight</div><div class="val">${c.mode === 'AIR' ? `${esc(c.flight)} / ${esc(c.flightDate)}` : `${esc(c.vessel)} V.${esc(c.voyage)}`}</div></td></tr>
    <tr><td><div class="lbl">⑤ From / ⑥ To</div><div class="val">${esc(c.mode === 'AIR' ? c.departure : c.pol)}<br>${esc(c.mode === 'AIR' ? c.destination : c.pod)}</div></td></tr>
  </table>
  <table class="items" style="margin-top:-0.8pt">
    <tr><th style="width:15%">⑩ Shipping marks</th><th>⑪ Description of goods</th><th style="width:8%">PKG NO.</th><th style="width:10%">⑫ Quantity</th><th style="width:12%">⑬ Packages</th><th style="width:10%">⑭ Net weight (KGS)</th><th style="width:10%">⑮ Gross weight (KGS)</th><th style="width:9%">⑯ Measurement (CBM)</th></tr>
    ${rows}
    <tr class="fill"><td></td><td>${c.dims ? 'DIMENSIONS (CM):<br>' + c.dims.map((d) => `${d.l}X${d.w}X${d.h} X ${d.n}`).join('<br>') : ''}</td><td></td><td></td><td></td><td></td><td></td><td></td></tr>
    <tr class="tot"><td colspan="3" class="r">TOTAL :</td><td class="r">${Object.entries(t.qtyByUnit).map(([u, q]) => `${n(q)} ${u}`).join('<br>')}</td><td class="r">${n(t.pkgs)}<br>${esc(t.pkgUnit)}</td><td class="r">${n(t.nw, 3)}</td><td class="r">${n(t.gw, 3)}</td><td class="r">${n(t.cbm, 3)}</td></tr>
  </table>
  <div class="val" style="margin-top:3mm;font-size:8pt">SAY: ${words(t.pkgs)} (${t.pkgs}) ${esc(t.pkgUnit)} ONLY.</div>
  <div style="position:absolute; right:14mm; bottom:22mm; width:72mm; text-align:center">
    <div class="lbl" style="text-align:left">Signed by</div>
    <div class="sig">${esc(SIGNERS[c.id] || 'Authorized')}</div>
    <div style="border-top:0.8pt solid #000; font-size:7.5pt; padding-top:1mm">${esc(c.shipper.name)}</div>
  </div>
</div>`;
  return wrap(`PL ${c.invoiceNo}`, css, body);
}

// ============================================================ House B/L - form A (FBL-style)
function hblFigures(c) {
  const t = totals(c); const o = c.hblOverrides || {};
  return { pkgs: o.pkgs ?? t.pkgs, gw: o.gw ?? t.gw, cbm: o.cbm ?? t.cbm, pkgUnit: t.pkgUnit };
}
function renderHBL_A(c, FORWARDER_KR) {
  const f = hblFigures(c);
  const css = `
  .hd { display:flex; justify-content:space-between; align-items:flex-start; }
  .brand { font-size: 13pt; font-weight: 800; letter-spacing: .5px; color:#0b3d7a; }
  .brand small { display:block; font-size:6.5pt; font-weight:400; color:#333; letter-spacing:0; }
  .main td { height: 16mm; }
  .cargo th { font-size: 6.6pt; font-weight: 400; text-align:left; }
  .cargo td { height: 78mm; font-family:'Courier New', monospace; font-size: 8.4pt; font-weight:600; }
  .terms { font-size: 5.6pt; line-height:1.3; text-align: justify; }`;
  const cn = c.containers.map((x) => `${containerNo(x)}/${esc(x.seal)}<br>1 X ${esc(x.type)}`).join('<br>');
  const body = `<div class="page">
  <table class="main">
    <tr><td style="width:55%" rowspan="1"><div class="lbl">Shipper</div><div class="val">${esc(c.shipper.name)}<br>${br(c.shipper.addr)}<br>${esc(c.shipper.tel)}</div></td>
        <td rowspan="3" style="padding:3mm">
          <div class="hd"><div class="lbl" style="font-size:8pt">B/L No.</div><div class="val" style="font-size:11pt">${esc(c.hblNo)}</div></div>
          <div style="margin-top:4mm" class="brand">MINGHAI<small>INTERNATIONAL LOGISTICS GROUP</small></div>
          <div style="font-size:9.5pt; font-weight:700; margin-top:4mm">MULTIMODAL TRANSPORT BILL OF LADING</div>
          <div class="small" style="margin-top:2mm">Issued as carrier subject to the Standard Trading Conditions printed overleaf.<br>NEGOTIABLE UNLESS MARKED "NON-NEGOTIABLE"</div>
          <div class="small" style="margin-top:4mm">${esc(c.originAgent.name)}<br>${br(c.originAgent.addr)}</div>
          <div class="small" style="margin-top:3mm">MBL NO.: ${esc(c.mblNo)}</div>
        </td></tr>
    <tr><td><div class="lbl">Consignee (or order)</div><div class="val">${esc(c.consignee.name)}<br>${br(c.consignee.addr)}<br>${esc(c.consignee.tel)}</div></td></tr>
    <tr><td><div class="lbl">Notify address</div><div class="val">${esc(c.notify)}</div></td></tr>
  </table>
  <table style="margin-top:-0.8pt">
    <tr><td style="width:27.5%"><div class="lbl">Pre-carriage by</div><div class="val">&nbsp;</div></td><td style="width:27.5%"><div class="lbl">Place of receipt</div><div class="val">${esc(c.placeOfReceipt)}</div></td>
        <td rowspan="3"><div class="lbl">For delivery of goods please apply to</div><div class="val" style="font-size:8pt">${esc(FORWARDER_KR.name)}<br>${br(FORWARDER_KR.addr)}<br>${esc(FORWARDER_KR.tel)}</div></td></tr>
    <tr><td><div class="lbl">Ocean vessel / Voy. No.</div><div class="val">${esc(c.vessel)} ${esc(c.voyage)}</div></td><td><div class="lbl">Port of loading</div><div class="val">${esc(c.pol)}</div></td></tr>
    <tr><td><div class="lbl">Port of discharge</div><div class="val">${esc(c.pod)}</div></td><td><div class="lbl">Place of delivery</div><div class="val">${esc(c.placeOfDelivery)}</div></td></tr>
  </table>
  <table class="cargo" style="margin-top:-0.8pt">
    <tr><th style="width:20%">Container No./Seal No.<br>Marks and numbers</th><th style="width:15%">Number and kind<br>of packages</th><th>Description of goods<br><span style="font-size:5.8pt">(SAID TO CONTAIN / SHIPPER'S LOAD, STOW AND COUNT)</span></th><th style="width:13%">Gross weight</th><th style="width:11%">Measurement</th></tr>
    <tr><td>${cn}<br><br>${br(c.marks)}</td><td class="r">${n(f.pkgs)}<br>${esc(f.pkgUnit)}</td>
        <td>${br(c.hblDescription)}<br><br>"${esc(c.freightTerm)}"<br>${esc(c.service)}</td>
        <td class="r">${n(f.gw, 3)}<br>KGS</td><td class="r">${n(f.cbm, 3)}<br>CBM</td></tr>
  </table>
  <table style="margin-top:-0.8pt">
    <tr><td colspan="3"><div class="lbl">Total number of containers or packages (in words)</div><div class="val">SAY: ${c.containers.length === 1 ? 'ONE (1)' : words(c.containers.length)} CONTAINER ONLY (${words(f.pkgs)} (${f.pkgs}) ${esc(f.pkgUnit)})</div></td></tr>
    <tr><td style="width:40%"><div class="lbl">Freight and charges</div><div class="val">AS ARRANGED</div></td>
        <td style="width:30%"><div class="lbl">Freight payable at</div><div class="val">${esc(c.freightPayableAt)}</div></td>
        <td><div class="lbl">Number of original B/L</div><div class="val">${esc(c.originals)}</div></td></tr>
    <tr><td><div class="lbl">Shipped on board the vessel</div><div class="val">LADEN ON BOARD<br>DATE: ${fmtDate(c.onBoard)}<br>BY: ${esc(c.vessel)} ${esc(c.voyage)}</div></td>
        <td><div class="lbl">Place and date of issue</div><div class="val">${esc(c.issuePlace)}<br>${fmtDate(c.issueDate)}</div></td>
        <td style="height:26mm"><div class="lbl">Stamp and signature</div><div class="sig" style="margin-top:2mm">Li Wen</div><div class="small">AS CARRIER</div></td></tr>
  </table>
  <div class="terms" style="margin-top:2.5mm">RECEIVED by the Carrier the goods as specified above in apparent good order and condition unless otherwise stated, to be transported to such place as agreed, authorised or permitted herein and subject to all the terms and conditions appearing on the front and reverse of this Bill of Lading. One original Bill of Lading, duly endorsed, must be surrendered in exchange for the goods or delivery order. In witness whereof the number of original Bills of Lading stated above have been signed, one of which being accomplished the other(s) to be void. (SAMPLE DOCUMENT - FICTITIOUS PARTIES - FOR SOFTWARE TESTING ONLY)</div>
  <div class="stamp" style="right:22mm; bottom:20mm; width:27mm; height:27mm">${esc(c.originAgent.name.split(' (')[0])}<br>B/L DEPT.</div>
</div>`;
  return wrap(`HBL ${c.hblNo}`, css, body);
}

// ============================================================ House B/L - form B (carrier style)
function renderHBL_B(c, FORWARDER_KR) {
  const f = hblFigures(c);
  const css = `
  .title { font-size: 12pt; font-weight: 800; text-align:center; letter-spacing:1px; }
  .co { font-size: 15pt; font-weight: 800; color:#7a1020; font-style: italic; }
  .box td { height: 14mm; }
  .cargo th { font-size:6.6pt; font-weight:700; background:#eee; }
  .cargo td { height: 74mm; font-family:'Courier New', monospace; font-size:8.3pt; font-weight:600; }
  .onboard { position:absolute; border:2pt solid #13407a; color:#13407a; font-weight:800; font-size:8pt; padding:2mm 3mm; transform: rotate(-4deg); opacity:.85; }`;
  const cn = c.containers.map((x) => `${containerNo(x)}<br>SEAL ${esc(x.seal)}<br>${esc(x.type)}`).join('<br>');
  const body = `<div class="page">
  <table class="box">
    <tr><td style="width:50%"><div class="lbl">(2) Shipper / Exporter</div><div class="val">${esc(c.shipper.name)}<br>${br(c.shipper.addr)}</div></td>
        <td style="width:25%"><div class="lbl">(5) Document No. (B/L No.)</div><div class="val" style="font-size:10pt">${esc(c.hblNo)}</div></td>
        <td><div class="lbl">(5A) Booking / Master B/L No.</div><div class="val">${esc(c.mblNo)}</div></td></tr>
    <tr><td><div class="lbl">(3) Consignee (complete name and address)</div><div class="val">${esc(c.consignee.name)}<br>${br(c.consignee.addr)}<br>${esc(c.consignee.tel)}</div></td>
        <td colspan="2" rowspan="2" style="padding:3mm"><div class="co">${esc(c.originAgent.name.split(' ')[0])} ${esc(c.originAgent.name.split(' ')[1])}</div><div class="small">${esc(c.originAgent.name)}<br>${br(c.originAgent.addr)}</div>
          <div class="title" style="margin-top:3mm">BILL OF LADING</div><div class="small c">FOR COMBINED TRANSPORT OR PORT TO PORT SHIPMENT</div>
          <div class="lbl" style="margin-top:3mm">(6) Export references</div><div class="val">INV ${esc(c.invoiceNo)}</div></td></tr>
    <tr><td><div class="lbl">(4) Notify party (complete name and address)</div><div class="val">${esc(c.notify)}</div></td></tr>
    <tr><td><div class="lbl">(12) Pre-carriage by &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;(13) Place of receipt</div><div class="val">&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;${esc(c.placeOfReceipt)}</div></td>
        <td colspan="2" rowspan="2"><div class="lbl">(9) Delivery agent at destination</div><div class="val" style="font-size:8pt">${esc(FORWARDER_KR.name)}<br>${br(FORWARDER_KR.addr)}<br>${esc(FORWARDER_KR.email)}</div></td></tr>
    <tr><td><div class="lbl">(14) Exporting carrier (vessel/voy) &nbsp;&nbsp;&nbsp;(15) Port of loading</div><div class="val">${esc(c.vessel)} ${esc(c.voyage)} &nbsp;&nbsp;&nbsp;${esc(c.pol)}</div></td></tr>
    <tr><td><div class="lbl">(16) Port of discharge &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;(17) Place of delivery</div><div class="val">${esc(c.pod)} &nbsp;&nbsp;${esc(c.placeOfDelivery)}</div></td>
        <td><div class="lbl">(10) Type of move</div><div class="val">${esc(c.service)}</div></td><td><div class="lbl">(11) Transshipment</div><div class="val">${esc(c.transship || 'N/A')}</div></td></tr>
  </table>
  <div class="small c" style="margin:1mm 0; font-weight:700">PARTICULARS FURNISHED BY SHIPPER</div>
  <table class="cargo">
    <tr><th style="width:22%">(18) Container No. / Seal No.<br>Marks &amp; Nos.</th><th style="width:13%">(19) No. of pkgs</th><th>(20) Description of packages and goods</th><th style="width:13%">(21) Gross weight</th><th style="width:11%">(22) Measurement</th></tr>
    <tr><td>${cn}<br><br>${br(c.marks)}</td><td class="r">${n(f.pkgs)}<br>${esc(f.pkgUnit)}</td>
        <td>${c.load === 'LCL' ? '1 X LCL PART OF CONTAINER<br>' : `${c.containers.length} X CONTAINER S.T.C.<br>`}${br(c.hblDescription)}<br><br>${esc(c.freightTerm)}</td>
        <td class="r">${n(f.gw, 3)} KGS</td><td class="r">${n(f.cbm, 3)} CBM</td></tr>
  </table>
  <table style="margin-top:2mm">
    <tr><td style="width:36%"><div class="lbl">(23) Total No. of packages (in words)</div><div class="val">${words(f.pkgs)} (${f.pkgs}) ${esc(f.pkgUnit)} ONLY</div></td>
        <td style="width:20%"><div class="lbl">(24) Freight payable at</div><div class="val">${esc(c.freightPayableAt)}</div></td>
        <td style="width:18%"><div class="lbl">(25) No. of original B(s)/L</div><div class="val">${esc(c.originals)}</div></td>
        <td><div class="lbl">(26) Place and date of issue</div><div class="val">${esc(c.issuePlace)}<br>${fmtDate(c.issueDate)}</div></td></tr>
    <tr><td colspan="2" class="small" style="height:30mm">Received by the Carrier from the Shipper in apparent good order and condition (unless otherwise noted herein) the total number or quantity of Containers or other packages or units indicated above stated by the Shipper to comprise the Goods specified above for transportation subject to all the terms hereof. Weight, measure, marks, numbers, quality, contents and value are as declared by the Shipper and unknown to the Carrier. (SAMPLE DOCUMENT - FICTITIOUS PARTIES - FOR SOFTWARE TESTING ONLY)</td>
        <td colspan="2"><div class="lbl">(27) Signed for the carrier</div><div class="sig" style="margin-top:4mm">${esc({ C02: 'M. Schreiber', C05: 'Tran Minh Duc' }[c.id] || 'Authorized')}</div><div class="small">AS AGENT FOR THE CARRIER ${esc(c.originAgent.name)}</div></td></tr>
  </table>
  <div class="onboard" style="left:88mm; top:150mm">SHIPPED ON BOARD<br>${fmtDate(c.onBoard)}</div>
</div>`;
  return wrap(`HBL ${c.hblNo}`, css, body);
}

// ============================================================ House AWB (IATA 600a layout)
function renderHAWB(c, FORWARDER_KR) {
  const t = totals(c);
  const vol = c.dims.reduce((a, d) => a + (d.l * d.w * d.h * d.n) / 1e6, 0);
  const volW = c.dims.reduce((a, d) => a + (d.l * d.w * d.h * d.n) / 6000, 0);
  const chg = Math.ceil(Math.max(t.gw, volW) * 2) / 2;
  const check = c.mawbCheckOverride ?? awbCheckDigit(c.mawbSerial);
  const mawb = `${c.mawbPrefix}-${c.mawbSerial.slice(0, 4)} ${c.mawbSerial.slice(4)}${check}`;
  const css = `
  .page { padding: 8mm 9mm; }
  td { padding: 1mm 1.4mm; }
  .lbl { font-size: 5.9pt; margin-bottom: .6mm; }
  .val { font-size: 8.2pt; }
  .top { display:flex; justify-content:space-between; font-family:'Courier New',monospace; font-weight:700; font-size:10.5pt; margin-bottom:1.5mm; }
  .rate th { font-size:5.8pt; font-weight:400; padding:.8mm; }
  .rate td { height: 46mm; font-family:'Courier New',monospace; font-size:8.2pt; font-weight:600; }
  .chg td { height: 7.5mm; }`;
  const body = `<div class="page">
  <div class="top"><span>${esc(mawb.split('-')[0])} &nbsp; ${esc(c.depCode)} &nbsp; ${esc(mawb.split('-')[1])}</span><span>HAWB NO. ${esc(c.hblNo)}</span></div>
  <table>
    <tr><td style="width:50%"><div class="lbl">Shipper's Name and Address &nbsp;&nbsp;&nbsp;&nbsp; Shipper's Account Number</div><div class="val">${esc(c.shipper.name)}<br>${br(c.shipper.addr)}<br>${esc(c.shipper.tel)}</div></td>
        <td colspan="2"><div class="lbl">Not Negotiable</div><div style="font-size:12pt;font-weight:800">House Air Waybill</div><div class="lbl">Issued by</div><div class="val">${esc(c.originAgent.name)}<br>${br(c.originAgent.addr)}</div><div class="small" style="margin-top:1mm">Copies 1, 2 and 3 of this Air Waybill are originals and have the same validity.</div></td></tr>
    <tr><td><div class="lbl">Consignee's Name and Address &nbsp;&nbsp;&nbsp;&nbsp; Consignee's Account Number</div><div class="val">${esc(c.hawbConsigneeName || c.consignee.name)}<br>${br(c.consignee.addr)}<br>${esc(c.consignee.tel)}</div></td>
        <td colspan="2" class="small">It is agreed that the goods described herein are accepted in apparent good order and condition (except as noted) for carriage SUBJECT TO THE CONDITIONS OF CONTRACT ON THE REVERSE HEREOF. THE SHIPPER'S ATTENTION IS DRAWN TO THE NOTICE CONCERNING CARRIER'S LIMITATION OF LIABILITY. (SAMPLE DOCUMENT - FICTITIOUS PARTIES - FOR SOFTWARE TESTING ONLY)</td></tr>
    <tr><td><div class="lbl">Issuing Carrier's Agent Name and City</div><div class="val">${esc(c.originAgent.name)}<br>${esc(c.originAgent.city)}</div></td>
        <td colspan="2" rowspan="2"><div class="lbl">Accounting Information</div><div class="val">FREIGHT ${esc(c.freightTerm)}<br>MAWB: ${esc(mawb)}<br>NOTIFY: ${esc(c.notify)}<br>DELIVERY AGENT: ${esc(FORWARDER_KR.name)}</div></td></tr>
    <tr><td style="padding:0"><table class="noB"><tr><td style="width:50%;border-right:0.8pt solid #000"><div class="lbl">Agent's IATA Code</div><div class="val">${esc(c.originAgent.iata)}</div></td><td><div class="lbl">Account No.</div><div class="val">&nbsp;</div></td></tr></table></td></tr>
    <tr><td><div class="lbl">Airport of Departure (Addr. of First Carrier) and Requested Routing</div><div class="val">${esc(c.departure)}</div></td>
        <td style="width:25%"><div class="lbl">Reference Number</div><div class="val">${esc(c.invoiceNo)}</div></td><td><div class="lbl">Optional Shipping Information</div><div class="val">&nbsp;</div></td></tr>
  </table>
  <table style="margin-top:-0.8pt">
    <tr><td style="width:7%"><div class="lbl">To</div><div class="val">${esc(c.destCode)}</div></td><td style="width:16%"><div class="lbl">By First Carrier</div><div class="val">${esc(c.airline)}</div></td><td style="width:6%"><div class="lbl">to</div></td><td style="width:6%"><div class="lbl">by</div></td><td style="width:6%"><div class="lbl">to</div></td><td style="width:6%"><div class="lbl">by</div></td>
        <td style="width:7%"><div class="lbl">Currency</div><div class="val">${esc(c.currency)}</div></td><td style="width:5%"><div class="lbl">CHGS Code</div><div class="val">CC</div></td>
        <td style="width:9%"><div class="lbl">WT/VAL PPD | COLL</div><div class="val">&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;X</div></td><td style="width:9%"><div class="lbl">Other PPD | COLL</div><div class="val">&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;X</div></td>
        <td><div class="lbl">Declared Value for Carriage</div><div class="val">NVD</div></td><td><div class="lbl">Declared Value for Customs</div><div class="val">NCV</div></td></tr>
    <tr><td colspan="2"><div class="lbl">Airport of Destination</div><div class="val">${esc(c.destination)}</div></td><td colspan="4"><div class="lbl">Requested Flight/Date</div><div class="val">${esc(c.flight)}/${esc(c.flightDate)}</div></td>
        <td colspan="2"><div class="lbl">Amount of Insurance</div><div class="val">NIL</div></td><td colspan="4" class="small">INSURANCE - If carrier offers insurance and such insurance is requested, indicate amount to be insured in figures in box marked "Amount of Insurance".</td></tr>
    <tr><td colspan="12"><div class="lbl">Handling Information</div><div class="val">${esc(c.handling)}</div></td></tr>
  </table>
  <table class="rate" style="margin-top:-0.8pt">
    <tr><th style="width:8%">No. of Pieces RCP</th><th style="width:10%">Gross Weight</th><th style="width:4%">kg lb</th><th style="width:7%">Rate Class</th><th style="width:9%">Commodity Item No.</th><th style="width:10%">Chargeable Weight</th><th style="width:9%">Rate / Charge</th><th style="width:10%">Total</th><th>Nature and Quantity of Goods (incl. Dimensions or Volume)</th></tr>
    <tr><td class="c">${t.pkgs}</td><td class="r">${n(t.gw, 1)}</td><td class="c">K</td><td class="c">Q</td><td></td><td class="r">${n(chg, 1)}</td><td class="r">AS<br>AGREED</td><td class="r">AS<br>AGREED</td>
        <td>${br(c.hblDescription)}<br><br>DIMS (CM):<br>${c.dims.map((d) => `${d.l}X${d.w}X${d.h}/${d.n}`).join('<br>')}<br>VOL: ${n(vol, 3)} M3</td></tr>
  </table>
  <table class="chg" style="margin-top:-0.8pt">
    <tr><td style="width:18%"><div class="lbl">Prepaid &nbsp;&nbsp; Weight Charge &nbsp;&nbsp; Collect</div><div class="val c">AS AGREED</div></td><td rowspan="5"><div class="lbl">Other Charges</div><div class="val">&nbsp;</div></td></tr>
    <tr><td><div class="lbl">Valuation Charge</div></td></tr>
    <tr><td><div class="lbl">Tax</div></td></tr>
    <tr><td><div class="lbl">Total Other Charges Due Agent</div></td></tr>
    <tr><td><div class="lbl">Total Other Charges Due Carrier</div></td></tr>
    <tr><td><div class="lbl">Total Prepaid &nbsp;&nbsp;&nbsp; Total Collect</div><div class="val c">AS AGREED</div></td>
        <td style="height:15mm"><div class="small">Shipper certifies that the particulars on the face hereof are correct and that insofar as any part of the consignment contains dangerous goods, such part is properly described by name and is in proper condition for carriage by air according to the applicable Dangerous Goods Regulations.</div><div class="sig c">K. Bauer</div><div class="lbl c">Signature of Shipper or his Agent</div></td></tr>
    <tr><td></td><td><div style="display:flex;justify-content:space-between"><span class="val">${fmtDate(c.issueDate)}</span><span class="val">${esc(c.issuePlace)}</span><span class="sig" style="font-size:12pt">J. Vogel</span></div><div class="lbl">Executed on (date) &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; at (place) &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; Signature of Issuing Carrier or its Agent</div></td></tr>
  </table>
  <div class="top" style="margin-top:1.5mm;font-size:9pt"><span>ORIGINAL 3 (FOR SHIPPER)</span><span>HAWB NO. ${esc(c.hblNo)}</span></div>
</div>`;
  return wrap(`HAWB ${c.hblNo}`, css, body);
}

// ============================================================ Ground truth (what a correct extractor should read)
function groundTruth(c) {
  const t = totals(c); const f = c.mode === 'SEA' ? hblFigures(c) : { pkgs: t.pkgs, gw: t.gw, cbm: t.cbm, pkgUnit: t.pkgUnit };
  const gt = {
    case_id: c.id, title: c.title, mode: c.mode, load_type: c.load,
    transport_doc: {
      type: c.mode === 'AIR' ? 'HAWB' : 'HBL', form: c.hblForm, house_no: c.hblNo,
      master_no: c.mode === 'AIR' ? `${c.mawbPrefix}-${c.mawbSerial}${c.mawbCheckOverride ?? awbCheckDigit(c.mawbSerial)}` : c.mblNo,
      shipper: c.shipper.name, consignee: c.hawbConsigneeName || c.consignee.name, notify: c.notify,
      vessel_or_flight: c.mode === 'AIR' ? `${c.flight}/${c.flightDate}` : `${c.vessel} ${c.voyage}`,
      port_of_loading: c.mode === 'AIR' ? c.depCode : c.polCode, port_of_discharge: c.mode === 'AIR' ? c.destCode : c.podCode,
      on_board_date: c.onBoard, eta: c.eta,
      packages: f.pkgs, package_unit: f.pkgUnit, gross_weight_kg: f.gw, measurement_cbm: Number(f.cbm.toFixed(3)),
      containers: (c.containers || []).map((x) => ({ no: containerNo(x), seal: x.seal, type: x.type })),
      description: c.hblDescription.join(' '),
      dangerous_goods_declared: false,
    },
    commercial_invoice: { no: c.invoiceNo, date: c.invoiceDate, incoterms: c.incoterms, currency: c.currency, total_amount: Number(t.amount.toFixed(2)), consignee: c.consignee.name, origin: c.origin,
      items: c.items.map((i) => ({ desc: i.desc, hs: i.hs, qty: i.qty, unit: i.unit, unit_price: i.price, amount: Number((i.qty * i.price).toFixed(2)) })) },
    packing_list: { packages: t.pkgs, package_unit: t.pkgUnit, net_weight_kg: t.nw, gross_weight_kg: t.gw, measurement_cbm: Number(t.cbm.toFixed(3)) },
    dangerous_goods: c.dg || null,
    injected_errors: c.injectedErrors,
  };
  return gt;
}
