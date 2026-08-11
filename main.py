"""
RUMO MONITOR — Backend Camada 1
Proxy com cache para a Open-Meteo API.

- Busca dados climáticos dos 37 trechos a cada 30 minutos
- Serve o frontend via API REST (evita rate limit e melhora performance)
- CORS habilitado para o frontend consumir normalmente
"""

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import httpx
import asyncio
import os
from dotenv import load_dotenv
from datetime import datetime, timedelta
from typing import Optional
import logging

load_dotenv()  # lê o arquivo .env se existir (não falha se não existir)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# ── Configurações via ambiente (com os mesmos padrões de sempre) ──
# Nenhum segredo aqui ainda — isso só deixa pronta a estrutura pra quando
# precisar (ex: chave de API, string de conexão de banco, JWT_SECRET do login).
CACHE_TTL_MINUTOS = int(os.getenv("CACHE_TTL_MINUTOS", "30"))
ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "*")
_origins = ["*"] if ALLOWED_ORIGINS.strip() == "*" else [o.strip() for o in ALLOWED_ORIGINS.split(",")]

app = FastAPI(
    title="RUMO MONITOR API",
    description="Backend de monitoramento climático ferroviário — Malha Paulista",
    version="1.0.0",
)

# ── CORS — permite que o frontend (qualquer origem por enquanto) consuma a API
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,     # controlado por ALLOWED_ORIGINS no .env — "*" por padrão
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ═══════════════════════════════════════════════════════════════
# TRECHOS DA MALHA PAULISTA
# ═══════════════════════════════════════════════════════════════
TRECHOS = [
    # Santos - Serra
    {"linha":"Santos - Serra",    "patioA":"Perequê (ZPG)",              "patioB":"Vila Natal (ZZV)",           "kmA":125.025,"kmB":122.000,"km":3.025,  "lat":-23.870,"lon":-46.390},
    {"linha":"Santos - Serra",    "patioA":"Vila Natal (ZZV)",            "patioB":"Gladson Moraes (ZGM)",       "kmA":122.000,"kmB":115.000,"km":7.000,  "lat":-23.875,"lon":-46.360},
    {"linha":"Santos - Serra",    "patioA":"Gladson Moraes (ZGM)",        "patioB":"Paratinga (ZPT)",            "kmA":115.000,"kmB":106.504,"km":8.496,  "lat":-23.910,"lon":-46.370},
    {"linha":"Santos - Serra",    "patioA":"Paratinga (ZPT)",             "patioB":"Acaraú (ZWU)",               "kmA":106.504,"kmB":102.100,"km":4.404,  "lat":-23.930,"lon":-46.380},
    {"linha":"Santos - Serra",    "patioA":"Acaraú (ZWU)",                "patioB":"Pai Matias (ZXW)",           "kmA":102.100,"kmB":83.657, "km":18.443, "lat":-23.940,"lon":-46.400},
    {"linha":"Santos - Serra",    "patioA":"Pai Matias (ZXW)",            "patioB":"Eng. Ferraz (ZEZ)",          "kmA":83.657, "kmB":75.220, "km":8.437,  "lat":-23.760,"lon":-46.530},
    {"linha":"Santos - Serra",    "patioA":"Eng. Ferraz (ZEZ)",           "patioB":"Evangelista de Souza (ZEV)","kmA":75.220, "kmB":65.860, "km":9.360,  "lat":-23.690,"lon":-46.610},
    # Mairinque - Santos
    {"linha":"Mairinque - Santos","patioA":"Evangelista de Souza (ZEV)", "patioB":"Represa Billings (ZRB)",     "kmA":158.997,"kmB":149.600,"km":9.397,  "lat":-23.700,"lon":-46.630},
    {"linha":"Mairinque - Santos","patioA":"Represa Billings (ZRB)",      "patioB":"Eng. Marsilac (ZEJ)",        "kmA":149.600,"kmB":146.779,"km":2.821,  "lat":-23.810,"lon":-46.680},
    {"linha":"Mairinque - Santos","patioA":"Eng. Marsilac (ZEJ)",         "patioB":"Embu-Guaçu (ZEM)",           "kmA":146.779,"kmB":133.571,"km":13.208, "lat":-23.830,"lon":-46.750},
    {"linha":"Mairinque - Santos","patioA":"Embu-Guaçu (ZEM)",            "patioB":"Itaquaciara (ZYQ)",          "kmA":133.571,"kmB":123.910,"km":9.661,  "lat":-23.820,"lon":-46.830},
    {"linha":"Mairinque - Santos","patioA":"Itaquaciara (ZYQ)",           "patioB":"Aldeinha (ZWI)",             "kmA":123.910,"kmB":119.521,"km":4.389,  "lat":-23.790,"lon":-46.870},
    {"linha":"Mairinque - Santos","patioA":"Aldeinha (ZWI)",              "patioB":"Parada de Linfa (ZLU)",      "kmA":119.521,"kmB":108.764,"km":10.757, "lat":-23.720,"lon":-46.970},
    {"linha":"Mairinque - Santos","patioA":"Parada de Linfa (ZLU)",       "patioB":"Caucaia do Alto (ZKW)",      "kmA":108.764,"kmB":100.369,"km":8.395,  "lat":-23.620,"lon":-47.060},
    {"linha":"Mairinque - Santos","patioA":"Caucaia do Alto (ZKW)",       "patioB":"Parada do Carmo (ZWW)",      "kmA":100.369,"kmB":87.951, "km":12.418, "lat":-23.540,"lon":-47.110},
    {"linha":"Mairinque - Santos","patioA":"Parada do Carmo (ZWW)",       "patioB":"Canguera (ZKE)",             "kmA":87.951, "kmB":76.200, "km":11.751, "lat":-23.530,"lon":-47.190},
    # Mairinque - Campinas
    {"linha":"Mairinque - Campinas","patioA":"Canguera (ZKE)",            "patioB":"Guaianã (ZGA)",              "kmA":146.833,"kmB":148.434,"km":1.601,  "lat":-23.530,"lon":-47.200},
    {"linha":"Mairinque - Campinas","patioA":"Guaianã (ZGA)",             "patioB":"Pantojo Santista (ZPS)",     "kmA":148.434,"kmB":157.790,"km":9.356,  "lat":-23.530,"lon":-47.230},
    {"linha":"Mairinque - Campinas","patioA":"Pantojo Santista (ZPS)",    "patioB":"Capricórnio (ZCX)",          "kmA":157.790,"kmB":161.233,"km":3.443,  "lat":-23.520,"lon":-47.290},
    {"linha":"Mairinque - Campinas","patioA":"Capricórnio (ZCX)",         "patioB":"Eng. Acrisio (ZER)",         "kmA":161.233,"kmB":166.755,"km":5.522,  "lat":-23.510,"lon":-47.330},
    {"linha":"Mairinque - Campinas","patioA":"Eng. Acrisio (ZER)",        "patioB":"Dona Catarina (ZDI)",        "kmA":166.755,"kmB":174.062,"km":7.307,  "lat":-23.480,"lon":-47.380},
    {"linha":"Mairinque - Campinas","patioA":"Dona Catarina (ZDI)",       "patioB":"Botuxim (ZDY)",              "kmA":174.062,"kmB":180.738,"km":6.676,  "lat":-23.400,"lon":-47.390},
    {"linha":"Mairinque - Campinas","patioA":"Botuxim (ZDY)",             "patioB":"Pirapitingui (ZXP)",         "kmA":180.738,"kmB":186.143,"km":5.405,  "lat":-23.310,"lon":-47.380},
    {"linha":"Mairinque - Campinas","patioA":"Pirapitingui (ZXP)",        "patioB":"Convenção (ZFY)",            "kmA":186.143,"kmB":194.386,"km":8.243,  "lat":-23.280,"lon":-47.340},
    {"linha":"Mairinque - Campinas","patioA":"Convenção (ZFY)",           "patioB":"Itu (ZYU)",                  "kmA":194.386,"kmB":202.484,"km":8.098,  "lat":-23.270,"lon":-47.300},
    {"linha":"Mairinque - Campinas","patioA":"Itu (ZYU)",                 "patioB":"Salto (ZST)",                "kmA":202.484,"kmB":211.168,"km":8.684,  "lat":-23.260,"lon":-47.240},
    {"linha":"Mairinque - Campinas","patioA":"Salto (ZST)",               "patioB":"Pimenta (ZXI)",              "kmA":211.168,"kmB":217.000,"km":5.831,  "lat":-23.230,"lon":-47.160},
    {"linha":"Mairinque - Campinas","patioA":"Pimenta (ZXI)",             "patioB":"Itaici (ZIC)",               "kmA":217.000,"kmB":224.000,"km":7.000,  "lat":-23.170,"lon":-47.090},
    {"linha":"Mairinque - Campinas","patioA":"Itaici (ZIC)",              "patioB":"Viracopos (ZVK)",            "kmA":224.000,"kmB":235.331,"km":11.331, "lat":-23.050,"lon":-47.050},
    {"linha":"Mairinque - Campinas","patioA":"Viracopos (ZVK)",           "patioB":"Descampado (ZDS)",           "kmA":235.331,"kmB":242.270,"km":6.939,  "lat":-22.980,"lon":-47.030},
    {"linha":"Mairinque - Campinas","patioA":"Descampado (ZDS)",          "patioB":"Boa Vista Nova (ZBL)",       "kmA":242.270,"kmB":256.650,"km":14.380, "lat":-22.910,"lon":-47.010},
    # Tronco Paulista
    {"linha":"Tronco Paulista",   "patioA":"Boa Vista Nova (ZBL)",        "patioB":"Limeira (ZLI)",              "kmA":95.000, "kmB":105.459,"km":10.459, "lat":-22.820,"lon":-47.300},
    {"linha":"Tronco Paulista",   "patioA":"Limeira (ZLI)",               "patioB":"Cordeirópolis (ZCD)",        "kmA":105.459,"kmB":116.965,"km":11.506, "lat":-22.530,"lon":-47.440},
    {"linha":"Tronco Paulista",   "patioA":"Cordeirópolis (ZCD)",         "patioB":"Santa Gertrudes (ZSQ)",      "kmA":116.965,"kmB":125.992,"km":9.027,  "lat":-22.470,"lon":-47.540},
    {"linha":"Tronco Paulista",   "patioA":"Santa Gertrudes (ZSQ)",       "patioB":"Rio Claro Novo (ZRX)",       "kmA":125.992,"kmB":131.888,"km":5.896,  "lat":-22.430,"lon":-47.560},
    {"linha":"Tronco Paulista",   "patioA":"Rio Claro Novo (ZRX)",        "patioB":"Itirapina (ZIQ)",            "kmA":131.888,"kmB":174.370,"km":42.482, "lat":-22.300,"lon":-47.690},
    # Tronco Norte
    {"linha":"Tronco Norte",      "patioA":"Itirapina (ZIQ)",             "patioB":"São Carlos (ZSK)",           "kmA":174.370,"kmB":206.308,"km":31.938, "lat":-21.990,"lon":-47.880},
    {"linha":"Tronco Norte",      "patioA":"São Carlos (ZSK)",            "patioB":"Araraquara (ZAR)",           "kmA":206.308,"kmB":253.764,"km":47.456, "lat":-21.790,"lon":-48.170},
]

# ═══════════════════════════════════════════════════════════════
# LÓGICA DE RISCO (espelhada do frontend)
# ═══════════════════════════════════════════════════════════════
def calcular_risco(chuva: float, vento: float, umidade: float) -> dict:
    ameacas = []
    if chuva >= 50:      ameacas.append("Chuva torrencial")
    elif chuva >= 25:    ameacas.append("Chuva forte")
    elif chuva >= 10:    ameacas.append("Chuva moderada")
    if vento >= 60:      ameacas.append("Vento forte — risco de queda de árvores")
    elif vento >= 40:    ameacas.append("Vento moderado")
    if umidade >= 90:    ameacas.append("Solo saturado — risco de deslizamento")
    elif umidade >= 75:  ameacas.append("Solo úmido")

    score = 0
    if chuva >= 50:    score += 3
    elif chuva >= 25:  score += 2
    elif chuva >= 10:  score += 1
    if vento >= 60:    score += 2
    elif vento >= 40:  score += 1
    if umidade >= 90:  score += 2
    elif umidade >= 75: score += 1

    nivel = "critico" if score >= 5 else "alto" if score >= 3 else "medio" if score >= 1 else "baixo"
    return {
        "nivel":  nivel,
        "ameaca": " + ".join(ameacas) if ameacas else "Condições normais",
        "score":  score,
    }

# ═══════════════════════════════════════════════════════════════
# FALLBACK (dados estimados realistas por trecho)
# ═══════════════════════════════════════════════════════════════
FALLBACK = [
    {"chuva":52.0,"vento":35,"umidade":96}, {"chuva":48.0,"vento":33,"umidade":95},
    {"chuva":44.0,"vento":30,"umidade":93}, {"chuva":40.0,"vento":28,"umidade":92},
    {"chuva":36.0,"vento":26,"umidade":90}, {"chuva":22.0,"vento":20,"umidade":84},
    {"chuva":18.0,"vento":18,"umidade":82}, {"chuva":14.0,"vento":16,"umidade":80},
    {"chuva":10.0,"vento":14,"umidade":78}, {"chuva":12.0,"vento":15,"umidade":79},
    {"chuva":9.0, "vento":13,"umidade":76}, {"chuva":8.0, "vento":12,"umidade":74},
    {"chuva":7.0, "vento":12,"umidade":72}, {"chuva":6.0, "vento":11,"umidade":70},
    {"chuva":5.0, "vento":10,"umidade":68}, {"chuva":4.0, "vento":10,"umidade":66},
    {"chuva":4.0, "vento":10,"umidade":65}, {"chuva":5.0, "vento":11,"umidade":66},
    {"chuva":4.0, "vento":10,"umidade":64}, {"chuva":3.5, "vento":10,"umidade":63},
    {"chuva":3.0, "vento":9, "umidade":62}, {"chuva":3.0, "vento":9, "umidade":61},
    {"chuva":2.5, "vento":9, "umidade":60}, {"chuva":2.5, "vento":8, "umidade":59},
    {"chuva":2.0, "vento":8, "umidade":58}, {"chuva":2.0, "vento":8, "umidade":57},
    {"chuva":2.0, "vento":8, "umidade":56}, {"chuva":1.5, "vento":7, "umidade":55},
    {"chuva":1.5, "vento":7, "umidade":54}, {"chuva":1.0, "vento":7, "umidade":53},
    {"chuva":1.0, "vento":6, "umidade":52}, {"chuva":3.0, "vento":9, "umidade":60},
    {"chuva":2.5, "vento":8, "umidade":58}, {"chuva":2.0, "vento":8, "umidade":56},
    {"chuva":2.0, "vento":7, "umidade":55}, {"chuva":4.0, "vento":10,"umidade":62},
    {"chuva":3.5, "vento":9, "umidade":60}, {"chuva":3.0, "vento":9, "umidade":58},
]

# ═══════════════════════════════════════════════════════════════
# CACHE em memória
# ═══════════════════════════════════════════════════════════════
class Cache:
    def __init__(self, ttl_minutos: int = 30):
        self.ttl = timedelta(minutes=ttl_minutos)
        self.dados: Optional[list] = None
        self.atualizado_em: Optional[datetime] = None
        self.usando_fallback: bool = False

    def esta_valido(self) -> bool:
        if self.dados is None or self.atualizado_em is None:
            return False
        return datetime.now() - self.atualizado_em < self.ttl

    def salvar(self, dados: list, fallback: bool = False):
        self.dados = dados
        self.atualizado_em = datetime.now()
        self.usando_fallback = fallback
        logger.info(f"Cache atualizado — {len(dados)} trechos — fallback={fallback}")

cache = Cache(ttl_minutos=CACHE_TTL_MINUTOS)
cache_lock = asyncio.Lock()  # evita "thundering herd": várias requisições
                              # simultâneas disparando atualizar_cache() ao mesmo tempo

async def garantir_cache_valido():
    """
    Garante que o cache está válido antes de servir uma resposta.
    Usa lock + double-check: se 20 requisições chegarem juntas com o
    cache expirado, só a PRIMEIRA de fato busca na Open-Meteo — as
    demais esperam a lock liberar e reaproveitam o cache já atualizado.
    """
    if cache.esta_valido():
        return
    async with cache_lock:
        if cache.esta_valido():  # outra requisição já atualizou enquanto esperávamos a lock
            return
        await atualizar_cache()

# ═══════════════════════════════════════════════════════════════
# BUSCA NA OPEN-METEO
# ═══════════════════════════════════════════════════════════════
async def buscar_trecho(client: httpx.AsyncClient, trecho: dict, idx: int) -> dict:
    url = (
        f"https://api.open-meteo.com/v1/forecast"
        f"?latitude={trecho['lat']}&longitude={trecho['lon']}"
        f"&current=precipitation,windspeed_10m,relativehumidity_2m,temperature_2m,weathercode"
        f"&timezone=America%2FSao_Paulo&forecast_days=1"
    )
    try:
        resp = await client.get(url, timeout=10.0)
        resp.raise_for_status()
        j = resp.json()
        c = j["current"]
        return {
            "chuva":       round(c.get("precipitation", 0) * 10) / 10,
            "vento":       round(c.get("windspeed_10m", 0)),
            "umidade":     c.get("relativehumidity_2m", 0),
            "temperatura": c.get("temperature_2m"),
            "weathercode": c.get("weathercode", 0),
            "ao_vivo":     True,
        }
    except Exception as e:
        logger.warning(f"Trecho {idx} ({trecho['patioA']}): falha na API — {e} — usando fallback")
        fb = FALLBACK[idx]
        return {**fb, "temperatura": None, "weathercode": 0, "ao_vivo": False}


async def atualizar_cache():
    """Busca todos os 37 trechos em lotes e atualiza o cache."""
    logger.info("Iniciando atualização de dados climáticos...")
    async with httpx.AsyncClient() as client:
        resultados = []
        LOTE = 6
        for i in range(0, len(TRECHOS), LOTE):
            lote = TRECHOS[i:i+LOTE]
            lote_tasks = [buscar_trecho(client, t, i+j) for j, t in enumerate(lote)]
            lote_res = await asyncio.gather(*lote_tasks)
            resultados.extend(lote_res)
            if i + LOTE < len(TRECHOS):
                await asyncio.sleep(1)

    dados = []
    for i, (trecho, clima) in enumerate(zip(TRECHOS, resultados)):
        risco = calcular_risco(clima["chuva"], clima["vento"], clima["umidade"])
        dados.append({
            **trecho,
            "risco":       risco["nivel"],
            "ameaca":      risco["ameaca"],
            "score":       risco["score"],
            "chuva":       clima["chuva"],
            "vento":       clima["vento"],
            "umidade":     clima["umidade"],
            "temperatura": clima.get("temperatura"),
            "weathercode": clima.get("weathercode", 0),
            "ao_vivo":     clima["ao_vivo"],
            "fontes":      ["Open-Meteo"] if clima["ao_vivo"] else ["Fallback estimado"],
        })

    ao_vivo_count = sum(1 for d in dados if d["ao_vivo"])
    cache.salvar(dados, fallback=(ao_vivo_count == 0))
    logger.info(f"Cache pronto — {ao_vivo_count}/{len(TRECHOS)} trechos ao vivo")
    return dados

# ═══════════════════════════════════════════════════════════════
# STARTUP — carrega dados ao iniciar o servidor
# ═══════════════════════════════════════════════════════════════
@app.on_event("startup")
async def startup():
    logger.info("RUMO MONITOR API iniciando...")
    await atualizar_cache()

# ═══════════════════════════════════════════════════════════════
# ROTAS
# ═══════════════════════════════════════════════════════════════

@app.get("/", tags=["Status"])
def root():
    """Health check básico."""
    return {
        "api":     "RUMO MONITOR",
        "versao":  "1.0.0",
        "status":  "online",
        "docs":    "/docs",
    }

@app.get("/api/status", tags=["Status"])
def status():
    """Retorna o status do cache e da última atualização."""
    return {
        "cache_valido":    cache.esta_valido(),
        "atualizado_em":   cache.atualizado_em.isoformat() if cache.atualizado_em else None,
        "usando_fallback": cache.usando_fallback,
        "total_trechos":   len(cache.dados) if cache.dados else 0,
        "proxima_atualizacao": (
            (cache.atualizado_em + cache.ttl).isoformat()
            if cache.atualizado_em else None
        ),
    }

@app.get("/api/trechos", tags=["Trechos"])
async def get_trechos(risco: Optional[str] = None):
    """
    Retorna todos os trechos com dados climáticos e nível de risco.

    Parâmetro opcional:
    - `risco`: filtra por nível (critico | alto | medio | baixo)
    """
    if not cache.esta_valido():
        logger.info("Cache expirado — atualizando...")
    await garantir_cache_valido()

    dados = cache.dados

    if risco:
        risco = risco.lower()
        if risco not in ("critico", "alto", "medio", "baixo"):
            raise HTTPException(status_code=400, detail="Risco inválido. Use: critico, alto, medio, baixo")
        dados = [d for d in dados if d["risco"] == risco]

    return {
        "atualizado_em":   cache.atualizado_em.isoformat(),
        "usando_fallback": cache.usando_fallback,
        "total":           len(dados),
        "trechos":         dados,
    }

@app.get("/api/trechos/{linha}", tags=["Trechos"])
async def get_trechos_por_linha(linha: str):
    """
    Retorna trechos de uma linha específica.

    Linhas disponíveis:
    - Santos - Serra
    - Mairinque - Santos
    - Mairinque - Campinas
    - Tronco Paulista
    - Tronco Norte
    """
    await garantir_cache_valido()
    if not dados:
        raise HTTPException(status_code=404, detail=f"Linha '{linha}' não encontrada.")

    return {
        "linha":    linha,
        "total":    len(dados),
        "trechos":  dados,
    }

@app.get("/api/resumo", tags=["Resumo"])
async def get_resumo():
    """
    Retorna um resumo da malha: contagens por nível de risco e score médio.
    Útil para o gauge de risco geral do dashboard.
    """
    await garantir_cache_valido()

    dados = cache.dados
    contagens = {"critico": 0, "alto": 0, "medio": 0, "baixo": 0}
    for d in dados:
        contagens[d["risco"]] += 1

    score_medio = round(sum(d["score"] for d in dados) / len(dados), 2) if dados else 0
    alertas_ativos = contagens["critico"] + contagens["alto"]

    return {
        "atualizado_em":   cache.atualizado_em.isoformat(),
        "usando_fallback": cache.usando_fallback,
        "total_trechos":   len(dados),
        "contagens":       contagens,
        "alertas_ativos":  alertas_ativos,
        "score_medio":     score_medio,
        "risco_geral": (
            "critico" if score_medio >= 5 else
            "alto"    if score_medio >= 3 else
            "medio"   if score_medio >= 1 else
            "baixo"
        ),
    }

@app.get("/api/alertas", tags=["Alertas"])
async def get_alertas():
    """
    Retorna apenas os trechos com risco CRÍTICO ou ALTO.
    Ideal para notificações e painel de alertas.
    """
    await garantir_cache_valido()

    alertas = [d for d in cache.dados if d["risco"] in ("critico", "alto")]
    return {
        "atualizado_em": cache.atualizado_em.isoformat(),
        "total_alertas": len(alertas),
        "alertas":       alertas,
    }

@app.post("/api/refresh", tags=["Admin"])
async def forcar_refresh():
    """
    Força uma atualização imediata do cache, ignorando o TTL de 30 min.
    Equivalente ao botão 'Atualizar dados' do frontend.
    """
    async with cache_lock:
        dados = await atualizar_cache()
    return {
        "mensagem":      "Cache atualizado com sucesso",
        "atualizado_em": cache.atualizado_em.isoformat(),
        "total_trechos": len(dados),
    }