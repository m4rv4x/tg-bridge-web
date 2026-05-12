# TG Bridge — Interface Web

Version simple et moderne du bridge Telegram. Plus de CLI, plus de fichiers JSON à éditer à la main : tout se passe dans un navigateur.

## 🚀 Déploiement sur ton VPS (2 minutes)

```bash
# 1. Copie le dossier tg-bridge-web sur ton VPS
scp -r tg-bridge-web root@TON_VPS:/opt/
ssh root@TON_VPS

# 2. Va dans le dossier
cd /opt/tg-bridge-web

# 3. Configure
cp .env.example .env
nano .env   # Remplis TELEGRAM_API_ID et TELEGRAM_API_HASH

# 4. Lance
docker compose up -d

# 5. Ouvre dans ton navigateur
# http://IP_DE_TON_VPS:8080
```

## 🔐 Première utilisation

1. Ouvre l'URL dans ton navigateur
2. Va dans l'onglet **Connexion**
3. Scanne le QR code avec Telegram mobile *(Paramètres → Appareils → Lier un appareil)*
4. C'est connecté ! Le daemon démarre automatiquement.

## 📋 Créer une règle de forward

1. Va dans l'onglet **Chats** pour trouver les IDs de tes groupes/canaux (bouton "Copier ID")
2. Va dans l'onglet **Règles**
3. Remplis le formulaire :
   - **Source** : le chat d'où tu veux copier
   - **Destination** : le chat où tu veux envoyer
   - **Tous les mots** : le message doit contenir TOUS ces mots
   - **Au moins un mot** : le message doit contenir AU MOINS UN de ces mots
   - **Exclure** : si un de ces mots est présent, le message est ignoré
   - **Header** : texte ajouté avant le message forwardé
4. Clique sur **Créer la règle**

La règle est active immédiatement, sans redémarrage.

## 🧪 Tester

Dans l'onglet **Chats**, tu peux envoyer un message test à n'importe quel chat pour vérifier que l'ID est bon.

## 📁 Structure des données

Tout est persisté dans le dossier `./data/` :
- `db.sqlite` : règles et logs
- `sessions/` : session Telegram (ne pas supprimer)

## 🔒 Sécurité (optionnel)

Dans `.env`, tu peux ajouter :
```
ADMIN_PASSWORD=monmotdepasse
```
L'interface demandera alors un mot de passe.

## 🛠 Mise à jour / Redémarrage

```bash
cd /opt/tg-bridge-web
docker compose down
docker compose up -d
```

## ⚠️ Si tu perds la connexion

Si le status passe à "Déconnecté" :
1. Va dans l'onglet **Connexion**
2. Le QR code réapparaît automatiquement
3. Rescanne-le

La session est conservée dans `data/sessions/`, tu ne perdras pas tes règles.
# tg-bridge-web
