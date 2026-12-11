import os
import json
import re
from datetime import datetime, timezone, timedelta
from pathlib import Path
import httpx

APIFY_TOKEN = os.getenv("APIFY_TOKEN", "").strip()
# Actor que busca posts do LinkedIn sem precisar de cookies da sua conta
ACTOR_ID = "apimaestro~linkedin-posts-search-scraper-no-cookies"

BRT = timezone(timedelta(hours=-3))
DATA_FILE = Path("vagas.json")

# Queries enxutas para economizar créditos do plano gratuito ($5/mês) e maximizar resultados
QUERIES = [
    "vaga desenvolvedor remoto",
    "vaga engenheiro de software remoto",
    "vaga full stack remoto",
    "vaga backend remoto",
    "vaga frontend remoto",
    "vaga desarrollador remoto" # Opcional: para vagas remotas na América Latina em espanhol
    "#vagasti remoto",
    "#vagasremotas desenvolvedor",
    "vaga desenvolvedor remoto brasil",
    "desenvolvedor pleno remoto",
    "vacante desarrollador remoto"
]
# QUERIES = [
#     'vaga remoto (desenvolvedor OR "engenheiro de software" OR "analista de desenvolvimento")',
#     'vaga remoto ("full stack" OR fullstack OR backend OR frontend)'
# ]

STACKS = [
    "Python", "Node.js", "React", "Angular", "TypeScript", "JavaScript",
    "Java", "C#", ".NET", "Go", "AWS", "Docker", "PostgreSQL", "Next.js",
    "FastAPI", "Vue", "PHP", "Laravel", "Spring", "Kubernetes", "SQL", "MongoDB"
]

def extrair_metadados(texto: str):
    t = texto.lower()
    senioridade = "Sênior" if re.search(r"\b(s[êe]nior|senior|sr)\b", t) else "Pleno / Mid-level"
    contrato = (
        "CLT ou PJ" if ("clt" in t and "pj" in t)
        else ("CLT" if "clt" in t else ("PJ" if "pj" in t else "Não informado"))
    )
    techs = [s for s in STACKS if re.search(rf"\b{re.escape(s.lower())}\b", t)]
    return senioridade, contrato, techs or ["Geral"]

def normalizar_data_post(item: dict, agora: datetime) -> str:
    """Converte a data retornada pelo Apify para YYYY-MM-DD (BRT)."""
    # Tenta campos ISO ou timestamp comuns nos Actors do Apify
    for campo in ("postedAt", "publishedAt", "date", "createdAt", "time"):
        val = item.get(campo)
        if not val:
            continue
        if isinstance(val, dict):
            val = val.get("date") or val.get("timestamp") or val.get("text") or ""
        val_str = str(val).strip()

        # Se vier timestamp ISO (ex: 2026-12-10T12:30:00.000Z)
        if re.match(r"^\d{4}-\d{2}-\d{2}", val_str):
            return val_str[:10]

        # Se vier texto relativo (ex: "1d", "1 dia", "yesterday", "ontem")
        if re.search(r"\b(1\s*d|1\s*dia|1\s*day|ontem|yesterday)\b", val_str.lower()):
            return (agora - timedelta(days=1)).strftime("%Y-%m-%d")

    return agora.strftime("%Y-%m-%d")

def buscar_no_apify(query: str) -> list:
    url = f"https://api.apify.com/v2/acts/{ACTOR_ID}/run-sync-get-dataset-items"
    payload = {
        "search_query": query,
        "sort_by": "date_posted",
        "date_posted": "past-24h",
        "limit": 50
    }
    resp = httpx.post(
        url,
        params={"token": APIFY_TOKEN},
        json=payload,
        timeout=120  # Actors de scraping levam de 15s a 60s para finalizar
    )
    if resp.status_code not in (200, 201):
        print(f"Erro Apify ({resp.status_code}) na query '{query}': {resp.text[:300]}")
        resp.raise_for_status()
    
    dados = resp.json()
    if dados:
        print("Input recebido pelo Actor:", dados[0].get("search_input"))
        print("Texto amostra:", repr(dados[0].get("text", "")[:120]))
    return dados

def carregar_existentes() -> list:
    if not DATA_FILE.exists():
        return []
    try:
        dados = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        return dados.get("vagas", [])
    except Exception:
        return []

def extrair_data_real_linkedin(url: str, item: dict, agora: datetime) -> datetime | None:
    """Decodifica o timestamp exato em milissegundos embutido no Snowflake ID da URL do LinkedIn."""
    # Busca o ID de 19 dígitos após 'activity-' ou 'ugcPost:' ou 'groupPost:'
    match = re.search(r"(?:activity[:-]|ugcPost:|groupPost:\d+-)(\d{19})", url)
    if not match:
        # Tenta pegar do campo activity_id do JSON do Apify
        act_id = str(item.get("activity_id") or "")
        if act_id.isdigit() and len(act_id) >= 18:
            match_id = int(act_id)
        else:
            return None
    else:
        match_id = int(match.group(1))

    # Os 41 bits superiores do ID do LinkedIn representam o timestamp Unix em ms
    timestamp_ms = match_id >> 22
    data_post_utc = datetime.fromtimestamp(timestamp_ms / 1000.0, tz=timezone.utc)
    return data_post_utc.astimezone(BRT)

def eh_vaga_valida_ti(texto: str) -> bool:
    t = texto.lower()

    # 1. Bloqueia spams internacionais comuns e candidatos buscando vaga ("Open to Work")
    blacklist = [
        "bench sales", "hotlist", "c2c", "w2", "linkedin learning",
        "open to work", "#opentowork", "busco vaga", "busco por vaga",
        "procuro vaga", "em busca de recolocação", "em busca de oportunidade"
    ]
    if any(termo in t for termo in blacklist):
        return False

    # 2. Exige idioma Português ou Espanhol (elimina os posts 100% em inglês de US/UK/Índia)
    marcadores_pt_es = [
        "vaga", "vagas", "oportunidade", "oportunidades", "contratando",
        "requisitos", "currículo", "curriculo", "candidatura", "candidatar",
        "desenvolvedor", "desenvolvedora", "engenheiro", "engenheira",
        "trabalho", "trabalhar", "buscamos", "estamos buscando",
        "desarrollador", "postular", "sueldo"
    ]
    if not any(re.search(rf"\b{p}\b", t) for p in marcadores_pt_es):
        return False

    # 3. Exige que seja vaga de Desenvolvimento / Engenharia de Software
    stack_ou_cargo = [
        "desenvolvedor", "desenvolvedora", "developer", "dev ",
        "engenheiro de software", "engenheira de software", "software engineer",
        "full stack", "fullstack", "full-stack",
        "backend", "back-end", "frontend", "front-end",
        "analista de desenvolvimento", "analista de sistemas",
        "python", "node.js", "nodejs", "react", "angular", "typescript",
        "javascript", "java", "c#", ".net", "php", "golang", "fastapi", "django"
    ]
    if not any(termo in t for termo in stack_ou_cargo):
        return False

    # 4. Exige modelo Remoto / Home Office
    modelo_remoto = ["remoto", "remota", "home office", "home-office", "teletrabalho", "remote"]
    if not any(termo in t for termo in modelo_remoto):
        return False

    return True

def main():
    if not APIFY_TOKEN:
        raise RuntimeError("Variável de ambiente APIFY_TOKEN não configurada.")

    agora = datetime.now(BRT)
    limite_iso = (agora - timedelta(days=3)).strftime("%Y-%m-%d")

    novas_vagas = []
    urls_vistas = set()

    for query in QUERIES:
        print(f"Buscando no Apify: '{query}'...")
        itens = buscar_no_apify(query)
        print(f"  -> {len(itens)} posts retornados.")

        for item in itens:
            reshared = item.get("reshared_post") or item.get("shared_post") or {}
            texto_principal = (item.get("text") or item.get("postText") or item.get("content") or "").strip()
            texto_compartilhado = (reshared.get("text") or reshared.get("content") or "").strip()
            texto = texto_compartilhado if len(texto_compartilhado) > len(texto_principal) else texto_principal

            if not eh_vaga_valida_ti(texto):
                continue

            link = (
                item.get("post_url")
                or item.get("url")
                or item.get("postUrl")
                or item.get("share_url")
                or ""
            ).split("?")[0]

            if len(texto) < 40 or not link or link in urls_vistas:
                continue

            # Calcula a data REAL da publicação pelo ID da URL
            data_real = extrair_data_real_linkedin(link, item, agora)
            if not data_real:
                continue

            # Descarta posts com mais de 36 horas (mantém apenas hoje e ontem)
            horas_atras = (agora - data_real).total_seconds() / 3600
            if horas_atras > 36 or horas_atras < -2:
                continue

            # Ignora perfis "Open to Work" buscando emprego (ex: "Starting 2026 open to new...", "Busco por vaga...")
            if re.search(r"\b(open\s*to\s*work|busco\s*(por\s*)?vaga|em\s*busca\s*de\s*(recoloca|oportunidade))\b", texto.lower()):
                continue

            urls_vistas.add(link)
            senioridade, contrato, techs = extrair_metadados(texto)
            data_iso = data_real.strftime("%Y-%m-%d")

            linhas = [l.strip() for l in texto.split("\n") if len(l.strip()) > 12]
            titulo = (linhas[0] if linhas else "Vaga Tech Remota")[:95]
            resumo = texto[:380] + ("..." if len(texto) > 380 else "")

            novas_vagas.append({
                "id": f"apify-{len(novas_vagas)+1}-{int(agora.timestamp())}",
                "titulo": titulo,
                "senioridade": senioridade,
                "contrato": contrato,
                "tecnologias": techs,
                "resumo": resumo,
                "url": link,
                "data_iso": data_iso
            })

    # Mescla com vagas já salvas (mantendo até 3 dias e removendo duplicatas por URL)
    existentes = carregar_existentes()
    mapa_final = {}
    for vaga in [*novas_vagas, *existentes]:
        u = vaga.get("url")
        d = vaga.get("data_iso", "")
        if u and (not d or d >= limite_iso) and u not in mapa_final:
            mapa_final[u] = vaga

    lista_final = list(mapa_final.values())
    saida = {
        "ultima_atualizacao": agora.strftime("%d/%m/%Y às %H:%M"),
        "total": len(lista_final),
        "vagas": lista_final
    }

    DATA_FILE.write_text(json.dumps(saida, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Concluído! {len(novas_vagas)} novas | {len(lista_final)} ativas no dashboard.")

if __name__ == "__main__":
    main()
