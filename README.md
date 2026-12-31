# Conventionné ou non

Application locale permettant de rechercher le secteur conventionnel d’un médecin à partir de son nom, de son prénom et de sa ville, à partir des données publiques de l’[Annuaire santé Ameli](https://www.data.gouv.fr/datasets/annuaire-sante-ameli).

## Prérequis

- Python 3.10 ou supérieur
- Aucune dépendance externe

## Importer les données

Pour télécharger et importer le fichier officiel le plus récent :

```bash
python -m conventionne import --db conventionne.db
```

Pour importer un fichier CSV Ameli déjà téléchargé :

```bash
python -m conventionne import --csv liste-ps.csv --db conventionne.db
```

## Lancer l’application

```bash
python -m conventionne serve --db conventionne.db --port 8000
```

Ouvrir ensuite [http://127.0.0.1:8000](http://127.0.0.1:8000).

La recherche est insensible à la casse et aux accents. Si plusieurs médecins correspondent exactement, l’application affiche tous les candidats au lieu de choisir à leur place.

## Recherche en ligne de commande

```bash
python -m conventionne search --db conventionne.db --nom DUPONT --prenom JEAN --ville PARIS
```

## Tests

```bash
python -m unittest discover -s tests -v
```

## Limites

- La recherche par RPPS n’est pas disponible dans les données Ameli publiques.
- Une absence de résultat ou une donnée manquante affiche « Non déterminé », jamais une conclusion inventée.
- Les données sont périodiquement mises à jour par l’Assurance Maladie ; l’application indique la date de la source importée.
- L’application écoute uniquement sur `127.0.0.1` et reste locale.
