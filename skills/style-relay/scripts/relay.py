#!/usr/bin/env python3
"""Combina, valida, audita e exporta um style.json. Não usa rede nem executa conteúdo importado."""
import argparse, json, re, sys
from pathlib import Path

TEMAS = json.loads((Path(__file__).parent.parent / "temas.json").read_text(encoding="utf-8"))["temas"]
# token: (chave no tema, propriedade CSS da amostra, tipo)
TOKENS = {
    "color.background": ("bg", "backgroundColor", "cor"),
    "color.surface": ("surface", "backgroundColor", "cor"),
    "color.text": ("ink", "color", "cor"),
    "color.action": ("accent", "backgroundColor", "cor"),
    "color.onAction": ("onAccent", "color", "cor"),
    "type.title.family": ("font", "fontFamily", "fonte"),
    "type.body.family": ("font", "fontFamily", "fonte"),
    "radius.default": ("radius", "borderRadius", "px"),
    "effect.blur": ("blur", "blur", "px"),
}
METODOS = {"measured", "estimated", "proposed", "manual", "inherited"}
LIMITE = 500_000

class Erro(Exception):
    pass

def ler(caminho):
    p = Path(caminho)
    if p.stat().st_size > LIMITE:
        raise Erro("arquivo maior que 500 KB")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (ValueError, RecursionError):
        raise Erro(f"{p.name} não é um JSON válido")

def valor(token, v):
    if token not in TOKENS:
        raise Erro(f"token desconhecido: {token}")
    tipo = TOKENS[token][2]
    if tipo == "cor":
        # o navegador mede cores como rgb(); só as opacas são aceitas
        m = isinstance(v, str) and re.fullmatch(r"rgba?\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*(?:,\s*1(?:\.0+)?\s*)?\)", v.strip())
        if m and all(int(x) <= 255 for x in m.groups()):
            return "#%02X%02X%02X" % tuple(int(x) for x in m.groups())
        if isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", v):
            return v.upper()
        raise Erro(f"{token}: use cor opaca no formato #RRGGBB")
    if tipo == "px":
        if isinstance(v, str):
            m = re.fullmatch(r"(\d+(?:\.\d+)?)(?:px)?", v.strip())
            v = float(m.group(1)) if m else None
        if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 1000:
            return int(v) if v == int(v) else v
        raise Erro(f"{token}: use uma medida em px entre 0 e 1000")
    if isinstance(v, str) and re.fullmatch(r"[\w \-,'\"]{1,200}", v):
        return v
    raise Erro(f"{token}: nome de fonte inválido")

def amostras_por_id(lista):
    if not isinstance(lista, list) or len(lista) > 30:
        raise Erro("samples precisa ser uma lista com até 30 itens")
    ids = {}
    for a in lista:
        if not isinstance(a, dict) or not isinstance(a.get("id"), str) or not isinstance(a.get("css"), dict):
            raise Erro("cada amostra precisa de id e css")
        if a["id"] in ids:
            raise Erro(f"id repetido: {a['id']}")
        ids[a["id"]] = a
    return ids

def validar(s):
    if not isinstance(s, dict) or s.get("version") != 1:
        raise Erro("versão desconhecida (esperado 1)")
    if s.get("preset") not in TEMAS:
        raise Erro("preset desconhecido")
    ids = amostras_por_id(s.get("samples", []))
    tokens, prov, travas = s.get("tokens"), s.get("provenance", {}), s.get("locks", [])
    if not isinstance(tokens, dict) or not isinstance(prov, dict) or not isinstance(travas, list):
        raise Erro("tokens, provenance ou locks em formato inválido")
    for t, v in tokens.items():
        valor(t, v)
    for t, p in prov.items():
        if t not in tokens or not isinstance(p, dict) or p.get("method") not in METODOS:
            raise Erro(f"origem inválida em {t}")
        if p.get("source") not in ("manual", "preset") and p.get("source") not in ids:
            raise Erro(f"origem inexistente em {t}: {p.get('source')}")
    for t in travas:
        if t not in tokens:
            raise Erro(f"trava em token ausente: {t}")
    return s

def par(texto):
    if "=" not in texto:
        raise Erro(f"use token=valor: {texto}")
    return texto.split("=", 1)

def combinar(preset, amostras=(), escolhas=(), manuais=(), travar=(), liberar=(), anterior=None):
    if preset not in TEMAS:
        raise Erro("preset desconhecido")
    ant = validar(anterior) if anterior else None
    guardadas = dict(amostras_por_id(ant.get("samples", []))) if ant else {}
    for i, a in amostras_por_id(list(amostras)).items():
        if i in guardadas and guardadas[i] != a:
            raise Erro(f"a amostra {i} mudou de conteúdo; use outro id")
        guardadas[i] = a
    travas = set(ant.get("locks", [])) if ant else set()
    travas -= set(liberar)
    tokens, prov = {}, {}
    for t, (chave, _, _) in TOKENS.items():
        tokens[t] = valor(t, TEMAS[preset][chave])
        prov[t] = {"source": "preset", "method": "inherited", "original": tokens[t]}
    if ant:
        for t, v in ant["tokens"].items():
            p = ant.get("provenance", {}).get(t)
            if t in travas or (p and p["source"] != "preset"):
                tokens[t] = v
                prov[t] = p or {"source": "manual", "method": "manual", "original": v}
    def aplicar(t, v, origem):
        v = valor(t, v)
        if t in travas and v != tokens[t]:
            raise Erro(f"{t} está travado; use --liberar {t}")
        tokens[t], prov[t] = v, origem
    for texto in escolhas:
        t, i = par(texto)
        if t not in TOKENS:
            raise Erro(f"token desconhecido: {t}")
        prop = TOKENS[t][1]
        if i not in guardadas or prop not in guardadas[i]["css"]:
            raise Erro(f"a amostra {i} não tem {prop}")
        v = guardadas[i]["css"][prop]
        metodo = guardadas[i].get("method", "measured")
        aplicar(t, v, {"source": i, "property": prop, "method": metodo, "original": v})
    for texto in manuais:
        t, v = par(texto)
        antes = tokens.get(t)
        aplicar(t, v, {"source": "manual", "method": "manual", "original": antes})
    for t in travar:
        if t not in TOKENS:
            raise Erro(f"token desconhecido: {t}")
        travas.add(t)
    return validar({"version": 1, "preset": preset, "samples": list(guardadas.values()),
                    "tokens": tokens, "provenance": prov, "locks": sorted(travas)})

def contraste(a, b):
    def lum(c):
        v = [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        v = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
        return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
    x, y = sorted((lum(a), lum(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)

def avisos(s):
    saida = []
    for frente, fundo in (("color.text", "color.surface"), ("color.text", "color.background"),
                          ("color.onAction", "color.action")):
        if frente in s["tokens"] and fundo in s["tokens"]:
            r = contraste(s["tokens"][frente], s["tokens"][fundo])
            if r < 4.5:
                saida.append(f"contraste {r:.2f}:1 entre {frente} e {fundo} (mínimo 4,5:1 para texto comum)")
    return saida

def auditar(s, observado):
    validar(s)
    if not isinstance(observado, dict):
        raise Erro("o observado precisa ser um objeto token: valor")
    linhas = []
    for t, esperado in s["tokens"].items():
        if t not in observado:
            linhas.append({"token": t, "estado": "não verificado", "esperado": esperado})
            continue
        visto = valor(t, observado[t])
        if visto != valor(t, esperado):
            linhas.append({"token": t, "estado": "divergente", "esperado": esperado, "observado": visto})
    return linhas

def exportar(s, destino):
    validar(s)
    nomes = {t: t.replace(".", "-") for t in s["tokens"]}
    if destino == "css":
        linhas = [f"  --{nomes[t]}: {v}{'px' if TOKENS[t][2] == 'px' else ''};" for t, v in s["tokens"].items()]
        return ":root {\n" + "\n".join(linhas) + "\n}\n"
    tipos = {"cor": "COLOR", "px": "FLOAT", "fonte": "STRING"}
    return json.dumps({"collection": "Style Relay", "modes": [s["preset"]],
                       "variables": [{"name": t.replace(".", "/"), "type": tipos[TOKENS[t][2]], "value": v}
                                     for t, v in s["tokens"].items()],
                       "pendencias": ["conferir se as fontes existem no arquivo do Figma"]},
                      ensure_ascii=False, indent=2) + "\n"

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("combinar")
    c.add_argument("--preset", required=True, choices=TEMAS)
    c.add_argument("--amostras")
    c.add_argument("--base", help="style.json anterior")
    c.add_argument("--saida", required=True)
    for n in ("escolher", "manual", "travar", "liberar"):
        c.add_argument("--" + n, action="append", default=[])
    sub.add_parser("validar").add_argument("style")
    a = sub.add_parser("auditar"); a.add_argument("style"); a.add_argument("observado")
    e = sub.add_parser("exportar"); e.add_argument("style"); e.add_argument("--formato", choices=("css", "figma"), required=True)
    x = ap.parse_args(argv)
    try:
        if x.cmd == "combinar":
            if Path(x.saida).exists():
                raise Erro(f"{x.saida} já existe; escolha outro nome")
            s = combinar(x.preset, ler(x.amostras) if x.amostras else [], x.escolher, x.manual,
                         x.travar, x.liberar, ler(x.base) if x.base else None)
            with open(x.saida, "x", encoding="utf-8") as f:
                json.dump(s, f, ensure_ascii=False, indent=2)
            print(json.dumps({"salvo": x.saida, "avisos": avisos(s)}, ensure_ascii=False))
        elif x.cmd == "validar":
            print(json.dumps({"valido": True, "avisos": avisos(validar(ler(x.style)))}, ensure_ascii=False))
        elif x.cmd == "auditar":
            print(json.dumps(auditar(ler(x.style), ler(x.observado)), ensure_ascii=False, indent=2))
        else:
            sys.stdout.write(exportar(ler(x.style), x.formato))
    except (Erro, OSError) as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
