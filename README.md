# 🎯 Radar de Vagas Remotas — LinkedIn (24h)

Dashboard estático e automatizado para monitoramento diário de oportunidades remotas (home office) publicadas em posts do LinkedIn nas últimas 24 horas para o mercado brasileiro.

O projeto utiliza **GitHub Actions** para coletar e estruturar os posts automaticamente 1 vez por dia e **GitHub Pages** para servir a interface web com filtros dinâmicos — sem necessidade de servidores dedicados ou banco de dados externo.

---

## ✨ Funcionalidades

- **Coleta Automatizada (24h):** Busca diária via query booleana focada em cargos de **Engenheiro de Software, Analista de Desenvolvimento, Desenvolvedor Full-Stack, Back-End e Front-End** nos níveis **Pleno (Mid-level)** e **Sênior**.
- **Atualização Serverless:** O pipeline executa diariamente via `cron` no GitHub Actions, atualiza o arquivo `vagas.json` via commit e reflete automaticamente no GitHub Pages.
- **Indicador Temporal Dinâmico:** Exibe a data de cada postagem com destaque automático para **`(hoje)`** e **`(ontem)`** calculados com base no fuso horário de Brasília (BRT).
- **Filtros Combinados:** Filtragem instantânea por palavra-chave, senioridade, regime de contratação (CLT / PJ) e stack tecnológica.
- **Acesso Direto:** Cada card apresenta um resumo da oportunidade, tags das tecnologias identificadas e link direto para o post original no LinkedIn.

---

## 🏗️ Arquitetura e Estrutura do Repositório

```text
├── .github/
│   └── workflows/
│       └── atualizar-vagas.yml   # Pipeline agendado (diário) + gatilho manual
├── scripts/
│   └── coletor.py                # Script de busca, extração de metadados e geração do JSON
├── index.html                    # Interface do dashboard (Tailwind CSS + Vanilla JS)
├── vagas.json                    # Base de dados estática consumida pelo frontend
└── README.md
