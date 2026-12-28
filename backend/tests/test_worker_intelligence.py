import unittest

from app.worker.intelligence import classify_offer_signals


class OfferSignalClassificationTests(unittest.TestCase):
    def test_detects_finance_cfd_from_creative_and_destination(self):
        result = classify_offer_signals(
            "Invertí en CFDs con pesos argentinos desde Mercado Pago",
            "Conocé cómo operar en los mercados",
            {"title": "Plataforma de trading"},
            "broker.example",
        )
        self.assertEqual(result["vertical"], "finance")
        self.assertEqual(result["subvertical"], "trading_cfd")
        self.assertEqual(result["country_code"], "AR")
        self.assertEqual(result["source"], "heuristic_rules_v1")
        self.assertEqual(result["status"], "suggested")

    def test_keeps_unrelated_creative_unclassified(self):
        result = classify_offer_signals("Receta de cocina", "Ideas para el almuerzo")
        self.assertIsNone(result["vertical"])
        self.assertIsNone(result["subvertical"])
        self.assertEqual(result["confidence"], 0.0)
        self.assertEqual(result["status"], "unclassified")

    def test_detects_payments_and_brand_association_angle(self):
        result = classify_offer_signals(
            "Nueva billetera para pagos",
            "Descubrí Mercado Pago y transferencias",
        )
        self.assertEqual(result["subvertical"], "payments")
        self.assertEqual(result["angle"], "brand_association")

    def test_does_not_infer_country_from_spanish_alone(self):
        result = classify_offer_signals("Invertir en acciones", "Aprende sobre ETFs")
        self.assertIsNone(result["country_code"])


if __name__ == "__main__":
    unittest.main()
