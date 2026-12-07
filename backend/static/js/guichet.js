// Guichet : la douchette tape le code puis « Entrée », qui envoie le formulaire.
// Ce script empêche seulement un double envoi (deux lectures rapides du même code).
document.querySelectorAll("form[data-guichet]").forEach((formulaire) => {
  formulaire.addEventListener("submit", (evenement) => {
    if (formulaire.dataset.envoye) {
      evenement.preventDefault();
      return;
    }
    formulaire.dataset.envoye = "1";
  });
});
