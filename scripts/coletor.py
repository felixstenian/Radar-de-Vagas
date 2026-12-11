import os
import re
import json
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
import httpx

BRT = timezone(timedelta(hours=-3))
ARQUIVO_SAIDA = Path("vagas.json")

# Feature Flags controladas via variáveis de ambiente
def env_bool(nome: str, padrao: bool) -> bool:
    val = os.getenv(nome)
    if val is None:
        return padrao
    return val.strip().lower() in ("1", "true", "yes", "on")


ENABLE_APIFY = env_bool("ENABLE_APIFY", False)
ENABLE_GITHUB_ISSUES = env_bool("ENABLE_GITHUB_ISSUES", True)
ENABLE_GUPY = env_bool("ENABLE_GUPY", True)

# Tokens opcionais
APIFY_TOKEN = os.getenv("APIFY_TOKEN", "").strip()
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "").strip()
ACTOR_ID = "apimaestro~linkedin-posts-search-scraper-no-cookies"

# Configurações de busca
APIFY_QUERIES = [
    "vaga desenvolvedor remoto brasil",
    "vaga full stack remoto",
    "vaga backend remoto",
    "vaga frontend remoto",
]

GITHUB_REPOS = [
    "backend-br/vagas",
    "frontend-br/vagas",
    "react-brasil/vagas",
    "backend-br/vagas",
    "react-brasil/vagas",
    "soujava/vagas-java",
    "phpdevbr/vagas",
]

GUPY_TERMS = [
    "desenvolvedor",
    "engenheiro de software",
    "full stack",
    "backend",
    "frontend",
]

TECH_MAP = {
    "Python": r"\bpython\b",
    "Node.js": r"\bnode(?:\.js|js)?\b",
    "React": r"\breact(?:\.js|js)?\b",
    "Angular": r"\bangular\b",
    "TypeScript": r"\btypescript\b",
    "JavaScript": r"\bjavascript\b",
    "Java": r"\bjava\b",
    "C#": r"\bc#\b",
    ".NET": r"\.net\b",
    "Go": r"\b(?:golang|go)\b",
    "AWS": r"\baws\b",
    "Docker": r"\bdocker\b",
    "Kubernetes": r"\b(?:kubernetes|k8s)\b",
    "PostgreSQL": r"\b(?:postgres|postgresql)\b",
    "SQL": r"\bsql\b",
    "FastAPI": r"\bfastapi\b",
    "Django": r"\bdjango\b",
    "Next.js": r"\bnext(?:\.js|js)?\b",
    "Spring": r"\bspring(?:\s*boot)?\b",
    "PHP": r"\bphp\b",
    "Laravel": r"\blaravel\b",
}


def extrair_metadados(texto: str, labels: list[str] | None = None) -> tuple[str, str, list[str]]:
    base = f"{texto} {' '.join(labels or [])}".lower()

    if re.search(r"\b(s[eê]nior|senior|sr\.?|especialista|staff|tech\s*lead)\b", base):
        senioridade = "Sênior"
    elif re.search(r"\b(j[uú]nior|junior|jr\.?|est[aá]gio|trainee)\b", base):
        senioridade = "Júnior"
    else:
        senioridade = "Pleno / Mid-level"

    if re.search(r"\bclt\b", base):
        contrato = "CLT"
    elif re.search(r"\bpj\b", base):
        contrato = "PJ"
    else:
        contrato = "Não informado"

    techs = [nome for nome, padrao in TECH_MAP.items() if re.search(padrao, base)]
    return senioridade, contrato, (techs or ["Geral"])


def extrair_data_real_linkedin(url: str, item: dict) -> datetime | None:
    match = re.search(r"(?:activity[:-]|ugcPost:|groupPost:\d+-)(\d{19})", url)
    if not match:
        act_id = str(item.get("activity_id") or "")
        if act_id.isdigit() and len(act_id) >= 18:
            match_id = int(act_id)
        else:
            return None
    else:
        match_id = int(match.group(1))

    timestamp_ms = match_id >> 22
    return datetime.fromtimestamp(timestamp_ms / 1000.0, tz=timezone.utc).astimezone(BRT)


def eh_vaga_valida_ti(texto: str) -> bool:
    t = texto.lower()
    blacklist = [
        "bench sales", "hotlist", "c2c", "w2", "linkedin learning",
        "open to work", "#opentowork", "busco vaga", "busco por vaga",
        "procuro vaga", "em busca de recolocação", "em busca de oportunidade"
    ]
    if any(termo in t for termo in blacklist):
        return False

    marcadores_pt_es = [
        "vaga", "vagas", "oportunidade", "oportunidades", "contratando",
        "requisitos", "currículo", "curriculo", "candidatura", "candidatar",
        "desenvolvedor", "desenvolvedora", "engenheiro", "engenheira",
        "trabalho", "trabalhar", "buscamos", "estamos buscando",
        "desarrollador", "postular", "sueldo"
    ]
    if not any(re.search(rf"\b{p}\b", t) for p in marcadores_pt_es):
        return False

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

    modelo_remoto = ["remoto", "remota", "home office", "home-office", "teletrabalho", "remote"]
    return any(termo in t for termo in modelo_remoto)


# ==========================================
# FONTE 1: APIFY (Controlada por Feature Flag)
# ==========================================
def coletar_apify(agora: datetime, urls_vistas: set[str]) -> list[dict]:
    if not APIFY_TOKEN:
        print("[APIFY] Ignorado: APIFY_TOKEN não configurado.")
        return []

    vagas = []
    url = f"https://api.apify.com/v2/acts/{ACTOR_ID}/run-sync-get-dataset-items"

    for query in APIFY_QUERIES:
        print(f"[APIFY] Buscando: '{query}'...")
        resp = httpx.post(
            url,
            params={"token": APIFY_TOKEN},
            json={"search_query": query, "sort_by": "date_posted", "date_posted": "past-24h", "limit": 30},
            timeout=120,
        )
        resp.raise_for_status()
        for item in resp.json():
            reshared = item.get("reshared_post") or item.get("shared_post") or {}
            t1 = (item.get("text") or item.get("content") or "").strip()
            t2 = (reshared.get("text") or reshared.get("content") or "").strip()
            texto = t2 if len(t2) > len(t1) else t1

            link = (item.get("post_url") or item.get("url") or "").split("?")[0]
            if len(texto) < 40 or not link or link in urls_vistas:
                continue

            data_real = extrair_data_real_linkedin(link, item)
            if not data_real:
                continue

            horas_atras = (agora - data_real).total_seconds() / 3600
            if horas_atras > 48 or horas_atras < -2 or not eh_vaga_valida_ti(texto):
                continue

            urls_vistas.add(link)
            senioridade, contrato, techs = extrair_metadados(texto)
            primeira_linha = next((l.strip() for l in texto.splitlines() if l.strip()), "Vaga LinkedIn")

            vagas.append({
                "id": f"apify-{len(vagas)+1}-{int(time.time())}",
                "fonte": "LinkedIn (Apify)",
                "titulo": primeira_linha[:95],
                "senioridade": senioridade,
                "contrato": contrato,
                "tecnologias": techs,
                "resumo": texto[:400] + ("..." if len(texto) > 400 else ""),
                "url": link,
                "data_iso": data_real.strftime("%Y-%m-%d"),
            })

    return vagas


# ==========================================
# FONTE 2: GITHUB ISSUES (backend-br, frontend-br, react-brasil)
# ==========================================
def coletar_github_issues(agora: datetime, urls_vistas: set[str]) -> list[dict]:
    vagas = []
    headers = {"Accept": "application/vnd.github+json"}
    if GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"

    corte = agora - timedelta(hours=48)

    for repo in GITHUB_REPOS:
        print(f"[GITHUB] Buscando issues recentes em '{repo}'...")
        url = f"https://api.github.com/repos/{repo}/issues"
        resp = httpx.get(
            url,
            headers=headers,
            params={"state": "open", "sort": "created", "direction": "desc", "per_page": 30},
            timeout=30,
        )
        if resp.status_code != 200:
            print(f"[GITHUB] Aviso HTTP {resp.status_code} ao consultar '{repo}' — pulando.")
            continue
        resp.raise_for_status()

        for issue in resp.json():
            if "pull_request" in issue:
                continue

            link = (issue.get("html_url") or "").strip()
            if not link or link in urls_vistas:
                continue

            criado_em = datetime.fromisoformat(issue["created_at"].replace("Z", "+00:00")).astimezone(BRT)
            if criado_em < corte:
                continue

            titulo = (issue.get("title") or "").strip()
            corpo = (issue.get("body") or "").strip()
            labels = [lbl.get("name", "") for lbl in issue.get("labels", [])]
            texto_completo = f"{titulo}\n{' '.join(labels)}\n{corpo}"

            # Exige indicação de trabalho remoto no título, labels ou corpo
            if not re.search(r"\b(remoto|remota|home\s*office|teletrabalho|remote)\b", texto_completo.lower()):
                continue

            urls_vistas.add(link)
            senioridade, contrato, techs = extrair_metadados(texto_completo, labels)
            resumo_limpo = re.sub(r"[#*`>\-\[\]]", " ", corpo)
            resumo_limpo = re.sub(r"\s+", " ", resumo_limpo).strip()

            vagas.append({
                "id": f"gh-{issue['id']}",
                "fonte": f"GitHub ({repo.split('/')[0]})",
                "titulo": titulo[:95],
                "senioridade": senioridade,
                "contrato": contrato,
                "tecnologias": techs,
                "resumo": resumo_limpo[:400] + ("..." if len(resumo_limpo) > 400 else ""),
                "url": link,
                "data_iso": criado_em.strftime("%Y-%m-%d"),
            })

    return vagas


# ==========================================
# FONTE 3: GUPY PORTAL API (Vagas Remotas Brasil)
# ==========================================
def coletar_gupy(agora: datetime, urls_vistas: set[str]) -> list[dict]:
    vagas = []
    corte = agora - timedelta(hours=48)
    url = "https://portal.api.gupy.io/api/v1/jobs"
    headers = {"User-Agent": "Mozilla/5.0 (compatible; RadarDeVagas/1.0)"}

    for termo in GUPY_TERMS:
        print(f"[GUPY] Buscando vagas remotas para '{termo}'...")
        resp = httpx.get(
            url,
            headers=headers,
            params={"jobName": termo, "isRemoteWork": "true", "limit": 25},
            timeout=30,
        )
        if resp.status_code != 200:
            print(f"[GUPY] Aviso HTTP {resp.status_code} para '{termo}'")
            continue

        dados = resp.json().get("data", [])
        for job in dados:
            link = (job.get("jobUrl") or "").split("?")[0]
            if not link or link in urls_vistas:
                continue

            pub_str = job.get("publishedDate") or ""
            if not pub_str:
                continue
            pub_dt = datetime.fromisoformat(pub_str.replace("Z", "+00:00")).astimezone(BRT)
            if pub_dt < corte:
                continue

            titulo = (job.get("name") or "").strip()
            empresa = (job.get("careerPageName") or "").strip()
            descricao = re.sub(r"<[^>]+>", " ", job.get("description") or "")
            descricao = re.sub(r"\s+", " ", descricao).strip()

            titulo_completo = f"{titulo} — {empresa}" if empresa else titulo
            texto_analise = f"{titulo_completo}\n{descricao}"

            urls_vistas.add(link)
            senioridade, contrato, techs = extrair_metadados(texto_analise)

            vagas.append({
                "id": f"gupy-{job['id']}",
                "fonte": "Gupy",
                "titulo": titulo_completo[:95],
                "senioridade": senioridade,
                "contrato": contrato,
                "tecnologias": techs,
                "resumo": descricao[:400] + ("..." if len(descricao) > 400 else ""),
                "url": link,
                "data_iso": pub_dt.strftime("%Y-%m-%d"),
            })

    return vagas


def carregar_existentes(agora: datetime) -> list[dict]:
    if not ARQUIVO_SAIDA.exists():
        return []
    try:
        dados = json.loads(ARQUIVO_SAIDA.read_text(encoding="utf-8"))
        limite_dias = (agora - timedelta(days=3)).strftime("%Y-%m-%d")
        return [v for v in dados.get("vagas", []) if v.get("data_iso", "") >= limite_dias]
    except Exception:
        return []


def main() -> None:
    agora = datetime.now(BRT)
    print(
        f"Feature Flags -> APIFY={ENABLE_APIFY} | "
        f"GITHUB_ISSUES={ENABLE_GITHUB_ISSUES} | GUPY={ENABLE_GUPY}"
    )

    existentes = carregar_existentes(agora)
    urls_vistas = {v["url"] for v in existentes}
    novas_vagas: list[dict] = []

    if ENABLE_APIFY:
        novas_vagas.extend(coletar_apify(agora, urls_vistas))

    if ENABLE_GITHUB_ISSUES:
        novas_vagas.extend(coletar_github_issues(agora, urls_vistas))

    if ENABLE_GUPY:
        novas_vagas.extend(coletar_gupy(agora, urls_vistas))

    todas = [*novas_vagas, *existentes]
    todas.sort(key=lambda x: x.get("data_iso", ""), reverse=True)

    saida = {
        "ultima_atualizacao": agora.strftime("%d/%m/%Y às %H:%M"),
        "total": len(todas),
        "vagas": todas,
    }

    ARQUIVO_SAIDA.write_text(json.dumps(saida, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Concluído! {len(novas_vagas)} novas | {len(todas)} ativas no dashboard.")


if __name__ == "__main__":
    main()