import json, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import relay

AMOSTRAS = json.loads((Path(__file__).parent.parent / "exemplos" / "amostras.json").read_text(encoding="utf-8"))

def base():
    return relay.combinar("Minimal", AMOSTRAS, ["type.title.family=A", "color.action=B"],
                          travar=["type.title.family"])

class Teste(unittest.TestCase):
    def test_origem_registrada(self):
        s = base()
        self.assertEqual(s["provenance"]["color.action"]["source"], "B")
        self.assertEqual(s["provenance"]["color.surface"]["source"], "preset")

    def test_trocar_tema_mantem_travado(self):
        s = relay.combinar("Midnight", anterior=base())
        self.assertEqual(s["tokens"]["type.title.family"], "Georgia, serif")
        self.assertEqual(s["tokens"]["type.body.family"], "Arial")
        self.assertEqual(s["tokens"]["color.action"], "#14514B")

    def test_trava_recusa_mudanca(self):
        with self.assertRaises(relay.Erro):
            relay.combinar("Minimal", manuais=["type.title.family=Arial"], anterior=base())
        s = relay.combinar("Minimal", manuais=["type.title.family=Arial"],
                           liberar=["type.title.family"], anterior=base())
        self.assertEqual(s["tokens"]["type.title.family"], "Arial")

    def test_entradas_ruins(self):
        for ruim in ("color.action=red", "color.action=url(x)", "radius.default=-1", "nada=1"):
            with self.assertRaises(relay.Erro):
                relay.combinar("Minimal", manuais=[ruim])
        with self.assertRaises(relay.Erro):
            relay.combinar("Minimal", AMOSTRAS + AMOSTRAS[:1])
        s = base(); s["samples"] = []
        with self.assertRaises(relay.Erro):
            relay.validar(s)
        s = base(); s["version"] = 2
        with self.assertRaises(relay.Erro):
            relay.validar(s)

    def test_cor_medida_no_navegador(self):
        self.assertEqual(relay.valor("color.action", "rgb(20, 81, 75)"), "#14514B")
        self.assertEqual(relay.valor("color.action", "rgba(20, 81, 75, 1)"), "#14514B")
        for ruim in ("rgba(20, 81, 75, 0.5)", "rgb(300, 0, 0)"):
            with self.assertRaises(relay.Erro):
                relay.valor("color.action", ruim)

    def test_temas_tem_contraste(self):
        for nome in relay.TEMAS:
            self.assertEqual(relay.avisos(relay.combinar(nome)), [], nome)

    def test_auditar_e_exportar(self):
        s = base()
        linhas = {l["token"]: l["estado"] for l in relay.auditar(s, {"radius.default": "12px", "color.action": "#14514b"})}
        self.assertEqual(linhas["radius.default"], "divergente")
        self.assertNotIn("color.action", linhas)
        self.assertEqual(linhas["color.text"], "não verificado")
        self.assertIn("--radius-default: 8px;", relay.exportar(s, "css"))
        self.assertIn("color/action", relay.exportar(s, "figma"))

    def test_nao_sobrescreve(self):
        with tempfile.TemporaryDirectory() as d:
            saida = str(Path(d) / "style.json")
            self.assertEqual(relay.main(["combinar", "--preset", "Minimal", "--saida", saida]), 0)
            self.assertEqual(relay.main(["combinar", "--preset", "Midnight", "--saida", saida]), 1)

if __name__ == "__main__":
    unittest.main()
