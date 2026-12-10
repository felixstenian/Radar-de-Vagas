import unittest
from datetime import datetime, timezone, timedelta
from scripts.coletor import extrair_metadados, normalizar_data_post

BRT = timezone(timedelta(hours=-3))

class TestColetorVagas(unittest.TestCase):
    def test_extrair_metadados_senior_clt(self):
        texto = "Vaga Engenheiro de Software Sênior 100% Remoto - Python e AWS. CLT."
        senioridade, contrato, techs = extrair_metadados(texto)
        self.assertEqual(senioridade, "Sênior")
        self.assertEqual(contrato, "CLT")
        self.assertIn("Python", techs)

    def test_normalizar_data_post(self):
        agora = datetime(2026, 12, 10, 14, 0, tzinfo=BRT)
        self.assertEqual(normalizar_data_post({"postedAt": "2026-12-10T10:00:00Z"}, agora), "2026-12-10")
        self.assertEqual(normalizar_data_post({"date": "1 dia"}, agora), "2026-12-09")

if __name__ == "__main__":
    unittest.main()