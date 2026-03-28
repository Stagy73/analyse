# Reddit Outreach Bot

Dashboard de veille Reddit + génération de réponses pour le marketing de contenu.

## Architecture

```
reddit-bot/
├── backend/
│   ├── main.py        → FastAPI (toutes les routes)
│   ├── scraper.py     → Scraping PRAW (API officielle Reddit)
│   ├── classifier.py  → Détection d'intention + scoring
│   ├── generator.py   → Génération de réponses (templates + Claude AI)
│   ├── poster.py      → Envoi sur Reddit (avec mode simulation)
│   └── database.py    → SQLite async (aiosqlite)
├── frontend/
│   ├── index.html     → Dashboard SPA
│   ├── style.css      → UI sombre
│   └── app.js         → Logique frontend
├── config/
│   └── .env.example   → Template de configuration
├── data/
│   └── database.db    → Base SQLite (auto-créée)
├── logs/              → Logs rotatifs (14j)
├── run.py             → Point d'entrée
├── install.sh         → Script installation VPS
└── requirements.txt
```

## Installation VPS (Ubuntu 24.04)

```bash
# Cloner / uploader le projet
cd /opt
git clone ... reddit-bot   # ou scp -r reddit-bot root@IP:/opt/

cd reddit-bot
chmod +x install.sh
./install.sh

# Configurer
nano config/.env

# Démarrer
systemctl start reddit-bot
systemctl status reddit-bot

# Voir les logs
journalctl -u reddit-bot -f
```

## Installation locale (dev)

```bash
python3 -m venv venv
source venv/bin/activate      # Windows : venv\Scripts\activate
pip install -r requirements.txt

cp config/.env.example config/.env
nano config/.env              # Remplir les credentials

python run.py --reload        # Hot reload
# → http://localhost:8000
```

## Configuration Reddit API

1. Aller sur https://www.reddit.com/prefs/apps
2. Cliquer **"Create App"**
3. Type : **script**
4. Redirect URI : `http://localhost:8080`
5. Copier `client_id` (sous le nom) et `client_secret`
6. Remplir `config/.env`

```env
REDDIT_CLIENT_ID=abc123
REDDIT_CLIENT_SECRET=xyz789secret
REDDIT_USER_AGENT=OutreachBot/1.0 by /u/moncompte
REDDIT_USERNAME=moncompte
REDDIT_PASSWORD=monmotdepasse
```

## Claude AI (optionnel)

Pour des réponses générées par IA plutôt que par templates :

```env
ANTHROPIC_API_KEY=sk-ant-...
```

Puis cocher "Utiliser Claude AI" dans l'interface avant de générer.

## Mode simulation

Par défaut `SIMULATION_MODE=true` — aucun post réel n'est envoyé.
Les réponses sont marquées "postées" dans la DB mais pas envoyées à Reddit.

Désactiver dans les Paramètres du dashboard ou dans `.env`.

## API endpoints

| Méthode | Route | Description |
|---------|-------|-------------|
| GET | /api/status | Statut + auth Reddit |
| GET | /api/posts | Liste des posts |
| POST | /api/scrape | Scraping (background) |
| POST | /api/scrape/sync | Scraping (synchrone) |
| POST | /api/generate | Générer 3 variantes |
| PUT | /api/replies/{id} | Modifier une réponse |
| POST | /api/post | Poster une réponse |
| GET | /api/settings | Lire paramètres |
| POST | /api/settings | Sauvegarder paramètres |
| GET | /api/stats | Statistiques |
| GET | /api/logs | Logs d'actions |

## Bonnes pratiques

- Garder `max_replies_per_day ≤ 5` les premières semaines
- Toujours lire et modifier la réponse avant de poster
- Éviter de poster dans les mêmes subreddits trop souvent
- Varier les variantes (ne pas toujours utiliser "subtle")
- Le mode simulation est votre meilleur ami pour tester

## Dépannage

**"REDDIT_CLIENT_ID non configuré"** → Vérifier config/.env et redémarrer

**"Mode read-only"** → USERNAME/PASSWORD manquants — OK pour scraper, pas pour poster

**Rate limit Reddit** → Normal, PRAW gère automatiquement. Attendre et réessayer.

**Port 8000 occupé** → `python run.py --port 8001`
