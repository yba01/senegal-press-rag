# Assistant documentaire — Code de la Presse du Sénégal

Application de consultation du Code de la Presse (loi n° 2017-27 du 13 juillet 2017). Le dépôt fournit une API FastAPI, un frontend Vue 3 et un pipeline d’ingestion PDF. L’assistant est documentaire, ne couvre que le PDF fourni et ne constitue pas un avis juridique.

## Pré-requis

- Python 3.10 ou plus récent ;
- Node.js 20 ou plus récent ;
- le PDF source `code-presse-senegal.pdf` à la racine (ou un chemin défini par `PDF_PATH`) ;
- une clé Google Gemini pour `gemini-flash-lite-latest` et une clé Groq pour `openai/gpt-oss-safeguard-20b`. Les deux modèles sont appelés par leurs API hébergées.

Le PDF d’origine est ignoré par Git : son statut de redistribution doit être confirmé avant publication. Aucun endpoint ni credential n’est fourni dans le dépôt. Le backend échoue de manière fermée si le Guard ou le générateur n’est pas configuré.

## Installation locale

```bash
cp .env.example .env
cd backend
python -m venv .venv
. .venv/bin/activate
pip install -e '.[dev]'
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -e '.[embeddings]'
python scripts/ingest_pdf.py
uvicorn app.main:app --reload
```

Gemini utilise l’endpoint OpenAI-compatible de Google (`https://generativelanguage.googleapis.com/v1beta/openai`) et le Guard utilise Groq (`https://api.groq.com/openai/v1`). Le Guard renvoie un verdict JSON séparant le message utilisateur et la réponse. `gemini-2.5-flash` n’est plus disponible pour ce projet; la configuration utilise `gemini-flash-lite-latest`, vérifié avec l’API Gemini. PyTorch est installé séparément depuis l’index officiel CPU afin d’éviter les grandes dépendances CUDA sur les environnements CPU. L’extra `embeddings` contient Sentence Transformers et s’installe après PyTorch. `pip install -e '.[dev]'` installe le socle API et les outils de développement, mais la recherche dense locale et l’ingestion nécessitent aussi l’extra `embeddings`.

Les modèles `intfloat/multilingual-e5-base` et `BAAI/bge-reranker-v2-m3` sont téléchargés lors de l’indexation et de la première recherche. Le pipeline écrit `faiss.index`, `chunks.jsonl`, `manifest.json` et `ingestion_report.json` dans `backend/artifacts/v1/`. Il arrête l’ingestion si aucun texte/article n’est extrait. Les gros articles sont découpés sans mélanger les numéros d’article. L’extraction vérifiée sur le PDF fourni détecte 58 pages et 233 articles, sans doublon ni numéro manquant ; l’index vectoriel doit encore être construit par la commande d’ingestion.

Configurer ensuite `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, `LLAMA_GUARD_BASE_URL`, `LLAMA_GUARD_API_KEY` et `LLAMA_GUARD_MODEL` dans `.env`. `LLM_API_KEY` est une clé Gemini; `LLAMA_GUARD_API_KEY` est une clé Groq. Les clés restent locales ou dans les variables du fournisseur d’hébergement; ne jamais les commiter. Les services d’inférence peuvent appliquer quotas et tarifs.

Dans un autre terminal :

```bash
cd frontend
npm install
npm run dev
```

Pour pointer vers un backend distant, définir `VITE_API_URL` au moment du build. Cette variable est publique et ne doit jamais contenir de secret. En local, la renseigner dans `frontend/.env.local`.

## API

- `GET /health` : disponibilité, sans exposer de configuration secrète.
- `GET /api/v1/health/ready` : index et fournisseurs configurés.
- `GET /api/v1/sources` : informations calculées depuis le manifeste.
- `GET /api/v1/articles/{article_number}` : passages d’un article indexé.
- `POST /api/v1/chat` : recherche et réponse modérée avant affichage.

Swagger est disponible sur `/docs`. En local, le retrieval combine FAISS dense et BM25 lexical par fusion de rangs. Sur Render Free, `DENSE_RETRIEVAL_ENABLED=false` désactive le calcul dense et conserve BM25 seul : aucun fournisseur d’embeddings ni modèle lourd n’est nécessaire, mais les formulations sémantiquement éloignées peuvent être moins bien retrouvées. La réponse est modérée avant affichage et transmet trois passages au maximum au générateur. L’API limite la génération à 300 tokens et demande une réponse en deux phrases maximum ; les références d’articles et de pages sont ajoutées par le backend depuis les métadonnées. Le chat ne renvoie pas le texte intégral des articles.

## Démo en ligne

- Frontend Vercel : `<A_REMPLIR>`
- API Render : `<A_REMPLIR>`

Le dépôt contient les configurations de déploiement, mais ces URLs ne seront actives qu’après la création des services Vercel/Render et la configuration des fournisseurs externes. Consulter [DEPLOYMENT.md](./DEPLOYMENT.md) pour les étapes et variables requises.

## Tests et déploiement

```bash
cd backend
pytest
```

Frontend : `cd frontend && npm run build`. Une démo publique est prévue avec le frontend sur Vercel et l’API Docker sur Render. L’index FAISS versionné est inclus dans Git; le service ne télécharge ni le modèle d’embedding ni le PDF au démarrage. En production, BM25 est utilisé seul afin de ne pas dépendre de crédits d’inférence.

Voir [DEPLOYMENT.md](./DEPLOYMENT.md) pour les étapes de publication, les variables à configurer, les vérifications et les limites connues.

Les services externes, les performances du Guard en français, les seuils de retrieval et la latence n’ont pas été certifiés. Évaluer les endpoints et constituer le jeu annoté avant de présenter la démo comme prête à l’emploi.
