# RUMO MONITOR — Backend Camada 1

Proxy com cache para a Open-Meteo API, construído com **FastAPI + Python**.

---

## Pré-requisitos

- Python 3.10 ou superior
- VS Code (recomendado)

---

## Como rodar (passo a passo)

### 1. Abra a pasta no VS Code

```
File → Open Folder → selecione a pasta /backend
```

### 2. Crie um ambiente virtual (só na primeira vez)

Abra o terminal integrado do VS Code (`Ctrl + '`) e execute:

```bash
python -m venv venv
```

### 3. Ative o ambiente virtual

**Windows:**
```bash
venv\Scripts\activate
```

**Mac / Linux:**
```bash
source venv/bin/activate
```

Você verá `(venv)` aparecer no início da linha do terminal — isso indica que está ativado.

### 4. Instale as dependências

```bash
pip install -r requirements.txt
```

### 5. Suba o servidor

```bash
uvicorn main:app --reload --port 8000
```

O `--reload` faz o servidor reiniciar automaticamente quando você salvar alterações no código.

---

## Verificando se está funcionando

Abra o navegador e acesse:

| URL | O que faz |
|-----|-----------|
| `http://localhost:8000` | Health check — deve retornar `{"api":"RUMO MONITOR",...}` |
| `http://localhost:8000/docs` | **Documentação interativa automática** (Swagger UI) |
| `http://localhost:8000/api/trechos` | Todos os 37 trechos com dados climáticos |
| `http://localhost:8000/api/resumo` | Contagens por risco + score médio (para o gauge) |
| `http://localhost:8000/api/alertas` | Apenas trechos CRÍTICO e ALTO |
| `http://localhost:8000/api/status` | Status do cache e próxima atualização |

---

## Rotas disponíveis

### `GET /api/trechos`
Retorna todos os 37 trechos.

**Filtro opcional por risco:**
```
GET /api/trechos?risco=critico
GET /api/trechos?risco=alto
```

### `GET /api/trechos/{linha}`
Retorna os trechos de uma linha específica:
```
GET /api/trechos/Santos - Serra
GET /api/trechos/Tronco Norte
```

### `GET /api/resumo`
Retorna contagens por nível + risco geral da malha (usado pelo gauge do dashboard).

### `GET /api/alertas`
Trechos com risco CRÍTICO ou ALTO.

### `GET /api/status`
Informa se o cache está válido e quando foi a última atualização.

### `POST /api/refresh`
Força atualização imediata (equivalente ao botão "Atualizar dados").

---

## Como o frontend consome a API

No arquivo `rumo-monitor.html`, a função `buscarDadosClimaticos` deve ser
substituída por uma única chamada ao backend:

```javascript
async function carregarDados() {
  setLoadingState(true);
  try {
    const resp = await fetch('http://localhost:8000/api/trechos');
    const json = await resp.json();
    DATA = json.trechos;
    ultimaAtualizacao = new Date(json.atualizado_em);
    setLoadingState(false, json.usando_fallback);
    renderTudo();
  } catch (err) {
    console.error('Backend offline:', err);
    // Mantém fallback no frontend se o backend não responder
    setLoadingState(false, true);
  }
}
```

---

## Lógica de cache

- Os dados são buscados **uma única vez a cada 30 minutos** no servidor
- Todas as requisições dos usuários leem do cache — zero chamadas duplicadas à Open-Meteo
- Se a Open-Meteo falhar em algum trecho, aquele trecho cai em fallback automaticamente
- O endpoint `POST /api/refresh` permite forçar atualização manual

---

## Estrutura de arquivos

```
backend/
├── main.py           ← servidor FastAPI completo
├── requirements.txt  ← dependências
└── README.md         ← este arquivo
```

---

## Próximos passos (Camada 2)

Quando quiser evoluir para persistência histórica:
- Adicionar PostgreSQL com SQLAlchemy
- Salvar cada snapshot de 30 min no banco
- Criar endpoint `GET /api/historico/{trecho_id}` para gráficos de evolução
