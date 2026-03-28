#!/usr/bin/env bash
# install.sh — Installation Reddit Outreach Bot sur Ubuntu 24.04 VPS
set -e

echo "════════════════════════════════════════"
echo "  Reddit Outreach Bot — Installation"
echo "════════════════════════════════════════"

# 1. Dépendances système
echo "[1/6] Mise à jour système..."
apt-get update -qq
apt-get install -y python3 python3-pip python3-venv git curl

# 2. Virtualenv
echo "[2/6] Création virtualenv..."
python3 -m venv venv
source venv/bin/activate

# 3. Pip
echo "[3/6] Installation des dépendances Python..."
pip install --upgrade pip -q
pip install -r requirements.txt -q

# 4. Playwright (optionnel, pour le mode poster avancé)
# echo "[4/6] Installation Playwright..."
# playwright install chromium --with-deps

# 5. Config
echo "[4/6] Configuration..."
if [ ! -f "config/.env" ]; then
    cp config/.env.example config/.env
    echo "  → config/.env créé. Éditer avec vos credentials Reddit !"
fi

mkdir -p data logs

# 6. Service systemd
echo "[5/6] Création du service systemd..."
CURRENT_DIR=$(pwd)
cat > /etc/systemd/system/reddit-bot.service << EOF
[Unit]
Description=Reddit Outreach Bot
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=${CURRENT_DIR}
ExecStart=${CURRENT_DIR}/venv/bin/python run.py
Restart=always
RestartSec=10
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable reddit-bot

echo "[6/6] Installation terminée !"
echo ""
echo "╔══════════════════════════════════════════╗"
echo "║  ÉTAPES SUIVANTES :                      ║"
echo "║                                          ║"
echo "║  1. Éditer config/.env                   ║"
echo "║     → REDDIT_CLIENT_ID                   ║"
echo "║     → REDDIT_CLIENT_SECRET               ║"
echo "║     → REDDIT_USERNAME / PASSWORD         ║"
echo "║                                          ║"
echo "║  2. Démarrer le service :                ║"
echo "║     systemctl start reddit-bot           ║"
echo "║                                          ║"
echo "║  3. Dashboard :                          ║"
echo "║     http://VOTRE_IP:8000                 ║"
echo "╚══════════════════════════════════════════╝"
