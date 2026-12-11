import unittest
from unittest.mock import patch, MagicMock
from datetime import datetime, timezone, timedelta
from scripts.coletor import (
    extrair_metadados,
    extrair_data_real_linkedin,
    eh_vaga_valida_ti,
    coletar_github_issues,
    coletar_gupy,
)

BRT = timezone(timedelta(hours=-3))


def gerar_snowflake_id(dt: datetime) -> int:
    return int(dt.timestamp() * 1000) << 22


class TestColetorMultiFontes(unittest.TestCase):
    def setUp(self):
        self.agora = datetime(2026, 12, 11, 16, 0, tzinfo=BRT)

    def test_extrair_data_real_linkedin(self):
        dt = datetime(2026, 12, 11, 10, 0, tzinfo=BRT)
        url = f"https://www.linkedin.com/posts/recrutador_vaga-activity-{gerar_snowflake_id(dt)}-AbCd"
        resultado = extrair_data_real_linkedin(url, {})
        self.assertIsNotNone(resultado)
        self.assertEqual(resultado.strftime("%Y-%m-%d %H:%M"), "2026-12-11 10:00")

    def test_eh_vaga_valida_ti_aceita_portugues_remoto(self):
        texto = "Estamos contratando Desenvolvedor Python Full Stack Pleno 100% Remoto. Requisitos: FastAPI e React."
        self.assertTrue(eh_vaga_valida_ti(texto))

    def test_eh_vaga_valida_ti_rejeita_ingles_e_open_to_work(self):
        self.assertFalse(eh_vaga_valida_ti("Hello Bench Sales Recruiters! Daily C2C requirements remote"))
        self.assertFalse(eh_vaga_valida_ti("Olá rede, busco vaga como desenvolvedor remoto #opentowork"))

    @patch("scripts.coletor.httpx.get")
    def test_coletar_github_issues_filtra_remoto_e_recente(self, mock_get):
        criado_recente = (self.agora - timedelta(hours=5)).astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        criado_antigo = (self.agora - timedelta(hours=72)).astimezone(timezone.utc).isoformat().replace("+00:00", "Z")

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = [
            {
                "id": 101,
                "html_url": "https://github.com/backend-br/vagas/issues/101",
                "title": "[Remoto] Desenvolvedor Python Pleno",
                "body": "Vaga CLT para atuar com Python, FastAPI e Docker.",
                "created_at": criado_recente,
                "labels": [{"name": "Remoto"}, {"name": "CLT"}],
            },
            {
                "id": 102,
                "html_url": "https://github.com/backend-br/vagas/issues/102",
                "title": "[Presencial SP] Desenvolvedor Java",
                "body": "Atuação presencial em São Paulo.",
                "created_at": criado_recente,
                "labels": [{"name": "Presencial"}],
            },
            {
                "id": 103,
                "html_url": "https://github.com/backend-br/vagas/issues/103",
                "title": "[Remoto] Desenvolvedor Node Antigo",
                "body": "Vaga antiga fora da janela de 48h.",
                "created_at": criado_antigo,
                "labels": [{"name": "Remoto"}],
            },
        ]
        mock_get.return_value = mock_resp

        with patch("scripts.coletor.GITHUB_REPOS", ["backend-br/vagas"]):
            vagas = coletar_github_issues(self.agora, set())

        self.assertEqual(len(vagas), 1)
        self.assertEqual(vagas[0]["id"], "gh-101")
        self.assertEqual(vagas[0]["contrato"], "CLT")
        self.assertIn("Python", vagas[0]["tecnologias"])

    @patch("scripts.coletor.httpx.get")
    def test_coletar_gupy_retorna_vaga_remota_recente(self, mock_get):
        pub_recente = (self.agora - timedelta(hours=3)).astimezone(timezone.utc).isoformat().replace("+00:00", "Z")

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "data": [
                {
                    "id": 999,
                    "name": "Desenvolvedor Full Stack Pleno",
                    "careerPageName": "Tech Brasil",
                    "jobUrl": "https://techbrasil.gupy.io/jobs/999?jobBoardSource=gupy_portal",
                    "publishedDate": pub_recente,
                    "description": "<p>Buscamos dev com React, TypeScript e Node.js.</p>",
                }
            ]
        }
        mock_get.return_value = mock_resp

        with patch("scripts.coletor.GUPY_TERMS", ["desenvolvedor"]):
            vagas = coletar_gupy(self.agora, set())

        self.assertEqual(len(vagas), 1)
        self.assertEqual(vagas[0]["id"], "gupy-999")
        self.assertEqual(vagas[0]["fonte"], "Gupy")
        self.assertEqual(vagas[0]["url"], "https://techbrasil.gupy.io/jobs/999")


if __name__ == "__main__":
    unittest.main()