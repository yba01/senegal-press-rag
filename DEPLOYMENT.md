# Déploiement public

Guide autonome pour publier le frontend Vue sur Vercel et l’API FastAPI sur Render Free. Le code métier du RAG ne change pas pour le déploiement : l’index FAISS v1 est livré dans l’image, et le calcul des embeddings de requête est délégué à un endpoint distant compatible OpenAI.

## Hypothèses et points à confirmer

- Le dépôt GitHub contient les fichiers de ce projet, notamment `render.yaml` à sa racine et les artefacts versionnés `backend/artifacts/v1/`.
- L’index a été construit avec `intfloat/multilingual-e5-base` en 768 dimensions. L’API distante doit servir un modèle strictement compatible avec les mêmes poids, tokenizer et préfixe `query:`; un modèle seulement de même dimension ne suffit pas.
- Le fournisseur d’embeddings expose `POST /v1/embeddings` au format OpenAI (`{"model": "...", "input": ["..."]}`) et retourne des vecteurs de 768 valeurs.
- Les URLs et identifiants des fournisseurs Muse, Guard et embeddings, ainsi que leurs credentials, sont à obtenir auprès des fournisseurs. Ils ne sont pas fournis dans le dépôt.
- La redistribution du texte intégral du PDF au moyen de l’index commité doit être autorisée. Vérifier également que les conditions des fournisseurs autorisent cet usage.
- Le nom de modèle Guard et les routes des fournisseurs déjà configurés localement doivent être confirmés avant la démo. Le chemin Vercel/Render ne peut être rendu public sans comptes associés au dépôt GitHub.

## 1. Construire et versionner l’index

Depuis la racine du dépôt, avec Python 3.11 et le PDF original disponible à `code-presse-senegal.pdf` :

```bash
cd backend
python -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
python -m pip install -e '.[embeddings]'
python scripts/build_index.py --pdf ../code-presse-senegal.pdf --output artifacts/v1
```

Le script réutilise le pipeline d’ingestion existant. Vérifier dans `artifacts/v1/manifest.json` le modèle `intfloat/multilingual-e5-base`, la dimension `768`, le nombre d’articles attendu (233 pour la source vérifiée) et l’absence de numéros manquants ou dupliqués. Les quatre artefacts nécessaires sont `faiss.index`, `chunks.jsonl`, `manifest.json` et `ingestion_report.json`.

Après vérification des droits de publication, ajouter ces artefacts à Git :

```bash
git add artifacts/v1/faiss.index artifacts/v1/chunks.jsonl \
  artifacts/v1/manifest.json artifacts/v1/ingestion_report.json
git status --short
```

Ne pas ajouter le PDF original ni les fichiers `.env`. Le dossier `backend/artifacts/v1/` est explicitement autorisé par le `.gitignore`; les autres artefacts restent ignorés.

## 2. Déployer l’API sur Render

1. Pousser la branche contenant les fichiers de déploiement et l’index vers GitHub.
2. Dans Render, créer un **Blueprint** à partir de ce dépôt et sélectionner `render.yaml` à la racine. Le service utilise le plan Free, la région Frankfurt et l’image construite depuis `backend/Dockerfile`.
3. Renseigner les variables marquées `sync: false` dans le tableau de bord Render. Les valeurs sont des URLs/identifiants fournis par les services, jamais des valeurs à commiter :

   | Variable | Valeur |
   | --- | --- |
   | `EMBEDDING_BASE_URL` | Hôte ou chemin `/v1` du fournisseur OpenAI-compatible |
   | `EMBEDDING_API_KEY` | Clé d’accès au service d’embeddings; facultative si le fournisseur n’exige pas d’authentification |
   | `CORS_ORIGINS` | URL exacte du frontend Vercel et, pour le développement local, `http://localhost:5173` |
   | `MUSE_BASE_URL`, `MUSE_API_KEY` | URL et clé du fournisseur Muse |
   | `LLAMA_GUARD_BASE_URL`, `LLAMA_GUARD_API_KEY`, `LLAMA_GUARD_MODEL` | URL, clé et modèle du fournisseur Guard |

   `EMBEDDING_API_MODEL` est préconfiguré au nom correspondant au manifeste. Si le fournisseur emploie un identifiant différent, le remplacer seulement après avoir vérifié que le modèle correspond exactement aux embeddings de l’index.

4. Attendre la fin du build et noter l’URL `https://…onrender.com`. Le health check Render utilise `GET /health`, qui n’appelle aucun fournisseur. Vérifier ensuite `GET /api/v1/health/ready`; il doit répondre 200 après configuration des services et de l’index.

L’instance Free peut s’endormir et prendre environ une minute à redémarrer. Le disque n’est pas persistant : l’index est livré dans chaque image. Aucun cron de réveil n’est configuré.

## 3. Déployer le frontend sur Vercel

1. Importer le même dépôt dans Vercel.
2. Définir **Root Directory** sur `frontend`. `frontend/vercel.json` fixe `npm ci`, `npm run build` et le dossier de sortie `dist`.
3. Ajouter `VITE_API_URL` dans les environnements Vercel (Production et Preview si nécessaire), par exemple `https://<A_REMPLIR>.onrender.com`. Cette valeur est une URL publique, pas un secret.
4. Déployer et noter l’URL du site Vercel.
5. Ajouter cette origine exacte à `CORS_ORIGINS` dans Render, en la séparant des origines localhost par une virgule, puis redéployer l’API.

Le frontend attend jusqu’à 120 secondes pour tolérer le cold start Render. Il n’embarque pas de valeur localhost par défaut : si `VITE_API_URL` manque, une erreur explicite est affichée.

## 4. Tester Docker en local

Depuis la racine du dépôt, construire l’image (Docker Engine doit être démarré) :

```bash
docker build --platform linux/amd64 -t senegal-press-rag-api -f backend/Dockerfile backend
```

PyTorch est installé avant les dépendances applicatives depuis l’index officiel CPU; aucune wheel CUDA n’est demandée. Pour vérifier le démarrage et le health check sans credentials externes :

```bash
docker run --rm -e APP_ENV=development -p 10000:10000 senegal-press-rag-api
```

Dans un autre terminal :

```bash
curl -i http://localhost:10000/health
```

La réponse attendue est HTTP 200 avec `"index_loaded": true`. Pour tester un appel RAG complet, configurer localement les URLs et secrets dans `.env` (ne jamais les commiter), puis lancer :

```bash
docker run --rm --env-file .env -e PORT=10000 -p 10000:10000 senegal-press-rag-api
```

L’environnement local peut utiliser le modèle Sentence Transformers chargé en mémoire; en production, `APP_ENV=production` exige `EMBEDDING_BASE_URL` et n’instancie pas de modèle d’embedding local. Tester le chat :

```bash
curl -sS http://localhost:10000/api/v1/chat \
  -H 'Content-Type: application/json' \
  -d '{"question":"Quelles sont les obligations prévues par l’article 178 ?"}'
```

Avec des fournisseurs valides, la réponse doit avoir `status: "answered"`, une explication, et des références comprenant le numéro d’article et les pages. Le contenu intégral des articles ne doit pas être renvoyé dans la réponse.

## 5. Contrôles finaux

- `GET /health` : HTTP 200, indépendamment des services externes.
- `GET /api/v1/health/ready` : HTTP 200 une fois les variables requises et l’index présents.
- `GET /api/v1/sources` : manifeste v1 et 233 articles indexés.
- Chat de bout en bout : réponse concise avec article(s) et pages.
- Origine Vercel autorisée et requêtes du navigateur réussies.
- Aucun secret, PDF source, fichier `.env` ou URL de développement codée en dur dans le frontend déployé.

La disponibilité réelle des API externes, la compatibilité exacte du modèle distant avec les poids d’indexation, le build Docker et les URLs publiques doivent être validés avec les comptes et les credentials de déploiement. Aucun déploiement n’est effectué par ce guide.
