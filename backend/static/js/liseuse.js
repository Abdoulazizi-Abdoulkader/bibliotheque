// Liseuse PDF : une page à la fois dans un <canvas>, pdf.js embarqué (static/vendor/pdfjs).
// Les adresses viennent du gabarit par json_script ; rien n'est pris dans l'URL de la page.
const donnees = JSON.parse(document.getElementById("liseuse-donnees").textContent);
const canvas = document.getElementById("page");
const etat = document.getElementById("etat");
const champNumero = document.getElementById("numero");
const total = document.getElementById("total");

let documentPdf = null;
let numero = 1;
let zoom = 1;
let rendu = null;

canvas.addEventListener("contextmenu", (e) => e.preventDefault());

async function afficher() {
  if (!documentPdf) return;
  const page = await documentPdf.getPage(numero);
  const largeur = Math.min(canvas.parentElement.clientWidth, 1200);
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
  const pdfjs = await import(donnees.pdfjs);
  pdfjs.GlobalWorkerOptions.workerSrc = donnees.worker;
  documentPdf = await pdfjs.getDocument({ url: donnees.url, disableRange: false, disableStream: true }).promise;
  total.textContent = documentPdf.numPages;
  champNumero.max = documentPdf.numPages;
  etat.hidden = true;
  await afficher();
} catch (e) {
  etat.textContent = "Impossible d'afficher ce document. Réessayez plus tard ou adressez-vous à la bibliothèque.";
  console.error(e);
}
