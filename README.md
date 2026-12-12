# EduMind AI

Prototype agentique de gestion du cycle d'examen et d'aide à l'apprentissage, développé lors d'un hackathon de 48 heures.

## Stack technique

- **Frontend** : Angular 18 + Tailwind CSS
- **Backend** : Python 3.11 + FastAPI
- **Base de données** : PostgreSQL 15 (Docker)
- **IA** : Z.ai et Ollama Cloud, avec fallback déterministe hors ligne

## Démarrage rapide

1. Démarrer PostgreSQL :
   ```bash
   cd database
   docker compose up -d
   ```

2. Démarrer le backend :
   ```bash
   cd backend
   cp .env.example .env
   uv run uvicorn backend.main:app --reload --port 8000
   ```

3. Démarrer le frontend :
   ```bash
   cd frontend
   ng serve
   ```

## Documentation

- [Audit baseline](docs/BASELINE_AUDIT.md)
- [Instructions partagées](docs/SHARED_BASELINE.md)
- [Décisions techniques](docs/DECISIONS.md)
- [Guide de développement](docs/DEVELOPMENT_GUIDE.md)
- [Configuration MCP](docs/MCP_SETUP.md)
- [Guide des Skills](docs/SKILLS_GUIDE.md)
- [Fournisseurs AI](docs/AI_PROVIDERS.md)
- [Rapport d'environnement](docs/ENVIRONMENT_REPORT.md)

## Règles d'équipe

1. Chaque membre développe le projet complet à partir de ce baseline.
2. Aucune division en modules par membre.
3. Réutiliser le code existant avant d'en créer du nouveau.
4. Ne jamais committer de clés API ou secrets.
