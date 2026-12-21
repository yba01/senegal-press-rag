# Déploiement public

Guide autonome pour publier le frontend Vue sur Vercel et l’API FastAPI sur Render Free. Pour éviter les coûts d’inférence, Render exécute la recherche lexicale BM25 seule : aucun endpoint d’embeddings ni modèle d’embedding n’est chargé en production. Cette configuration réduit le rappel sémantique par rapport à la recherche hybride locale.

## Hypothèses et points à confirmer

- Le dépôt GitHub contient les fichiers de ce projet, notamment `render.yaml` à sa racine et les artefacts versionnés `backend/artifacts/v1/`.
- Le manifeste de l’index correspond à `intfloat/multilingual-e5-base` en 768 dimensions. L’index FAISS reste livré et vérifié, mais la recherche dense est désactivée sur Render par `DENSE_RETRIEVAL_ENABLED=false`.
- Gemini 2.5 Flash est appelé via l’API Gemini de Google et GPT-OSS-Safeguard 20B via l’API Groq; Render n’héberge aucun modèle. Les clés Google et Groq doivent être configurées dans Render et ne jamais être commitées.
- La redistribution du texte intégral du PDF au moyen de l’index commité doit être autorisée. Vérifier également que les conditions des fournisseurs autorisent cet usage.
- Les noms de modèles et routes sont configurés ci-dessous; les clés et l’accès effectif aux modèles doivent encore être validés avec les comptes fournisseurs. Le chemin Vercel/Render ne peut être rendu public sans comptes associés au dépôt GitHub.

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
3. Renseigner les deux clés marquées `sync: false` dans le tableau de bord Render :

   | Variable | Valeur |
   | --- | --- |
   | `LLM_API_KEY` | Clé Gemini Google |
   | `LLAMA_GUARD_API_KEY` | Clé Groq |

   Le Blueprint fixe les URLs et modèles fournisseur et autorise l’origine `https://senegal-press-rag-zo25.vercel.app` dans CORS.

   `DENSE_RETRIEVAL_ENABLED=false` est préconfiguré pour Render. Aucune clé Hugging Face ni aucun crédit d’embedding n’est nécessaire.

   Le Secret File nommé `.env` sert aux clés `LLM_API_KEY` (Google) et `LLAMA_GUARD_API_KEY` (Groq). Le service Render monte ce fichier sous `/etc/secrets/.env`. Les URL, identifiants de modèles et paramètres de runtime proviennent des variables Render définies par le Blueprint; les anciennes valeurs de ces paramètres dans le Secret File sont ignorées.

4. Attendre la fin du build et noter l’URL `https://…onrender.com`. Le health check Render utilise `GET /health`, qui n’appelle aucun fournisseur. Vérifier ensuite `GET /api/v1/health/ready`; il doit répondre 200 après configuration des services et de l’index.

Les APIs hébergées peuvent appliquer des quotas et des frais. Vérifier les conditions et tarifs Google/Groq avant d’utiliser la démo. `gemini-2.5-flash` renvoie 404 pour ce projet; `gemini-flash-lite-latest` a répondu 200 lors du test local.

L’instance Free peut s’endormir et prendre environ une minute à redémarrer. Le disque n’est pas persistant : l’index est livré dans chaque image. Aucun cron de réveil n’est configuré.

## 3. Déployer le frontend sur Vercel

1. Importer le même dépôt dans Vercel.
2. Définir **Root Directory** sur `frontend`. `frontend/vercel.json` fixe `npm ci`, `npm run build` et le dossier de sortie `dist`.
3. `frontend/.env.production` fournit `VITE_API_URL=https://senegal-press-rag-api.onrender.com` pour le build. Cette URL est publique, pas un secret. Vercel peut aussi la définir dans les variables d’environnement Production et Preview.
4. Déployer et noter l’URL du site Vercel.
5. Ajouter cette origine exacte à `CORS_ORIGINS` dans Render, en la séparant des origines localhost par une virgule, puis redéployer l’API.

Le frontend attend jusqu’à 120 secondes pour tolérer le cold start Render. Il n’embarque pas de valeur localhost par défaut : si `VITE_API_URL` manque, une erreur explicite est affichée.

## 4. Tester Docker en local

Depuis la racine du dépôt, construire l’image (Docker Engine doit être démarré) :

```bash
docker build --platform linux/amd64 -t senegal-press-rag-api -f backend/Dockerfile backend
```

L’image de production ne contient pas PyTorch ni Sentence Transformers : aucun modèle d’embedding n’est chargé. Pour vérifier le démarrage et le health check sans credentials externes :

```bash
docker run --rm -p 10000:10000 senegal-press-rag-api
```

Dans un autre terminal :

```bash
curl -i http://localhost:10000/health
```

La réponse attendue est HTTP 200 avec `"index_loaded": true`. Pour tester un appel RAG complet, configurer localement les URLs et secrets dans `.env` (ne jamais les commiter), puis lancer :

```bash
docker run --rm --env-file .env -e DENSE_RETRIEVAL_ENABLED=false \
  -e PORT=10000 -p 10000:10000 senegal-press-rag-api
```

Pour le chat Docker, garder `DENSE_RETRIEVAL_ENABLED=false` (y compris si `.env` le définit à `true`) et configurer les variables `LLM_*` et `LLAMA_GUARD_*`. Le retrieval en production utilise BM25 seul. Tester le chat :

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

La disponibilité réelle des API Gemini et Groq, le build Docker et les URLs publiques doivent être validés avec les comptes de déploiement. Aucun déploiement n’est effectué par ce guide.
