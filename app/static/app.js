// Ajout rapide (compte, fournisseur, catégorie, description) et liste de descriptions dépendante.
(function () {
  const dialogue = document.getElementById("dialogue-ajout");
  const champNom = document.getElementById("ajout-nom");
  const titre = document.getElementById("ajout-titre");
  const erreur = document.getElementById("ajout-erreur");
  let enCours = null; // {cle, select, extra}

  function ouvrirAjout(cle, select, libelle, extra) {
    enCours = { cle, select, extra };
    titre.textContent = libelle;
    champNom.value = "";
    erreur.textContent = "";
    dialogue.showModal();
    champNom.focus();
  }

  if (dialogue) {
    document.getElementById("ajout-annuler").addEventListener("click", () => dialogue.close());
    document.getElementById("form-ajout").addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const nom = champNom.value.trim();
      if (!nom || !enCours) return;
      const corps = Object.assign({ nom }, enCours.extra ? enCours.extra() : {});
      const rep = await fetch("/api/" + enCours.cle, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(corps),
      });
      const data = await rep.json();
      if (!rep.ok) { erreur.textContent = data.erreur || "Erreur"; return; }
      const sel = enCours.select;
      let opt = Array.from(sel.options).find((o) => o.value === String(data.id));
      if (!opt) {
        opt = new Option(data.nom, data.id);
        sel.add(opt);
        trierOptions(sel);
      }
      sel.value = String(data.id);
      sel.dispatchEvent(new Event("change"));
      dialogue.close();
    });
  }

  function trierOptions(sel) {
    const premiere = sel.options[0] && sel.options[0].value === "" ? sel.options[0] : null;
    const opts = Array.from(sel.options).filter((o) => o !== premiere);
    opts.sort((a, b) => a.text.localeCompare(b.text, "fr", { sensitivity: "base" }));
    opts.forEach((o) => sel.add(o));
  }

  const form = document.querySelector("form[data-saisie]");
  if (!form) return;

  const fournisseur = form.querySelector("[name=fournisseur_id]");
  const categorie = form.querySelector("[name=categorie_id]");
  const description = form.querySelector("[name=description_id]");

  async function chargerDescriptions() {
    const f = fournisseur.value, c = categorie.value;
    const actuelle = description.value;
    description.innerHTML = "";
    if (!f || !c) {
      description.add(new Option("Choisissez d'abord un fournisseur et une catégorie", ""));
      description.disabled = true;
      return;
    }
    const rep = await fetch(`/api/descriptions?fournisseur_id=${f}&categorie_id=${c}`);
    const liste = await rep.json();
    description.disabled = false;
    const facultative = form.hasAttribute("data-description-facultative");
    const vide = facultative ? "— Aucune —"
      : (liste.length ? "— Choisir —" : "Aucune description : ajoutez-en une avec +");
    description.add(new Option(vide, ""));
    liste.forEach((d) => description.add(new Option(d.nom, d.id)));
    if (liste.some((d) => String(d.id) === actuelle)) description.value = actuelle;
    else if (liste.length === 1 && !facultative) description.value = String(liste[0].id);
  }
  fournisseur.addEventListener("change", chargerDescriptions);
  categorie.addEventListener("change", chargerDescriptions);
  if (!fournisseur.value || !categorie.value) chargerDescriptions();

  form.querySelectorAll("[data-ajout]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const cle = btn.dataset.ajout;
      const sel = form.querySelector(`[name=${btn.dataset.cible}]`);
      if (cle === "descriptions") {
        if (!fournisseur.value || !categorie.value) {
          alert("Choisissez d'abord un fournisseur et une catégorie.");
          return;
        }
        ouvrirAjout(cle, sel, "Nouvelle description", () => ({
          fournisseur_id: fournisseur.value, categorie_id: categorie.value,
        }));
      } else {
        ouvrirAjout(cle, sel, btn.dataset.titre);
      }
    });
  });

  // Montant CHF : visible seulement pour l'EUR
  const devise = form.querySelector("[name=devise]");
  const blocChf = document.getElementById("bloc-montant-chf");
  if (devise && blocChf) {
    const maj = () => { blocChf.hidden = devise.value !== "EUR"; };
    devise.addEventListener("change", maj);
    maj();
  }
})();
