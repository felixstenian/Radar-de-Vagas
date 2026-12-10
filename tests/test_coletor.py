import unittest
from datetime import datetime, timezone, timedelta
from scripts.coletor import extrair_metadados, determinar_data_post

BRT = timezone(timedelta(hours=-3))

class TestColetorVagas(unittest.TestCase):
    def test_extrair_metadados_senior_clt(self):
        texto = "Vaga Engenheiro de Software Sênior 100% Remoto - Python, FastAPI e AWS. Contratação CLT."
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

    def test_determinar_data_ontem_e_hoje(self):
        agora = datetime(2026, 12, 10, 14, 0, tzinfo=BRT)
        
        self.assertEqual(determinar_data_post({"date": "há 5 horas"}, agora), "2026-12-10")
        self.assertEqual(determinar_data_post({"date": "há 1 dia"}, agora), "2026-12-09")

if __name__ == "__main__":
    unittest.main()
