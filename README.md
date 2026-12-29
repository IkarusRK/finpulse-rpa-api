# finpulse-rpa-api

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Prometheus](https://img.shields.io/badge/Prometheus-Metrics-E6522C?logo=prometheus&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

Coletor RPA + API REST em **FastAPI** para indicadores economicos publicos do **Banco Central do Brasil (API SGS)**: Dolar PTAX (`1`), Euro PTAX (`21619`), Meta Selic (`432`) e IPCA (`433`).

A ideia do projeto e juntar em uma base limpa o fluxo completo de automacao de dados + backend: coleta no BCB (com fallback de janela de datas quando a CDN do BCB devolve `304`), validacao de qualidade, relatorio Excel multi-abas, captura visual opcional com Playwright, API assincrona com `asyncpg`/PostgreSQL 16, autenticacao por `X-API-Key`, rate limiting por Token Bucket e metricas no Prometheus.

## Como funciona

```mermaid
flowchart LR
    BCB["API Publica BCB (SGS)"] --> RPA["RPA Collector (httpx)"]
    RPA --> QA["Quality Gates<br/>(completude, faixa, saltos)"]
    QA --> XLSX["Relatorio Excel (.xlsx)"]
    QA --> PW["Snapshot HTML / PNG<br/>(Playwright)"]
    QA --> WH["Webhook Discord / Slack"]
    QA --> DB[("PostgreSQL 16 / Memory")]

    CLI["Clientes / Locust"] --> MW["Request ID + JSON Logs<br/>+ Token Bucket Rate Limit"]
    MW --> AUTH["X-API-Key (SHA-256 + TTL)"]
    AUTH --> API["FastAPI (/v1/*)"]
    API --> DB
    API --> PROM["/metrics (Prometheus)"]
```

## Endpoints

Swagger interativo em `/docs`.

| Metodo | Rota | Auth | O que faz |
| :--- | :--- | :---: | :--- |
| `GET` | `/health` | Nao | Status do servico, backend ativo e total de registros |
| `GET` | `/metrics` | Nao | Metricas Prometheus (requisicoes, latencia, bloqueios 429, runs RPA) |
| `GET` | `/v1/rates/latest` | `X-API-Key` | Ultimo valor e variacao percentual de cada serie |
| `GET` | `/v1/indicators` | `X-API-Key` | Historico com filtro por `series_code`, `start_date`, `end_date` e `limit` |
| `POST` | `/v1/rpa/trigger` | `X-API-Key` | Dispara uma coleta RPA (`?offline=true` usa snapshot local) |
| `GET` | `/v1/rpa/runs` | `X-API-Key` | Historico das coletas e resultado dos quality gates |
| `GET` | `/v1/reports/export` | `X-API-Key` | Download direto do relatorio `.xlsx` (3 abas) |

## Rodando localmente

```bash
git clone https://github.com/IkarusRK/finpulse-rpa-api.git
cd finpulse-rpa-api
python -m venv .venv

# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1
# Linux / macOS
# source .venv/bin/activate

pip install -e ".[dev]"
uvicorn finpulse.api.main:app --reload
```

Por padrao ele sobe com `DATABASE_BACKEND=memory` ja populado, entao da para testar na hora sem precisar configurar Postgres:

```bash
curl http://localhost:8000/health
curl -H "X-API-Key: finpulse_demo_key_readonly" http://localhost:8000/v1/rates/latest
curl http://localhost:8000/metrics
```

### Rodando o coletor RPA direto

```bash
# puxa dados reais da API publica do Banco Central e gera o Excel em artifacts/reports/
python -m finpulse.rpa.runner

# modo offline (snapshot fixo, util sem internet ou em CI)
python -m finpulse.rpa.runner --offline

# com screenshot PNG via Playwright (pip install -e ".[rpa]" && playwright install chromium)
python -m finpulse.rpa.runner --screenshot
```

## Com Docker Compose (PostgreSQL 16 + API)

```bash
docker compose up --build

# rodar o worker RPA sob demanda
docker compose --profile rpa run --rm rpa-worker
```

## Testes e carga

```bash
ruff check src tests locustfile.py
pytest --cov=finpulse --cov-report=term-missing
```

Para teste de carga com Locust (valida latencia e o corte `429` do Token Bucket):

```bash
pip install -e ".[loadtest]"
locust -f locustfile.py --host http://localhost:8000
```

## Estrutura

```text
finpulse-rpa-api/
├── .github/workflows/ci.yml
├── migrations/001_init.sql
├── src/finpulse/
│   ├── api/
│   │   ├── auth.py
│   │   ├── main.py
│   │   ├── metrics.py
│   │   ├── repository.py
│   │   ├── middlewares/
│   │   └── routers/
│   ├── rpa/
│   │   ├── bcb_client.py
│   │   ├── excel_reporter.py
│   │   ├── notifier.py
│   │   ├── playwright_collector.py
│   │   ├── quality_gates.py
│   │   └── runner.py
│   ├── config.py
│   ├── logging_config.py
│   └── schemas.py
├── tests/
├── locustfile.py
├── Dockerfile
└── docker-compose.yml
```

## Autor

**Daniel Mata Reis** — [GitHub](https://github.com/IkarusRK) | [LinkedIn](https://www.linkedin.com/in/daniel-reis-6ba189317/)
