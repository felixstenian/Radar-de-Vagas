import os
import json
import re
from datetime import datetime, timezone, timedelta
import httpx

# SERPER_API_KEY = os.environ["SERPER_API_KEY"]
# SERPER_API_KEY = os.environ["SERPER_API_KEY"].strip()
SERPER_API_KEY = os.getenv("SERPER_API_KEY", "").strip()

BRT = timezone(timedelta(hours=-3))

# QUERY_BOOLEANA = (
#     'site:linkedin.com/posts '
#     '("engenheiro de software" OR "analista de desenvolvimento" OR "desenvolvedor full-stack" '
#     'OR "desenvolvedor de software" OR "desenvolvedor back-end" OR "desenvolvedor front-end") '
#     '("remoto" OR "home office" OR "home-office") '
#     '("pleno" OR "mid" OR "mid-level" OR "sênior" OR "senior")'
# )

# Dividido em 2 queries enxutas para evitar 400 Bad Request por tamanho de query
# QUERIES = [
#     'site:linkedin.com/posts ("engenheiro de software" OR "analista de desenvolvimento" OR "desenvolvedor full-stack" OR "desenvolvedor de software") ("remoto" OR "home office") ("pleno" OR "mid" OR "sênior" OR "senior")',
#     'site:linkedin.com/posts ("desenvolvedor back-end" OR "desenvolvedor front-end" OR "backend" OR "frontend") ("remoto" OR "home office") ("pleno" OR "mid" OR "sênior" OR "senior")'
# ]

QUERIES = [
    "vaga engenheiro de software remoto pleno senior linkedin",
    "vaga desenvolvedor full stack remoto pleno senior linkedin",
    "vaga desenvolvedor back end remoto pleno senior linkedin",
    "vaga desenvolvedor front end remoto pleno senior linkedin",
    "vaga analista de desenvolvimento remoto pleno senior linkedin"
]

STACKS = [
    "Python", "Node.js", "React", "Angular", "TypeScript", "JavaScript",
    "Java", "C#", ".NET", "Go", "AWS", "Docker", "PostgreSQL", "Next.js", "FastAPI"
]

def extrair_metadados(texto: str):
    t = texto.lower()
    senioridade = "Sênior" if any(k in t for k in ["sênior", "senior", "sr"]) else "Pleno / Mid-level"
    contrato = (
        "CLT ou PJ" if ("clt" in t and "pj" in t)
        else ("CLT" if "clt" in t else ("PJ" if "pj" in t else "Não informado"))
    )
    techs = [s for s in STACKS if re.search(rf"\b{re.escape(s.lower())}\b", t)]
    return senioridade, contrato, techs or ["Geral"]

def determinar_data_post(item: dict, agora: datetime) -> str:
    """Retorna YYYY-MM-DD ajustado caso o snippet indique 'há 1 dia'."""
    date_str = (item.get("date") or "").lower()
    if "1 dia" in date_str or "1 day" in date_str or "ontem" in date_str:
        data_ref = agora - timedelta(days=1)
    else:
        data_ref = agora
    return data_ref.strftime("%Y-%m-%d")

def main():
    agora = datetime.now(BRT)
    vagas = []
    urls_vistas = set()

    for query in QUERIES:
        resp = httpx.post(
            "https://google.serper.dev/search",
            headers={"X-API-KEY": SERPER_API_KEY, "Content-Type": "application/json"},
            json={
                "q": query,
                "gl": "br",
                "hl": "pt-br",
                "tbs": "qdr:d",
                "num": 20  # Máximo seguro aceito pelo Serper.dev
            },
            timeout=25
        )

        if resp.status_code != 200:
            print(f"Erro Serper ({resp.status_code}): {resp.text}")
            resp.raise_for_status()

        resultados = resp.json().get("organic", [])

        for item in resultados:
            link = item.get("link", "")
            # Filtra em Python apenas posts reais do LinkedIn (substitui o operador site:)
            if not any(p in link for p in ["linkedin.com/posts/", "linkedin.com/feed/update/"]):
                continue
            if link in urls_vistas:
                continue
            urls_vistas.add(link)

        # for item in resultados:
        #     link = item.get("link")
        #     if not link or link in urls_vistas:
        #         continue
        #     urls_vistas.add(link)

        #     titulo = item.get("title", "Vaga Tech Remota").split("|")[0].strip()
        #     snippet = item.get("snippet", "")
        #     senioridade, contrato, techs = extrair_metadados(f"{titulo} {snippet}")
        #     data_iso = determinar_data_post(item, agora)

        #     vagas.append({
        #         "id": f"gh-{len(vagas)+1}-{int(agora.timestamp())}",
        #         "titulo": titulo,
        #         "senioridade": senioridade,
        #         "contrato": contrato,
        #         "tecnologias": techs,
        #         "resumo": snippet,
        #         "url": link,
        #         "data_iso": data_iso
        #     })

    saida = {
        "ultima_atualizacao": agora.strftime("%d/%m/%Y às %H:%M"),
        "total": len(vagas),
        "vagas": vagas
    }

    with open("vagas.json", "w", encoding="utf-8") as f:
        json.dump(saida, f, ensure_ascii=False, indent=2)

    print(f"Sucesso! {len(vagas)} vagas salvas.")

# def main():
#     resp = httpx.post(
#         "https://google.serper.dev/search",
#         headers={"X-API-KEY": SERPER_API_KEY, "Content-Type": "application/json"},
#         json={"q": QUERY_BOOLEANA, "gl": "br", "hl": "pt-br", "tbs": "qdr:d", "num": 30},
#         timeout=25
#     )
#     resp.raise_for_status()
#     resultados = resp.json().get("organic", [])

#     agora = datetime.now(BRT)
#     vagas = []

#     for i, item in enumerate(resultados, 1):
#         titulo = item.get("title", "Vaga Tech Remota").split("|")[0].strip()
#         snippet = item.get("snippet", "")
#         senioridade, contrato, techs = extrair_metadados(f"{titulo} {snippet}")
#         data_iso = determinar_data_post(item, agora)

#         vagas.append({
#             "id": f"gh-{i}-{int(agora.timestamp())}",
#             "titulo": titulo,
#             "senioridade": senioridade,
#             "contrato": contrato,
#             "tecnologias": techs,
#             "resumo": snippet,
#             "url": item.get("link"),
#             "data_iso": data_iso
#         })

#     saida = {
#         "ultima_atualizacao": agora.strftime("%d/%m/%Y às %H:%M"),
#         "total": len(vagas),
#         "vagas": vagas
#     }

#     with open("vagas.json", "w", encoding="utf-8") as f:
#         json.dump(saida, f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    main()