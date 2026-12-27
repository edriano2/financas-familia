"""Importação incremental e conciliação por ocorrência, sem apagar histórico."""
import io
import re
import hashlib
from difflib import SequenceMatcher
from datetime import date
import pandas as pd
import pdfplumber
from ptbr import moeda_br
from financeiro import normalizar, mudar_mes, mes_da_compra, agrupar_cartoes, resolver_cartao, nome_agrupado, competencia_fatura

EXTRAS = ["origem_importacao", "chave_origem", "conta_origem", "conta_bancaria_id",
          "parcela_atual", "parcelas_total", "status_conciliacao", "base_limite",
          "classificacao_manual", "regra_aplicada", "regra_status", "ids_importacao"]
FATURA_COLUNAS = ["cartao", "mes_fatura", "fechamento", "vencimento", "total_fatura",
                  "limite_total", "limite_utilizado", "total_futuro", "status", "arquivo_origem", "hash_arquivo", "mes_competencia"]


def _dinheiro(s):
    return round(float(s.replace(".", "").replace(",", ".").replace(" ", "")), 2)


def _valor_texto(texto, padrao):
    m = re.search(padrao + r"\s*(?:R\$\s*)?(-?[\d.]+,\d{2})", texto, re.I)
    return _dinheiro(m[1]) if m else None


def ler_fatura_itau(conteudo, cartao, arquivo, titular="Família / Casa"):
    """Lê as colunas separadamente e separa compras atuais de parcelas futuras."""
    from parsers import gerar_hash_transacao
    atuais, futuros = [], []
    with pdfplumber.open(io.BytesIO(conteudo)) as pdf:
        textos = [p.extract_text() or "" for p in pdf.pages]
        primeira = textos[0]
        m = re.search(r"Vencimento:\s*(\d{2}/\d{2}/\d{4})", primeira, re.I)
        emissao = re.search(r"Emiss[ãa]o:\s*(\d{2}/\d{2}/\d{4})", primeira, re.I)
        if not m or not emissao:
            raise ValueError("Não foi possível identificar vencimento e emissão no padrão de fatura Itaú.")
        vence = pd.to_datetime(m[1], dayfirst=True).date()
        fecha = pd.to_datetime(emissao[1], dayfirst=True).date()
        mes = vence.strftime("%Y-%m")
        texto = "\n".join(textos)
        total = _valor_texto(primeira, r"Total desta fatura")
        limite = _valor_texto(texto, r"Limite total de cr[ée]dito")
        utilizado = _valor_texto(texto, r"Limite total utilizado")
        total_futuro = _valor_texto(texto, r"Total para pr[óo]ximas faturas")
        if total is None:
            raise ValueError("Total da fatura não identificado; a importação foi interrompida.")
        for pagina, texto_pagina in zip(pdf.pages[1:], textos[1:]):
            proxima = "Compras parceladas - próximas faturas" in texto_pagina
            if not proxima and not re.search(r"Lan[çc]amentos: compras e saques|LUCIANE|DATA ESTABELECIMENTO", texto_pagina):
                continue
            # O layout Itaú tem valores à esquerda do início da segunda coluna.
            # O divisor é obtido pelas posições reais das datas, sem cortar os valores.
            datas_x = [w["x0"] for w in pagina.extract_words() if re.fullmatch(r"\d{2}/\d{2}", w["text"])]
            segunda = [x for x in datas_x if x > pagina.width / 2]
            divisor = min(segunda) - 5 if segunda else pagina.width * .575
            for caixa in [(0, 0, divisor, pagina.height), (divisor, 0, pagina.width, pagina.height)]:
                parte = pagina.crop(caixa).extract_text() or ""
                for linha in parte.splitlines():
                    item = re.match(r"^(\d{2}/\d{2}(?:/\d{4})?)\s+(.+?)\s+(-?\s*[\d.]+,\d{2})$", linha)
                    if not item:
                        continue
                    data_txt, desc, valor_txt = item.groups()
                    if normalizar(desc).startswith(("pagamento ", "saldo anterior", "total da fatura")):
                        continue
                    parcela = re.search(r"\s+(\d{2})/(\d{2})$", desc)
                    numero, quantidade = (int(parcela[1]), int(parcela[2])) if parcela else (0, 0)
                    descricao = desc[:parcela.start()].strip() if parcela else desc.strip()
                    referencia = mudar_mes(vence, 1 if proxima else 0)
                    primeira_parcela = mudar_mes(referencia, -max(0, numero - 1))
                    ano_compra = primeira_parcela.year if numero else vence.year
                    data_compra = pd.to_datetime(data_txt if len(data_txt) > 5 else data_txt + f"/{ano_compra}", dayfirst=True).date()
                    teto = primeira_parcela if numero else fecha
                    if len(data_txt) == 5 and data_compra > teto:
                        data_compra = data_compra.replace(year=data_compra.year - 1)
                    valor = _dinheiro(valor_txt)
                    meses = range(numero, quantidade + 1) if proxima and numero else [numero]
                    for numero_mes in meses:
                        mes_item = mudar_mes(vence.replace(day=1), 1 + numero_mes - numero).strftime("%Y-%m") if proxima else mes
                        descricao_item = f"{descricao} ({numero_mes}/{quantidade})" if quantidade else descricao
                        chave = f"{mes_item}|{numero_mes}|{quantidade}|{len(futuros) if proxima else len(atuais)}"
                        registro = dict(id_transacao=gerar_hash_transacao(data_compra.isoformat(), descricao_item, abs(valor), cartao, chave),
                            data=data_compra.isoformat(), mes_ref=competencia_fatura(mes_item), mes_fatura=mes_item, conta=cartao,
                            titular=titular, descricao=descricao_item, valor=abs(valor), tipo="Receita" if valor < 0 else "Despesa",
                            categoria="A Classificar", subcategoria="Geral", arquivo_origem=arquivo,
                            origem_importacao="PDF Itaú", conta_origem=cartao, parcela_atual=str(numero_mes) if quantidade else "",
                            parcelas_total=str(quantidade) if quantidade else "", status_conciliacao="Previsto" if proxima else "Conciliado",
                            base_limite=mes, chave_origem=chave)
                        (futuros if proxima else atuais).append(registro)
    atual = pd.DataFrame(atuais)
    futuro = pd.DataFrame(futuros, columns=atual.columns)
    soma = round(sum(-r["valor"] if r["tipo"] == "Receita" else r["valor"] for r in atuais), 2)
    soma_futuro = round(futuro["valor"].sum(), 2) if len(futuro) else 0.
    if abs(soma - total) > .01:
        raise ValueError(f"Leitura incompleta: itens somam {moeda_br(soma)}, mas o PDF informa {moeda_br(total)}. Nenhuma gravação foi feita.")
    if total_futuro is not None and abs(soma_futuro - total_futuro) > .01:
        raise ValueError("As parcelas futuras não conferem com o total do PDF. Revise o arquivo antes de gravar.")
    fatura = dict(cartao=cartao, mes_fatura=mes, fechamento=fecha.isoformat(), vencimento=vence.isoformat(),
                  total_fatura=total, limite_total=limite or 0., limite_utilizado=utilizado if utilizado is not None else total + soma_futuro,
                  total_futuro=soma_futuro, status="Conciliada", arquivo_origem=arquivo, hash_arquivo=hashlib.sha256(conteudo).hexdigest(), mes_competencia=competencia_fatura(mes))
    return dict(atuais=atual, futuros=futuro, fatura=fatura)


def padronizar_importacao(df, cartoes, cartao_csv=""):
    df = df.copy().fillna("")
    configs = {r["cartao"]: r for _, r in agrupar_cartoes(cartoes).iterrows()}
    for c in EXTRAS + ["mes_fatura", "cartao_fatura"]:
        if c not in df:
            df[c] = ""
    for i, r in df.iterrows():
        nome = str(r["conta"])
        if cartao_csv and "master" in normalizar(nome) and "itau" in normalizar(nome):
            nome = cartao_csv
        cc = resolver_cartao(nome, cartoes)
        if cc:
            df.at[i, "conta"] = cc
            if not r["mes_fatura"]:
                config = configs[cc]
                mes_primeira = mes_da_compra(date.fromisoformat(r["data"]), config["dia_fechamento"], config["dia_vencimento"])
                parcela, _ = _parcela(r)
                df.at[i, "mes_fatura"] = mudar_mes(date.fromisoformat(mes_primeira + "-01"), max(0, parcela - 1)).strftime("%Y-%m")
            df.at[i, "mes_ref"] = competencia_fatura(df.at[i, "mes_fatura"])
            if not r["status_conciliacao"]:
                df.at[i, "status_conciliacao"] = "Provisório"
        else:
            df.at[i, "conta"] = nome_agrupado(nome)
    return df


def _parcela(r):
    n, q = str(r.get("parcela_atual", "")), str(r.get("parcelas_total", ""))
    try:
        if int(float(q or 0)) > 0 and int(float(n or 0)) > 0:
            return int(float(n)), int(float(q))
    except ValueError:
        pass
    m = re.search(r"(?:\(|\s)(\d{1,2})/(\d{1,2})\)?$", str(r.get("descricao", "")))
    return (int(m[1]), int(m[2])) if m else (0, 0)


def _descricao(r):
    s = re.sub(r"\(?\d{1,2}/\d{1,2}\)?$", "", str(r.get("descricao", ""))).strip()
    return normalizar(s).replace(" ", "")


def _grupo(r, cartoes):
    return resolver_cartao(r.get("conta", ""), cartoes) or nome_agrupado(r.get("conta", ""))


def _afinidade(a, b):
    x, y = _descricao(a), _descricao(b)
    if x == y:
        return 1.
    menor, maior = sorted([x, y], key=len)
    if len(menor) >= 9 and maior.startswith(menor):
        return .97
    return SequenceMatcher(None, x, y).ratio()


def planejar_importacao(existentes, novos, cartoes):
    """Cada linha representa uma ocorrência: nunca deduplica apenas por valor."""
    antigos = existentes.fillna("").to_dict("records")
    grupos_anteriores = {id(a): _grupo(a, cartoes) for a in antigos}
    plano, usados = [], set()
    ids = {str(r["id_transacao"]): r for r in antigos}
    # Preserva ocorrências idênticas repetidas, mas permite reimportar o mesmo arquivo.
    for numero, r in enumerate(novos.fillna("").to_dict("records")):
        candidatos = []
        grupo = _grupo(r, cartoes)
        cc = bool(resolver_cartao(r.get("conta", ""), cartoes))
        for a in antigos:
            id_a = str(a["id_transacao"])
            if id_a in usados or grupos_anteriores[id(a)] != grupo or a.get("tipo") != r.get("tipo"):
                continue
            if abs(float(a.get("valor", 0)) - float(r["valor"])) > .005:
                continue
            if a.get("conta_bancaria_id") and r.get("conta_bancaria_id") and a["conta_bancaria_id"] != r["conta_bancaria_id"]:
                continue
            if _parcela(a) != _parcela(r):
                continue
            # Parcelas repetem a data original, mas pertencem a faturas distintas.
            if (_parcela(r)[0] and a.get("mes_fatura") and r.get("mes_fatura") and a["mes_fatura"] != r["mes_fatura"]
                    and a.get("status_conciliacao") in ("Conciliado", "Previsto")):
                continue
            d1, d2 = pd.to_datetime(a.get("data"), errors="coerce"), pd.to_datetime(r.get("data"), errors="coerce")
            if pd.isna(d1) or pd.isna(d2) or abs((d1 - d2).days) > (2 if cc else 0):
                continue
            score = _afinidade(a, r)
            candidatos.append((id_a, score, abs((d1-d2).days)))
        candidatos.sort(key=lambda t: (-t[1], t[2], t[0]))
        fortes = [c for c in candidatos if c[1] >= .9 and c[2] <= 1]
        direto = str(r["id_transacao"])
        escolhido = ""
        revisao = False
        motivo = "Novo lançamento"
        diretos = [str(a["id_transacao"]) for a in antigos if str(a["id_transacao"]) not in usados
                   and grupos_anteriores[id(a)] == grupo and a.get("tipo") == r.get("tipo")
                   and abs(float(a.get("valor", 0)) - float(r["valor"])) <= .005
                   and direto in [str(a["id_transacao"]), *str(a.get("ids_importacao", "")).split(";")]]
        if diretos:
            escolhido, motivo = diretos[0], "Mesmo identificador de origem"
        elif len(fortes) == 1 or (fortes and all(c[1] == 1. and c[2] == 0 for c in fortes)):
            escolhido, motivo = fortes[0][0], "Compra correspondente"
        elif candidatos:
            revisao = True
            motivo = "Confira: mesmo valor e data próxima; descrição ou ocorrência exige revisão"
        if escolhido:
            usados.add(escolhido)
        plano.append(dict(numero=numero, registro=r, destino=escolhido, candidatos=[c[0] for c in candidatos],
                          revisar=revisao, motivo=motivo))
    return plano


def conflitos_de_vinculo(plano, escolhas=None):
    """Identifica todas as ocorrências que apontam ao mesmo registro do histórico."""
    escolhas = escolhas or {}
    destinos = {}
    for item in plano:
        destino = escolhas.get(item["numero"], item["destino"])
        if destino and destino not in ("IGNORAR", "PENDENTE", "NOVO"):
            destinos.setdefault(destino, []).append(item)
    return {destino: itens for destino, itens in destinos.items() if len(itens) > 1}


def vincular_pagamentos_ofx(dados, existentes, cartoes, faturas=None):
    from financeiro import resumo_faturas
    df = dados.copy()
    cartao = resolver_cartao("Master Itaú", cartoes)
    if df.empty:
        return df
    for coluna in ("cartao_fatura", "mes_fatura", "status_conciliacao"):
        if coluna not in df:
            df[coluna] = ""
    oficiais = faturas.fillna("") if faturas is not None else pd.DataFrame()
    for i, r in df.iterrows():
        if r.get("categoria") != "Pagamento de fatura" or r.get("origem_importacao") != "OFX":
            continue
        df.at[i, "mes_ref"] = str(r["data"])[:7]
        df.at[i, "cartao_fatura"] = cartao
        df.at[i, "status_conciliacao"] = "Pagamento identificado; mês a confirmar"
        if not cartao:
            continue
        # Uma reimportação preserva o mês que já havia sido confirmado.
        if not existentes.empty:
            mesma_origem = existentes.get("ids_importacao", pd.Series("", index=existentes.index)).fillna("").map(lambda s: str(r["id_transacao"]) in str(s).split(";"))
            anteriores = existentes[existentes["id_transacao"].astype(str).eq(str(r["id_transacao"])) | mesma_origem]
        else:
            anteriores = pd.DataFrame()
        if not anteriores.empty:
            anterior = anteriores.iloc[0]
            if anterior.get("categoria") == "Pagamento de fatura" and anterior.get("mes_fatura"):
                df.at[i, "mes_fatura"] = anterior["mes_fatura"]
                df.at[i, "status_conciliacao"] = "Pagamento vinculado"
                continue
        candidatos = []
        if not oficiais.empty:
            for _, f in oficiais.iterrows():
                if resolver_cartao(f["cartao"], cartoes) != cartao or str(f["fechamento"]) > str(r["data"]):
                    continue
                resumo = resumo_faturas(existentes, cartoes, f["mes_fatura"], hoje=date.fromisoformat(r["data"]), faturas=oficiais)
                linha = resumo[resumo["cartao"].eq(cartao)].iloc[0]
                if linha["a_pagar"] > 0 and float(r["valor"]) <= linha["a_pagar"] + .005:
                    candidatos.append((f["mes_fatura"], linha["a_pagar"]))
        exatos = [m for m, saldo in candidatos if abs(saldo - float(r["valor"])) < .005]
        meses = exatos if exatos else [m for m, _ in candidatos]
        if len(set(meses)) == 1:
            df.at[i, "mes_fatura"] = meses[0]
            df.at[i, "status_conciliacao"] = "Pagamento vinculado"
    return df


class ErroVinculoDuplicado(ValueError):
    def __init__(self, conflitos):
        self.conflitos = conflitos
        itens = sorted({item["numero"] + 1 for grupo in conflitos.values() for item in grupo})
        numeros = ", ".join(map(str, itens))
        super().__init__(f"Vínculo duplicado nos itens {numeros} da importação. Revise as ocorrências destacadas.")


def aplicar_plano(existentes, plano, escolhas=None):
    escolhas = escolhas or {}
    conflitos = conflitos_de_vinculo(plano, escolhas)
    if conflitos:
        raise ErroVinculoDuplicado(conflitos)
    resultado = existentes.copy().fillna("").reset_index(drop=True)
    for c in EXTRAS + ["cartao_fatura", "mes_fatura"]:
        if c not in resultado:
            resultado[c] = ""
    alterados, incluidos, alvos = 0, 0, set()
    # Os novos são juntados de uma só vez no fim: concatenar linha a linha
    # deixava a primeira carga (milhares de lançamentos) lenta demais.
    linhas_novas, ids_usados = [], set(resultado["id_transacao"].astype(str)) if "id_transacao" in resultado else set()
    for item in plano:
        destino = escolhas.get(item["numero"], item["destino"])
        if (item["revisar"] and item["numero"] not in escolhas) or destino == "PENDENTE":
            raise ValueError("Resolva as correspondências pendentes antes de gravar.")
        if destino == "IGNORAR":
            continue
        r = item["registro"].copy()
        if destino:
            if destino in alvos:
                raise ValueError("Duas linhas foram vinculadas ao mesmo lançamento. Revise as ocorrências.")
            alvos.add(destino)
            mask = resultado["id_transacao"].astype(str).eq(destino)
            if mask.sum() != 1:
                raise ValueError("O histórico mudou ou tem identificadores repetidos. Reprocesse o arquivo.")
            idx = resultado.index[mask][0]
            chaves = set(str(resultado.at[idx, "ids_importacao"]).split(";")) - {""}
            chaves.add(str(r["id_transacao"]))
            resultado.at[idx, "ids_importacao"] = ";".join(sorted(chaves))
            # CSV/OFX não desfaz confirmação nem substitui texto confirmado do PDF.
            confirmado = resultado.at[idx, "status_conciliacao"] == "Conciliado"
            pdf = r.get("origem_importacao") == "PDF Itaú"
            if pdf or not confirmado:
                for campo in ["mes_fatura", "mes_ref", "parcela_atual", "parcelas_total", "status_conciliacao", "base_limite"]:
                    if r.get(campo):
                        resultado.at[idx, campo] = r[campo]
                if pdf:
                    for campo in ["descricao", "arquivo_origem", "origem_importacao", "chave_origem"]:
                        resultado.at[idx, campo] = r.get(campo, "")
            for campo in ["categoria", "subcategoria"]:
                if str(resultado.at[idx, campo]) in ("", "A Classificar", "Geral") and r.get(campo) not in ("", "A Classificar", "Geral", None):
                    resultado.at[idx, campo] = r[campo]
            if r.get("categoria") == "Pagamento de fatura":
                resultado.at[idx, "categoria"] = "Pagamento de fatura"
                resultado.at[idx, "subcategoria"] = "Geral"
                # Atualiza a saída já importada, sem criar um crédito artificial no cartão.
                for campo in ("cartao_fatura", "mes_fatura", "status_conciliacao"):
                    if r.get(campo):
                        resultado.at[idx, campo] = r[campo]
                resultado.at[idx, "mes_ref"] = str(r["data"])[:7]
            alterados += 1
        else:
            r["ids_importacao"] = str(r["id_transacao"])
            if str(r["id_transacao"]) in ids_usados:
                # Ocorrências iguais são distintas. A reimportação é tratada pelo plano.
                r["id_transacao"] = hashlib.sha256((str(r["id_transacao"]) + f"|ocorrencia:{len(resultado) + len(linhas_novas)}").encode()).hexdigest()[:16]
            linhas_novas.append(r)
            ids_usados.add(str(r["id_transacao"]))
            incluidos += 1
    if linhas_novas:
        novas = pd.DataFrame(linhas_novas)
        colunas = resultado.columns.union(novas.columns, sort=False)
        resultado = (novas.reindex(columns=colunas) if resultado.empty
                     else pd.concat([resultado, novas], ignore_index=True)).fillna("")
    return resultado, incluidos, alterados
