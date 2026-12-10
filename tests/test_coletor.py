import unittest
from datetime import datetime, timezone, timedelta
from scripts.coletor import extrair_metadados, normalizar_data_post, extrair_data_real_linkedin

BRT = timezone(timedelta(hours=-3))

def gerar_snowflake_id(dt: datetime) -> int:
    """Helper para gerar um Snowflake ID válido do LinkedIn a partir de um datetime."""
    timestamp_ms = int(dt.timestamp() * 1000)
    return timestamp_ms << 22

class TestColetorVagas(unittest.TestCase):
    def setUp(self):
        self.agora = datetime(2026, 12, 10, 16, 0, tzinfo=BRT)

    def test_extrair_data_real_pela_url_activity(self):
        data_esperada = datetime(2026, 12, 10, 10, 30, tzinfo=BRT)
        snowflake = gerar_snowflake_id(data_esperada)
        url = f"https://www.linkedin.com/posts/recrutador_vaga-dev-activity-{snowflake}-AbCd"

        resultado = extrair_data_real_linkedin(url, {}, self.agora)

        self.assertIsNotNone(resultado)
        self.assertEqual(resultado.strftime("%Y-%m-%d %H:%M"), "2026-12-10 10:30")

    def test_extrair_data_real_pela_url_group_post(self):
        data_esperada = datetime(2026, 12, 9, 18, 15, tzinfo=BRT)
        snowflake = gerar_snowflake_id(data_esperada)
        url = f"https://www.linkedin.com/feed/update/urn:li:groupPost:40616310-{snowflake}"

        resultado = extrair_data_real_linkedin(url, {}, self.agora)

        self.assertIsNotNone(resultado)
        self.assertEqual(resultado.strftime("%Y-%m-%d %H:%M"), "2026-12-09 18:15")

    def test_extrair_data_real_fallback_activity_id_json(self):
        data_esperada = datetime(2026, 12, 10, 8, 0, tzinfo=BRT)
        snowflake = gerar_snowflake_id(data_esperada)
        url = "https://www.linkedin.com/posts/post-sem-numero-na-url"
        item_json = {"activity_id": str(snowflake)}

        resultado = extrair_data_real_linkedin(url, item_json, self.agora)

        self.assertIsNotNone(resultado)
        self.assertEqual(resultado.strftime("%Y-%m-%d %H:%M"), "2026-12-10 08:00")

    def test_extrair_data_real_retorna_none_quando_invalido(self):
        url = "https://www.linkedin.com/in/perfil-sem-activity"
        resultado = extrair_data_real_linkedin(url, {}, self.agora)
        self.assertIsNone(resultado)

    def test_extrair_metadados_senior_clt(self):
        texto = "Vaga Engenheiro de Software Sênior 100% Remoto - Python, FastAPI e AWS. CLT."
        senioridade, contrato, techs = extrair_metadados(texto)

        self.assertEqual(senioridade, "Sênior")
        self.assertEqual(contrato, "CLT")
        self.assertIn("Python", techs)
        self.assertIn("FastAPI", techs)
        self.assertIn("AWS", techs)

    def test_extrair_metadados_pleno_pj(self):
        texto = "Oportunidade Desenvolvedor Full-Stack Mid-level (React e Node.js) - PJ"
        senioridade, contrato, techs = extrair_metadados(texto)

        self.assertEqual(senioridade, "Pleno / Mid-level")
        self.assertEqual(contrato, "PJ")
        self.assertEqual(set(techs), {"React", "Node.js"})

    def test_normalizar_data_post(self):
        agora = datetime(2026, 12, 10, 14, 0, tzinfo=BRT)
        self.assertEqual(normalizar_data_post({"postedAt": "2026-12-10T10:00:00Z"}, agora), "2026-12-10")
        self.assertEqual(normalizar_data_post({"date": "1 dia"}, agora), "2026-12-09")

if __name__ == "__main__":
    unittest.main()