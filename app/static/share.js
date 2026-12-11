// Share menu on the results page: a real PDF of the result, saved, sent by email or to other apps.
// The PDF is made in the browser (jsPDF), so nothing is sent to our server.
const PDF_NAME = "London rent check.pdf";
const INK = [29, 35, 48];
const GREY = [91, 100, 117];
const VERDICT_COLOURS = { "Under priced": [31, 138, 76], "Fairly priced": [47, 91, 211], "Over priced": [194, 65, 12] };

function resultPdf(a, market) {
  const doc = new window.jspdf.jsPDF({ unit: "mm", format: "a4" });
  const left = 20;
  const width = 170;
  let y = 24;
  const write = (text, size = 11, style = "normal", colour = INK) => {
    doc.setFont("helvetica", style);
    doc.setFontSize(size);
    doc.setTextColor(...colour);
    const lines = doc.splitTextToSize(text, width);
    doc.text(lines, left, y);
    y += lines.length * size * 0.45 + 3;
  };
  const i = a.input;
  write("London Rental Market Analyzer", 18, "bold", [47, 91, 211]);
  write(`${i.borough} · ${i.room_type} · ${plural(i.accommodates, "guest")} · ${plural(i.bedrooms, "bedroom")}`, 10, "normal", GREY);
  y += 2;
  write(a.verdict, 22, "bold", VERDICT_COLOURS[a.verdict] || INK);
  write(a.message);
  y += 3;
  const rows = [
    ["Your price per night", pounds(a.current_price)],
    ["Market estimate", pounds(a.predicted_price)],
    ["Difference from estimate", `${a.difference_pct > 0 ? "+" : ""}${a.difference_pct}%`],
    ["Fair range", `${pounds(a.fair_low)} to ${pounds(a.fair_high)}`],
  ];
  doc.setFontSize(11);
  for (const [label, value] of rows) {
    doc.setFont("helvetica", "normal");
    doc.setTextColor(...GREY);
    doc.text(label, left, y);
    doc.setFont("helvetica", "bold");
    doc.setTextColor(...INK);
    doc.text(value, left + 70, y);
    y += 7;
  }
  // The same range bar as the page: grey track, blue fair range, dark marker for the user's price
  y += 6;
  const low = Math.min(a.fair_low, a.current_price) * 0.85;
  const high = Math.max(a.fair_high, a.current_price) * 1.15;
  const x = (value) => left + ((value - low) / (high - low)) * width;
  doc.setFillColor(225, 229, 236);
  doc.roundedRect(left, y, width, 3, 1.5, 1.5, "F");
  doc.setFillColor(160, 180, 235);
  doc.roundedRect(x(a.fair_low), y, x(a.fair_high) - x(a.fair_low), 3, 1.5, 1.5, "F");
  doc.setFillColor(...INK);
  doc.rect(x(a.current_price) - 0.5, y - 3, 1, 9, "F");
  doc.setFontSize(9);
  doc.text(`You: ${pounds(a.current_price)}`, x(a.current_price), y - 5, { align: "center" });
  y += 16;
  if (market) {
    write(`The median listing in ${market.borough} costs ${pounds(market.median_price)} a night, based on `
      + `${market.listings.toLocaleString()} listings in the ${market.snapshot_date} snapshot.`, 10);
  }
  write(`Model: ${a.model_version} · Analysed ${a.created_at.replace("T", " ")}`, 9, "normal", GREY);
  write("This estimate is a guide based on similar listings, not a guarantee. "
    + "Please use it alongside your own judgement.", 9, "normal", GREY);
  return doc;
}

function setupShare(a) {
  const button = document.getElementById("share-button");
  const menu = document.getElementById("share-menu");
  const status = document.getElementById("share-status");
  let market = null;
  api(`/api/market/${encodeURIComponent(a.input.borough)}`).then((m) => { market = m; }).catch(() => {});
  const summary = `London rent check: ${a.verdict}. ${a.message}`;

  const close = () => {
    menu.hidden = true;
    button.setAttribute("aria-expanded", "false");
  };
  button.addEventListener("click", () => {
    const opening = menu.hidden;
    menu.hidden = !opening;
    button.setAttribute("aria-expanded", String(opening));
    if (opening) menu.querySelector("button").focus();
  });
  document.addEventListener("click", (event) => {
    if (!event.target.closest(".share")) close();
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !menu.hidden) {
      close();
      button.focus();
    }
  });

  function share(viaEmail) {
    const file = new File([resultPdf(a, market).output("blob")], PDF_NAME, { type: "application/pdf" });
    // The device's share sheet attaches the real PDF to Mail, Messages, WhatsApp, AirDrop and others
    if (navigator.canShare && navigator.canShare({ files: [file] })) {
      navigator.share({ files: [file], title: "London rent check", text: summary })
        .then(() => { status.textContent = ""; })
        .catch((error) => {
          if (error.name !== "AbortError") status.textContent = "Sharing did not work, so try Save as PDF.";
        });
      return;
    }
    resultPdf(a, market).save(PDF_NAME);
    if (viaEmail) {
      status.textContent = "This browser cannot attach files, so the PDF was downloaded. Attach it to the email.";
      window.location.href = `mailto:?subject=${encodeURIComponent(`London rent check: ${a.verdict}`)}`
        + `&body=${encodeURIComponent(`${summary}\n\nThe full result is in the attached PDF.`)}`;
    } else {
      status.textContent = "This browser cannot share files, so the PDF was downloaded instead.";
    }
  }

  menu.addEventListener("click", (event) => {
    const item = event.target.closest("button");
    if (!item) return;
    close();
    if (item.id === "share-pdf") {
      resultPdf(a, market).save(PDF_NAME);
      status.textContent = "Saved as PDF.";
    } else {
      share(item.id === "share-email");
    }
  });
  document.getElementById("result-actions").hidden = false;
}
