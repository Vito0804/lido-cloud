# Lido EasyPanel Postgres

Versione pronta per EasyPanel con database PostgreSQL.

## Incluso
- FastAPI
- PostgreSQL
- seed demo automatico
- homepage
- admin
- prenotazioni con QR
- wallet semplice
- eventi demo

## Avvio locale con Docker
```bash
docker compose up --build
```

Apri:
- http://localhost:8000
- http://localhost:8000/admin
- http://localhost:8000/docs

## Deploy EasyPanel
1. carica il progetto su GitHub
2. Create Project
3. Deploy from GitHub
4. seleziona il repository
5. EasyPanel userà `easypanel.json`
6. collega il dominio

## Configurazione DB
L'app legge `DATABASE_URL`.
In EasyPanel è già predisposto il servizio `postgres`.
