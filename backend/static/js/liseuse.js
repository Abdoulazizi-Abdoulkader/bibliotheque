// Liseuse PDF : une page à la fois dans un <canvas>, pdf.js embarqué (static/vendor/pdfjs).
// Les adresses viennent du gabarit par json_script ; rien n'est pris dans l'URL de la page.
const donnees = JSON.parse(document.getElementById("liseuse-donnees").textContent);
const canvas = document.getElementById("page");
const etat = document.getElementById("etat");
const champNumero = document.getElementById("numero");
const total = document.getElementById("total");
const texte = document.getElementById("texte");

let documentPdf = null;
let numero = 1;
let zoom = 1;
let rendu = null;
let pdfjs = null;
let coucheTexte = null;

canvas.addEventListener("contextmenu", (e) => e.preventDefault());
texte.addEventListener("contextmenu", (e) => e.preventDefault());
// Lecture seule : la couche de texte reste lue par les lecteurs d'écran, mais ne se sélectionne pas.
if (donnees.lecture_seule) texte.classList.add("non-selectionnable");

async function afficher() {
  if (!documentPdf) return;
  const page = await documentPdf.getPage(numero);
  // Largeur offerte par la page (pas celle du cadre .page-pdf, qui prend la taille du canvas).
  const zone = canvas.closest("main");
  const marges = parseFloat(getComputedStyle(zone).paddingLeft) + parseFloat(getComputedStyle(zone).paddingRight);
  const largeur = Math.min(zone.clientWidth - marges, 1200);
  const base = page.getViewport({ scale: 1 });
  const echelle = (largeur / base.width) * zoom;
  const vue = page.getViewport({ scale: echelle * (window.devicePixelRatio || 1) });
  canvas.width = vue.width;
  canvas.height = vue.height;
  canvas.style.width = `${vue.width / (window.devicePixelRatio || 1)}px`;
  if (rendu) rendu.cancel();
  rendu = page.render({ canvasContext: canvas.getContext("2d"), viewport: vue });
  try {
    await rendu.promise;
  } catch (e) {
    if (e && e.name === "RenderingCancelledException") return;
    throw e;
  }
  champNumero.value = numero;
  // Texte de la page pour les lecteurs d'écran (RGAA 13.3), aligné sur l'image en pixels CSS.
  if (coucheTexte) coucheTexte.cancel();
  texte.replaceChildren();
  texte.style.setProperty("--total-scale-factor", echelle);
  coucheTexte = new pdfjs.TextLayer({
    textContentSource: page.streamTextContent(),
    container: texte,
    viewport: page.getViewport({ scale: echelle }),
  });
  try {
    await coucheTexte.render();
  } catch (e) {
    if (!(e && e.name === "AbortException")) console.error(e);
  }
  etat.textContent = `Page ${numero} sur ${documentPdf.numPages}`;
}

function aller(n) {
  if (!documentPdf) return;
  numero = Math.max(1, Math.min(documentPdf.numPages, n));
  afficher();
}

document.getElementById("precedente").addEventListener("click", () => aller(numero - 1));
document.getElementById("suivante").addEventListener("click", () => aller(numero + 1));
document.getElementById("zoomer").addEventListener("click", () => { zoom = Math.min(zoom * 1.25, 4); afficher(); });
document.getElementById("dezoomer").addEventListener("click", () => { zoom = Math.max(zoom / 1.25, 0.25); afficher(); });
champNumero.addEventListener("change", () => aller(parseInt(champNumero.value, 10) || 1));
document.addEventListener("keydown", (e) => {
  if (e.target === champNumero) return;
  if (e.key === "ArrowLeft") aller(numero - 1);
  if (e.key === "ArrowRight") aller(numero + 1);
});
let attente = null;
window.addEventListener("resize", () => { clearTimeout(attente); attente = setTimeout(afficher, 200); });

try {
  pdfjs = await import(donnees.pdfjs);
  pdfjs.GlobalWorkerOptions.workerSrc = donnees.worker;
  documentPdf = await pdfjs.getDocument({ url: donnees.url, disableRange: false, disableStream: true }).promise;
  total.textContent = documentPdf.numPages;
  champNumero.max = documentPdf.numPages;
  await afficher();
} catch (e) {
  etat.textContent = "Impossible d'afficher ce document. Réessayez plus tard ou adressez-vous à la bibliothèque.";
  console.error(e);
}
