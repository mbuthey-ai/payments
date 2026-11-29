"""Page Rapports : synthèse, comparaisons, exports."""
from datetime import date

from flask import Blueprint, Response, render_template, request

from ..models import FAMILLES, TYPES
from ..rapports import (
    GROUPES, Filtres, comparaison_annuelle, comparaison_mensuelle, export_csv, export_xlsx,
    synthese, tableau_export,
)
from ..services import dernier_du_mois, parse_date
from .helpers import toutes_listes

bp = Blueprint("rapports", __name__, url_prefix="/rapports")

PERIODES = {
    "mois": "Mois",
    "annee": "Année",
    "libre": "Période libre",
}


def _lire_filtres(args) -> tuple[Filtres, dict]:
    aujourd_hui = date.today()
    periode = args.get("periode") or "annee"
    annee = args.get("annee", type=int) or aujourd_hui.year
    mois = args.get("mois", type=int) or aujourd_hui.month
    f = Filtres(
        compte_id=args.get("compte_id", type=int),
        fournisseur_id=args.get("fournisseur_id", type=int),
        categorie_id=args.get("categorie_id", type=int),
        type=args.get("type") if args.get("type") in TYPES else "",
        devise=args.get("devise") if args.get("devise") in ("CHF", "EUR") else "",
        statut="valide" if args.get("statut") == "valide" else "",
        mouvement=args.get("mouvement") if args.get("mouvement") in ("revenus", "transferts") else "depenses",
        famille=args.get("famille") if args.get("famille") in FAMILLES else "",
    )
    if periode == "mois":
        f.debut = date(annee, mois, 1)
        f.fin = dernier_du_mois(f.debut)
    elif periode == "libre":
        try:
            f.debut = parse_date(args.get("debut"))
            f.fin = parse_date(args.get("fin"))
        except ValueError:
            f.debut = f.fin = None
    else:
        periode = "annee"
        f.debut, f.fin = date(annee, 1, 1), date(annee, 12, 31)
    return f, {"periode": periode, "annee": annee, "mois": mois}


@bp.route("/")
def index():
    args = request.args
    vue = args.get("vue") if args.get("vue") in ("synthese", "mensuelle", "annuelle") else "synthese"
    f, choix = _lire_filtres(args)
    annee = choix["annee"]

    if vue == "synthese":
        groupe1 = args.get("groupe1") if args.get("groupe1") in GROUPES else "categorie"
        groupe2 = args.get("groupe2") if args.get("groupe2") in GROUPES and args.get("groupe2") != groupe1 else ""
        resultat = synthese(f, groupe1, groupe2 or None)
        titre = f"Synthèse par {GROUPES[groupe1].lower()}" + (f" et {GROUPES[groupe2].lower()}" if groupe2 else "")
        choix.update(groupe1=groupe1, groupe2=groupe2)
    elif vue == "mensuelle":
        annee_ref = args.get("annee_ref", type=int) or annee - 1
        resultat = comparaison_mensuelle(f, annee, annee_ref)
        titre = f"Comparaison mois par mois : {annee} contre {annee_ref}"
        choix.update(annee_ref=annee_ref)
    else:
        annee_debut = args.get("annee_debut", type=int) or annee - 4
        annee_fin = args.get("annee_fin", type=int) or annee
        resultat = comparaison_annuelle(f, annee_debut, annee_fin)
        titre = f"Comparaison année par année : {min(annee_debut, annee_fin)} à {max(annee_debut, annee_fin)}"
        choix.update(annee_debut=annee_debut, annee_fin=annee_fin)

    export = args.get("export")
    if export in ("csv", "xlsx"):
        entetes, lignes = tableau_export(resultat, "synthese" if vue == "synthese" else "comparaison", f.unite)
        nom = f"rapport-{vue}-{date.today().isoformat()}"
        if export == "csv":
            return Response(export_csv(entetes, lignes), mimetype="text/csv; charset=utf-8",
                            headers={"Content-Disposition": f'attachment; filename="{nom}.csv"'})
        return Response(
            export_xlsx(entetes, lignes, "Rapport"),
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{nom}.xlsx"'},
        )

    args_export = {k: v for k, v in args.items() if k != "export"}
    args_export["vue"] = vue
    return render_template(
        "rapports/index.html", vue=vue, f=f, choix=choix, resultat=resultat, titre=titre,
        groupes=GROUPES, periodes=PERIODES, types=TYPES, familles=FAMILLES, args_export=args_export,
        annees=list(range(date.today().year - 10, date.today().year + 2)), **toutes_listes(),
    )
